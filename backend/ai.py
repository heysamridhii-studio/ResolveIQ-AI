"""IBM watsonx.ai service layer. Same client pattern as the NutriBot integration (APIClient -> default project -> ModelInference).
The SDK handles IAM token exchange/refresh. All calls run server-side; credentials never reach the browser."""
import os, re, json, math, time
from collections import Counter
_C = {}
CATEGORIES = ["Payment", "Delivery", "Refund", "Account", "Product", "Technical", "Other"]

def _e(name, default=""): return (os.getenv(name) or default).strip().strip("\"'").strip()   # tolerate stray spaces/quotes in .env
def configured(): return bool(_e("IBM_API_KEY") and _e("WATSONX_PROJECT_ID"))

def _explain(err):
    """Turn common IBM errors into actionable fixes."""
    e = err.lower(); url = _e("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")
    if "cannot set project or space" in e or "wscpa404" in e or "failed to retrieve project" in e:
        return (f"IBM can't find project '{_e('WATSONX_PROJECT_ID')}' at {url}. Fix .env: (1) copy the Project ID from watsonx.ai → your project → Manage → General; "
                "(2) WATSONX_URL must be the region where that project lives (us-south, eu-de, eu-gb, jp-tok, au-syd); (3) the API key must belong to the same IBM Cloud account as the project.")
    if "401" in e or "api key" in e and ("invalid" in e or "not found" in e) or "bxnim" in e:
        return "IBM rejected the API key (invalid, deleted or from another account). Create a new key in IBM Cloud → Manage → Access (IAM) → API keys and update IBM_API_KEY."
    if "403" in e: return "IBM denied access: add this user/key as a collaborator on the watsonx.ai project and associate a watsonx.ai Runtime service with it."
    return ""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
_POOL = ThreadPoolExecutor(max_workers=4)
NOT_CONFIGURED = "IBM watsonx.ai is not configured — add IBM_API_KEY and WATSONX_PROJECT_ID to .env."

def _client():
    from ibm_watsonx_ai import APIClient, Credentials
    if "client" not in _C:
        kw = {"url": _e("WATSONX_URL", "https://us-south.ml.cloud.ibm.com"), "api_key": _e("IBM_API_KEY")}
        if os.getenv("WATSONX_API_VERSION"): kw["version"] = os.getenv("WATSONX_API_VERSION")
        c = APIClient(Credentials(**kw)); c.set.default_project(_e("WATSONX_PROJECT_ID")); _C["client"] = c
    return _C["client"]

def _model(max_tokens, temp):
    from ibm_watsonx_ai.foundation_models import ModelInference
    from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as G
    mid = os.getenv("WATSONX_MODEL_ID", "ibm/granite-3-8b-instruct"); key = (mid, max_tokens, temp)
    if key not in _C:   # build once; re-creating ModelInference on every call is slow
        _C[key] = ModelInference(model_id=mid, api_client=_client(), params={G.MAX_NEW_TOKENS: max_tokens, G.TEMPERATURE: temp, G.REPETITION_PENALTY: 1.1})
    return _C[key]

REGIONS = {"us-south": "https://us-south.ml.cloud.ibm.com", "eu-de": "https://eu-de.ml.cloud.ibm.com", "eu-gb": "https://eu-gb.ml.cloud.ibm.com",
           "jp-tok": "https://jp-tok.ml.cloud.ibm.com", "au-syd": "https://au-syd.ml.cloud.ibm.com", "ca-tor": "https://ca-tor.ml.cloud.ibm.com"}

def detect_region():
    """Tries your API key + Project ID against every IBM region and reports where the project actually lives."""
    if not configured(): return None, NOT_CONFIGURED
    def work():
        from ibm_watsonx_ai import APIClient, Credentials
        tried = []
        for name, url in REGIONS.items():
            try:
                c = APIClient(Credentials(url=url, api_key=_e("IBM_API_KEY"))); c.set.default_project(_e("WATSONX_PROJECT_ID"))
                return {"region": name, "url": url, "tried": tried}, None
            except Exception as e:
                m = str(e); tried.append(name)
                if "api key" in m.lower() and ("invalid" in m.lower() or "not found" in m.lower()) or "bxnim" in m.lower() or "401" in m:
                    return None, "IBM rejected the API key itself (invalid/deleted/other account) — create a new key and update IBM_API_KEY."
        return None, ("The API key works but the Project ID was not found in any region (tried: " + ", ".join(tried) + "). Re-copy the ID from the watsonx.ai project → Manage → General, "
                      "and make sure the project was created with the same IBM Cloud account that owns this API key.")
    try: return _POOL.submit(work).result(timeout=100)
    except FutureTimeout: return None, "Timed out while checking regions — check your internet connection."
    except Exception as e: return None, "Region check failed: " + str(e)[:200]

def list_models():
    """Live list of foundation models available to your project/region — use one of these as WATSONX_MODEL_ID."""
    if not configured(): return None, NOT_CONFIGURED
    try: return sorted(m["model_id"] for m in _client().foundation_models.get_model_specs().get("resources", [])), None
    except Exception as e: print("[watsonx]", e); return None, "Could not list models: " + str(e)[:200]

def generate(system, user, max_tokens=450, temp=0.2):
    """Returns (text, error). Hard timeout so the UI never hangs; never fabricates output."""
    if not configured(): return None, NOT_CONFIGURED
    mid = os.getenv("WATSONX_MODEL_ID", "ibm/granite-3-8b-instruct"); limit = float(os.getenv("WATSONX_TIMEOUT", "60"))
    prompt = (f"<|start_of_role|>system<|end_of_role|>{system}<|end_of_text|>\n<|start_of_role|>user<|end_of_role|>{user}<|end_of_text|>\n<|start_of_role|>assistant<|end_of_role|>"
              if "granite-3" in mid else f"<|system|>\n{system}\n<|user|>\n{user}\n<|assistant|>\n")
    err = ""
    for attempt in range(2):
        try: return _POOL.submit(lambda: _model(max_tokens, temp).generate_text(prompt=prompt)).result(timeout=limit).strip(), None
        except FutureTimeout:
            print(f"[watsonx] timeout after {limit}s (model {mid})")
            return None, f"IBM watsonx.ai did not answer within {limit:.0f}s (model {mid}). The model may be unavailable or overloaded — open Settings → 'List available models' and set WATSONX_MODEL_ID in .env."
        except Exception as e:
            err = str(e)
            if "429" in err or "rate" in err.lower(): time.sleep(2 * (attempt + 1)); continue
            break
    print("[watsonx] error:", err[:500]); _C.pop((mid, max_tokens, temp), None)
    hint = f" Model '{mid}' may be unavailable for your project — use Settings → 'List available models'." if any(w in err.lower() for w in ("model", "not found", "not supported", "deprecated", "withdrawn")) else ""
    fix = _explain(err)
    return None, ("IBM watsonx.ai request failed. " + fix) if fix else "IBM watsonx.ai request failed: " + err[:250] + hint

def ask_json(system, user):
    t, err = generate(system + " Respond with ONLY one JSON object and nothing else.", user, 300, 0.1)
    if err: return None, err
    m = re.search(r"\{.*\}", t, re.S)
    try: return json.loads(m.group(0)), None
    except Exception: return None, "The AI returned an unreadable answer; please retry."

def classify(subject, desc):
    o, err = ask_json("You are a customer-support triage AI. Return JSON with keys: category (one of %s), sentiment (positive|neutral|negative), "
                      "frustrated (true|false), priority (Low|Medium|High|Critical), escalate (true|false), summary (one sentence)." % CATEGORIES,
                      f"Subject: {subject}\nMessage: {desc}")
    if err: return None, err
    o["category"] = o.get("category") if o.get("category") in CATEGORIES else "Other"
    o["sentiment"] = str(o.get("sentiment", "neutral")).lower()
    if o["sentiment"] not in ("positive", "neutral", "negative"): o["sentiment"] = "neutral"
    p = str(o.get("priority", "Medium")).capitalize(); o["priority"] = p if p in ("Low", "Medium", "High", "Critical") else "Medium"
    return o, None

def summarize(convo): return generate("You summarize customer support tickets in 2-3 short sentences: the problem, what was tried, and what is pending.", convo, 200)

# RAG: TF-IDF keyword retrieval over uploaded knowledge-base chunks (no external vector DB needed at this scale)
def _tok(s): return re.findall(r"[a-z0-9]{3,}", s.lower())

def retrieve(query, chunks, k=3):
    qs = set(_tok(query))
    if not qs or not chunks: return []
    toks = [Counter(_tok(c["text"])) for c in chunks]; df = Counter()
    for t in toks: df.update(t.keys())
    n = len(chunks); scored = []
    for c, t in zip(chunks, toks):
        s = sum(t[w] * math.log(1 + n / (1 + df[w])) for w in qs if w in t)
        if s > 0: scored.append((s, c))
    return [c for _, c in sorted(scored, key=lambda x: -x[0])[:k]]

def _ctx(chunks): return "\n\n".join(f"[{i+1}] ({c['title']}) {c['text']}" for i, c in enumerate(chunks))

def answer(question, chunks):
    if not chunks: return "I couldn't find anything about that in the knowledge base, so I won't guess. Upload or add a relevant article and ask again.", None
    return generate("You are ResolveIQ Copilot. Answer ONLY using the numbered context. If the context does not contain the answer, say so. "
                    "Cite sources like [1]. Never invent company policies, prices or deadlines.", f"Context:\n{_ctx(chunks)}\n\nQuestion: {question}", 400)

def draft_reply(convo, chunks):
    return generate("You write professional, empathetic customer-support replies for a human agent to review. Use ONLY the context for policies or timelines; "
                    "if the context is empty or silent, acknowledge the issue and say the team is checking — do not promise refunds or dates. Keep it under 120 words.",
                    f"Knowledge base context:\n{_ctx(chunks) or '(none)'}\n\nTicket conversation:\n{convo}\n\nWrite the reply:", 300, 0.4)

def insights(stats): return generate("You are a support-operations analyst. From the data, write 4 concise bullet-point business insights about recurring problems and recommended actions. Do not invent numbers.", stats, 300, 0.3)

"""ResolveIQ AI — Flask backend (NutriBot's Flask + SQLite stack; sessions with hashed passwords; RBAC; watsonx.ai via ai.py)."""
import os, re, json, sqlite3, secrets, time, smtplib
from datetime import datetime, timedelta
from functools import wraps
from email.message import EmailMessage
from flask import Flask, g, jsonify, redirect, render_template, request, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); load_dotenv(os.path.join(ROOT, ".env"))
import ai, seed as seedmod

DB = os.getenv("DATABASE_PATH", os.path.join(ROOT, "database", "resolveiq.db"))
app = Flask(__name__, template_folder=os.path.join(ROOT, "frontend", "templates"), static_folder=os.path.join(ROOT, "frontend", "static"))
app.secret_key = os.getenv("SECRET_KEY") or "dev-only-change-me"
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 7,
                  MAX_CONTENT_LENGTH=6 * 1024 * 1024, SEND_FILE_MAX_AGE_DEFAULT=0)
STAFF = ("admin", "manager", "agent"); MGR = ("admin", "manager")
STATUSES = ("Open", "In Progress", "Pending", "Resolved", "Closed"); PRIORITIES = ("Low", "Medium", "High", "Critical")
VERSION = "1.0"

def now(): return datetime.utcnow().replace(microsecond=0)
def ts(): return now().isoformat()
def P(s): return datetime.fromisoformat(s) if s else None
def tid(i): return f"INC-{10000 + i}"
def body(): return request.get_json(silent=True) or {}
def db():
    if "db" not in g: g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db
def q(sql, *a): return [dict(r) for r in db().execute(sql, a).fetchall()]
def one(sql, *a): r = db().execute(sql, a).fetchone(); return dict(r) if r else None
def run(sql, *a): c = db().execute(sql, a); db().commit(); return c.lastrowid
@app.teardown_appcontext
def _close(_):
    d = g.pop("db", None)
    if d: d.close()
@app.errorhandler(ValueError)
def _bad(e): return jsonify(error=str(e)), 400
@app.errorhandler(413)
def _big(e): return jsonify(error="File too large (max 6 MB)."), 413

def cur(): return one("select id,name,email,role,department_id from users where id=? and active=1", session.get("uid")) if session.get("uid") else None
def need(*roles):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            u = cur()
            if not u: return (jsonify(error="Please sign in"), 401) if request.path.startswith("/api/") else redirect("/login")
            if roles and u["role"] not in roles: return jsonify(error="You don't have permission to do that."), 403
            g.u = u; return f(*a, **k)
        return w
    return deco
def audit(action, detail=""): run("insert into audit(user_id,action,detail,created) values(?,?,?,?)", g.u["id"] if "u" in g else None, action, detail, ts())
def hist(t, action, detail): run("insert into history(ticket_id,user_id,action,detail,created) values(?,?,?,?,?)", t, g.u["id"], action, detail, ts())
def notify(text, ticket=None, kind="info"): run("insert into notifications(text,ticket_id,kind,created) values(?,?,?,?)", text, ticket, kind, ts())

# ── SLA ─────────────────────────────────────────────────────────
def sla(t):
    due, rb, n, cr = P(t["due_at"]), P(t["respond_by"]), now(), P(t["created"])
    if t["status"] in ("Resolved", "Closed"): return "Breached" if (due and P(t["resolved_at"]) and P(t["resolved_at"]) > due) else "On Track"
    if (due and n > due) or (rb and not t["first_response_at"] and n > rb): return "Breached"
    tot = (due - cr).total_seconds() if due and cr else 0
    return "At Risk" if tot > 0 and (n - cr).total_seconds() / tot >= .75 else "On Track"
def sla_dates(created, pri):
    r, d = seedmod.TARGETS[pri]; c = P(created); return (c + timedelta(hours=r)).isoformat(), (c + timedelta(hours=d)).isoformat()
def escalate():
    for t in q("select * from tickets where status not in ('Resolved','Closed')"):
        s = sla(t)
        if s != "On Track" and not one("select 1 from notifications where ticket_id=? and kind=?", t["id"], s):
            notify(f"SLA {s.lower()}: {tid(t['id'])} — {t['subject']}", t["id"], s)

# ── Pages & auth ────────────────────────────────────────────────
@app.route("/")
@need()
def home(): return render_template("index.html", v=VERSION)
@app.route("/login")
@app.route("/reset")
def login_page(): return redirect("/") if cur() and request.path == "/login" else render_template("login.html", v=VERSION)

@app.post("/api/register")
def register():
    d = body(); name = (d.get("name") or "").strip(); email = (d.get("email") or "").strip().lower()
    if len(name) < 2: raise ValueError("Please enter your full name.")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email): raise ValueError("Please enter a valid email address.")
    if len(d.get("password") or "") < 8: raise ValueError("Password must be at least 8 characters.")
    if d["password"] != d.get("confirm"): raise ValueError("Passwords do not match.")
    if one("select 1 from users where email=?", email): raise ValueError("An account with this email already exists.")
    session.clear(); session["uid"] = run("insert into users(name,email,pw,role,created) values(?,?,?,'customer',?)", name, email, generate_password_hash(d["password"]), ts())
    session.permanent = True; return jsonify(ok=True)

@app.post("/api/login")
def login():
    d = body(); u = one("select * from users where email=? and active=1", (d.get("email") or "").strip().lower())
    if not u or not check_password_hash(u["pw"], d.get("password") or ""): raise ValueError("Incorrect email or password.")
    session.clear(); session["uid"] = u["id"]; session.permanent = bool(d.get("remember")); g.u = u; audit("login"); return jsonify(ok=True)

@app.route("/logout")
def logout(): session.clear(); return redirect("/login")

@app.post("/api/forgot")
def forgot():
    email = (body().get("email") or "").strip().lower(); u = one("select id from users where email=?", email)
    if u:
        tok = secrets.token_urlsafe(32); run("insert into resets values(?,?,?)", tok, u["id"], time.time() + 3600); link = request.host_url + "reset?token=" + tok
        if os.getenv("SMTP_HOST"):
            try:
                m = EmailMessage(); m["Subject"] = "ResolveIQ AI password reset"; m["To"] = email; m["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER"); m.set_content("Reset your password (valid 1 hour): " + link)
                with smtplib.SMTP(os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT", 587))) as s: s.starttls(); s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASS")); s.send_message(m)
            except Exception as e: print("[smtp]", e)
        else: print("\n[PASSWORD RESET LINK — SMTP not configured]", link, "\n")
    return jsonify(ok=True)

@app.post("/api/reset")
def reset():
    d = body(); r = one("select * from resets where token=?", d.get("token") or "")
    if not r or r["exp"] < time.time(): raise ValueError("This reset link is invalid or expired.")
    if len(d.get("password") or "") < 8: raise ValueError("Password must be at least 8 characters.")
    if d["password"] != d.get("confirm"): raise ValueError("Passwords do not match.")
    run("update users set pw=? where id=?", generate_password_hash(d["password"]), r["user_id"]); run("delete from resets where user_id=?", r["user_id"]); return jsonify(ok=True)

@app.get("/api/me")
@need()
def me():
    pid = ai._e("WATSONX_PROJECT_ID")
    return jsonify(user=g.u, ai=ai.configured(), model=ai._e("WATSONX_MODEL_ID", "ibm/granite-3-8b-instruct"), url=ai._e("WATSONX_URL", "https://us-south.ml.cloud.ibm.com"), project=(pid[:8] + "…") if pid else "not set")

@app.post("/api/me/profile")
@need()
def profile():
    d = body(); name = (d.get("name") or "").strip()
    if len(name) < 2: raise ValueError("Please enter your name.")
    if d.get("new_password"):
        u = one("select pw from users where id=?", g.u["id"])
        if not check_password_hash(u["pw"], d.get("current_password") or ""): raise ValueError("Current password is incorrect.")
        if len(d["new_password"]) < 8: raise ValueError("New password must be at least 8 characters.")
        run("update users set pw=? where id=?", generate_password_hash(d["new_password"]), g.u["id"])
    run("update users set name=? where id=?", name, g.u["id"]); audit("profile_update"); return jsonify(ok=True)

# ── Tickets ─────────────────────────────────────────────────────
BASE = ("select t.*, c.name cname, c.email cemail, a.name aname, d.name dname from tickets t left join users c on c.id=t.customer_id "
        "left join users a on a.id=t.assignee_id left join departments d on d.id=t.department_id")
def enrich(t): t["tid"] = tid(t["id"]); t["sla"] = sla(t); return t
def get_ticket(i):
    t = one(BASE + " where t.id=?", i)
    return t if t and not (g.u["role"] == "customer" and t["customer_id"] != g.u["id"]) else None

@app.get("/api/tickets")
@need()
def tickets():
    a = request.args; w, p = [], []
    if g.u["role"] == "customer": w.append("t.customer_id=?"); p.append(g.u["id"])
    elif a.get("scope") == "mine": w.append("t.assignee_id=?"); p.append(g.u["id"])
    elif a.get("scope") == "unassigned": w.append("t.assignee_id is null")
    for k in ("status", "priority", "category"):
        if a.get(k): w.append(f"t.{k}=?"); p.append(a[k])
    if a.get("customer"): w.append("t.customer_id=?"); p.append(int(a["customer"]))
    if a.get("q"): w.append("(t.subject like ? or t.description like ? or c.name like ? or ('INC-'||(10000+t.id)) like ?)"); p += [f"%{a['q']}%"] * 4
    sql = BASE + (" where " + " and ".join(w) if w else "") + " order by t.updated desc limit ?"
    return jsonify([enrich(t) for t in q(sql, *p, min(int(a.get("limit", 100)), 300))])

@app.post("/api/tickets")
@need()
def ticket_new():
    d = body(); u = g.u; subj = (d.get("subject") or "").strip(); desc = (d.get("description") or "").strip()
    if len(subj) < 4: raise ValueError("Please enter a subject (at least 4 characters).")
    if len(desc) < 10: raise ValueError("Please describe the issue (at least 10 characters).")
    if u["role"] == "customer": cid = u["id"]
    else:
        email = (d.get("customer_email") or "").strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email): raise ValueError("Enter the customer's email address.")
        c = one("select id from users where email=?", email)
        cid = c["id"] if c else run("insert into users(name,email,pw,role,created) values(?,?,?,'customer',?)", (d.get("customer_name") or email.split("@")[0]).strip(), email, generate_password_hash(secrets.token_hex(16)), ts())
    res, err = ai.classify(subj, desc)
    pri = d.get("priority") if d.get("priority") in PRIORITIES and u["role"] != "customer" else (res["priority"] if res else "Medium")
    cat = res["category"] if res else None; dep = one("select id from departments where name=?", seedmod.CAT_DEPT.get(cat, "General"))
    n = ts(); rb, due = sla_dates(n, pri)
    i = run("insert into tickets(subject,description,customer_id,priority,category,sentiment,ai_summary,department_id,created,updated,respond_by,due_at) values(?,?,?,?,?,?,?,?,?,?,?,?)",
            subj, desc, cid, pri, cat, res and res["sentiment"], res and res.get("summary"), dep and dep["id"], n, n, rb, due)
    hist(i, "created", "Ticket created")
    if res: hist(i, "ai_classify", f"AI: {cat}, {res['sentiment']} sentiment, suggested priority {res['priority']}" + (" — escalation recommended" if res.get("escalate") in (True, "true") else ""))
    if pri in ("High", "Critical") or (res and res.get("escalate") in (True, "true")): notify(f"New {pri} ticket {tid(i)}: {subj}", i, "new")
    audit("ticket_create", tid(i)); return jsonify(id=i, tid=tid(i), ai_error=err)

@app.get("/api/tickets/<int:i>")
@need()
def ticket_get(i):
    t = get_ticket(i)
    if not t: return jsonify(error="Ticket not found"), 404
    cm = q("select c.*,u.name uname,u.role urole from comments c join users u on u.id=c.user_id where ticket_id=? order by c.id", i)
    if g.u["role"] == "customer": cm = [c for c in cm if not c["internal"]]
    return jsonify(ticket=enrich(t), comments=cm, history=q("select h.*,u.name uname from history h left join users u on u.id=h.user_id where ticket_id=? order by h.id desc", i) if g.u["role"] != "customer" else [])

@app.patch("/api/tickets/<int:i>")
@need(*STAFF)
def ticket_patch(i):
    t = one("select * from tickets where id=?", i)
    if not t: return jsonify(error="Ticket not found"), 404
    d = body(); sets = {}
    if "status" in d:
        if d["status"] not in STATUSES: raise ValueError("Invalid status.")
        sets["status"] = d["status"]; sets["resolved_at"] = ts() if d["status"] in ("Resolved", "Closed") else None
    if "priority" in d:
        if d["priority"] not in PRIORITIES: raise ValueError("Invalid priority.")
        sets["priority"] = d["priority"]; sets["respond_by"], sets["due_at"] = sla_dates(t["created"], d["priority"])
    for k in ("assignee_id", "department_id"):
        if k in d:
            if g.u["role"] not in MGR: return jsonify(error="Only managers can change assignment."), 403
            v = d[k] or None
            if v and not one("select 1 from users where id=? and role in ('agent','manager','admin')" if k == "assignee_id" else "select 1 from departments where id=?", int(v)): raise ValueError("Unknown assignee or department.")
            sets[k] = int(v) if v else None
    for k, v in sets.items():
        if k not in ("resolved_at", "respond_by", "due_at") and t[k] != v: hist(i, k, f"{k.replace('_id','')}: {t[k] or '—'} → {v or '—'}")
    if sets:
        sets["updated"] = ts(); run(f"update tickets set {','.join(k + '=?' for k in sets)} where id=?", *sets.values(), i); audit("ticket_update", tid(i))
    return jsonify(ok=True)

@app.post("/api/tickets/<int:i>/comments")
@need()
def comment(i):
    t = get_ticket(i); b = (body().get("body") or "").strip()
    if not t: return jsonify(error="Ticket not found"), 404
    if len(b) < 2: raise ValueError("Please write a comment.")
    internal = 1 if body().get("internal") and g.u["role"] != "customer" else 0
    run("insert into comments(ticket_id,user_id,body,internal,created) values(?,?,?,?,?)", i, g.u["id"], b, internal, ts())
    if g.u["role"] != "customer" and not internal and not t["first_response_at"]: run("update tickets set first_response_at=? where id=?", ts(), i)
    run("update tickets set updated=? where id=?", ts(), i); hist(i, "comment", "Internal note added" if internal else "Reply added"); return jsonify(ok=True)

# ── AI on tickets & Copilot ─────────────────────────────────────
def chunks(): return q("select k.id,k.text,k.doc_id,d.title from kb_chunks k join kb_docs d on d.id=k.doc_id")
def srcs(cs): return [{"doc_id": c["doc_id"], "title": c["title"], "snippet": c["text"][:140]} for c in {c["doc_id"]: c for c in cs}.values()]
def convo(t):
    L = [f"Subject: {t['subject']}", f"Customer ({t['cname']}): {t['description']}"]
    for c in q("select c.body,c.internal,u.name,u.role from comments c join users u on u.id=c.user_id where ticket_id=? order by c.id", t["id"]):
        L.append(f"{'Customer' if c['role'] == 'customer' else 'Agent'}{' (internal note)' if c['internal'] else ''} {c['name']}: {c['body']}")
    return "\n".join(L)
def ai_summary(t):
    txt, err = ai.summarize(convo(t))
    if txt: run("update tickets set ai_summary=? where id=?", txt, t["id"]); hist(t["id"], "ai_summarize", "AI summary generated")
    return txt, err
def ai_reply(t):
    cs = ai.retrieve(t["subject"] + " " + t["description"], chunks(), 3); txt, err = ai.draft_reply(convo(t), cs)
    if txt: hist(t["id"], "ai_reply", "AI reply draft generated (pending agent review)")
    return txt, err, srcs(cs)

@app.post("/api/tickets/<int:i>/ai/<action>")
@need(*STAFF)
def ticket_ai(i, action):
    t = get_ticket(i)
    if not t: return jsonify(error="Ticket not found"), 404
    if action == "route":
        dn = seedmod.CAT_DEPT.get(t["category"], "General"); dep = one("select id from departments where name=?", dn)
        ag = q("select u.id,u.name,(select count(*) from tickets x where x.assignee_id=u.id and x.status not in ('Resolved','Closed')) load from users u where u.role='agent' and u.active=1 and u.department_id=? order by load", dep["id"])
        return jsonify(department=dn, department_id=dep["id"], agent=ag[0] if ag else None, reason=f"Category '{t['category'] or 'Other'}' maps to {dn}; priority {t['priority']}; " + (f"{ag[0]['name']} has the lowest open workload ({ag[0]['load']})." if ag else "no active agent in this department."))
    if action == "classify":
        r, err = ai.classify(t["subject"], t["description"])
        if r: run("update tickets set category=?,sentiment=?,ai_summary=coalesce(ai_summary,?) where id=?", r["category"], r["sentiment"], r.get("summary"), i); hist(i, "ai_classify", f"AI: {r['category']}, {r['sentiment']}, suggested priority {r['priority']}")
        return (jsonify(error=err), 503) if err else jsonify(result=r)
    if action == "summarize": txt, err = ai_summary(t); return (jsonify(error=err), 503) if err else jsonify(summary=txt)
    if action == "reply": txt, err, s = ai_reply(t); return (jsonify(error=err), 503) if err else jsonify(reply=txt, sources=s)
    return jsonify(error="Unknown action"), 404

@app.post("/api/copilot")
@need(*STAFF)
def copilot():
    d = body(); m = (d.get("message") or "").strip(); mode = d.get("mode", "ask"); t = get_ticket(int(d["ticket_id"])) if d.get("ticket_id") else None; s = []
    if mode in ("summarize", "reply"):
        if not t: raise ValueError("Select a ticket first.")
        label = f"{'Summarize' if mode == 'summarize' else 'Suggest a reply for'} ticket #{tid(t['id'])}"
        if mode == "summarize": txt, err = ai_summary(t)
        else: txt, err, s = ai_reply(t)
    else:
        if len(m) < 2: raise ValueError("Please type a question.")
        label = m; cs = ai.retrieve(m, chunks(), 3); txt, err = ai.answer(m, cs); s = srcs(cs)
    if err: return jsonify(error=err), 503
    run("insert into copilot_chats(user_id,role,content,created) values(?,?,?,?)", g.u["id"], "user", label, ts())
    run("insert into copilot_chats(user_id,role,content,sources,created) values(?,?,?,?,?)", g.u["id"], "assistant", txt, json.dumps(s), ts())
    return jsonify(reply=txt, sources=s, mode=mode)

@app.get("/api/copilot/history")
@need(*STAFF)
def copilot_hist(): return jsonify(q("select role,content,sources from copilot_chats where user_id=? order by id desc limit 30", g.u["id"])[::-1])

# ── Dashboard / SLA / analytics ─────────────────────────────────
def days(n): t = now().date(); return [(t - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]
def hrs(t): return (P(t["first_response_at"]) - P(t["created"])).total_seconds() / 3600

@app.get("/api/dashboard")
@need(*STAFF)
def dashboard():
    escalate(); T = q("select * from tickets"); n = now(); D = days(7); isopen = lambda t: t["status"] not in ("Resolved", "Closed"); done = lambda t: not isopen(t)
    per = lambda f, k: [sum(1 for t in T if f(t) and (t[k] or "")[:10] == d) for d in D]
    win = lambda f, k, a, b: [t for t in T if f(t) and t[k] and n - timedelta(days=b) < P(t[k]) <= n - timedelta(days=a)]
    def delta(f, k): a, b = len(win(f, k, 0, 7)), len(win(f, k, 7, 14)); return round((a - b) / b * 100, 1) if b else None
    def avg(a, b): x = [hrs(t) for t in win(lambda t: t["first_response_at"], "created", a, b)]; return sum(x) / len(x) if x else 0
    ra, rb = avg(0, 7), avg(7, 14); st = {s: sum(1 for t in T if t["status"] == s) for s in STATUSES}; sl = {"On Track": 0, "At Risk": 0, "Breached": 0}
    for t in T: sl[sla(t)] += 1
    return jsonify(
        total=len(T), open=sum(isopen(t) for t in T), resolved=sum(done(t) for t in T), avg_response_h=round(ra or avg(0, 30), 2),
        deltas={"total": delta(lambda t: 1, "created"), "open": delta(isopen, "created"), "resolved": delta(done, "resolved_at"), "resp": round((ra - rb) / rb * 100, 1) if rb else None},
        spark={"total": per(lambda t: 1, "created"), "open": per(isopen, "created"), "resolved": per(done, "resolved_at"),
               "resp": [round(sum(hrs(t) for t in T if t["first_response_at"] and t["created"][:10] == d) / max(1, sum(1 for t in T if t["first_response_at"] and t["created"][:10] == d)), 2) for d in D]},
        days=D, created_per_day=per(lambda t: 1, "created"), status=st, sla=sl,
        sla_at_risk=sum(1 for t in T if isopen(t) and sla(t) == "At Risk"),
        ai_suggestions=one("select count(*) c from history where action like 'ai_%'")["c"],
        ai_resolved=one("select count(distinct t.id) c from tickets t join history h on h.ticket_id=t.id where t.status in ('Resolved','Closed') and h.action like 'ai_%'")["c"],
        activity=[{**h, "tid": tid(h["ticket_id"])} for h in q("select h.*,u.name uname from history h left join users u on u.id=h.user_id order by h.id desc limit 6")],
        kb=q("select id,title,category,substr(content,1,70) snippet from kb_docs order by id desc limit 4"))

@app.get("/api/sla")
@need(*STAFF)
def sla_page():
    escalate(); T = [enrich(t) for t in q(BASE + " order by t.due_at")]; op = [t for t in T if t["status"] not in ("Resolved", "Closed")]
    dn = [t for t in T if t["status"] in ("Resolved", "Closed")]
    return jsonify(counts={s: sum(1 for t in T if t["sla"] == s) for s in ("On Track", "At Risk", "Breached")}, compliance=round(100 * sum(1 for t in dn if t["sla"] == "On Track") / len(dn), 1) if dn else None,
                   targets=seedmod.TARGETS, tickets=[t for t in op if t["sla"] != "On Track"])

@app.get("/api/analytics")
@need(*MGR)
def analytics():
    n = min(int(request.args.get("days", 7)), 90); D = days(n); T = [t for t in q("select * from tickets") if t["created"][:10] >= D[0]]
    dn = [t for t in T if t["status"] in ("Resolved", "Closed")]; x = [hrs(t) for t in T if t["first_response_at"]]
    rt = [(P(t["resolved_at"]) - P(t["created"])).total_seconds() / 3600 for t in dn if t["resolved_at"]]
    agents = q("select u.id,u.name,d.name dept from users u left join departments d on d.id=u.department_id where u.role in ('agent','manager') and u.active=1")
    for a in agents:
        m = [t for t in q("select * from tickets where assignee_id=?", a["id"]) if t["created"][:10] >= D[0]]; r = [t for t in m if t["status"] in ("Resolved", "Closed")]
        a.update(assigned=len(m), resolved=len(r), open=len(m) - len(r), breached=sum(1 for t in m if sla(t) == "Breached"))
    return jsonify(days=D, created=[sum(1 for t in T if t["created"][:10] == d) for d in D], resolved=[sum(1 for t in dn if (t["resolved_at"] or "")[:10] == d) for d in D],
                   total=len(T), resolution_rate=round(100 * len(dn) / len(T), 1) if T else 0, avg_response_h=round(sum(x) / len(x), 2) if x else 0, avg_resolution_h=round(sum(rt) / len(rt), 1) if rt else 0,
                   priority={p: sum(1 for t in T if t["priority"] == p) for p in PRIORITIES}, category=_count(T, "category"),
                   departments=[{"name": d["name"], "total": sum(1 for t in T if t["department_id"] == d["id"]), "resolved": sum(1 for t in dn if t["department_id"] == d["id"])} for d in q("select * from departments")], agents=agents)
def _count(T, k):
    o = {}
    for t in T: o[t[k] or "Unclassified"] = o.get(t[k] or "Unclassified", 0) + 1
    return o

@app.post("/api/insights")
@need(*MGR)
def insights():
    T = [t for t in q("select * from tickets order by id desc limit 200") if t["created"][:10] >= days(30)[0]]
    if not T: raise ValueError("No tickets in the last 30 days to analyse.")
    txt, err = ai.insights(f"Tickets (30 days): {len(T)}\nBy category: {_count(T, 'category')}\nBy sentiment: {_count(T, 'sentiment')}\nBy priority: {_count(T, 'priority')}\nRecent subjects: " + "; ".join(t["subject"] for t in T[:25]))
    return (jsonify(error=err), 503) if err else jsonify(insights=txt)

# ── Customers, KB, team, settings, notifications ────────────────
@app.get("/api/customers")
@need(*STAFF)
def customers():
    s = f"%{request.args.get('q', '')}%"
    return jsonify(q("select u.id,u.name,u.email,u.created,(select count(*) from tickets t where t.customer_id=u.id) total,(select count(*) from tickets t where t.customer_id=u.id and t.status not in ('Resolved','Closed')) open,"
                     "(select max(updated) from tickets t where t.customer_id=u.id) last_activity from users u where u.role='customer' and (u.name like ? or u.email like ?) order by last_activity desc", s, s))

def add_doc(title, cat, kind, text, fname=None):
    i = run("insert into kb_docs(title,category,kind,content,filename,uploaded_by,created) values(?,?,?,?,?,?,?)", title, cat, kind, text, fname, g.u["id"], ts())
    for c in seedmod.chunk(text): run("insert into kb_chunks(doc_id,text) values(?,?)", i, c)
    audit("kb_add", title); return i

@app.get("/api/kb")
@need(*STAFF)
def kb_list():
    s = request.args.get("q", "").strip(); cat = request.args.get("category")
    if s:
        cs = ai.retrieve(s, chunks(), 8); return jsonify([{"id": c["doc_id"], "title": c["title"], "snippet": c["text"][:160], "category": ""} for c in {c["doc_id"]: c for c in cs}.values()])
    return jsonify(q("select id,title,category,kind,filename,is_demo,created,substr(content,1,90) snippet from kb_docs" + (" where category=?" if cat else "") + " order by id desc", *([cat] if cat else [])))

@app.post("/api/kb/upload")
@need(*MGR)
def kb_upload():
    f = request.files.get("file")
    if not f or not f.filename: raise ValueError("Choose a PDF or TXT file.")
    ext = f.filename.rsplit(".", 1)[-1].lower(); name = secure_filename(f.filename)
    if ext not in ("pdf", "txt"): raise ValueError("Only PDF and TXT files are supported.")
    path = os.path.join(ROOT, "uploads", "kb", secrets.token_hex(4) + "_" + name); f.save(path)
    if ext == "txt": text = open(path, encoding="utf-8", errors="ignore").read()
    else:
        try:
            from pypdf import PdfReader; text = "\n\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
        except Exception as e: raise ValueError("Couldn't read that PDF: " + str(e)[:80])
    if len(text.strip()) < 20: raise ValueError("No readable text found (scanned PDFs need OCR).")
    return jsonify(id=add_doc((request.form.get("title") or name.rsplit(".", 1)[0]).strip(), request.form.get("category") or "General", "file", text, name))

@app.post("/api/kb/faq")
@need(*MGR)
def kb_faq():
    d = body(); t = (d.get("title") or "").strip(); a = (d.get("content") or "").strip()
    if len(t) < 4 or len(a) < 10: raise ValueError("Enter a question/title and an answer.")
    return jsonify(id=add_doc(t, (d.get("category") or "FAQ").strip(), "faq", a))

@app.delete("/api/kb/<int:i>")
@need(*MGR)
def kb_del(i): run("delete from kb_chunks where doc_id=?", i); run("delete from kb_docs where id=?", i); audit("kb_delete", str(i)); return jsonify(ok=True)

@app.get("/api/team")
@need(*MGR)
def team():
    return jsonify(users=q("select u.id,u.name,u.email,u.role,u.active,u.is_demo,u.department_id,d.name dept,(select count(*) from tickets t where t.assignee_id=u.id and t.status not in ('Resolved','Closed')) open,"
                           "(select count(*) from tickets t where t.assignee_id=u.id and t.status in ('Resolved','Closed')) resolved from users u left join departments d on d.id=u.department_id where u.role!='customer' order by u.role,u.name"),
                   departments=q("select d.*,(select count(*) from users u where u.department_id=d.id and u.role!='customer') members,(select count(*) from tickets t where t.department_id=d.id and t.status not in ('Resolved','Closed')) open from departments d"))

@app.patch("/api/team/<int:i>")
@need("admin")
def team_patch(i):
    d = body(); u = one("select * from users where id=?", i)
    if not u: return jsonify(error="User not found"), 404
    if i == g.u["id"] and (d.get("role") not in (None, "admin") or d.get("active") == 0): raise ValueError("You can't demote or deactivate yourself.")
    if "role" in d:
        if d["role"] not in ("admin", "manager", "agent", "customer"): raise ValueError("Invalid role.")
        run("update users set role=? where id=?", d["role"], i)
    if "department_id" in d: run("update users set department_id=? where id=?", d["department_id"] or None, i)
    if "active" in d: run("update users set active=? where id=?", 1 if d["active"] else 0, i)
    audit("user_update", f"{u['email']}: {d}"); return jsonify(ok=True)

@app.get("/api/audit")
@need(*MGR)
def audit_log(): return jsonify(q("select a.*,u.name uname from audit a left join users u on u.id=a.user_id order by a.id desc limit 150"))

@app.post("/api/ai/test")
@need(*MGR)
def ai_test():
    t, err = ai.generate("You are a connectivity test.", "Reply with exactly: OK", 10, 0.0); audit("ai_test", "ok" if t else "failed")
    return (jsonify(error=err), 503) if err else jsonify(reply=t, model=os.getenv("WATSONX_MODEL_ID", "ibm/granite-3-8b-instruct"))

@app.post("/api/ai/detect-region")
@need(*MGR)
def ai_region():
    r, err = ai.detect_region(); audit("ai_detect_region", "ok" if r else "failed"); return (jsonify(error=err), 503) if err else jsonify(**r)

@app.get("/api/ai/models")
@need(*MGR)
def ai_models():
    m, err = ai.list_models(); return (jsonify(error=err), 503) if err else jsonify(models=m, current=os.getenv("WATSONX_MODEL_ID", "ibm/granite-3-8b-instruct"))

@app.post("/api/demo/clear")
@need("admin")
def demo_clear():
    ids = "(select id from tickets where is_demo=1)"
    for tb in ("comments", "history"): run(f"delete from {tb} where ticket_id in {ids}")
    run("delete from notifications where ticket_id in " + ids); run("delete from tickets where is_demo=1")
    run("delete from kb_chunks where doc_id in (select id from kb_docs where is_demo=1)"); run("delete from kb_docs where is_demo=1")
    run("update tickets set assignee_id=null where assignee_id in (select id from users where is_demo=1)")
    run("delete from users where is_demo=1"); audit("demo_clear"); return jsonify(ok=True)

@app.get("/api/notifications")
@need(*STAFF)
def notifs():
    last = one("select last_notif from users where id=?", g.u["id"])["last_notif"]; items = q("select * from notifications order by id desc limit 15")
    return jsonify(items=items, unread=sum(1 for n in items if n["id"] > last))
@app.post("/api/notifications/read")
@need(*STAFF)
def notifs_read(): run("update users set last_notif=(select coalesce(max(id),0) from notifications) where id=?", g.u["id"]); return jsonify(ok=True)

def init_db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    with sqlite3.connect(DB) as c: c.executescript(open(os.path.join(ROOT, "database", "schema.sql")).read())
    seedmod.seed(DB)
init_db()
if __name__ == "__main__":
    print(f"ResolveIQ AI v{VERSION} — http://localhost:{os.getenv('PORT', 5000)}  (watsonx.ai {'configured' if ai.configured() else 'NOT configured'})")
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")

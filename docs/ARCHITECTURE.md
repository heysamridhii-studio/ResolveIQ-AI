Browser (vanilla JS SPA, Chart.js) → Flask REST (session auth, RBAC decorator `need(...)`) → SQLite (`database/schema.sql`) and `ai.py` → IBM watsonx.ai (ModelInference.generate_text).
RAG: KB upload/FAQ → text → ~800-char chunks (`kb_chunks`) → TF-IDF retrieval → grounded prompt with numbered sources → answer + source chips.
SLA: targets per priority (Critical 1h/4h, High 4h/24h, Medium 8h/48h, Low 24h/96h response/resolution); At Risk = ≥75% of resolution window elapsed; Breached = past due or no first reply by deadline.

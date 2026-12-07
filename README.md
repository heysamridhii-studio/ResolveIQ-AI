# ResolveIQ AI — Enterprise Customer Support & Intelligence Platform
*Every customer query deserves an intelligent resolution.* · Powered by IBM watsonx.ai

Built on your NutriBot foundation: **Flask + SQLite + vanilla JS + Chart.js**, with the same watsonx client pattern (`APIClient` → default project → `ModelInference`), rewritten as a support-specific service in `backend/ai.py`.

## Run
- **Windows:** double-click `run.bat` · **macOS/Linux:** `./run.sh`
- Open http://localhost:5000 → sign in as **admin@resolveiq.local / ChangeMe123!** (change it in `.env` *before first run*, or in Settings).
- Manual: `python -m venv venv`, activate, `pip install -r requirements.txt`, `python backend/app.py`.

## Demo accounts (seeded, flagged `is_demo`; password `Demo@1234`)
`manager@resolveiq.demo` (Support Manager) · `neha@resolveiq.demo` (Agent, Billing) · `rohit@example.com` (Customer).
Remove all demo tickets/users/articles any time: **Settings → Remove demo data** (admin). Set `SEED_DEMO=false` for a clean install.
The demo knowledge-base articles contain placeholder policies — replace them with your own.

## IBM watsonx.ai
Set `IBM_API_KEY`, `WATSONX_PROJECT_ID`, `WATSONX_URL`, `WATSONX_MODEL_ID` (+ optional `WATSONX_API_VERSION`) in `.env` — see `.env.example` for how to obtain them. Then **Settings → Test IBM connection**.
Used for: ticket classification + sentiment + priority suggestion (on ticket creation), ticket summarization, reply drafting (agent edits before sending), Copilot Q&A with **RAG** (TF-IDF retrieval over uploaded KB chunks, answers cite source documents, and no model call is made when nothing relevant is found), AI insights.
If the service is unreachable, you get a clear error — never invented output. Token exchange/refresh is handled by the IBM SDK; calls are server-side only.
`granite-13b-chat-v2` and `granite-3-*` prompt formats are handled automatically.

## Roles
| Role | Can |
|---|---|
| Customer | create tickets, see/comment on own tickets |
| Agent | all tickets, change status/priority, reply, internal notes, AI tools, Copilot, KB read |
| Manager | + assign/route, KB upload/FAQ/delete, analytics, reports, insights, team, audit |
| Super Admin | + change roles/departments/active, remove demo data. Self-registration creates Customers only. |

## Structure
`backend/` (app.py routes+RBAC, ai.py watsonx+RAG, seed.py) · `database/schema.sql` · `frontend/` (templates, static) · `uploads/kb/` · `docs/`

## Honest limitations
- Stack kept as Flask/SQLite/vanilla JS (not React/TS/Node/PostgreSQL/Socket.IO); sessions instead of JWT; notifications poll every 30 s.
- SLA escalation alerts are generated when the dashboard/SLA page is loaded (no background scheduler).
- Smart routing is rule-based (category → department → least-loaded agent); the category comes from watsonx.
- No ticket attachments, no customer-satisfaction (CSAT) collection, no vector database, no scanned-PDF OCR.
- Not browser-tested in the build environment; backend routes were tested with Flask's test client. IBM connectivity must be verified with your credentials.
- For production: `gunicorn --chdir backend app:app`, HTTPS, strong `SECRET_KEY`, rotate the IBM key that was in NutriBot's `_env.example`.

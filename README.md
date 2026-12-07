# ResolveIQ AI
### Enterprise Customer Support & Intelligence Platform

**Every customer query deserves an intelligent resolution.**

Powered by **IBM watsonx.ai**

ResolveIQ AI is an intelligent customer support and ticket management platform designed to streamline customer service operations through AI-powered automation, smart ticket classification, sentiment analysis, knowledge-based assistance, and actionable analytics.

Built on a lightweight yet extensible architecture using **Flask, SQLite, Vanilla JavaScript, Chart.js, and IBM watsonx.ai**, ResolveIQ AI brings customer support workflows and AI-driven intelligence together in a unified platform.

---

## Key Features

### 1. AI-Powered Ticket Intelligence
- Automatic ticket classification and categorization.
- AI-driven sentiment analysis.
- Intelligent priority recommendations.
- Automated ticket summarization.
- AI-assisted response drafting with agent review.

### 2. Intelligent Ticket Management
- Centralized ticket management dashboard.
- Ticket assignment and department-based routing.
- Status and priority management.
- Internal notes and customer-facing replies.
- Individual ticket tracking and conversation history.

### 3. AI Knowledge Copilot
- AI-powered knowledge-base question answering.
- Retrieval-Augmented Generation (RAG).
- TF-IDF-based document retrieval.
- Source-based answers with document citations.
- Prevents unsupported AI responses by avoiding model calls when relevant knowledge cannot be retrieved.

### 4. Analytics & Intelligence
- Support performance dashboards.
- Ticket and workload analytics.
- SLA monitoring and escalation alerts.
- AI-generated operational insights.
- Reports and team performance monitoring.

### 5. Enterprise Access Management
- Role-Based Access Control (RBAC).
- Department and agent management.
- Administrative settings and audit logs.
- Secure server-side AI integration.
- Controlled access to customer and support information.

---

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Database | SQLite |
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Data Visualization | Chart.js |
| AI Integration | IBM watsonx.ai |
| AI Framework | IBM watsonx.ai Python SDK |
| Knowledge Retrieval | TF-IDF |
| Architecture | Client-Server |
| Authentication | Session-Based Authentication |
| Authorization | Role-Based Access Control |

---

## Project Architecture

```text
ResolveIQ-AI/
│
├── backend/
│   ├── app.py              # Application routes and RBAC
│   ├── ai.py               # watsonx.ai integration and RAG
│   └── seed.py             # Database initialization and demo data
│
├── database/
│   └── schema.sql          # Database schema
│
├── frontend/
│   ├── templates/          # HTML templates
│   └── static/
│       ├── css/            # Stylesheets
│       ├── js/             # Frontend scripts
│       └── assets/         # Static assets
│
├── uploads/
│   └── kb/                 # Uploaded knowledge-base documents
│
├── docs/                   # Project documentation
│
├── .env.example            # Environment configuration template
├── requirements.txt        # Python dependencies
├── run.bat                 # Windows startup script
└── run.sh                  # macOS/Linux startup script
```

---

## Installation & Setup

### Prerequisites

- Python 3.10+
- pip package manager
- IBM watsonx.ai credentials (for AI features)

### Step 1: Clone the Repository

```bash
git clone <repository-url>
cd ResolveIQ-AI
```

### Step 2: Create a Virtual Environment

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

**macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Configure Environment Variables

Create a `.env` file using `.env.example` as a template.

Configure the following:

```env
IBM_API_KEY=your_ibm_api_key
WATSONX_PROJECT_ID=your_project_id
WATSONX_URL=your_watsonx_url
WATSONX_MODEL_ID=your_model_id
WATSONX_API_VERSION=your_api_version
```

Configure your application secret and initial administrator credentials as documented in `.env.example`.

**Important:** Never commit your `.env` file or expose API credentials in frontend code or public repositories.

### Step 5: Run the Application

**Windows:**
```bash
run.bat
```

**macOS/Linux:**
```bash
chmod +x run.sh
./run.sh
```

Alternatively, start manually:

```bash
python backend/app.py
```

### Step 6: Access the Platform

Open your browser and navigate to:

http://localhost:5000

Sign in using the administrator credentials configured before the first application run.

---

## IBM watsonx.ai Integration

ResolveIQ AI integrates IBM watsonx.ai to provide intelligent customer support capabilities.

The integration follows the IBM SDK client workflow:

**APIClient → Default Project → ModelInference**

The AI service is implemented separately in `backend/ai.py`, keeping AI processing independent of application routes.

### AI Capabilities

| AI Capability | Application |
|---|---|
| Ticket Classification | Automatically identifies ticket categories |
| Sentiment Analysis | Evaluates customer sentiment |
| Priority Suggestion | Recommends ticket priority |
| Ticket Summarization | Generates concise ticket summaries |
| Reply Drafting | Assists agents in composing responses |
| Knowledge Copilot | Answers questions using retrieved documents |
| AI Insights | Provides operational intelligence |

### RAG-Based Knowledge Retrieval

The Knowledge Copilot uses a Retrieval-Augmented Generation (RAG) approach:

1. Knowledge-base documents are uploaded.
2. Documents are divided into smaller text chunks.
3. TF-IDF is used to identify relevant content.
4. Relevant chunks are retrieved for the user's question.
5. IBM watsonx.ai generates an answer grounded in the retrieved information.
6. Source documents are cited in the response.

If relevant information is unavailable, the system avoids making an unsupported model-generated answer.

### Supported Model Formats

The integration automatically handles prompt formatting for:

- `granite-13b-chat-v2`
- `granite-3-*` models

IBM authentication and token refresh are managed through the IBM SDK. All model requests are executed server-side.

**Configuration Verification:** After adding valid IBM credentials, navigate to **Settings → Test IBM Connection** to verify connectivity.

---

## User Roles & Permissions

ResolveIQ AI implements Role-Based Access Control to ensure users can access only the features permitted by their assigned roles.

| Role | Permissions |
|---|---|
| Customer | Create tickets, view personal tickets, and comment on own tickets |
| Support Agent | Manage tickets, update status and priority, respond to customers, add internal notes, use AI tools and Copilot |
| Support Manager | All agent permissions, ticket assignment, routing, knowledge-base management, analytics, reports, team management, insights, and audit logs |
| Super Admin | All manager permissions, role management, department configuration, account activation/deactivation, and demo-data management |

Self-registration is restricted to the Customer role.

---

## Demo Environment

The application includes predefined demo accounts for exploring different roles and workflows.

**Default demo password:** `Demo@1234`

| Account | Role |
|---|---|
| manager@resolveiq.demo | Support Manager |
| neha@resolveiq.demo | Support Agent – Billing |
| rohit@example.com | Customer |

Demo accounts are flagged with `is_demo`.

### Demo Data Management
- Demo tickets, users, and knowledge-base articles can be removed through **Settings → Remove Demo Data**.
- This operation is available to the Super Admin.
- Set `SEED_DEMO=false` for a clean installation without demo records.

**Note:** The included knowledge-base articles contain placeholder policies. Replace them with organization-specific support documentation before real-world use.

The initial administrator credentials must be changed before deployment.

---

## Current Implementation & Limitations

ResolveIQ AI is built with a deliberately lightweight architecture. The following implementation details define its current scope.

| Area | Current Implementation |
|---|---|
| Backend | Flask |
| Database | SQLite |
| Frontend | Vanilla JavaScript |
| Authentication | Server-side sessions |
| Notifications | 30-second polling |
| Smart Routing | Rule-based department and least-loaded-agent assignment |
| SLA Escalation | Generated when the dashboard or SLA page loads |
| Knowledge Retrieval | TF-IDF-based retrieval |
| Document Processing | Text-based document extraction |

### Features Not Currently Implemented
- Ticket file attachments.
- Customer Satisfaction (CSAT) surveys.
- Vector database integration.
- OCR for scanned PDF documents.
- Background SLA scheduling.
- Real-time WebSocket notifications.

---

## Testing & Validation

The application has been tested using Flask's test client for backend route validation.

**Current testing status:**
- Backend route testing: Performed.
- Browser-based end-to-end testing: Not completed in the build environment.
- IBM watsonx.ai connectivity: Requires verification using valid user credentials.

AI-generated outputs depend on the availability and configuration of the IBM watsonx.ai service.

---

## Production Deployment Considerations

Before deploying ResolveIQ AI in a production environment:

1. Configure a strong and unique `SECRET_KEY`.
2. Replace default administrator credentials.
3. Keep IBM API credentials in protected environment variables.
4. Enable HTTPS.
5. Rotate any previously exposed IBM API keys.
6. Use a production-grade WSGI server.
7. Configure appropriate database backups and access controls.
8. Review file-upload security and document validation.
9. Implement a background scheduler for automated SLA escalation.

### Production Server

Gunicorn can be used to serve the Flask application:

```bash
gunicorn --chdir backend app:app
```

---

## Project Vision

ResolveIQ AI aims to make customer support more intelligent, efficient, and data-driven.

By combining AI-powered ticket intelligence, knowledge retrieval, workflow automation, and operational analytics, the platform helps support teams move beyond traditional ticket management toward smarter customer resolution.

**One platform. Smarter support. Intelligent resolutions.**

---

### Powered By
**IBM watsonx.ai | Python | Flask | SQLite | Chart.js**

*ResolveIQ AI — Every customer query deserves an intelligent resolution.*

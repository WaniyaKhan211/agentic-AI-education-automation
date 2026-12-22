# StudyFlow — Agentic AI Task Automation System for Education

**Course:** Machine Learning Operations and Deployment (Fall 2026) · **Instructor:** Mr. Muhammad Khawaja Hassan Nizami
**Student:** Waniya Khan (`SP23-BSCS-0010 (AW)`) · **Category:** C, Agentic AI Applications (multi-agent)
**Version:** app `0.3.0` · agent config `v1.2`

A multi-agent study assistant built with **LangGraph**, **Google Gemini**, **Tavily**, **Supabase (PostgreSQL + pgvector)**,
**FastAPI**, **React** and **MLflow**. One goal in plain language, such as *"Prepare a 5-day revision plan for a Machine
Learning exam"*, or an uploaded lecture PDF, becomes a day-by-day plan (downloadable as PDF), study notes and a practice quiz.
After a quiz, weak topics are detected and can be turned into a revision plan.

The UI has three options, one per specialised agent:

| Option | Agent flow | Output |
| --- | --- | --- |
| **Plan & schedule** | Router → Planning & Scheduling → finish | Day-by-day plan, downloadable as a PDF |
| **Study content** | Router → Content → finish | Notes (Markdown), a quiz, or both, from a PDF or a topic; quiz can be taken and graded |
| **Test yourself** | Router → Content (quiz) → you answer → Router → Evaluator → *(optional)* Router → Planner | Score, right/wrong, **Reveal answers**, weak topics → revision plan |

Quizzes are **multiple choice** or **short answer**, with **1–25 questions** chosen by the user.

| Document | Contents |
| --- | --- |
| [docs/implementation_report.md](docs/implementation_report.md) | Implementation report: agents, tools, workflow, error handling, MLOps, implemented vs pending |
| [docs/pipeline_diagram.md](docs/pipeline_diagram.md) | Updated pipeline diagram reflecting the actual implementation |
| [docs/testing_report.md](docs/testing_report.md) | 16 live test cases, outputs, MLflow metrics, limitations |
| [docs/agent_config_changelog.md](docs/agent_config_changelog.md) | LLM / framework / tool configuration and workflow change history |

---

## Features

- **Supervisor + 3 specialised agents.** The Router delegates to the Planning & Scheduling, Content and Evaluator agents
  over a shared LangGraph state. Every LLM routing decision is checked by a deterministic policy, which gives the
  *router accuracy* metric.
- **Live agent pipeline in the UI.** Server-Sent Events show which agent is working, how long each took, and a live
  activity feed.
- **Three tasks:** plan & schedule, study content (notes / quiz / both), test yourself.
- **Your own lecture notes.** Upload a PDF/TXT/MD file. It is read page by page (scanned PDFs fall back to Gemini OCR),
  stored once in Supabase (deduplicated by hash) and given to the agents in full; long documents use vector search.
- **MCQ or short-answer quizzes** with a chosen number of questions. MCQs are graded exactly; short answers by an LLM
  grader with a keyword fallback. Answers stay hidden until you press **Reveal answers**.
- **Adaptive re-planning.** Weak topics from a quiz go to the Planner as a focused revision plan.
- **Plan as PDF.** Any plan (including a revision plan) can be downloaded as a formatted PDF.
- **Progress report.** Quiz scores over time, frequent weak topics and recent plans, read from Supabase.
- **MLOps:** pinned dependencies, configuration in `.env`, structured logs, MLflow run tracking and versioned agent configuration.

## Agents and tools

| Agent | Responsibility | Tools |
| --- | --- | --- |
| Router (Supervisor) | Validates and understands the goal, refuses out-of-scope requests, picks the next agent, enforces the step limit and retries | Gemini + policy validator |
| Planning & Scheduling | Day-by-day plan, revision plan for weak topics | Gemini, Supabase, plan PDF tool |
| Content | Notes retrieval, web research, summary, quiz generation | Supabase vector search, Tavily (with fallback), Gemini |
| Evaluator | Grades the quiz (MCQ exact, short answers by LLM grader), finds weak topics, saves progress | Scoring tool (+ keyword fallback), Gemini, Supabase |

| Tool | File | Why it is needed |
| --- | --- | --- |
| Tavily web search | `backend/tools/web_search_tool.py` | Current, citable study resources. Structured fallback on failure or empty results |
| PDF / text loader | `backend/tools/document_loader.py` | Page-aware PDF extraction with line-wrap repair, OCR fallback, sentence-aware chunks (1200/150) |
| Supabase pgvector | `backend/memory/supabase_client.py` | Documents (stored once), batched 768-d embeddings, document-scoped search, plans, quiz history, progress |
| Plan PDF export | `backend/tools/plan_pdf.py` | Printable, shareable study plan (fpdf2) |
| Quiz scoring | `backend/tools/scoring_tool.py` | Exact, reproducible grading and weak-topic extraction |

## Repository structure

```text
agentic-AI-education-automation/
├── backend/
│   ├── agents/          # state, router, planner, content, evaluator, graph (LangGraph)
│   ├── memory/          # schema.sql (Supabase), supabase_client.py
│   ├── tools/           # web search, document loader, plan PDF, scoring
│   ├── config.py        # configuration + version metadata (reads .env)
│   ├── logging_config.py# console + logs/app.log
│   ├── tracking.py      # MLflow run tracking
│   ├── main.py          # FastAPI app (REST + SSE streaming)
│   └── requirements.txt # pinned Python dependencies
├── frontend/            # React 19 + Vite UI (src/api.js, src/components/*)
├── sample_data/         # sample notes + document preparation instructions
├── tests/               # agent test suite
├── docs/                # reports, pipeline diagram, changelog, screenshots/
└── .env.example         # configuration template (copy to .env)
```

## Setup and run

### Prerequisites
- Python **3.11+** (developed and tested on **3.14.4**), Node.js **18+** (tested on **24.16.0**)
- API keys: Google Gemini (`GEMINI_API_KEY`), Tavily (`TAVILY_API_KEY`), a Supabase project (`SUPABASE_URL`, `SUPABASE_KEY`)

### 1. Configure
```powershell
git clone https://github.com/WaniyaKhan211/agentic-AI-education-automation.git
cd agentic-AI-education-automation
copy .env.example .env      # then fill in your keys. Never commit .env
```
In the Supabase dashboard, open **SQL Editor** and run [backend/memory/schema.sql](backend/memory/schema.sql). It creates
the `documents`, `notes_chunks` (pgvector + HNSW index), `study_plans`, `quiz_history` and `user_progress` tables and the
`match_notes_chunks` RPC. It is safe to run again on an existing project (existing rows are kept). Without Supabase the
app still runs: uploads are kept in memory until the backend restarts, and the progress page is disabled.

### 2. Backend
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload
```
API docs: http://127.0.0.1:8000/docs

### 3. Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. To use a different backend URL, set `VITE_API_BASE_URL`.

### 4. Tests
```powershell
.venv\Scripts\python.exe -m pytest -v tests/test_agent_tasks.py
```
Most tests are live and call Gemini, Tavily and Supabase. Results: [docs/testing_report.md](docs/testing_report.md).

### 5. MLflow run tracking
Each workflow run is logged automatically to `mlflow.db`. To view the runs:
```powershell
mlflow ui --backend-store-uri sqlite:///mlflow.db
```
Open http://127.0.0.1:5000 → experiment **edu-agent-workflows**.

## Document preparation

See [sample_data/README.md](sample_data/README.md). Upload `.pdf`, `.txt` or `.md` notes from the UI, or send them to
`POST /api/upload-notes`. PDFs are read page by page with `[Page N]` markers; broken line wraps and hyphenation are
repaired, and scanned PDFs are transcribed by Gemini. The full text is stored once in `documents` (SHA-256 dedupe), then
split into ~1200-character chunks at paragraph/sentence ends and embedded in batches with `gemini-embedding-001` (768-d).

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Status, versions, which integrations are configured (booleans only) |
| POST | `/api/run-goal/stream` | Run a study goal and stream agent progress (SSE). Used by the UI |
| POST | `/api/run-goal` | Same, as a single blocking JSON response |
| POST | `/api/submit-quiz/stream` | Grade a quiz with the Evaluator (SSE) |
| POST | `/api/submit-quiz` | Same, blocking |
| POST | `/api/upload-notes` | Read a PDF/TXT/MD file and store it once (returns `document_id`) |
| POST | `/api/plan-pdf` | Download a study plan as PDF |
| GET | `/api/history` | Progress report: plans, quiz history, weak-topic statistics |

## Configuration (`.env`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `GEMINI_MODEL` / `EMBEDDING_MODEL` | `gemini-3.5-flash-lite` / `gemini-embedding-001` | LLM and embedding model |
| `MAX_AGENT_STEPS` / `MAX_TOOL_RETRIES` | `12` / `2` | Guardrails |
| `MLFLOW_ENABLED` / `MLFLOW_TRACKING_URI` / `MLFLOW_EXPERIMENT` | `true` / `sqlite:///mlflow.db` / `edu-agent-workflows` | Run tracking |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `LOG_LEVEL`, `APP_ENV` | `INFO`, `development` | Logging / environment |

## Security
- API keys are read only from `.env`, which is git-ignored. `/health` and the logs show only whether a key is present,
  never its value.
- Server errors return generic messages, and stack traces stay in `logs/app.log`.
- CORS is limited to the configured frontend origins.

## Screenshots and demo
Screenshots of the working application are in [docs/screenshots/](docs/screenshots/). The short screen-recorded
demonstration is submitted with the assignment.

## Implemented vs pending
All Assignment 2 functionality is implemented. Docker packaging, CI and cloud deployment are planned for Assignment 3,
as in the proposal timeline. See section 9 of the implementation report.

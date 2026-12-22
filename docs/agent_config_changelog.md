# Agent Configuration & Workflow Changelog (Task 6 — Agentic AI version management)

The active version is set in `backend/config.py` (`agent_config_version`) and is exposed at
`GET /health`. It is also logged as a parameter on every MLflow run, so each run can be traced
back to the exact agent configuration that produced it.

## Current component versions

| Component | Version / setting | Where set |
| --- | --- | --- |
| LLM | `gemini-3.5-flash-lite` (Google AI Studio) | `.env` → `GEMINI_MODEL` |
| Embedding model | `gemini-embedding-001`, 768 dimensions, `RETRIEVAL_DOCUMENT` / `RETRIEVAL_QUERY` task types | `.env` → `EMBEDDING_MODEL`, `backend/memory/supabase_client.py` |
| Agent framework | LangGraph 1.3.5, LangChain 1.7.0, langchain-google-genai 4.6.0 | `backend/requirements.txt` |
| Vector DB | Supabase PostgreSQL + pgvector, `vector(768)`, cosine distance (`<=>`), RPC `match_notes_chunks` | `backend/memory/schema.sql` |
| Run tracking | MLflow 3.19.0, SQLite store `mlflow.db`, experiment `edu-agent-workflows` | `.env` → `MLFLOW_*` |
| Guardrails | `MAX_AGENT_STEPS=12`, `MAX_TOOL_RETRIES=2` | `.env` |

## Tool configuration

| Tool | Configuration |
| --- | --- |
| Tavily web search | Used only when no lecture is uploaded. `search_depth="basic"`, 4 results for the topic, snippets cut to 600 chars, structured fallback on missing key, empty query, empty results or API error. Each URL is saved to memory once |
| Document loader | `.pdf/.txt/.md` up to 20 MB. PDFs read page by page with `[Page N]` markers and line-wrap repair; scanned PDFs fall back to Gemini OCR. 1200-char chunks (150 overlap) cut at paragraph/sentence ends, metadata includes `page`. Documents up to 60k chars are given to agents in full; longer ones as outline + top-30 vector-search chunks |
| Plan PDF export | fpdf2, A4, one block per day (topic, objectives, hours); non-Latin-1 punctuation mapped to ASCII. Replaces the `.ics` calendar export |
| Quiz scoring | MCQ: deterministic, case-insensitive exact match on the option text. Short answer: LLM grader against model answer + key points, keyword-overlap fallback if the LLM fails. Every topic with a wrong or missing answer becomes a weak topic |

## History

### v1.2 — app 0.3.0 (Assignment 3 UI and workflow restructure)
- **Three user tasks, one per specialised agent.** `task_mode` is now `plan | content | evaluate`
  (was `full | quiz_only | notes_summary`).
  - `plan`: Router -> Planner -> finish. The plan can be downloaded as a PDF (`POST /api/plan-pdf`).
    The `.ics` calendar export, `/api/approve-schedule`, `pending_approval` and the `awaiting_approval`
    status were removed; `ics` was replaced by `fpdf2` in requirements.
  - `content`: Router -> Content -> finish. `content_output` = `summary | quiz | both`.
  - `evaluate`: Router -> Content (quiz) -> finish; on submit Router -> Evaluator -> finish. Weak topics are
    passed to the Planner as `focus_topics` when the user asks for a revision plan.
- **Quiz options:** `quiz_type` = `mcq | short`, `num_questions` 1-25. MCQ answers are verified against the
  options (invalid questions are dropped). Short answers carry `key_points` and are graded by an LLM grader.
- **Document reading:** uploads are read in full and stored once in a new `documents` table
  (SHA-256 dedupe). Agents get the full text instead of the first 12 chunks.
- **Supabase efficiency:** one cached client per process, batched embeddings (100 per call),
  document-scoped vector search (`filter_document_id`), HNSW index, web resources stored once per URL.
  In-process fallback store when Supabase is not configured.
- Content Agent writes the summary as plain Markdown (no LaTeX) in a separate call from the quiz.
- New React UI (light theme): landing page -> task chooser -> step-by-step flow per task with the live
  agent pipeline. The dark theme was removed.
- Requires re-running `backend/memory/schema.sql` once.

### v1.1 — app 0.2.0 (Assignment 2 final)
- **Router policy validator:** the LLM still makes every routing decision. A deterministic
  policy (`expected_route`) now checks each decision and corrects any choice whose
  prerequisites are not met, for example evaluating with no answers. A `"fail"` decision from the
  LLM (out-of-scope or unsafe goal) is always respected. Every decision is recorded in
  `route_log`, which produces the *router accuracy* metric.
- **Live streaming:** new `POST /api/run-goal/stream` and `POST /api/submit-quiz/stream`
  (Server-Sent Events) built on `graph.stream(stream_mode="updates")`, so the UI shows which agent is
  currently working.
- **MLflow tracking:** every workflow run logs params, metrics (duration, steps, retries,
  success, router accuracy, per-agent latency, output sizes, quiz score) and the full trace as an artifact.
- **Uploaded-lecture grounding:** Planner and Content agents read the chunks of the exact
  uploaded file (`uploaded_source_name`) first, then fall back to vector search.
- Compiled graph is cached and reused across requests.
- `task_mode` validated as `full | quiz_only | notes_summary` (422 otherwise). CORS is restricted
  to configured origins.
- Progress report: `GET /api/history` now returns recent plans, quiz history and weak-topic statistics.

### v1.0 — app 0.1.0
- Supervisor (Router) + Planner, Content and Evaluator agents over a shared `AgentState`.
- Tools: Tavily search with fallback, PDF/text loader, `.ics` export, deterministic scoring.
- Supabase memory for notes (pgvector), plans, quiz history and progress.
- `task_mode` added (`full`, `quiz_only`, `notes_summary`).

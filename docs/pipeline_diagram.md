# Updated Technical Pipeline (as implemented, v1.2)

```mermaid
flowchart TD
    User["User (student / teacher)"] --> UI["React UI<br/>landing → choose task → step-by-step flow"]
    UI -->|"Plan & schedule · Study content · Test yourself"| API["FastAPI backend<br/>backend/main.py"]
    UI -->|"POST /api/upload-notes"| Ingest["Document reader<br/>PDF pages + line repair · OCR fallback"]
    Ingest -->|"stored once (SHA-256) · batched embeddings"| DB
    API --> Graph["LangGraph StateGraph<br/>shared AgentState"]

    Graph --> Router{"Router (Supervisor) Agent<br/>Gemini decision + policy validator"}
    Router -->|"mode=plan, no plan / focus topics"| Planner["Planning & Scheduling Agent"]
    Router -->|"mode=content / evaluate, no notes or quiz"| Content["Content Agent"]
    Router -->|"quiz answers submitted"| Evaluator["Evaluator Agent"]
    Router -->|"finish / fail / step limit / max retries"| Out["Final output<br/>plan · notes · quiz · score"]

    Planner --> Router
    Content --> Router
    Evaluator --> Router
    Evaluator -. "weak topics → 'Build plan' (focus_topics)" .-> Planner

    Planner --> Pdf["Plan PDF tool<br/>download on request"]
    Content --> Tavily["Tavily web search + fallback<br/>(only when no lecture uploaded)"]
    Evaluator --> Scorer["Scoring tool: MCQ exact match<br/>short answers: LLM grader + keyword fallback"]

    Planner <-->|"read document · save plan"| DB[("Supabase PostgreSQL + pgvector<br/>documents · notes_chunks · study_plans · quiz_history · user_progress")]
    Content <-->|"read document · vector search · save web resources once"| DB
    Evaluator -->|"save score & progress"| DB

    Graph -. "per-node events (SSE)" .-> API
    API -. "live agent pipeline" .-> UI
    API --> Logs["logs/app.log<br/>requests, traces, errors"]
    Graph --> MLflow["MLflow (mlflow.db)<br/>params · metrics · trace artifact"]
    Out --> UI
```

**How the agents communicate:** they never call each other directly. Each agent node reads the
shared `AgentState`, writes its result back (plan, notes, quiz, weak topics, error), and control
always returns to the Router. The Router reads the new state and delegates the next step. This is
the supervisor pattern from the proposal.

**Step by step, per option (mirrors the proposal's sample tasks):**

| Option | Steps in the UI | Agents |
| --- | --- | --- |
| Plan & schedule (sample tasks 1, 4) | Your goal → Planning → Your plan | Router → Planner → Router (finish); plan downloadable as PDF |
| Study content (sample task 2) | Source → Preparing → Study material | Router → Content → Router (finish); quiz answers → Router → Evaluator |
| Test yourself (sample task 3) | Set up → Take quiz → Results → Revision plan | Router → Content; answers → Router → Evaluator; weak topics → Router → Planner |

**How uploaded lectures are used:** the full text is stored once in `documents`. Agents read
documents up to 60,000 characters in full. For longer ones they get the opening part (usually the
outline) plus the 30 chunks most similar to the request, found with vector search restricted to
that document (`match_notes_chunks(..., filter_document_id)`).

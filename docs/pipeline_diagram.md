# Updated Technical Pipeline Diagram

```mermaid
flowchart TD
    User["User (Student / Teacher)"] --> UI["React Frontend (Vite, localhost:5173)"]
    UI -->|HTTP / JSON| API["FastAPI Backend (backend/main.py)"]
    API --> Log["Structured Logging (logs/app.log)"]
    API --> Graph["LangGraph StateGraph (Shared AgentState)"]

    Graph --> Router["Router (Supervisor) Agent"]
    Router -->|No plan / weak_topics| Planner["Planning & Scheduling Agent"]
    Router -->|Plan ready, no content| Content["Content Agent"]
    Router -->|Quiz answers submitted| Evaluator["Evaluator Agent"]
    Router -->|Complete / Invalid / Max steps| Output["Final Output (Plan, Quiz, Summary, .ics)"]

    Planner --> Cal["Calendar Tool (.ics, pending user approval)"]
    Content --> Loader["PDF/Text Document Loader"]
    Content --> Tavily["Tavily Web Search Tool (+ fallback)"]
    Evaluator --> Scorer["Deterministic Quiz Scoring Tool"]

    Planner <--> DB["Supabase (PostgreSQL + pgvector)"]
    Content <--> DB
    Evaluator <--> DB
```

# Implementation Report — Agentic AI Task Automation System for Education

**Course:** Machine Learning Operations and Deployment (Fall 2026) · **Instructor:** Mr. Muhammad Khawaja Hassan Nizami
**Student:** Waniya Khan (SP23-BSCS-0010 (AW)) · **Category:** C, Agentic AI Applications (multi-agent)
**Version:** app 0.2.0, agent config v1.1

---

## 1. What was built

A web application that takes one study goal in plain language (for example *"Prepare a 5-day revision plan for a
Machine Learning exam"*). A team of AI agents turns it into a study package: a day-by-day plan, study notes, web
resources, a practice quiz and a calendar file. After the student takes the quiz, weak topics are found and the plan
is updated. This is the system described in the Assignment 1 proposal. Section 9 lists what was built now and what is
planned for Assignment 3.

| Proposal item | Implementation | Status |
| --- | --- | --- |
| Supervisor (Router) agent in LangGraph | `backend/agents/router_agent.py`, `graph.py` | Done |
| Planning & Scheduling, Content and Evaluator agents | `backend/agents/*_agent.py` | Done |
| Memory in Supabase with vector search | `backend/memory/` (pgvector) | Done |
| Re-planning from quiz results | Evaluator → Router → Planner loop | Done |
| Error handling: retries, fallback tool, step limit, user approval | Router guards, Tavily fallback, `.ics` approval | Done |
| React UI + FastAPI backend, showing which agent is working | `frontend/`, SSE streaming endpoints | Done |
| Run logging with MLflow | `backend/tracking.py` | Done |
| Docker packaging and cloud deployment | — | Planned (Assignment 3) |

## 2. Architecture

See `docs/pipeline_diagram.md` for the full diagram. The request flow is:

1. The **React UI** sends the goal to **FastAPI** (`POST /api/run-goal/stream`).
2. FastAPI builds the initial shared **`AgentState`** and runs the compiled **LangGraph** graph with
   `stream_mode="updates"`.
3. The **Router** decides which agent runs next. That agent writes its result into the state and control returns to
   the Router. The loop repeats until the Router chooses `finish` or `fail`.
4. After each node, an event is streamed to the browser (Server-Sent Events). The UI uses these events to show which
   agent is active and to display the live activity feed.
5. At the end, the run is logged to **MLflow** and the final state (plan, quiz, summary, metrics) is sent to the UI.

### Source layout

| Path | Responsibility |
| --- | --- |
| `backend/agents/state.py` | Shared `AgentState` (TypedDict) and Pydantic schemas used as structured LLM outputs |
| `backend/agents/router_agent.py` | Supervisor: input validation, guardrails, LLM routing, policy validator |
| `backend/agents/planner_agent.py` | Planning & Scheduling agent |
| `backend/agents/content_agent.py` | Content agent |
| `backend/agents/evaluator_agent.py` | Evaluator agent |
| `backend/agents/graph.py` | Graph construction, streaming executor, run timing |
| `backend/tools/` | Web search, document loader, calendar export, scoring |
| `backend/memory/` | Supabase client and SQL schema |
| `backend/tracking.py` | MLflow run logging |
| `backend/config.py`, `.env` | Configuration, kept separate from the code |
| `backend/logging_config.py` | Console + file logging (`logs/app.log`) |
| `backend/main.py` | REST + streaming API |
| `frontend/src/` | React UI (`api.js` client, `components/` views) |
| `tests/test_agent_tasks.py` | 16-task test suite |

## 3. LLM and framework choice (Task C1.1–C1.2)

- **LLM:** Google Gemini `gemini-3.5-flash-lite` through Google AI Studio. It is fast and cheap enough to call on
  every routing step, and it supports structured (schema-constrained) output. Every agent uses
  `with_structured_output(<PydanticModel>)`, so outputs are validated objects instead of free text that would
  need parsing.
- **Framework:** LangGraph, because the proposal's design is a cyclic graph: agents return to a supervisor, and the
  Evaluator can send work back to the Planner. LangGraph supports cycles, shared typed state and per-node streaming.
- **Embeddings:** `gemini-embedding-001` at 768 dimensions, with separate `RETRIEVAL_DOCUMENT` and `RETRIEVAL_QUERY`
  task types for storing and searching.

## 4. Agents: roles, instructions, inputs and outputs (Task C1.3–C1.6)

| Agent | Role and instructions | Reads from state | Writes to state |
| --- | --- | --- | --- |
| **Router (Supervisor)** | Understands the goal and refuses out-of-scope requests (emails, LMS changes, hacking). Picks the next agent from the task mode and the current outputs. Enforces the step limit and retry budget. | goal, task_mode, plan / quiz / answers / results, weak_topics, error, retries | next_agent, status, step_count, route_log, trace |
| **Planning & Scheduling** | Builds a plan with exactly *N* days within the daily-hour limit. If notes were uploaded, the plan follows their content. On re-planning, it gives extra time to weak topics. Generates `.ics` content and marks it *pending approval*. Saves the plan to Supabase. | goal, days, daily_hours, uploaded notes, weak_topics, plan | plan, plan_id, schedule, ics_content, pending_approval |
| **Content** | Loads the uploaded lecture chunks or searches vector memory. Searches the web with Tavily for the top plan topics and saves the snippets back to memory. Writes a structured summary and *k* multiple-choice questions, each with 4 options, a topic, the correct answer and an explanation. | plan, subject, uploaded notes, num_questions | resources, study_summary, quiz |
| **Evaluator** | Scores the answers with the deterministic scoring tool and finds weak topics. Saves the quiz result and progress to Supabase. | quiz, quiz_answers, plan_id | quiz_results, weak_topics |

### Routing: LLM decision + policy validator

The Router asks Gemini for a `RouterDecision {next_agent, reason}`. A deterministic function, `expected_route(state)`,
encodes the same rules as the prompt. If the LLM picks an agent whose prerequisites are not met, the decision is
corrected and the correction is logged. A `fail` decision from the LLM is always respected, because only the LLM can
judge whether a goal is in scope. Every decision is stored in `route_log`. This gives the proposal's metric
*"whether the Router picked the right agent"*, which is logged to MLflow as `router_accuracy`.

## 5. Tools (Task C2): what each does and why it is needed

| Tool | File | What it does | Why it is required |
| --- | --- | --- | --- |
| Tavily web search | `tools/web_search_tool.py` | Searches for tutorials and notes on each plan topic | The LLM's training data cannot give current, citable links. Returns a **structured fallback** when the key is missing, the query is empty, there are no results or the API fails, so the workflow continues |
| PDF / text loader | `tools/document_loader.py` | Extracts text from PDF/TXT/MD, cleans it and splits it into 800-character chunks with 120 overlap, keeping metadata | Lets the agents use the student's own lecture notes |
| Supabase pgvector memory | `memory/supabase_client.py`, `schema.sql` | Embeds and stores chunks, runs cosine-similarity search (`match_notes_chunks`), stores plans, quiz history and progress | Long-term memory between sessions, plus retrieval of relevant notes |
| Calendar export (.ics) | `tools/calendar_tool.py` | Converts plan days into calendar events | Produces a usable schedule instead of chat text. Only downloaded after the user presses *Approve* (human in the loop) |
| Quiz scoring | `tools/scoring_tool.py` | Grades answers and lists the topics of wrong or missing answers | Grading must be exact and reproducible, which an LLM is not |

## 6. Workflow walk-through (Task C3), sample task 1

| C3 step | What happens in the system |
| --- | --- |
| 1. Receive the task | UI → `POST /api/run-goal/stream`. Pydantic validates the input (goal length, 1–60 days, mode) |
| 2. Understand it | Router checks the goal is valid and in scope (LLM) |
| 3. Plan the actions | Router chooses `planner`. The Planner produces the day-by-day plan |
| 4. Select tools | Content agent chooses: uploaded-file lookup or vector search, then Tavily per topic |
| 5. Execute tools | Search, embedding storage, `.ics` generation |
| 6. Process results | Content agent combines notes and web context into a summary and quiz |
| 7. Final response | Router chooses `finish`. Status is `awaiting_approval` until the user approves the calendar |

**Multi-agent communication:** agents share one `AgentState`, and the Router delegates by choosing the next node.
After the quiz, `POST /api/submit-quiz/stream` starts a second run: Router → Evaluator, which writes `weak_topics` →
Router → Planner, which re-plans and clears `weak_topics` → Router → finish. In the UI, the affected days are marked
*Weak-topic focus*.

## 7. Error handling and guardrails

| Situation | Handling |
| --- | --- |
| Empty or too-short goal, bad numbers, unknown mode | 422 from Pydantic. The Router also rejects goals under 3 characters |
| Out-of-scope or unsafe goal | Router chooses `fail` with a reason. No agent runs |
| Agent / LLM exception | Agent records the `error` and increments `retries`. The Router retries the same agent. Once `MAX_TOOL_RETRIES` is reached, it stops |
| Endless loop | Hard stop after `MAX_AGENT_STEPS` (12) |
| Web search failure | Structured fallback; content falls back to stored notes and the LLM |
| Supabase unavailable | Memory warnings go to the trace and the workflow continues without persistence |
| Unsupported or empty upload | 400 with a clear message |
| Calendar changes | Never applied automatically: explicit approval, then a download |
| Unexpected server errors | Logged with the stack trace. The client receives a generic message, with no internals or keys |

## 8. MLOps practices (Tasks 5–7)

- **Reproducibility (Task 5):** exact versions pinned in `backend/requirements.txt` and `frontend/package-lock.json`.
  Python 3.14.4 and Node 24 are documented. All configuration (models, limits, keys, MLflow, CORS) comes from `.env`
  (see `.env.example`), not from the code.
- **Version management (Task 6):** `agent_config_version` and `app_version` live in `config.py` and are shown at
  `/health`. LLM, framework, tool and workflow changes are recorded in `docs/agent_config_changelog.md`. Every MLflow
  run stores the model names and agent-config version as parameters.
- **Logging (Task 7):** `logs/app.log` records startup (versions and which keys are missing, never their values),
  each request, document ingestion, every agent trace line, the workflow metrics and exceptions. MLflow stores
  duration, steps, retries, success, router accuracy, per-agent latency, quiz score and the trace artifact.

## 9. Implemented vs pending

**Implemented:** everything in sections 2–8, together with the React UI: live agent pipeline, study plan with
calendar approval, study notes and resources, interactive quiz with review, progress report from Supabase, and the
execution log.

**Pending (planned for Assignment 3, as in the proposal timeline):**
- Docker images and docker-compose; cloud deployment (Hugging Face Spaces or a cloud VM).
- CI checks (lint and offline tests on each push) and a larger evaluation set with MLflow comparison dashboards.
- User accounts. Data is currently stored for a single user, with no login.
- Direct calendar API sync. Export currently goes through an `.ics` file.

## 10. Known limitations

See section 3 of `docs/testing_report.md`. In short: a full run takes 40–75 s because of LLM latency, the
`notes_summary` mode still produces a quiz, scoring uses exact option matching, and web snippets share the vector
store with uploaded notes.

## 11. AI tools disclosure

> *To be completed by the student. List every AI tool used during development and what it was used for.*
> Example entry: Claude (Claude Code) was used to redesign the React UI, add live agent streaming, MLflow tracking and
> the router policy validator, and to draft this report and the testing report. All generated code was reviewed and
> the test suite was run on the real services before submission.

## 12. References

[1] LangChain Inc., "LangGraph documentation." · [2] Google, "Gemini API documentation." · [3] Tavily, "Tavily Search API
documentation." · [4] Supabase Inc., "Supabase / pgvector documentation." · [5] S. Ramirez, "FastAPI documentation." ·
[6] Meta Platforms, "React documentation." · [7] MLflow Project, "MLflow documentation." · [8] S. Yao et al., "ReAct:
Synergizing reasoning and acting in language models," ICLR 2023.

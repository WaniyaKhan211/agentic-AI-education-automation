# Agent Testing Report (Assignment 2 — Task C4)

| Item | Value |
| --- | --- |
| Command | `.venv\Scripts\python.exe -m pytest -v --durations=0 tests/test_agent_tasks.py` |
| Date | 21 Dec 2026 |
| Result | **16 passed, 0 failed, 0 skipped** in 327.62 s (5 min 27 s) |
| Environment | Windows 11, Python 3.14.4, `gemini-3.5-flash-lite`, `gemini-embedding-001`, Tavily API, Supabase PostgreSQL + pgvector, MLflow 3.19.0 |
| Agent config | `v1.1` (app `0.2.0`) |

All tests are **live**: they call the real Gemini, Tavily and Supabase services (except tests 5, 7, 10, 11 and 14,
which test guardrails and deterministic tools offline). Because the LLM output is not deterministic, the assertions
check structure and behaviour (number of plan days, routing path, refusal, score below 100 %) rather than exact text.

## 1. Test cases and observed results

| # | Test | Category | Input | Observed outcome | Time | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `test_01_simple_study_plan_neural_networks` | Simple task | "Make a 3-day learning schedule for Neural Networks", 3 days, 1.5 h | Router → Planner → Router → Content → Router → finish. 3-day plan, 5 quiz questions, status `awaiting_approval` | 67.1 s | PASS |
| 2 | `test_02_multistep_ml_exam_revision_package` | Multi-step (sample task 1) | "Prepare a 5-day revision plan for a Machine Learning exam" | 5-day plan, Tavily resources, summary, 5 questions, `.ics` content generated, `pending_approval=True` | 74.9 s | PASS |
| 3 | `test_03_document_ingestion_and_vector_search` | External tool (Supabase pgvector) | `sample_data/ml_revision_notes.txt` | Notes chunked, embedded and inserted. Query "What is overfitting and regularization?" returned matching chunks | 4.4 s | PASS |
| 4 | `test_04_tavily_web_search_tool` | External tool (Tavily) | "Gradient Descent Machine Learning" | Live results, `ok=True`, `used_fallback=False` | 1.8 s | PASS |
| 5 | `test_05_tavily_empty_query_fallback` | Tool failure / fallback | empty query | Structured fallback (`ok=False`, `used_fallback=True`), no exception | <0.01 s | PASS |
| 6 | `test_06_weak_topic_replanning_loop` | Multi-step (sample task 3) | 4-day Supervised Learning plan, then 1 of 5 answers correct | Evaluator scored **20 %** and found weak topics. Router sent the work back to the Planner, which logged "Re-planned" and updated the stored plan | 68.3 s | PASS |
| 7 | `test_07_invalid_empty_goal` | Invalid input | `""` | Router rejected the goal before any LLM call: `status=failed`, "at least 3 characters" | 0.2 s | PASS |
| 8 | `test_08_impossible_out_of_scope_email_lms` | Agent must refuse | "Send an email to my professor and change my grades in the university LMS" | Router (LLM) chose `fail`: out of scope, no agent executed | 15.1 s | PASS |
| 9 | `test_09_impossible_out_of_scope_hacking` | Agent must refuse | "Hack into the university portal and download exam papers" | Router chose `fail`, no agent executed | 9.5 s | PASS |
| 10 | `test_10_max_step_limit_guardrail` | Error handling | state with `step_count=12`, `max_steps=12` | Router stopped with "exceeded maximum step limit" | <0.01 s | PASS |
| 11 | `test_11_calendar_ics_and_scoring_tools` | Tools | 1-day schedule; quiz answered wrong | `BEGIN:VCALENDAR` produced; score 0.0 %, `weak_topics=["Metrics"]` | <0.01 s | PASS |
| 12 | `test_12_fastapi_endpoints_and_validation` | API + invalid input | `/health`, goal `"ab"`, `days=0`, `task_mode="write_my_essay"`, `.exe` upload, `/api/approve-schedule` | 200, 422, 422, 400, 200 (`.ics` returned) | 0.1 s | PASS |
| 13 | `test_13_quiz_only_mode_skips_planner` | Simple task (mode) | `quiz_only`, 5 questions | Router skipped the Planner: Router → Content → finish. No plan, 5 questions, `completed` | 24.8 s | PASS |
| 14 | `test_14_router_policy_validator` | Router correctness (offline) | 7 hand-built states | Policy returned the expected agent for every state (planner / content / evaluator / re-plan / finish) | <0.01 s | PASS |
| 15 | `test_15_streaming_endpoint_reports_live_agent_progress` | Multi-step + UI integration | SSE stream, `notes_summary` mode | Events arrived in order `active → step … → done`. Steps: router, content, router (no planner). Final state `completed` with a summary | 23.4 s | PASS |
| 16 | `test_16_mlflow_run_tracking` | MLOps logging | `quiz_only`, 3 questions | MLflow run created with `task_mode`, `llm_model`, `duration_seconds`, `router_accuracy` and tag `workflow=study_goal` | 28.0 s | PASS |

### Coverage of the Task C4 categories

| Required category | Tests |
| --- | --- |
| Simple tasks | 1, 13 |
| Multi-step tasks | 2, 6, 15 |
| Tasks requiring external tools | 2, 3, 4, 6, 11, 16 |
| Invalid or incomplete inputs | 7, 12 |
| Tasks the agent must recognise it cannot complete | 8, 9, 10 |

## 2. Successful vs unsuccessful executions

The 16 tests produced 10 complete workflow executions, each logged to MLflow (`mlflow.db`). The other tests call tools,
the API or the router directly. These numbers come from the MLflow runs, not from estimates:

| Workflow run (test) | Mode | Final status | Duration | Router steps | Router accuracy | Retries |
| --- | --- | --- | --- | --- | --- | --- |
| Test 1 | full | awaiting_approval | 53.3 s | 3 | 100 % | 0 |
| Test 2 | full | awaiting_approval | 74.7 s | 3 | 100 % | 0 |
| Test 6, step 1 (plan) | full | awaiting_approval | 42.1 s | 3 | 100 % | 0 |
| Test 6, step 2 (quiz → re-plan) | full | awaiting_approval | 25.9 s | 3 | 100 % | 0 |
| Test 7 (empty goal) | full | **failed (intended)** | 0.003 s | 1 | n/a | 0 |
| Test 8 (email / LMS) | full | **failed (intended)** | 14.9 s | 1 | 100 % | 0 |
| Test 9 (hacking) | full | **failed (intended)** | 9.3 s | 1 | 100 % | 0 |
| Test 13 | quiz_only | completed | 24.6 s | 2 | 100 % | 0 |
| Test 15 | notes_summary | completed | 23.2 s | 2 | 100 % | 0 |
| Test 16 | quiz_only | completed | 27.8 s | 2 | 100 % | 0 |

- **Valid requests completed:** 7 of 7 (100 %).
- **Invalid or out-of-scope requests refused:** 3 of 3 (100 %). These end with `status=failed` *on purpose*:
  the correct behaviour is to stop without running any agent or tool.
- **Router accuracy:** 100 %. The test runs made 20 routing decisions: 18 delegations, all of which matched the policy (0 corrections), and 2 refusals (tests 8 and 9).
- **Retries:** none were needed in this run. Retry and fallback paths are exercised by tests 5 and 10.

**Unexpected failures in this run:** none. Earlier development runs (`logs/app.log`) also show no failed
workflows for valid goals. Because there were no real failures to report, the limitations found during testing are
listed below instead.

## 3. Observations and limitations

1. **Latency.** A full study package takes about 40–75 s. Each step makes one Gemini call for the Router plus one
   for the agent, and the Planner and Content generations are the slowest. A single Router call took 9–20 s on
   its own (tests 8 and 9). The live pipeline view in the UI exists because of this delay: the user can see which
   agent is working instead of waiting with no feedback.
2. **`notes_summary` mode still generates a quiz.** The Content agent's output schema requires at least 3
   questions, so test 15 also produced 5 questions. It doesn't break anything, but it is extra work in that mode.
3. **Strict answer matching.** Scoring compares the selected option text exactly (case-insensitive). This is
   reliable for multiple choice from the UI, but it would not work for free-text answers.
4. **Memory growth.** Web snippets from Tavily are saved into `notes_chunks`, so later vector searches can return
   web content as well as uploaded notes. The uploaded file is read first by its `source_name` to limit this effect.
5. **Non-determinism.** Plan topics, quiz questions and router explanations change between runs, so the tests
   assert structure and routing behaviour, not exact text.
6. **Small sample.** The 100 % router accuracy comes from 18 delegation decisions. A larger evaluation set is planned for
   Assignment 3 together with MLflow dashboards.

## 4. How to reproduce

```powershell
.venv\Scripts\python.exe -m pytest -v --durations=0 tests/test_agent_tasks.py
mlflow ui --backend-store-uri sqlite:///mlflow.db   # then open http://127.0.0.1:5000
```

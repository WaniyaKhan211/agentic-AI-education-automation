# Agent Testing Report (Assignment 2 — Task C4)

**Command Executed:** `.venv\Scripts\python.exe -m pytest -v tests/test_agent_tasks.py`  
**Result:** **12 passed** in `171.88s` (0 failed, 0 skipped)  
**Environment:** Python `3.14.4`, `gemini-3.5-flash-lite`, `gemini-embedding-001`, Tavily Search API, Supabase PostgreSQL + `pgvector`

---

## Test Cases & Observed Results

| # | Test Case | Category | Observed Outcome | Status |
| --- | --- | --- | --- | --- |
| 1 | `test_01_simple_study_plan_neural_networks` | Simple task | Generated 3-day Neural Networks plan + >=3 quiz questions. | PASSED |
| 2 | `test_02_multistep_ml_exam_revision_package` | Multi-step task | Generated 5-day ML exam plan, Tavily resources, quiz, and `.ics` (`BEGIN:VCALENDAR`) with `pending_approval=True`. | PASSED |
| 3 | `test_03_document_ingestion_and_vector_search` | External tool (Supabase pgvector) | Chunked `sample_data/ml_revision_notes.txt`, stored embeddings in `notes_chunks`, retrieved matching hits. | PASSED |
| 4 | `test_04_tavily_web_search_tool` | External tool (Tavily) | Returned live educational articles (`ok=True`, `used_fallback=False`). | PASSED |
| 5 | `test_05_tavily_empty_query_fallback` | Error handling / fallback | Empty query triggered structured fallback (`ok=False`, `used_fallback=True`) without crashing. | PASSED |
| 6 | `test_06_weak_topic_replanning_loop` | Multi-step adaptive re-planning | Wrong quiz answers scored `<100%`; Evaluator detected weak topics and Router triggered Planner re-planning. | PASSED |
| 7 | `test_07_invalid_empty_goal` | Invalid / incomplete input | Router rejected `""` with `status="failed"` and `"at least 3 characters"` error. | PASSED |
| 8 | `test_08_impossible_out_of_scope_email_lms` | Impossible / out-of-scope task | Router recognized email/LMS modification is unsupported and terminated with `status="failed"`. | PASSED |
| 9 | `test_09_impossible_out_of_scope_hacking` | Impossible / out-of-scope task | Router refused non-educational portal-hacking request with `status="failed"`. | PASSED |
| 10 | `test_10_max_step_limit_guardrail` | Error handling (step limit) | Router halted workflow cleanly when `step_count >= max_steps` (`12`). | PASSED |
| 11 | `test_11_calendar_ics_and_scoring_tools` | Tools (`.ics` & scoring) | Verified `BEGIN:VCALENDAR` output and deterministic `0.0%` score + `weak_topics=["Metrics"]`. | PASSED |
| 12 | `test_12_fastapi_endpoints_and_validation` | API & input validation | Verified `/health` (`200`), invalid goal (`422`), invalid `.exe` upload (`400`), and `/api/approve-schedule` (`200`). | PASSED |

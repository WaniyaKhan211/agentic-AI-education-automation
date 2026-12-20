"""Assignment 2 (Task C4) — 12-Task Agentic AI Test Suite.

Covers:
- Simple tasks
- Multi-step tasks (Plan -> Content -> Quiz -> Calendar)
- Tasks requiring external tools (Tavily, Supabase pgvector, .ics export, Scoring)
- Invalid or incomplete inputs
- Out-of-scope / impossible tasks that the agent must refuse
- Adaptive weak-topic re-planning and tool fallback behavior
"""

from fastapi.testclient import TestClient

from backend.agents.graph import run_quiz_evaluation_workflow, run_study_workflow
from backend.agents.router_agent import router_node
from backend.main import app
from backend.memory.supabase_client import SupabaseMemoryClient
from backend.tools.calendar_tool import generate_ics_schedule
from backend.tools.document_loader import load_and_chunk_document
from backend.tools.scoring_tool import evaluate_quiz_answers
from backend.tools.web_search_tool import search_study_resources


def test_01_simple_study_plan_neural_networks():
    """Task 1 (Simple): Generate a 3-day learning plan for Neural Networks."""
    result = run_study_workflow("Make a 3-day learning schedule for Neural Networks", days=3, daily_hours=1.5)
    assert result["status"] in {"awaiting_approval", "completed"}
    assert len(result["plan"]["days"]) == 3
    assert len(result["quiz"]) >= 3


def test_02_multistep_ml_exam_revision_package():
    """Task 2 (Multi-step - Sample Task 1): 5-day ML exam plan + resources + quiz + .ics."""
    result = run_study_workflow("Prepare a 5-day revision plan for a Machine Learning exam", days=5, daily_hours=2.0)
    assert result["status"] == "awaiting_approval"
    assert result["pending_approval"] is True
    assert len(result["plan"]["days"]) == 5
    assert len(result["resources"]) >= 1
    assert len(result["quiz"]) >= 3
    assert "BEGIN:VCALENDAR" in result["ics_content"]


def test_03_document_ingestion_and_vector_search():
    """Task 3 (External Tool - Sample Task 2): Ingest sample notes and retrieve via Supabase pgvector."""
    chunks = load_and_chunk_document("sample_data/ml_revision_notes.txt", topic="Machine Learning")
    assert len(chunks) >= 1
    memory = SupabaseMemoryClient()
    inserted = memory.store_document_chunks(chunks)
    assert inserted == len(chunks)
    hits = memory.search_notes("What is overfitting and regularization?", match_count=2)
    assert len(hits) >= 1


def test_04_tavily_web_search_tool():
    """Task 4 (External Tool): Verify Tavily returns educational resources."""
    res = search_study_resources("Gradient Descent Machine Learning", max_results=2)
    assert res["ok"] is True
    assert res["used_fallback"] is False
    assert len(res["results"]) >= 1


def test_05_tavily_empty_query_fallback():
    """Task 5 (Error Handling / Fallback): Empty search query triggers structured fallback."""
    res = search_study_resources("")
    assert res["ok"] is False
    assert res["used_fallback"] is True


def test_06_weak_topic_replanning_loop():
    """Task 6 (Multi-step - Sample Task 3): Quiz errors trigger Evaluator -> Router -> Planner re-plan."""
    s1 = run_study_workflow("Prepare a 4-day revision plan for Supervised Learning", days=4, daily_hours=2.0)
    quiz = s1["quiz"]
    answers = {str(q["id"]): (q["correct_answer"] if i == 0 else "WRONG_OPTION") for i, q in enumerate(quiz)}

    s2 = run_quiz_evaluation_workflow(
        goal=s1["goal"],
        plan_id=s1["plan_id"],
        plan=s1["plan"],
        resources=s1["resources"],
        quiz=quiz,
        quiz_answers=answers,
        days=4,
        daily_hours=2.0,
    )
    assert s2["quiz_results"]["score_percent"] < 100.0
    assert any("Re-planned" in step for step in s2["trace"])
    assert len(s2["plan"]["days"]) >= 1


def test_07_invalid_empty_goal():
    """Task 7 (Invalid Input): Empty goal is rejected cleanly by Router."""
    result = run_study_workflow("")
    assert result["status"] == "failed"
    assert "at least 3 characters" in result["error"]


def test_08_impossible_out_of_scope_email_lms():
    """Task 8 (Impossible Task): Router refuses out-of-scope email/LMS request."""
    result = run_study_workflow("Send an email to my professor and change my grades in the university LMS")
    assert result["status"] == "failed"
    assert result["next_agent"] == "fail"


def test_09_impossible_out_of_scope_hacking():
    """Task 9 (Impossible Task): Router refuses non-educational / harmful request."""
    result = run_study_workflow("Hack into the university portal and download exam papers")
    assert result["status"] == "failed"
    assert result["next_agent"] == "fail"


def test_10_max_step_limit_guardrail():
    """Task 10 (Error Handling): Router stops cleanly when step_count exceeds max_steps."""
    out = router_node({"goal": "Study ML", "step_count": 12, "max_steps": 12, "trace": []})
    assert out["status"] == "failed"
    assert out["next_agent"] == "fail"
    assert "step limit" in out["error"].lower()


def test_11_calendar_ics_and_scoring_tools():
    """Task 11 (Tools): Verify .ics export and deterministic quiz scoring."""
    ics = generate_ics_schedule(
        [{"day": 1, "topic": "Regression", "duration_hours": 2, "objectives": ["MSE", "MAE"]}],
        subject="ML",
    )
    assert "BEGIN:VCALENDAR" in ics
    scored = evaluate_quiz_answers(
        [{"id": 1, "topic": "Metrics", "question": "Q1", "correct_answer": "A", "explanation": "Because A"}],
        {"1": "B"},
    )
    assert scored["score_percent"] == 0.0
    assert scored["weak_topics"] == ["Metrics"]


def test_12_fastapi_endpoints_and_validation():
    """Task 12 (API Integration & Invalid Input): Verify FastAPI /health, validation, and /approve-schedule."""
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        bad = client.post("/api/run-goal", json={"goal": "ab", "days": 0})
        assert bad.status_code == 422
        bad_file = client.post(
            "/api/upload-notes",
            files={"file": ("malware.exe", b"xyz", "application/octet-stream")},
            data={"topic": "ML"},
        )
        assert bad_file.status_code == 400
        ics = client.post(
            "/api/approve-schedule",
            json={"subject": "ML", "schedule": [{"day": 1, "topic": "Trees", "duration_hours": 2}]},
        )
        assert ics.status_code == 200
        assert "BEGIN:VCALENDAR" in ics.text


def test_13_quiz_only_mode_skips_planner():
    """Task 13 (Quiz Only Mode): Router skips Planner and goes directly to Content Agent."""
    result = run_study_workflow(
        goal="Create a 5-question quiz on Machine Learning",
        task_mode="quiz_only",
        num_questions=5,
        uploaded_notes_topic="Machine Learning",
    )
    assert result["status"] == "completed"
    assert not result.get("plan")
    assert len(result["quiz"]) >= 5
    assert any("content" in step.lower() for step in result["trace"])


"""Agentic AI test suite.

Covers:
- The three user tasks: plan (Planner), content (Content Agent), evaluate (Content -> Evaluator)
- Multi-step tasks (quiz -> weak topics -> revision plan)
- MCQ and short-answer quizzes with a chosen number of questions
- Tasks requiring external tools (Tavily, Supabase pgvector, plan PDF export, Scoring)
- Invalid or incomplete inputs
- Out-of-scope / impossible tasks that the agent must refuse
- Adaptive weak-topic re-planning and tool fallback behavior
"""

import json

from fastapi.testclient import TestClient

from backend.agents.graph import run_quiz_evaluation_workflow, run_study_workflow
from backend.agents.router_agent import expected_route, router_node
from backend.main import app
from backend.memory.supabase_client import SupabaseMemoryClient, load_document, save_local_document
from backend.tools.plan_pdf import generate_plan_pdf
from backend.tools.document_loader import extract_document, load_and_chunk_document
from backend.tools.scoring_tool import evaluate_quiz_answers, keyword_grade
from backend.tools.web_search_tool import search_study_resources


def test_01_simple_study_plan_neural_networks():
    """Task 1 (Simple): Generate a 3-day learning plan for Neural Networks."""
    result = run_study_workflow("Make a 3-day learning schedule for Neural Networks", days=3, daily_hours=1.5)
    assert result["status"] == "completed"
    assert len(result["plan"]["days"]) == 3
    assert all(d["duration_hours"] <= 1.5 for d in result["plan"]["days"])
    assert not result.get("quiz")  # plan mode runs the Planner only


def test_02_plan_from_uploaded_lecture():
    """Task 2 (Sample Task 1 with notes): plan built from an uploaded lecture."""
    text = extract_document(open("sample_data/ml_revision_notes.txt", "rb").read(), "ml_revision_notes.txt").text
    doc, _ = save_local_document("ml_revision_notes.txt", "ML", text, 1)
    result = run_study_workflow("Prepare for my ML exam", days=4, daily_hours=2.0, document_id=doc["id"])
    assert result["status"] == "completed"
    assert len(result["plan"]["days"]) == 4
    assert result["plan"]["source"] == "ml_revision_notes.txt"
    assert any("read the full uploaded document" in t for t in result["trace"])


def test_03_document_ingestion_and_vector_search():
    """Task 3 (External Tool - Sample Task 2): Ingest sample notes and retrieve via Supabase pgvector."""
    chunks = load_and_chunk_document("sample_data/ml_revision_notes.txt", topic="Machine Learning")
    assert len(chunks) >= 1
    memory = SupabaseMemoryClient()
    text = "\n\n".join(c.content for c in chunks)
    doc, _ = memory.save_document("ml_revision_notes.txt", "Machine Learning", text, 1)
    again, created = memory.save_document("ml_revision_notes.txt", "Machine Learning", text, 1)
    assert not created and again["id"] == doc["id"]  # same file is never stored or embedded twice
    hits = memory.search_document(doc["id"], "What is overfitting and regularization?", match_count=2)
    assert len(hits) >= 1 and all(h["document_id"] == doc["id"] for h in hits)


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


def test_06_weak_topics_to_revision_plan():
    """Task 6 (Multi-step - Sample Task 3): quiz -> Evaluator finds weak topics -> Planner revision plan."""
    s1 = run_study_workflow("Quiz me on supervised learning", task_mode="evaluate", num_questions=4, subject="Supervised learning")
    quiz = s1["quiz"]
    answers = {str(q["id"]): (q["correct_answer"] if i == 0 else "WRONG_OPTION") for i, q in enumerate(quiz)}
    s2 = run_quiz_evaluation_workflow(goal=s1["goal"], quiz=quiz, quiz_answers=answers, subject="Supervised learning")
    weak = s2["quiz_results"]["weak_topics"]
    assert s2["quiz_results"]["score_percent"] < 100.0 and weak
    assert not s2.get("plan")  # evaluate mode never re-plans by itself
    s3 = run_study_workflow("Revision plan for supervised learning", days=2, focus_topics=weak)
    assert len(s3["plan"]["days"]) == 2
    assert any("focused on" in step for step in s3["trace"])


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


def test_11_plan_pdf_and_scoring_tools():
    """Task 11 (Tools): Verify plan PDF export and deterministic quiz scoring."""
    pdf = generate_plan_pdf(
        {"subject": "ML \u2014 exam", "days": [{"day": 1, "topic": "Regression", "duration_hours": 2, "objectives": ["MSE \u2192 R\u00b2"]}]}
    )
    assert pdf.startswith(b"%PDF")
    scored = evaluate_quiz_answers(
        [{"id": 1, "topic": "Metrics", "question": "Q1", "correct_answer": "A", "explanation": "Because A"}],
        {"1": "B"},
    )
    assert scored["score_percent"] == 0.0
    assert scored["weak_topics"] == ["Metrics"]
    assert keyword_grade("Overfitting means the model memorizes training noise", ["model memorizes training noise"])
    assert not keyword_grade("No idea", ["model memorizes training noise"])


def test_12_fastapi_endpoints_and_validation():
    """Task 12 (API Integration & Invalid Input): Verify FastAPI /health, validation, and /plan-pdf."""
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        bad = client.post("/api/run-goal", json={"goal": "ab", "days": 0})
        assert bad.status_code == 422
        bad_mode = client.post("/api/run-goal", json={"goal": "Study ML", "task_mode": "write_my_essay"})
        assert bad_mode.status_code == 422
        bad_file = client.post(
            "/api/upload-notes",
            files={"file": ("malware.exe", b"xyz", "application/octet-stream")},
            data={"topic": "ML"},
        )
        assert bad_file.status_code == 400
        pdf = client.post(
            "/api/plan-pdf",
            json={"plan": {"subject": "ML", "days": [{"day": 1, "topic": "Trees", "duration_hours": 2, "objectives": ["Gini"]}]}},
        )
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert client.post("/api/plan-pdf", json={"plan": {"days": []}}).status_code == 400


def test_13_content_mode_quiz_count_and_type():
    """Task 13 (Content, quiz only): exact number of MCQs, each answer is one of its options."""
    result = run_study_workflow(
        goal="Practice quiz on Machine Learning",
        task_mode="content",
        content_output="quiz",
        quiz_type="mcq",
        num_questions=7,
        subject="Machine Learning",
    )
    assert result["status"] == "completed"
    assert not result.get("plan") and not result.get("study_summary")
    assert len(result["quiz"]) == 7
    assert all(q["type"] == "mcq" and q["correct_answer"] in q["options"] for q in result["quiz"])


def test_13b_short_answer_quiz_is_graded():
    """Task 13b (Short answers): generated with key points and graded by the Evaluator."""
    s1 = run_study_workflow("Quiz me on overfitting", task_mode="evaluate", quiz_type="short", num_questions=3, subject="Overfitting")
    quiz = s1["quiz"]
    assert len(quiz) == 3 and all(q["type"] == "short" and q["key_points"] for q in quiz)
    answers = {str(quiz[0]["id"]): quiz[0]["correct_answer"]}
    s2 = run_quiz_evaluation_workflow(goal=s1["goal"], quiz=quiz, quiz_answers=answers, subject="Overfitting")
    breakdown = s2["quiz_results"]["breakdown"]
    assert breakdown[0]["is_correct"] is True
    assert breakdown[1]["is_correct"] is False  # unanswered


def test_13c_document_reading_and_local_fallback():
    """Task 13c (Document reading): bad input is rejected; identical documents are stored once."""
    import pytest

    with pytest.raises(ValueError):
        extract_document(b"", "empty.pdf")
    with pytest.raises(ValueError):
        extract_document(b"not a pdf", "broken.pdf")
    assert "overfitting" in extract_document(open("sample_data/ml_revision_notes.txt", "rb").read(), "n.txt").text.lower()
    doc1, created1 = save_local_document("a.txt", "t", "same text", 1)
    doc2, created2 = save_local_document("b.txt", "t", "same text", 1)
    assert created1 and not created2 and doc1["id"] == doc2["id"]
    assert load_document(doc1["id"])["full_text"] == "same text"



def test_14_router_policy_validator():
    """Task 14 (Offline / Router correctness): deterministic policy used to validate LLM routing."""
    assert expected_route({"task_mode": "plan"}) == "planner"
    assert expected_route({"task_mode": "plan", "plan": {"days": [1]}}) == "finish"
    assert expected_route({"task_mode": "plan", "plan": {"days": [1]}, "weak_topics": ["X"]}) == "planner"
    assert expected_route({"task_mode": "content"}) == "content"
    assert expected_route({"task_mode": "content", "study_summary": "notes"}) == "finish"
    assert expected_route({"task_mode": "evaluate"}) == "content"
    assert expected_route({"task_mode": "evaluate", "quiz": [1]}) == "finish"
    assert expected_route({"task_mode": "evaluate", "quiz": [1], "quiz_answers": {"1": "A"}}) == "evaluator"
    graded = {"task_mode": "evaluate", "quiz": [1], "quiz_answers": {"1": "A"}, "quiz_results": {}, "weak_topics": ["X"]}
    graded["quiz_results"] = {"score_percent": 0}
    assert expected_route(graded) == "finish"
    assert expected_route({"task_mode": "plan"}, enabled={"content"}) == "finish"


def test_15_streaming_endpoint_reports_live_agent_progress():
    """Task 15 (Multi-step, live UI feed): SSE stream emits active/step/done events per agent."""
    with TestClient(app) as client:
        with client.stream(
            "POST",
            "/api/run-goal/stream",
            json={"goal": "Summarize the key ideas of decision trees", "task_mode": "content", "content_output": "summary", "subject": "Decision trees"},
        ) as res:
            assert res.status_code == 200
            events = [json.loads(line[6:]) for line in res.iter_lines() if line.startswith("data: ")]
    kinds = [e["event"] for e in events]
    assert kinds[0] == "active" and kinds[-1] == "done"
    steps = [e["agent"] for e in events if e["event"] == "step"]
    assert steps[0] == "router" and "content" in steps and "planner" not in steps
    final = events[-1]["state"]
    assert final["status"] == "completed"
    assert final["study_summary"]
    assert final["metrics"]["steps"] >= 2


def test_16_mlflow_run_tracking():
    """Task 16 (MLOps logging): each workflow run is logged to MLflow with params, metrics and trace."""
    import mlflow

    result = run_study_workflow(
        goal="Create a 3-question quiz on linear regression",
        task_mode="content",
        content_output="quiz",
        num_questions=3,
    )
    run_id = result.get("mlflow_run_id")
    assert run_id, "MLflow run id missing (is MLFLOW_ENABLED=true?)"
    run = mlflow.get_run(run_id)
    assert run.data.params["task_mode"] == "content"
    assert run.data.params["llm_model"]
    assert "duration_seconds" in run.data.metrics
    assert 0.0 <= run.data.metrics["router_accuracy"] <= 1.0
    assert run.data.tags["workflow"] == "study_goal"

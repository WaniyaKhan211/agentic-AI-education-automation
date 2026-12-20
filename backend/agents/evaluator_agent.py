"""Evaluator Agent for grading quizzes, detecting weak topics, and triggering re-planning.

Role & Responsibilities (Assignment 2 - Task C1 & C3):
- Grades the student's quiz answers using the deterministic scoring tool.
- Identifies weak topics and persists quiz results + progress to Supabase.
- Signals weak_topics in AgentState so the Router Agent delegates back to the
  Planning & Scheduling Agent for adaptive re-planning.
"""

from backend.agents.state import AgentState
from backend.memory.supabase_client import SupabaseMemoryClient
from backend.tools.scoring_tool import evaluate_quiz_answers


def evaluator_node(state: AgentState) -> dict:
    """LangGraph node for the Evaluator Agent."""
    trace = list(state.get("trace", []))
    quiz = state.get("quiz") or []
    quiz_answers = state.get("quiz_answers") or {}
    plan_id = state.get("plan_id")
    subject = state.get("subject") or state.get("goal") or "General"

    if not quiz:
        retries = state.get("retries", 0) + 1
        trace.append("Evaluator error: No quiz questions available to evaluate.")
        return {
            "retries": retries,
            "error": "No quiz questions available to evaluate.",
            "trace": trace,
        }

    try:
        results = evaluate_quiz_answers(quiz=quiz, user_answers=quiz_answers)
    except Exception as exc:
        retries = state.get("retries", 0) + 1
        trace.append(f"Evaluator error (retry {retries}): {exc}")
        return {
            "retries": retries,
            "error": f"Evaluator failed: {exc}",
            "trace": trace,
        }

    weak_topics = results["weak_topics"]
    completed_topics = [
        item["topic"]
        for item in results["breakdown"]
        if item["is_correct"] and item["topic"] not in weak_topics
    ]

    # Persist quiz history & progress to Supabase (non-fatal if DB fails)
    try:
        memory = SupabaseMemoryClient()
        memory.save_quiz_result(
            plan_id=plan_id,
            topic=subject,
            questions_json=quiz,
            answers_json=quiz_answers,
            score=results["score_percent"],
            weak_topics=weak_topics,
        )
        memory.save_user_progress(
            plan_id=plan_id,
            completed_topics=list(dict.fromkeys(completed_topics)),
            weak_topics=weak_topics,
            notes=f"Quiz scored {results['score_percent']}% ({results['correct_count']}/{results['total_questions']}).",
        )
    except Exception as db_exc:
        trace.append(f"Evaluator DB warning: {db_exc}")

    trace.append(
        f"Evaluator: Scored {results['score_percent']}% "
        f"({results['correct_count']}/{results['total_questions']}). "
        + (f"Weak topics detected: {weak_topics}" if weak_topics else "No weak topics detected.")
    )

    return {
        "quiz_results": results,
        "weak_topics": weak_topics,
        "error": "",
        "trace": trace,
    }

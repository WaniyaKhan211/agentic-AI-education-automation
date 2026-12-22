"""Evaluator Agent: grades quizzes, finds weak topics, records progress.

- Multiple-choice: deterministic scoring tool.
- Short answers: LLM grader compares each answer with the model answer and key
  points; if the LLM call fails, the keyword-overlap fallback tool grades them.
- Saves the quiz result and progress to Supabase and puts the weak topics in the
  shared state, so they can be handed to the Planning Agent for a revision plan.
"""

import json

from backend.agents.common import get_llm
from backend.agents.state import AgentState, ShortAnswerGrades
from backend.memory.supabase_client import get_memory
from backend.tools.scoring_tool import evaluate_quiz_answers

GRADER_PROMPT = """You grade a student's short answers.
For each question, mark is_correct = true when the answer states the key points correctly,
even in different words or with small spelling mistakes. Mark false when a key point is
missing or wrong. Give one short, encouraging sentence of feedback per question.
"""


def _grade_short_answers(quiz: list[dict], answers: dict, trace: list[str]) -> dict[str, dict]:
    items = [
        {
            "id": q["id"],
            "question": q.get("question", ""),
            "model_answer": q.get("correct_answer", ""),
            "key_points": q.get("key_points", []),
            "student_answer": str(answers.get(str(q["id"]), "")).strip(),
        }
        for q in quiz
        if q.get("type") == "short" and str(answers.get(str(q["id"]), "")).strip()
    ]
    if not items:
        return {}
    try:
        out = get_llm().with_structured_output(ShortAnswerGrades).invoke(
            [{"role": "system", "content": GRADER_PROMPT}, {"role": "user", "content": json.dumps(items)}]
        )
        grades = {str(g.id): {"is_correct": g.is_correct, "feedback": g.feedback} for g in out.grades}
        trace.append(f"Evaluator: LLM graded {len(grades)} short answer(s).")
        return grades
    except Exception as exc:
        trace.append(f"Evaluator: LLM grader failed ({exc}); used the keyword fallback grader.")
        return {}


def evaluator_node(state: AgentState) -> dict:
    """LangGraph node for the Evaluator Agent."""
    trace = list(state.get("trace", []))
    quiz = state.get("quiz") or []
    answers = state.get("quiz_answers") or {}
    subject = state.get("subject") or state.get("goal") or "General"

    if not quiz:
        trace.append("Evaluator error: no quiz questions to evaluate.")
        return {"retries": state.get("retries", 0) + 1, "error": "No quiz questions available to evaluate.", "trace": trace}

    try:
        results = evaluate_quiz_answers(quiz, answers, short_grades=_grade_short_answers(quiz, answers, trace))
    except Exception as exc:
        retries = state.get("retries", 0) + 1
        trace.append(f"Evaluator error (retry {retries}): {exc}")
        return {"retries": retries, "error": f"Evaluator failed: {exc}", "trace": trace}

    weak = results["weak_topics"]
    memory = get_memory()
    if memory:
        try:
            memory.save_quiz_result(
                plan_id=state.get("plan_id"),
                topic=subject,
                questions_json=quiz,
                answers_json=answers,
                score=results["score_percent"],
                weak_topics=weak,
                quiz_type=quiz[0].get("type", "mcq"),
                document_id=state.get("document_id") if (state.get("document_id") or 0) > 0 else None,
            )
            strong = [b["topic"] for b in results["breakdown"] if b["is_correct"] and b["topic"] not in weak]
            memory.save_user_progress(
                plan_id=state.get("plan_id"),
                completed_topics=list(dict.fromkeys(strong)),
                weak_topics=weak,
                notes=f"Quiz scored {results['score_percent']}% ({results['correct_count']}/{results['total_questions']}).",
            )
            trace.append("Evaluator: saved quiz result and progress to Supabase.")
        except Exception as db_exc:
            trace.append(f"Evaluator DB warning: {db_exc}")

    trace.append(
        f"Evaluator: scored {results['score_percent']}% ({results['correct_count']}/{results['total_questions']}). "
        + (f"Weak topics: {weak}" if weak else "No weak topics.")
    )
    return {"quiz_results": results, "weak_topics": weak, "error": "", "trace": trace}

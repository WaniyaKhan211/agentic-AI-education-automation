"""Quiz scoring and weak-topic detection tool for the Evaluator Agent.

Tool Purpose & Justification (Assignment 2 - Task C2):
- Deterministically grades a student's quiz submission against the generated
  practice quiz, avoiding LLM hallucination in arithmetic or grading.
- Identifies specific weak topics from incorrect/unanswered questions so the
  Router and Planning Agents can adaptively update the remaining study plan.
"""

from typing import Any


def evaluate_quiz_answers(
    quiz: list[dict[str, Any]],
    user_answers: dict[str, Any],
) -> dict[str, Any]:
    """Score user_answers against quiz questions and return score + weak_topics."""
    if not quiz:
        raise ValueError("Cannot evaluate an empty quiz.")

    normalized_answers = {str(k): str(v).strip() for k, v in (user_answers or {}).items()}
    breakdown: list[dict[str, Any]] = []
    weak_topics: list[str] = []
    correct_count = 0

    for idx, q in enumerate(quiz, start=1):
        qid = str(q.get("id", idx))
        topic = str(q.get("topic", "General")).strip() or "General"
        correct_answer = str(q.get("correct_answer", "")).strip()
        selected = normalized_answers.get(qid, "")
        is_correct = bool(selected) and (selected.lower() == correct_answer.lower())

        if is_correct:
            correct_count += 1
        elif topic not in weak_topics:
            weak_topics.append(topic)

        breakdown.append(
            {
                "id": q.get("id", idx),
                "topic": topic,
                "question": q.get("question", ""),
                "selected": selected or "(No answer)",
                "correct_answer": correct_answer,
                "is_correct": is_correct,
                "explanation": q.get("explanation", ""),
            }
        )

    total = len(quiz)
    score_percent = round((correct_count / total) * 100.0, 2)

    return {
        "correct_count": correct_count,
        "total_questions": total,
        "score_percent": score_percent,
        "weak_topics": weak_topics,
        "breakdown": breakdown,
    }

"""Quiz scoring and weak-topic detection tool for the Evaluator Agent.

- Multiple-choice answers are graded deterministically (exact option match),
  so the score never depends on an LLM.
- Short answers are graded by the Evaluator's LLM grader; when that is not
  available, ``keyword_grade`` is the fallback tool (key-point overlap).
- Topics of wrong or unanswered questions become the weak topics that the
  Planning Agent can turn into a revision plan.
"""

import re
from typing import Any

_STOP = {"the", "a", "an", "of", "and", "or", "to", "in", "is", "are", "for", "on", "with", "by", "it", "that", "this", "as", "be"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP and len(w) > 2}


def keyword_grade(answer: str, key_points: list[str], model_answer: str = "") -> bool:
    """Fallback short-answer grader: correct if most key points are mentioned."""
    said = _words(answer)
    if not said:
        return False
    points = key_points or [model_answer]
    hits = 0
    for point in points:
        words = _words(point)
        if words and len(words & said) / len(words) >= 0.5:
            hits += 1
    return hits / max(len(points), 1) >= 0.5


def evaluate_quiz_answers(
    quiz: list[dict[str, Any]],
    user_answers: dict[str, Any],
    short_grades: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Score user_answers against quiz questions and return score + weak_topics.

    ``short_grades`` maps question id -> {"is_correct": bool, "feedback": str}
    for short-answer questions already graded by the LLM grader.
    """
    if not quiz:
        raise ValueError("Cannot evaluate an empty quiz.")

    answers = {str(k): str(v).strip() for k, v in (user_answers or {}).items()}
    short_grades = short_grades or {}
    breakdown: list[dict[str, Any]] = []
    weak_topics: list[str] = []
    correct_count = 0

    for idx, q in enumerate(quiz, start=1):
        qid = str(q.get("id", idx))
        topic = str(q.get("topic", "General")).strip() or "General"
        correct_answer = str(q.get("correct_answer", "")).strip()
        selected = answers.get(qid, "")
        feedback = ""
        if not selected:
            is_correct = False
        elif q.get("type") == "short":
            grade = short_grades.get(qid)
            if grade is not None:
                is_correct, feedback = bool(grade.get("is_correct")), grade.get("feedback", "")
            else:
                is_correct = keyword_grade(selected, q.get("key_points") or [], correct_answer)
        else:
            is_correct = selected.lower() == correct_answer.lower()

        if is_correct:
            correct_count += 1
        elif topic not in weak_topics:
            weak_topics.append(topic)

        breakdown.append(
            {
                "id": q.get("id", idx),
                "type": q.get("type", "mcq"),
                "topic": topic,
                "question": q.get("question", ""),
                "selected": selected,
                "correct_answer": correct_answer,
                "is_correct": is_correct,
                "feedback": feedback,
                "explanation": q.get("explanation", ""),
            }
        )

    total = len(quiz)
    return {
        "correct_count": correct_count,
        "total_questions": total,
        "score_percent": round((correct_count / total) * 100.0, 2),
        "weak_topics": weak_topics,
        "breakdown": breakdown,
    }

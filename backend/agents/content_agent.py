"""Content Agent: reads lecture notes, finds study material, writes summaries and quizzes.

Sources, in order of priority:
1. The uploaded lecture document (read in full, see agents/common.py).
2. Without a document: Tavily web search (with fallback) plus notes already in
   Supabase memory that match the topic. New web results are saved to memory.

Outputs (chosen by the user): a study summary, a quiz, or both. A quiz is either
multiple-choice (4 options) or short-answer, with the number of questions the
user asked for.
"""

from backend.agents.common import document_context, get_llm
from backend.agents.state import AgentState, MCQQuiz, ShortQuiz
from backend.memory.supabase_client import get_memory
from backend.tools.web_search_tool import search_study_resources

SUMMARY_PROMPT = """You are the Content Agent of a study automation system.
Write clear study notes in Markdown from the source material.
- Start with a one-paragraph overview, then one '##' section per main topic.
- Use short bullet points; define every key term; keep formulas and worked examples.
- Use only facts from the sources. If the sources do not cover something, leave it out.
- Do not use LaTeX or $ signs. Write formulas in plain text inside backticks, e.g. `w = w - lr * dL/dw`.
- Do not use tables. Put code examples in ``` fenced blocks of at most 10 lines.
- End with a '## Key takeaways' list of 4-6 bullets.
"""

QUIZ_PROMPT = """You are the Content Agent of a study automation system.
Write practice questions that test understanding, not trivia.
- Cover different topics of the source evenly; give every question a short topic label.
- Base every question and answer only on the sources.
- Multiple-choice: exactly 4 options, one clearly correct, plausible distractors,
  correct_answer copied exactly from the options, no "all of the above".
- Short-answer: answerable in 1-3 sentences; list the key points a correct answer must contain.
"""


def _gather_sources(state: AgentState, trace: list[str]) -> tuple[str, list[dict], str]:
    """Return (source_text, resources, subject)."""
    goal = state.get("goal", "")
    subject = state.get("subject") or goal
    doc_name, doc_text = document_context(state, focus=goal, trace=trace, agent="Content")
    if doc_text:
        return f"Lecture document '{doc_name}':\n<<<\n{doc_text}\n>>>", [], doc_name

    memory = get_memory()
    stored: list[dict] = []
    if memory:
        try:
            stored = [n for n in memory.search_notes(query=subject, match_count=6) if n.get("similarity", 0) >= 0.6]
            trace.append(f"Content: found {len(stored)} relevant note chunk(s) in Supabase memory.")
        except Exception as exc:
            trace.append(f"Content memory warning (continuing without stored notes): {exc}")

    search = search_study_resources(query=subject, max_results=4)
    resources = [r for r in search.get("results", []) if r.get("url")]
    trace.append(
        f"Content: found {len(resources)} web resource(s)"
        + (" (search fallback used)." if search.get("used_fallback") else " via Tavily.")
    )
    if memory and resources:
        try:
            saved = memory.store_web_resources(resources, topic=subject)
            if saved:
                trace.append(f"Content: saved {saved} new web resource(s) to Supabase memory.")
        except Exception as exc:
            trace.append(f"Content DB save warning: {exc}")

    parts = [f"- {n.get('content', '')}" for n in stored]
    parts += [f"- {r.get('title', '')} ({r['url']}): {r.get('content', '')}" for r in resources]
    if not parts:
        trace.append("Content: no external sources available; using the model's own knowledge of the topic.")
        return f"Topic: {subject}. No external sources were found; use well-established textbook knowledge.", [], subject
    return f"Topic: {subject}\nSources:\n" + "\n".join(parts), resources, subject


def _make_quiz(source: str, goal: str, quiz_type: str, n: int) -> list[dict]:
    schema = MCQQuiz if quiz_type == "mcq" else ShortQuiz
    kind = "multiple-choice" if quiz_type == "mcq" else "short-answer"
    out = get_llm().with_structured_output(schema).invoke(
        [
            {"role": "system", "content": QUIZ_PROMPT},
            {"role": "user", "content": f"Student request: {goal}\n\n{source}\n\nWrite exactly {n} {kind} questions."},
        ]
    )
    quiz = []
    for i, q in enumerate(out.questions[:n], start=1):
        item = q.model_dump()
        item["id"] = i
        item["type"] = quiz_type
        if quiz_type == "mcq":
            # Make sure the stored answer is one of the options (models sometimes return "B" or a paraphrase).
            ans = item["correct_answer"].strip()
            if ans not in item["options"]:
                letters = {"A": 0, "B": 1, "C": 2, "D": 3}
                key = ans.rstrip(").:").upper()
                match = next((o for o in item["options"] if o.strip().lower() == ans.lower()), None)
                if match is None and key in letters:
                    match = item["options"][letters[key]]
                if match is None:
                    continue  # drop a question whose answer cannot be verified
                item["correct_answer"] = match
        quiz.append(item)
    for i, item in enumerate(quiz, start=1):
        item["id"] = i
    return quiz


def content_node(state: AgentState) -> dict:
    """LangGraph node for the Content Agent."""
    trace = list(state.get("trace", []))
    goal = state.get("goal", "")
    mode = state.get("task_mode", "content")
    output = "quiz" if mode == "evaluate" else state.get("content_output", "both")
    quiz_type = state.get("quiz_type", "mcq")
    n = int(state.get("num_questions") or 5)

    source, resources, subject = _gather_sources(state, trace)
    result: dict = {"resources": resources, "subject": subject}

    try:
        if output in ("summary", "both"):
            summary = get_llm().invoke(
                [
                    {"role": "system", "content": SUMMARY_PROMPT},
                    {"role": "user", "content": f"Student request: {goal}\n\n{source}"},
                ]
            )
            result["study_summary"] = summary.text if hasattr(summary, "text") and isinstance(summary.text, str) else str(summary.content)
            trace.append("Content: wrote the study summary.")
        if output in ("quiz", "both"):
            quiz = _make_quiz(source, goal, quiz_type, n)
            if not quiz:
                raise ValueError("the model returned no valid questions")
            result["quiz"] = quiz
            trace.append(f"Content: generated {len(quiz)} {'multiple-choice' if quiz_type == 'mcq' else 'short-answer'} question(s).")
    except Exception as exc:
        retries = state.get("retries", 0) + 1
        trace.append(f"Content error (retry {retries}): {exc}")
        return {**result, "retries": retries, "error": f"Content Agent failed: {exc}", "trace": trace}

    return {**result, "error": "", "trace": trace}

"""Content Agent for retrieving study material, summarizing notes, and generating quizzes.

Role & Responsibilities (Assignment 2 - Task C1, C2 & C3):
- Searches Supabase vector memory for relevant uploaded lecture notes.
- Calls the Tavily web search tool (with fallback) to gather external study resources.
- Stores retrieved resource snippets into Supabase memory for future reuse.
- Synthesizes a structured study summary and generates multiple-choice practice questions.
"""

from langchain_google_genai import ChatGoogleGenerativeAI
from backend.agents.state import AgentState, ContentOutput
from backend.config import config
from backend.memory.supabase_client import SupabaseMemoryClient
from backend.tools.document_loader import chunk_text
from backend.tools.web_search_tool import search_study_resources

CONTENT_SYSTEM_PROMPT = """You are the Content Agent for an Educational Task Automation System.
Your responsibilities:
1. Synthesize a clear, well-structured study summary from the provided notes and web resources.
2. Generate 5 high-quality multiple-choice practice questions covering the key topics in the study plan.
3. Each question must have exactly 4 options, `correct_answer` matching one of the 4 options verbatim, a `topic` label, and a brief `explanation`.
"""


def _build_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=config.gemini_model,
        google_api_key=config.gemini_api_key,
    )


def content_node(state: AgentState) -> dict:
    """LangGraph node for the Content Agent."""
    trace = list(state.get("trace", []))
    goal = state.get("goal", "")
    task_mode = state.get("task_mode", "full")
    num_questions = state.get("num_questions") or (10 if task_mode == "quiz_only" else 5)
    plan = state.get("plan") or {}
    subject = state.get("uploaded_notes_topic") or state.get("subject") or plan.get("subject") or goal
    days = plan.get("days", [])

    # Extract up to 3 core topics from the study plan
    topics = [d.get("topic", "") for d in days if d.get("topic")][:3]
    if not topics:
        topics = [subject]

    # 1. Retrieve relevant chunks from Supabase vector memory
    retrieved_notes: list[dict] = []
    memory: SupabaseMemoryClient | None = None
    try:
        memory = SupabaseMemoryClient()
        retrieved_notes = memory.search_notes(query=subject, match_count=4)
        trace.append(f"Content: Retrieved {len(retrieved_notes)} note chunk(s) from Supabase vector memory.")
    except Exception as mem_exc:
        trace.append(f"Content memory warning (continuing without stored notes): {mem_exc}")

    # 2. Search external study resources via Tavily (with fallback)
    all_resources: list[dict] = []
    used_fallback = False
    for topic in topics[:2]:
        search_res = search_study_resources(query=f"{subject} {topic}", max_results=2)
        if search_res.get("used_fallback"):
            used_fallback = True
        for item in search_res.get("results", []):
            item["topic"] = topic
            all_resources.append(item)

    trace.append(
        f"Content: Gathered {len(all_resources)} web resource(s) via Tavily"
        + (" (with fallback)." if used_fallback else ".")
    )

    # 3. Save new web resource snippets into Supabase memory
    if memory and all_resources:
        try:
            combined_web_text = "\n\n".join(
                f"{r.get('title', '')}\n{r.get('content', '')}"
                for r in all_resources
                if r.get("url")
            )
            if combined_web_text.strip():
                web_chunks = chunk_text(
                    text=combined_web_text,
                    source_name=f"tavily_{subject.lower().replace(' ', '_')[:30]}",
                    topic=subject,
                )
                saved_count = memory.store_document_chunks(web_chunks[:4])
                trace.append(f"Content: Saved {saved_count} web resource chunk(s) to Supabase memory.")
        except Exception as save_exc:
            trace.append(f"Content DB save warning: {save_exc}")

    # 4. Synthesize study summary and practice quiz using Gemini
    notes_context = "\n".join(
        f"- [{n.get('source_name', 'notes')}] {n.get('content', '')[:400]}"
        for n in retrieved_notes
    ) or "No uploaded notes found."

    web_context = "\n".join(
        f"- {r.get('title', '')} ({r.get('url', 'local')}): {r.get('content', '')[:400]}"
        for r in all_resources
    ) or "No external web resources."

    user_prompt = (
        f"Subject: {subject}\n"
        f"Goal: {goal}\n"
        f"Mode: {task_mode}\n"
        f"Key Topics: {', '.join(topics)}\n\n"
        f"Stored Notes Context:\n{notes_context}\n\n"
        f"Web Resources Context:\n{web_context}\n\n"
        f"Generate a concise study_summary and {num_questions} multiple-choice quiz questions."
    )

    try:
        llm = _build_llm().with_structured_output(ContentOutput)
        output: ContentOutput = llm.invoke(
            [
                {"role": "system", "content": CONTENT_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]
        )
        quiz_dicts = [q.model_dump() for q in output.quiz]
        trace.append(f"Content: Generated study summary and {len(quiz_dicts)} practice quiz questions.")
        return {
            "resources": all_resources,
            "study_summary": output.study_summary,
            "quiz": quiz_dicts,
            "error": "",
            "trace": trace,
        }
    except Exception as exc:
        retries = state.get("retries", 0) + 1
        trace.append(f"Content error (retry {retries}): {exc}")
        return {
            "resources": all_resources,
            "retries": retries,
            "error": f"Content Agent failed: {exc}",
            "trace": trace,
        }

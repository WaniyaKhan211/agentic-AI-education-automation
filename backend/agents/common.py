"""Helpers shared by the agents: the LLM client and uploaded-document context."""

from functools import lru_cache
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI

from backend.config import config
from backend.memory.supabase_client import get_memory, load_document

# Gemini Flash models take ~1M tokens, but sending a whole textbook on every
# call is slow and expensive. Documents up to this size are sent in full;
# longer ones are reduced to their most relevant chunks via vector search.
FULL_TEXT_LIMIT = 60_000


@lru_cache(maxsize=1)
def get_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(model=config.gemini_model, google_api_key=config.gemini_api_key)


def document_context(state: dict[str, Any], focus: str, trace: list[str], agent: str) -> tuple[str, str]:
    """Return (document_name, text) for the uploaded lecture, or ("", "") if none.

    Short documents are returned whole so nothing is missed. For long documents
    the opening part (usually the outline) is kept and the rest is replaced by the
    chunks most similar to ``focus`` (Supabase vector search inside that document).
    """
    document_id = state.get("document_id")
    if document_id is None:
        return "", ""
    try:
        doc = load_document(document_id)
    except Exception as exc:
        trace.append(f"{agent}: could not load the uploaded document ({exc}).")
        return "", ""
    if not doc:
        trace.append(f"{agent}: uploaded document {document_id} was not found in memory.")
        return "", ""

    name = doc.get("filename", "uploaded notes")
    text = doc.get("full_text", "")
    if len(text) <= FULL_TEXT_LIMIT:
        trace.append(f"{agent}: read the full uploaded document '{name}' ({len(text):,} characters).")
        return name, text

    head = text[:15_000]
    memory = get_memory()
    if memory and document_id > 0:
        try:
            hits = memory.search_document(document_id, focus, match_count=30)
            hits.sort(key=lambda h: h.get("chunk_index", 0))
            body = "\n\n".join(h["content"] for h in hits)[: FULL_TEXT_LIMIT - len(head)]
            trace.append(
                f"{agent}: '{name}' is long ({len(text):,} characters); used its outline plus "
                f"{len(hits)} most relevant section(s) from Supabase vector search."
            )
            return name, f"{head}\n\n[... relevant sections ...]\n\n{body}"
        except Exception as exc:
            trace.append(f"{agent}: vector search failed ({exc}); using the first part of the document.")
    trace.append(f"{agent}: '{name}' is long; used its first {FULL_TEXT_LIMIT:,} characters.")
    return name, text[:FULL_TEXT_LIMIT]

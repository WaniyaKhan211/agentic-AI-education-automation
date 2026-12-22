"""Supabase PostgreSQL + pgvector memory for documents, notes, plans, quizzes and progress.

Efficiency rules this client follows:
- One Supabase client and one Gemini client per process (``get_memory()`` is cached).
- Embeddings are requested in batches (one API call per 100 chunks), not one per chunk.
- An uploaded document is stored once, keyed by its SHA-256 hash. Uploading the
  same file again returns the stored copy: no re-extraction, no re-embedding.
- Web resources are stored once per URL.
- Agents read a document's full text with one row lookup, and use vector search
  (scoped to that document) only when they need the parts about specific topics.
"""

from functools import lru_cache
import hashlib
import threading
from typing import Any

from backend.config import config
from backend.tools.document_loader import DocumentChunk, chunk_text

EMBED_BATCH = 100
EMBED_DIM = 768


class SupabaseMemoryClient:
    """Handles vector storage, similarity search, and persistent agent memory in Supabase."""

    def __init__(self) -> None:
        missing = [k for k in config.validate_required_keys() if k in {"SUPABASE_URL", "SUPABASE_KEY", "GEMINI_API_KEY"}]
        if missing:
            raise EnvironmentError(f"Missing required environment variables for memory client: {', '.join(missing)}")
        from google import genai
        from supabase import create_client

        self.client = create_client(config.supabase_url, config.supabase_key)
        self.genai_client = genai.Client(api_key=config.gemini_api_key)

    # ---- embeddings -----------------------------------------------------------
    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        """Embed many texts with as few API calls as possible."""
        from google.genai import types

        vectors: list[list[float]] = []
        for i in range(0, len(texts), EMBED_BATCH):
            batch = [t[:8000] for t in texts[i : i + EMBED_BATCH]]
            response = self.genai_client.models.embed_content(
                model=config.embedding_model,
                contents=batch,
                config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBED_DIM),
            )
            vectors.extend(e.values for e in response.embeddings)
        return vectors

    def embed_text(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        if not text.strip():
            raise ValueError("Cannot embed empty text.")
        return self.embed_texts([text], task_type)[0]

    def _insert_chunks(self, chunks: list[DocumentChunk], document_id: int | None = None) -> int:
        if not chunks:
            return 0
        vectors = self.embed_texts([c.content for c in chunks])
        rows = [
            {
                "document_id": document_id,
                "source_name": c.source_name,
                "topic": c.topic,
                "chunk_index": c.chunk_index,
                "content": c.content,
                "metadata": c.metadata,
                "embedding": v,
            }
            for c, v in zip(chunks, vectors)
        ]
        inserted = 0
        for i in range(0, len(rows), 200):
            inserted += len(self.client.table("notes_chunks").insert(rows[i : i + 200]).execute().data or [])
        return inserted

    def store_document_chunks(self, chunks: list[DocumentChunk]) -> int:
        """Embed (in batches) and insert chunks that do not belong to a stored document."""
        return self._insert_chunks(chunks)

    # ---- documents ------------------------------------------------------------
    def save_document(self, filename: str, topic: str, full_text: str, page_count: int) -> tuple[dict[str, Any], bool]:
        """Store a document once. Returns (row, created)."""
        content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
        existing = (
            self.client.table("documents")
            .select("id, filename, topic, page_count, char_count, created_at")
            .eq("content_hash", content_hash)
            .limit(1)
            .execute()
            .data
        )
        if existing:
            return existing[0], False

        row = (
            self.client.table("documents")
            .insert(
                {
                    "filename": filename,
                    "topic": topic,
                    "content_hash": content_hash,
                    "full_text": full_text,
                    "page_count": page_count,
                    "char_count": len(full_text),
                }
            )
            .execute()
            .data[0]
        )
        chunks = chunk_text(full_text, source_name=filename, topic=topic)
        row["chunks_stored"] = self._insert_chunks(chunks, document_id=row["id"])
        row.pop("full_text", None)
        return row, True

    def get_document(self, document_id: int) -> dict[str, Any] | None:
        data = self.client.table("documents").select("*").eq("id", document_id).limit(1).execute().data
        return data[0] if data else None

    def search_document(self, document_id: int, query: str, match_count: int = 6) -> list[dict[str, Any]]:
        """Vector search restricted to one uploaded document."""
        return self._match(query, match_count, filter_document_id=document_id)

    def search_notes(self, query: str, match_count: int = 5, filter_topic: str | None = None) -> list[dict[str, Any]]:
        """Vector search over everything stored (documents and saved web resources)."""
        return self._match(query, match_count, filter_topic=filter_topic)

    def _match(self, query: str, match_count: int, filter_topic: str | None = None, filter_document_id: int | None = None):
        params = {
            "query_embedding": self.embed_text(query, task_type="RETRIEVAL_QUERY"),
            "match_count": match_count,
            "filter_topic": filter_topic,
            "filter_document_id": filter_document_id,
        }
        return self.client.rpc("match_notes_chunks", params).execute().data or []

    # ---- web resources --------------------------------------------------------
    def store_web_resources(self, resources: list[dict[str, Any]], topic: str) -> int:
        """Save web search results once per URL (already stored URLs are skipped)."""
        fresh = {r["url"]: r for r in resources if r.get("url") and r.get("content")}
        if not fresh:
            return 0
        known = self.client.table("notes_chunks").select("source_name").in_("source_name", list(fresh)).execute().data or []
        for row in known:
            fresh.pop(row["source_name"], None)
        chunks = [
            DocumentChunk(
                source_name=url,
                topic=topic,
                chunk_index=0,
                content=f"{r.get('title', '')}\n{r['content']}",
                metadata={"source_name": url, "title": r.get("title", ""), "kind": "web"},
            )
            for url, r in fresh.items()
        ]
        return self._insert_chunks(chunks)

    # ---- plans ----------------------------------------------------------------
    def save_study_plan(self, goal: str, plan_json: dict[str, Any], status: str = "active") -> dict[str, Any]:
        data = self.client.table("study_plans").insert({"goal": goal, "plan_json": plan_json, "status": status}).execute().data
        return data[0] if data else {}

    def update_study_plan(self, plan_id: int, plan_json: dict[str, Any], status: str = "updated") -> dict[str, Any]:
        data = (
            self.client.table("study_plans")
            .update({"plan_json": plan_json, "status": status, "updated_at": "now()"})
            .eq("id", plan_id)
            .execute()
            .data
        )
        return data[0] if data else {}

    def get_recent_study_plans(self, limit: int = 8) -> list[dict[str, Any]]:
        return self.client.table("study_plans").select("*").order("created_at", desc=True).limit(limit).execute().data or []

    # ---- quizzes & progress ---------------------------------------------------
    def save_quiz_result(
        self,
        plan_id: int | None,
        topic: str,
        questions_json: list[dict[str, Any]],
        answers_json: dict[str, Any],
        score: float,
        weak_topics: list[str],
        quiz_type: str = "mcq",
        document_id: int | None = None,
    ) -> dict[str, Any]:
        payload = {
            "plan_id": plan_id,
            "topic": topic,
            "questions_json": questions_json,
            "answers_json": answers_json,
            "score": score,
            "weak_topics": weak_topics,
            "quiz_type": quiz_type,
            "document_id": document_id,
        }
        data = self.client.table("quiz_history").insert(payload).execute().data
        return data[0] if data else {}

    def get_quiz_history(self, limit: int = 10) -> list[dict[str, Any]]:
        return (
            self.client.table("quiz_history")
            .select("id, plan_id, topic, score, weak_topics, quiz_type, created_at")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
            .data
            or []
        )

    def recent_weak_topics(self, limit: int = 5) -> list[str]:
        """Weak topics from the latest quizzes (most recent first, de-duplicated)."""
        topics: list[str] = []
        for row in self.get_quiz_history(limit=limit):
            for t in row.get("weak_topics") or []:
                if t not in topics:
                    topics.append(t)
        return topics

    def save_user_progress(self, plan_id: int | None, completed_topics: list[str], weak_topics: list[str], notes: str = "") -> dict[str, Any]:
        payload = {"plan_id": plan_id, "completed_topics": completed_topics, "weak_topics": weak_topics, "notes": notes}
        data = self.client.table("user_progress").insert(payload).execute().data
        return data[0] if data else {}


@lru_cache(maxsize=1)
def _cached_client() -> SupabaseMemoryClient:
    return SupabaseMemoryClient()


def get_memory() -> SupabaseMemoryClient | None:
    """Shared memory client, or None when Supabase is not configured / unreachable."""
    if not (config.supabase_url and config.supabase_key and config.gemini_api_key):
        return None
    try:
        return _cached_client()
    except Exception:
        return None


# ---- local fallback (no Supabase configured) ---------------------------------
# Keeps uploaded documents in process memory so the app still works for a
# local demo. Nothing here survives a restart.
_LOCAL_DOCS: dict[int, dict[str, Any]] = {}
_LOCAL_LOCK = threading.Lock()


def save_local_document(filename: str, topic: str, full_text: str, page_count: int) -> tuple[dict[str, Any], bool]:
    content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
    with _LOCAL_LOCK:
        for doc in _LOCAL_DOCS.values():
            if doc["content_hash"] == content_hash:
                return {k: v for k, v in doc.items() if k != "full_text"}, False
        doc_id = -(len(_LOCAL_DOCS) + 1)  # negative ids never collide with Supabase ids
        doc = {
            "id": doc_id,
            "filename": filename,
            "topic": topic,
            "content_hash": content_hash,
            "full_text": full_text,
            "page_count": page_count,
            "char_count": len(full_text),
        }
        _LOCAL_DOCS[doc_id] = doc
    return {k: v for k, v in doc.items() if k != "full_text"}, True


def load_document(document_id: int | None) -> dict[str, Any] | None:
    """Fetch a stored document (Supabase or local fallback) including its full text."""
    if document_id is None:
        return None
    if document_id < 0:
        return _LOCAL_DOCS.get(document_id)
    memory = get_memory()
    return memory.get_document(document_id) if memory else None

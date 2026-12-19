"""Supabase PostgreSQL + pgvector memory client for notes, plans, quizzes, and progress."""

from typing import Any
from google import genai
from google.genai import types
from supabase import Client, create_client

from backend.config import config
from backend.tools.document_loader import DocumentChunk


class SupabaseMemoryClient:
    """Handles vector storage, similarity search, and persistent agent memory in Supabase."""

    def __init__(self) -> None:
        missing = config.validate_required_keys()
        missing_db = [k for k in missing if k in {"SUPABASE_URL", "SUPABASE_KEY", "GEMINI_API_KEY"}]
        if missing_db:
            raise EnvironmentError(
                f"Missing required environment variables for memory client: {', '.join(missing_db)}"
            )
        self.client: Client = create_client(config.supabase_url, config.supabase_key)
        self.genai_client = genai.Client(api_key=config.gemini_api_key)

    def embed_text(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        """Generate a 768-dimensional embedding using Google Gemini."""
        if not text.strip():
            raise ValueError("Cannot embed empty text.")
        response = self.genai_client.models.embed_content(
            model=config.embedding_model,
            contents=text,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=768,
            ),
        )
        return response.embeddings[0].values

    def store_document_chunks(self, chunks: list[DocumentChunk]) -> int:
        """Embed and insert DocumentChunks into the notes_chunks table."""
        if not chunks:
            return 0

        rows = []
        for chunk in chunks:
            embedding = self.embed_text(chunk.content, task_type="RETRIEVAL_DOCUMENT")
            rows.append(
                {
                    "source_name": chunk.source_name,
                    "topic": chunk.topic,
                    "chunk_index": chunk.chunk_index,
                    "content": chunk.content,
                    "metadata": chunk.metadata,
                    "embedding": embedding,
                }
            )

        response = self.client.table("notes_chunks").insert(rows).execute()
        return len(response.data or [])

    def search_notes(
        self,
        query: str,
        match_count: int = 5,
        filter_topic: str | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve top matching note chunks from Supabase via pgvector cosine similarity."""
        query_embedding = self.embed_text(query, task_type="RETRIEVAL_QUERY")
        params: dict[str, Any] = {
            "query_embedding": query_embedding,
            "match_count": match_count,
            "filter_topic": filter_topic,
        }
        response = self.client.rpc("match_notes_chunks", params).execute()
        return response.data or []

    def save_study_plan(
        self,
        goal: str,
        plan_json: dict[str, Any] | list[Any],
        status: str = "active",
    ) -> dict[str, Any]:
        """Persist a newly generated study plan."""
        response = (
            self.client.table("study_plans")
            .insert({"goal": goal, "plan_json": plan_json, "status": status})
            .execute()
        )
        return response.data[0] if response.data else {}

    def update_study_plan(
        self,
        plan_id: int,
        plan_json: dict[str, Any] | list[Any],
        status: str = "updated",
    ) -> dict[str, Any]:
        """Update an existing study plan (e.g., after weak-topic re-planning)."""
        response = (
            self.client.table("study_plans")
            .update({"plan_json": plan_json, "status": status, "updated_at": "now()"})
            .eq("id", plan_id)
            .execute()
        )
        return response.data[0] if response.data else {}

    def get_latest_study_plan(self) -> dict[str, Any] | None:
        """Fetch the most recent study plan."""
        response = (
            self.client.table("study_plans")
            .select("*")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return response.data[0] if response.data else None

    def save_quiz_result(
        self,
        plan_id: int | None,
        topic: str,
        questions_json: list[dict[str, Any]],
        answers_json: dict[str, Any],
        score: float,
        weak_topics: list[str],
    ) -> dict[str, Any]:
        """Store quiz submission, score, and detected weak topics."""
        payload = {
            "plan_id": plan_id,
            "topic": topic,
            "questions_json": questions_json,
            "answers_json": answers_json,
            "score": score,
            "weak_topics": weak_topics,
        }
        response = self.client.table("quiz_history").insert(payload).execute()
        return response.data[0] if response.data else {}

    def get_quiz_history(self, limit: int = 10) -> list[dict[str, Any]]:
        """Retrieve recent quiz evaluations."""
        response = (
            self.client.table("quiz_history")
            .select("*")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return response.data or []

    def save_user_progress(
        self,
        plan_id: int | None,
        completed_topics: list[str],
        weak_topics: list[str],
        notes: str = "",
    ) -> dict[str, Any]:
        """Record user progress snapshot."""
        payload = {
            "plan_id": plan_id,
            "completed_topics": completed_topics,
            "weak_topics": weak_topics,
            "notes": notes,
        }
        response = self.client.table("user_progress").insert(payload).execute()
        return response.data[0] if response.data else {}

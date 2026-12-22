"""FastAPI backend for the Agentic AI Task Automation System for Education."""

from collections.abc import Iterator
from contextlib import asynccontextmanager
import json
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from backend.agents.graph import (
    build_evaluation_state,
    build_study_state,
    run_quiz_evaluation_workflow,
    run_study_workflow,
    stream_workflow,
)
from backend.config import config
from backend.logging_config import logger
from backend.memory.supabase_client import get_memory, save_local_document
from backend.tools.plan_pdf import generate_plan_pdf
from backend.tools.document_loader import SUPPORTED_EXTENSIONS, extract_document


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Log application startup and version metadata without exposing secrets."""
    missing = config.validate_required_keys()
    logger.info(
        "Application startup | app_version=%s | agent_config=%s | llm=%s | embedding=%s | env=%s",
        config.app_version,
        config.agent_config_version,
        config.gemini_model,
        config.embedding_model,
        config.app_env,
    )
    if missing:
        logger.warning("Startup check: missing environment keys: %s", ", ".join(missing))
    yield
    logger.info("Application shutdown.")


app = FastAPI(
    title="Agentic AI Task Automation System for Education",
    version=config.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in config.cors_origins.split(",") if o.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


TaskMode = Literal["plan", "content", "evaluate"]


class RunGoalRequest(BaseModel):
    goal: str = Field(..., min_length=3, max_length=500)
    task_mode: TaskMode = Field(default="plan")
    subject: str = Field(default="", max_length=300)  # topic or file name shown as the title
    days: int = Field(default=5, ge=1, le=60)
    daily_hours: float = Field(default=2.0, ge=0.5, le=16.0)
    content_output: Literal["summary", "quiz", "both"] = Field(default="both")
    quiz_type: Literal["mcq", "short"] = Field(default="mcq")
    num_questions: int = Field(default=5, ge=1, le=25)
    document_id: int | None = None
    focus_topics: list[str] = Field(default_factory=list, max_length=20)


class SubmitQuizRequest(BaseModel):
    goal: str = Field(..., min_length=3)
    task_mode: TaskMode = Field(default="evaluate")
    subject: str = Field(default="")
    quiz: list[dict[str, Any]] = Field(..., min_length=1)
    quiz_answers: dict[str, str]
    document_id: int | None = None
    plan_id: int | None = None


class PlanPdfRequest(BaseModel):
    plan: dict[str, Any]
    focus_topics: list[str] = Field(default_factory=list, max_length=20)


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Return service health and MLOps version metadata."""
    return {
        "status": "ok",
        "app_version": config.app_version,
        "agent_config_version": config.agent_config_version,
        "gemini_model": config.gemini_model,
        "embedding_model": config.embedding_model,
        "mlflow_enabled": config.mlflow_enabled,
        # Which integrations are configured (booleans only; never the keys themselves)
        "integrations": {
            "gemini": bool(config.gemini_api_key),
            "tavily": bool(config.tavily_api_key),
            "supabase": bool(config.supabase_url and config.supabase_key),
        },
    }


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


def _stream_events(initial_state: dict[str, Any], workflow: str) -> Iterator[str]:
    """Server-Sent Events wrapper so the UI can show which agent is working live."""
    try:
        for event in stream_workflow(initial_state, workflow):
            if event["event"] == "step":
                for line in event["new_trace"]:
                    logger.info("Agent trace | %s", line)
            if event["event"] == "done":
                st = event["state"]
                logger.info(
                    "Workflow finished | workflow=%s | status=%s | metrics=%s",
                    workflow,
                    st.get("status"),
                    st.get("metrics"),
                )
            yield _sse(event)
    except Exception as exc:
        logger.exception("Unhandled error in streamed %s workflow: %s", workflow, exc)
        yield _sse({"event": "error", "detail": "Internal error while running the agent workflow."})


@app.post("/api/run-goal/stream")
def run_goal_stream(payload: RunGoalRequest) -> StreamingResponse:
    """Run the study workflow and stream live agent progress (Server-Sent Events)."""
    logger.info(
        "User request /api/run-goal/stream | mode=%s | output=%s | quiz=%s x%d | doc=%s | goal='%s'",
        payload.task_mode,
        payload.content_output,
        payload.quiz_type,
        payload.num_questions,
        payload.document_id,
        payload.goal[:120],
    )
    initial = build_study_state(**payload.model_dump())
    return StreamingResponse(_stream_events(initial, "study_goal"), media_type="text/event-stream")


@app.post("/api/submit-quiz/stream")
def submit_quiz_stream(payload: SubmitQuizRequest) -> StreamingResponse:
    """Evaluate a quiz and stream the Evaluator -> Router -> Planner re-plan loop live."""
    logger.info(
        "User request /api/submit-quiz/stream | mode=%s | questions=%d",
        payload.task_mode,
        len(payload.quiz),
    )
    initial = build_evaluation_state(**payload.model_dump())
    return StreamingResponse(_stream_events(initial, "quiz_evaluation"), media_type="text/event-stream")


@app.post("/api/run-goal")
def run_goal(payload: RunGoalRequest) -> dict[str, Any]:
    """Execute the multi-agent workflow (Router -> Planner -> Content) for a study goal."""
    logger.info(
        "User request /api/run-goal | mode=%s | goal='%s'", payload.task_mode, payload.goal[:120]
    )
    try:
        result = run_study_workflow(**payload.model_dump())
        for step in result.get("trace", []):
            logger.info("Agent trace | %s", step)

        if result.get("status") == "failed":
            logger.warning("Workflow failed | error=%s", result.get("error"))
            raise HTTPException(status_code=400, detail=result.get("error", "Workflow failed."))

        return dict(result)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unhandled error in /api/run-goal: %s", exc)
        raise HTTPException(status_code=500, detail="Internal error while running study workflow.")


@app.post("/api/upload-notes")
async def upload_notes(
    file: UploadFile = File(...),
    topic: str = Form(default="general"),
) -> dict[str, Any]:
    """Read an uploaded lecture (.pdf, .txt, .md) and store it once in memory.

    The full text goes to the documents table (deduplicated by hash) and its
    chunks are embedded in one batch for vector search. Without Supabase the
    document is kept in process memory so the app still works locally.
    """
    filename = Path(file.filename or "notes.txt").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        logger.warning("Rejected invalid upload file type: %s", ext)
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Use PDF, TXT or MD.")

    logger.info("Document ingestion started | filename=%s | topic=%s", filename, topic)
    try:
        extracted = extract_document(await file.read(), filename)
    except ValueError as val_exc:
        logger.warning("Document ingestion validation error: %s", val_exc)
        raise HTTPException(status_code=400, detail=str(val_exc))
    except Exception as exc:
        logger.exception("Failed to read %s: %s", filename, exc)
        raise HTTPException(status_code=500, detail="Could not read this file.")

    stored_in = "supabase"
    try:
        memory = get_memory()
        if memory:
            doc, created = memory.save_document(filename, topic, extracted.text, extracted.page_count)
        else:
            stored_in = "local"
            doc, created = save_local_document(filename, topic, extracted.text, extracted.page_count)
    except Exception as exc:
        logger.exception("Supabase document save failed, keeping it locally: %s", exc)
        stored_in = "local"
        doc, created = save_local_document(filename, topic, extracted.text, extracted.page_count)

    logger.info(
        "Document ingestion completed | filename=%s | id=%s | new=%s | method=%s | pages=%d | chars=%d | store=%s",
        filename, doc["id"], created, extracted.method, extracted.page_count, len(extracted.text), stored_in,
    )
    return {
        "document_id": doc["id"],
        "filename": filename,
        "topic": topic,
        "pages": extracted.page_count,
        "characters": len(extracted.text),
        "read_method": extracted.method,
        "already_stored": not created,
        "stored_in": stored_in,
        "preview": extracted.text[:400],
    }


@app.post("/api/submit-quiz")
def submit_quiz(payload: SubmitQuizRequest) -> dict[str, Any]:
    """Evaluate quiz answers and trigger adaptive re-planning if weak topics are detected."""
    logger.info(
        "User request /api/submit-quiz | plan_id=%s | questions=%d",
        payload.plan_id,
        len(payload.quiz),
    )
    try:
        result = run_quiz_evaluation_workflow(**payload.model_dump())
        for step in result.get("trace", []):
            logger.info("Agent trace | %s", step)

        if result.get("status") == "failed":
            raise HTTPException(status_code=400, detail=result.get("error", "Quiz evaluation failed."))

        return dict(result)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unhandled error in /api/submit-quiz: %s", exc)
        raise HTTPException(status_code=500, detail="Internal error while evaluating quiz.")


@app.post("/api/plan-pdf")
def plan_pdf(payload: PlanPdfRequest) -> Response:
    """Return the study plan as a downloadable PDF."""
    logger.info("User request /api/plan-pdf | days=%d", len(payload.plan.get("days") or []))
    try:
        pdf = generate_plan_pdf(payload.plan, payload.focus_topics)
    except ValueError as val_exc:
        raise HTTPException(status_code=400, detail=str(val_exc))
    except Exception as exc:
        logger.exception("Error generating plan PDF: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to create the PDF.")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=study_plan.pdf"},
    )


@app.get("/api/history")
def get_history() -> dict[str, Any]:
    """Progress report: recent plans, quiz history and weak-topic statistics from Supabase."""
    logger.info("User request /api/history")
    try:
        memory = get_memory()
        if memory is None:
            raise HTTPException(status_code=503, detail="Supabase is not configured, so there is no saved progress yet.")
        plans = memory.get_recent_study_plans(limit=8)
        quizzes = memory.get_quiz_history(limit=20)
        weak_counts: dict[str, int] = {}
        for q in quizzes:
            for topic in q.get("weak_topics") or []:
                weak_counts[topic] = weak_counts.get(topic, 0) + 1
        scores = [float(q.get("score", 0)) for q in quizzes]
        return {
            "latest_plan": plans[0] if plans else None,
            "recent_plans": [
                {
                    "id": p.get("id"),
                    "goal": p.get("goal"),
                    "status": p.get("status"),
                    "subject": (p.get("plan_json") or {}).get("subject"),
                    "total_days": (p.get("plan_json") or {}).get("total_days"),
                    "created_at": p.get("created_at"),
                }
                for p in plans
            ],
            "quiz_history": [
                {k: q.get(k) for k in ("id", "plan_id", "topic", "score", "weak_topics", "quiz_type", "created_at")}
                for q in quizzes
            ],
            "summary": {
                "quizzes_taken": len(scores),
                "average_score": round(sum(scores) / len(scores), 1) if scores else None,
                "best_score": max(scores) if scores else None,
                "top_weak_topics": sorted(weak_counts.items(), key=lambda kv: -kv[1])[:6],
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error fetching history: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to fetch history from Supabase.")

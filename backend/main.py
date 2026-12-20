"""FastAPI backend for the Agentic AI Task Automation System for Education."""

from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.agents.graph import run_quiz_evaluation_workflow, run_study_workflow
from backend.config import config
from backend.logging_config import logger
from backend.memory.supabase_client import SupabaseMemoryClient
from backend.tools.calendar_tool import generate_ics_schedule
from backend.tools.document_loader import SUPPORTED_EXTENSIONS, load_and_chunk_document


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
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunGoalRequest(BaseModel):
    goal: str = Field(..., min_length=3, max_length=500)
    days: int = Field(default=5, ge=1, le=60)
    daily_hours: float = Field(default=2.0, ge=0.5, le=16.0)
    task_mode: str = Field(default="full")
    task_mode: str = Field(default="full")
    num_questions: int = Field(default=5, ge=3, le=15)
    uploaded_notes_topic: str = Field(default="")


class SubmitQuizRequest(BaseModel):
    goal: str = Field(..., min_length=3)
    plan_id: int | None = None
    plan: dict[str, Any] = Field(default_factory=dict)
    resources: list[dict[str, Any]] = Field(default_factory=list)
    quiz: list[dict[str, Any]] = Field(..., min_length=1)
    quiz_answers: dict[str, str]
    days: int = Field(default=5, ge=1, le=60)
    daily_hours: float = Field(default=2.0, ge=0.5, le=16.0)
    task_mode: str = Field(default="full")


class ApproveScheduleRequest(BaseModel):
    subject: str = Field(default="Study Session", min_length=1)
    schedule: list[dict[str, Any]] = Field(..., min_length=1)


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Return service health and MLOps version metadata."""
    return {
        "status": "ok",
        "app_version": config.app_version,
        "agent_config_version": config.agent_config_version,
        "gemini_model": config.gemini_model,
        "embedding_model": config.embedding_model,
    }


@app.post("/api/run-goal")
def run_goal(payload: RunGoalRequest) -> dict[str, Any]:
    """Execute the multi-agent workflow (Router -> Planner -> Content) for a study goal."""
    logger.info(
        "User request /api/run-goal | goal='%s' | days=%d | daily_hours=%.1f",
        payload.goal,
        payload.days,
        payload.daily_hours,
    )
    try:
        result = run_study_workflow(
            goal=payload.goal,
            days=payload.days,
            daily_hours=payload.daily_hours,
            task_mode=payload.task_mode,
            num_questions=payload.num_questions,
            uploaded_notes_topic=payload.uploaded_notes_topic,
        )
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
    """Extract, chunk, embed, and store uploaded study notes (.pdf, .txt, .md) in Supabase."""
    filename = file.filename or "uploaded_notes.txt"
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        logger.warning("Rejected invalid upload file type: %s", ext)
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(SUPPORTED_EXTENSIONS)}",
        )

    logger.info("Document ingestion started | filename=%s | topic=%s", filename, topic)
    tmp_path: Path | None = None
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(content)
            tmp_path = Path(tmp.name)

        chunks = load_and_chunk_document(tmp_path, topic=topic)
        # Preserve original uploaded filename in metadata
        named_chunks = [
            type(c)(
                source_name=filename,
                topic=c.topic,
                chunk_index=c.chunk_index,
                content=c.content,
                metadata={**c.metadata, "source_name": filename},
            )
            for c in chunks
        ]
        memory = SupabaseMemoryClient()
        inserted = memory.store_document_chunks(named_chunks)
        logger.info("Document ingestion completed | filename=%s | chunks_stored=%d", filename, inserted)
        return {"filename": filename, "topic": topic, "chunks_stored": inserted}
    except HTTPException:
        raise
    except ValueError as val_exc:
        logger.warning("Document ingestion validation error: %s", val_exc)
        raise HTTPException(status_code=400, detail=str(val_exc))
    except Exception as exc:
        logger.exception("Unhandled error in /api/upload-notes: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to process uploaded notes.")
    finally:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@app.post("/api/submit-quiz")
def submit_quiz(payload: SubmitQuizRequest) -> dict[str, Any]:
    """Evaluate quiz answers and trigger adaptive re-planning if weak topics are detected."""
    logger.info(
        "User request /api/submit-quiz | plan_id=%s | questions=%d",
        payload.plan_id,
        len(payload.quiz),
    )
    try:
        result = run_quiz_evaluation_workflow(
            goal=payload.goal,
            plan_id=payload.plan_id,
            plan=payload.plan,
            resources=payload.resources,
            quiz=payload.quiz,
            quiz_answers=payload.quiz_answers,
            days=payload.days,
            daily_hours=payload.daily_hours,
            task_mode=payload.task_mode,
        )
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


@app.post("/api/approve-schedule")
def approve_schedule(payload: ApproveScheduleRequest) -> Response:
    """Generate downloadable .ics calendar file after explicit user approval."""
    logger.info(
        "User approved calendar export | subject='%s' | sessions=%d",
        payload.subject,
        len(payload.schedule),
    )
    try:
        ics_data = generate_ics_schedule(
            study_days=payload.schedule,
            subject=payload.subject,
        )
        return Response(
            content=ics_data,
            media_type="text/calendar",
            headers={"Content-Disposition": "attachment; filename=study_schedule.ics"},
        )
    except ValueError as val_exc:
        raise HTTPException(status_code=400, detail=str(val_exc))
    except Exception as exc:
        logger.exception("Error generating .ics schedule: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to generate calendar file.")


@app.get("/api/history")
def get_history() -> dict[str, Any]:
    """Retrieve the latest study plan and recent quiz history from Supabase."""
    logger.info("User request /api/history")
    try:
        memory = SupabaseMemoryClient()
        latest_plan = memory.get_latest_study_plan()
        quizzes = memory.get_quiz_history(limit=10)
        return {"latest_plan": latest_plan, "quiz_history": quizzes}
    except Exception as exc:
        logger.exception("Error fetching history: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to fetch history from Supabase.")

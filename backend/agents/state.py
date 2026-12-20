"""Shared LangGraph state and structured schemas for the multi-agent system."""

from typing import Any, Literal, TypedDict
from pydantic import BaseModel, Field


class StudyDay(BaseModel):
    """A single day in the generated study plan."""

    day: int = Field(..., description="Day number starting from 1.")
    topic: str = Field(..., description="Main topic(s) to study on this day.")
    objectives: list[str] = Field(..., description="2 to 4 key learning objectives for this day.")
    duration_hours: float = Field(default=2.0, description="Recommended study duration in hours.")
    session_title: str = Field(..., description="Short calendar event title for this study session.")


class StudyPlanOutput(BaseModel):
    """Structured output returned by the Planning & Scheduling Agent."""

    subject: str = Field(..., description="Subject or exam name.")
    total_days: int = Field(..., description="Number of days in the plan.")
    days: list[StudyDay] = Field(..., min_length=1, description="Non-empty list of day-by-day study sessions matching total_days.")
    summary: str = Field(..., description="Brief overview of the study strategy.")


class RouterDecision(BaseModel):
    """Structured routing decision made by the Router (Supervisor) Agent."""

    next_agent: Literal["planner", "content", "evaluator", "finish", "fail"] = Field(
        ...,
        description="Next agent to invoke, or 'finish' / 'fail' to terminate the workflow.",
    )
    reason: str = Field(..., description="Clear explanation for this routing decision.")


class AgentState(TypedDict, total=False):
    """Shared state passed between Router, Planning, Content, and Evaluator agents."""

    # User input & constraints
    goal: str
    subject: str
    days: int
    daily_hours: float
    uploaded_notes_topic: str

    # Core outputs
    plan_id: int | None
    plan: dict[str, Any]
    resources: list[dict[str, Any]]
    study_summary: str
    quiz: list[dict[str, Any]]
    quiz_answers: dict[str, Any]
    quiz_results: dict[str, Any]
    weak_topics: list[str]

    # Scheduling & human-in-the-loop approval
    schedule: list[dict[str, Any]]
    ics_content: str
    pending_approval: bool
    approved_schedule: bool

    # Orchestration & MLOps error handling
    next_agent: str
    status: Literal["running", "awaiting_approval", "completed", "failed"]
    step_count: int
    max_steps: int
    retries: int
    error: str
    trace: list[str]

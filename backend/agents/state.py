"""Shared LangGraph state and structured schemas for the multi-agent system."""

from typing import Any, Literal, TypedDict
from pydantic import BaseModel, Field

# The three things a user can ask for. Each maps to one specialised agent
# (see docs/pipeline_diagram.md):
#   plan     -> Planning & Scheduling Agent (day-by-day plan, downloadable as PDF)
#   content  -> Content Agent (read notes / find material, summary and/or quiz)
#   evaluate -> Content Agent makes a quiz, the user takes it, Evaluator scores it
TaskMode = Literal["plan", "content", "evaluate"]
ContentOutputKind = Literal["summary", "quiz", "both"]
QuizType = Literal["mcq", "short"]


class StudyDay(BaseModel):
    """A single day in the generated study plan."""

    day: int = Field(..., description="Day number starting from 1.")
    topic: str = Field(..., description="Main topic(s) to study on this day.")
    objectives: list[str] = Field(..., description="2 to 4 key learning objectives for this day.")
    duration_hours: float = Field(default=2.0, description="Recommended study duration in hours.")
    session_title: str = Field(..., description="Short title for this study session.")


class StudyPlanOutput(BaseModel):
    """Structured output returned by the Planning & Scheduling Agent."""

    subject: str = Field(..., description="Subject or exam name.")
    total_days: int = Field(..., description="Number of days in the plan.")
    days: list[StudyDay] = Field(..., min_length=1, description="Non-empty list of day-by-day study sessions matching total_days.")
    summary: str = Field(..., description="Brief overview of the study strategy.")


class MCQQuestion(BaseModel):
    """A multiple-choice practice question."""

    id: int = Field(..., description="Question number starting from 1.")
    topic: str = Field(..., description="Specific topic this question tests.")
    question: str = Field(..., description="Clear question prompt.")
    options: list[str] = Field(..., min_length=4, max_length=4, description="Four answer choices.")
    correct_answer: str = Field(..., description="The exact text of the correct option.")
    explanation: str = Field(..., description="Short explanation of why the answer is correct.")


class ShortQuestion(BaseModel):
    """A short-answer practice question."""

    id: int = Field(..., description="Question number starting from 1.")
    topic: str = Field(..., description="Specific topic this question tests.")
    question: str = Field(..., description="Question that can be answered in 1-3 sentences.")
    correct_answer: str = Field(..., description="A model answer in 1-3 sentences.")
    key_points: list[str] = Field(..., min_length=1, max_length=4, description="Key ideas a correct answer must mention.")
    explanation: str = Field(..., description="Short explanation of the answer.")


class MCQQuiz(BaseModel):
    questions: list[MCQQuestion] = Field(..., min_length=1)


class ShortQuiz(BaseModel):
    questions: list[ShortQuestion] = Field(..., min_length=1)


class ShortAnswerGrade(BaseModel):
    id: int = Field(..., description="Question id being graded.")
    is_correct: bool = Field(..., description="True if the student's answer covers the key points.")
    feedback: str = Field(..., description="One short sentence of feedback for the student.")


class ShortAnswerGrades(BaseModel):
    grades: list[ShortAnswerGrade]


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
    task_mode: TaskMode
    content_output: ContentOutputKind
    quiz_type: QuizType
    num_questions: int
    subject: str
    days: int
    daily_hours: float
    document_id: int | None  # uploaded lecture (documents table)
    document_name: str
    focus_topics: list[str]  # weak topics handed to the planner from an evaluation

    # Core outputs
    plan_id: int | None
    plan: dict[str, Any]
    resources: list[dict[str, Any]]
    study_summary: str
    quiz: list[dict[str, Any]]
    quiz_answers: dict[str, Any]
    quiz_results: dict[str, Any]
    weak_topics: list[str]

    # Orchestration & MLOps error handling
    next_agent: str
    status: Literal["running", "completed", "failed"]
    step_count: int
    max_steps: int
    retries: int
    error: str
    trace: list[str]
    route_log: list[dict[str, Any]]  # per-step LLM vs policy routing decisions (router accuracy metric)

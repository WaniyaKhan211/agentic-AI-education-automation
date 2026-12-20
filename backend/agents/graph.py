"""LangGraph multi-agent workflow orchestrator."""

from typing import Any
from langgraph.graph import END, StateGraph
from backend.agents.content_agent import content_node
from backend.agents.evaluator_agent import evaluator_node
from backend.agents.planner_agent import planner_node
from backend.agents.router_agent import router_node
from backend.agents.state import AgentState
from backend.config import config

ENABLED_AGENTS = {"planner", "content", "evaluator"}


def _router_wrapper(state: AgentState) -> dict:
    return router_node(state, enabled_agents=ENABLED_AGENTS)


def _route_next(state: AgentState) -> str:
    next_agent = state.get("next_agent", "fail")
    if next_agent in ENABLED_AGENTS:
        return next_agent
    return END


def build_workflow():
    """Compile and return the LangGraph multi-agent StateGraph."""
    graph = StateGraph(AgentState)

    graph.add_node("router", _router_wrapper)
    graph.add_node("planner", planner_node)
    graph.add_node("content", content_node)
    graph.add_node("evaluator", evaluator_node)

    graph.set_entry_point("router")
    graph.add_conditional_edges(
        "router",
        _route_next,
        {
            "planner": "planner",
            "content": "content",
            "evaluator": "evaluator",
            END: END,
        },
    )
    graph.add_edge("planner", "router")
    graph.add_edge("content", "router")
    graph.add_edge("evaluator", "router")

    return graph.compile()


def run_study_workflow(
    goal: str,
    days: int = 5,
    daily_hours: float = 2.0,
    task_mode: str = "full",
    num_questions: int = 5,
    uploaded_notes_topic: str = "",
) -> AgentState:
    """Execute the multi-agent workflow for a user study goal."""
    app = build_workflow()
    initial_state: AgentState = {
        "goal": goal,
        "task_mode": task_mode,
        "num_questions": num_questions,
        "uploaded_notes_topic": uploaded_notes_topic,
        "days": days,
        "daily_hours": daily_hours,
        "step_count": 0,
        "max_steps": config.max_agent_steps,
        "retries": 0,
        "error": "",
        "trace": [],
    }
    return app.invoke(initial_state)


def run_quiz_evaluation_workflow(
    goal: str,
    plan_id: int | None,
    plan: dict[str, Any],
    resources: list[dict[str, Any]],
    quiz: list[dict[str, Any]],
    quiz_answers: dict[str, Any],
    days: int = 5,
    daily_hours: float = 2.0,
    task_mode: str = "full",
) -> AgentState:
    """Evaluate quiz answers and trigger adaptive re-planning if weak topics are found."""
    app = build_workflow()
    initial_state: AgentState = {
        "goal": goal,
        "task_mode": task_mode if plan else "quiz_only",
        "subject": plan.get("subject", goal),
        "days": days,
        "daily_hours": daily_hours,
        "plan_id": plan_id,
        "plan": plan,
        "resources": resources,
        "quiz": quiz,
        "quiz_answers": quiz_answers,
        "step_count": 0,
        "max_steps": config.max_agent_steps,
        "retries": 0,
        "error": "",
        "trace": [],
    }
    return app.invoke(initial_state)

"""LangGraph multi-agent workflow orchestrator."""

import time
from collections.abc import Iterator
from typing import Any

from langgraph.graph import END, StateGraph
from backend.agents.content_agent import content_node
from backend.agents.evaluator_agent import evaluator_node
from backend.agents.planner_agent import planner_node
from backend.agents.router_agent import router_node
from backend.agents.state import AgentState
from backend.config import config
from backend.tracking import log_workflow_run, summarize_run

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


_COMPILED = None


def get_workflow():
    """Return the compiled graph (compiled once and reused across requests)."""
    global _COMPILED
    if _COMPILED is None:
        _COMPILED = build_workflow()
    return _COMPILED


def _base_state() -> AgentState:
    return {
        "step_count": 0,
        "max_steps": config.max_agent_steps,
        "retries": 0,
        "error": "",
        "trace": [],
        "route_log": [],
    }


def build_study_state(
    goal: str,
    task_mode: str = "plan",
    days: int = 5,
    daily_hours: float = 2.0,
    content_output: str = "both",
    quiz_type: str = "mcq",
    num_questions: int = 5,
    document_id: int | None = None,
    focus_topics: list[str] | None = None,
    subject: str = "",
) -> AgentState:
    """Initial shared state for a new request (plan, content or evaluate)."""
    return {
        **_base_state(),
        "goal": goal,
        "subject": subject,
        "task_mode": task_mode,
        "days": days,
        "daily_hours": daily_hours,
        "content_output": "quiz" if task_mode == "evaluate" else content_output,
        "quiz_type": quiz_type,
        "num_questions": num_questions,
        "document_id": document_id,
        "focus_topics": list(focus_topics or []),
    }


def build_evaluation_state(
    goal: str,
    quiz: list[dict[str, Any]],
    quiz_answers: dict[str, Any],
    task_mode: str = "evaluate",
    subject: str = "",
    document_id: int | None = None,
    plan_id: int | None = None,
) -> AgentState:
    """Initial shared state for a quiz submission (Router -> Evaluator)."""
    return {
        **_base_state(),
        "goal": goal,
        "task_mode": task_mode,
        "subject": subject or goal,
        "document_id": document_id,
        "plan_id": plan_id,
        "quiz": quiz,
        "quiz_answers": quiz_answers,
    }


def stream_workflow(initial_state: AgentState, workflow: str) -> Iterator[dict[str, Any]]:
    """Run the graph node-by-node and yield progress events.

    Events:
      {"event": "active", "agent": name}                       - agent about to run
      {"event": "step", "agent": name, "seconds": float,
       "new_trace": [...], "next_agent": str}                   - agent finished
      {"event": "done", "state": final_state}                  - workflow finished
    The final state also carries "metrics" and "mlflow_run_id".
    """
    state: dict[str, Any] = dict(initial_state)
    timings: dict[str, list[float]] = {}
    started = time.perf_counter()
    last = started
    seen_trace = 0

    yield {"event": "active", "agent": "router"}
    for chunk in get_workflow().stream(initial_state, stream_mode="updates"):
        for node, update in chunk.items():
            now = time.perf_counter()
            timings.setdefault(node, []).append(now - last)
            last = now
            update = update or {}
            state.update(update)
            trace = state.get("trace", [])
            new_trace = trace[seen_trace:]
            seen_trace = len(trace)
            next_agent = state.get("next_agent", "") if node == "router" else "router"
            yield {
                "event": "step",
                "agent": node,
                "seconds": round(timings[node][-1], 2),
                "new_trace": new_trace,
                "next_agent": next_agent,
            }
            if node != "router" or next_agent in ENABLED_AGENTS:
                yield {"event": "active", "agent": next_agent}

    duration = time.perf_counter() - started
    metrics = summarize_run(state, timings)
    metrics["duration_seconds"] = round(duration, 2)
    params = {
        "task_mode": state.get("task_mode", "plan"),
        "content_output": state.get("content_output", ""),
        "quiz_type": state.get("quiz_type", ""),
        "days": state.get("days", ""),
        "daily_hours": state.get("daily_hours", ""),
        "num_questions": state.get("num_questions", ""),
        "has_uploaded_notes": state.get("document_id") is not None,
        "goal": (state.get("goal") or "")[:120],
    }
    state["metrics"] = metrics
    state["mlflow_run_id"] = log_workflow_run(workflow, params, state, metrics, duration)
    yield {"event": "done", "state": state}


def _run_to_completion(initial_state: AgentState, workflow: str) -> AgentState:
    final: dict[str, Any] = {}
    for event in stream_workflow(initial_state, workflow):
        if event["event"] == "done":
            final = event["state"]
    return final  # type: ignore[return-value]


def run_study_workflow(goal: str, **kwargs: Any) -> AgentState:
    """Execute the multi-agent workflow for a user study goal (blocking)."""
    return _run_to_completion(build_study_state(goal, **kwargs), "study_goal")


def run_quiz_evaluation_workflow(**kwargs: Any) -> AgentState:
    """Evaluate quiz answers and re-plan weak topics if needed (blocking)."""
    return _run_to_completion(build_evaluation_state(**kwargs), "quiz_evaluation")

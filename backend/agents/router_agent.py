"""Router (Supervisor) Agent for the LangGraph multi-agent workflow.

Role & Responsibilities (Assignment 2 - Task C1 & C3):
- Reads the shared AgentState and understands the user's educational goal.
- Validates inputs and rejects invalid or out-of-scope requests gracefully.
- Enforces the maximum step limit and retry budget.
- Delegates work to specialized agents (planner, content, evaluator) and decides
  when the workflow is completed or has failed.
"""

from backend.agents.common import get_llm
from backend.agents.state import AgentState, RouterDecision
from backend.config import config

ROUTER_SYSTEM_PROMPT = """You are the Router (Supervisor) Agent of an education task automation system.
Read the workflow state and choose what runs next:
- "planner": Planning & Scheduling Agent. Makes the day-by-day study plan,
  or updates the plan for weak topics.
- "content": Content Agent. Reads the uploaded lecture or finds material, writes a summary
  and/or a quiz.
- "evaluator": Evaluator Agent. Grades the student's quiz answers and finds weak topics.
- "finish": everything the user asked for in this request is done.
- "fail": the goal is not a study task (for example sending emails, hacking, changing grades
  in a university LMS) or is meaningless.

Rules:
1. Out-of-scope or meaningless goal -> "fail".
2. Quiz answers present but not graded yet -> "evaluator".
3. task_mode "plan": no plan yet -> "planner"; plan exists and weak topics need a re-plan
   -> "planner"; otherwise "finish". Never choose "content" in plan mode.
4. task_mode "content" or "evaluate": no summary/quiz yet -> "content"; otherwise "finish".
   Never choose "planner" in these modes.
5. Only choose agents listed in enabled_agents.
"""


AGENT_NAMES = {"planner", "content", "evaluator"}


def expected_route(state: AgentState, enabled: set[str] | None = None) -> str:
    """Deterministic routing policy mirroring the rules in ROUTER_SYSTEM_PROMPT.

    Used to (1) validate the LLM's routing decision and correct it when it picks an
    agent whose prerequisites are not met, and (2) measure router accuracy (logged to
    MLflow). Scope checks (out-of-domain goals) are left to the LLM, so "fail" is
    never expected here.
    """
    enabled = enabled or AGENT_NAMES
    task_mode = state.get("task_mode", "plan")
    has_plan = bool(state.get("plan"))
    has_content = bool(state.get("quiz") or state.get("study_summary"))
    has_answers = bool(state.get("quiz_answers"))
    has_results = bool(state.get("quiz_results"))
    weak = bool(state.get("weak_topics"))

    if has_answers and not has_results:
        choice = "evaluator"
    elif task_mode == "plan":
        choice = "planner" if (not has_plan or weak) else "finish"
    elif not has_content:
        choice = "content"
    else:
        choice = "finish"
    return choice if choice == "finish" or choice in enabled else "finish"


def router_node(state: AgentState, enabled_agents: set[str] | None = None) -> dict:
    """LangGraph node for the Router (Supervisor) Agent."""
    enabled = enabled_agents or {"planner"}
    step_count = state.get("step_count", 0) + 1
    max_steps = state.get("max_steps", config.max_agent_steps)
    trace = list(state.get("trace", []))

    goal = (state.get("goal") or "").strip()
    if len(goal) < 3:
        msg = "Router: Invalid or empty goal provided."
        trace.append(msg)
        return {
            "next_agent": "fail",
            "status": "failed",
            "error": "Please provide a clear study goal (at least 3 characters).",
            "step_count": step_count,
            "trace": trace,
        }

    if state.get("error") and state.get("retries", 0) >= config.max_tool_retries:
        msg = f"Router: Stopping after max retries ({config.max_tool_retries})."
        trace.append(msg)
        return {
            "next_agent": "fail",
            "status": "failed",
            "step_count": step_count,
            "trace": trace,
        }

    if step_count > max_steps:
        msg = f"Router: Reached max step limit ({max_steps})."
        trace.append(msg)
        return {
            "next_agent": "fail",
            "status": "failed",
            "error": f"Workflow stopped: exceeded maximum step limit ({max_steps}).",
            "step_count": step_count,
            "trace": trace,
        }

    task_mode = state.get("task_mode", "plan")
    has_plan = bool(state.get("plan"))
    weak_topics = state.get("weak_topics") or []
    has_quiz_answers = bool(state.get("quiz_answers"))
    has_quiz_results = bool(state.get("quiz_results"))
    has_resources = bool(state.get("quiz") or state.get("study_summary"))

    state_summary = (
        f"Goal: {goal}\n"
        f"Task mode: {task_mode}\n"
        f"Enabled agents: {sorted(enabled)}\n"
        f"Has plan: {has_plan}\n"
        f"Has summary/quiz: {has_resources}\n"
        f"Has quiz_answers: {has_quiz_answers}\n"
        f"Has quiz_results: {has_quiz_results}\n"
        f"Weak topics needing re-plan: {weak_topics}\n"
        f"Last error: {state.get('error', '')}"
    )

    try:
        llm = get_llm().with_structured_output(RouterDecision)
        decision: RouterDecision = llm.invoke(
            [
                {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
                {"role": "user", "content": state_summary},
            ]
        )
        chosen = decision.next_agent
        reason = decision.reason
    except Exception as exc:
        trace.append(f"Router error: {exc}")
        return {
            "next_agent": "fail",
            "status": "failed",
            "error": f"Router failed to decide next step: {exc}",
            "step_count": step_count,
            "trace": trace,
        }

    # Validate the LLM decision against the deterministic routing policy.
    # "fail" from the LLM is trusted (scope/safety judgement); any other mismatch
    # means the LLM picked a step whose prerequisites are not met, so we correct it.
    expected = expected_route(state, enabled)
    llm_choice = chosen
    corrected = False
    if chosen != "fail" and chosen != expected:
        corrected = True
        reason = f"Policy correction: LLM chose '{llm_choice}' but state requires '{expected}'. ({reason})"
        chosen = expected

    status = "running"
    if chosen == "finish":
        status = "completed"
    elif chosen == "fail":
        status = "failed"

    route_log = list(state.get("route_log", []))
    route_log.append(
        {
            "step": step_count,
            "llm_choice": llm_choice,
            "expected": expected,
            "final": chosen,
            "corrected": corrected,
        }
    )

    trace.append(f"Router (step {step_count}) -> {chosen}: {reason}")
    return {
        "next_agent": chosen,
        "status": status,
        "error": reason if chosen == "fail" and not state.get("error") else state.get("error", ""),
        "step_count": step_count,
        "route_log": route_log,
        "trace": trace,
    }

"""Router (Supervisor) Agent for the LangGraph multi-agent workflow.

Role & Responsibilities (Assignment 2 - Task C1 & C3):
- Reads the shared AgentState and understands the user's educational goal.
- Validates inputs and rejects invalid or out-of-scope requests gracefully.
- Enforces the maximum step limit and retry budget.
- Delegates work to specialized agents (planner, content, evaluator) and decides
  when the workflow is completed or has failed.
"""

from langchain_google_genai import ChatGoogleGenerativeAI
from backend.agents.state import AgentState, RouterDecision
from backend.config import config

ROUTER_SYSTEM_PROMPT = """You are the Router (Supervisor) Agent for an Educational Task Automation System.
Your job is to inspect the current workflow state and decide which specialized agent should run next:

Available agents:
- "planner": Creates a day-by-day study plan and schedule, or updates the plan when weak_topics exist.
- "content": Gathers study material, reads notes, writes summaries, and generates practice quizzes.
- "evaluator": Scores quiz answers, detects weak topics, and triggers re-planning if needed.
- "finish": All requested work for the current stage is complete.
- "fail": The user goal is invalid, impossible/out-of-scope (e.g., hacking, sending emails, grading LMS), or unrecoverable errors occurred.

Rules:
1. If the goal is nonsensical, empty, or asks for something outside education/study automation (such as sending emails, hacking, or modifying a university LMS), choose "fail".
2. Check `task_mode`:
   - If `task_mode` is "quiz_only" or "notes_summary": skip "planner" and choose "content" if resources/quiz do not exist yet. If quiz_answers exist and quiz_results do not exist yet, choose "evaluator". Otherwise choose "finish".
   - If `task_mode` is "full":
     a) If no study plan exists yet, choose "planner".
     b) If a study plan exists and weak_topics exist that have not been addressed yet, choose "planner".
     c) If a study plan exists and resources/quiz do not exist yet, choose "content".
     d) If quiz_answers exist and quiz_results do not exist yet, choose "evaluator".
     e) Otherwise choose "finish".
3. Only choose agents that are currently enabled in `enabled_agents`. If the next logical agent is not enabled yet and the current outputs are ready, choose "finish".
"""


def _build_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=config.gemini_model,
        google_api_key=config.gemini_api_key,
    )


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

    # If plan is already generated and no further enabled agents need to run, finish cleanly
    task_mode = state.get("task_mode", "full")
    has_plan = bool(state.get("plan"))
    weak_topics = state.get("weak_topics") or []
    has_quiz_answers = bool(state.get("quiz_answers"))
    has_quiz_results = bool(state.get("quiz_results"))
    has_resources = bool(state.get("resources") or state.get("quiz") or state.get("study_summary"))

    state_summary = (
        f"Goal: {goal}\n"
        f"Task mode: {task_mode}\n"
        f"Enabled agents: {sorted(enabled)}\n"
        f"Has plan: {has_plan}\n"
        f"Has resources/quiz: {has_resources}\n"
        f"Has quiz_answers: {has_quiz_answers}\n"
        f"Has quiz_results: {has_quiz_results}\n"
        f"Weak topics needing re-plan: {weak_topics}\n"
        f"Last error: {state.get('error', '')}"
    )

    try:
        llm = _build_llm().with_structured_output(RouterDecision)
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

    # Enforce enabled_agents boundary
    if chosen in {"planner", "content", "evaluator"} and chosen not in enabled:
        if has_plan:
            chosen = "finish"
            reason = f"Plan is ready; remaining agents are not enabled in this stage."
        else:
            chosen = "planner"

    status = "running"
    if chosen == "finish":
        status = "awaiting_approval" if state.get("pending_approval") else "completed"
    elif chosen == "fail":
        status = "failed"

    trace.append(f"Router (step {step_count}) -> {chosen}: {reason}")
    return {
        "next_agent": chosen,
        "status": status,
        "error": reason if chosen == "fail" and not state.get("error") else state.get("error", ""),
        "step_count": step_count,
        "trace": trace,
    }

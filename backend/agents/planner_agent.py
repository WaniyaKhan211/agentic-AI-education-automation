"""Planning and Scheduling Agent for generating and updating study plans.

Role & Responsibilities (Assignment 2 - Task C1 & C2):
- Converts a natural-language study goal and user constraints into a structured
  day-by-day study plan.
- Re-plans remaining days when weak topics are reported by the Evaluator Agent.
- Generates iCalendar (.ics) study sessions and marks them pending user approval.
- Persists the study plan to Supabase memory.
"""

from langchain_google_genai import ChatGoogleGenerativeAI
from backend.agents.state import AgentState, StudyPlanOutput
from backend.config import config
from backend.memory.supabase_client import SupabaseMemoryClient
from backend.tools.calendar_tool import generate_ics_schedule

PLANNER_SYSTEM_PROMPT = """You are the Planning and Scheduling Agent for an Educational Task Automation System.
Your responsibilities:
1. Create a realistic, well-structured day-by-day study plan tailored to the user's goal, days available, and daily study hours.
2. Each day must have a clear topic, 2-4 concrete learning objectives, duration_hours, and a concise session_title.
3. If `weak_topics` are provided, prioritize and allocate extra revision time to those weak topics.
"""


def _build_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=config.gemini_model,
        google_api_key=config.gemini_api_key,
    )


def planner_node(state: AgentState) -> dict:
    """LangGraph node for the Planning and Scheduling Agent."""
    trace = list(state.get("trace", []))
    goal = state.get("goal", "")
    days = state.get("days", 5)
    daily_hours = state.get("daily_hours", 2.0)
    weak_topics = state.get("weak_topics") or []
    existing_plan = state.get("plan")

    user_prompt = (
        f"Study Goal: {goal}\n"
        f"Target Days: {days}\n"
        f"Daily Hours Available: {daily_hours}\n"
        f"You MUST populate the `days` list with exactly {days} StudyDay items (day 1 through day {days}).\n"
    )
    if weak_topics and existing_plan:
        user_prompt += (
            f"\nRe-planning Request! The student struggled with these weak topics: {weak_topics}.\n"
            f"Update the study plan to focus on reinforcing these weak topics."
        )

    try:
        llm = _build_llm().with_structured_output(StudyPlanOutput)
        plan_output: StudyPlanOutput = llm.invoke(
            [
                {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]
        )
        plan_dict = plan_output.model_dump()
        schedule_days = plan_dict.get("days", [])
        ics_content = generate_ics_schedule(
            study_days=schedule_days,
            subject=plan_dict.get("subject", "Study Plan"),
        )
    except Exception as exc:
        retries = state.get("retries", 0) + 1
        trace.append(f"Planner error (retry {retries}): {exc}")
        return {
            "retries": retries,
            "error": f"Planning Agent failed: {exc}",
            "trace": trace,
        }

    # Persist to Supabase (non-fatal if DB is temporarily unavailable)
    plan_id = state.get("plan_id")
    try:
        memory = SupabaseMemoryClient()
        if plan_id and weak_topics:
            saved = memory.update_study_plan(plan_id=plan_id, plan_json=plan_dict, status="updated")
        else:
            saved = memory.save_study_plan(goal=goal, plan_json=plan_dict, status="active")
        plan_id = saved.get("id", plan_id)
    except Exception as db_exc:
        trace.append(f"Planner DB warning (continuing without persistence): {db_exc}")

    action = "Re-planned" if weak_topics else "Created"
    trace.append(
        f"Planner: {action} {plan_dict.get('total_days', len(schedule_days))}-day plan "
        f"for '{plan_dict.get('subject', goal)}' (awaiting user calendar approval)."
    )

    return {
        "plan_id": plan_id,
        "plan": plan_dict,
        "subject": plan_dict.get("subject", state.get("subject", "")),
        "schedule": schedule_days,
        "ics_content": ics_content,
        "pending_approval": True,
        "weak_topics": [],  # cleared once re-planned
        "error": "",
        "trace": trace,
    }

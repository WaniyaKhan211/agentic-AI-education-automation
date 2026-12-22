"""Planning and Scheduling Agent.

- Turns a study goal (and optionally an uploaded lecture) into a day-by-day plan
  that fits the user's days and daily hours.
- Builds a revision plan around weak topics handed over by the Evaluator Agent.
- The plan can be downloaded as a PDF (see /api/plan-pdf).
- Saves the plan to Supabase.
"""

from backend.agents.common import document_context, get_llm
from backend.agents.state import AgentState, StudyPlanOutput
from backend.memory.supabase_client import get_memory

PLANNER_SYSTEM_PROMPT = """You are the Planning and Scheduling Agent of a study automation system.
Make a realistic day-by-day study plan.
Rules:
- Return exactly the requested number of days, numbered from 1.
- Each day has one clear topic, 2-4 concrete learning objectives, duration_hours no larger
  than the daily hours available, and a short session_title.
- Order topics so that foundations come before topics that depend on them, and keep the
  last day for review and practice when there are 3 or more days.
- When lecture content is given, take the subject, topics and objectives from it. Do not
  add topics that are not in the lecture unless they are needed prerequisites.
- When focus (weak) topics are given, give them more time and an explicit review session.
"""


def planner_node(state: AgentState) -> dict:
    """LangGraph node for the Planning and Scheduling Agent."""
    trace = list(state.get("trace", []))
    goal = state.get("goal", "")
    days = int(state.get("days", 5))
    daily_hours = float(state.get("daily_hours", 2.0))
    focus_topics = list(state.get("focus_topics") or [])
    weak_topics = list(state.get("weak_topics") or [])
    existing_plan = state.get("plan") or {}
    memory = get_memory()

    doc_name, doc_text = document_context(state, focus=" ".join(focus_topics + weak_topics) or goal, trace=trace, agent="Planner")

    prompt = (
        f"Study goal: {goal}\n"
        f"Days available: {days}\n"
        f"Hours available per day: {daily_hours}\n"
        f"Return exactly {days} days.\n"
    )
    if doc_text:
        prompt += f"\nLecture content from '{doc_name}':\n<<<\n{doc_text}\n>>>\n"
    if focus_topics:
        prompt += f"\nThe student's quiz showed these weak topics; build the plan around them: {focus_topics}\n"
    if weak_topics and existing_plan:
        prompt += f"\nCurrent plan: {existing_plan}\nUpdate it so the remaining days reinforce these weak topics: {weak_topics}\n"

    try:
        plan = get_llm().with_structured_output(StudyPlanOutput).invoke(
            [{"role": "system", "content": PLANNER_SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        )
        plan_dict = plan.model_dump()
    except Exception as exc:
        retries = state.get("retries", 0) + 1
        trace.append(f"Planner error (retry {retries}): {exc}")
        return {"retries": retries, "error": f"Planning Agent failed: {exc}", "trace": trace}

    # Keep the plan consistent with what the user asked for.
    plan_dict["days"] = plan_dict["days"][:days]
    for i, d in enumerate(plan_dict["days"], start=1):
        d["day"] = i
        d["duration_hours"] = min(float(d.get("duration_hours") or daily_hours), daily_hours)
    plan_dict["total_days"] = len(plan_dict["days"])
    if doc_name:
        plan_dict["source"] = doc_name

    plan_id = state.get("plan_id")
    if memory:
        try:
            if plan_id and weak_topics:
                saved = memory.update_study_plan(plan_id=plan_id, plan_json=plan_dict, status="updated")
            else:
                saved = memory.save_study_plan(goal=goal, plan_json=plan_dict, status="active")
            plan_id = saved.get("id", plan_id)
            trace.append(f"Planner: saved plan #{plan_id} to Supabase.")
        except Exception as db_exc:
            trace.append(f"Planner DB warning (continuing without persistence): {db_exc}")

    action = "Re-planned" if (weak_topics and existing_plan) else "Created"
    trace.append(
        f"Planner: {action} {plan_dict['total_days']}-day plan for '{plan_dict.get('subject', goal)}'"
        + (f" focused on {focus_topics}" if focus_topics else "")
        + "."
    )
    return {
        "plan_id": plan_id,
        "plan": plan_dict,
        "subject": plan_dict.get("subject", goal),
        "weak_topics": [],
        "error": "",
        "trace": trace,
    }

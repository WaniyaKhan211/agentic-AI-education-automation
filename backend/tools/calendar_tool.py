"""Calendar export tool (.ics) for the Planning & Scheduling Agent.

Tool Purpose & Justification (Assignment 2 - Task C2):
- Converts generated day-by-day study sessions into a standard iCalendar (.ics) file
  so students can import their study schedule into Google Calendar, Outlook, or Apple Calendar.
- Required because the system produces actionable scheduling outputs rather than plain chat text,
  and enforces user approval before finalizing calendar changes.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
from ics import Calendar, Event


def generate_ics_schedule(
    study_days: list[dict[str, Any]],
    subject: str = "Study Session",
    start_date: datetime | None = None,
    default_start_hour: int = 18,
) -> str:
    """Generate an iCalendar (.ics) string from a list of study day dicts."""
    if not study_days:
        raise ValueError("Cannot generate calendar schedule from an empty study plan.")

    base_date = start_date or (datetime.now(timezone.utc) + timedelta(days=1)).replace(
        hour=default_start_hour, minute=0, second=0, microsecond=0
    )

    calendar = Calendar()
    for item in study_days:
        day_num = int(item.get("day", 1))
        topic = item.get("topic", subject)
        duration_hours = float(item.get("duration_hours", 2.0))
        objectives = item.get("objectives", [])
        title = item.get("session_title") or f"{subject} - Day {day_num}: {topic}"

        event_start = base_date + timedelta(days=day_num - 1)
        event_end = event_start + timedelta(hours=max(0.5, duration_hours))

        event = Event()
        event.name = title
        event.begin = event_start
        event.end = event_end
        event.description = (
            f"Topic: {topic}\n"
            + ("Objectives:\n- " + "\n- ".join(objectives) if objectives else "")
        )
        calendar.events.add(event)

    return calendar.serialize()

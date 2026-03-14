"""
JARVIS 2.0 — Reminder System
Set, manage, and fire reminders. Stores data in reminders.json.
"""

import json
import datetime
import re
from pathlib import Path

REMINDERS_FILE = Path(__file__).resolve().parent.parent / "data" / "reminders.json"


def _load() -> list:
    if not REMINDERS_FILE.is_file():
        return []
    try:
        data = json.loads(REMINDERS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save(reminders: list):
    REMINDERS_FILE.write_text(json.dumps(reminders, indent=2, ensure_ascii=False))


def parse_time(time_str: str) -> datetime.datetime | None:
    """Parse natural language time: 'in 5 minutes', 'in 1 hour', 'at 10pm', 'at 22:30'"""
    now = datetime.datetime.now()
    s = time_str.lower().strip()

    # "in X seconds/minutes/hours" (with or without plural s)
    m = re.search(r'in\s+(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|h|m|s)\b', s)
    if m:
        num = int(m.group(1))
        unit = m.group(2).rstrip('s').rstrip('e')  # normalize: seconds->second, minutes->minut, hours->hour
        if unit in ('s', 'sec', 'second'):
            return now + datetime.timedelta(seconds=num)
        elif unit in ('m', 'min', 'minut', 'minute'):
            return now + datetime.timedelta(minutes=num)
        elif unit in ('h', 'hr', 'hour'):
            return now + datetime.timedelta(hours=num)

    # "5 minutes" / "10 mins" / "30 seconds" (without "in")
    m = re.search(r'(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\b', s)
    if m:
        num = int(m.group(1))
        unit = m.group(2)
        if any(unit.startswith(x) for x in ('sec', 's')):
            return now + datetime.timedelta(seconds=num)
        elif any(unit.startswith(x) for x in ('min', 'm')):
            return now + datetime.timedelta(minutes=num)
        elif any(unit.startswith(x) for x in ('hour', 'hr', 'h')):
            return now + datetime.timedelta(hours=num)

    # "at HH:MM" or "at 10pm" or "at 10:30pm"
    m = re.search(r'at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', s)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2)) if m.group(2) else 0
        ampm = m.group(3)
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += datetime.timedelta(days=1)
        return target

    # "tomorrow at X"
    if "tomorrow" in s:
        m2 = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', s)
        if m2:
            hour = int(m2.group(1))
            minute = int(m2.group(2)) if m2.group(2) else 0
            ampm = m2.group(3)
            if ampm == "pm" and hour < 12:
                hour += 12
            elif ampm == "am" and hour == 12:
                hour = 0
            target = (now + datetime.timedelta(days=1)).replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            return target

    return None


def set_reminder(message: str, time_str: str, chat_id: int) -> str:
    """Set a reminder. Returns confirmation or error message."""
    due = parse_time(time_str)
    if not due:
        return (
            f"❌ Couldn't understand the time: *'{time_str}'*\n\n"
            f"Try:\n• `in 5 minutes`\n• `in 1 hour`\n• `at 10pm`\n• `at 22:30`\n• `tomorrow at 9am`"
        )

    reminders = _load()
    new_id = max((r.get("id", 0) for r in reminders), default=0) + 1
    reminder = {
        "id": new_id,
        "message": message,
        "due": due.isoformat(),
        "chat_id": chat_id,
        "done": False,
    }
    reminders.append(reminder)
    _save(reminders)

    now = datetime.datetime.now()
    diff = due - now
    total_secs = int(diff.total_seconds())
    if total_secs < 60:
        when = f"{total_secs} seconds"
    elif total_secs < 3600:
        when = f"{total_secs // 60} minutes"
    else:
        when = f"{total_secs // 3600} hours {(total_secs % 3600) // 60} mins"

    time_fmt = due.strftime("%I:%M %p")
    # Escape user text so it can't break Telegram Markdown
    safe_msg = message.replace("*", "").replace("_", "").replace("`", "").replace("[", "").replace("]", "")
    return f"⏰ Reminder set!\n📝 *{safe_msg}*\n🕐 At {time_fmt} (in {when})"


def get_due_reminders() -> list[dict]:
    """Return all reminders that are due now, and mark them as done."""
    now = datetime.datetime.now()
    reminders = _load()
    due = []
    updated = False
    for r in reminders:
        if not r.get("done") and datetime.datetime.fromisoformat(r["due"]) <= now:
            due.append(r)
            r["done"] = True
            updated = True
    if updated:
        _save(reminders)
    return due


def list_reminders(chat_id: int) -> str:
    """List all pending reminders for a chat."""
    reminders = _load()
    pending = [
        r for r in reminders
        if not r.get("done") and r.get("chat_id") == chat_id
    ]
    if not pending:
        return "📭 No pending reminders. Say *'remind me to [task] in [time]'* to set one!"
    lines = ["⏰ *Your Pending Reminders:*\n"]
    for r in pending:
        due = datetime.datetime.fromisoformat(r["due"])
        now = datetime.datetime.now()
        diff = due - now
        total_secs = int(diff.total_seconds())
        if total_secs < 60:
            when = f"in {total_secs}s"
        elif total_secs < 3600:
            when = f"in {total_secs // 60}m"
        else:
            when = f"in {total_secs // 3600}h {(total_secs % 3600) // 60}m"
        time_fmt = due.strftime("%I:%M %p, %d %b")
        lines.append(f"• *{r['message']}* — {time_fmt} ({when})")
    return "\n".join(lines)


def cancel_reminder(reminder_id: int, chat_id: int) -> str:
    """Cancel a reminder by ID."""
    reminders = _load()
    for r in reminders:
        if r.get("id") == reminder_id and r.get("chat_id") == chat_id and not r.get("done"):
            r["done"] = True
            _save(reminders)
            return f"✅ Reminder cancelled: *{r['message']}*"
    return f"❌ No active reminder found with ID {reminder_id}."

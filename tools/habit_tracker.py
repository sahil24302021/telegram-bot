"""
JARVIS 3.0 — Habit Tracker Tool
Track daily habits, view streaks, and get stats.
Data persisted in data/habits.json.
"""

import json
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "habits.json"


def _load() -> dict:
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text())
        except Exception:
            pass
    return {"habits": {}}


def _save(data: dict):
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def _today() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d")


def log_habit(habit: str, note: str = "") -> str:
    """Log a habit for today."""
    data = _load()
    habit_key = habit.lower().strip()
    today = _today()

    if habit_key not in data["habits"]:
        data["habits"][habit_key] = {"logs": [], "created": today}

    habit_data = data["habits"][habit_key]
    logs = habit_data["logs"]

    # Check if already logged today
    if logs and logs[-1].get("date") == today:
        count = logs[-1].get("count", 1) + 1
        logs[-1]["count"] = count
        logs[-1]["note"] = note or logs[-1].get("note", "")
        _save(data)
        return f"✅ *{habit.title()}* logged again! (x{count} today)"

    logs.append({"date": today, "count": 1, "note": note})
    habit_data["logs"] = logs[-365:]  # Keep 1 year
    _save(data)

    # Calculate streak
    streak = _calc_streak(logs)
    emoji = "🔥" if streak >= 3 else "✅"

    return (
        f"{emoji} *{habit.title()}* logged!\n"
        f"📅 Date: {today}\n"
        f"🔥 Streak: *{streak} days*"
        + (f"\n📝 Note: {note}" if note else "")
    )


def _calc_streak(logs: list) -> int:
    """Calculate the current streak from log entries."""
    if not logs:
        return 0

    dates = sorted(set(l["date"] for l in logs), reverse=True)
    today = _today()
    yesterday = (datetime.datetime.now() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

    # Streak must include today or yesterday
    if dates[0] not in (today, yesterday):
        return 0

    streak = 1
    for i in range(1, len(dates)):
        prev = datetime.datetime.strptime(dates[i - 1], "%Y-%m-%d")
        curr = datetime.datetime.strptime(dates[i], "%Y-%m-%d")
        if (prev - curr).days == 1:
            streak += 1
        else:
            break
    return streak


def show_habits() -> str:
    """Show all tracked habits with streaks."""
    data = _load()
    habits = data.get("habits", {})

    if not habits:
        return (
            "📊 No habits tracked yet!\n\n"
            "_Tell me something like:_\n"
            "• `log habit exercise`\n"
            "• `log habit water`\n"
            "• `log habit reading`"
        )

    today = _today()
    lines = ["📊 *Your Habits:*\n"]

    for name, info in sorted(habits.items()):
        logs = info.get("logs", [])
        streak = _calc_streak(logs)
        total = sum(l.get("count", 1) for l in logs)
        done_today = "✅" if logs and logs[-1].get("date") == today else "⬜"

        streak_emoji = "🔥" if streak >= 7 else "⭐" if streak >= 3 else ""
        lines.append(
            f"{done_today} *{name.title()}* — "
            f"Streak: {streak} days {streak_emoji} | Total: {total}"
        )

    lines.append(f"\n_Log with: `log habit [name]`_")
    return "\n".join(lines)


def delete_habit(habit: str) -> str:
    """Delete a tracked habit."""
    data = _load()
    habit_key = habit.lower().strip()
    if habit_key in data["habits"]:
        del data["habits"][habit_key]
        _save(data)
        return f"🗑️ Habit *{habit.title()}* deleted."
    return f"❌ Habit *{habit.title()}* not found."

"""
JARVIS 3.0 — Pomodoro Timer Tool
Work timer with breaks. Tracks daily pomodoro stats.
Data persisted in data/pomodoro.json.
"""

import json
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "pomodoro.json"


def _load() -> dict:
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text())
        except Exception:
            pass
    return {"active": None, "history": [], "today_count": 0, "today_date": ""}


def _save(data: dict):
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(data, indent=2))


def start_pomodoro(duration_min: int = 25, task: str = "Focus") -> str:
    """Start a pomodoro timer."""
    data = _load()
    now = datetime.datetime.now()

    if data.get("active"):
        started = data["active"].get("started", "")
        return (
            f"⚠️ Pomodoro already running!\n"
            f"🎯 Task: {data['active'].get('task', 'Focus')}\n"
            f"⏱️ Started: {started}\n\n"
            f"Use /stoppomodoro to cancel it."
        )

    data["active"] = {
        "task": task,
        "duration_min": duration_min,
        "started": now.strftime("%H:%M"),
        "started_iso": now.isoformat(),
        "ends_at": (now + datetime.timedelta(minutes=duration_min)).strftime("%H:%M"),
    }
    _save(data)

    return (
        f"🍅 *Pomodoro Started!*\n\n"
        f"🎯 Task: *{task}*\n"
        f"⏱️ Duration: {duration_min} minutes\n"
        f"🔔 Ends at: {data['active']['ends_at']}\n\n"
        f"_Focus mode ON — let's crush it! 💪_"
    )


def stop_pomodoro() -> str:
    """Stop the active pomodoro and log it."""
    data = _load()
    if not data.get("active"):
        return "❌ No active pomodoro to stop."

    active = data["active"]
    now = datetime.datetime.now()
    started = datetime.datetime.fromisoformat(active["started_iso"])
    elapsed_min = round((now - started).total_seconds() / 60, 1)

    # Check if today's date matches
    today = now.strftime("%Y-%m-%d")
    if data.get("today_date") != today:
        data["today_count"] = 0
        data["today_date"] = today
    data["today_count"] = data.get("today_count", 0) + 1

    # Log to history
    data["history"].append({
        "task": active.get("task", "Focus"),
        "duration": elapsed_min,
        "date": today,
        "started": active.get("started", ""),
        "ended": now.strftime("%H:%M"),
    })
    data["history"] = data["history"][-100:]  # Keep last 100
    data["active"] = None
    _save(data)

    return (
        f"🍅 *Pomodoro Complete!*\n\n"
        f"🎯 Task: {active.get('task', 'Focus')}\n"
        f"⏱️ Duration: {elapsed_min} minutes\n"
        f"📊 Today's count: *{data['today_count']}* pomodoros\n\n"
        f"_Take a 5 min break! ☕_"
    )


def pomodoro_status() -> str:
    """Get current pomodoro status and stats."""
    data = _load()
    today = datetime.datetime.now().strftime("%Y-%m-%d")

    # Count today's pomodoros
    today_count = data.get("today_count", 0) if data.get("today_date") == today else 0

    # Calculate streaks
    history = data.get("history", [])
    total = len(history)
    total_minutes = sum(h.get("duration", 0) for h in history)

    lines = ["🍅 *Pomodoro Stats:*\n"]

    if data.get("active"):
        active = data["active"]
        lines.append(f"🟢 *Active:* {active.get('task', 'Focus')}")
        lines.append(f"⏱️ Started: {active.get('started', '?')} → Ends: {active.get('ends_at', '?')}\n")
    else:
        lines.append("⚪ No active pomodoro\n")

    lines.append(f"📊 Today: *{today_count}* pomodoros")
    lines.append(f"📈 All time: *{total}* pomodoros ({total_minutes:.0f} min total)")

    # Today's breakdown
    today_sessions = [h for h in history if h.get("date") == today]
    if today_sessions:
        lines.append("\n📋 *Today's Sessions:*")
        for s in today_sessions[-5:]:
            lines.append(f"  • {s.get('started','')}–{s.get('ended','')} → {s.get('task','Focus')} ({s.get('duration',0):.0f}m)")

    return "\n".join(lines)


def check_pomodoro_due() -> dict | None:
    """Check if active pomodoro has ended. Returns info dict if due, None otherwise."""
    data = _load()
    if not data.get("active"):
        return None

    active = data["active"]
    now = datetime.datetime.now()
    started = datetime.datetime.fromisoformat(active["started_iso"])
    duration = active.get("duration_min", 25)

    if (now - started).total_seconds() >= duration * 60:
        return {
            "task": active.get("task", "Focus"),
            "duration": duration,
        }
    return None

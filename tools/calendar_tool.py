"""
JARVIS 2.0 — Calendar Tool
Add events and list upcoming events via macOS Calendar app.
"""

import subprocess
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")


def _run(script: str, timeout: int = 15) -> tuple[bool, str]:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout.strip()
    except Exception as e:
        return False, str(e)


def add_event(title: str, date_str: str, time_str: str = "10:00 AM",
              duration_hours: float = 1.0, notes: str = "", calendar: str = "Work") -> str:
    """
    Add an event to macOS Calendar.
    date_str: e.g. "Feb 22 2026" or "tomorrow" or "2026-02-22"
    time_str: e.g. "3:00 PM" or "15:00"
    """
    # Parse the date
    now = datetime.now(IST)
    date_obj = _parse_date(date_str, now)
    if not date_obj:
        return f"❌ Could not parse date: {date_str}"

    time_obj = _parse_time(time_str)
    if not time_obj:
        return f"❌ Could not parse time: {time_str}"

    start = date_obj.replace(hour=time_obj.hour, minute=time_obj.minute, second=0)
    end = start + timedelta(hours=duration_hours)

    # Format for AppleScript
    def fmt(dt):
        return dt.strftime("%A, %B %d, %Y at %I:%M:%S %p")

    title_s = title.replace('"', '\\"')
    notes_s = notes.replace('"', '\\"')
    start_s = fmt(start)
    end_s = fmt(end)

    script = f'''
tell application "Calendar"
    activate
    set startDate to date "{start_s}"
    set endDate to date "{end_s}"
    set targetCal to missing value
    repeat with c in calendars
        if name of c is "{calendar}" then
            set targetCal to c
        end if
    end repeat
    if targetCal is missing value then
        set targetCal to first calendar
    end if
    tell targetCal
        make new event with properties {{summary:"{title_s}", start date:startDate, end date:endDate, description:"{notes_s}"}}
    end tell
end tell
'''
    ok, out = _run(script)
    if ok:
        return (
            f"✅ Event added to Calendar!\n"
            f"📅 {title}\n"
            f"🕐 {start.strftime('%a, %b %d %Y at %I:%M %p')}\n"
            f"⏱️ Duration: {duration_hours}h"
        )
    return f"❌ Could not add event: {out}"


def list_events(days_ahead: int = 7) -> str:
    """List upcoming calendar events for the next N days."""
    now = datetime.now(IST)
    end = now + timedelta(days=days_ahead)

    end_s = end.strftime("%A, %B %d, %Y at %I:%M:%S %p")

    script = f'''
tell application "Calendar"
    set nowDate to (current date)
    set endDate to date "{end_s}"
    set output to ""
    repeat with c in calendars
        try
            set evts to (every event of c whose start date >= nowDate and start date <= endDate)
            repeat with e in evts
                set output to output & (summary of e) & " | " & ((start date of e) as string) & "\\n"
            end repeat
        end try
    end repeat
    return output
end tell
'''
    ok, out = _run(script, timeout=20)
    if ok and out.strip():
        lines = [l.strip() for l in out.strip().split("\n") if l.strip()]
        result = f"📅 Upcoming Events (next {days_ahead} days):\n\n"
        for line in lines[:20]:
            parts = line.split(" | ", 1)
            title = parts[0]
            when = parts[1] if len(parts) > 1 else ""
            result += f"• {title}\n  🕐 {when}\n"
        return result.strip()
    return f"📅 No events in the next {days_ahead} days."


def _parse_date(s: str, ref: datetime) -> datetime | None:
    s = s.lower().strip()
    if s in ("today",):
        return ref
    if s in ("tomorrow",):
        return ref + timedelta(days=1)
    if "day after tomorrow" in s:
        return ref + timedelta(days=2)
    # Try various formats
    for fmt in ["%Y-%m-%d", "%d %b %Y", "%b %d %Y", "%d/%m/%Y", "%B %d %Y", "%d %B %Y"]:
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=IST)
        except ValueError:
            continue
    # Try "next monday" etc
    days_of_week = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]
    for i, day in enumerate(days_of_week):
        if day in s:
            current_dow = ref.weekday()
            days_until = (i - current_dow) % 7
            if days_until == 0:
                days_until = 7
            return ref + timedelta(days=days_until)
    return None


def _parse_time(s: str) -> datetime | None:
    s = s.strip()
    for fmt in ["%I:%M %p", "%I:%M%p", "%H:%M", "%I %p", "%I%p"]:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None

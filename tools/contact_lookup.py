"""
JARVIS 3.0 — Contacts Lookup Tool
Search macOS Contacts via AppleScript.
Find phone numbers, emails by name.
"""

import subprocess


def _run(script: str) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=15)
        return r.stdout.strip() if r.returncode == 0 else r.stderr.strip()
    except Exception as e:
        return f"Error: {e}"


def search_contacts(name: str) -> str:
    """Search macOS Contacts for a person by name."""
    script = f'''
tell application "Contacts"
    set matchedPeople to (every person whose name contains "{name}")
    if (count of matchedPeople) = 0 then
        return "NO_RESULTS"
    end if
    set output to ""
    repeat with p in matchedPeople
        set pName to name of p
        set pPhones to ""
        set pEmails to ""
        repeat with ph in phones of p
            set pPhones to pPhones & label of ph & ": " & value of ph & ", "
        end repeat
        repeat with em in emails of p
            set pEmails to pEmails & value of em & ", "
        end repeat
        set output to output & pName & "|" & pPhones & "|" & pEmails & "\\n"
    end repeat
    return output
end tell
'''
    result = _run(script)

    if result == "NO_RESULTS" or not result:
        return f"❌ No contacts found matching *{name}*"

    lines = ["📇 *Contacts matching:* " + name + "\n"]
    for entry in result.strip().split("\n"):
        if not entry.strip():
            continue
        parts = entry.split("|")
        n = parts[0].strip() if len(parts) > 0 else "?"
        phones = parts[1].strip().rstrip(",") if len(parts) > 1 else ""
        emails = parts[2].strip().rstrip(",") if len(parts) > 2 else ""

        lines.append(f"👤 *{n}*")
        if phones:
            lines.append(f"  📱 {phones}")
        if emails:
            lines.append(f"  📧 {emails}")
        lines.append("")

    return "\n".join(lines)


def get_phone(name: str) -> str:
    """Get just the phone number for a contact."""
    script = f'''
tell application "Contacts"
    set matchedPeople to (every person whose name contains "{name}")
    if (count of matchedPeople) = 0 then
        return "NOT_FOUND"
    end if
    set p to item 1 of matchedPeople
    if (count of phones of p) > 0 then
        return value of item 1 of phones of p
    end if
    return "NO_PHONE"
end tell
'''
    result = _run(script)
    if result in ("NOT_FOUND", "NO_PHONE") or not result:
        return f"❌ No phone number found for *{name}*"
    return f"📱 *{name}*: `{result}`"


def get_email(name: str) -> str:
    """Get the email address for a contact."""
    script = f'''
tell application "Contacts"
    set matchedPeople to (every person whose name contains "{name}")
    if (count of matchedPeople) = 0 then
        return "NOT_FOUND"
    end if
    set p to item 1 of matchedPeople
    if (count of emails of p) > 0 then
        return value of item 1 of emails of p
    end if
    return "NO_EMAIL"
end tell
'''
    result = _run(script)
    if result in ("NOT_FOUND", "NO_EMAIL") or not result:
        return f"❌ No email found for *{name}*"
    return f"📧 *{name}*: `{result}`"

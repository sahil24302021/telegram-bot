"""
JARVIS 2.0 — Apple Notes Tool
Create, list, and search notes in Apple Notes app via AppleScript.
"""

import subprocess


def _run(script: str, timeout: int = 15) -> tuple[bool, str]:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout.strip()
    except Exception as e:
        return False, str(e)


def create_note(title: str, content: str, folder: str = "Notes") -> str:
    """Create a new note in Apple Notes."""
    title_s = title.replace('"', '\\"').replace("'", "\\'")
    content_s = content.replace('"', '\\"').replace("'", "\\'").replace("\n", "\\n")
    script = f'''
tell application "Notes"
    activate
    tell account "iCloud"
        try
            set targetFolder to folder "{folder}"
        on error
            set targetFolder to folder "Notes"
        end try
        set newNote to make new note at targetFolder with properties {{name:"{title_s}", body:"{content_s}"}}
        return name of newNote
    end tell
end tell
'''
    ok, out = _run(script)
    if ok:
        return f"📝 Note created: *{title}*\n📁 Folder: {folder}"
    return f"❌ Could not create note: {out}"


def list_notes(count: int = 10) -> str:
    """List recent notes from Apple Notes."""
    script = f'''
tell application "Notes"
    set output to ""
    set noteList to notes of default account
    set c to 0
    repeat with n in noteList
        if c < {count} then
            set output to output & (name of n) & "\\n"
            set c to c + 1
        end if
    end repeat
    return output
end tell
'''
    ok, out = _run(script, timeout=20)
    if ok and out.strip():
        lines = [l.strip() for l in out.strip().split("\n") if l.strip()]
        result = f"📋 *Recent Notes ({count}):*\n\n"
        for i, note in enumerate(lines[:count], 1):
            result += f"{i}. {note}\n"
        return result.strip()
    return "📋 No notes found in Apple Notes."


def search_notes(keyword: str) -> str:
    """Search notes containing a keyword."""
    kw = keyword.replace('"', '\\"')
    script = f'''
tell application "Notes"
    set output to ""
    set matched to 0
    repeat with n in notes of default account
        if body of n contains "{kw}" or name of n contains "{kw}" then
            set output to output & (name of n) & ": " & (text 1 thru (min of 80 of length of body of n) of body of n) & "\\n---\\n"
            set matched to matched + 1
            if matched >= 5 then exit repeat
        end if
    end repeat
    if matched = 0 then return "NOT_FOUND"
    return output
end tell
'''
    ok, out = _run(script, timeout=30)
    if "NOT_FOUND" in out:
        return f"📋 No notes found containing: '{keyword}'"
    if ok and out.strip():
        return f"🔍 *Notes matching '{keyword}':*\n\n{out.strip()[:2000]}"
    return "❌ Could not search notes"


def get_note(title_keyword: str) -> str:
    """Get the content of a specific note."""
    kw = title_keyword.replace('"', '\\"')
    script = f'''
tell application "Notes"
    repeat with n in notes of default account
        if name of n contains "{kw}" then
            return name of n & "\\n\\n" & body of n
        end if
    end repeat
    return "NOT_FOUND"
end tell
'''
    ok, out = _run(script, timeout=20)
    if "NOT_FOUND" in out:
        return f"❌ No note found with title containing: '{title_keyword}'"
    if ok and out:
        lines = out.strip().split("\n", 1)
        title = lines[0] if lines else ""
        body = lines[1] if len(lines) > 1 else ""
        return f"📝 *{title}*\n\n{body[:2000]}"
    return "❌ Could not read note"

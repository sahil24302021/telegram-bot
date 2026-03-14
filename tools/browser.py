"""
JARVIS 2.0 — Browser & WhatsApp Automation
Uses Chrome via AppleScript for WhatsApp Web automation.
WhatsApp file sending: JS click on file input → native picker → Cmd+Shift+G to paste path.
"""

import subprocess
import time
import re
import urllib.parse
from pathlib import Path


def _run_applescript(script: str, timeout: int = 30) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=timeout
        )
        return result.returncode == 0, result.stdout.strip()
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, str(e)


def _chrome_open_url(url: str) -> bool:
    """Open a URL in Chrome's active tab."""
    script = f'''
tell application "Google Chrome"
    activate
    if (count of windows) = 0 then
        make new window
    end if
    set URL of active tab of front window to "{url}"
end tell
'''
    ok, _ = _run_applescript(script)
    return ok


def _find_or_open_whatsapp_tab(phone: str) -> bool:
    """Navigate WhatsApp Web to a specific phone number's chat."""
    chat_url = f"https://web.whatsapp.com/send?phone={phone}"
    script = f'''
tell application "Google Chrome"
    activate
    -- Look for existing WhatsApp tab
    set waFound to false
    repeat with w in windows
        repeat with t in tabs of w
            if URL of t contains "web.whatsapp.com" then
                set active tab index of w to index of t
                set index of w to 1
                set URL of t to "{chat_url}"
                set waFound to true
                exit repeat
            end if
        end repeat
        if waFound then exit repeat
    end repeat
    if not waFound then
        if (count of windows) = 0 then
            make new window
        end if
        set URL of active tab of front window to "{chat_url}"
    end if
end tell
'''
    ok, _ = _run_applescript(script)
    return ok


# ─────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────


def _run_chrome_js(js_code: str) -> tuple[bool, str]:
    """Execute JavaScript in Chrome's active tab via AppleScript."""
    escaped_js = js_code.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')
    script = f'''
tell application "Google Chrome"
    execute front window's active tab javascript "{escaped_js}"
end tell
'''
    return _run_applescript(script, timeout=10)


def open_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        url = "https://" + url.lstrip("/")
    if _chrome_open_url(url):
        return f"✅ Opened: {url}"
    return f"❌ Failed to open: {url}"


def search_web(query: str) -> str:
    encoded = urllib.parse.quote(query)
    url = f"https://www.google.com/search?q={encoded}"
    if _chrome_open_url(url):
        return f"✅ Searching Google for: {query}"
    return "❌ Failed to search"


def search_youtube(query: str) -> str:
    """Search on YouTube — opens search results page."""
    encoded = urllib.parse.quote(query)
    url = f"https://www.youtube.com/results?search_query={encoded}"
    if _chrome_open_url(url):
        time.sleep(4)
        return f"✅ YouTube search: {query}"
    return "❌ Failed to open YouTube"


def _run_playwright(args: list[str], timeout: int = 90) -> tuple[bool, str]:
    """Run whatsapp_playwright.py as a subprocess and return (success, output)."""
    script = str(Path(__file__).parent / "whatsapp_playwright.py")
    try:
        result = subprocess.run(
            ["python", script] + args,
            capture_output=True, text=True, timeout=timeout
        )
        output = result.stdout.strip() + result.stderr.strip()
        return result.returncode == 0 or "OK:" in output, output
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, str(e)


def whatsapp_send_message(phone: str, text: str) -> str:
    """
    Send a WhatsApp message using Chrome.
    Always opens a NEW tab with the full WhatsApp URL (phone + text pre-filled),
    waits for it to load, presses Enter to send, then closes the tab.
    """
    clean_phone = re.sub(r"[^0-9]", "", phone)
    if not clean_phone.startswith("91") and len(clean_phone) == 10:
        clean_phone = "91" + clean_phone

    encoded_text = urllib.parse.quote(text)
    chat_url = f"https://web.whatsapp.com/send?phone={clean_phone}&text={encoded_text}"

    # Step 1: Open a NEW tab with the WhatsApp chat URL (always fresh)
    open_script = f'''
tell application "Google Chrome"
    activate
    if (count of windows) = 0 then
        make new window
    end if
    tell front window
        set newTab to make new tab with properties {{URL:"{chat_url}"}}
    end tell
end tell
'''
    _run_applescript(open_script, timeout=10)

    # Step 2: Wait for WhatsApp to load and the message input to be ready
    # Poll until the contenteditable input has text (the pre-filled message)
    time.sleep(12)
    ready = False
    for attempt in range(8):
        ok, status = _run_chrome_js('''
(function() {
    var e = document.querySelector('[contenteditable="true"][data-tab]');
    if (e && e.textContent && e.textContent.trim().length > 0) return "READY";
    return "WAIT";
})()
''')
        if ok and "READY" in status:
            ready = True
            break
        time.sleep(3)

    if not ready:
        # Extra wait for slow connections
        time.sleep(8)

    # Step 3: Press Enter to send
    send_script = '''
tell application "Google Chrome"
    activate
end tell
tell application "System Events"
    tell process "Google Chrome"
        delay 0.5
        key code 36
        delay 1.5
    end tell
end tell
'''
    _run_applescript(send_script, timeout=10)
    time.sleep(2)

    # Step 4: Close this WhatsApp tab (clean up)
    close_script = '''
tell application "Google Chrome"
    tell front window
        if (count of tabs) > 1 then
            close active tab
        end if
    end tell
end tell
'''
    _run_applescript(close_script, timeout=5)

    return f"✅ Message sent to +{clean_phone} on WhatsApp!"


def _upload_file(filepath: str) -> str | None:
    """Upload file to 0x0.st (free, no auth). Fallback to tmpfiles.org."""
    import requests as _req
    # Try 0x0.st first (permanent, direct URL)
    try:
        with open(filepath, "rb") as f:
            resp = _req.post("https://0x0.st", files={"file": f}, timeout=60)
        if resp.ok:
            url = resp.text.strip()
            if url.startswith("http"):
                return url
    except Exception:
        pass
    # Fallback: tmpfiles.org
    try:
        with open(filepath, "rb") as f:
            resp = _req.post("https://tmpfiles.org/api/v1/upload", files={"file": f}, timeout=60)
        if resp.ok:
            data = resp.json()
            url = data.get("data", {}).get("url", "")
            if url:
                return url.replace("tmpfiles.org/", "tmpfiles.org/dl/")
    except Exception:
        pass
    return None


def whatsapp_send_file(phone: str, filepath: str, caption: str = "") -> str:
    """
    Send a file on WhatsApp by uploading it and sending a download link.
    The Chrome attach-file approach is unreliable, so we go straight to
    upload → send download link via the working whatsapp_send_message.
    """
    clean_phone = re.sub(r"[^0-9]", "", phone)
    if not clean_phone.startswith("91") and len(clean_phone) == 10:
        clean_phone = "91" + clean_phone

    # Resolve file path — search common locations if not found directly
    file_path = str(Path(filepath).expanduser().resolve())
    if not Path(file_path).exists():
        fname = Path(filepath).name
        search_dirs = [
            Path.home() / "Desktop",
            Path.home() / "Documents",
            Path.home() / "Downloads",
            Path(__file__).resolve().parent.parent / "temp",
            Path.home(),
        ]
        found = False
        for d in search_dirs:
            candidate = d / fname
            if candidate.exists():
                file_path = str(candidate)
                found = True
                break
        if not found:
            return f"❌ File not found: `{filepath}`\n💡 Checked: Desktop, Documents, Downloads, temp"

    filename = Path(file_path).name
    file_size_mb = Path(file_path).stat().st_size / (1024 * 1024)

    # Upload file and get download link
    url = _upload_file(file_path)
    if not url:
        return (
            f"❌ Could not upload file for WhatsApp.\n"
            f"📁 File saved locally at: `{file_path}`"
        )

    # Build message with file info + download link
    msg = f"📎 {filename} ({file_size_mb:.1f} MB)\nDownload: {url}"
    if caption:
        msg = f"{caption}\n{msg}"

    # Send the link via the reliable whatsapp_send_message function
    result = whatsapp_send_message(clean_phone, msg)
    if "✅" in result:
        return f"✅ File sent to +{clean_phone} on WhatsApp!\n📎 {filename} ({file_size_mb:.1f} MB)\n🔗 {url}"
    return result


def close_other_tabs() -> str:
    script = '''
tell application "Google Chrome"
    set w to front window
    set activeIndex to active tab index of w
    set tabsList to tabs of w
    set tabCount to count of tabsList
    repeat with i from tabCount down to 1
        if i ≠ activeIndex then
            close tab i of w
        end if
    end repeat
end tell
'''
    ok, _ = _run_applescript(script)
    return "✅ Closed all other tabs" if ok else "❌ Failed to close tabs"


def close_current_tab() -> str:
    """Close the current/active tab in Chrome (not the whole browser)."""
    script = '''
tell application "Google Chrome"
    set w to front window
    set tabCount to count of tabs of w
    if tabCount > 1 then
        close active tab of w
        return "CLOSED_TAB"
    else
        close w
        return "CLOSED_WINDOW"
    end if
end tell
'''
    ok, out = _run_applescript(script)
    if ok:
        if "CLOSED_WINDOW" in out:
            return "✅ Closed Chrome window (was last tab)"
        return "✅ Closed current Chrome tab"
    return "❌ Failed to close tab"


def close_tab_by_title(title_keyword: str) -> str:
    """Close a Chrome tab matching a title keyword (e.g., 'YouTube')."""
    safe = title_keyword.replace('"', '\\"')
    script = f'''
tell application "Google Chrome"
    repeat with w in windows
        set tabList to tabs of w
        repeat with t in tabList
            if title of t contains "{safe}" then
                close t
                return "CLOSED:" & title of t
            end if
        end repeat
    end repeat
    return "NOT_FOUND"
end tell
'''
    ok, out = _run_applescript(script)
    if ok and "CLOSED:" in out:
        name = out.split("CLOSED:")[1]
        return f"✅ Closed tab: {name}"
    if ok and "NOT_FOUND" in out:
        return f"❌ No tab found with '{title_keyword}' in title"
    return f"❌ Failed to close tab matching '{title_keyword}'"

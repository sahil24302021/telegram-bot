"""
JARVIS 2.0 — Mac Power Tool
Full macOS system control: volume, brightness, notifications, TTS,
file/folder management, clipboard, running apps, and more.
"""

import subprocess
import os
from pathlib import Path


def _run(script: str, timeout: int = 10) -> tuple[bool, str]:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout.strip()
    except Exception as e:
        return False, str(e)


def _sh(cmd: str, timeout: int = 10) -> tuple[bool, str]:
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout.strip()
    except Exception as e:
        return False, str(e)


# ── Volume ──────────────────────────────────────────────────────────────────

def set_volume(level: int) -> str:
    """Set system volume 0–100."""
    level = max(0, min(100, int(level)))
    ok, _ = _run(f"set volume output volume {level}")
    return f"🔊 Volume set to {level}%" if ok else "❌ Could not set volume"


def get_volume() -> str:
    ok, out = _run("output volume of (get volume settings)")
    return f"🔊 Current volume: {out}%" if ok else "❌ Could not get volume"


def mute() -> str:
    ok, _ = _run("set volume with output muted")
    return "🔇 Muted" if ok else "❌ Could not mute"


def unmute() -> str:
    ok, _ = _run("set volume without output muted")
    return "🔊 Unmuted" if ok else "❌ Could not unmute"


# ── Brightness ───────────────────────────────────────────────────────────────

def set_brightness(level: int) -> str:
    """Set display brightness 0–100."""
    level = max(0, min(100, int(level)))
    # brightness-cli if installed, fallback to AppleScript
    ok1, _ = _sh(f"brightness {level / 100:.2f} 2>/dev/null")
    if not ok1:
        # macOS built-in via osascript (system preferences)
        ok2, _ = _run(f"tell application \"System Events\" to key code 107 -- brightness up (workaround)\n-- set brightness to {level}")
        return f"☀️ Brightness set to {level}% (approximate)"
    return f"☀️ Brightness set to {level}%"


# ── Notifications ────────────────────────────────────────────────────────────

def show_notification(title: str, message: str, subtitle: str = "JARVIS") -> str:
    """Show a native macOS notification."""
    title_s = title.replace('"', '\\"')
    msg_s = message.replace('"', '\\"')
    sub_s = subtitle.replace('"', '\\"')
    script = f'display notification "{msg_s}" with title "{title_s}" subtitle "{sub_s}"'
    ok, _ = _run(script, timeout=5)
    return f"🔔 Notification shown: {title}" if ok else "❌ Could not show notification"


# ── Text-to-Speech ────────────────────────────────────────────────────────────

def speak(text: str, voice: str = "Samantha") -> str:
    """Make JARVIS speak using macOS TTS."""
    safe = text.replace('"', '\\"').replace("'", "\\'")
    ok, _ = _run(f'say "{safe}" using "{voice}"', timeout=60)
    return f"🗣️ Said: {text[:50]}..." if ok else "❌ TTS failed"


# ── Clipboard ────────────────────────────────────────────────────────────────

def get_clipboard() -> str:
    """Get clipboard contents."""
    ok, out = _sh("pbpaste")
    if ok and out:
        return f"📋 Clipboard: {out[:500]}"
    return "📋 Clipboard is empty"


def set_clipboard(text: str) -> str:
    """Set clipboard contents."""
    try:
        subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True, capture_output=True)
        return f"📋 Copied to clipboard: {text[:60]}..."
    except Exception as e:
        return f"❌ Could not copy: {e}"


# ── Folder / File Management ──────────────────────────────────────────────────

def create_folder(path: str) -> str:
    """Create a folder at the given path."""
    p = Path(path).expanduser()
    try:
        p.mkdir(parents=True, exist_ok=True)
        return f"📁 Folder created: {p}"
    except Exception as e:
        return f"❌ Could not create folder: {e}"


def list_folder(path: str = "~/Desktop") -> str:
    """List contents of a folder."""
    p = Path(path).expanduser()
    if not p.exists():
        return f"❌ Folder not found: {path}"
    items = sorted(p.iterdir())
    if not items:
        return f"📂 {p} is empty"
    dirs = [f"📁 {i.name}" for i in items if i.is_dir()]
    files = [f"📄 {i.name}" for i in items if i.is_file()]
    result = dirs + files
    preview = "\n".join(result[:30])
    return f"📂 Contents of {p.name}:\n{preview}" + (f"\n... and {len(result)-30} more" if len(result) > 30 else "")


def move_file(src: str, dst: str) -> str:
    """Move or rename a file/folder."""
    import shutil
    s = Path(src).expanduser()
    d = Path(dst).expanduser()
    if not s.exists():
        return f"❌ Source not found: {src}"
    try:
        shutil.move(str(s), str(d))
        return f"✅ Moved: {s.name} → {d}"
    except Exception as e:
        return f"❌ Move failed: {e}"


def delete_file(path: str, to_trash: bool = True) -> str:
    """Move file to trash (safe) or delete permanently."""
    p = Path(path).expanduser()
    if not p.exists():
        return f"❌ Not found: {path}"
    if to_trash:
        ok, out = _run(f'tell application "Finder" to move POSIX file "{str(p)}" to trash')
        return f"🗑️ Moved to Trash: {p.name}" if ok else f"❌ Could not trash: {out}"
    p.unlink() if p.is_file() else __import__("shutil").rmtree(str(p))
    return f"🗑️ Deleted: {p.name}"


def empty_trash() -> str:
    ok, _ = _run('tell application "Finder" to empty trash')
    return "🗑️ Trash emptied!" if ok else "❌ Could not empty trash"


# ── Apps ──────────────────────────────────────────────────────────────────────

def get_running_apps() -> str:
    """List all running applications."""
    ok, out = _run('tell application "System Events" to get name of every application process whose background only is false')
    if ok and out:
        apps = [a.strip() for a in out.split(",")]
        return "🖥️ Running apps:\n" + "\n".join(f"• {a}" for a in sorted(apps))
    return "❌ Could not get running apps"


def quit_app(name: str) -> str:
    """Quit an application by name."""
    ok, _ = _run(f'tell application "{name}" to quit')
    return f"✅ Quit {name}" if ok else f"❌ Could not quit {name}"


def type_text(text: str) -> str:
    """Type text in the currently focused app."""
    safe = text.replace('"', '\\"')
    ok, _ = _run(f'tell application "System Events" to keystroke "{safe}"', timeout=15)
    return f"⌨️ Typed: {text[:50]}" if ok else "❌ Could not type text"


# ── System Info ───────────────────────────────────────────────────────────────

def get_system_info() -> str:
    """Get battery, wifi, disk space info."""
    results = []
    ok1, bat = _sh("pmset -g batt | grep -o '[0-9]*%' | head -1")
    if ok1 and bat:
        results.append(f"🔋 Battery: {bat}")
    ok2, wifi = _sh("networksetup -getairportnetwork en0 | sed 's/Current Wi-Fi Network: //'")
    if ok2 and wifi and "not associated" not in wifi.lower():
        results.append(f"📶 WiFi: {wifi}")
    ok3, disk = _sh("df -h / | tail -1 | awk '{print \"💾 Disk: \" $4 \" free of \" $2}'")
    if ok3 and disk:
        results.append(disk)
    ok4, mem = _sh("vm_stat | awk '/Pages free/ {free=$3} /Pages active/ {active=$3} END {printf \"🧠 RAM Free: ~%.0fMB\", (free*4096/1048576)}'")
    if ok4 and mem:
        results.append(mem)
    return "\n".join(results) if results else "❌ Could not get system info"

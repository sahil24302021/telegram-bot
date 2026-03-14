"""
JARVIS 2.0 — Mac System Control
Screenshot, app launching, system commands, VS Code, etc.
"""

import subprocess
import time
from pathlib import Path
from PIL import Image


TEMP_DIR = Path(__file__).resolve().parent.parent / "temp"
TEMP_DIR.mkdir(exist_ok=True)

SCREENSHOT_ORIG = TEMP_DIR / "vision.png"
SCREENSHOT_COMPRESSED = TEMP_DIR / "vision_small.jpg"


def _run_applescript(script: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True
        )
        return result.returncode == 0, result.stdout.strip()
    except Exception as e:
        return False, str(e)


def take_screenshot() -> tuple[bool, str]:
    """Take a screenshot and return (success, compressed_path)."""
    SCREENSHOT_ORIG.unlink(missing_ok=True)
    SCREENSHOT_COMPRESSED.unlink(missing_ok=True)

    subprocess.run(["screencapture", "-x", str(SCREENSHOT_ORIG)], capture_output=True)

    if not SCREENSHOT_ORIG.is_file():
        return False, ""

    try:
        img = Image.open(SCREENSHOT_ORIG)
        if img.width > 1920:
            ratio = 1920 / img.width
            img = img.resize((1920, int(img.height * ratio)), Image.Resampling.LANCZOS)
        img.convert("RGB").save(SCREENSHOT_COMPRESSED, "JPEG", quality=82)
        return True, str(SCREENSHOT_COMPRESSED)
    except Exception as e:
        return False, str(e)


def open_app(app_name: str) -> str:
    """Open any Mac application by name."""
    # Try direct AppleScript first
    script = f'tell application "{app_name.title()}" to activate'
    ok, _ = _run_applescript(script)
    if ok:
        return f"✅ Opened {app_name}"

    # Fallback: use 'open' command
    try:
        subprocess.run(["open", "-a", app_name], check=True, capture_output=True)
        return f"✅ Opened {app_name}"
    except Exception:
        pass

    # Fallback: Spotlight search
    script2 = f'''
tell application "System Events"
    key code 49 using command down
    delay 0.5
    keystroke "{app_name}"
    delay 1
    keystroke return
end tell
'''
    ok2, _ = _run_applescript(script2)
    return f"✅ Searching for {app_name}" if ok2 else f"❌ Could not open {app_name}"


def open_vscode(folder_path: str = "") -> str:
    """Open VS Code, optionally at a specific folder."""
    try:
        if folder_path:
            subprocess.run(["open", "-a", "Visual Studio Code", folder_path], check=True)
        else:
            subprocess.run(["open", "-a", "Visual Studio Code"], check=True)
        return "✅ Opened VS Code"
    except Exception:
        # Try 'code' CLI
        try:
            cmd = ["code", folder_path] if folder_path else ["code"]
            subprocess.run(cmd, check=True)
            return "✅ Opened VS Code"
        except Exception:
            return "❌ VS Code not found. Install it from https://code.visualstudio.com"


def lock_mac() -> str:
    script = 'tell app "System Events" to keystroke "q" using {control down, command down}'
    ok, _ = _run_applescript(script)
    return "✅ Mac locked" if ok else "❌ Failed to lock"


def shutdown_mac() -> str:
    script = 'tell app "System Events" to shut down'
    ok, _ = _run_applescript(script)
    return "✅ Shutting down..." if ok else "❌ Failed"


def restart_mac() -> str:
    script = 'tell app "System Events" to restart'
    ok, _ = _run_applescript(script)
    return "✅ Restarting..." if ok else "❌ Failed"


def get_battery_level() -> str:
    try:
        result = subprocess.run(
            ["pmset", "-g", "batt"],
            capture_output=True, text=True
        )
        for line in result.stdout.splitlines():
            if "%" in line:
                import re
                m = re.search(r"(\d+)%", line)
                if m:
                    return f"🔋 Battery: {m.group(1)}%"
    except Exception:
        pass
    return "❌ Could not get battery level"


def get_wifi_name() -> str:
    try:
        result = subprocess.run(
            ["/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport", "-I"],
            capture_output=True, text=True
        )
        for line in result.stdout.splitlines():
            if " SSID:" in line:
                return f"📶 WiFi: {line.split(':')[1].strip()}"
    except Exception:
        pass
    return "❌ Could not get WiFi info"


def type_text(text: str) -> str:
    """Type text using keyboard simulation."""
    script = f'tell application "System Events" to keystroke "{text}"'
    ok, _ = _run_applescript(script)
    return "✅ Typed text" if ok else "❌ Failed to type"


def press_key(key: str) -> str:
    """Press a keyboard key (e.g. 'return', 'escape', 'tab')."""
    key_map = {
        "enter": "return", "return": "return",
        "escape": "escape", "esc": "escape",
        "tab": "tab", "space": "space",
        "up": "up arrow", "down": "down arrow",
        "left": "left arrow", "right": "right arrow",
    }
    k = key_map.get(key.lower(), key)
    script = f'tell application "System Events" to key code "{k}"'
    ok, _ = _run_applescript(script)
    return f"✅ Pressed {key}" if ok else f"❌ Failed to press {key}"

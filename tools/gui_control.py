"""
JARVIS 2.0 — GUI Control Tool (Screen Interaction)
Click buttons, press keys, find elements on screen, interact with ANY app.
Uses macOS Accessibility APIs + AppleScript + keyboard shortcuts.
Chrome JS is ENABLED — can execute JavaScript in Chrome for reliable web interaction.
Also uses:
- Accessibility API for clicking buttons in native apps
- Keyboard shortcuts for Chrome/YouTube control
- Media keys for system-wide media control
"""

import subprocess
import time
import re
from pathlib import Path

TEMP_DIR = Path(__file__).resolve().parent.parent / "temp"


def _run(script: str, timeout: int = 15) -> tuple[bool, str]:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout.strip()
    except Exception as e:
        return False, str(e)


def _sh(cmd: str, timeout: int = 15) -> tuple[bool, str]:
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout.strip()
    except Exception as e:
        return False, str(e)


def _try_chrome_js(js_code: str) -> tuple[bool, str]:
    """Try to execute JS in Chrome using multi-line AppleScript for safety."""
    # Use a heredoc-style approach to avoid quote escaping issues
    # Write JS to a temp file and read it, OR use multi-line AppleScript
    try:
        # Strategy: Use subprocess with separate AppleScript lines
        # This avoids all shell/quote escaping problems
        script = '''
tell application "Google Chrome"
    set jsCode to "''' + js_code.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ') + '''"
    execute front window's active tab javascript jsCode
end tell
'''
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            err = r.stderr.strip()
            if "turned off" in err or "AppleScript" in err or "12)" in err:
                return False, "JS_DISABLED"
            return False, err
        return True, r.stdout.strip()
    except Exception as e:
        return False, str(e)


def _try_chrome_js_file(js_code: str) -> tuple[bool, str]:
    """Execute JS in Chrome by writing to a temp file — most reliable method."""
    import tempfile
    try:
        # Write JS to temp file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.js', delete=False) as f:
            f.write(js_code)
            js_path = f.name
        
        # Use osascript to read file and execute
        script = f'''
tell application "Google Chrome"
    set jsCode to read POSIX file "{js_path}" as «class utf8»
    set result to execute front window's active tab javascript jsCode
    return result
end tell
'''
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=15)
        
        # Clean up
        import os
        os.unlink(js_path)
        
        if r.returncode != 0:
            err = r.stderr.strip()
            if "turned off" in err or "AppleScript" in err or "12)" in err:
                return False, "JS_DISABLED"
            return False, err
        return True, r.stdout.strip()
    except Exception as e:
        return False, str(e)


def _click_at(x: int, y: int):
    """Helper to click at screen coordinates using Quartz."""
    try:
        import Quartz  # type: ignore[import-untyped]
        point = Quartz.CGPointMake(float(x), float(y))
        event1 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDown, point, Quartz.kCGMouseButtonLeft)
        event2 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseUp, point, Quartz.kCGMouseButtonLeft)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event1)
        time.sleep(0.05)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event2)
        return True
    except Exception:
        return False


# ── Click a UI button by name in the frontmost app ──────────────────────────

def click_button(button_name: str, app_name: str = "") -> str:
    """
    Click a button by its name/label in the frontmost app (or specified app).
    Works with ANY macOS app via Accessibility API.
    Supports: buttons, checkboxes, menu items, links, static text that looks like a button.
    """
    button_name_clean = button_name.strip().strip('"').strip("'")

    # If no app specified, get frontmost app
    if not app_name:
        ok, app_name = _run('tell application "System Events" to get name of first application process whose frontmost is true')
        if not ok or not app_name:
            app_name = "System Events"

    app_name = app_name.strip().strip('"')

    # Strategy 1: Direct button click by name (case-insensitive search)
    script1 = f'''
tell application "System Events"
    tell process "{app_name}"
        set frontmost to true
        delay 0.3
        -- Try clicking button directly in any window
        try
            repeat with w in windows
                try
                    click button "{button_name_clean}" of w
                    return "CLICKED_BUTTON"
                end try
                -- Try in groups/scroll areas inside the window
                try
                    set allButtons to every button of w
                    repeat with b in allButtons
                        if name of b contains "{button_name_clean}" then
                            click b
                            return "CLICKED_BUTTON"
                        end if
                    end repeat
                end try
            end repeat
        end try
        return "NOT_FOUND"
    end tell
end tell
'''
    ok1, out1 = _run(script1, timeout=15)
    if "CLICKED_BUTTON" in out1:
        return f"✅ Clicked '{button_name_clean}' button in {app_name}!"

    # Strategy 2: Deep recursive search through UI hierarchy
    script2 = f'''
tell application "System Events"
    tell process "{app_name}"
        set frontmost to true
        delay 0.3
        try
            -- Search in all windows, groups, scroll areas, etc.
            set allElements to entire contents of front window
            repeat with elem in allElements
                try
                    set elemName to name of elem
                    set elemRole to role of elem
                    if elemName contains "{button_name_clean}" then
                        if elemRole is in {{"AXButton", "AXLink", "AXMenuItem", "AXStaticText", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXImage"}} then
                            click elem
                            return "CLICKED_DEEP"
                        end if
                    end if
                end try
            end repeat
        end try
        return "NOT_FOUND_DEEP"
    end tell
end tell
'''
    ok2, out2 = _run(script2, timeout=20)
    if "CLICKED_DEEP" in out2:
        return f"✅ Clicked '{button_name_clean}' in {app_name}!"

    # Strategy 3: Try clicking by description/help text (some buttons don't have names)
    script3 = f'''
tell application "System Events"
    tell process "{app_name}"
        set frontmost to true
        delay 0.2
        try
            set allElements to entire contents of front window
            repeat with elem in allElements
                try
                    set elemDesc to description of elem
                    if elemDesc contains "{button_name_clean}" then
                        click elem
                        return "CLICKED_DESC"
                    end if
                end try
                try
                    set elemHelp to help of elem
                    if elemHelp contains "{button_name_clean}" then
                        click elem
                        return "CLICKED_HELP"
                    end if
                end try
            end repeat
        end try
        return "NOT_FOUND_DESC"
    end tell
end tell
'''
    ok3, out3 = _run(script3, timeout=20)
    if "CLICKED_" in out3:
        return f"✅ Clicked '{button_name_clean}' in {app_name}!"

    # Strategy 4: Try via menu bar
    menu_result = click_menu_item(button_name_clean, app_name)
    if "✅" in menu_result:
        return menu_result

    return f"❌ Could not find '{button_name_clean}' button in {app_name}. Try being more specific or check the app name."


def click_menu_item(menu_item: str, app_name: str = "") -> str:
    """Click a menu bar item in any app. E.g., 'Pause', 'Play', 'Skip'."""
    if not app_name:
        ok, app_name = _run('tell application "System Events" to get name of first application process whose frontmost is true')
        if not ok:
            app_name = "Finder"
    app_name = app_name.strip().strip('"')
    menu_item = menu_item.strip()

    # Search through all menus
    script = f'''
tell application "System Events"
    tell process "{app_name}"
        set frontmost to true
        delay 0.3
        try
            set menuBar to menu bar 1
            repeat with menuBarItem in menu bar items of menuBar
                try
                    set menuName to name of menuBarItem
                    tell menu 1 of menuBarItem
                        repeat with mi in menu items
                            try
                                if name of mi contains "{menu_item}" then
                                    click mi
                                    return "CLICKED_MENU:" & name of mi
                                end if
                            end try
                        end repeat
                    end tell
                end try
            end repeat
        end try
        return "NOT_FOUND"
    end tell
end tell
'''
    ok, out = _run(script, timeout=15)
    if "CLICKED_MENU:" in out:
        clicked_name = out.split("CLICKED_MENU:")[1]
        return f"✅ Clicked menu item '{clicked_name}' in {app_name}!"
    return f"❌ Menu item '{menu_item}' not found in {app_name}"


def press_key(key: str, modifiers: str = "") -> str:
    """
    Press a keyboard key with optional modifiers.
    key: 'return', 'escape', 'tab', 'space', 'delete', 'up', 'down', 'left', 'right',
         'f1'-'f12', or any letter/number
    modifiers: comma-separated: 'command', 'shift', 'option', 'control'
    """
    # Key code mapping for special keys
    key_codes = {
        "return": 36, "enter": 36,
        "escape": 53, "esc": 53,
        "tab": 48,
        "space": 49,
        "delete": 51, "backspace": 51,
        "forward_delete": 117,
        "up": 126, "down": 125, "left": 123, "right": 124,
        "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96,
        "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109,
        "f11": 103, "f12": 111,
        "home": 115, "end": 119,
        "page_up": 116, "page_down": 121,
        "play_pause": 16,  # Media key
    }

    key_lower = key.strip().lower()

    # Build modifier string for AppleScript
    mod_list = []
    if modifiers:
        for m in modifiers.split(","):
            m = m.strip().lower()
            if m in ("command", "cmd"):
                mod_list.append("command down")
            elif m in ("shift"):
                mod_list.append("shift down")
            elif m in ("option", "alt"):
                mod_list.append("option down")
            elif m in ("control", "ctrl"):
                mod_list.append("control down")

    mod_str = ""
    if mod_list:
        mod_str = " using {" + ", ".join(mod_list) + "}"

    if key_lower in key_codes:
        code = key_codes[key_lower]
        script = f'tell application "System Events" to key code {code}{mod_str}'
    elif len(key_lower) == 1:
        script = f'tell application "System Events" to keystroke "{key_lower}"{mod_str}'
    else:
        # Try as keystroke
        script = f'tell application "System Events" to keystroke "{key_lower}"{mod_str}'

    ok, _ = _run(script, timeout=10)
    display = f"{modifiers}+{key}" if modifiers else key
    return f"⌨️ Pressed: {display}" if ok else f"❌ Could not press {display}"


def press_media_key(action: str) -> str:
    """
    Press media keys: play/pause, next, previous, volume up/down, mute.
    Works system-wide — controls whatever media is playing (Apple Music, Spotify, YouTube in Chrome, etc.)
    """
    # Media key codes for macOS (NX_KEYTYPE values, need to use CGEvent)
    action_lower = action.strip().lower()

    media_map = {
        "play": "play pause", "pause": "play pause", "play_pause": "play pause",
        "playpause": "play pause", "toggle": "play pause",
        "next": "next", "skip": "next", "forward": "next", "next_track": "next",
        "previous": "previous", "prev": "previous", "back": "previous", "previous_track": "previous",
        "volume_up": "volume up", "louder": "volume up",
        "volume_down": "volume down", "softer": "volume down",
        "mute": "mute", "unmute": "mute",
    }

    media_action = media_map.get(action_lower)

    if not media_action:
        return f"❌ Unknown media action: {action}. Use: play, pause, next, previous, volume_up, volume_down, mute"

    # ── Strategy 1: Check if Chrome has YouTube open — use keyboard shortcuts ──
    ok_url, chrome_url = _run('tell application "Google Chrome" to return URL of active tab of front window', timeout=5)
    is_youtube = ok_url and "youtube.com" in chrome_url

    if is_youtube and media_action in ("play pause", "next", "previous"):
        _run('tell application "Google Chrome" to activate')
        time.sleep(0.3)
        if media_action == "play pause":
            # YouTube shortcut: 'k' = play/pause
            _run('tell application "System Events" to tell process "Google Chrome" to keystroke "k"')
            return "⏯️ Play/Pause toggled on YouTube!"
        elif media_action == "next":
            # YouTube shortcut: Shift+N = next video
            _run('tell application "System Events" to tell process "Google Chrome" to keystroke "N" using shift down')
            return "⏭️ Next video on YouTube!"
        elif media_action == "previous":
            # YouTube shortcut: Shift+P = previous video
            _run('tell application "System Events" to tell process "Google Chrome" to keystroke "P" using shift down')
            return "⏮️ Previous video on YouTube!"

    # ── Strategy 2: Try Quartz media keys (system-wide) ──
    try:
        import Quartz
        # NX_KEYTYPE values
        nxkeys = {
            "play pause": 16,
            "next": 17,
            "previous": 18,  # rewind
            "volume up": 0,
            "volume down": 1,
            "mute": 7,
        }
        nxkey = nxkeys.get(media_action, 16)

        # Simulate media key press using CGEvent
        # Key down
        event = Quartz.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            14,  # NSEventTypeSystemDefined
            (0, 0),
            0xa00,
            0,
            0,
            0,
            8,  # NX_SUBTYPE_AUX_CONTROL_BUTTONS
            (nxkey << 16) | (0xa << 8),
            -1
        )
        cg_event = event.CGEvent()
        Quartz.CGEventPost(0, cg_event)

        # Key up
        event_up = Quartz.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            14,
            (0, 0),
            0xb00,
            0,
            0,
            0,
            8,
            (nxkey << 16) | (0xb << 8),
            -1
        )
        cg_event_up = event_up.CGEvent()
        Quartz.CGEventPost(0, cg_event_up)

        action_labels = {
            "play pause": "⏯️ Play/Pause toggled",
            "next": "⏭️ Skipped to next track",
            "previous": "⏮️ Back to previous track",
            "volume up": "🔊 Volume up",
            "volume down": "🔉 Volume down",
            "mute": "🔇 Mute toggled",
        }
        return action_labels.get(media_action, f"✅ Media key: {media_action}")
    except Exception:
        pass

    # ── Strategy 3: Fallback — Apple Music AppleScript ──
    if media_action == "play pause":
        _run('tell application "Music" to playpause')
        return "⏯️ Play/Pause toggled"
    elif media_action == "next":
        _run('tell application "Music" to next track')
        return "⏭️ Next track"
    elif media_action == "previous":
        _run('tell application "Music" to previous track')
        return "⏮️ Previous track"

    return f"❌ Could not perform: {media_action}"


def click_at_position(x: int, y: int, click_type: str = "single") -> str:
    """Click at a specific screen position (x, y). click_type: 'single', 'double', 'right'."""
    try:
        import Quartz
        point = Quartz.CGPointMake(float(x), float(y))

        if click_type == "double":
            event1 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDown, point, Quartz.kCGMouseButtonLeft)
            Quartz.CGEventSetIntegerValueField(event1, Quartz.kCGMouseEventClickState, 2)
            event2 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseUp, point, Quartz.kCGMouseButtonLeft)
            Quartz.CGEventSetIntegerValueField(event2, Quartz.kCGMouseEventClickState, 2)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event1)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event2)
        elif click_type == "right":
            event1 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventRightMouseDown, point, Quartz.kCGMouseButtonRight)
            event2 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventRightMouseUp, point, Quartz.kCGMouseButtonRight)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event1)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event2)
        else:
            event1 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDown, point, Quartz.kCGMouseButtonLeft)
            event2 = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseUp, point, Quartz.kCGMouseButtonLeft)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event1)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event2)

        return f"✅ {click_type.capitalize()} clicked at ({x}, {y})"
    except ImportError:
        # Fallback with AppleScript + cliclick
        _sh(f"cliclick c:{x},{y}")
        return f"✅ Clicked at ({x}, {y})"
    except Exception as e:
        return f"❌ Click failed: {e}"


def get_frontmost_app() -> str:
    """Get the name of the frontmost application."""
    ok, name = _run('tell application "System Events" to get name of first application process whose frontmost is true')
    return f"🖥️ Frontmost app: {name}" if ok and name else "❌ Could not determine frontmost app"


def list_ui_elements(app_name: str = "") -> str:
    """List all visible buttons/controls in the frontmost app's window."""
    if not app_name:
        ok, app_name = _run('tell application "System Events" to get name of first application process whose frontmost is true')
        if not ok:
            return "❌ Could not determine frontmost app"
    app_name = app_name.strip().strip('"')

    script = f'''
tell application "System Events"
    tell process "{app_name}"
        set frontmost to true
        delay 0.3
        set resultList to {{}}
        try
            set allElements to entire contents of front window
            repeat with elem in allElements
                try
                    set elemName to name of elem
                    set elemRole to role of elem
                    if elemRole is in {{"AXButton", "AXLink", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuItem", "AXTab"}} then
                        if elemName is not "" and elemName is not missing value then
                            set end of resultList to elemRole & ": " & elemName
                        end if
                    end if
                end try
            end repeat
        end try
        if (count of resultList) > 0 then
            set AppleScript's text item delimiters to "|||"
            return resultList as text
        end if
        return "NONE"
    end tell
end tell
'''
    ok, out = _run(script, timeout=25)
    if ok and out and out != "NONE":
        elements = out.split("|||")
        lines = ["🖱️ *Clickable elements in " + app_name + ":*\n"]
        for elem in elements[:40]:
            elem = elem.strip()
            if "AXButton" in elem:
                lines.append(f"  🔘 Button: {elem.replace('AXButton: ', '')}")
            elif "AXLink" in elem:
                lines.append(f"  🔗 Link: {elem.replace('AXLink: ', '')}")
            elif "AXCheckBox" in elem:
                lines.append(f"  ☑️ Checkbox: {elem.replace('AXCheckBox: ', '')}")
            elif "AXTab" in elem:
                lines.append(f"  📑 Tab: {elem.replace('AXTab: ', '')}")
            else:
                lines.append(f"  • {elem}")
        return "\n".join(lines)
    return f"ℹ️ No clickable elements found in {app_name}'s front window (or Accessibility permission needed)."


def scroll(direction: str = "down", amount: int = 3) -> str:
    """Scroll the current window. direction: 'up' or 'down'. amount: 1-10."""
    amount = max(1, min(10, amount))
    scroll_val = amount if direction.lower() == "down" else -amount

    try:
        import Quartz
        # Create scroll event
        event = Quartz.CGEventCreateScrollWheelEvent(
            None,
            Quartz.kCGScrollEventUnitLine,
            1,
            -scroll_val  # Negative = scroll down in macOS
        )
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        return f"✅ Scrolled {direction} by {amount}"
    except ImportError:
        # Fallback with AppleScript
        key = "down arrow" if direction.lower() == "down" else "up arrow"
        for _ in range(amount):
            _run(f'tell application "System Events" to key code {125 if direction == "down" else 126}')
        return f"✅ Scrolled {direction} by {amount}"
    except Exception as e:
        return f"❌ Scroll failed: {e}"


def focus_app(app_name: str) -> str:
    """Bring an app to the front / focus it."""
    script = f'''
tell application "{app_name}"
    activate
end tell
'''
    ok, _ = _run(script, timeout=10)
    if ok:
        return f"✅ Focused: {app_name}"
    # Fallback
    _sh(f"open -a '{app_name}'")
    return f"✅ Opened/Focused: {app_name}"


def chrome_click_element(selector_text: str) -> str:
    """
    Click an element in Chrome by its visible text or aria-label.
    Strategy 1: Try Chrome JS (if user enabled it).
    Strategy 2: Use Accessibility API to find the element in Chrome's UI.
    Strategy 3: Use keyboard Tab navigation + text matching.
    """
    safe_text = selector_text.replace('"', '\\"').replace("'", "\\'")

    # Strategy 1: Try JS (may be disabled)
    js_code = f"""
    (function() {{
        var target = '{safe_text}'.toLowerCase();
        var elems = document.querySelectorAll('[aria-label]');
        for (var e of elems) {{
            if (e.getAttribute('aria-label').toLowerCase().includes(target)) {{
                e.click(); return 'CLICKED:' + e.getAttribute('aria-label');
            }}
        }}
        var buttons = document.querySelectorAll('button, a, [role="button"], input[type="button"], input[type="submit"]');
        for (var b of buttons) {{
            if (b.innerText && b.innerText.toLowerCase().includes(target)) {{
                b.click(); return 'CLICKED:' + b.innerText.substring(0, 50);
            }}
        }}
        var titled = document.querySelectorAll('[title]');
        for (var t of titled) {{
            if (t.getAttribute('title').toLowerCase().includes(target)) {{
                t.click(); return 'CLICKED:' + t.getAttribute('title');
            }}
        }}
        return 'NOT_FOUND';
    }})()
    """
    ok, out = _try_chrome_js(js_code)
    if ok and "CLICKED:" in str(out):
        return f"✅ Clicked '{selector_text}' in Chrome!"

    # Strategy 2: Accessibility API — search Chrome's UI tree
    script_ax = f'''
tell application "Google Chrome"
    activate
end tell
delay 0.3
tell application "System Events"
    tell process "Google Chrome"
        set frontmost to true
        try
            set allElements to entire contents of front window
            repeat with elem in allElements
                try
                    set elemName to name of elem
                    set elemRole to role of elem
                    if elemName is not missing value and elemName contains "{safe_text}" then
                        if elemRole is in {{"AXButton", "AXLink", "AXStaticText", "AXGroup", "AXImage", "AXCheckBox"}} then
                            perform action "AXPress" of elem
                            return "CLICKED_AX:" & elemName
                        end if
                    end if
                end try
                try
                    set elemDesc to description of elem
                    if elemDesc is not missing value and elemDesc contains "{safe_text}" then
                        perform action "AXPress" of elem
                        return "CLICKED_AX:" & elemDesc
                    end if
                end try
            end repeat
        end try
        return "NOT_FOUND"
    end tell
end tell
'''
    ok2, out2 = _run(script_ax, timeout=25)
    if "CLICKED_AX:" in out2:
        name = out2.split("CLICKED_AX:")[1]
        return f"✅ Clicked '{name}' in Chrome!"

    # Strategy 3: Use Cmd+F (Find) to locate text, then Escape and Tab to it
    # This is a last resort for web elements
    return f"❌ Could not find '{selector_text}' in Chrome. Try using the exact button text."


def chrome_pause_video() -> str:
    """
    Pause/play any video in Chrome (YouTube, etc.)
    Uses multiple strategies:
    1. JS direct control (most reliable — now enabled!)
    2. YouTube keyboard shortcut 'k'
    3. Space bar fallback
    """
    # First make sure Chrome is focused
    _run('tell application "Google Chrome" to activate')
    time.sleep(0.3)

    # Check if current tab is YouTube
    ok_url, url = _run('tell application "Google Chrome" to return URL of active tab of front window')

    # Strategy 1: JS — direct video element control (MOST RELIABLE)
    js_toggle = "(function() { var v = document.querySelector('video'); if (!v) return 'NO_VIDEO'; if (v.paused) { v.play(); return 'PLAYED'; } else { v.pause(); return 'PAUSED'; } })()"
    ok_js, out_js = _try_chrome_js_file(js_toggle)
    if ok_js:
        out_str = str(out_js)
        if "PAUSED" in out_str:
            return "⏸️ Video paused!"
        elif "PLAYED" in out_str:
            return "▶️ Video resumed!"
        elif "NO_VIDEO" in out_str:
            pass  # No video element, try keyboard

    # Strategy 2: YouTube keyboard shortcut 'k'
    if ok_url and "youtube.com" in url:
        script = '''
tell application "System Events"
    tell process "Google Chrome"
        set frontmost to true
        delay 0.2
        keystroke "k"
    end tell
end tell
'''
        ok, _ = _run(script, timeout=8)
        if ok:
            return "⏯️ Toggled play/pause on YouTube!"

    # Strategy 3: Space bar for non-YouTube
    script_space = '''
tell application "System Events"
    tell process "Google Chrome"
        set frontmost to true
        delay 0.2
        key code 49
    end tell
end tell
'''
    ok, _ = _run(script_space, timeout=8)
    if ok:
        return "⏯️ Toggled play/pause in Chrome!"

    return "⏯️ Sent play/pause to Chrome. Check if it worked!"


def chrome_skip_ad() -> str:
    """
    Skip YouTube ad using multiple strategies.
    1. JavaScript via file (avoids all escaping issues)
    2. Accessibility API
    3. Tab navigation
    """
    _run('tell application "Google Chrome" to activate')
    time.sleep(0.5)

    # Strategy 1: JS via file — MOST RELIABLE, no escaping issues
    js_skip = """(function() {
        var selectors = [
            '.ytp-skip-ad-button',
            '.ytp-ad-skip-button',
            '.ytp-ad-skip-button-modern',
            '.ytp-skip-ad-button__text',
            'button.ytp-ad-skip-button-modern',
            '.ytp-ad-skip-button-slot',
            '.ytp-ad-skip-button-container',
            '.videoAdUiSkipButton',
            '[class*=skip-button]',
            '[class*=skip_button]',
            '[class*=skipButton]'
        ];
        for (var i = 0; i < selectors.length; i++) {
            var btn = document.querySelector(selectors[i]);
            if (btn) {
                btn.click();
                return 'SKIPPED_JS:' + selectors[i];
            }
        }
        var allBtns = document.querySelectorAll('button, span, div, a');
        for (var j = 0; j < allBtns.length; j++) {
            var b = allBtns[j];
            var txt = (b.innerText || '').toLowerCase().trim();
            if (txt.indexOf('skip ad') >= 0 || txt === 'skip' || txt.indexOf('skip ads') >= 0) {
                b.click();
                return 'SKIPPED_TEXT:' + txt;
            }
        }
        var spans = document.querySelectorAll('span');
        for (var k = 0; k < spans.length; k++) {
            var s = spans[k];
            if ((s.innerText || '').toLowerCase().indexOf('skip') >= 0) {
                var p = s.parentElement;
                if (p) { p.click(); return 'SKIPPED_PARENT'; }
                s.click(); return 'SKIPPED_SPAN';
            }
        }
        var ad = document.querySelector('.ytp-ad-player-overlay, .ad-showing, .ytp-ad-module, .video-ads');
        if (ad) return 'AD_PRESENT_NO_SKIP';
        return 'NO_AD';
    })()"""
    ok_js, out_js = _try_chrome_js_file(js_skip)
    if ok_js:
        out_str = str(out_js)
        if "SKIPPED_" in out_str:
            return "⏭️ Ad skipped!"
        if "AD_PRESENT_NO_SKIP" in out_str:
            return "⏳ Ad is playing but skip button not available yet. Wait a few seconds and try again."
        if "NO_AD" in out_str:
            return "ℹ️ No ad is currently playing."

    # Also try the inline method as backup
    ok_js2, out_js2 = _try_chrome_js(js_skip)
    if ok_js2 and "SKIPPED_" in str(out_js2):
        return "⏭️ Ad skipped!"

    # Strategy 2: Accessibility API — find "Skip" in Chrome's AX tree
    script_ax = '''
tell application "System Events"
    tell process "Google Chrome"
        set frontmost to true
        delay 0.3
        try
            set allElements to entire contents of front window
            repeat with elem in allElements
                try
                    set elemName to name of elem
                    if elemName is not missing value then
                        if elemName contains "Skip" or elemName contains "skip" then
                            perform action "AXPress" of elem
                            return "SKIPPED:" & elemName
                        end if
                    end if
                end try
                try
                    set elemDesc to description of elem
                    if elemDesc is not missing value then
                        if elemDesc contains "Skip" or elemDesc contains "skip" then
                            perform action "AXPress" of elem
                            return "SKIPPED:" & elemDesc
                        end if
                    end if
                end try
            end repeat
        end try
        return "NOT_FOUND"
    end tell
end tell
'''
    ok1, out1 = _run(script_ax, timeout=20)
    if "SKIPPED:" in out1:
        return "⏭️ Ad skipped!"

    # Strategy 3: Use Tab key to navigate to Skip button + Enter
    script_tab = '''
tell application "System Events"
    tell process "Google Chrome"
        set frontmost to true
        delay 0.2
        repeat 8 times
            key code 48  -- Tab
            delay 0.15
        end repeat
        key code 36  -- Enter
    end tell
end tell
'''
    ok_tab, _ = _run(script_tab, timeout=10)
    if ok_tab:
        return "⏭️ Tried to skip ad via Tab navigation. Check if it worked."

    return "ℹ️ No skip button found. The ad may not be skippable yet, or there's no ad playing."


# ── Screen Reading / Vision ──────────────────────────────────────────────────

def get_chrome_page_info() -> str:
    """Get current Chrome page title, URL, and visible text content."""
    ok_url, url = _run('tell application "Google Chrome" to return URL of active tab of front window')
    ok_title, title = _run('tell application "Google Chrome" to return title of active tab of front window')

    info_parts = []
    if ok_title:
        info_parts.append(f"Page Title: {title}")
    if ok_url:
        info_parts.append(f"URL: {url}")

    # Get page content via JS
    js_content = "(function() { var body = document.body ? document.body.innerText : ''; return body.substring(0, 2000); })()"
    ok_js, content = _try_chrome_js_file(js_content)
    if ok_js and content:
        info_parts.append(f"Visible Content:\n{content[:1500]}")

    # For YouTube — get video list / recommendations
    if ok_url and "youtube.com" in url:
        js_yt = """(function() {
            var results = [];
            var titles = document.querySelectorAll('#video-title, h3 a, yt-formatted-string#video-title');
            for (var i = 0; i < Math.min(titles.length, 10); i++) {
                var t = titles[i];
                var text = (t.innerText || t.textContent || '').trim();
                if (text && text.length > 3) results.push((i+1) + '. ' + text);
            }
            if (results.length === 0) {
                var nowPlaying = document.querySelector('h1.ytd-video-primary-info-renderer, h1 yt-formatted-string');
                if (nowPlaying) return 'Now Playing: ' + nowPlaying.innerText;
            }
            return results.join('\\n') || 'No video titles found';
        })()"""
        ok_yt, yt_info = _try_chrome_js_file(js_yt)
        if ok_yt and yt_info:
            info_parts.append(f"YouTube Content:\n{yt_info}")

    return "\n".join(info_parts) if info_parts else "❌ Could not read Chrome page"


def screenshot_and_analyze(question: str = "What do you see on the screen?", api_key: str = "") -> str:
    """Take a screenshot and analyze it with Gemini Vision."""
    screenshot_path = TEMP_DIR / "vision_capture.png"
    screenshot_path.unlink(missing_ok=True)

    subprocess.run(["screencapture", "-x", str(screenshot_path)], capture_output=True)
    if not screenshot_path.is_file():
        return "❌ Could not take screenshot"

    try:
        from PIL import Image
        img = Image.open(screenshot_path)
        if img.width > 1280:
            ratio = 1280 / img.width
            img = img.resize((1280, int(img.height * ratio)), Image.Resampling.LANCZOS)
        compressed_path = TEMP_DIR / "vision_small.jpg"
        img.convert("RGB").save(compressed_path, "JPEG", quality=70)
        image_path = str(compressed_path)
    except Exception:
        image_path = str(screenshot_path)

    if not api_key:
        return "❌ API key needed for vision analysis"

    try:
        from google import genai
        from google.genai import types
        import base64

        client = genai.Client(api_key=api_key)
        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[{
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": "image/jpeg", "data": image_data}},
                    {"text": f"You are JARVIS, an AI assistant. Look at this Mac screenshot and answer: {question}\n\nBe specific — mention exact names, titles, buttons you see. If you see songs/videos, list them. Answer in Hinglish. Be concise."}
                ]
            }],
            config=types.GenerateContentConfig(temperature=0.3, max_output_tokens=500)
        )
        return response.text.strip()
    except Exception as e:
        return f"❌ Vision failed: {str(e)[:100]}"


def get_youtube_video_list() -> str:
    """Get list of video titles visible on current YouTube page."""
    js_code = """(function() {
        var results = [];
        var titles = document.querySelectorAll('#video-title');
        for (var i = 0; i < Math.min(titles.length, 15); i++) {
            var t = titles[i];
            var text = (t.innerText || t.textContent || '').trim();
            if (text && text.length > 3) results.push((i+1) + '. ' + text);
        }
        var nowPlaying = document.querySelector('h1.ytd-watch-metadata yt-formatted-string, h1 yt-formatted-string');
        if (nowPlaying) {
            var np = nowPlaying.innerText.trim();
            if (np) results.unshift('Now Playing: ' + np);
        }
        var recommended = document.querySelectorAll('ytd-compact-video-renderer #video-title');
        if (recommended.length > 0) {
            results.push('--- Up Next ---');
            for (var j = 0; j < Math.min(recommended.length, 8); j++) {
                var r = recommended[j];
                var rt = (r.innerText || r.textContent || '').trim();
                if (rt) results.push((j+1) + '. ' + rt);
            }
        }
        return results.join('\\n') || 'No videos found on this page';
    })()"""
    ok, out = _try_chrome_js_file(js_code)
    if ok and out:
        return f"🎬 YouTube Videos:\n{out}"
    return "❌ Could not read YouTube video list"


def play_youtube_video_by_index(index: int = 1) -> str:
    """Click on the Nth video on the current YouTube page (1-based)."""
    js_code = f"""(function() {{
        var titles = document.querySelectorAll('#video-title');
        var idx = {index - 1};
        if (idx >= 0 && idx < titles.length) {{
            var vid = titles[idx];
            vid.click();
            return 'CLICKED:' + (vid.innerText || '').substring(0, 80);
        }}
        return 'NOT_FOUND:' + titles.length + ' videos found';
    }})()"""
    ok, out = _try_chrome_js_file(js_code)
    if ok:
        if "CLICKED:" in str(out):
            name = str(out).split("CLICKED:")[1]
            return f"▶️ Playing: {name}"
        if "NOT_FOUND:" in str(out):
            return f"❌ Video #{index} not found. {out.split(':')[1]}"
    return f"❌ Could not click video #{index}"

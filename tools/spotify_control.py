"""
JARVIS 3.0 — Spotify Control Tool
Control Spotify via AppleScript on macOS.
Play, pause, skip, search, volume, current track.
"""

import subprocess


def _run(script: str) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=15)
        return r.stdout.strip() if r.returncode == 0 else r.stderr.strip()
    except Exception as e:
        return str(e)


def play_song(query: str) -> str:
    """Search and play a song on Spotify."""
    # Activate Spotify, search, and play
    script = f'''
tell application "Spotify"
    activate
end tell
delay 1
tell application "System Events"
    tell process "Spotify"
        keystroke "l" using {{command down}}
        delay 0.5
        keystroke "{query}"
        delay 1.5
        key code 36
        delay 1
        key code 36
    end tell
end tell
'''
    _run(script)
    return f"🎵 Searching and playing *{query}* on Spotify!"


def pause() -> str:
    """Pause Spotify playback."""
    return "⏸️ " + _run('tell application "Spotify" to pause')


def resume() -> str:
    """Resume Spotify playback."""
    return "▶️ " + _run('tell application "Spotify" to play')


def next_track() -> str:
    """Skip to next track."""
    _run('tell application "Spotify" to next track')
    return "⏭️ Skipped to next track on Spotify!"


def previous_track() -> str:
    """Go to previous track."""
    _run('tell application "Spotify" to previous track')
    return "⏮️ Previous track on Spotify!"


def get_now_playing() -> str:
    """Get currently playing track info."""
    script = '''
tell application "Spotify"
    if player state is playing then
        set trackName to name of current track
        set artistName to artist of current track
        set albumName to album of current track
        set trackDuration to duration of current track
        set pos to player position
        return trackName & "|" & artistName & "|" & albumName & "|" & (trackDuration as text) & "|" & (pos as text)
    else
        return "NOT_PLAYING"
    end if
end tell
'''
    result = _run(script)
    if result == "NOT_PLAYING" or not result:
        return "🎵 Spotify is not playing anything right now."
    parts = result.split("|")
    if len(parts) >= 3:
        name, artist, album = parts[0], parts[1], parts[2]
        return (
            f"🎵 *Now Playing on Spotify:*\n\n"
            f"🎶 {name}\n"
            f"🎤 {artist}\n"
            f"💿 {album}"
        )
    return f"🎵 Spotify: {result}"


def set_volume(level: int) -> str:
    """Set Spotify volume (0-100)."""
    level = max(0, min(100, level))
    _run(f'tell application "Spotify" to set sound volume to {level}')
    return f"🔊 Spotify volume set to {level}%"


def toggle_shuffle() -> str:
    """Toggle shuffle mode."""
    script = '''
tell application "Spotify"
    if shuffling then
        set shuffling to false
        return "off"
    else
        set shuffling to true
        return "on"
    end if
end tell
'''
    state = _run(script)
    return f"🔀 Shuffle turned *{state}*!"


def toggle_repeat() -> str:
    """Toggle repeat mode."""
    script = '''
tell application "Spotify"
    if repeating then
        set repeating to false
        return "off"
    else
        set repeating to true
        return "on"
    end if
end tell
'''
    state = _run(script)
    return f"🔁 Repeat turned *{state}*!"

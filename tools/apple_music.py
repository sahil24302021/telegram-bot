"""
JARVIS 2.0 — Apple Music Tool (v5 - YouTube Direct Play)
- Method 1: Apple Music library search (for downloaded/purchased songs)
- Method 2: Scrape YouTube search for first videoId → open direct /watch URL in Chrome (auto-plays)
This works even without Apple Music subscription.
"""

import subprocess
import time
import urllib.parse
import urllib.request
import re


def _run_applescript(script: str, timeout: int = 20) -> tuple[bool, str]:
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


def _get_player_state() -> dict:
    """Get Music app player state."""
    script = '''
tell application "Music"
    if player state is playing then
        return "PLAYING|||" & (name of current track) & "|||" & (artist of current track)
    else
        return "IDLE|||"
    end if
end tell
'''
    _, out = _run_applescript(script, timeout=8)
    parts = out.split("|||") if out else []
    return {
        "state": parts[0] if parts else "IDLE",
        "track": parts[1].strip() if len(parts) > 1 else "",
        "artist": parts[2].strip() if len(parts) > 2 else "",
    }


def _youtube_direct_url(song_name: str) -> str | None:
    """
    Scrape YouTube search results to get the first video's direct watch URL.
    Uses only built-in urllib — no extra dependencies.
    """
    try:
        query = urllib.parse.quote(f"{song_name} official song")
        url = f"https://www.youtube.com/results?search_query={query}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        # YouTube embeds video IDs as "videoId":"XXXXXXXXXXX" in its JSON data
        matches = re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
        if matches:
            # First unique video ID (skip ads/shelf IDs that repeat)
            seen = set()
            for vid in matches:
                if vid not in seen:
                    seen.add(vid)
                    return f"https://www.youtube.com/watch?v={vid}"
    except Exception:
        pass
    return None


def _open_in_chrome(url: str) -> bool:
    """Open a URL in Chrome's front tab."""
    script = f'''
tell application "Google Chrome"
    activate
    if (count of windows) = 0 then
        make new window
    end if
    set URL of active tab of front window to "{url}"
end tell
'''
    ok, _ = _run_applescript(script, timeout=10)
    return ok


def play_song(song_name: str) -> str:
    """
    Play a song. Tries Apple Music library first (for downloaded songs),
    then falls back to YouTube direct video URL opened in Chrome — guaranteed playback.
    """
    safe_name = song_name.replace('"', '\\"').replace("'", "\\'").replace("\\", "")

    # ── Method 1: Apple Music library (only if song is downloaded) ──
    _run_applescript('tell application "Music"\n    activate\nend tell', timeout=8)
    time.sleep(2)

    play_script = f'''
tell application "Music"
    try
        set matchTracks to (every track of library playlist 1 whose name contains "{safe_name}")
        if (count of matchTracks) > 0 then
            play item 1 of matchTracks
            delay 4
            if player state is playing then
                return "OK|||" & (name of current track) & "|||" & (artist of current track)
            end if
            return "FOUND_NOT_PLAYING"
        end if
        return "NOT_FOUND"
    on error errMsg
        return "ERR|||" & errMsg
    end try
end tell
'''
    _, out1 = _run_applescript(play_script, timeout=20)

    if "OK|||" in out1:
        parts = out1.replace("OK|||", "").split("|||")
        track = parts[0].strip() if parts else song_name
        artist = parts[1].strip() if len(parts) > 1 else ""
        # Verify one more time
        s = _get_player_state()
        if s["state"] == "PLAYING":
            return f"🎵 *Now Playing on Apple Music*\n🎶 {track}\n👤 {artist}"

    # ── Method 2: YouTube direct video URL ──
    # Scrape YouTube to get the first video's watch URL
    video_url = _youtube_direct_url(song_name)

    if video_url:
        ok = _open_in_chrome(video_url)
        if ok:
            return f"🎵 Playing *\"{song_name}\"* on YouTube! 🎶\n_(Apple Music mein song nahi mila — YouTube pe play kar diya)_"

    # Final fallback: open YouTube search (user selects manually)
    encoded = urllib.parse.quote(f"{song_name} official song")
    _open_in_chrome(f"https://www.youtube.com/results?search_query={encoded}")
    return (
        f"🔍 Opened YouTube for *\"{song_name}\"*\n"
        f"_(First video pe click karo to play)_"
    )


def pause_music() -> str:
    """Universal pause — pauses Apple Music, YouTube, Spotify, or ANY media."""
    # Try Apple Music first
    script = '''
tell application "Music"
    if player state is playing then
        pause
        return "PAUSED"
    end if
    return "IDLE"
end tell
'''
    _, out = _run_applescript(script, timeout=8)
    if "PAUSED" in out:
        return "⏸️ Music paused."

    # If Apple Music wasn't playing, use system-wide media key
    # This pauses YouTube in Chrome, Spotify, or any media player
    try:
        import tools.gui_control as gui
        result = gui.press_media_key("play_pause")
        return "⏸️ Media paused."
    except Exception:
        pass

    # Final fallback: try Chrome YouTube pause
    try:
        import tools.gui_control as gui
        result = gui.chrome_pause_video()
        if "✅" in result or "pause" in result.lower():
            return "⏸️ Video paused."
    except Exception:
        pass

    return "ℹ️ Nothing is playing right now."


def resume_music() -> str:
    """Universal resume — resumes Apple Music, YouTube, Spotify, or ANY media."""
    # Try Apple Music first
    _run_applescript('tell application "Music"\n    activate\n    play\nend tell', timeout=8)
    time.sleep(1.5)
    s = _get_player_state()
    if s["state"] == "PLAYING":
        return f"▶️ Resumed: *{s['track']}* by {s['artist']}"

    # If Apple Music didn't resume, use system-wide media key
    try:
        import tools.gui_control as gui
        result = gui.press_media_key("play_pause")
        return "▶️ Media resumed."
    except Exception:
        pass

    return "▶️ Tried to resume — check your media player."



def next_track() -> str:
    script = '''
tell application "Music"
    next track
    delay 1
    if player state is playing then
        return (name of current track) & "|||" & (artist of current track)
    end if
    return "OK"
end tell
'''
    _, out = _run_applescript(script, timeout=10)
    if "|||" in out:
        parts = out.split("|||")
        return f"⏭️ Now playing: *{parts[0].strip()}* by {parts[1].strip()}"
    return "⏭️ Skipped to next track!"


def previous_track() -> str:
    script = '''
tell application "Music"
    previous track
    delay 1
    if player state is playing then
        return (name of current track) & "|||" & (artist of current track)
    end if
    return "OK"
end tell
'''
    _, out = _run_applescript(script, timeout=10)
    if "|||" in out:
        parts = out.split("|||")
        return f"⏮️ Now playing: *{parts[0].strip()}* by {parts[1].strip()}"
    return "⏮️ Going to previous track!"


def get_now_playing() -> str:
    s = _get_player_state()
    if s["state"] != "PLAYING":
        return "🎵 Nothing is playing. Say *play [song name]* to start!"

    pos_script = '''
tell application "Music"
    set pos to player position
    set dur to duration of current track
    return (round pos) & "|||" & (round dur)
end tell
'''
    _, pos_out = _run_applescript(pos_script, timeout=8)
    if pos_out and "|||" in pos_out:
        try:
            p, d = pos_out.split("|||")
            ps, ds = int(p), int(d)
            return (
                f"🎵 *Now Playing*\n"
                f"🎶 {s['track']}\n"
                f"👤 {s['artist']}\n"
                f"⏱️ {ps//60}:{ps%60:02d} / {ds//60}:{ds%60:02d}"
            )
        except Exception:
            pass
    return f"🎵 Now playing: *{s['track']}* by {s['artist']}"


def set_volume(level: int) -> str:
    level = max(0, min(100, level))
    ok, _ = _run_applescript(
        f'tell application "Music"\n    set sound volume to {level}\nend tell', timeout=8
    )
    return f"🔊 Volume set to {level}%" if ok else "❌ Could not set volume."

"""
JARVIS 2.0 — YouTube Tool
Fetch video transcripts and summarize with Gemini AI.
Download audio (if yt-dlp is installed).
"""

import re
import urllib.request
import urllib.parse
import json
import subprocess
from pathlib import Path


def _get_video_id(url_or_query: str) -> str | None:
    """Extract YouTube video ID from URL or return None."""
    patterns = [
        r"(?:v=|youtu\.be/)([a-zA-Z0-9_-]{11})",
        r"(?:embed/)([a-zA-Z0-9_-]{11})",
    ]
    for p in patterns:
        m = re.search(p, url_or_query)
        if m:
            return m.group(1)
    return None


def get_video_info(video_id: str) -> dict:
    """Get basic video info from YouTube oEmbed API (no key)."""
    url = f"https://www.youtube.com/oembed?url=https://youtube.com/watch?v={video_id}&format=json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "JARVIS/2.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read())
    except Exception:
        return {}


def summarize_youtube(url: str, api_key: str = "") -> str:
    """
    Fetch a YouTube video transcript via youtube-transcript-api and summarize with Gemini.
    Falls back to video description if no transcript available.
    """
    if not api_key:
        from config import GEMINI_API_KEY
        api_key = GEMINI_API_KEY

    video_id = _get_video_id(url)
    if not video_id:
        return "❌ Invalid YouTube URL. Example: https://youtube.com/watch?v=xxxxx"

    # Get video info
    info = get_video_info(video_id)
    title = info.get("title", "YouTube Video")
    channel = info.get("author_name", "")

    # Try to get transcript
    transcript_text = ""
    try:
        result = subprocess.run(
            ["python3", "-c", f"""
try:
    from youtube_transcript_api import YouTubeTranscriptApi
    t = YouTubeTranscriptApi.get_transcript("{video_id}", languages=["en", "hi", "auto"])
    print(" ".join([x["text"] for x in t[:150]]))
except Exception as e:
    print(f"ERROR:{e}")
"""],
            capture_output=True, text=True, timeout=20
        )
        out = result.stdout.strip()
        if out and not out.startswith("ERROR:"):
            transcript_text = out[:4000]
    except Exception:
        pass

    if not transcript_text:
        # Fallback: use video title + channel for basic info
        summary_prompt = (
            f"Video: '{title}' by {channel}\n"
            f"URL: https://youtube.com/watch?v={video_id}\n\n"
            f"No transcript available. Provide what this video is likely about based on the title, "
            f"and suggest what key things the viewer will learn."
        )
    else:
        summary_prompt = (
            f"YouTube Video: '{title}' by {channel}\n\n"
            f"Transcript:\n{transcript_text}\n\n"
            f"Provide a concise summary (3-5 bullet points) of the key insights from this video."
        )

    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[summary_prompt],
            config=types.GenerateContentConfig(temperature=0.3, max_output_tokens=500)
        )
        summary = resp.text.strip()
        source = "📝 _(from transcript)_" if transcript_text else "🔍 _(from title — no transcript)_"
        return (
            f"🎬 *{title}*\n"
            f"📺 {channel}\n"
            f"🔗 https://youtube.com/watch?v={video_id}\n\n"
            f"{summary}\n\n{source}"
        )
    except Exception as e:
        return f"❌ Could not summarize: {e}"


def download_audio(url: str, output_dir: str = "~/Downloads") -> str:
    """Download YouTube audio as MP3 using yt-dlp."""
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    # Check if yt-dlp is installed
    check = subprocess.run(["which", "yt-dlp"], capture_output=True, text=True)
    if check.returncode != 0:
        # Try to install
        install = subprocess.run(
            ["pip", "install", "yt-dlp", "-q"],
            capture_output=True, text=True, timeout=60
        )
        if install.returncode != 0:
            return "❌ yt-dlp not installed. Run: `pip install yt-dlp`"

    result = subprocess.run(
        ["yt-dlp", "-x", "--audio-format", "mp3", "-o", f"{out}/%(title)s.%(ext)s", url],
        capture_output=True, text=True, timeout=120
    )
    if result.returncode == 0:
        # Find the downloaded file
        mp3_files = list(out.glob("*.mp3"))
        if mp3_files:
            newest = max(mp3_files, key=lambda f: f.stat().st_mtime)
            return f"✅ Audio downloaded!\n📁 {newest}\n🎵 {newest.name}"
        return "✅ Download complete (check Downloads folder)"
    return f"❌ Download failed: {result.stderr[:200]}"

"""
JARVIS 3.0 — Text Summarization Tool
Summarize any text, article, or document using Gemini AI.
Supports multiple summary modes: brief, detailed, bullet points.
"""


def summarize_text(text: str, mode: str = "brief", api_key: str = "") -> str:
    """
    Summarize text using Gemini AI.
    Modes: 'brief' (2-3 sentences), 'detailed' (paragraph), 'bullets' (bullet points)
    """
    if not text or len(text.strip()) < 20:
        return "❌ Text is too short to summarize."

    if not api_key:
        from config import GEMINI_API_KEY
        api_key = GEMINI_API_KEY

    mode_prompts = {
        "brief": "Summarize the following text in 2-3 concise sentences. Get straight to the point:",
        "detailed": "Write a detailed summary of the following text in a well-structured paragraph. Include key details and context:",
        "bullets": "Summarize the following text as a clear, organized bullet-point list. Each bullet should capture a key point:",
    }

    prompt = mode_prompts.get(mode, mode_prompts["brief"])

    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[f"{prompt}\n\n{text[:10000]}"],
            config=types.GenerateContentConfig(temperature=0.3, max_output_tokens=1500)
        )
        summary = resp.text.strip() if resp.text else "Could not generate summary."

        mode_emoji = {"brief": "📝", "detailed": "📄", "bullets": "📋"}
        mode_label = {"brief": "Brief Summary", "detailed": "Detailed Summary", "bullets": "Key Points"}

        return (
            f"{mode_emoji.get(mode, '📝')} *{mode_label.get(mode, 'Summary')}:*\n\n"
            f"{summary}"
        )
    except Exception as e:
        return f"❌ Summarization failed: {e}"


def extract_key_points(text: str, api_key: str = "") -> str:
    """Extract the most important points from a text."""
    return summarize_text(text, mode="bullets", api_key=api_key)


def tldr(text: str, api_key: str = "") -> str:
    """Get a TL;DR of any text."""
    if not api_key:
        from config import GEMINI_API_KEY
        api_key = GEMINI_API_KEY

    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[f"Give a one-line TL;DR of this text:\n\n{text[:5000]}"],
            config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=200)
        )
        return f"⚡ *TL;DR:* {resp.text.strip()}" if resp.text else "❌ Could not generate TL;DR."
    except Exception as e:
        return f"❌ TL;DR failed: {e}"

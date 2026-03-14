"""
JARVIS 3.0 — Webpage Reader Tool
Extract and summarize content from any URL.
Uses requests + BeautifulSoup for extraction, Gemini for summarization.
"""

import urllib.request
import re


def _fetch_html(url: str, timeout: int = 15) -> str:
    """Fetch raw HTML from a URL."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _html_to_text(html: str) -> str:
    """Convert HTML to clean readable text."""
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        # Remove scripts, styles, nav, footer
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "iframe", "noscript"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
    except ImportError:
        # Fallback: regex-based cleaning
        text = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()

    # Clean excessive whitespace
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    return "\n".join(lines)


def read_url(url: str) -> str:
    """Read and extract text content from any URL."""
    try:
        if not url.startswith("http"):
            url = "https://" + url
        html = _fetch_html(url)
        text = _html_to_text(html)
        # Truncate for Telegram (max ~3500 chars)
        if len(text) > 3500:
            text = text[:3500] + "\n\n... _(truncated — content too long)_"
        return f"📄 *Content from:* {url[:60]}\n\n{text}"
    except Exception as e:
        return f"❌ Could not read URL: {e}"


def summarize_url(url: str, api_key: str = "") -> str:
    """Read a URL and provide an AI-powered summary."""
    try:
        if not url.startswith("http"):
            url = "https://" + url
        html = _fetch_html(url)
        text = _html_to_text(html)

        if not text or len(text) < 50:
            return "❌ Could not extract enough content from this page."

        # Truncate for API input
        content = text[:8000]

        if not api_key:
            from config import GEMINI_API_KEY
            api_key = GEMINI_API_KEY

        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[f"Summarize this webpage content in a clear, structured way with bullet points. Include key takeaways:\n\n{content}"],
            config=types.GenerateContentConfig(temperature=0.3, max_output_tokens=1500)
        )
        summary = resp.text.strip() if resp.text else "Could not generate summary."
        return f"📝 *Summary of:* {url[:60]}\n\n{summary}"
    except Exception as e:
        return f"❌ Summarization failed: {e}"

"""
JARVIS 2.0 — Quick Utilities Tool
translate, currency conversion, QR code, password gen, URL shortener, math, word count
"""

import re
import math
import random
import string
import urllib.request
import urllib.parse
import json


# ── Translation (via Gemini AI) ───────────────────────────────────────────

def translate(text: str, target_lang: str, api_key: str = "") -> str:
    """Translate text to any language using Gemini."""
    if not api_key:
        from config import GEMINI_API_KEY
        api_key = GEMINI_API_KEY
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[f"Translate the following text to {target_lang}. Return ONLY the translation, no explanation:\n\n{text}"],
            config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=1000)
        )
        return f"🌍 *{target_lang} Translation:*\n\n{resp.text.strip()}"
    except Exception as e:
        return f"❌ Translation failed: {e}"


# ── Currency Conversion ───────────────────────────────────────────────────

def convert_currency(amount: float, from_curr: str, to_curr: str) -> str:
    """Live currency conversion using ExchangeRate-API (free tier)."""
    from_curr = from_curr.upper().strip()
    to_curr = to_curr.upper().strip()
    try:
        url = f"https://open.er-api.com/v6/latest/{from_curr}"
        req = urllib.request.Request(url, headers={"User-Agent": "JARVIS/2.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read())
        if data.get("result") != "success":
            return f"❌ Could not get rates for {from_curr}"
        rate = data["rates"].get(to_curr)
        if not rate:
            return f"❌ Currency {to_curr} not found"
        converted = amount * rate
        return (
            f"💱 Currency Conversion:\n"
            f"*{amount:,.2f} {from_curr}* = *{converted:,.2f} {to_curr}*\n"
            f"📊 Rate: 1 {from_curr} = {rate:.4f} {to_curr}"
        )
    except Exception as e:
        return f"❌ Conversion failed: {e}"


# ── QR Code Generation ────────────────────────────────────────────────────

def generate_qr(text: str, output_path: str = "/tmp/jarvis_qr.png") -> tuple[bool, str]:
    """Generate a QR code image. Returns (success, path)."""
    try:
        import subprocess
        # Use qrencode CLI (common on Mac) or python-qrcode
        result = subprocess.run(
            ["python3", "-c", f"""
import sys
try:
    import qrcode
    img = qrcode.make({repr(text)})
    img.save({repr(output_path)})
    print("OK")
except ImportError:
    sys.exit(1)
"""],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0 and "OK" in result.stdout:
            return True, output_path
        # Fallback: use online API
        encoded = urllib.parse.quote(text)
        qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={encoded}"
        req = urllib.request.Request(qr_url, headers={"User-Agent": "JARVIS/2.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            with open(output_path, "wb") as f:
                f.write(r.read())
        return True, output_path
    except Exception as e:
        return False, str(e)


# ── Password Generator ────────────────────────────────────────────────────

def generate_password(length: int = 16, include_symbols: bool = True) -> str:
    """Generate a cryptographically secure random password."""
    chars = string.ascii_letters + string.digits
    if include_symbols:
        chars += "!@#$%^&*()_+-=[]{}|;:,.<>?"
    import secrets
    password = "".join(secrets.choice(chars) for _ in range(length))
    strength = "🟢 Strong" if length >= 12 and include_symbols else "🟡 Medium" if length >= 8 else "🔴 Weak"
    return (
        f"🔑 *Generated Password:*\n"
        f"`{password}`\n\n"
        f"📊 Length: {length} | Strength: {strength}\n"
        f"_(Tap to copy)_"
    )


# ── URL Shortener ─────────────────────────────────────────────────────────

def shorten_url(url: str) -> str:
    """Shorten a URL using TinyURL (free, no key)."""
    try:
        api_url = f"https://tinyurl.com/api-create.php?url={urllib.parse.quote(url)}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "JARVIS/2.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            short = r.read().decode().strip()
        if short.startswith("http"):
            return f"🔗 Short URL:\n{short}\n\n_(Original: {url[:60]}...)_"
        return f"❌ Could not shorten URL"
    except Exception as e:
        return f"❌ URL shortener failed: {e}"


# ── Calculator ────────────────────────────────────────────────────────────

def calculate(expression: str) -> str:
    """Safely evaluate a math expression."""
    # Remove dangerous patterns
    dangerous = ["import", "exec", "eval", "open", "os", "sys", "__"]
    for d in dangerous:
        if d in expression.lower():
            return "❌ Invalid expression"
    try:
        safe_names = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
        safe_names.update({"abs": abs, "round": round, "min": min, "max": max, "sum": sum})
        result = eval(expression, {"__builtins__": {}}, safe_names)
        return f"🧮 `{expression}` = *{result}*"
    except Exception as e:
        return f"❌ Invalid expression: {e}"


# ── Word Counter ──────────────────────────────────────────────────────────

def word_count(text: str) -> str:
    """Count words, characters, sentences, and estimated reading time."""
    words = len(text.split())
    chars = len(text)
    chars_no_space = len(text.replace(" ", ""))
    sentences = len(re.split(r"[.!?]+", text.strip()))
    reading_time = max(1, round(words / 200))
    return (
        f"📊 *Text Analysis:*\n"
        f"📝 Words: {words:,}\n"
        f"🔤 Characters: {chars:,} ({chars_no_space:,} without spaces)\n"
        f"📌 Sentences: {sentences}\n"
        f"⏱️ Reading time: ~{reading_time} min"
    )


# ── Network Speed Test ────────────────────────────────────────────────────

def network_speed() -> str:
    """Quick network latency check (ping to Google)."""
    import subprocess, time
    try:
        start = time.time()
        req = urllib.request.Request("https://www.google.com", headers={"User-Agent": "JARVIS"})
        urllib.request.urlopen(req, timeout=10)
        latency = round((time.time() - start) * 1000)
        quality = "🟢 Excellent" if latency < 100 else "🟡 Good" if latency < 300 else "🔴 Slow"
        return f"🌐 Network Status: {quality}\n📡 Latency: {latency}ms"
    except Exception:
        return "❌ No internet connection"

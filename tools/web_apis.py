"""
JARVIS 2.0 — Web APIs Tool
Free APIs: Weather, Crypto, Stock, News
No API key required for most endpoints.
"""

import urllib.request
import urllib.parse
import json
import re


def _get(url: str, timeout: int = 8) -> dict | list | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "JARVIS/2.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def _get_text(url: str, timeout: int = 8) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "JARVIS/2.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception:
        return None


# ── Weather ──────────────────────────────────────────────────────────────────

def get_weather(city: str = "Mumbai") -> str:
    """
    Get current weather using wttr.in (no API key needed).
    """
    encoded = urllib.parse.quote(city)
    url = f"https://wttr.in/{encoded}?format=4"
    text = _get_text(url)
    if text and text.strip():
        return f"🌤️ Weather in {city}:\n{text.strip()}"

    # Fallback: OpenMeteo (open API, lat/lon based)
    # Get lat/lon for city using geocoding
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={encoded}&count=1"
    geo = _get(geo_url)
    if not geo or not geo.get("results"):
        return f"❌ Could not find weather for {city}"
    loc = geo["results"][0]
    lat, lon = loc.get("latitude"), loc.get("longitude")
    weather_url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&current_weather=true&hourly=temperature_2m,precipitation,windspeed_10m"
    )
    data = _get(weather_url)
    if not data:
        return f"❌ Weather data unavailable for {city}"
    cw = data.get("current_weather", {})
    temp = cw.get("temperature", "?")
    wind = cw.get("windspeed", "?")
    code = cw.get("weathercode", 0)
    codes = {0:"☀️ Clear", 1:"🌤 Mainly clear", 2:"⛅ Partly cloudy", 3:"☁️ Overcast",
             45:"🌫 Foggy", 61:"🌧 Rainy", 71:"🌨 Snowy", 95:"⛈ Thunderstorm"}
    condition = codes.get(code, f"Code {code}")
    return f"🌤️ Weather in {city}:\n{condition}\n🌡️ {temp}°C  💨 {wind} km/h"


# ── Crypto ────────────────────────────────────────────────────────────────────

def get_crypto_price(coin: str = "bitcoin") -> str:
    """Get live crypto price from CoinGecko (free, no key)."""
    coin_id = coin.lower().replace(" ", "-")
    url = f"https://api.coingecko.com/api/v3/simple/price?ids={coin_id}&vs_currencies=usd,inr"
    data = _get(url)
    if not data or coin_id not in data:
        return f"❌ Crypto not found: {coin}. Try 'bitcoin', 'ethereum', 'solana', etc."
    prices = data[coin_id]
    usd = prices.get("usd", "?")
    inr = prices.get("inr", "?")
    return f"💰 {coin.title()} Price:\n🇺🇸 ${usd:,.2f}\n🇮🇳 ₹{inr:,.0f}"


# ── Stock ─────────────────────────────────────────────────────────────────────

def get_stock_price(symbol: str) -> str:
    """Get stock price using Yahoo Finance (no key needed)."""
    sym = symbol.upper().replace(" ", "")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=1d"
    data = _get(url)
    if not data:
        return f"❌ Could not get stock data for {symbol}"
    try:
        meta = data["chart"]["result"][0]["meta"]
        price = meta.get("regularMarketPrice", "?")
        prev_close = meta.get("previousClose", 0)
        currency = meta.get("currency", "USD")
        change = price - prev_close if isinstance(price, (int, float)) and prev_close else 0
        pct = (change / prev_close * 100) if prev_close else 0
        arrow = "📈" if change >= 0 else "📉"
        return (
            f"{arrow} {sym}:\n"
            f"💵 {price} {currency}\n"
            f"{'▲' if change>=0 else '▼'} {abs(change):.2f} ({pct:+.2f}%)"
        )
    except Exception:
        return f"❌ Could not parse stock data for {symbol}"


# ── News ──────────────────────────────────────────────────────────────────────

def get_news(topic: str = "India technology") -> str:
    """Get latest news headlines using Google News RSS (no API key)."""
    encoded = urllib.parse.quote(topic)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en"
    xml = _get_text(url, timeout=10)
    if not xml:
        return f"❌ Could not fetch news for: {topic}"

    # Parse RSS items
    titles = re.findall(r"<title><!\[CDATA\[(.*?)\]\]></title>", xml)
    sources = re.findall(r"<source.*?>(.*?)</source>", xml)
    # Remove the feed title (first title is the feed name)
    if titles:
        titles = titles[1:11]  # Get up to 10 headlines
    if not titles:
        # Fallback: just grab <title> tags
        all_titles = re.findall(r"<title>(.*?)</title>", xml)
        titles = all_titles[1:11]

    if not titles:
        return f"❌ No news found for: {topic}"

    result = f"📰 Latest news — {topic}:\n\n"
    for i, t in enumerate(titles, 1):
        clean = re.sub(r"<.*?>", "", t).strip()
        src = sources[i-1] if i-1 < len(sources) else ""
        result += f"{i}. {clean}"
        if src:
            result += f" — {src}"
        result += "\n"
    return result.strip()


# ── Product Search ────────────────────────────────────────────────────────────

def search_product(query: str, site: str = "flipkart") -> str:
    """
    Search for products on Flipkart or Amazon India and return top results.
    Opens the search results page in Chrome.
    """
    import subprocess
    q = urllib.parse.quote(query)
    if site.lower() == "amazon":
        url = f"https://www.amazon.in/s?k={q}"
        name = "Amazon India"
    else:
        url = f"https://www.flipkart.com/search?q={q}"
        name = "Flipkart"

    # Open in Chrome
    script = f'''
tell application "Google Chrome"
    activate
    if (count of windows) = 0 then make new window
    set URL of active tab of front window to "{url}"
end tell
'''
    subprocess.run(["osascript", "-e", script], capture_output=True)
    return (
        f"🛒 Searching for '{query}' on {name}...\n"
        f"📱 Chrome opened with search results.\n"
        f"🔗 {url}"
    )

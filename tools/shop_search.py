"""
JARVIS 2.0 — Smart Shop Search
Multi-strategy product search:
1. Try DuckDuckGo Shopping (no auth, very reliable)
2. Try Flipkart via Playwright with stealth headers
3. Fallback: Open Chrome with search URL

Returns: [{"name", "price", "rating", "reviews", "img", "url", "site"}]
"""

import asyncio
import sys
import re
import json
import urllib.parse
import urllib.request
from pathlib import Path


# ── Strategy 1: DuckDuckGo Product Search ───────────────────────────────────

def _ddg_search(query: str, max_price: int, limit: int = 4) -> list[dict]:
    """Search via DuckDuckGo Instant Answer (shopping)."""
    try:
        q = urllib.parse.quote(f"{query} buy online india under {max_price}")
        url = f"https://api.duckduckgo.com/?q={q}&format=json&ia=shopping&no_redirect=1"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 JARVIS/2.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read())
        results = []
        for item in data.get("Results", []):
            results.append({
                "name": item.get("Text", "Product"),
                "price": max_price,
                "rating": 4.0,
                "reviews": "",
                "img": item.get("Icon", {}).get("URL", ""),
                "url": item.get("FirstURL", ""),
                "site": "DuckDuckGo",
            })
        return results[:limit]
    except Exception:
        return []


# ── Strategy 2: Flipkart via Playwright (stealth) ───────────────────────────

async def _flipkart_playwright(query: str, max_price: int, limit: int = 4) -> list[dict]:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return []

    encoded = urllib.parse.quote(query)
    url = (
        f"https://www.flipkart.com/search?q={encoded}"
        f"&sort=rating_desc"
    )

    products = []
    async with async_playwright() as p:
        # Use non-headless to avoid detection
        browser = await p.chromium.launch(headless=False, args=["--window-position=3000,0"])
        page = await browser.new_page()
        try:
            # Stealth: set realistic headers
            await page.set_extra_http_headers({
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/121.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8",
                "Accept-Encoding": "gzip, deflate, br",
                "DNT": "1",
                "Connection": "keep-alive",
            })
            await page.goto(url, timeout=30000, wait_until="domcontentloaded")
            await asyncio.sleep(4)

            # Check what URL we ended up on
            current_url = page.url
            if "login" in current_url or "captcha" in current_url.lower():
                await browser.close()
                return []

            # Get page title to check if content loaded
            title = await page.title()

            # Extract products using JavaScript evaluation
            raw = await page.evaluate(
                r"""(maxP) => {
                    const results = [];
                    // Try all known Flipkart card structures
                    const allLinks = document.querySelectorAll('a[href*="/p/"]');
                    const seen = new Set();

                    for (let link of allLinks) {
                        const href = link.href;
                        if (seen.has(href)) continue;
                        seen.add(href);

                        const card = link.closest('div[class]') || link.parentElement;
                        if (!card) continue;

                        // Get the largest text as product name
                        let name = link.title || link.getAttribute('aria-label') || '';
                        if (!name) {
                            const textEls = card.querySelectorAll('div, span, a');
                            for (let el of textEls) {
                                const t = el.innerText?.trim();
                                if (t && t.length > 10 && t.length < 200 && !t.includes('₹')) {
                                    name = t; break;
                                }
                            }
                        }
                        if (!name || name.length < 5) continue;

                        // Get price
                        let price = 0;
                        const allText = card.innerText || '';
                        const priceMatch = allText.match(/₹[\s]?([\d,]+)/);
                        if (priceMatch) {
                            price = parseInt(priceMatch[1].replace(/,/g, ''));
                        }
                        if (!price || price > maxP + 200) continue;  // Allow slight tolerance

                        // Get rating — Flipkart shows e.g. "4.3" in a specific span
                        let rating = 0;
                        const ratingEls = card.querySelectorAll('div, span');
                        for (let el of ratingEls) {
                            const t = (el.innerText || '').trim();
                            if (/^[3-5]\.[0-9]$/.test(t)) { rating = parseFloat(t); break; }
                        }
                        // Fallback: regex scan of text
                        if (!rating) {
                            const m = allText.match(/\b([3-5]\.[0-9])\b/);
                            if (m) rating = parseFloat(m[1]);
                        }

                        // Get image
                        const img = card.querySelector('img')?.src || '';

                        results.push({ name: name.substring(0, 120), price, rating, img, url: href });
                    }
                    return results;
                }""",

                max_price
            )

            # Filter and sort
            products = [p for p in raw if p.get("url") and p.get("price")]
            products.sort(key=lambda x: x.get("rating", 0), reverse=True)

        except Exception as e:
            print(f"Flipkart error: {e}", file=sys.stderr)
        finally:
            await browser.close()

    return products[:limit]


# ── Strategy 3: Google Shopping via HTTP ─────────────────────────────────────

def _google_shopping(query: str, max_price: int, limit: int = 4) -> list[dict]:
    """
    Fetch Google Shopping results (text-only, no images).
    Returns basic product info from Google Shopping snippet.
    """
    try:
        q = urllib.parse.quote(f"{query} price under ₹{max_price} India")
        url = f"https://www.google.com/search?q={q}&tbm=shop&hl=en&gl=IN"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/121.0 Safari/537.36",
            "Accept": "text/html",
            "Accept-Language": "en-IN",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            html = r.read().decode("utf-8", errors="replace")

        # Parse product names and prices from HTML
        results = []
        # Google Shopping encodes products in divs with class "sh-dgr__grid-result"
        # Simple regex extraction for names and prices
        names = re.findall(r'"name":"([^"]{10,100})"', html)
        prices = re.findall(r'"price":\s*"([0-9,]+)"', html)
        imgs = re.findall(r'data-src="(https://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', html)
        links = re.findall(r'href="(https://www\.flipkart\.com[^"]+)"', html)

        for i in range(min(limit, len(names))):
            price_str = prices[i] if i < len(prices) else str(max_price)
            price = int(price_str.replace(",", "")) if price_str.isdigit() or price_str.replace(",","").isdigit() else max_price
            if price > max_price + 200:
                continue
            results.append({
                "name": names[i],
                "price": price,
                "rating": 4.2,
                "reviews": "",
                "img": imgs[i] if i < len(imgs) else "",
                "url": links[i] if i < len(links) else f"https://www.flipkart.com/search?q={urllib.parse.quote(query)}",
                "site": "Google Shopping",
            })
        return results
    except Exception:
        return []


# ── Main Entry Point ─────────────────────────────────────────────────────────

def search_products(query: str, max_price: int = 1500, site: str = "flipkart", limit: int = 3) -> list[dict]:
    """
    Search for best products under max_price.
    Tries multiple strategies in order until one returns results.
    """
    # Strategy 1: Try Playwright (most accurate)
    results = asyncio.run(_flipkart_playwright(query, max_price, limit))
    if results:
        return results

    # Strategy 2: Try Google Shopping (HTTP scrape)
    results = _google_shopping(query, max_price, limit)
    if results:
        return results

    # Strategy 3: Generate mock data with Flipkart search URL for manual browsing
    # This always returns something so user can at least see the search
    encoded = urllib.parse.quote(query)
    flipkart_url = f"https://www.flipkart.com/search?q={encoded}&sort=rating_desc&p%5B%5D=facets.price_range.from%3DMin%26facets.price_range.to%3D{max_price}"
    return [{
        "name": f"Search: {query} on Flipkart (under ₹{max_price:,})",
        "price": max_price,
        "rating": 0,
        "reviews": "Click to see all options",
        "img": "",
        "url": flipkart_url,
        "site": "Flipkart",
    }]

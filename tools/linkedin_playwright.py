"""
JARVIS 2.0 — LinkedIn Playwright Agent
Posts to LinkedIn using a persistent Playwright Chromium browser.

First run: Opens a visible browser — log in to LinkedIn manually once.
After that: Session is saved in data/linkedin_profile/ — no login needed.

Usage:
    python linkedin_playwright.py post "Your post text here"
    python linkedin_playwright.py check  (check if logged in)
"""

import asyncio
import sys
from pathlib import Path

PROFILE_DIR = Path(__file__).parent.parent / "data" / "linkedin_profile"
PROFILE_DIR.mkdir(parents=True, exist_ok=True)


async def _get_page(playwright):
    """Launch persistent Chromium context with saved LinkedIn session."""
    ctx = await playwright.chromium.launch_persistent_context(
        str(PROFILE_DIR),
        headless=False,  # Visible: user can log in on first run
        args=["--start-maximized"],
        no_viewport=True,
    )
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    return ctx, page


async def check_login():
    """Return True if already logged in to LinkedIn."""
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        ctx, page = await _get_page(p)
        await page.goto("https://www.linkedin.com/feed/", timeout=30000)
        await asyncio.sleep(3)
        is_logged_in = "feed" in page.url and "login" not in page.url
        await ctx.close()
        return is_logged_in


async def post(text: str):
    """Post text to LinkedIn. Returns 'OK' or 'ERROR:...'"""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx, page = await _get_page(p)

        try:
            print("STATUS:Opening LinkedIn feed...")
            await page.goto("https://www.linkedin.com/feed/", timeout=60000)
            await asyncio.sleep(4)

            # Check if we need to log in
            if "login" in page.url or "authwall" in page.url or "signup" in page.url:
                print("STATUS:Browser opened — log in to LinkedIn within 3 minutes...")
                # Wait until user reaches the feed (up to 3 minutes)
                for _ in range(36):
                    await asyncio.sleep(5)
                    if "feed" in page.url and "login" not in page.url:
                        print("STATUS:Login detected! Session saved. Proceeding to post...")
                        break
                else:
                    print("ERROR:Login timeout (3 min). Run the command again after logging in.")
                    await ctx.close()
                    return
                await asyncio.sleep(3)

            # ── Step 1: Scroll to top and click "Start a post" ──
            print("STATUS:Opening post composer...")
            # Scroll to top first to ensure the share box is visible (not a feed post's repost button)
            await page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(1)

            start_post_selectors = [
                # Most specific — LinkedIn's exact CSS class for Start a post button
                'button.share-box-feed-entry__trigger',
                # Exact aria-label (NOT partial match — partial "post" matched Repost buttons!)
                'button[aria-label="Start a post"]',
                # Within the share box container only
                'div.share-box-feed-entry__top-bar button',
                'div.share-box-feed-entry__closed-share-box button',
                '.share-creation-state__placeholder button',
            ]

            clicked = False
            for sel in start_post_selectors:
                try:
                    btn = page.locator(sel).first
                    await btn.wait_for(state="visible", timeout=4000)
                    await btn.click()
                    clicked = True
                    print(f"STATUS:Clicked via: {sel}")
                    break
                except Exception:
                    continue

            if not clicked:
                # Last resort: find by text content
                try:
                    btn = page.get_by_text("Start a post", exact=False).first
                    await btn.click()
                    clicked = True
                    print("STATUS:Clicked via text search")
                except Exception:
                    pass

            if not clicked:
                print("ERROR:Could not find 'Start a post' button on LinkedIn feed")
                await ctx.close()
                return

            await asyncio.sleep(5)  # Wait for composer modal + Quill editor to fully render

            # ── Step 2: Type text in editor via clipboard paste ──
            # Quill.js (LinkedIn's editor) ignores fill() — must use clipboard paste
            print("STATUS:Typing post text...")
            import subprocess as _sp
            _sp.run(["pbcopy"], input=text.encode("utf-8"), capture_output=True)

            editor_selectors = [
                'div.ql-editor',
                'div[role="textbox"][contenteditable="true"]',
                '[data-placeholder*="What do you want to talk about" i]',
                '.share-creation-state__rich-text-view div[contenteditable]',
            ]

            typed = False
            for sel in editor_selectors:
                try:
                    editor = page.locator(sel).first
                    await editor.wait_for(state="visible", timeout=5000)
                    await editor.click()
                    await asyncio.sleep(0.5)
                    # Cmd+V paste — fires proper Quill input events
                    await page.keyboard.press("Meta+v")
                    await asyncio.sleep(1)
                    # Verify text was actually inserted
                    content = await editor.inner_text()
                    if content.strip():
                        typed = True
                        print(f"STATUS:Text pasted via clipboard ({sel})")
                        break
                    # If paste didn't verify, try execCommand approach
                    await page.evaluate(
                        "(t) => document.execCommand('insertText', false, t)", text
                    )
                    await asyncio.sleep(0.5)
                    content = await editor.inner_text()
                    if content.strip():
                        typed = True
                        print(f"STATUS:Text entered via execCommand ({sel})")
                        break
                except Exception:
                    continue

            if not typed:
                # Last resort: keyboard type char by char (slow but reliable)
                try:
                    editor = page.locator('div[contenteditable="true"]').first
                    await editor.click()
                    await asyncio.sleep(0.3)
                    await page.keyboard.type(text, delay=30)
                    typed = True
                    print("STATUS:Text typed char by char")
                except Exception:
                    pass

            if not typed:
                print("ERROR:Could not find the text editor in the compose modal")
                await ctx.close()
                return

            await asyncio.sleep(2)

            # ── Step 3: Click the Post button ──
            print("STATUS:Clicking Post button...")
            post_btn_selectors = [
                'button.share-actions__primary-action',
                'button[data-control-name="share.post"]',
                'button[aria-label="Post"]',
            ]

            posted = False
            for sel in post_btn_selectors:
                try:
                    btn = page.locator(sel).first
                    await btn.wait_for(state="visible", timeout=5000)
                    if await btn.is_enabled():
                        await btn.click()
                        posted = True
                        print(f"STATUS:Posted via: {sel}")
                        break
                except Exception:
                    continue

            if not posted:
                # Try finding any button with text "Post" not inside the share modal's secondary controls
                try:
                    btns = page.get_by_role("button", name="Post")
                    count = await btns.count()
                    for i in range(count):
                        btn = btns.nth(i)
                        if await btn.is_enabled():
                            await btn.click()
                            posted = True
                            print("STATUS:Posted via role+name")
                            break
                except Exception:
                    pass

            if not posted:
                print("ERROR:Could not find the Post button in the share modal")
                await ctx.close()
                return

            await asyncio.sleep(4)
            print("OK:Post published successfully!")

        except Exception as e:
            print(f"ERROR:{e}")

        await ctx.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python linkedin_playwright.py <post|check> [text]")
        sys.exit(1)

    action = sys.argv[1]

    if action == "post":
        text = sys.argv[2] if len(sys.argv) > 2 else ""
        if not text:
            print("ERROR:No post text provided")
            sys.exit(1)
        asyncio.run(post(text))

    elif action == "check":
        result = asyncio.run(check_login())
        print("LOGGED_IN" if result else "NOT_LOGGED_IN")

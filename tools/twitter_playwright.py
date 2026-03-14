"""
JARVIS 2.0 — Twitter/X Playwright Agent
Post tweets using a persistent Playwright Chromium session (one-time login).

Profile stored in: data/twitter_profile/
"""

import asyncio
import subprocess
import sys
from pathlib import Path

PROFILE_DIR = Path(__file__).parent.parent / "data" / "twitter_profile"
PROFILE_DIR.mkdir(parents=True, exist_ok=True)


async def _post_tweet_async(text: str) -> str:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=False,
            args=["--start-maximized"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        try:
            print("STATUS:Opening Twitter/X...")
            await page.goto("https://twitter.com/home", timeout=30000)
            await asyncio.sleep(3)

            # Check login
            if "login" in page.url or "i/flow" in page.url:
                print("STATUS:Browser opened — log in to Twitter/X within 2 minutes...")
                for _ in range(24):
                    await asyncio.sleep(5)
                    if "home" in page.url and "login" not in page.url:
                        print("STATUS:Login detected! Proceeding to tweet...")
                        break
                else:
                    print("ERROR:Login timeout. Run again after logging in.")
                    await ctx.close()
                    return "ERROR:Not logged in"
                await asyncio.sleep(2)

            # Click "Post" / compose button
            compose_selectors = [
                'a[data-testid="SideNav_NewTweet_Button"]',
                '[aria-label="Post"]',
                'a[href="/compose/tweet"]',
                '[data-testid="tweetButtonInline"]',
            ]
            clicked = False
            for sel in compose_selectors:
                try:
                    btn = page.locator(sel).first
                    await btn.wait_for(state="visible", timeout=5000)
                    await btn.click()
                    clicked = True
                    print(f"STATUS:Clicked compose via {sel}")
                    break
                except Exception:
                    continue

            if not clicked:
                print("ERROR:Could not find compose/post button on Twitter")
                await ctx.close()
                return "ERROR:Compose button not found"

            await asyncio.sleep(2)

            # Type tweet text via clipboard paste
            import subprocess as _sp
            _sp.run(["pbcopy"], input=text.encode("utf-8"), capture_output=True)

            editor_selectors = [
                '[data-testid="tweetTextarea_0"]',
                'div[role="textbox"]',
                '.public-DraftEditor-content',
                'div[contenteditable="true"]',
            ]

            typed = False
            for sel in editor_selectors:
                try:
                    editor = page.locator(sel).first
                    await editor.wait_for(state="visible", timeout=5000)
                    await editor.click()
                    await asyncio.sleep(0.5)
                    await page.keyboard.press("Meta+v")
                    await asyncio.sleep(1)
                    content = await editor.inner_text()
                    if content.strip():
                        typed = True
                        print(f"STATUS:Tweet text entered ({sel})")
                        break
                    # execCommand fallback
                    await page.evaluate("(t) => document.execCommand('insertText', false, t)", text)
                    await asyncio.sleep(0.5)
                    if (await editor.inner_text()).strip():
                        typed = True
                        print("STATUS:Text entered via execCommand")
                        break
                except Exception:
                    continue

            if not typed:
                print("ERROR:Could not type tweet text")
                await ctx.close()
                return "ERROR:Could not enter tweet text"

            await asyncio.sleep(1)

            # Click Tweet/Post button
            post_selectors = [
                '[data-testid="tweetButton"]',
                '[data-testid="tweetButtonInline"]',
                'button[data-testid="tweetButton"]',
            ]
            posted = False
            for sel in post_selectors:
                try:
                    btn = page.locator(sel).first
                    await btn.wait_for(state="visible", timeout=5000)
                    if await btn.is_enabled():
                        await btn.click()
                        posted = True
                        print(f"STATUS:Posted via {sel}")
                        break
                except Exception:
                    continue

            if not posted:
                print("ERROR:Could not find Tweet/Post button")
                await ctx.close()
                return "ERROR:Post button not found"

            await asyncio.sleep(3)
            print("OK:Tweet posted successfully!")
            return "OK"

        except Exception as e:
            print(f"ERROR:{e}")
            return f"ERROR:{e}"
        finally:
            await ctx.close()


def post_tweet(text: str) -> str:
    """Post a tweet. Returns result message for Telegram."""
    ok_str = asyncio.run(_post_tweet_async(text))
    if "OK" in ok_str:
        return (
            f"🐦 *Tweet Posted!* ✅\n\n"
            f"_{text[:200]}_"
        )
    if "Not logged in" in ok_str or "login" in ok_str.lower():
        return (
            "⚠️ Twitter browser opened for login!\n"
            "1. Log in to Twitter/X in the browser\n"
            "2. Say 'post on twitter' again\n"
            "_(One-time setup only)_"
        )
    err = ok_str.replace("ERROR:", "").strip()[:150]
    return f"❌ Twitter error: {err}"


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "post":
        text = sys.argv[2]
        asyncio.run(_post_tweet_async(text))
    else:
        print("Usage: python twitter_playwright.py post 'tweet text'")

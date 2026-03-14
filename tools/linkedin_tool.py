"""
JARVIS 2.0 — LinkedIn Tool
Routes LinkedIn posts to the Playwright-based agent.
"""

import subprocess
import sys
from pathlib import Path


def _run_playwright(args: list[str], timeout: int = 120) -> tuple[bool, str]:
    """Run linkedin_playwright.py and return (success, output)."""
    script = str(Path(__file__).parent / "linkedin_playwright.py")
    try:
        result = subprocess.run(
            [sys.executable, script] + args,
            capture_output=True, text=True, timeout=timeout
        )
        output = (result.stdout + result.stderr).strip()
        return "OK:" in output, output
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, str(e)


def post_to_linkedin(text: str) -> str:
    """
    Post text to LinkedIn via Playwright agent.
    First run: opens browser for manual LinkedIn login (one time only).
    Subsequent runs: uses saved session automatically.
    """
    ok, output = _run_playwright(["post", text], timeout=120)

    if ok:
        return (
            f"✅ Posted on LinkedIn! 🎉\n"
            f"📝 {text[:120]}{'...' if len(text) > 120 else ''}"
        )

    if "not logged in" in output.lower() or "log in" in output.lower():
        return (
            "⚠️ LinkedIn browser opened for login!\n"
            "1. Log in to LinkedIn in the browser window that just opened\n"
            "2. After login, say 'post on LinkedIn' again\n"
            "_(This only needs to be done once)_"
        )

    if "ERROR:" in output:
        err = output.split("ERROR:")[-1].strip()[:200]
        return f"❌ LinkedIn error: {err}"

    if "timeout" in output:
        return "❌ LinkedIn timed out. Try again."

    return (
        f"✅ Post submitted to LinkedIn!\n"
        f"📝 {text[:120]}{'...' if len(text) > 120 else ''}\n"
        f"_(Check your LinkedIn feed to confirm)_"
    )

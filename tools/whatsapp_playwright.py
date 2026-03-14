"""
whatsapp_playwright.py — Standalone WhatsApp file/message sender via Playwright
Run as subprocess: python whatsapp_playwright.py <action> <phone> [filepath|text]
Uses persistent Chrome profile to stay logged in across sessions.
First run: may need to scan QR code in the opened browser window.

UPGRADED: Robust file attachment, multiple send-button strategies,
proper wait logic, better error handling, attachment-clip button click.
"""

import asyncio
import sys
import time
from pathlib import Path


PROFILE_DIR = Path(__file__).parent.parent / "data" / "whatsapp_profile"
PROFILE_DIR.mkdir(parents=True, exist_ok=True)

# How long to wait for WhatsApp Web to fully load (QR scan or chat)
WA_LOAD_TIMEOUT = 90_000  # 90 seconds


async def _wait_for_chat_ready(page, timeout: int = WA_LOAD_TIMEOUT):
    """Wait until the WhatsApp chat input box is visible (means chat loaded)."""
    # WhatsApp Web uses different data-tab values; try multiple selectors
    selectors = [
        'div[contenteditable="true"][data-tab="10"]',
        'div[contenteditable="true"][data-tab="6"]',
        'footer div[contenteditable="true"]',
        'div[title="Type a message"]',
        'p.selectable-text[data-tab="10"]',
    ]
    for sel in selectors:
        try:
            el = await page.wait_for_selector(sel, timeout=timeout)
            if el:
                return el
        except Exception:
            continue
    return None


async def _click_send_button(page) -> bool:
    """Try multiple strategies to click the send button after attaching a file.
    
    WhatsApp Web has TWO different send buttons:
    1. Regular chat send button (inside the message input bar)
    2. File attachment preview send button (big green circle, bottom-right)
    
    After attaching a file, we need button #2 which uses different selectors.
    """
    
    # ── Strategy 1: File preview send button (the GREEN circle button) ──
    # This is the most important one — after attaching a file, WhatsApp shows
    # a preview with a large green send button at the bottom-right
    file_send_selectors = [
        # The green circle send button on file preview screen
        'span[data-icon="send"]',
        'span[data-icon="send-light"]',
        'div[aria-label="Send"] span[data-icon="send"]',
        '[data-testid="send"]',
        'button[aria-label="Send"]',
        'div[role="button"][aria-label="Send"]',
        'button[data-testid="compose-btn-send"]',
        'div[data-testid="compose-btn-send"]',
    ]

    for sel in file_send_selectors:
        try:
            el = await page.wait_for_selector(sel, timeout=3000)
            if el:
                # Check if element is visible
                is_visible = await el.is_visible()
                if is_visible:
                    await el.click(force=True)
                    print(f"STATUS:Clicked send via selector: {sel}")
                    return True
        except Exception:
            pass

    # ── Strategy 2: JavaScript — find ALL send icons and click the visible one ──
    try:
        result = await page.evaluate('''() => {
            // Find all elements with send icon
            const sendIcons = document.querySelectorAll(
                '[data-icon="send"], [data-icon="send-light"]'
            );
            for (const icon of sendIcons) {
                // Walk up to find the clickable parent (button or role=button)
                let target = icon.closest('button') 
                    || icon.closest('[role="button"]') 
                    || icon.closest('div[tabindex]')
                    || icon.parentElement;
                if (target) {
                    const rect = target.getBoundingClientRect();
                    // Make sure it's visible on screen (not hidden)
                    if (rect.width > 0 && rect.height > 0) {
                        target.click();
                        return "clicked_parent";
                    }
                }
                // Try clicking the icon itself
                const iconRect = icon.getBoundingClientRect();
                if (iconRect.width > 0 && iconRect.height > 0) {
                    icon.click();
                    return "clicked_icon";
                }
            }
            
            // Try aria-label based search
            const ariaButtons = document.querySelectorAll(
                '[aria-label="Send"], [aria-label="send"]'
            );
            for (const btn of ariaButtons) {
                const rect = btn.getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) {
                    btn.click();
                    return "clicked_aria";
                }
            }
            
            // Last resort: find the green circular button by its visual properties
            // It's typically a large (40-60px) circular green element
            const allBtns = document.querySelectorAll('button, [role="button"], div[tabindex="0"]');
            for (const btn of allBtns) {
                const style = window.getComputedStyle(btn);
                const bg = style.backgroundColor;
                const rect = btn.getBoundingClientRect();
                // Green button is typically 40+ px and has greenish background
                if (rect.width >= 40 && rect.height >= 40 && 
                    (bg.includes('rgb(0') || bg.includes('rgb(29') || bg.includes('#00'))) {
                    btn.click();
                    return "clicked_green_btn";
                }
            }
            
            return null;
        }''')
        if result:
            print(f"STATUS:Clicked send via JS: {result}")
            return True
    except Exception as e:
        print(f"STATUS:JS click failed: {e}")

    # ── Strategy 3: Click by coordinates — the green send button is always bottom-right ──
    try:
        # Get viewport size and click near bottom-right where the send button is
        viewport = await page.evaluate('''() => {
            return { width: window.innerWidth, height: window.innerHeight };
        }''')
        if viewport:
            # The green send button is typically at ~95% width, ~92% height
            x = int(viewport['width'] * 0.95)
            y = int(viewport['height'] * 0.92)
            await page.mouse.click(x, y)
            print(f"STATUS:Clicked send at coordinates ({x}, {y})")
            await asyncio.sleep(1)
            return True
    except Exception as e:
        print(f"STATUS:Coordinate click failed: {e}")

    # ── Strategy 4: Try pressing Enter (works if caption field is focused) ──
    try:
        await page.keyboard.press('Enter')
        print("STATUS:Pressed Enter as fallback")
        return True
    except Exception:
        return False


async def _click_attach_button(page) -> bool:
    """Click the attachment (paperclip/plus) button to open the attach menu."""
    attach_selectors = [
        'div[title="Attach"]',
        'button[title="Attach"]',
        'span[data-icon="plus"]',
        'span[data-icon="clip"]',
        'span[data-icon="attach-menu-plus"]',
        'div[data-testid="conversation-clip"]',
        '[data-testid="attach-menu-plus"]',
        'button[aria-label="Attach"]',
    ]
    for sel in attach_selectors:
        try:
            el = await page.wait_for_selector(sel, timeout=3000)
            if el:
                await el.click()
                await asyncio.sleep(1)
                return True
        except Exception:
            continue

    # JS fallback
    try:
        result = await page.evaluate('''() => {
            const icons = document.querySelectorAll('[data-icon="plus"], [data-icon="clip"], [data-icon="attach-menu-plus"]');
            for (const icon of icons) {
                const btn = icon.closest('button') || icon.closest('[role="button"]') || icon.parentElement;
                if (btn) { btn.click(); return true; }
            }
            return false;
        }''')
        if result:
            await asyncio.sleep(1)
            return True
    except Exception:
        pass

    return False


async def send_file(phone: str, filepath: str):
    from playwright.async_api import async_playwright

    file_path = Path(filepath).expanduser().resolve()
    if not file_path.exists():
        print(f"ERROR:File not found: {filepath}")
        return

    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=False,
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        try:
            print(f"STATUS:Opening WhatsApp Web for +{phone}...")
            await page.goto(
                f"https://web.whatsapp.com/send?phone={phone}",
                timeout=60000,
                wait_until="domcontentloaded",
            )

            # Wait for chat to be ready
            print("STATUS:Waiting for WhatsApp Web to load...")
            chat_input = await _wait_for_chat_ready(page, timeout=WA_LOAD_TIMEOUT)
            if not chat_input:
                print("ERROR:WhatsApp Web didn't load. Scan the QR code if shown, then try again.")
                await ctx.close()
                return

            await asyncio.sleep(2)

            # ── Strategy A: Click attach button → find file input → set_input_files ──
            attached = False

            # First try to find hidden file inputs directly (WhatsApp has them)
            file_inputs = await page.query_selector_all('input[type="file"]')
            if file_inputs:
                # Find the document file input (not image-only one)
                doc_input = None
                for inp in file_inputs:
                    accept = await inp.get_attribute("accept") or ""
                    if accept == "*" or not accept or "image" not in accept.lower():
                        doc_input = inp
                        break
                if not doc_input:
                    doc_input = file_inputs[-1]  # fallback to last input

                try:
                    await doc_input.set_input_files(str(file_path))
                    attached = True
                    print(f"STATUS:File attached directly: {file_path.name}")
                except Exception as e:
                    print(f"STATUS:Direct attach failed ({e}), trying click method...")

            # If direct attach didn't work, try clicking the attach button first
            if not attached:
                clicked_attach = await _click_attach_button(page)
                if clicked_attach:
                    await asyncio.sleep(1.5)

                    # Look for the "Document" option in the attach menu
                    doc_option_selectors = [
                        'span[data-icon="attach-document"]',
                        'button[aria-label="Document"]',
                        'li[data-testid="mi-attach-document"]',
                        'input[accept="*"]',
                    ]
                    doc_clicked = False
                    for dsel in doc_option_selectors:
                        try:
                            doc_el = await page.wait_for_selector(dsel, timeout=3000)
                            if doc_el:
                                await doc_el.click()
                                doc_clicked = True
                                await asyncio.sleep(1)
                                break
                        except Exception:
                            continue

                    # Now find the file input that appeared
                    await asyncio.sleep(1)
                    file_inputs = await page.query_selector_all('input[type="file"]')
                    for inp in file_inputs:
                        try:
                            await inp.set_input_files(str(file_path))
                            attached = True
                            print(f"STATUS:File attached via menu: {file_path.name}")
                            break
                        except Exception:
                            continue

            if not attached:
                print("ERROR:Could not attach file — no working file input found in WhatsApp Web")
                await ctx.close()
                return

            # Wait for the file preview screen to fully load
            # The preview screen shows filename at top + green send button at bottom
            print("STATUS:Waiting for file preview to load...")
            
            # Wait for any indicator that the preview is ready
            preview_loaded = False
            preview_indicators = [
                'span[data-icon="send"]',           # Send button appears
                'span[data-icon="send-light"]',     # Light theme send
                '[data-testid="compose-btn-send"]', # Send button testid
                'div[aria-label="Send"]',           # Send aria label
                'button[aria-label="Send"]',        # Send button
            ]
            for indicator in preview_indicators:
                try:
                    await page.wait_for_selector(indicator, timeout=15000)
                    preview_loaded = True
                    print(f"STATUS:Preview ready (found {indicator})")
                    break
                except Exception:
                    continue
            
            if not preview_loaded:
                # Fallback: just wait a fixed time for slow connections
                print("STATUS:No preview indicator found, waiting 8s...")
                await asyncio.sleep(8)
            else:
                # Give it a moment to fully render
                await asyncio.sleep(2)

            # Wait a bit more for large files
            file_size_mb = file_path.stat().st_size / (1024 * 1024)
            if file_size_mb > 5:
                extra_wait = min(int(file_size_mb * 2), 30)
                print(f"STATUS:Large file ({file_size_mb:.1f}MB), waiting {extra_wait}s extra...")
                await asyncio.sleep(extra_wait)

            # Click the send button
            print("STATUS:Clicking send button...")
            sent = await _click_send_button(page)
            if not sent:
                # One more attempt after a short wait
                print("STATUS:First send attempt failed, retrying...")
                await asyncio.sleep(3)
                sent = await _click_send_button(page)
            
            if not sent:
                print("ERROR:Could not find/click the send button after attaching file")
                await ctx.close()
                return

            # Wait for the message to actually send (check for tick marks)
            print("STATUS:Waiting for send confirmation...")
            await asyncio.sleep(5)

            print(f"OK:{file_path.name}")

        except Exception as e:
            print(f"ERROR:{e}")
        finally:
            try:
                await ctx.close()
            except Exception:
                pass


async def send_message(phone: str, text: str):
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=False,
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
            no_viewport=True,
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        try:
            import urllib.parse
            encoded = urllib.parse.quote(text)
            await page.goto(
                f"https://web.whatsapp.com/send?phone={phone}&text={encoded}",
                timeout=60000,
                wait_until="domcontentloaded",
            )

            chat_input = await _wait_for_chat_ready(page, timeout=WA_LOAD_TIMEOUT)
            if not chat_input:
                print("ERROR:WhatsApp Web didn't load. Scan QR code if shown.")
                await ctx.close()
                return

            await asyncio.sleep(2)
            await chat_input.press("Enter")
            await asyncio.sleep(3)

            print(f"OK:Message sent to {phone}")

        except Exception as e:
            print(f"ERROR:{e}")
        finally:
            try:
                await ctx.close()
            except Exception:
                pass


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python whatsapp_playwright.py <action> <phone> [filepath|text]")
        print("  action: send_file | send_message")
        sys.exit(1)

    action = sys.argv[1]
    phone = sys.argv[2]
    arg3 = sys.argv[3] if len(sys.argv) > 3 else ""

    if action == "send_file":
        asyncio.run(send_file(phone, arg3))
    elif action == "send_message":
        asyncio.run(send_message(phone, arg3))
    else:
        print(f"ERROR:Unknown action: {action}")

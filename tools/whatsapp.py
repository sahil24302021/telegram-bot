from playwright.async_api import async_playwright
import asyncio
from pathlib import Path
import re

USER_DATA_DIR = Path("browser_data")

async def send_whatsapp_message(target, message):
    print(f"🚀 Launching WhatsApp to message: {target}...")
    
    async with async_playwright() as p:
        # Launch persistent context
        context = await p.chromium.launch_persistent_context(
            USER_DATA_DIR,
            headless=False,
            args=["--start-maximized"]
        )

        page = context.pages[0] if context.pages else await context.new_page()
        
        # --- CASE 1: Direct Phone Number ---
        if re.match(r"^\+?\d+", target):
            print("📞 Detected phone number...")
            number = re.sub(r"\D", "", target)
            
            # Open chat directly
            await page.goto(f"https://web.whatsapp.com/send?phone={number}&text={message}")
            
            try:
                # Wait for the input box (means chat is loaded)
                input_box = page.locator('div[contenteditable="true"][data-tab="10"]')
                await input_box.wait_for(state="visible", timeout=40000)
                
                # Press Enter to send
                await input_box.click() 
                await page.keyboard.press("Enter")
                
                print("✅ Message sent!")
                await asyncio.sleep(3) # Wait for send animation

            except Exception as e:
                print(f"❌ Error sending to number: {e}")

        # --- CASE 2: Contact Name ---
        else:
            await page.goto("https://web.whatsapp.com")
            try:
                # Wait for search bar
                await page.wait_for_selector('div[contenteditable="true"][data-tab="3"]', timeout=30000)
                
                # Search contact
                search_box = page.locator('div[contenteditable="true"][data-tab="3"]')
                await search_box.click()
                await search_box.fill(target)
                await asyncio.sleep(1)
                await page.keyboard.press("Enter")
                
                # Type and Send
                input_box = page.locator('div[contenteditable="true"][data-tab="10"]')
                await input_box.wait_for(state="visible", timeout=5000)
                await input_box.click()
                await input_box.fill(message)
                await input_box.press("Enter")
                
                print("✅ Message sent successfully.")
                await asyncio.sleep(3)

            except Exception as e:
                print(f"❌ Error finding contact: {e}")

        await context.close()
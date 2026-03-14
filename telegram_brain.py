
import logging
import logging.handlers
import asyncio
import os
import datetime
from pathlib import Path
from collections import deque
from telegram import Update, constants, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)
from google import genai
from config import GEMINI_API_KEY, TELEGRAM_TOKEN
from agent.memory import Memory
from agent.orchestrator import Orchestrator
from agent.executor import Executor
import tools.reminders as reminders_tool
import tools.pomodoro as pomodoro_tool

# ────────────────────────────────────────────────
# CONFIG
# ────────────────────────────────────────────────

ALLOWED_USER_ID = 5204619406
GEMINI_MODEL = "gemini-2.5-flash"

BASE_DIR = Path(__file__).resolve().parent
TEMP_DIR = BASE_DIR / "temp"
TEMP_DIR.mkdir(exist_ok=True)
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

# Structured logging with rotation
logging.basicConfig(
    format='%(asctime)s [%(levelname)s] %(message)s',
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(),
        logging.handlers.RotatingFileHandler(
            LOG_DIR / "jarvis.log", maxBytes=5*1024*1024, backupCount=5
        ),
    ]
)
logger = logging.getLogger(__name__)

# ────────────────────────────────────────────────
# JARVIS AGENT
# ────────────────────────────────────────────────

memory = Memory()
orchestrator = Orchestrator(api_key=GEMINI_API_KEY, model=GEMINI_MODEL)
executor = Executor(api_key=GEMINI_API_KEY, orchestrator=orchestrator, memory=memory)

# Background task tracking
active_tasks: dict[int, asyncio.Task] = {}

# Message deduplication — prevent processing the same message twice
processed_msg_ids: deque = deque(maxlen=200)

# Per-chat cooldown to prevent API spam
last_msg_time: dict[int, float] = {}
MIN_MSG_INTERVAL = 1.5

# Message queue — process multiple messages sequentially
message_queue: dict[int, asyncio.Queue] = {}

# Bot start time for uptime tracking
BOT_START_TIME = datetime.datetime.now()

# ────────────────────────────────────────────────
# 🔒 SECURITY LOCK SYSTEM
# ────────────────────────────────────────────────
import hashlib
import time as _time

SECURITY_FILE = BASE_DIR / "data" / "security.json"

def _load_security() -> dict:
    if SECURITY_FILE.exists():
        try:
            import json
            return json.loads(SECURITY_FILE.read_text())
        except Exception:
            pass
    return {"pin_hash": hashlib.sha256("1234".encode()).hexdigest(), "locked": True, "auto_lock_minutes": 30}

def _save_security(sec: dict):
    import json
    SECURITY_FILE.parent.mkdir(parents=True, exist_ok=True)
    SECURITY_FILE.write_text(json.dumps(sec, indent=2))

security = _load_security()
bot_locked: bool = security.get("locked", True)
last_activity_time: float = _time.time()
auto_lock_minutes: int = security.get("auto_lock_minutes", 30)

def _check_pin(pin: str) -> bool:
    return hashlib.sha256(pin.strip().encode()).hexdigest() == security.get("pin_hash", "")

def _set_pin(new_pin: str):
    global security
    security["pin_hash"] = hashlib.sha256(new_pin.strip().encode()).hexdigest()
    _save_security(security)

def _unlock():
    global bot_locked, last_activity_time, security
    bot_locked = False
    last_activity_time = _time.time()
    security["locked"] = False
    _save_security(security)

def _lock():
    global bot_locked, security
    bot_locked = True
    security["locked"] = True
    _save_security(security)

def _check_auto_lock():
    """Auto-lock if inactive for too long."""
    global bot_locked
    if not bot_locked and (_time.time() - last_activity_time) > (auto_lock_minutes * 60):
        _lock()
        logger.info("🔒 Auto-locked due to inactivity.")


# ────────────────────────────────────────────────
# INLINE KEYBOARD HELPERS
# ────────────────────────────────────────────────

def get_quick_actions_keyboard():
    """Return an inline keyboard with quick action buttons."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⏸️ Pause", callback_data="quick_pause"),
            InlineKeyboardButton("▶️ Resume", callback_data="quick_resume"),
            InlineKeyboardButton("⏭️ Skip", callback_data="quick_next"),
        ],
        [
            InlineKeyboardButton("📸 Screenshot", callback_data="quick_screenshot"),
            InlineKeyboardButton("🔇 Mute", callback_data="quick_mute"),
            InlineKeyboardButton("🔊 Unmute", callback_data="quick_unmute"),
        ],
        [
            InlineKeyboardButton("🌤️ Weather", callback_data="quick_weather"),
            InlineKeyboardButton("📰 News", callback_data="quick_news"),
            InlineKeyboardButton("🔋 Battery", callback_data="quick_battery"),
        ],
    ])


async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline keyboard button presses."""
    query = update.callback_query
    if not query or not query.from_user or query.from_user.id != ALLOWED_USER_ID:
        return
    await query.answer()

    _check_auto_lock()
    if bot_locked:
        await query.message.reply_text("🔒 JARVIS is locked. Send PIN to unlock.")
        return

    global last_activity_time
    last_activity_time = _time.time()

    action_map = {
        "quick_pause": ("pause_music", {}),
        "quick_resume": ("resume_music", {}),
        "quick_next": ("next_track", {}),
        "quick_screenshot": ("screenshot", {}),
        "quick_mute": ("mute", {}),
        "quick_unmute": ("unmute", {}),
        "quick_weather": ("get_weather", {"city": memory.prefs.get("city", "Mumbai")}),
        "quick_news": ("get_news", {"topic": "India technology"}),
        "quick_battery": ("battery", {}),
    }

    data = query.data
    if data in action_map:
        tool, params = action_map[data]
        chat_id = query.message.chat_id

        async def report(msg, is_status=False, is_photo=False, photo_path=None):
            try:
                if is_photo and photo_path and os.path.exists(photo_path):
                    with open(photo_path, "rb") as f:
                        await context.bot.send_photo(chat_id=chat_id, photo=f)
                else:
                    await context.bot.send_message(chat_id=chat_id, text=msg)
            except Exception as e:
                logger.warning(f"Quick action send failed: {e}")

        result = await executor._execute_step(tool, params, report, chat_id)
        if result:
            await query.message.reply_text(result)


# ────────────────────────────────────────────────
# REMINDER & POMODORO BACKGROUND TASKS
# ────────────────────────────────────────────────

async def reminder_checker(app):
    """Background coroutine: checks for due reminders every 15 seconds."""
    await asyncio.sleep(5)
    logger.info("⏰ Reminder checker started.")
    while True:
        try:
            due = reminders_tool.get_due_reminders()
            for r in due:
                chat_id = r.get("chat_id")
                msg = r.get("message", "")
                if chat_id:
                    await app.bot.send_message(
                        chat_id=chat_id,
                        text=f"⏰ *REMINDER!*\n\n📝 {msg}",
                        parse_mode="Markdown"
                    )
                    logger.info(f"Fired reminder to {chat_id}: {msg}")
        except Exception as e:
            logger.warning(f"Reminder check error: {e}")

        # Also check pomodoro timers
        try:
            pom_due = pomodoro_tool.check_pomodoro_due()
            if pom_due:
                result = pomodoro_tool.stop_pomodoro()
                await app.bot.send_message(
                    chat_id=ALLOWED_USER_ID,
                    text=f"🍅 *Pomodoro Complete!*\n\n🎯 Task: {pom_due['task']}\n⏱️ Duration: {pom_due['duration']}min\n\n_Take a 5 min break! ☕_",
                    parse_mode="Markdown"
                )
        except Exception as e:
            logger.warning(f"Pomodoro check error: {e}")

        await asyncio.sleep(15)


# ────────────────────────────────────────────────
# TELEGRAM HANDLERS
# ────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Main message handler — routes all messages through JARVIS."""
    if not update.effective_user or update.effective_user.id != ALLOWED_USER_ID:
        return

    message = update.message
    if not message:
        return

    if not update.effective_chat:
        return

    chat_id = update.effective_chat.id
    msg_id = message.message_id

    # ── Deduplication: skip if already processed ──
    if msg_id in processed_msg_ids:
        logger.info(f"Skipping duplicate message {msg_id}")
        return
    processed_msg_ids.append(msg_id)

    # ── 🔒 SECURITY LOCK CHECK ──
    _check_auto_lock()
    text_raw = (message.text or message.caption or "").strip()

    if bot_locked:
        if text_raw.startswith("/lock"):
            await message.reply_text("🔒 Already locked!")
            return
        if _check_pin(text_raw):
            _unlock()
            await message.reply_text(
                "🔓 *JARVIS 3.0 Unlocked!*\n\n"
                "Welcome back, Boss! Full power mode activated! 💪🚀\n\n"
                "_Tip: /lock to lock, /setpin to change PIN_",
                parse_mode="Markdown"
            )
            return
        else:
            await message.reply_text(
                "🔒 *JARVIS is LOCKED*\n\n"
                "🔑 Enter your PIN to unlock:\n\n"
                "_(Type your PIN and send)_",
                parse_mode="Markdown"
            )
            return

    # Update activity time (for auto-lock)
    global last_activity_time
    last_activity_time = _time.time()


    # ── Handle voice messages ──
    if message.voice:
        await context.bot.send_chat_action(chat_id=chat_id, action=constants.ChatAction.TYPING)
        try:
            file = await message.voice.get_file()
            audio_path = TEMP_DIR / "voice.ogg"
            await file.download_to_drive(audio_path)
            client = genai.Client(api_key=GEMINI_API_KEY)
            uploaded = client.files.upload(file=str(audio_path), config={"mime_type": "audio/ogg"})
            from google.genai import types
            resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=[
                    types.Content(
                        role="user",
                        parts=[
                            types.Part(text="Transcribe this audio to text in the language spoken."),
                            types.Part.from_uri(file_uri=uploaded.uri or "", mime_type="audio/ogg"),
                        ]
                    )
                ]
            )
            text = (resp.text or "").strip()
            if not text:
                await message.reply_text("⚠️ Could not transcribe audio — empty result.")
                return
        except Exception as e:
            await message.reply_text(f"⚠️ Voice transcription failed: {e}")
            return

    # ── Handle Photos (Vision AI analysis) ──
    elif message.photo or message.document:
        await context.bot.send_chat_action(chat_id=chat_id, action=constants.ChatAction.TYPING)
        try:
            client = genai.Client(api_key=GEMINI_API_KEY)
            from google.genai import types as gtypes

            caption = message.caption or ""

            if message.photo:
                photo = message.photo[-1]
                file = await photo.get_file()
                img_path = TEMP_DIR / "jarvis_img.jpg"
                await file.download_to_drive(img_path)
                mime = "image/jpeg"
                uploaded = client.files.upload(file=str(img_path), config={"mime_type": mime})
                user_prompt = caption if caption else "Describe this image in detail. If it contains text, extract it. If it's a screenshot, explain what's shown."
            else:
                doc = message.document
                if not doc:
                    await message.reply_text("⚠️ Could not read the document.")
                    return
                file = await doc.get_file()
                doc_path = TEMP_DIR / (doc.file_name or "jarvis_doc.pdf")
                await file.download_to_drive(doc_path)
                ext = doc_path.suffix.lower()
                mime_map = {".pdf": "application/pdf", ".txt": "text/plain", ".png": "image/png", ".jpg": "image/jpeg"}
                mime = mime_map.get(ext, "application/pdf")
                uploaded = client.files.upload(file=str(doc_path), config={"mime_type": mime})
                user_prompt = caption if caption else f"Analyze this {ext.upper()} document. Provide a clear summary of the key content, important data, and main points."

            await message.reply_text("🔍 Analyzing...")
            resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=[
                    gtypes.Content(
                        role="user",
                        parts=[
                            gtypes.Part.from_uri(file_uri=uploaded.uri or "", mime_type=mime),
                            gtypes.Part(text=user_prompt),
                        ]
                    )
                ]
            )
            analysis = (resp.text or "").strip()
            if not analysis:
                analysis = "Could not analyze the content — empty response from AI."
            memory.add(f"[image/doc] {caption or 'analyze'}", analysis[:300])
            await context.bot.send_message(chat_id=chat_id, text=f"🔍 *Analysis:*\n\n{analysis[:4000]}", parse_mode="Markdown")
        except Exception as e:
            await message.reply_text(f"⚠️ Could not analyze: {e}")
        return

    else:
        text = message.text or ""

    if not text.strip():
        return

    # ── Special commands ──
    if text.strip() == "/reset":
        memory.reset()
        await message.reply_text("🧠 Memory cleared! Fresh start karte hain.")
        return

    if text.strip() == "/memory":
        ctx = memory.get_context(max_turns=5)
        await message.reply_text(f"🧠 Memory:\n\n{ctx[:3000]}" if ctx else "🧠 No memory yet.")
        return

    if text.strip() == "/reminders":
        msg = reminders_tool.list_reminders(chat_id)
        await message.reply_text(msg, parse_mode="Markdown")
        return

    if text.strip() == "/help":
        help_text = """🤖 *JARVIS 3.0 — Your AI Butler* 🚀

Just talk naturally! Examples:

🖱️ *GUI Control*
• `click skip button` / `skip ad karo`
• `pause the video` / `press space`

⏰ *Reminders*
• `remind me to check stocks in 5 min`
• `/reminders` — see all pending

📧 *Email (Apple Mail)*
• `send email to boss@gmail.com about Meeting`
• `check my unread emails`

🎵 *Apple Music & Spotify*
• `play Saiyara` / `play on spotify Tera Zikr`
• `pause music` / `next song` / `what's playing?`

📱 *WhatsApp*
• `send hi to my number on whatsapp`

🌐 *Browser & Web*
• `open youtube and play latest Arijit Singh`
• `read this page: https://example.com`
• `summarize this article`

💼 *LinkedIn & Twitter*
• `post on linkedin: Excited about AI!`

🖥️ *Mac Control*
• `lock mac` / `screenshot` / `battery level`
• `open VS Code` / `speaker volume 50`

🍅 *Pomodoro Timer (NEW!)*
• `start pomodoro 25 min for studying`
• `stop pomodoro` / `pomodoro stats`

📊 *Habit Tracker (NEW!)*
• `log habit exercise` / `show habits`

📇 *Contacts (NEW!)*
• `find mom's phone number`

📄 *Webpage Reader (NEW!)*
• `read this url: https://...`
• `summarize this article: https://...`

🧠 *Smart Features*
• Context-aware memory & mood tracking
• Self-learning — I learn new skills!
• Fuzzy memory search — `/search memory`

Commands:
• `/reset` — Clear memory
• `/memory` — View memory
• `/reminders` — View reminders
• `/stop` — Cancel task
• `/skills` — Learned skills
• `/brain` — Brain stats
• `/status` — System health
• `/mood` — Mood analysis
• `/export` — Export history
• `/habits` — Habit tracker
• `/pomodoro` — Timer status
• `/briefing` — Daily briefing
• `/setbriefing` — Set briefing time
• `/actions` — Quick action buttons
• `/help` — This message

I execute complex multi-step tasks! 🚀"""
        await message.reply_text(help_text, parse_mode="Markdown")
        return

    if text.strip() == "/stop":
        task = active_tasks.get(chat_id)
        if task and not task.done():
            task.cancel()
            await message.reply_text("⛔ Task cancelled.")
        else:
            await message.reply_text("No active task to stop.")
        return

    if text.strip() == "/skills":
        msg = executor.brain.get_learned_skills_list()
        await message.reply_text(msg, parse_mode="Markdown")
        return

    if text.strip() == "/brain":
        mem = executor.brain._memory
        skills = mem.get("learned_skills", [])
        total_success = sum(s.get("success_count", 0) for s in skills)
        brain_msg = (
            f"🧠 *JARVIS 3.0 Brain Stats*\n\n"
            f"📚 Self-learned skills: *{len(skills)}*\n"
            f"✅ Total successful uses: *{total_success}*\n"
            f"📁 Custom tools dir: `tools/custom/`\n\n"
            f"Say anything JARVIS can\'t do yet — he\'ll learn it! 🔥"
        )
        await message.reply_text(brain_msg, parse_mode="Markdown")
        return

    # ── NEW: /status — System health dashboard ──
    if text.strip() == "/status":
        uptime = datetime.datetime.now() - BOT_START_TIME
        uptime_str = f"{uptime.days}d {uptime.seconds // 3600}h {(uptime.seconds % 3600) // 60}m"
        convos = len(memory.data.get("conversations", []))
        facts = len(memory.prefs.get("learned", []))
        errors = memory.errors.get("total_errors", 0)
        skills = len(executor.brain._memory.get("learned_skills", []))
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        daily = memory.activity.get("daily", {}).get(today, {})
        today_msgs = daily.get("messages", 0)
        today_tools = len(daily.get("tools_used", []))

        status_msg = (
            f"📊 *JARVIS 3.0 — System Status*\n\n"
            f"⏱️ Uptime: *{uptime_str}*\n"
            f"🧠 Model: `{GEMINI_MODEL}`\n"
            f"💬 Conversations stored: *{convos}*\n"
            f"📌 Facts learned: *{facts}*\n"
            f"🎓 Skills learned: *{skills}*\n"
            f"⚠️ Total errors: *{errors}*\n\n"
            f"📅 *Today:*\n"
            f"  💬 Messages: {today_msgs}\n"
            f"  🛠️ Tools used: {today_tools}\n"
            f"  ✅ Tasks: {daily.get('tasks_completed', 0)}\n\n"
            f"🟢 All systems operational!"
        )
        await message.reply_text(status_msg, parse_mode="Markdown")
        return

    # ── NEW: /mood — Mood analysis ──
    if text.strip() == "/mood":
        mood_msg = memory.get_mood_summary()
        await message.reply_text(mood_msg, parse_mode="Markdown")
        return

    # ── NEW: /export — Export history ──
    if text.strip() == "/export":
        await message.reply_text("📤 Exporting conversation history...")
        export_text = memory.export_history()
        export_path = TEMP_DIR / "jarvis_history.txt"
        export_path.write_text(export_text, encoding="utf-8")
        with open(export_path, "rb") as f:
            await context.bot.send_document(chat_id=chat_id, document=f, filename="jarvis_history.txt")
        return

    # ── NEW: /habits — Show habits ──
    if text.strip() == "/habits":
        from tools.habit_tracker import show_habits
        await message.reply_text(show_habits(), parse_mode="Markdown")
        return

    # ── NEW: /pomodoro — Pomodoro status ──
    if text.strip() == "/pomodoro":
        from tools.pomodoro import pomodoro_status
        await message.reply_text(pomodoro_status(), parse_mode="Markdown")
        return

    # ── NEW: /actions — Quick action buttons ──
    if text.strip() == "/actions":
        await message.reply_text(
            "⚡ *Quick Actions:*\n\nTap any button below:",
            parse_mode="Markdown",
            reply_markup=get_quick_actions_keyboard()
        )
        return

    # ── NEW: /setbriefing — Customize briefing time ──
    if text.strip().startswith("/setbriefing"):
        parts = text.strip().split()
        if len(parts) < 2:
            await message.reply_text("Usage: `/setbriefing 8:30`\nSets what time the daily briefing sends.", parse_mode="Markdown")
            return
        try:
            time_parts = parts[1].split(":")
            hour = int(time_parts[0])
            minute = int(time_parts[1]) if len(time_parts) > 1 else 0
            memory.prefs["briefing_hour"] = hour
            memory.prefs["briefing_minute"] = minute
            memory.save()
            await message.reply_text(f"✅ Daily briefing set to *{hour:02d}:{minute:02d}* IST!", parse_mode="Markdown")
        except (ValueError, IndexError):
            await message.reply_text("⚠️ Invalid time format. Use: `/setbriefing 8:30`", parse_mode="Markdown")
        return

    # ── If a task is already running for this chat, queue or skip ──
    existing = active_tasks.get(chat_id)
    if existing and not existing.done():
        await message.reply_text("⏳ Working on previous task... Use /stop to cancel it.")
        return

    # ── Process the message ──
    await context.bot.send_chat_action(chat_id=chat_id, action=constants.ChatAction.TYPING)

    async def send_status(msg: str, is_status: bool = False, is_photo: bool = False, photo_path: str | None = None):
        try:
            if is_photo and photo_path and os.path.exists(photo_path):
                with open(photo_path, "rb") as f:
                    await context.bot.send_photo(chat_id=chat_id, photo=f)
            else:
                await safe_send(msg)
        except Exception as e:
            logger.warning(f"Send failed: {e}")

    async def safe_send(msg: str):
        """Send a message, trying Markdown first then falling back to plain text."""
        if not msg:
            return
        try:
            await context.bot.send_message(chat_id=chat_id, text=msg, parse_mode="Markdown")
        except Exception:
            try:
                import re as _re
                plain = _re.sub(r'[*_`]', '', msg)
                await context.bot.send_message(chat_id=chat_id, text=plain)
            except Exception as e2:
                logger.warning(f"Send failed entirely: {e2}")

    # ── 🛒 Order Flow State Machine ──────────────────────────────────────────
    order_state = memory.data.get("order_state")
    if order_state:
        stage = order_state.get("stage")
        products = order_state.get("products", [])
        query = order_state.get("query", "")

        if stage == "choose_product":
            choice = text.strip().lower()
            idx = None
            if choice in ("1", "one", "pehla", "first", "1st"): idx = 0
            elif choice in ("2", "two", "doosra", "second", "2nd"): idx = 1
            elif choice in ("3", "three", "teesra", "third", "3rd"): idx = 2
            elif choice in ("4", "four", "fourth", "4th"): idx = 3

            if idx is not None and idx < len(products):
                chosen = products[idx]
                order_state["chosen"] = chosen
                order_state["stage"] = "choose_size"
                memory.data["order_state"] = order_state
                memory.save()
                await safe_send(
                    f"✅ *{chosen['name'][:60]}* select kiya!\n"
                    f"💰 Price: ₹{chosen['price']:,}\n"
                    f"⭐ Rating: {chosen['rating']}/5\n\n"
                    f"👟 Aapka *shoe size* kya hai?\n"
                    f"_(UK 6 / UK 7 / UK 8 / UK 9 / UK 10 / UK 11)_"
                )
                return
            elif choice in ("cancel", "nahi", "nope", "no", "band karo"):
                del memory.data["order_state"]
                memory.save()
                await safe_send("❌ Shopping cancel kar diya. Kuch aur chahiye?")
                return
            else:
                await safe_send(
                    "Kaunsa product pasand aaya? Reply karo:\n"
                    "*1*, *2*, *3* — ya *cancel* agar nahi lena"
                )
                return

        elif stage == "choose_size":
            chosen = order_state.get("chosen", {})
            url = chosen.get("url", "")
            size_text = text.strip()
            import subprocess as _sp
            script = f'tell application "Google Chrome" to open location "{url}"'
            _sp.run(["osascript", "-e", script], capture_output=True)
            del memory.data["order_state"]
            memory.save()
            await safe_send(
                f"🛒 *Product page Chrome mein khul gaya!*\n\n"
                f"📦 *{chosen['name'][:60]}*\n"
                f"💰 Price: ₹{chosen['price']:,}\n\n"
                f"👟 Size *{size_text}* select karke 'Add to Cart' / 'Buy Now' press karo!\n"
                f"_(Main direct order nahi kar sakta — Flipkart ke security check hote hain. "
                f"Tab mein sab details bhari hain!)_"
            )
            return

    # ── 🛒 Shopping Intent Detection ─────────────────────────────────────────
    import re as _re
    shop_keywords = ["order", "buy", "kharidna", "khareedo", "search", "dhundho", "flipkart", "amazon", "shoe", "sneaker", "product"]
    if any(kw in text.lower() for kw in shop_keywords) and any(w in text.lower() for w in ["find", "search", "order", "buy", "kharid", "dhundh"]):
        price_match = _re.search(r'(?:under|below|max|upto|₹|rs\.?)\s*(\d[\d,]*)', text, _re.IGNORECASE)
        max_price = 1500
        if price_match:
            max_price = int(price_match.group(1).replace(",", ""))
        elif _re.search(r'(\d[\d,]+)', text):
            nums = [int(n.replace(",","")) for n in _re.findall(r'\d[\d,]+', text) if int(n.replace(",","")) >= 100]
            if nums:
                max_price = min(nums)

        extract_keywords = ["sneaker", "shoe", "jute", "trainer", "slipper", "sandal", "watch",
                           "earphone", "headphone", "phone", "laptop", "shirt", "tshirt", "pant"]
        is_product_search = any(k in text.lower() for k in extract_keywords)

        if is_product_search:
            await safe_send(f"🔍 Searching best products under ₹{max_price:,}... _(yeh 20-30 seconds le sakta hai)_")
            await context.bot.send_chat_action(chat_id=chat_id, action=constants.ChatAction.TYPING)

            from tools.shop_search import search_products as _sp
            products = await asyncio.get_running_loop().run_in_executor(None, lambda: _sp(text[:80], max_price))

            if not products:
                await safe_send(
                    f"😕 Flipkart pe {max_price} ke andar koi product nahi mila.\n"
                    f"💡 Try: price thoda badhao ya alag query try karo."
                )
                return

            await safe_send(f"🛍️ *Top {len(products)} Options* under ₹{max_price:,}:\n_(choose karo — reply 1, 2, ya 3)_")
            for i, prod in enumerate(products, 1):
                caption = (
                    f"*{i}. {prod['name'][:70]}*\n"
                    f"💰 ₹{prod['price']:,}\n"
                    f"⭐ {prod['rating']}/5"
                    + (f" ({prod.get('reviews','')}) " if prod.get("reviews") else "")
                    + "\n🛒 Flipkart"
                )
                try:
                    img_url = prod.get("img", "")
                    if img_url and img_url.startswith("http"):
                        await context.bot.send_photo(
                            chat_id=chat_id,
                            photo=img_url,
                            caption=caption,
                            parse_mode="Markdown"
                        )
                    else:
                        await safe_send(caption)
                except Exception:
                    await safe_send(caption)

            await safe_send(
                "👆 *Kaun sa lena chahte ho?*\n"
                "Reply karo: *1*, *2*, ya *3*\n"
                "_(Ya 'cancel' agar nahi lena)_"
            )
            memory.data["order_state"] = {
                "stage": "choose_product",
                "products": products,
                "query": text,
                "max_price": max_price,
            }
            memory.save()
            return

    # ── Auto-remember function: detect when user shares personal facts ──
    def _auto_remember(msg: str):
        """Automatically detect and store personal facts from user messages."""
        import re as _re2
        msg_lower = msg.lower().strip()
        
        patterns = [
            (r"(?:my|meri|mera)\s+(girlfriend|gf|bf|boyfriend|wife|husband|crush|best friend|bestie|bff)\s+(?:is|hai|ka naam|name is|naam)\s+(.+)", "relationship"),
            (r"(?:my|meri|mera)\s+(name|naam)\s+(?:is|hai)\s+(.+)", "name"),
            (r"(?:i\s+live\s+in|i\'m\s+from|main\s+.*\s+se\s+hun|mera\s+city)\s+(.+)", "city"),
            (r"(?:my|meri|mera)\s+(age|umr)\s+(?:is|hai)\s+(\d+)", "age"),
            (r"(?:my|mera|meri)\s+(birthday|bday|janamdin)\s+(?:is|hai|on)\s+(.+)", "birthday"),
            (r"(?:i\s+(?:work|study)\s+(?:at|in)|mera\s+(?:college|school|company))\s+(.+)", "work"),
            (r"(?:remember|yaad\s+rakh|yaad\s+rakho|note\s+kar)\s+(?:that\s+)?(.+)", "general"),
            (r"(?:meri|mera)\s+(girlfriend|gf|bf|boyfriend)\s+(.+)\s+(?:hai|he|h)", "relationship"),
        ]
        
        for pattern, category in patterns:
            match = _re2.search(pattern, msg_lower)
            if match:
                groups = match.groups()
                if category == "relationship" and len(groups) >= 2:
                    rel_type = groups[0].strip()
                    rel_name = groups[1].strip().rstrip('.!?')
                    fact = f"User's {rel_type} is {rel_name}"
                    memory.learn(fact)
                    logger.info(f"Auto-remembered: {fact}")
                elif category == "general" and len(groups) >= 1:
                    fact = groups[-1].strip().rstrip('.!?')
                    if len(fact) > 5:
                        memory.learn(fact)
                        logger.info(f"Auto-remembered: {fact}")
                elif len(groups) >= 1:
                    fact = f"User's {category}: {groups[-1].strip().rstrip('.!?')}"
                    memory.learn(fact)
                    logger.info(f"Auto-remembered: {fact}")
                break

    async def run_jarvis():
        try:
            history = memory.data.get("conversations", [])
            memory.data["last_user_message"] = text
            error_ctx = memory.get_recent_errors(3)
            mem_ctx = memory.get_context(max_turns=0)
            result = orchestrator.process(text, history, memory.my_phone, error_context=error_ctx, memory_context=mem_ctx)

            _auto_remember(text)

            if result["type"] == "rate_limit":
                await message.reply_text(
                    "⏳ Gemini API busy — waiting 30s and will retry automatically.\n"
                    "Agar phir bhi fail hue toh /stop karke dobara try karo."
                )
                await asyncio.sleep(35)
                result = orchestrator.process(text, history, memory.my_phone, error_context=error_ctx, memory_context=mem_ctx)
                if result["type"] == "rate_limit":
                    await message.reply_text("❌ API still busy. Please try again after a minute.")
                    return

            if result["type"] == "chat":
                response = result["text"]
                # Streaming effect: send initial message then edit with full response
                if len(response) > 200:
                    # Send first part, then edit with full
                    preview = response[:100] + "..."
                    sent_msg = await context.bot.send_message(chat_id=chat_id, text=preview)
                    await asyncio.sleep(0.5)
                    try:
                        if len(response) > 4000:
                            await sent_msg.edit_text(response[:4000])
                            for i in range(4000, len(response), 4000):
                                await context.bot.send_message(chat_id=chat_id, text=response[i:i+4000])
                        else:
                            await sent_msg.edit_text(response)
                    except Exception:
                        # Fallback: just send normally 
                        pass
                else:
                    if len(response) > 4000:
                        for i in range(0, len(response), 4000):
                            await context.bot.send_message(chat_id=chat_id, text=response[i:i+4000])
                    else:
                        await message.reply_text(response)
                memory.add(text, response)

            elif result["type"] == "plan":
                steps = result.get("steps", [])

                if len(steps) > 1:
                    step_list = "\n".join(
                        f"  {i}. {s.get('description', s.get('tool', ''))}"
                        for i, s in enumerate(steps, 1)
                    )
                    await send_status(f"🧠 Plan:\n{step_list}")
                    await asyncio.sleep(0.3)

                response = await executor.execute_plan(result, send_status, chat_id=chat_id)

                if response:
                    chunks = [response[i:i+4000] for i in range(0, len(response), 4000)]
                    for chunk in chunks:
                        await safe_send(chunk)

                memory.add(text, response or "Done")

                # Log task completion
                memory._log_activity("task_complete")

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"JARVIS error: {e}")
            await send_status(f"⚠️ Something went wrong: {str(e)[:200]}")

    task = asyncio.create_task(run_jarvis())
    active_tasks[chat_id] = task


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle photo/document messages — analyze with Gemini Vision."""
    if not update.effective_user or update.effective_user.id != ALLOWED_USER_ID:
        return

    chat_id = update.effective_chat.id if update.effective_chat else 0
    message = update.message
    if not message:
        return

    msg_id = message.message_id
    if msg_id in processed_msg_ids:
        return
    processed_msg_ids.append(msg_id)

    _check_auto_lock()
    if bot_locked:
        await message.reply_text(
            "🔒 *JARVIS is LOCKED*\n\n🔑 Enter your PIN to unlock first.",
            parse_mode="Markdown"
        )
        return

    global last_activity_time
    last_activity_time = _time.time()

    await context.bot.send_chat_action(chat_id=chat_id, action=constants.ChatAction.TYPING)

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        from google.genai import types as gtypes

        caption = message.caption or ""

        if message.photo:
            photo = message.photo[-1]
            file = await photo.get_file()
            img_path = TEMP_DIR / "jarvis_img.jpg"
            await file.download_to_drive(img_path)
            mime = "image/jpeg"
            file_path = img_path
            user_prompt = caption if caption else "Describe this image in detail. Extract any text visible. If it's a screenshot, explain what's shown. If it's a chart/graph, describe the data."
        elif message.document:
            doc = message.document
            file = await doc.get_file()
            file_path = TEMP_DIR / (doc.file_name or "jarvis_doc")
            await file.download_to_drive(file_path)
            ext = file_path.suffix.lower()
            mime_map = {
                ".pdf": "application/pdf", ".txt": "text/plain",
                ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".webp": "image/webp",
            }
            mime = mime_map.get(ext, "text/plain")
            user_prompt = caption if caption else f"Analyze this {ext.replace('.','').upper()} file. Summarize key content, extract important info, and highlight main points."
        else:
            await message.reply_text("⚠️ Could not read the file.")
            return

        await message.reply_text("🔍 Analyzing...")

        uploaded = client.files.upload(file=str(file_path), config={"mime_type": mime})
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                gtypes.Content(
                    role="user",
                    parts=[
                        gtypes.Part.from_uri(file_uri=uploaded.uri or "", mime_type=mime),
                        gtypes.Part(text=user_prompt),
                    ]
                )
            ]
        )
        response = (resp.text or "").strip()
        if not response:
            response = "Could not analyze the content — empty response from AI."

        memory.add(f"[media] {caption or 'analyze'}", response[:300])
        for i in range(0, len(response), 4000):
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"🔍 *Analysis:*\n\n{response[i:i+4000]}" if i == 0 else response[i:i+4000],
                parse_mode="Markdown"
            )

    except Exception as e:
        if message:
            await message.reply_text(f"⚠️ Analysis failed: {e}")

# ────────────────────────────────────────────────
# DAILY MORNING BRIEFING 2.0
# ────────────────────────────────────────────────

async def _get_motivational_quote() -> str:
    """Get a motivational quote from ZenQuotes API."""
    import urllib.request, json
    try:
        req = urllib.request.Request("https://zenquotes.io/api/random", headers={"User-Agent": "JARVIS/3.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read())
        if data and len(data) > 0:
            return f'_{data[0]["q"]}_\n— {data[0]["a"]}'
    except Exception:
        pass
    return "_\"The only way to do great work is to love what you do.\"_\n— Steve Jobs"


async def daily_briefing(app):
    """Auto-send a morning briefing at customizable time (IST)."""
    import datetime as dt
    await asyncio.sleep(10)
    logger.info("📅 Daily briefing 2.0 task started.")
    last_briefing_day = None

    while True:
        try:
            now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))  # IST
            today = now.date()

            briefing_hour = memory.prefs.get("briefing_hour", 7)
            briefing_minute = memory.prefs.get("briefing_minute", 0)

            if now.hour == briefing_hour and now.minute >= briefing_minute and now.minute < briefing_minute + 5 and last_briefing_day != today:
                last_briefing_day = today
                logger.info("📅 Sending daily briefing 2.0...")

                from tools.web_apis import get_weather, get_news
                from tools.calendar_tool import list_events

                user_city = memory.prefs.get("city", "Mumbai")
                try:
                    weather = get_weather(user_city)
                except Exception:
                    weather = "Weather unavailable"
                try:
                    news = get_news("India technology business")
                    news_short = "\n".join(news.split("\n")[:8])
                except Exception:
                    news_short = "News unavailable"
                try:
                    cal = list_events(1)
                except Exception:
                    cal = "Calendar unavailable"

                # Get motivational quote
                quote = await _get_motivational_quote()

                # Get pending reminders count
                try:
                    all_reminders = reminders_tool.list_reminders(ALLOWED_USER_ID)
                    reminder_count = all_reminders.count("•") if all_reminders else 0
                except Exception:
                    reminder_count = 0

                # Get yesterday's activity
                yesterday = (today - dt.timedelta(days=1)).strftime("%Y-%m-%d")
                yesterday_activity = memory.activity.get("daily", {}).get(yesterday, {})
                yesterday_msgs = yesterday_activity.get("messages", 0)
                yesterday_tasks = yesterday_activity.get("tasks_completed", 0)

                greeting = f"Good morning, {memory.my_name}! ☀️"
                briefing = (
                    f"🌅 *{greeting}*\n"
                    f"📅 *{today.strftime('%A, %d %B %Y')}*\n\n"
                    f"💡 *Quote of the Day:*\n{quote}\n\n"
                    f"🌤️ *Weather — {user_city}:*\n{weather}\n\n"
                    f"📅 *Today's Calendar:*\n{cal}\n\n"
                    f"⏰ Pending reminders: {reminder_count}\n\n"
                    f"📰 *Top News:*\n{news_short}\n\n"
                    f"📊 *Yesterday:* {yesterday_msgs} messages, {yesterday_tasks} tasks\n\n"
                    f"_Have a great day! Type /help to see what I can do._ 🚀"
                )

                await app.bot.send_message(
                    chat_id=ALLOWED_USER_ID,
                    text=briefing[:4000],
                    parse_mode="Markdown"
                )

            await asyncio.sleep(60)
        except Exception as e:
            logger.warning(f"Briefing error: {e}")
            await asyncio.sleep(60)


# ────────────────────────────────────────────────
# MAIN
# ────────────────────────────────────────────────

# ────────────────────────────────────────────────
# 🔒 LOCK/UNLOCK COMMANDS
# ────────────────────────────────────────────────

async def handle_lock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /lock command — instantly lock JARVIS."""
    if not update.effective_user or update.effective_user.id != ALLOWED_USER_ID:
        return
    _lock()
    await update.message.reply_text(
        "🔒 *JARVIS Locked!*\n\n"
        "Bot is now secure. No commands will work until you unlock.\n\n"
        "🔑 Send your PIN to unlock.",
        parse_mode="Markdown"
    )

async def handle_setpin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /setpin <new_pin> — change the security PIN."""
    if not update.effective_user or update.effective_user.id != ALLOWED_USER_ID:
        return
    if bot_locked:
        await update.message.reply_text("🔒 Unlock first before changing PIN.")
        return
    args = (update.message.text or "").split()
    if len(args) < 2 or len(args[1]) < 4:
        await update.message.reply_text(
            "Usage: `/setpin 5678`\n\nPIN must be at least 4 characters.",
            parse_mode="Markdown"
        )
        return
    new_pin = args[1]
    _set_pin(new_pin)
    await update.message.reply_text(
        f"✅ *PIN Updated!*\n\n"
        f"New PIN set successfully. Use /lock to lock JARVIS.",
        parse_mode="Markdown"
    )


async def send_briefing_now(update, context):
    """Handle /briefing command — send on-demand daily briefing."""
    from telegram import constants as tc
    import datetime as dt
    if update.effective_user.id != ALLOWED_USER_ID:
        return
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action=tc.ChatAction.TYPING)
    from tools.web_apis import get_weather, get_news
    from tools.calendar_tool import list_events
    try:
        user_city = memory.prefs.get("city", "Mumbai")
        today = dt.date.today()
        weather = get_weather(user_city)
        news_short = "\n".join(get_news("India technology").split("\n")[:8])
        cal = list_events(1)
        date_str = today.strftime("%A, %d %B %Y")
        quote = await _get_motivational_quote()

        briefing = (
            f"🌅 *Good day, {memory.my_name}!*\n"
            f"📅 *{date_str}*\n\n"
            f"💡 *Quote:*\n{quote}\n\n"
            f"🌤️ *Weather — {user_city}:*\n{weather}\n\n"
            f"📅 *Calendar Today:*\n{cal}\n\n"
            f"📰 *Top News:*\n{news_short}"
        )
        await context.bot.send_message(
            chat_id=chat_id, text=briefing[:4000], parse_mode="Markdown"
        )
    except Exception as e:
        await update.message.reply_text(f"⚠️ Briefing error: {e}")

def main():
    print("=" * 50)
    print("  JARVIS 3.0 — Advanced AI Agent")
    print("=" * 50)
    print(f"  Model: {GEMINI_MODEL}")
    print(f"  User: {ALLOWED_USER_ID}")
    print(f"  Memory: {len(memory.data.get('conversations', []))} conversations loaded")
    print(f"  Facts: {len(memory.prefs.get('learned', []))} facts known")
    print(f"  Skills: {len(executor.brain._memory.get('learned_skills', []))} self-learned")
    print(f"  Reminders: active background checker")
    print(f"  Pomodoro: active background checker")
    print(f"  Briefing: {memory.prefs.get('briefing_hour', 7):02d}:{memory.prefs.get('briefing_minute', 0):02d} IST")
    print("=" * 50)

    app = (
        ApplicationBuilder()
        .token(TELEGRAM_TOKEN)
        .read_timeout(60)
        .write_timeout(60)
        .connect_timeout(30)
        .build()
    )

    # Security commands
    app.add_handler(CommandHandler("lock", handle_lock))
    app.add_handler(CommandHandler("setpin", handle_setpin))
    # All commands route through handle_message
    for cmd in ["reset", "memory", "reminders", "help", "stop", "skills", "brain",
                 "status", "mood", "export", "habits", "pomodoro", "actions", "setbriefing"]:
        app.add_handler(CommandHandler(cmd, handle_message))
    app.add_handler(CommandHandler("briefing", send_briefing_now))
    # Inline keyboard callback
    app.add_handler(CallbackQueryHandler(handle_callback_query))
    # Media handlers
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_photo))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, handle_message))
    app.add_handler(MessageHandler(filters.ALL & ~filters.PHOTO & ~filters.Document.ALL, handle_message))

    # Error handler
    async def error_handler(update, context):
        error = context.error
        if error and "Conflict" in str(error):
            pass
        elif error and "Timed out" in str(error):
            logger.warning(f"Timeout: {error}")
        else:
            logger.error(f"Telegram error: {error}")

    app.add_error_handler(error_handler)

    # Background tasks
    async def post_init(application):
        import asyncio
        loop = asyncio.get_running_loop()
        loop.create_task(reminder_checker(application))
        loop.create_task(daily_briefing(application))

    app.post_init = post_init

    app.run_polling(
        drop_pending_updates=True,
        allowed_updates=Update.ALL_TYPES
    )
if __name__ == "__main__":
    main()

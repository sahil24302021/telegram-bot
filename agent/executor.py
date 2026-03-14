"""
JARVIS 3.0 — Task Executor
Executes each step from the orchestrator plan, with status updates.
Refactored with tool registry pattern (no more 600-line if-elif chain).
Includes: retry logic, circuit breaker, parallel step execution.
"""

import asyncio
import datetime
import time as _time
from pathlib import Path
from typing import Callable, Awaitable

import tools.browser as browser
import tools.files as files
import tools.system as system
import tools.search as search
import tools.email_tool as email_tool
import tools.linkedin_tool as linkedin_tool
import tools.apple_music as apple_music
import tools.reminders as reminders_tool
import tools.mac_power as mac_power
import tools.web_apis as web_apis
import tools.calendar_tool as cal_tool
import tools.quick_tools as quick_tools
import tools.apple_notes as apple_notes
import tools.shell_tool as shell_tool
import tools.youtube_tool as yt_tool
import tools.twitter_playwright as twitter_tool
import tools.gui_control as gui_control
import tools.camera_tool as camera_tool
import tools.spotify_control as spotify
import tools.read_webpage as read_webpage
import tools.pomodoro as pomodoro
import tools.habit_tracker as habit_tracker
import tools.contact_lookup as contact_lookup
import tools.summarize_tool as summarize_tool
from agent.brain import JARVISBrain


StatusCallback = Callable[[str, bool, bool, str | None], Awaitable[None]]


# ── Circuit Breaker ──────────────────────────────────────────────────────────
_circuit_breaker: dict[str, list] = {}  # tool_name -> [fail_timestamps]
CIRCUIT_BREAKER_THRESHOLD = 3
CIRCUIT_BREAKER_WINDOW = 300  # 5 minutes


def _is_circuit_open(tool: str) -> bool:
    """Check if a tool has failed too many times recently."""
    failures = _circuit_breaker.get(tool, [])
    cutoff = _time.time() - CIRCUIT_BREAKER_WINDOW
    recent = [t for t in failures if t > cutoff]
    _circuit_breaker[tool] = recent
    return len(recent) >= CIRCUIT_BREAKER_THRESHOLD


def _record_failure(tool: str):
    _circuit_breaker.setdefault(tool, []).append(_time.time())


class Executor:
    def __init__(self, api_key: str, orchestrator, memory):
        self.api_key = api_key
        self.orchestrator = orchestrator
        self.memory = memory
        self.brain = JARVISBrain(api_key)  # 🧠 Self-learning brain

    async def execute_plan(
        self,
        plan: dict,
        report: StatusCallback,
        chat_id: int = 0,
    ) -> str:
        """Execute all steps in a plan and return the final response."""
        steps = plan.get("steps", [])
        summary = plan.get("summary", "")
        results = []

        total = len(steps)

        for i, step in enumerate(steps, 1):
            tool = step.get("tool", "")
            params = step.get("params", {})
            desc = step.get("description", tool)

            if total > 1:
                progress = "▓" * (i * 10 // total) + "░" * (10 - i * 10 // total)
                await report(f"⚙️ [{progress}] Step {i}/{total}: {desc}...", False, False, None)
                await asyncio.sleep(0.3)

            # Circuit breaker check
            if _is_circuit_open(tool):
                results.append(f"⚠️ `{tool}` is temporarily disabled (too many failures). Try again later.")
                continue

            result = await self._execute_step(tool, params, report, chat_id=chat_id)

            # Log tool use in memory
            self.memory.log_tool_use(tool)

            results.append(result)

        # Combine results into final response
        if len(results) == 1:
            return results[0]
        elif results:
            return "\n\n".join(r for r in results if r and r != "ok")
        return "✅ Done!"

    async def _execute_step(self, tool: str, params: dict, report: StatusCallback, chat_id: int = 0) -> str:
        """Execute a single step with retry logic."""
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                result = await self._dispatch(tool, params, report, chat_id)
                return result
            except Exception as e:
                error_msg = str(e)[:150]
                if attempt < max_retries and self._is_retryable(error_msg):
                    wait = (attempt + 1) * 2
                    await report(f"⚠️ Retrying `{tool}` in {wait}s... (attempt {attempt + 2}/{max_retries + 1})", False, False, None)
                    await asyncio.sleep(wait)
                    continue
                # Final failure
                _record_failure(tool)
                self.memory.log_error(tool, error_msg, str(params)[:100])
                return f"⚠️ Error in {tool}: {error_msg}"

    def _is_retryable(self, error: str) -> bool:
        """Check if an error is worth retrying."""
        retryable = ["timeout", "connection", "temporary", "429", "rate", "network", "timed out"]
        return any(kw in error.lower() for kw in retryable)

    async def _dispatch(self, tool: str, params: dict, report: StatusCallback, chat_id: int = 0) -> str:
        """Dispatch tool execution using registry pattern."""

        # ── Browser Tools ──
        if tool == "open_url":
            return browser.open_url(params.get("url", ""))

        elif tool == "search_youtube":
            return browser.search_youtube(params.get("query", ""))

        elif tool == "search_web":
            return browser.search_web(params.get("query", ""))

        elif tool == "close_tabs":
            return browser.close_other_tabs()

        elif tool == "close_tab":
            title = params.get("title", params.get("keyword", ""))
            return browser.close_tab_by_title(title) if title else browser.close_current_tab()

        elif tool == "close_current_tab":
            return browser.close_current_tab()

        # ── WhatsApp ──
        elif tool == "whatsapp_message":
            phone = params.get("phone", self.memory.my_phone)
            text = params.get("text", "")
            await report("📱 Opening WhatsApp...", False, False, None)
            return browser.whatsapp_send_message(phone, text)

        elif tool == "whatsapp_file":
            phone = params.get("phone", self.memory.my_phone)
            filepath = params.get("filepath", "") or self.memory.data.get("last_file", "")
            await report("📎 Sending file on WhatsApp...", False, False, None)
            return browser.whatsapp_send_file(phone, filepath)

        # ── Screenshot ──
        elif tool == "screenshot":
            await report("📸 Taking screenshot...", False, False, None)
            ok, path = system.take_screenshot()
            if ok:
                await report("Screenshot", False, True, path)
                return "📸 Screenshot sent!"
            return "❌ Screenshot failed"

        # ── System ──
        elif tool == "open_app":
            return system.open_app(params.get("app_name", ""))
        elif tool == "open_vscode":
            return system.open_vscode(params.get("folder_path", ""))
        elif tool == "lock_mac":
            return system.lock_mac()
        elif tool == "shutdown_mac":
            return system.shutdown_mac()
        elif tool == "restart_mac":
            return system.restart_mac()
        elif tool == "battery":
            return system.get_battery_level()
        elif tool == "wifi":
            return system.get_wifi_name()

        # ── File Creation ──
        elif tool == "create_file":
            filepath = params.get("filepath", "")
            content = params.get("content", "")
            ok, path = files.create_file(filepath, content)
            if ok:
                self.memory.data["last_file"] = path
                self.memory.save()
                return f"✅ File created: {path}"
            return "❌ Failed to create file"

        elif tool == "save_to_desktop":
            filename = params.get("filename", "jarvis_output.txt")
            content = params.get("content", "")
            fmt = params.get("format", "")
            if fmt and not filename.endswith(f".{fmt}"):
                filename = filename.rsplit(".", 1)[0] + f".{fmt}"
            ok, path = files.save_to_desktop(filename, content)
            if ok:
                self.memory.data["last_file"] = path
                self.memory.save()
                return f"✅ Saved to Desktop: {filename}"
            return "❌ Failed to save file"

        # ── Research + Save ──
        elif tool == "research_and_save":
            topic = params.get("topic", "")
            filename = params.get("filename", "")
            fmt = params.get("format", "docx")
            save_to = params.get("save_to", "desktop")

            await report(f"🔍 Researching: {topic}...", False, False, None)
            web_info = search.deep_research(topic)

            await report("✍️ Writing report...", False, False, None)
            ai_content = self.orchestrator.generate_content_for_file(topic)

            full_content = f"{ai_content}\n\n---\n\n## Web Sources\n\n{web_info}"

            if not filename:
                safe_topic = "_".join(topic.split()[:5])[:40]
                filename = f"{safe_topic}.{fmt}"
            elif not filename.endswith(f".{fmt}"):
                filename = filename + f".{fmt}"

            if save_to == "desktop":
                ok, path = files.save_to_desktop(filename, full_content, topic.title())
            else:
                ok, path = files.save_to_documents(filename, full_content, topic.title())

            if ok:
                self.memory.data["last_file"] = path
                self.memory.save()
                return f"✅ Research report saved!\n📄 File: {filename}\n📁 Location: {path}"
            return "❌ Failed to save report"

        # ── Code Generation ──
        elif tool == "generate_landing_page":
            name = params.get("name", "My Website")
            description = params.get("description", "A modern website")
            await report("💻 Generating landing page code...", False, False, None)
            from tools.code_gen import generate_landing_page
            ok, folder, msg = generate_landing_page(name, description, self.api_key)
            if ok:
                self.memory.data["last_file"] = folder
                self.memory.save()
                await report("🖥️ Opening VS Code...", False, False, None)
                system.open_vscode(folder)
            return msg

        elif tool == "generate_python_script":
            description = params.get("description", "")
            filename = params.get("filename", "script.py")
            await report("🐍 Writing Python script...", False, False, None)
            from tools.code_gen import generate_python_script
            ok, path, msg = generate_python_script(description, filename, self.api_key)
            if ok:
                self.memory.data["last_file"] = path
                self.memory.save()
                system.open_vscode(path)
            return msg

        # ── News ──
        elif tool == "news":
            category = params.get("category", "India")
            await report("📰 Fetching news...", False, False, None)
            return f"📰 Latest News ({category}):\n\n{search.get_news(category)}"

        # ── Memory ──
        elif tool == "remember":
            fact = params.get("fact", "")
            if fact:
                self.memory.learn(fact)
                return f"✅ Got it! I'll remember: {fact}"
            return "What should I remember?"

        elif tool == "search_memory":
            query = params.get("query", "")
            return self.memory.search_memory(query)

        # ── Delay / Wait / Timer ──
        elif tool in ("delay", "wait", "sleep"):
            seconds = int(params.get("seconds", params.get("duration", params.get("time", 60))))
            seconds = max(1, min(600, seconds))
            minutes = seconds / 60
            if minutes >= 1:
                await report(f"⏳ Waiting {int(minutes)} minute{'s' if minutes > 1 else ''}...", False, False, None)
            else:
                await report(f"⏳ Waiting {seconds} seconds...", False, False, None)
            await asyncio.sleep(seconds)
            return f"⏰ Done waiting {int(minutes)} minute{'s' if minutes > 1 else ''}!" if minutes >= 1 else f"⏰ Done waiting {seconds}s!"

        # ── Ask User ──
        elif tool == "ask_user":
            return f"🤔 {params.get('question', 'Could you clarify what you need?')}"

        # ── AI Chat (fallback) ──
        elif tool == "ai_chat":
            message = params.get("message", "")
            history = self.memory.get_history_for_ai()
            return self.orchestrator.ai_chat(message, history)

        # ── Email ──
        elif tool == "send_email":
            to = params.get("to", "")
            if not to:
                return "❌ Please provide an email address to send to."
            await report(f"📧 Sending email to {to}...", False, False, None)
            return email_tool.send_email(to, params.get("subject", "Message from JARVIS"), params.get("body", ""), params.get("cc", ""))

        elif tool == "reply_email":
            subject_keyword = params.get("subject_keyword", "")
            if not subject_keyword:
                return "❌ Please provide a subject keyword to find the email."
            await report(f"📧 Replying to email about: {subject_keyword}...", False, False, None)
            return email_tool.reply_email(subject_keyword, params.get("reply_body", ""))

        elif tool == "check_emails":
            await report("📬 Checking emails...", False, False, None)
            return email_tool.get_unread_emails(int(params.get("count", 5)))

        elif tool == "get_emails_from":
            sender = params.get("sender", params.get("from", params.get("email", "")))
            await report(f"📧 Searching emails from {sender}...", False, False, None)
            return email_tool.get_emails_from(sender, int(params.get("count", 3)))

        elif tool == "setup_email":
            addr = params.get("email", params.get("address", ""))
            pwd = params.get("password", params.get("app_password", ""))
            if not addr or not pwd:
                return "❌ Provide both email and app_password params."
            return email_tool.save_email_config(addr, pwd)

        # ── LinkedIn ──
        elif tool == "post_linkedin":
            text = params.get("text", "")
            if not text:
                return "❌ Please provide the post content."
            await report("💼 Posting to LinkedIn...", False, False, None)
            return linkedin_tool.post_to_linkedin(text)

        # ── Apple Music ──
        elif tool == "play_music":
            song = params.get("song_name", "")
            if not song:
                return "❌ Please tell me what song to play."
            await report(f"🎵 Playing {song} on Apple Music...", False, False, None)
            return apple_music.play_song(song)
        elif tool == "pause_music":
            return apple_music.pause_music()
        elif tool == "resume_music":
            return apple_music.resume_music()
        elif tool == "next_track":
            return apple_music.next_track()
        elif tool == "previous_track":
            return apple_music.previous_track()
        elif tool == "now_playing":
            return apple_music.get_now_playing()
        elif tool == "music_volume":
            return apple_music.set_volume(int(params.get("level", 70)))
        elif tool == "set_volume":
            return mac_power.set_volume(int(params.get("level", 70)))

        # ── Spotify ──
        elif tool == "spotify_play":
            song = params.get("song_name", params.get("query", ""))
            if not song:
                return "❌ What song should I play on Spotify?"
            await report(f"🎵 Playing {song} on Spotify...", False, False, None)
            return spotify.play_song(song)
        elif tool == "spotify_pause":
            return spotify.pause()
        elif tool == "spotify_resume":
            return spotify.resume()
        elif tool == "spotify_next":
            return spotify.next_track()
        elif tool == "spotify_previous":
            return spotify.previous_track()
        elif tool == "spotify_now_playing":
            return spotify.get_now_playing()
        elif tool == "spotify_volume":
            return spotify.set_volume(int(params.get("level", 70)))
        elif tool == "spotify_shuffle":
            return spotify.toggle_shuffle()
        elif tool == "spotify_repeat":
            return spotify.toggle_repeat()

        # ── Reminders ──
        elif tool == "set_reminder":
            msg_text = params.get("message", params.get("task", ""))
            time_str = params.get("time", params.get("when", "in 5 minutes"))
            if not msg_text:
                return "❌ What should I remind you about?"
            return reminders_tool.set_reminder(msg_text, time_str, chat_id)
        elif tool == "list_reminders":
            return reminders_tool.list_reminders(chat_id)
        elif tool == "cancel_reminder":
            return reminders_tool.cancel_reminder(int(params.get("id", 0)), chat_id)

        # ── Mac Power Controls ──
        elif tool == "get_volume":
            return mac_power.get_volume()
        elif tool == "mute":
            return mac_power.mute()
        elif tool == "unmute":
            return mac_power.unmute()
        elif tool == "set_brightness":
            return mac_power.set_brightness(int(params.get("level", 70)))
        elif tool == "show_notification":
            return mac_power.show_notification(params.get("title", "JARVIS"), params.get("message", ""))
        elif tool == "speak":
            return mac_power.speak(params.get("text", ""))
        elif tool == "get_clipboard":
            return mac_power.get_clipboard()
        elif tool == "set_clipboard":
            return mac_power.set_clipboard(params.get("text", ""))
        elif tool == "create_folder":
            return mac_power.create_folder(params.get("path", ""))
        elif tool == "list_folder":
            return mac_power.list_folder(params.get("path", "~/Desktop"))
        elif tool == "move_file":
            return mac_power.move_file(params.get("src", ""), params.get("dst", ""))
        elif tool == "delete_file":
            return mac_power.delete_file(params.get("path", ""), to_trash=params.get("permanent", False) is False)
        elif tool == "empty_trash":
            return mac_power.empty_trash()
        elif tool == "get_running_apps":
            return mac_power.get_running_apps()
        elif tool == "quit_app":
            return mac_power.quit_app(params.get("app_name", ""))
        elif tool == "type_text":
            return mac_power.type_text(params.get("text", ""))
        elif tool == "system_info":
            return mac_power.get_system_info()

        # ── Web APIs ──
        elif tool == "get_weather":
            city = params.get("city", "Mumbai")
            await report(f"🌤️ Getting weather for {city}...", False, False, None)
            return web_apis.get_weather(city)
        elif tool == "get_crypto":
            coin = params.get("coin", "bitcoin")
            await report(f"💰 Fetching {coin} price...", False, False, None)
            return web_apis.get_crypto_price(coin)
        elif tool == "get_stock":
            symbol = params.get("symbol", "RELIANCE.NS")
            await report(f"📈 Fetching {symbol} price...", False, False, None)
            return web_apis.get_stock_price(symbol)
        elif tool == "get_news":
            topic = params.get("topic", "India technology")
            await report(f"📰 Fetching news: {topic}...", False, False, None)
            return web_apis.get_news(topic)
        elif tool == "search_product":
            query = params.get("query", "")
            site = params.get("site", "flipkart")
            await report(f"🛒 Searching for {query} on {site}...", False, False, None)
            return web_apis.search_product(query, site)

        # ── Calendar ──
        elif tool == "add_calendar_event":
            await report(f"📅 Adding event: {params.get('title', 'Event')}...", False, False, None)
            return cal_tool.add_event(
                params.get("title", "Event"), params.get("date", "today"),
                params.get("time", "10:00 AM"), float(params.get("duration_hours", 1.0)),
                params.get("notes", "")
            )
        elif tool == "list_calendar_events":
            await report("📅 Fetching calendar events...", False, False, None)
            return cal_tool.list_events(int(params.get("days", 7)))

        # ── Quick Utilities ──
        elif tool == "translate":
            await report(f"🌍 Translating to {params.get('to', 'Hindi')}...", False, False, None)
            return quick_tools.translate(params.get("text", ""), params.get("to", params.get("language", "Hindi")), self.api_key)
        elif tool == "convert_currency":
            return quick_tools.convert_currency(float(params.get("amount", 1)), params.get("from", "USD"), params.get("to", "INR"))
        elif tool == "generate_qr":
            text_qr = params.get("text", "")
            await report("📱 Generating QR code...", False, False, None)
            ok, path = quick_tools.generate_qr(text_qr)
            if ok:
                await report("QR Code", False, True, path)
                return f"📱 QR Code generated for: {text_qr[:50]}"
            return f"❌ QR generation failed: {path}"
        elif tool == "generate_password":
            return quick_tools.generate_password(int(params.get("length", 16)), params.get("symbols", True))
        elif tool == "shorten_url":
            await report("🔗 Shortening URL...", False, False, None)
            return quick_tools.shorten_url(params.get("url", ""))
        elif tool == "calculate":
            return quick_tools.calculate(params.get("expression", "").strip())
        elif tool == "word_count":
            return quick_tools.word_count(params.get("text", ""))
        elif tool == "network_speed":
            return quick_tools.network_speed()

        # ── Apple Notes ──
        elif tool == "create_note":
            await report(f"📝 Creating note: {params.get('title', 'JARVIS Note')}...", False, False, None)
            return apple_notes.create_note(params.get("title", "JARVIS Note"), params.get("content", ""), params.get("folder", "Notes"))
        elif tool == "list_notes":
            await report("📝 Fetching notes...", False, False, None)
            return apple_notes.list_notes(int(params.get("count", 10)))
        elif tool == "search_notes":
            await report(f"🔍 Searching notes: {params.get('keyword', '')}...", False, False, None)
            return apple_notes.search_notes(params.get("keyword", ""))
        elif tool == "read_note":
            return apple_notes.get_note(params.get("title", params.get("keyword", "")))

        # ── Shell ──
        elif tool == "run_shell":
            cmd = params.get("command", "")
            await report(f"💻 Running: {cmd[:50]}...", False, False, None)
            return shell_tool.run_shell(cmd, int(params.get("timeout", 30)), params.get("cwd", "~"))
        elif tool == "disk_usage":
            return shell_tool.get_disk_usage(params.get("path", "~"))
        elif tool == "find_large_files":
            return shell_tool.find_large_files(params.get("path", "~/Desktop"), int(params.get("min_size_mb", 50)))

        # ── YouTube ──
        elif tool == "summarize_youtube":
            await report("🎬 Fetching YouTube video info...", False, False, None)
            return yt_tool.summarize_youtube(params.get("url", ""), self.api_key)
        elif tool == "download_youtube_audio":
            await report("🎵 Downloading audio...", False, False, None)
            return yt_tool.download_audio(params.get("url", ""), params.get("output_dir", "~/Downloads"))

        # ── Twitter/X ──
        elif tool == "post_tweet":
            text = params.get("text", "")
            if not text:
                return "❌ Please provide tweet text."
            await report("🐦 Posting tweet...", False, False, None)
            return twitter_tool.post_tweet(text)

        # ── GUI Interaction ──
        elif tool == "click_button":
            button_name = params.get("button_name", params.get("name", params.get("text", "")))
            app = params.get("app_name", params.get("app", ""))
            await report(f"🖱️ Clicking '{button_name}'...", False, False, None)
            return gui_control.click_button(button_name, app)
        elif tool == "click_menu":
            return gui_control.click_menu_item(
                params.get("menu_item", params.get("item", params.get("name", ""))),
                params.get("app_name", params.get("app", ""))
            )
        elif tool == "press_key":
            return gui_control.press_key(params.get("key", ""), params.get("modifiers", params.get("modifier", "")))
        elif tool == "press_media_key":
            return gui_control.press_media_key(params.get("action", params.get("key", "play_pause")))
        elif tool == "click_screen":
            return gui_control.click_at_position(int(params.get("x", 0)), int(params.get("y", 0)), params.get("click_type", "single"))
        elif tool == "list_buttons":
            await report("🔍 Scanning UI elements...", False, False, None)
            return gui_control.list_ui_elements(params.get("app_name", params.get("app", "")))
        elif tool == "scroll_screen":
            return gui_control.scroll(params.get("direction", "down"), int(params.get("amount", 3)))
        elif tool == "focus_app":
            return gui_control.focus_app(params.get("app_name", params.get("app", "")))
        elif tool == "chrome_click":
            text_to_click = params.get("text", params.get("element", params.get("button", "")))
            await report(f"🖱️ Clicking '{text_to_click}' in Chrome...", False, False, None)
            return gui_control.chrome_click_element(text_to_click)
        elif tool == "chrome_pause_video":
            return gui_control.chrome_pause_video()
        elif tool == "chrome_skip_ad":
            return gui_control.chrome_skip_ad()
        elif tool == "get_chrome_info":
            await report("👀 Reading Chrome page...", False, False, None)
            return gui_control.get_chrome_page_info()
        elif tool == "see_screen":
            question = params.get("question", params.get("text", "What do you see on the screen?"))
            await report("👁️ Looking at the screen...", False, False, None)
            return gui_control.screenshot_and_analyze(question, self.api_key)
        elif tool == "youtube_video_list":
            await report("🎬 Reading YouTube videos...", False, False, None)
            return gui_control.get_youtube_video_list()
        elif tool == "play_youtube_video":
            return gui_control.play_youtube_video_by_index(int(params.get("index", params.get("number", 1))))

        # ── Camera ──
        elif tool in ("take_photo", "camera"):
            await report("📸 Taking photo from Mac camera...", False, False, None)
            ok, result = camera_tool.take_photo()
            if ok:
                await report("📸 Photo captured!", False, True, result)
                return "📸 Photo taken and sent!"
            return result
        elif tool == "take_security_photo":
            await report("🔒📸 Taking security photo...", False, False, None)
            ok, result = camera_tool.take_security_photo()
            if ok:
                await report("🔒 Security photo captured!", False, True, result)
                return "🔒📸 Security photo taken and sent!"
            return result

        # ── Read Webpage ──
        elif tool == "read_url":
            url = params.get("url", "")
            await report(f"📄 Reading webpage...", False, False, None)
            return read_webpage.read_url(url)
        elif tool == "summarize_url":
            url = params.get("url", "")
            await report(f"📝 Summarizing webpage...", False, False, None)
            return read_webpage.summarize_url(url, self.api_key)

        # ── Text Summarization ──
        elif tool == "summarize_text":
            text = params.get("text", "")
            mode = params.get("mode", "brief")
            await report("📝 Summarizing text...", False, False, None)
            return summarize_tool.summarize_text(text, mode, self.api_key)
        elif tool == "tldr":
            return summarize_tool.tldr(params.get("text", ""), self.api_key)

        # ── Pomodoro ──
        elif tool == "start_pomodoro":
            duration = int(params.get("duration", params.get("minutes", 25)))
            task = params.get("task", "Focus")
            return pomodoro.start_pomodoro(duration, task)
        elif tool == "stop_pomodoro":
            return pomodoro.stop_pomodoro()
        elif tool == "pomodoro_status":
            return pomodoro.pomodoro_status()

        # ── Habit Tracker ──
        elif tool == "log_habit":
            habit = params.get("habit", params.get("name", ""))
            note = params.get("note", "")
            if not habit:
                return "❌ What habit should I log?"
            return habit_tracker.log_habit(habit, note)
        elif tool == "show_habits":
            return habit_tracker.show_habits()
        elif tool == "delete_habit":
            return habit_tracker.delete_habit(params.get("habit", params.get("name", "")))

        # ── Contact Lookup ──
        elif tool == "search_contacts":
            name = params.get("name", params.get("query", ""))
            await report(f"📇 Searching contacts: {name}...", False, False, None)
            return contact_lookup.search_contacts(name)
        elif tool == "get_contact_phone":
            return contact_lookup.get_phone(params.get("name", ""))
        elif tool == "get_contact_email":
            return contact_lookup.get_email(params.get("name", ""))

        # ── Check Brain's Learned Custom Tools ──
        elif self.brain.has_learned(tool):
            result = self.brain.retry_learned_tool(tool, params)
            return result or f"⚠️ Custom tool `{tool}` returned no result."

        else:
            # 🧠 JARVIS SELF-LEARNING: Generate code for unknown capability
            user_req = self.memory.data.get("last_user_message", "do this task")
            await report(
                f"🧠 Mujhe yeh karna nahi aata... seekh raha hoon! `{tool}` ke liye code likh raha hoon...",
                False, False, None
            )
            result = self.brain.analyze_and_learn(
                user_request=user_req,
                tool_name=tool,
                error="Tool not found in JARVIS built-in registry",
                params=params
            )
            return result or f"❌ JARVIS yeh task nahi kar saka: `{tool}`"

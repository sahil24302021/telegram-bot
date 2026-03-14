"""
JARVIS 3.0 — Full Persistent Memory System
Stores all conversations, learns user preferences, provides rich context.
Includes: conversation summarization, error tracking, topic awareness,
mood tracking, fuzzy search, daily activity logs, conversation tagging.
"""

import json
import datetime
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MEMORY_FILE = BASE_DIR / "data" / "memory.json"
PREFS_FILE = BASE_DIR / "data" / "preferences.json"
ERRORS_FILE = BASE_DIR / "data" / "error_log.json"
ACTIVITY_FILE = BASE_DIR / "data" / "activity_log.json"


class Memory:
    def __init__(self):
        self.data = self._load(MEMORY_FILE)
        self.prefs = self._load(PREFS_FILE)
        self.errors = self._load(ERRORS_FILE)
        self.activity = self._load(ACTIVITY_FILE)

        self.data.setdefault("conversations", [])
        self.data.setdefault("topics_discussed", [])
        self.data.setdefault("last_file", None)
        self.data.setdefault("conversation_summary", "")
        self.data.setdefault("active_topic", "")
        self.data.setdefault("last_action", "")
        self.data.setdefault("failed_attempts", [])
        self.data.setdefault("mood_history", [])

        self.prefs.setdefault("phone", "+919934857789")
        self.prefs.setdefault("name", "Sahil")
        self.prefs.setdefault("learned", [])
        self.prefs.setdefault("preferences", {})
        self.prefs.setdefault("corrections", [])
        self.prefs.setdefault("briefing_hour", 7)
        self.prefs.setdefault("briefing_minute", 0)

        self.errors.setdefault("errors", [])
        self.errors.setdefault("total_errors", 0)

        self.activity.setdefault("daily", {})

    @property
    def my_phone(self) -> str:
        return self.prefs.get("phone", "+919934857789")

    @property
    def my_name(self) -> str:
        return self.prefs.get("name", "Sahil")

    def _load(self, path: Path) -> dict:
        if not path.is_file():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save(self):
        MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        MEMORY_FILE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False))
        PREFS_FILE.write_text(json.dumps(self.prefs, indent=2, ensure_ascii=False))
        ERRORS_FILE.write_text(json.dumps(self.errors, indent=2, ensure_ascii=False))
        ACTIVITY_FILE.write_text(json.dumps(self.activity, indent=2, ensure_ascii=False))

    # ── Conversation Management ──────────────────────────────────────────────

    def add(self, user_msg: str, ai_msg: str):
        tag = self._auto_tag(user_msg)
        mood = self._detect_mood(user_msg)

        entry = {
            "ts": datetime.datetime.now().isoformat(),
            "user": user_msg,
            "ai": ai_msg,
            "tag": tag,
            "mood": mood,
        }
        self.data["conversations"].append(entry)
        # Keep last 500 conversations with smart pruning
        self._smart_prune()

        # Track active topic from recent messages
        self._update_active_topic(user_msg)

        # Extract topics (improved keyword extraction)
        words = user_msg.lower().split()
        for w in words:
            if len(w) > 4 and w not in self.data["topics_discussed"]:
                self.data["topics_discussed"].append(w)
        self.data["topics_discussed"] = self.data["topics_discussed"][-200:]

        # Track mood
        if mood:
            self.data["mood_history"].append({
                "mood": mood,
                "ts": datetime.datetime.now().isoformat()[:16],
            })
            self.data["mood_history"] = self.data["mood_history"][-100:]

        # Auto-summarize every 20 conversations
        if len(self.data["conversations"]) % 20 == 0:
            self._auto_summarize()

        # Log daily activity
        self._log_activity("message")

        self.save()

    def _smart_prune(self):
        """Keep 500 conversations, but always preserve 'important' ones."""
        convos = self.data["conversations"]
        if len(convos) <= 500:
            return

        important = []
        routine = []
        for c in convos:
            # Keep if: has a learned fact, error mention, or is recent
            user_msg = c.get("user", "").lower()
            ai_msg = c.get("ai", "").lower()
            is_important = (
                any(kw in user_msg for kw in ["remember", "yaad", "my name", "birthday", "girlfriend", "important"])
                or any(kw in ai_msg for kw in ["remembered", "saved", "noted", "✅"])
                or c.get("tag") == "personal"
            )
            if is_important:
                important.append(c)
            else:
                routine.append(c)

        # Keep all important + latest routine entries
        keep_routine = 500 - len(important)
        if keep_routine < 100:
            keep_routine = 100
            important = important[-(500 - keep_routine):]
        self.data["conversations"] = important + routine[-keep_routine:]

    # ── Mood Detection ──────────────────────────────────────────────────────

    def _detect_mood(self, msg: str) -> str:
        """Simple keyword-based mood detection."""
        msg_l = msg.lower()
        mood_map = {
            "happy": ["happy", "khush", "great", "awesome", "amazing", "love", "haha", "lol", "😂", "❤️", "🥰", "😄", "good"],
            "sad": ["sad", "udaas", "dukhi", "lonely", "miss", "😢", "😞", "hurt", "pain", "cry"],
            "angry": ["angry", "gussa", "irritated", "frustrated", "wtf", "hate", "😡", "🤬", "annoyed"],
            "excited": ["excited", "woah", "omg", "yay", "let's go", "🔥", "🚀", "💪", "pumped", "hyped"],
            "stressed": ["stressed", "tension", "pressure", "overwhelmed", "anxious", "worried", "nervous"],
            "tired": ["tired", "thak", "sleepy", "exhausted", "neend", "bore", "bored"],
            "neutral": [],
        }
        for mood, keywords in mood_map.items():
            if any(kw in msg_l for kw in keywords):
                return mood
        return "neutral"

    def get_mood_summary(self) -> str:
        """Analyze mood patterns over recent conversations."""
        moods = self.data.get("mood_history", [])[-50:]
        if not moods:
            return "📊 Not enough data for mood analysis yet."

        counts = {}
        for m in moods:
            mood = m.get("mood", "neutral")
            counts[mood] = counts.get(mood, 0) + 1

        total = sum(counts.values())
        mood_emojis = {
            "happy": "😄", "sad": "😢", "angry": "😡", "excited": "🔥",
            "stressed": "😰", "tired": "😴", "neutral": "😐"
        }

        lines = ["📊 *Mood Analysis (last 50 conversations):*\n"]
        for mood, count in sorted(counts.items(), key=lambda x: -x[1]):
            pct = round(count / total * 100)
            bar = "▓" * (pct // 5) + "░" * (20 - pct // 5)
            emoji = mood_emojis.get(mood, "❓")
            lines.append(f"{emoji} {mood.title()}: {bar} {pct}%")

        dominant = max(counts, key=counts.get)
        lines.append(f"\n🎯 Dominant mood: *{dominant.title()}* {mood_emojis.get(dominant, '')}")

        return "\n".join(lines)

    # ── Conversation Tagging ─────────────────────────────────────────────────

    def _auto_tag(self, msg: str) -> str:
        """Auto-tag conversations by category."""
        msg_l = msg.lower()
        tag_map = {
            "music": ["play", "song", "music", "gaana", "baja", "pause", "resume", "track", "spotify"],
            "email": ["email", "mail", "inbox", "send mail", "reply"],
            "work": ["meeting", "deadline", "project", "task", "work", "office", "presentation"],
            "personal": ["girlfriend", "boyfriend", "friend", "family", "birthday", "love"],
            "system": ["volume", "brightness", "battery", "wifi", "screenshot", "lock", "restart"],
            "browser": ["open", "youtube", "search", "website", "chrome", "url"],
            "file": ["file", "folder", "document", "desktop", "save", "download"],
            "reminder": ["remind", "reminder", "yaad", "alarm", "timer"],
            "social": ["whatsapp", "linkedin", "twitter", "instagram", "post"],
            "shopping": ["buy", "order", "kharid", "flipkart", "amazon", "product"],
            "coding": ["code", "script", "python", "website", "debug", "error"],
        }
        for tag, keywords in tag_map.items():
            if any(kw in msg_l for kw in keywords):
                return tag
        return "general"

    # ── Activity Logging ─────────────────────────────────────────────────────

    def _log_activity(self, action: str):
        """Log activity for daily tracking."""
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        if today not in self.activity.get("daily", {}):
            self.activity["daily"][today] = {"messages": 0, "tools_used": [], "tasks_completed": 0}

        daily = self.activity["daily"][today]
        if action == "message":
            daily["messages"] = daily.get("messages", 0) + 1
        elif action.startswith("tool:"):
            tool_name = action.split(":", 1)[1]
            if tool_name not in daily.get("tools_used", []):
                daily["tools_used"].append(tool_name)
        elif action == "task_complete":
            daily["tasks_completed"] = daily.get("tasks_completed", 0) + 1

        # Keep only last 30 days
        dates = sorted(self.activity.get("daily", {}).keys())
        if len(dates) > 30:
            for old_date in dates[:-30]:
                self.activity["daily"].pop(old_date, None)

    def log_tool_use(self, tool_name: str):
        """Log a tool being used."""
        self._log_activity(f"tool:{tool_name}")

    def get_activity_summary(self, days: int = 1) -> str:
        """Get activity summary for the last N days."""
        lines = ["📊 *Activity Summary:*\n"]
        today = datetime.datetime.now()

        for i in range(days):
            date = (today - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
            daily = self.activity.get("daily", {}).get(date, {})

            if not daily:
                day_label = "Today" if i == 0 else "Yesterday" if i == 1 else date
                lines.append(f"📅 {day_label}: No activity")
                continue

            messages = daily.get("messages", 0)
            tools = daily.get("tools_used", [])
            tasks = daily.get("tasks_completed", 0)
            day_label = "Today" if i == 0 else "Yesterday" if i == 1 else date

            lines.append(f"📅 *{day_label}:*")
            lines.append(f"  💬 Messages: {messages}")
            lines.append(f"  🛠️ Tools used: {len(tools)} ({', '.join(tools[:5])}{'...' if len(tools) > 5 else ''})")
            lines.append(f"  ✅ Tasks: {tasks}")
            lines.append("")

        return "\n".join(lines)

    # ── Fuzzy Search ──────────────────────────────────────────────────────────

    def search_memory(self, query: str) -> str:
        """Fuzzy search across all stored facts and conversations."""
        results = []
        query_lower = query.lower().strip()
        query_words = set(query_lower.split())

        # Search learned facts
        for fact in self.prefs.get("learned", []):
            fact_lower = fact.lower()
            score = sum(1 for w in query_words if w in fact_lower)
            if score > 0 or query_lower in fact_lower:
                results.append(("fact", fact, score + (2 if query_lower in fact_lower else 0)))

        # Search stored data keys
        skip_keys = {"conversations", "topics_discussed", "last_file", "conversation_summary",
                     "active_topic", "last_action", "failed_attempts", "last_user_message",
                     "order_state", "mood_history", "last_created_file"}
        for key, val in self.data.items():
            if key in skip_keys or not isinstance(val, str):
                continue
            combined = f"{key} {val}".lower()
            score = sum(1 for w in query_words if w in combined)
            if score > 0 or query_lower in combined:
                results.append(("data", f"{key}: {val}", score + (2 if query_lower in combined else 0)))

        # Search recent conversations
        for conv in self.data.get("conversations", [])[-50:]:
            user_msg = conv.get("user", "")
            ai_msg = conv.get("ai", "")
            combined = f"{user_msg} {ai_msg}".lower()
            score = sum(1 for w in query_words if w in combined)
            if score >= 2 or query_lower in combined:
                ts = conv.get("ts", "")[:10]
                results.append(("conv", f"[{ts}] {user_msg[:80]}", score))

        if not results:
            return f"🔍 Nothing found for *{query}*"

        # Sort by relevance score
        results.sort(key=lambda x: -x[2])
        lines = [f"🔍 *Memory Search: {query}*\n"]
        for source, text, _ in results[:10]:
            emoji = {"fact": "📌", "data": "💾", "conv": "💬"}.get(source, "•")
            lines.append(f"{emoji} {text}")

        return "\n".join(lines)

    # ── Topic Tracking ────────────────────────────────────────────────────────

    def _update_active_topic(self, user_msg: str):
        """Track what the user is currently talking about."""
        msg_lower = user_msg.lower()
        topic_indicators = {
            "music": ["play", "song", "music", "gaana", "baja", "pause", "resume", "track", "spotify"],
            "email": ["email", "mail", "inbox", "send mail", "reply"],
            "whatsapp": ["whatsapp", "message", "msg"],
            "browser": ["open", "youtube", "search", "website", "chrome"],
            "file": ["file", "folder", "document", "desktop", "save"],
            "system": ["volume", "brightness", "battery", "wifi", "screenshot"],
            "reminder": ["remind", "reminder", "yaad", "alarm"],
            "calendar": ["calendar", "event", "meeting", "schedule"],
            "code": ["code", "script", "website", "python", "landing page"],
            "pomodoro": ["pomodoro", "focus", "timer", "work session"],
            "habits": ["habit", "streak", "track", "log habit"],
        }
        for topic, keywords in topic_indicators.items():
            if any(kw in msg_lower for kw in keywords):
                self.data["active_topic"] = topic
                break

    def _auto_summarize(self):
        """Create a summary of recent conversations for better context."""
        recent = self.data["conversations"][-20:]
        actions = []
        for entry in recent:
            user_msg = entry.get("user", "").lower()
            ai_msg = entry.get("ai", "")[:100]
            if any(kw in ai_msg.lower() for kw in ["✅", "played", "sent", "created", "opened"]):
                actions.append(f"{user_msg[:50]} → {ai_msg[:50]}")

        if actions:
            self.data["conversation_summary"] = "Recent actions: " + "; ".join(actions[-5:])

    # ── Learning System ──────────────────────────────────────────────────────

    def learn(self, fact: str):
        """Store a learned preference or fact about the user."""
        fact_lower = fact.lower()
        topic_keywords = ["girlfriend", "boyfriend", "wife", "husband", "name", "city", "age",
                         "job", "work", "college", "school", "favorite", "birthday", "phone",
                         "email", "address", "pet", "hobby", "brother", "sister", "mother",
                         "father", "friend", "crush", "ex", "boss", "company"]

        matched_topic = None
        for kw in topic_keywords:
            if kw in fact_lower:
                matched_topic = kw
                break

        if matched_topic:
            self.prefs["learned"] = [
                f for f in self.prefs["learned"]
                if matched_topic not in f.lower()
            ]
            self.data[matched_topic] = fact

        if fact not in self.prefs["learned"]:
            self.prefs["learned"].append(fact)
            self.prefs["learned"] = self.prefs["learned"][-50:]
            self.save()

    def learn_correction(self, wrong: str, correct: str):
        """Remember when user corrects JARVIS so it doesn't repeat mistakes."""
        correction = {
            "wrong": wrong,
            "correct": correct,
            "ts": datetime.datetime.now().isoformat(),
        }
        self.prefs.setdefault("corrections", []).append(correction)
        self.prefs["corrections"] = self.prefs["corrections"][-30:]
        self.save()

    # ── Error Tracking ────────────────────────────────────────────────────────

    def log_error(self, tool: str, error: str, user_request: str):
        """Log errors for learning from mistakes."""
        self.errors.setdefault("errors", []).append({
            "tool": tool,
            "error": error[:200],
            "request": user_request[:100],
            "ts": datetime.datetime.now().isoformat(),
        })
        self.errors["errors"] = self.errors["errors"][-50:]
        self.errors["total_errors"] = self.errors.get("total_errors", 0) + 1
        self.save()

    def get_recent_errors(self, count: int = 3) -> str:
        """Get recent errors for context."""
        errors = self.errors.get("errors", [])[-count:]
        if not errors:
            return ""
        lines = ["⚠️ Recent issues to avoid:"]
        for e in errors:
            lines.append(f"• {e['tool']}: {e['error'][:80]}")
        return "\n".join(lines)

    # ── Context Builder ──────────────────────────────────────────────────────

    def get_context(self, max_turns: int = 15) -> str:
        """Build a rich context string for the AI."""
        lines = []

        # ── Custom stored data (top-level keys in memory.json) ──
        skip_keys = {"conversations", "topics_discussed", "last_file", "conversation_summary",
                     "active_topic", "last_action", "failed_attempts", "last_created_file",
                     "last_user_message", "order_state", "mood_history"}
        custom_data = {k: v for k, v in self.data.items() if k not in skip_keys and isinstance(v, str) and v.strip()}
        if custom_data:
            lines.append("=== Stored Facts About User ===")
            for key, val in custom_data.items():
                lines.append(f"• {key}: {val}")
            lines.append("")

        # ── Learned preferences/facts ──
        if self.prefs.get("learned"):
            lines.append("=== What I Know About You (IMPORTANT - USE THIS!) ===")
            for fact in self.prefs["learned"][-25:]:
                lines.append(f"• {fact}")
            lines.append("")

        # User corrections
        if self.prefs.get("corrections"):
            lines.append("=== Corrections (Don't repeat these mistakes) ===")
            for c in self.prefs["corrections"][-5:]:
                lines.append(f"• Wrong: {c['wrong'][:50]} → Correct: {c['correct'][:50]}")
            lines.append("")

        # Active topic + last action + current mood
        context_lines = []
        if self.data.get("active_topic"):
            context_lines.append(f"Current Topic: {self.data['active_topic']}")
        if self.data.get("last_action"):
            context_lines.append(f"Last Action: {self.data['last_action']}")
        # Get current mood
        mood_hist = self.data.get("mood_history", [])
        if mood_hist:
            recent_mood = mood_hist[-1].get("mood", "neutral")
            if recent_mood != "neutral":
                context_lines.append(f"User's Current Mood: {recent_mood}")
        if context_lines:
            lines.append("=== Active Context ===")
            for cl in context_lines:
                lines.append(f"• {cl}")
            lines.append("")

        # Failed attempts
        failed = self.data.get("failed_attempts", [])[-5:]
        if failed:
            lines.append("=== ⚠️ Recent Failed Attempts (DO NOT REPEAT!) ===")
            for f in failed:
                lines.append(f"• {f}")
            lines.append("")

        # Conversation summary
        if self.data.get("conversation_summary"):
            lines.append(f"=== Summary: {self.data['conversation_summary'][:200]} ===")
            lines.append("")

        # Recent conversation history
        if max_turns > 0:
            history = self.data["conversations"][-max_turns:]
        else:
            history = []
        if history:
            lines.append("=== Recent Conversation History ===")
            for entry in history:
                ts = entry.get("ts", "")[:16]
                lines.append(f"[{ts}] You: {entry['user']}")
                lines.append(f"[{ts}] JARVIS: {entry['ai'][:200]}")
            lines.append("")

        return "\n".join(lines)

    def get_history_for_ai(self, max_turns: int = 10) -> list[dict]:
        """Return conversation history formatted for Gemini API."""
        history = self.data["conversations"][-max_turns:]
        result = []
        for entry in history:
            result.append({"role": "user", "parts": [{"text": entry["user"]}]})
            result.append({"role": "model", "parts": [{"text": entry["ai"]}]})
        return result

    # ── Export ──────────────────────────────────────────────────────────────

    def export_history(self) -> str:
        """Export full conversation history as formatted text."""
        lines = [
            "═" * 50,
            "  JARVIS — Conversation History Export",
            f"  Exported: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "═" * 50,
            "",
        ]
        for entry in self.data.get("conversations", []):
            ts = entry.get("ts", "")[:16]
            tag = entry.get("tag", "")
            lines.append(f"[{ts}] {'[' + tag + '] ' if tag else ''}You: {entry['user']}")
            lines.append(f"[{ts}] JARVIS: {entry['ai']}")
            lines.append("")
        return "\n".join(lines)

    # ── Actions ───────────────────────────────────────────────────────────────

    def set_last_action(self, action: str):
        """Track the last action performed."""
        self.data["last_action"] = action
        self.save()

    def get_last_action(self) -> str:
        return self.data.get("last_action", "")

    def reset(self):
        self.data["conversations"] = []
        self.data["conversation_summary"] = ""
        self.data["active_topic"] = ""
        self.data["last_action"] = ""
        self.data["mood_history"] = []
        self.save()

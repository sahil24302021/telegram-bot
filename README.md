<p align="center">
  <img src="https://img.shields.io/badge/JARVIS-3.0-blueviolet?style=for-the-badge&logo=probot&logoColor=white" alt="JARVIS 3.0" />
  <img src="https://img.shields.io/badge/Python-3.11+-blue?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Telegram-Bot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram" />
  <img src="https://img.shields.io/badge/Gemini-2.5_Flash-FF6F00?style=for-the-badge&logo=google&logoColor=white" alt="Gemini" />
  <img src="https://img.shields.io/badge/macOS-Agent-000000?style=for-the-badge&logo=apple&logoColor=white" alt="macOS" />
</p>

<h1 align="center">🤖 JARVIS 3.0 — AI Agent for macOS</h1>

<p align="center">
  <strong>An autonomous AI assistant that runs on your Mac, controlled entirely via Telegram.</strong><br/>
  Powered by Google Gemini 2.5 Flash · Self-learning · 30+ integrated tools · Hinglish support
</p>

<p align="center">
  <a href="#-features">Features</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-commands">Commands</a> •
  <a href="#-tools">Tools</a> •
  <a href="#-self-learning">Self-Learning</a> •
  <a href="#-security">Security</a>
</p>

---

## 🧠 What is JARVIS?

JARVIS is a **Telegram-based AI agent** that can control your Mac, automate tasks, browse the web, send messages, play music, manage files, and much more — all through natural language. It's like having a personal AI butler in your pocket.

**Just tell JARVIS what you want — in English or Hinglish — and it gets done.**

```
You: "play Tera Zikr on spotify"
JARVIS: 🎵 Searching and playing *Tera Zikr* on Spotify!

You: "send good morning to mom on whatsapp"  
JARVIS: 📱 Opening WhatsApp... ✅ Message sent!

You: "read this article: https://example.com and summarize it"
JARVIS: 📝 Summary: [AI-generated summary with key points]

You: "start pomodoro 25 min for studying"
JARVIS: 🍅 Pomodoro Started! 🎯 Task: Studying ⏱️ 25 min 🔔 Ends at 14:25
```

---

## ✨ Features

### 🤖 Core Intelligence
| Feature | Description |
|---------|-------------|
| **Gemini 2.5 Flash** | Latest Google AI model with superior reasoning |
| **Multi-step Planning** | Breaks complex requests into executable steps |
| **Context-Aware** | Remembers conversations, preferences, and past interactions |
| **Hinglish Support** | Responds naturally in Hindi-English mix |
| **Self-Learning** | Generates new tools on-the-fly when capabilities are missing |
| **Streaming Responses** | Real-time typing effect for long responses |

### 🛠 30+ Integrated Tools
| Category | Capabilities |
|----------|-------------|
| 🎵 **Music** | Apple Music + Spotify control (play, pause, skip, shuffle, volume) |
| 📱 **WhatsApp** | Send messages and files via Chrome automation |
| 📧 **Email** | Send, read, reply, search emails via Gmail |
| 🌐 **Browser** | Open URLs, search web, YouTube, close tabs |
| 📄 **Webpage Reader** | Extract text from any URL, AI-powered summarization |
| 💻 **Code Generation** | Generate landing pages, Python scripts, websites |
| 🖥 **Mac Control** | Open apps, lock, shutdown, volume, brightness, clipboard |
| 📸 **Camera** | Capture photos from Mac camera and send via Telegram |
| 🖱 **GUI Automation** | Click buttons, press keys, scroll, interact with any app |
| 📅 **Calendar** | Add events, list schedule from macOS Calendar |
| ⏰ **Reminders** | Natural language reminders with background checker |
| 🍅 **Pomodoro Timer** | Focus timer with breaks, daily stats, auto-notify |
| 📊 **Habit Tracker** | Track daily habits with streak counting |
| 📇 **Contacts** | Search macOS Contacts by name |
| 💼 **LinkedIn** | Post content to LinkedIn |
| 🐦 **Twitter/X** | Post tweets via browser automation |
| 📝 **Notes** | Create, search, read Apple Notes |
| 🌤 **Weather** | Real-time weather (free API, no key needed) |
| 📰 **News** | Latest headlines via Google News RSS |
| 💰 **Crypto & Stocks** | Live prices from CoinGecko and Yahoo Finance |
| 💱 **Currency** | Live exchange rates |
| 🔑 **Password Gen** | Cryptographically secure passwords |
| 📱 **QR Code** | Generate QR codes |
| 🔗 **URL Shortener** | Shorten URLs via TinyURL |
| 🧮 **Calculator** | Safe math expression evaluation |
| 🌐 **Network** | Latency check |
| 🛒 **Shopping** | Product search on Flipkart/Amazon |
| 📝 **Summarization** | Brief/detailed/bullet-point summaries, TL;DR |
| 🌍 **Translation** | Translate to any language via Gemini |

### 💾 Smart Memory System
- **500 conversation retention** with smart pruning (keeps important, discards routine)
- **Mood tracking** — analyzes sentiment across conversations
- **Conversation tagging** — auto-categorizes (work, personal, music, etc.)
- **Fuzzy search** — find facts even with typos
- **Daily activity logs** — tracks messages, tools used, tasks completed
- **Auto-remember** — detects personal facts and stores them automatically

### 🛡 Error Resilience
- **Retry with exponential backoff** — auto-retries failed tool calls
- **Circuit breaker** — temporarily disables tools after repeated failures
- **Structured logging** — rotating log files (5 × 5MB)

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────┐
│                TELEGRAM USER                     │
│          (Natural language input)                │
└────────────────────┬────────────────────────────┘
                     │
         ┌───────────▼───────────┐
         │   telegram_brain.py   │  ← Message routing, security,
         │   (Main Controller)   │    inline keyboards, commands
         └───────────┬───────────┘
                     │
         ┌───────────▼───────────┐
         │   orchestrator.py     │  ← Gemini 2.5 Flash API
         │   (AI Brain)          │    Plan generation / Chat
         └───────────┬───────────┘
                     │
         ┌───────────▼───────────┐
         │    executor.py        │  ← Tool dispatch, retry,
         │    (Task Runner)      │    circuit breaker
         └───────────┬───────────┘
                     │
    ┌────────────────┼────────────────┐
    │                │                │
┌───▼───┐  ┌────────▼────────┐  ┌───▼───┐
│ Tools │  │    memory.py    │  │ Brain │
│ (30+) │  │ (Persistent DB) │  │ (AI)  │
└───────┘  └─────────────────┘  └───────┘
                                Self-learning
                                code generator
```

### Project Structure

```
sahil_ai/
├── telegram_brain.py        # Main bot entry point
├── config.py                # API keys & config
├── requirements.txt         # Python dependencies
├── agent/
│   ├── orchestrator.py      # AI planning & chat (Gemini API)
│   ├── executor.py          # Tool execution engine
│   ├── memory.py            # Persistent memory system
│   └── brain.py             # Self-learning module
├── tools/
│   ├── apple_music.py       # Apple Music control
│   ├── spotify_control.py   # Spotify control
│   ├── browser.py           # Chrome automation
│   ├── email_tool.py        # Gmail IMAP/SMTP
│   ├── gui_control.py       # macOS GUI automation
│   ├── web_apis.py          # Weather, crypto, stocks, news
│   ├── quick_tools.py       # Translate, QR, password, calc
│   ├── search.py            # DuckDuckGo search
│   ├── read_webpage.py      # URL reader & summarizer
│   ├── summarize_tool.py    # AI text summarization
│   ├── pomodoro.py          # Focus timer
│   ├── habit_tracker.py     # Daily habit tracking
│   ├── contact_lookup.py    # macOS Contacts search
│   ├── reminders.py         # Reminder system
│   ├── calendar_tool.py     # macOS Calendar
│   ├── apple_notes.py       # Apple Notes
│   ├── camera_tool.py       # Mac camera capture
│   ├── files.py             # File creation & management
│   ├── system.py            # System operations
│   ├── mac_power.py         # Volume, brightness, clipboard
│   ├── shell_tool.py        # Shell command execution
│   ├── code_gen.py          # AI code generation
│   ├── linkedin_tool.py     # LinkedIn posting
│   ├── twitter_playwright.py # Twitter/X posting
│   ├── youtube_tool.py      # YouTube tools
│   ├── shop_search.py       # Product search
│   └── custom/              # Self-learned tools (auto-generated)
└── data/
    ├── memory.json           # Conversation history
    ├── preferences.json      # User facts & preferences
    ├── reminders.json        # Active reminders
    ├── habits.json           # Habit tracker data
    ├── pomodoro.json         # Pomodoro stats
    └── activity_log.json     # Daily activity tracking
```

---

## 🚀 Quick Start

### Prerequisites

- **macOS** (required — uses AppleScript, Accessibility APIs)
- **Python 3.11+**
- **Google Chrome** (for browser automation)
- **Telegram account**

### 1. Clone the Repository

```bash
git clone https://github.com/sahil24302021/telegram-bot.git
cd telegram-bot
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure API Keys

Edit `config.py` or set environment variables:

```bash
export GEMINI_API_KEY="your-gemini-api-key"
export TELEGRAM_TOKEN="your-telegram-bot-token"
```

You'll also need to set your Telegram user ID in `telegram_brain.py`:
```python
ALLOWED_USER_ID = your_telegram_user_id
```

### 4. Enable macOS Permissions

Go to **System Preferences → Privacy & Security** and grant your terminal:
- ✅ Accessibility
- ✅ Screen Recording
- ✅ Camera (for photo capture)
- ✅ Contacts (for contact lookup)

### 5. Run JARVIS

```bash
python telegram_brain.py
```

You should see:
```
==================================================
  JARVIS 3.0 — Advanced AI Agent
==================================================
  Model: gemini-2.5-flash
  Memory: 0 conversations loaded
  Facts: 0 facts known
  Skills: 0 self-learned
  Reminders: active background checker
  Pomodoro: active background checker
  Briefing: 07:00 IST
==================================================
```

Open Telegram, find your bot, and start chatting! 🚀

---

## 📋 Commands

| Command | Description |
|---------|-------------|
| `/help` | Full feature list and usage guide |
| `/status` | System health dashboard (uptime, memory, activity) |
| `/mood` | Mood analysis over recent conversations |
| `/export` | Download conversation history as text file |
| `/habits` | View tracked habits with streaks |
| `/pomodoro` | Pomodoro timer status and stats |
| `/actions` | Quick-action inline keyboard buttons |
| `/briefing` | On-demand morning briefing |
| `/setbriefing 8:30` | Customize daily briefing time |
| `/memory` | View current memory context |
| `/reminders` | List all pending reminders |
| `/skills` | List self-learned skills |
| `/brain` | Brain stats (learned skills count) |
| `/reset` | Clear conversation memory |
| `/stop` | Cancel running task |
| `/lock` | Lock JARVIS (PIN required to unlock) |
| `/setpin 1234` | Change security PIN |

---

## 🧠 Self-Learning

When JARVIS encounters a task it can't handle, it doesn't give up — it **writes Python code** to solve it:

1. Analyzes the user's request
2. Generates Python code using Gemini AI
3. Validates and saves it as a custom tool in `tools/custom/`
4. Executes the new tool
5. Remembers it for future use

This means JARVIS **grows smarter over time**, learning new capabilities as you use it.

---

## 🔒 Security

- **PIN-based lock system** — JARVIS won't respond until authenticated
- **Auto-lock** — Automatically locks after 30 minutes of inactivity
- **Single-user restriction** — Only responds to your Telegram user ID
- **Sensitive data excluded** — Security file and error logs excluded from git

---

## 🌅 Daily Briefing 2.0

Every morning (default 7:00 AM IST, customizable), JARVIS sends you:

- 💡 **Motivational quote** of the day
- 🌤 **Weather** for your city
- 📅 **Today's calendar** events
- ⏰ **Pending reminders** count
- 📰 **Top news** headlines
- 📊 **Yesterday's activity** summary

---

## ⚡ Inline Quick Actions

Press `/actions` to get a **tap-to-use keyboard** with buttons for:

| ⏸ Pause | ▶️ Resume | ⏭ Skip |
|---------|----------|--------|
| 📸 Screenshot | 🔇 Mute | 🔊 Unmute |
| 🌤 Weather | 📰 News | 🔋 Battery |

---

## 🔧 Tech Stack

| Component | Technology |
|-----------|-----------|
| AI Model | Google Gemini 2.5 Flash |
| Bot Framework | python-telegram-bot 22.6 |
| Language | Python 3.11+ |
| GUI Automation | AppleScript + Quartz + PyAutoGUI |
| Browser | Chrome via AppleScript + Playwright |
| Search | DuckDuckGo (ddgs) |
| Email | Gmail IMAP/SMTP |
| Data Storage | JSON files (persistent) |
| Logging | Python logging with rotation |

---

## 📄 License

This project is for personal use. Feel free to fork and customize for your own setup.

---

<p align="center">
  Made with ❤️ by <strong>Sahil Kumar</strong><br/>
  <em>Powered by Google Gemini AI</em>
</p>

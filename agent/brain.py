"""
JARVIS 2.0 — Self-Learning Brain 🧠
When JARVIS can't do something, this module:
1. Analyzes what the user wanted (using Gemini)
2. Generates Python code to do it
3. Saves it as a new custom tool in tools/custom/
4. Dynamically imports and registers it
5. Retries the task automatically
6. Remembers it forever (data/brain_memory.json)

JARVIS literally upgrades himself.
"""

import json
import time
import importlib.util
import inspect
import re
import subprocess
import sys
import datetime
from pathlib import Path
from typing import Callable


BASE_DIR = Path(__file__).parent.parent
CUSTOM_TOOLS_DIR = BASE_DIR / "tools" / "custom"
BRAIN_MEMORY_FILE = BASE_DIR / "data" / "brain_memory.json"
SKILLS_REGISTRY_FILE = BASE_DIR / "data" / "skills_registry.json"

CUSTOM_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
(CUSTOM_TOOLS_DIR / "__init__.py").touch(exist_ok=True)
BRAIN_MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)


# ── Tool Generation Prompt ────────────────────────────────────────────────────

TOOL_GENERATION_PROMPT = """You are writing a new Python tool module for JARVIS, an AI assistant running on macOS.

USER WANTED: {user_request}
ATTEMPTED TOOL: {tool_name}
ERROR: {error}

Write a COMPLETE, WORKING Python module that accomplishes this task on macOS.

AVAILABLE RESOURCES (use freely):
- subprocess.run(["osascript", "-e", "..."])  → AppleScript for Mac apps (Mail, Calendar, Notes, Safari, etc.)
- subprocess.run(cmd, shell=True)  → Shell commands
- import requests  → HTTP requests
- import urllib.request  → HTTP without extra deps
- Playwright (already installed)
- json, pathlib, re, datetime (standard lib)

RULES:
1. First line MUST be: # JARVIS_TOOL_NAME: snake_case_tool_name
2. Second line MUST be: # JARVIS_DESCRIPTION: one line description
3. Third line MUST be: # JARVIS_MAIN_FUNC: main_function_name
4. Write ONE main function that does the work
5. Main function params should match what user asked for (strings/ints only)
6. Return a STRING (formatted for Telegram, use emoji, markdown)
7. Handle all errors with try/except, return error message as string
8. Use AppleScript for Mac-native things (contacts, FaceTime, HomeKit via Shortcuts, etc.)
9. Keep it SIMPLE and FOCUSED — one function, one purpose
10. DO NOT use any API keys (no paid APIs)

EXAMPLE format:
# JARVIS_TOOL_NAME: call_contact
# JARVIS_DESCRIPTION: Make a FaceTime call to a contact by name
# JARVIS_MAIN_FUNC: call_contact

import subprocess

def call_contact(name: str) -> str:
    script = f'tell application "FaceTime" to call "{name}"'
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode == 0:
        return f"📞 Calling {name} via FaceTime!"
    return f"❌ Could not call {name}: {{r.stderr[:100]}}"

NOW write the module for: {user_request}
Return ONLY Python code. No markdown fences. No explanation. Start directly with # JARVIS_TOOL_NAME:
"""


class JARVISBrain:
    """Self-learning engine for JARVIS."""

    def __init__(self, api_key: str):
        self.api_key = api_key
        self._memory = self._load_memory()
        self._registry: dict[str, tuple[str, str]] = self._load_registry()  # tool_name → (module_path, func_name)
        self._loaded_modules: dict[str, object] = {}
        # Reload all previously learned tools
        self._reload_all_custom_tools()

    # ── Memory & Registry ─────────────────────────────────────────────────────

    def _load_memory(self) -> dict:
        if BRAIN_MEMORY_FILE.exists():
            try:
                return json.loads(BRAIN_MEMORY_FILE.read_text())
            except Exception:
                pass
        return {"learned_skills": [], "failed_requests": [], "version": 1}

    def _save_memory(self):
        BRAIN_MEMORY_FILE.write_text(json.dumps(self._memory, indent=2, ensure_ascii=False))

    def _load_registry(self) -> dict:
        if SKILLS_REGISTRY_FILE.exists():
            try:
                return json.loads(SKILLS_REGISTRY_FILE.read_text())
            except Exception:
                pass
        return {}

    def _save_registry(self):
        SKILLS_REGISTRY_FILE.write_text(json.dumps(self._registry, indent=2))

    def _reload_all_custom_tools(self):
        """On startup, re-import all previously learned tools."""
        for tool_name, (module_path, func_name) in self._registry.items():
            p = Path(module_path)
            if p.exists():
                try:
                    self._dynamic_import(tool_name, p, func_name)
                except Exception:
                    pass

    def get_learned_skills_list(self) -> str:
        """Return formatted list of all skills JARVIS has learned himself."""
        skills = self._memory.get("learned_skills", [])
        if not skills:
            return "🧠 JARVIS hasn't self-learned any new skills yet."
        lines = ["🧠 *Skills I Learned By Myself:*\n"]
        for s in skills:
            ts = s.get("learned_at", "")[:10]
            lines.append(f"• `{s['tool_name']}` — {s['description']} _(learned {ts})_")
        return "\n".join(lines)

    # ── Dynamic Import ────────────────────────────────────────────────────────

    def _dynamic_import(self, tool_name: str, module_path: Path, func_name: str) -> Callable | None:
        """Dynamically import a module and extract the main function."""
        spec = importlib.util.spec_from_file_location(f"custom_{tool_name}", str(module_path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        func = getattr(module, func_name, None)
        if callable(func):
            self._loaded_modules[tool_name] = func
            return func
        return None

    def get_custom_tool(self, tool_name: str) -> Callable | None:
        """Get a previously learned custom tool function, or None."""
        return self._loaded_modules.get(tool_name)

    def has_learned(self, tool_name: str) -> bool:
        return tool_name in self._loaded_modules

    # ── Code Generation ───────────────────────────────────────────────────────

    def _ask_gemini(self, prompt: str) -> str:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=self.api_key)
        resp = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[prompt],
            config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=2000)
        )
        return resp.text.strip()

    def _parse_tool_metadata(self, code: str) -> tuple[str, str, str]:
        """Extract tool_name, description, main_func from code comments."""
        name_m = re.search(r"#\s*JARVIS_TOOL_NAME:\s*(\w+)", code)
        desc_m = re.search(r"#\s*JARVIS_DESCRIPTION:\s*(.+)", code)
        func_m = re.search(r"#\s*JARVIS_MAIN_FUNC:\s*(\w+)", code)

        tool_name = name_m.group(1).strip() if name_m else "custom_tool"
        description = desc_m.group(1).strip() if desc_m else "Custom JARVIS tool"
        func_name = func_m.group(1).strip() if func_m else tool_name

        return tool_name, description, func_name

    def _validate_code(self, code: str, path: Path) -> tuple[bool, str]:
        """Syntax check the generated code."""
        path.write_text(code)
        result = subprocess.run(
            [sys.executable, "-m", "py_compile", str(path)],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            path.unlink(missing_ok=True)
            return False, result.stderr.strip()[:300]
        return True, "OK"

    # ── Core Learning Loop ────────────────────────────────────────────────────

    def analyze_and_learn(self, user_request: str, tool_name: str, error: str, params: dict) -> str | None:
        """
        Main entry point. When JARVIS can't do something:
        1. Generate code
        2. Save and validate
        3. Import
        4. Execute
        Returns result string (for sending to user), or None if learning failed.
        """
        print(f"🧠 Brain: Learning to '{tool_name}' for request: {user_request[:60]}")

        # Generate tool code via Gemini
        prompt = TOOL_GENERATION_PROMPT.format(
            user_request=user_request,
            tool_name=tool_name,
            error=error
        )

        try:
            code = self._ask_gemini(prompt)
        except Exception as e:
            return f"🧠 Brain tried to learn but Gemini API failed: {e}"

        # Strip markdown if Gemini added it
        code = re.sub(r"^```(?:python)?\n?", "", code)
        code = re.sub(r"\n?```$", "", code)
        code = code.strip()

        if not code or "JARVIS_TOOL_NAME" not in code:
            return "🧠 Brain couldn't understand how to learn this skill."

        # Parse metadata
        learned_tool_name, description, func_name = self._parse_tool_metadata(code)

        # Save to tools/custom/
        safe_name = re.sub(r"[^a-z0-9_]", "_", learned_tool_name.lower())
        file_path = CUSTOM_TOOLS_DIR / f"{safe_name}.py"

        # Validate syntax
        valid, err_msg = self._validate_code(code, file_path)
        if not valid:
            self._memory.setdefault("failed_requests", []).append({
                "request": user_request,
                "tool": tool_name,
                "error": f"Generated code syntax error: {err_msg}",
                "timestamp": datetime.datetime.now().isoformat(),
            })
            self._save_memory()
            return f"🧠 Brain learned but code had syntax error. Trying simpler approach..."

        # Dynamic import
        func = self._dynamic_import(learned_tool_name, file_path, func_name)
        if not func:
            file_path.unlink(missing_ok=True)
            return f"🧠 Brain generated code but couldn't load the function `{func_name}`."

        # Register permanently
        self._registry[learned_tool_name] = (str(file_path), func_name)
        self._save_registry()

        # Save to memory
        self._memory.setdefault("learned_skills", []).append({
            "tool_name": learned_tool_name,
            "description": description,
            "module": str(file_path),
            "function": func_name,
            "original_request": user_request,
            "learned_at": datetime.datetime.now().isoformat(),
            "success_count": 0,
            "failure_count": 0,
        })
        self._save_memory()

        print(f"🧠 Brain: Learned '{learned_tool_name}'! Trying to execute...")

        # Try executing the new tool with the params
        try:
            sig = inspect.signature(func)
            fn_params = list(sig.parameters.keys())
            call_kwargs = {k: params.get(k, params.get(list(params.keys())[0], "")) for k in fn_params if params}

            if call_kwargs:
                result = func(**call_kwargs)
            elif params:
                # Try passing first param value as first positional arg
                first_val = list(params.values())[0] if params else ""
                result = func(first_val) if fn_params else func()
            else:
                result = func()

            # Update success count
            for skill in self._memory.get("learned_skills", []):
                if skill["tool_name"] == learned_tool_name:
                    skill["success_count"] += 1
                    break
            self._save_memory()

            return (
                f"🧠 *JARVIS Learned a New Skill!*\n"
                f"📚 Skill: `{learned_tool_name}`\n"
                f"📝 {description}\n\n"
                f"✅ *Result:*\n{result}"
            )

        except Exception as e:
            # Update failure count
            for skill in self._memory.get("learned_skills", []):
                if skill["tool_name"] == learned_tool_name:
                    skill["failure_count"] += 1
                    break
            self._save_memory()
            return (
                f"🧠 *JARVIS Learned `{learned_tool_name}`!*\n"
                f"📝 {description}\n"
                f"⚠️ First run failed: {str(e)[:150]}\n"
                f"_(Skill saved — say the same thing again to retry)_"
            )

    def retry_learned_tool(self, tool_name: str, params: dict) -> str | None:
        """Execute a previously learned tool."""
        func = self.get_custom_tool(tool_name)
        if not func:
            return None
        try:
            sig = inspect.signature(func)
            fn_params = list(sig.parameters.keys())
            if fn_params and params:
                call_kwargs = {k: params.get(k, "") for k in fn_params if k in params}
                if not call_kwargs:
                    first_val = list(params.values())[0]
                    result = func(first_val)
                else:
                    result = func(**call_kwargs)
            else:
                result = func()

            # Update success count
            for skill in self._memory.get("learned_skills", []):
                if skill["tool_name"] == tool_name:
                    skill["success_count"] += 1
                    break
            self._save_memory()
            return str(result)
        except Exception as e:
            return f"⚠️ Custom tool `{tool_name}` error: {e}"

"""
JARVIS 2.0 — Safe Shell Tool
Execute shell commands on Mac safely. Blocks destructive patterns.
"""

import subprocess
import os
import re
from pathlib import Path


# Patterns that are always blocked (destructive/dangerous)
BLOCKED_PATTERNS = [
    r"rm\s+-rf\s+/",
    r"rm\s+-rf\s+~",
    r"mkfs",
    r"dd\s+if=",
    r":(){:|:&};:",  # fork bomb
    r"curl.*\|\s*(bash|sh|zsh)",
    r"wget.*\|\s*(bash|sh|zsh)",
    r"shutdown",
    r"reboot",
    r"halt",
    r"sudo\s+rm\s+-rf",
    r"chmod\s+777\s+/",
    r"> /dev/sda",
]


def run_shell(command: str, timeout: int = 30, cwd: str = "~") -> str:
    """
    Safely execute a shell command and return output.
    Blocks destructive patterns. Returns stdout + stderr.
    """
    # Safety check
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            return f"🚫 Blocked: command matches dangerous pattern `{pattern}`"

    # Expand working directory
    work_dir = str(Path(cwd).expanduser()) if cwd else str(Path.home())

    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "TERM": "dumb"}
        )
        stdout = result.stdout.strip()
        stderr = result.stderr.strip()

        output_parts = []
        if stdout:
            output_parts.append(stdout)
        if stderr and result.returncode != 0:
            output_parts.append(f"⚠️ Error:\n{stderr}")

        output = "\n".join(output_parts) if output_parts else "✅ Command ran (no output)"
        if len(output) > 3000:
            output = output[:3000] + f"\n...(truncated, {len(output)} total chars)"

        rc_info = "" if result.returncode == 0 else f"\n_(Exit code: {result.returncode})_"
        return f"💻 `{command[:80]}`\n\n```\n{output}\n```{rc_info}"

    except subprocess.TimeoutExpired:
        return f"⏱️ Command timed out after {timeout}s: `{command[:80]}`"
    except Exception as e:
        return f"❌ Shell error: {e}"


def get_disk_usage(path: str = "~") -> str:
    """Get disk usage for a path."""
    p = Path(path).expanduser()
    result = subprocess.run(["du", "-sh", str(p)], capture_output=True, text=True, timeout=10)
    if result.returncode == 0:
        size = result.stdout.split()[0]
        return f"💾 Size of {p}: *{size}*"
    return "❌ Could not get disk usage"


def find_large_files(path: str = "~/Desktop", min_size_mb: int = 50) -> str:
    """Find files larger than min_size_mb in a directory."""
    p = Path(path).expanduser()
    result = subprocess.run(
        ["find", str(p), "-size", f"+{min_size_mb}M", "-type", "f"],
        capture_output=True, text=True, timeout=20
    )
    files = [l.strip() for l in result.stdout.strip().split("\n") if l.strip()]
    if not files:
        return f"📂 No files larger than {min_size_mb}MB found in {p.name}"
    result2 = []
    for f in files[:10]:
        try:
            size = os.path.getsize(f) / 1024 / 1024
            result2.append(f"• {Path(f).name} ({size:.0f}MB)")
        except Exception:
            result2.append(f"• {Path(f).name}")
    return f"🔍 Large files in {p.name}:\n" + "\n".join(result2)


def get_process_list(filter_name: str = "") -> str:
    """List running processes, optionally filtered by name."""
    cmd = "ps aux | head -20" if not filter_name else f"ps aux | grep -i '{filter_name}' | grep -v grep"
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
    if result.returncode == 0 and result.stdout.strip():
        lines = result.stdout.strip().split("\n")[:15]
        return f"🔄 Processes:\n```\n" + "\n".join(lines) + "\n```"
    return f"❌ No processes found matching: {filter_name}"

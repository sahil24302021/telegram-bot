"""
JARVIS 2.0 — Email Tool
Full send/read/reply via Gmail IMAP+SMTP.
Credentials stored in macOS Keychain (one-time setup).
"""

import imaplib
import smtplib
import email
import email.header
import email.mime.text
import email.mime.multipart
import json
import subprocess
from pathlib import Path

CONFIG_FILE = Path(__file__).parent.parent / "data" / "email_config.json"
KEYCHAIN_SERVICE = "JARVIS_EMAIL"


# ── Credentials ───────────────────────────────────────────────────────────────

def save_email_config(gmail_address: str, app_password: str) -> str:
    """Save Gmail app password in macOS Keychain."""
    try:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps({"address": gmail_address}))
        subprocess.run(
            ["security", "add-generic-password", "-a", gmail_address,
             "-s", KEYCHAIN_SERVICE, "-w", app_password, "-U"],
            capture_output=True, check=True
        )
        return f"✅ Gmail configured: {gmail_address}"
    except Exception as e:
        return f"❌ Config failed: {e}"


def _get_creds() -> tuple[str, str] | tuple[None, None]:
    if not CONFIG_FILE.exists():
        return None, None
    try:
        cfg = json.loads(CONFIG_FILE.read_text())
        addr = cfg.get("address", "")
        r = subprocess.run(
            ["security", "find-generic-password", "-a", addr,
             "-s", KEYCHAIN_SERVICE, "-w"],
            capture_output=True, text=True
        )
        pwd = r.stdout.strip()
        if addr and pwd:
            return addr, pwd
    except Exception:
        pass
    return None, None


def _setup_msg() -> str:
    return (
        "📧 Gmail not configured!\n\n"
        "Tell JARVIS:\n"
        "`Gmail setup karo: email=yourmail@gmail.com password=xxxx-xxxx-xxxx-xxxx`\n\n"
        "Get app password: myaccount.google.com → Security → App passwords"
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _decode(v) -> str:
    if not v:
        return ""
    try:
        parts = email.header.decode_header(v)
        return " ".join(
            (p.decode(e or "utf-8", errors="replace") if isinstance(p, bytes) else str(p))
            for p, e in parts
        )
    except Exception:
        return str(v)


def _get_body(msg) -> str:
    """Extract full plain-text body, stripping excessive blank lines."""
    try:
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                    payload = part.get_payload(decode=True)
                    if payload:
                        return payload.decode("utf-8", errors="replace").strip()
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                return payload.decode("utf-8", errors="replace").strip()
    except Exception:
        pass
    return ""


def _connect_imap(addr: str, pwd: str) -> imaplib.IMAP4_SSL:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    mail.login(addr, pwd)
    return mail


# ── Read Unread Emails ────────────────────────────────────────────────────────

def get_unread_emails(count: int = 5) -> str:
    """Get latest unread emails with full body."""
    addr, pwd = _get_creds()
    if not addr:
        return _setup_msg()
    try:
        mail = _connect_imap(addr, pwd)
        mail.select("INBOX")
        _, data = mail.search(None, "UNSEEN")
        ids = data[0].split()
        if not ids:
            mail.logout()
            return "📭 No unread emails in Inbox."
        results = []
        for uid in reversed(ids[-count:]):
            _, msg_data = mail.fetch(uid, "(RFC822)")
            msg = email.message_from_bytes(msg_data[0][1])
            sender = _decode(msg["From"])
            subject = _decode(msg["Subject"])
            body = _get_body(msg)
            preview = body[:500] if body else "(no body)"
            results.append(
                f"📧 *From:* {sender}\n"
                f"📌 *Subject:* {subject}\n"
                f"📝 *Content:*\n{preview}\n---"
            )
        mail.logout()
        return f"📬 *Unread Emails ({len(ids)} total):*\n\n" + "\n\n".join(results[:count])
    except Exception as e:
        return f"❌ Email error: {e}"


# ── Search by Sender ──────────────────────────────────────────────────────────

def get_emails_from(sender_email: str, count: int = 2) -> str:
    """Get emails from a specific sender with full body content."""
    addr, pwd = _get_creds()
    if not addr:
        return _setup_msg()
    try:
        mail = _connect_imap(addr, pwd)
        mail.select("INBOX")
        _, data = mail.search(None, f'FROM "{sender_email}"')
        ids = data[0].split()
        if not ids:
            mail.logout()
            return f"📭 No emails from {sender_email}."
        results = []
        for uid in reversed(ids[-count:]):
            _, msg_data = mail.fetch(uid, "(RFC822)")
            msg = email.message_from_bytes(msg_data[0][1])
            subject = _decode(msg["Subject"])
            date = msg.get("Date", "")
            body = _get_body(msg)
            content = body[:800] if body else "(no body)"
            results.append(
                f"📌 *Subject:* {subject}\n"
                f"📅 *Date:* {date}\n"
                f"📝 *Content:*\n{content}\n---"
            )
        mail.logout()
        return f"📬 *Emails from {sender_email}:*\n\n" + "\n\n".join(results)
    except Exception as e:
        return f"❌ Search error: {e}"


# ── Reply to Email ────────────────────────────────────────────────────────────

def reply_email(subject_keyword: str, reply_body: str) -> str:
    """Find email by subject keyword and reply via Gmail SMTP."""
    addr, pwd = _get_creds()
    if not addr:
        return _setup_msg()
    try:
        # Find the email via IMAP
        mail = _connect_imap(addr, pwd)
        mail.select("INBOX")
        _, data = mail.search(None, f'SUBJECT "{subject_keyword}"')
        ids = data[0].split()
        if not ids:
            mail.logout()
            return f'❌ No email with subject "{subject_keyword}" found.'
        # Get the most recent matching email
        _, msg_data = mail.fetch(ids[-1], "(RFC822)")
        orig = email.message_from_bytes(msg_data[0][1])
        to_addr = email.utils.parseaddr(_decode(orig["From"]))[1]
        orig_subject = _decode(orig["Subject"])
        msg_id = orig.get("Message-ID", "")
        references = orig.get("References", "")
        mail.logout()

        # Compose reply
        re_subject = orig_subject if orig_subject.startswith("Re:") else f"Re: {orig_subject}"
        reply_msg = email.mime.multipart.MIMEMultipart()
        reply_msg["From"] = addr
        reply_msg["To"] = to_addr
        reply_msg["Subject"] = re_subject
        if msg_id:
            reply_msg["In-Reply-To"] = msg_id
            reply_msg["References"] = f"{references} {msg_id}".strip()
        reply_msg.attach(email.mime.text.MIMEText(reply_body, "plain"))

        # Send via SMTP
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(addr, pwd)
            smtp.sendmail(addr, to_addr, reply_msg.as_string())

        return f"✅ Reply sent to *{to_addr}*\n📌 Re: {orig_subject}"
    except Exception as e:
        return f"❌ Reply failed: {e}"


# ── Send New Email ────────────────────────────────────────────────────────────

def send_email(to: str, subject: str, body: str, cc: str = "") -> str:
    """Send email — tries SMTP first (reliable), falls back to Apple Mail."""
    addr, pwd = _get_creds()

    # Try SMTP if configured
    if addr and pwd:
        try:
            msg = email.mime.multipart.MIMEMultipart()
            msg["From"] = addr
            msg["To"] = to
            msg["Subject"] = subject
            if cc:
                msg["Cc"] = cc
            msg.attach(email.mime.text.MIMEText(body, "plain"))
            recipients = [to] + ([cc] if cc else [])
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
                smtp.login(addr, pwd)
                smtp.sendmail(addr, recipients, msg.as_string())
            return f"✅ Email sent to {to}\n📧 Subject: {subject}"
        except Exception as e:
            pass  # Fall through to AppleScript

    # Fallback: Apple Mail AppleScript
    import subprocess as sp
    s = subject.replace('"', '\\"')
    b = body.replace('"', '\\"')
    t = to.strip()
    script = f'''
tell application "Mail"
    activate
    set m to make new outgoing message with properties {{subject:"{s}", content:"{b}", visible:true}}
    tell m to make new to recipient at end of to recipients with properties {{address:"{t}"}}
    delay 1
    send m
end tell'''
    try:
        r = sp.run(["osascript", "-e", script], capture_output=True, text=True, timeout=20)
        return f"✅ Email sent to {to}\n📧 Subject: {subject}" if r.returncode == 0 else f"❌ Send failed"
    except Exception as e:
        return f"❌ Send failed: {e}"

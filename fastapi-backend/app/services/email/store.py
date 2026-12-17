"""Shared JSON email storage and provider configuration helpers."""
import json
from pathlib import Path
from typing import List

from app.core.config import settings

DATA_DIR = Path(__file__).parent.parent.parent.parent / "data"
INBOX_FILE = DATA_DIR / "inbox_emails.json"
THREADS_FILE = DATA_DIR / "email_threads.json"
MESSAGES_FILE = DATA_DIR / "email_messages.json"


def ensure_data_dir(*files: Path) -> None:
    """Ensure the backend data directory and any requested JSON list files exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for target in files:
        if not target.exists():
            target.write_text("[]", encoding="utf-8")


def load_json_list(path: Path) -> List[dict]:
    """Read a JSON list file safely, returning [] on missing/corrupt content."""
    ensure_data_dir(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_json_list(path: Path, items: List[dict]) -> None:
    """Persist a JSON list atomically with consistent formatting."""
    ensure_data_dir(path)
    path.write_text(json.dumps(items, indent=2, default=str), encoding="utf-8")


def load_inbox() -> List[dict]:
    return load_json_list(INBOX_FILE)


def save_inbox(emails: List[dict]) -> None:
    save_json_list(INBOX_FILE, emails)


def get_stored_inbox() -> List[dict]:
    return load_inbox()


def mark_read(email_id: str) -> bool:
    emails = load_inbox()
    for item in emails:
        if item.get("id") == email_id:
            item["read"] = True
            save_inbox(emails)
            return True
    return False


def delete_stored_email(email_id: str) -> bool:
    emails = load_inbox()
    remaining = [item for item in emails if item.get("id") != email_id]
    if len(remaining) < len(emails):
        save_inbox(remaining)
        return True
    return False


def resend_configured() -> bool:
    return bool(settings.RESEND_API_KEY)


def gmail_configured() -> bool:
    return bool(
        settings.GMAIL_CLIENT_ID
        and settings.GMAIL_CLIENT_SECRET
        and settings.GMAIL_REFRESH_TOKEN
    )


def smtp_configured() -> bool:
    return bool(settings.SMTP_USER and settings.SMTP_PASSWORD)


def any_email_configured() -> bool:
    return resend_configured() or gmail_configured() or smtp_configured()

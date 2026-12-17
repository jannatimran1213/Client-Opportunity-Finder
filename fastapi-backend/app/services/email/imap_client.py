"""
IMAP client â€” fetches emails from the configured mail server.
Stores fetched emails in data/inbox_emails.json for fast retrieval.
"""
import email
import imaplib
import json
import uuid
import re
from datetime import datetime
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import List
import logging

logger = logging.getLogger(__name__)

from app.services.email.store import (
    DATA_DIR, INBOX_FILE, ensure_data_dir as _ensure_data_dir,
    load_inbox as _load_inbox, save_inbox as _save_inbox,
    get_stored_inbox, mark_read, delete_stored_email,
)




def _decode_str(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for part, charset in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(str(part))
    return " ".join(decoded)


def _get_body(msg) -> str:
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            cd = str(part.get("Content-Disposition", ""))
            if ct == "text/plain" and "attachment" not in cd:
                charset = part.get_content_charset() or "utf-8"
                body = part.get_payload(decode=True).decode(charset, errors="replace")
                break
            elif ct == "text/html" and "attachment" not in cd and not body:
                charset = part.get_content_charset() or "utf-8"
                raw_html = part.get_payload(decode=True).decode(charset, errors="replace")
                body = re.sub(r"<[^>]+>", " ", raw_html)
                body = re.sub(r"\s+", " ", body).strip()
    else:
        charset = msg.get_content_charset() or "utf-8"
        payload = msg.get_payload(decode=True)
        if payload:
            body = payload.decode(charset, errors="replace")
    return body.strip()


def _parse_date(msg) -> str:
    try:
        return parsedate_to_datetime(msg["Date"]).isoformat()
    except Exception:
        return datetime.utcnow().isoformat()


def resolve_imap_host(user_email: str, current_host: str = None) -> str:
    if current_host and current_host not in ("imap.gmail.com", "localhost", "", None):
        return current_host
    if not user_email:
        return current_host or "imap.hostinger.com"
    email_lower = user_email.lower().strip()
    if "elvionsolutions.com" in email_lower:
        return "imap.hostinger.com"
    if "@gmail.com" in email_lower:
        return "imap.gmail.com"
    if "@outlook.com" in email_lower or "@hotmail.com" in email_lower:
        return "outlook.office365.com"
    if "@yahoo.com" in email_lower:
        return "imap.mail.yahoo.com"
    return current_host or "imap.hostinger.com"


def fetch_inbox(host: str, port: int, user: str, password: str, max_emails: int = 50) -> List[dict]:
    """Connect via IMAP SSL, fetch the latest emails."""
    host = resolve_imap_host(user, host)
    try:
        mail = imaplib.IMAP4_SSL(host, port)
        mail.login(user, password)
        mail.select("INBOX", readonly=True)

        _, data = mail.search(None, "ALL")
        uid_list = data[0].split()
        uid_list = uid_list[-max_emails:]

        emails = []
        for uid in reversed(uid_list):
            try:
                _, msg_data = mail.fetch(uid, "(RFC822)")
                raw = msg_data[0][1]
                msg = email.message_from_bytes(raw)

                from_name, from_email = parseaddr(msg.get("From", ""))
                from_name = _decode_str(from_name) or from_email
                _, to_email = parseaddr(msg.get("To", ""))

                subject = _decode_str(msg.get("Subject", "(no subject)"))
                body = _get_body(msg)
                date_str = _parse_date(msg)

                emails.append({
                    "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{from_email}:{subject}:{date_str}")),
                    "from_name": from_name,
                    "from_email": from_email,
                    "to_email": to_email or user,
                    "subject": subject,
                    "body": body,
                    "preview": body[:120].replace("\n", " "),
                    "date": date_str,
                    "read": False,
                    "folder": "inbox",
                    "attachments": [],
                })
            except Exception as e:
                logger.debug(f"Failed to parse email uid {uid}: {e}")

        mail.logout()
        return emails

    except imaplib.IMAP4.error as e:
        raise ConnectionError(f"IMAP login failed: {e}")
    except Exception as e:
        raise RuntimeError(f"IMAP error: {e}")


def sync_inbox(host: str, port: int, user: str, password: str, max_emails: int = 50) -> dict:
    """Fetch from IMAP and merge into local store, preserving read status."""
    fetched = fetch_inbox(host, port, user, password, max_emails)
    existing = _load_inbox()

    # Build lookup of existing read status
    read_status = {e["id"]: e.get("read", False) for e in existing}
    existing_ids = set(read_status.keys())

    new_emails = [e for e in fetched if e["id"] not in existing_ids]
    # Apply preserved read status to re-fetched emails
    for e in fetched:
        if e["id"] in read_status:
            e["read"] = read_status[e["id"]]

    merged = fetched + [e for e in existing if e["id"] not in {x["id"] for x in fetched}]
    merged = merged[: max_emails * 2]

    _save_inbox(merged)
    return {"total": len(merged), "new": len(new_emails), "synced_at": datetime.utcnow().isoformat()}



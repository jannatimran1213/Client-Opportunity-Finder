"""
Resend Email Sender - sends emails via the Resend API (with SMTP fallback option).
Supports transactional, meeting invitation, and outreach emails.
"""
import logging
import uuid
from datetime import datetime
from typing import Optional

import resend

from app.core.config import settings
from app.services.email.formatter import format_outreach_email

logger = logging.getLogger(__name__)


def _configure():
    """Set the Resend API key from settings."""
    resend.api_key = settings.RESEND_API_KEY


def is_configured() -> bool:
    """Check whether Resend or global SMTP is properly configured."""
    return bool(settings.RESEND_API_KEY or (settings.SMTP_USER and settings.SMTP_PASSWORD))


def get_from_address() -> str:
    """Return the configured 'from' address string."""
    name = settings.RESEND_FROM_NAME or settings.SMTP_FROM_NAME or "OrbiScout"
    email = settings.RESEND_FROM_EMAIL or settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "onboarding@resend.dev"
    return f"{name} <{email}>"


def send_email(
    to_email: str,
    subject: str,
    body: str,
    html_body: Optional[str] = None,
    from_name: Optional[str] = None,
    from_email: Optional[str] = None,
    reply_to: Optional[str] = None,
    to_name: Optional[str] = None,
) -> dict:
    """
    Send an email via configured SMTP (when SMTP_USER/SMTP_PASSWORD are set and Resend is not)
    or Resend API. Returns a dict with success, message_id, sent_at, and optional error.
    """
    sender_name = from_name or settings.SMTP_FROM_NAME or settings.RESEND_FROM_NAME or "OrbiScout"
    email_html = html_body or format_outreach_email(
        subject=subject,
        body=body,
        sender_name=sender_name,
        sender_company=sender_name,
    )

    # Prefer Resend when RESEND_API_KEY is configured, else fall back to global SMTP
    if settings.RESEND_API_KEY:
        _configure()
        sender_email = from_email or settings.RESEND_FROM_EMAIL or "onboarding@resend.dev"
        from_address = f"{sender_name} <{sender_email}>"
        params: dict = {
            "from": from_address,
            "to": [to_email],
            "subject": subject,
            "html": email_html,
            "text": body,
        }
        if reply_to:
            params["reply_to"] = [reply_to]
        try:
            result = resend.Emails.send(params)
            message_id = result.get("id", str(uuid.uuid4())) if isinstance(result, dict) else str(uuid.uuid4())
            logger.info("Email sent via Resend to %s | id: %s", to_email, message_id)
            return {
                "success": True,
                "provider": "resend",
                "message_id": message_id,
                "sent_at": datetime.utcnow().isoformat(),
            }
        except Exception as e:
            err = str(e)
            logger.error("Resend send error: %s", err)
            # Fall back to global SMTP if configured
            if not (settings.SMTP_USER and settings.SMTP_PASSWORD):
                return {"success": False, "error": err}

    if settings.SMTP_USER and settings.SMTP_PASSWORD:
        from app.services.email.smtp_sender import send_email as smtp_send
        res = smtp_send(
            host=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            user=settings.SMTP_USER,
            password=settings.SMTP_PASSWORD,
            from_name=sender_name,
            to_email=to_email,
            subject=subject,
            body=body,
            html_body=email_html,
            reply_to=reply_to,
        )
        if res.get("success"):
            res["provider"] = "smtp"
        return res

    return {"success": False, "error": "No email provider configured (set SMTP_USER/SMTP_PASSWORD or RESEND_API_KEY)."}

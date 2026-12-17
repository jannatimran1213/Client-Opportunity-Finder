"""
Module 7 - Meeting automation & automatic HTML/Text invitation emails.

Features integrated from FYP Main Final + enhanced email delivery:
  * Templates .............. discovery, audit_walkthrough, proposal, follow_up, onboarding
  * Next free slot ......... picks first free working-hours slot (Mon-Sat 09:00-18:00) without clashes
  * Attendee + link ........ pulls attendee details from lead; generates Jitsi video link if omitted
  * Agenda ................. built from template + lead audit findings (AI when configured)
  * Automatic email invite . generates polished HTML + plain-text email (with full details, agenda,
                             meeting link CTA + fallback URL, Google Calendar button) and sends via
                             connected EmailAccount (Gmail/SMTP), global SMTP, or Resend without blocking
  * Live status ............ upcoming -> starting_soon -> ongoing -> awaiting_outcome + auto-complete
  * Minutes ................ generates summary + action items from outcome notes (AI or rules)
"""
import asyncio
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlencode

from sqlalchemy import select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.meeting import FollowUp, Meeting, Notification, Reminder
from app.services.email.formatter import format_meeting_invite_email

logger = logging.getLogger(__name__)

TEMPLATES: Dict[str, Dict[str, Any]] = {
    "discovery": {
        "label": "Discovery call",
        "title": "Discovery call with {name}",
        "duration": 30,
        "follow_up_days": 2,
        "agenda": [
            "Introductions (2 min)",
            "Their goals and current challenges",
            "What we found on their website",
            "How we can help + rough pricing",
            "Agree the next step",
        ],
    },
    "audit_walkthrough": {
        "label": "Website audit walkthrough",
        "title": "Website audit walkthrough - {name}",
        "duration": 45,
        "follow_up_days": 2,
        "agenda": [
            "Quick recap of the audit scores",
            "Top issues found (speed, SEO, mobile, security)",
            "Fix plan and timeline",
            "Questions",
            "Proposal and next step",
        ],
    },
    "proposal": {
        "label": "Proposal review",
        "title": "Proposal review - {name}",
        "duration": 30,
        "follow_up_days": 3,
        "agenda": [
            "Walk through the proposal",
            "Scope, timeline and price",
            "Answer objections",
            "Decision / sign-off date",
        ],
    },
    "follow_up": {
        "label": "Follow-up call",
        "title": "Follow-up call - {name}",
        "duration": 15,
        "follow_up_days": 3,
        "agenda": [
            "Check progress since last call",
            "Open questions",
            "Confirm next step",
        ],
    },
    "onboarding": {
        "label": "Client onboarding",
        "title": "Onboarding kick-off - {name}",
        "duration": 60,
        "follow_up_days": 7,
        "agenda": [
            "Welcome and team introductions",
            "Access and accounts needed",
            "Milestones and deadlines",
            "Communication plan",
            "Action items",
        ],
    },
}
DEFAULT_TEMPLATE = "discovery"
WORK_START_HOUR, WORK_END_HOUR = 9, 18
WORK_DAYS = {0, 1, 2, 3, 4, 5}  # Mon-Sat


def aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def templates_list() -> List[Dict[str, Any]]:
    return [
        {
            "id": k,
            "label": v["label"],
            "duration_minutes": v["duration"],
            "follow_up_days": v["follow_up_days"],
            "agenda": v["agenda"],
        }
        for k, v in TEMPLATES.items()
    ]


def template(key: Optional[str]) -> Dict[str, Any]:
    return TEMPLATES.get(key or DEFAULT_TEMPLATE) or TEMPLATES[DEFAULT_TEMPLATE]


def phase(m: Meeting, now: Optional[datetime] = None) -> str:
    """Live status from the clock - nobody has to click 'start' or 'end'."""
    now = now or datetime.now(timezone.utc)
    if m.status in ("cancelled", "no_show"):
        return m.status
    if m.status == "completed":
        return "completed"
    start = aware(m.start_at)
    end = aware(m.end_at) or (start + timedelta(minutes=30))
    if now < start - timedelta(minutes=15):
        return "upcoming"
    if now < start:
        return "starting_soon"
    if now <= end:
        return "ongoing"
    return "awaiting_outcome"


def auto_meeting_link(title: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title or "meeting").strip("-")[:40] or "meeting"
    return f"https://meet.jit.si/OrbiScout-{slug}-{secrets.token_hex(4)}"


def google_calendar_link(m: Meeting) -> str:
    fmt = lambda d: aware(d).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: E731
    end = m.end_at or m.start_at + timedelta(minutes=30)
    details = (m.agenda or m.notes or "") + (f"\n\nJoin: {m.meeting_link}" if m.meeting_link else "")
    return "https://calendar.google.com/calendar/render?" + urlencode(
        {
            "action": "TEMPLATE",
            "text": m.title,
            "dates": f"{fmt(m.start_at)}/{fmt(end)}",
            "details": details[:1500],
            "location": m.location or m.meeting_link or "",
        },
        quote_via=quote,
    )


async def next_free_slot(
    db,
    workspace_id,
    duration_minutes: int = 30,
    tz_offset_minutes: int = 0,
    after: Optional[datetime] = None,
    days_ahead: int = 14,
) -> Optional[datetime]:
    """First free working-hours slot (local time = UTC + tz_offset) at least 1 hour from now."""
    now = datetime.now(timezone.utc)
    earliest = max(aware(after) or now, now + timedelta(hours=1))
    offset = timedelta(minutes=tz_offset_minutes)
    horizon = earliest + timedelta(days=days_ahead)
    busy = (
        await db.execute(
            select(Meeting).where(
                Meeting.workspace_id == workspace_id,
                Meeting.status == "scheduled",
                Meeting.start_at < horizon,
                Meeting.end_at > earliest,
            )
        )
    ).scalars().all()
    step = timedelta(minutes=30)
    dur = timedelta(minutes=max(5, duration_minutes))
    local = earliest + offset
    local = local.replace(second=0, microsecond=0) + timedelta(minutes=(30 - local.minute % 30) % 30)
    while local - offset < horizon:
        end_local = local + dur
        in_hours = (
            local.weekday() in WORK_DAYS
            and local.hour >= WORK_START_HOUR
            and end_local.date() == local.date()
            and end_local.hour * 60 + end_local.minute <= WORK_END_HOUR * 60
        )
        if in_hours:
            start = local - offset
            if not any(
                aware(b.start_at) < start + dur and (aware(b.end_at) or aware(b.start_at)) > start
                for b in busy
            ):
                return start
        local += step
    return None


def _audit_points(lead) -> List[str]:
    if not lead:
        return []
    pts = []
    for label, val in (
        ("SEO", getattr(lead, "seo_score", None)),
        ("SSL / security", getattr(lead, "ssl_score", None)),
        ("Page speed", getattr(lead, "load_speed_score", None)),
        ("Mobile friendliness", getattr(lead, "responsiveness_score", None)),
        ("Image alt text", getattr(lead, "image_alt_score", None)),
    ):
        if val is not None and val < 3:
            pts.append(f"{label} is weak ({val:.1f}/5)")
    return pts[:3]


async def build_agenda(template_key: Optional[str], lead=None) -> str:
    t = template(template_key)
    items = list(t["agenda"])
    pts = _audit_points(lead)
    if pts:
        items.insert(min(2, len(items)), "Audit findings to discuss: " + "; ".join(pts))
    agenda = "\n".join(f"{i + 1}. {x}" for i, x in enumerate(items))
    try:
        from app.services.copywriter import llm

        if llm.available() and lead is not None:
            prompt = (
                f"Write a short meeting agenda (max 6 numbered lines, no intro text) for a '{t['label']}' between a web "
                f"agency and the business '{lead.business_name}' ({lead.category or 'local business'}, {lead.city or ''}). "
                f"Known website issues: {'; '.join(pts) or 'none recorded'}. Base agenda:\n{agenda}"
            )
            out = await asyncio.wait_for(
                llm.chat("You write concise, practical meeting agendas.", prompt, 0.4, 300),
                timeout=12,
            )
            if out and out.strip():
                return out.strip()[:2000]
    except Exception as e:  # noqa: BLE001
        logger.info("AI agenda skipped: %s", e)
    return agenda


_ACTION_RE = re.compile(
    r"\b(will|send|share|prepare|call|email|follow|schedule|review|update|fix|deliver|need to|todo|to do|next)\b",
    re.I,
)


async def generate_minutes(m: Meeting, notes: str) -> Dict[str, Any]:
    """Summary + next steps + suggested follow-up from free-text notes."""
    notes = (notes or "").strip()
    sentences = [s.strip(" -*\u2022\t") for s in re.split(r"[\n.;]+", notes) if len(s.strip()) > 3]
    steps = [s[:200] for s in sentences if _ACTION_RE.search(s)][:6]
    summary = ". ".join(sentences[:3])[:600] + "." if sentences else ""
    result = {
        "summary": summary,
        "next_steps": steps,
        "follow_up_in_days": 3 if steps else 5,
        "source": "rules",
    }
    try:
        from app.services.copywriter import llm

        if llm.available() and notes:
            data = await asyncio.wait_for(
                llm.chat_json(
                    'You turn raw meeting notes into minutes. Answer JSON: {"summary": str, "next_steps": [str], "follow_up_in_days": int}',
                    f"Meeting: {m.title}\nNotes:\n{notes[:4000]}",
                    0.3,
                ),
                timeout=15,
            )
            if isinstance(data, dict) and data.get("summary"):
                result = {
                    "summary": str(data["summary"])[:1500],
                    "next_steps": [str(x)[:200] for x in (data.get("next_steps") or [])][:8],
                    "follow_up_in_days": max(1, min(30, int(data.get("follow_up_in_days") or 3))),
                    "source": llm.provider_name(),
                }
    except Exception as e:  # noqa: BLE001
        logger.info("AI minutes skipped: %s", e)
    return result


def build_invite_email_payload(
    m: Meeting,
    organizer_name: str = "",
    organizer_email: str = "",
    business_name: str = "",
    changed: bool = False,
) -> Dict[str, str]:
    """Compose the polished HTML + plain-text meeting invitation email with full details & link."""
    start = aware(m.start_at)
    end = aware(m.end_at) or (start + timedelta(minutes=30))
    duration_minutes = max(5, int((end - start).total_seconds() // 60))
    tz_label = m.timezone or "UTC"
    when_display = f"{start.strftime('%A, %d %B %Y at %I:%M %p')} ({tz_label})"
    meeting_type = template(m.template)["label"] if m.template else "Scheduled Meeting"
    cal_link = google_calendar_link(m)
    return format_meeting_invite_email(
        title=m.title,
        meeting_type=meeting_type,
        when_display=when_display,
        duration_minutes=duration_minutes,
        attendee_name=m.attendee_name or "",
        business_name=business_name,
        organizer_name=organizer_name or "OrbiScout",
        organizer_email=organizer_email,
        meeting_link=m.meeting_link or "",
        location=m.location or "",
        agenda=m.agenda or "",
        notes=m.notes or "",
        calendar_link=cal_link,
        changed=changed,
    )


async def send_invite(
    m: Meeting,
    organizer_name: str = "",
    changed: bool = False,
    *,
    db=None,
    user_id=None,
    organizer_email: str = "",
    business_name: str = "",
) -> Dict[str, Any]:
    """
    Automatically compose and send a polished HTML + plain-text meeting invite email
    (and optional WhatsApp) to the attendee. Non-blocking: never raises so meeting
    creation/rescheduling always succeeds and clearly reports delivery status.
    """
    sent: List[str] = []
    cal_link = google_calendar_link(m)
    payload = build_invite_email_payload(
        m,
        organizer_name=organizer_name,
        organizer_email=organizer_email,
        business_name=business_name,
        changed=changed,
    )
    email_status = "skipped_no_recipient"
    email_provider = None
    email_error = None

    try:
        if m.attendee_email:
            sent_email_ok = False
            # 1. Try user's connected EmailAccount (Gmail OAuth / custom SMTP) first if db + user_id available
            if db is not None and user_id is not None:
                try:
                    from app.models.email_account import EmailAccount
                    from app.services.email.account_manager import send_via_account

                    accts = (
                        await db.execute(
                            select(EmailAccount)
                            .where(EmailAccount.user_id == user_id, EmailAccount.is_active == True)  # noqa: E712
                            .order_by(EmailAccount.is_default.desc())
                        )
                    ).scalars().all()
                    if accts:
                        res = await send_via_account(
                            accts[0],
                            m.attendee_email,
                            payload["subject"],
                            payload["text"],
                            payload["html"],
                        )
                        if res and res.get("success"):
                            sent.append("email")
                            sent_email_ok = True
                            email_status = "sent"
                            email_provider = f"{accts[0].provider}:{accts[0].email_address}"
                        else:
                            email_error = (res or {}).get("error") or "Connected account send failed"
                            logger.warning("Meeting invite via connected account failed: %s", email_error)
                except Exception as exc:  # noqa: BLE001
                    email_error = str(exc)
                    logger.warning("Meeting invite connected-account lookup error: %s", exc)

            # 2. Fall back to Resend or global SMTP via resend_sender.send_email
            if not sent_email_ok:
                from app.services.email.resend_sender import is_configured, send_email

                if is_configured():
                    loop = asyncio.get_event_loop()
                    res = await loop.run_in_executor(
                        None,
                        lambda: send_email(
                            to_email=m.attendee_email,
                            subject=payload["subject"],
                            body=payload["text"],
                            html_body=payload["html"],
                            from_name=organizer_name or "OrbiScout",
                            reply_to=organizer_email or None,
                            to_name=m.attendee_name,
                        ),
                    )
                    if res.get("success"):
                        sent.append("email")
                        email_status = "sent"
                        email_provider = res.get("provider", "resend")
                        email_error = None
                    else:
                        email_status = "failed"
                        email_error = res.get("error") or email_error or "Email delivery failed"
                        logger.warning("Meeting invite email failed for %s: %s", m.attendee_email, email_error)
                else:
                    email_status = "not_configured"
                    email_error = email_error or "No SMTP or Resend email provider configured."
                    logger.info("Meeting invite email skipped (SMTP/Resend not configured) for %s", m.attendee_email)

        if m.attendee_phone:
            from app.services.channels import whatsapp

            if whatsapp.configured():
                res = await whatsapp.send_text(m.attendee_phone, f"{payload['subject']}\n{payload['text'][:900]}")
                if res.get("success"):
                    sent.append("whatsapp")
    except Exception as e:  # noqa: BLE001
        email_status = "failed"
        email_error = str(e)
        logger.warning("Meeting invite dispatch error: %s", e)

    return {
        "sent_via": sent,
        "email_status": email_status,
        "email_provider": email_provider,
        "email_error": email_error,
        "email_subject": payload["subject"],
        "meeting_link": m.meeting_link,
        "calendar_link": cal_link,
    }


async def auto_progress_meetings(session_factory=None) -> int:
    """Close meetings whose end time passed long ago and queue the follow-up."""
    after = max(0, int(getattr(settings, "AUTO_COMPLETE_MEETINGS_AFTER_MINUTES", 120) or 0))
    if after <= 0:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=after)
    Session = session_factory or AsyncSessionLocal
    done = 0
    async with Session() as db:
        rows = (
            await db.execute(
                select(Meeting).where(Meeting.status == "scheduled", Meeting.end_at < cutoff).limit(200)
            )
        ).scalars().all()
        for m in rows:
            m.status = "completed"
            m.auto_completed = True
            if not m.outcome:
                m.outcome = "Closed automatically after the scheduled end time. Edit the outcome if it did not happen."
            has_fu = (await db.execute(select(FollowUp.id).where(FollowUp.meeting_id == m.id))).first()
            if not has_fu:
                due = datetime.now(timezone.utc) + timedelta(days=template(m.template)["follow_up_days"])
                fu = FollowUp(
                    workspace_id=m.workspace_id,
                    business_id=m.business_id,
                    meeting_id=m.id,
                    title=f"Follow up after: {m.title}",
                    due_at=due,
                    channel="email",
                )
                db.add(fu)
                await db.flush()
                db.add(Reminder(workspace_id=m.workspace_id, follow_up_id=fu.id, remind_at=due, channel="in_app"))
            db.add(
                Notification(
                    workspace_id=m.workspace_id,
                    user_id=m.created_by,
                    title="Meeting closed automatically",
                    body=f"{m.title}: add the outcome/minutes; a follow-up was scheduled.",
                    link="/meetings",
                )
            )
            done += 1
        await db.commit()
    return done

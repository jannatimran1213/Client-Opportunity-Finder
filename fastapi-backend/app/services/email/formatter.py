"""
Shared Automated Email Formatter (OrbiScout).

Generates clean, responsive, table-safe inline-CSS HTML emails alongside crisp
plain-text fallbacks for ALL automated emails across the platform:
  - Meeting invitations & reschedules (with full details + prominent Join Meeting CTA)
  - Personalized AI outreach emails (executive layout with optional audit highlight box)
  - Account verification & transactional emails
  - Automated meeting/follow-up reminder emails
"""
import html as html_lib
import re
from typing import Any, Dict, List, Optional, Tuple


BRAND_NAME = "OrbiScout"
BRAND_PRIMARY = "#0D9488"      # Teal 600
BRAND_SECONDARY = "#0284C7"    # Sky 600
BRAND_DARK = "#0F172A"         # Slate 900
BRAND_TEXT = "#1E293B"         # Slate 800
BRAND_MUTED = "#64748B"        # Slate 500
BRAND_BG = "#F1F5F9"           # Slate 100
BRAND_SURFACE = "#F8FAFC"      # Slate 50
BRAND_BORDER = "#E2E8F0"       # Slate 200


def _esc(val: Any) -> str:
    return html_lib.escape(str(val or ""), quote=True)


def _safe_url(url: Optional[str]) -> str:
    u = str(url or "").strip()
    if u.startswith(("http://", "https://", "mailto:")):
        return _esc(u)
    return ""


def _paragraphs_html(text: str) -> str:
    """Convert plain-text body with blank-line paragraphs and bullet lists into clean HTML."""
    raw = (text or "").replace("\r\n", "\n").strip()
    if not raw:
        return ""
    blocks = re.split(r"\n{2,}", raw)
    parts: List[str] = []
    for block in blocks:
        lines = [line.rstrip() for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        is_list = all(re.match(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", ln) for ln in lines)
        if is_list:
            items = []
            for ln in lines:
                clean = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", ln)
                items.append(
                    f'<li style="margin:0 0 8px 0;color:{BRAND_TEXT};font-size:15px;line-height:1.65;">'
                    f'{_esc(clean)}</li>'
                )
            parts.append(
                f'<ul style="margin:0 0 18px 0;padding-left:20px;">{"".join(items)}</ul>'
            )
        else:
            joined = "<br>".join(_esc(ln) for ln in lines)
            parts.append(
                f'<p style="margin:0 0 16px 0;color:{BRAND_TEXT};font-size:15px;line-height:1.68;">'
                f'{joined}</p>'
            )
    return "\n".join(parts)


def _render_shell(
    *,
    preheader: str,
    badge: str,
    heading: str,
    subheading: str = "",
    body_html: str,
    footer_note: str = "",
    brand_name: str = BRAND_NAME,
    header_gradient: Optional[str] = None,
) -> str:
    grad = header_gradient or f"linear-gradient(135deg, {BRAND_DARK} 0%, #0F2942 52%, {BRAND_PRIMARY} 100%)"
    sub_block = (
        f'<p style="margin:8px 0 0 0;color:#CBD5E1;font-size:14px;line-height:1.5;">{_esc(subheading)}</p>'
        if subheading else ""
    )
    footer_extra = (
        f'<p style="margin:0 0 6px 0;color:{BRAND_MUTED};font-size:12px;line-height:1.5;">{_esc(footer_note)}</p>'
        if footer_note else ""
    )
    return (
        '<!DOCTYPE html>'
        '<html lang="en">'
        '<head>'
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1.0">'
        f'<title>{_esc(heading)}</title>'
        '</head>'
        f'<body style="margin:0;padding:0;background-color:{BRAND_BG};font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased;">'
        f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;">{_esc(preheader)}</div>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{BRAND_BG};padding:28px 12px;">'
        '<tr><td align="center">'
        f'<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;width:100%;background-color:#FFFFFF;border-radius:16px;overflow:hidden;border:1px solid {BRAND_BORDER};box-shadow:0 8px 24px rgba(15,23,42,0.06);">'
        f'<tr><td style="background:{BRAND_DARK};background-image:{grad};padding:28px 32px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">'
        '<tr>'
        f'<td style="font-size:12px;font-weight:700;letter-spacing:0.12em;text-transform:uppercase;color:#5EEAD4;">{_esc(brand_name)}</td>'
        f'<td align="right"><span style="display:inline-block;padding:4px 10px;border-radius:999px;background-color:rgba(255,255,255,0.12);color:#E2E8F0;font-size:11px;font-weight:600;letter-spacing:0.04em;">{_esc(badge)}</span></td>'
        '</tr>'
        '</table>'
        f'<h1 style="margin:14px 0 0 0;color:#FFFFFF;font-size:23px;font-weight:700;line-height:1.3;letter-spacing:-0.02em;">{_esc(heading)}</h1>'
        f'{sub_block}'
        '</td></tr>'
        f'<tr><td style="padding:32px;background-color:#FFFFFF;">{body_html}</td></tr>'
        f'<tr><td style="padding:20px 32px;background-color:{BRAND_SURFACE};border-top:1px solid {BRAND_BORDER};text-align:center;">'
        f'{footer_extra}'
        f'<p style="margin:0;color:#94A3B8;font-size:11px;line-height:1.5;">Sent via {_esc(brand_name)} &middot; Intelligent B2B Client Discovery &amp; Outreach</p>'
        '</td></tr>'
        '</table>'
        '</td></tr></table>'
        '</body></html>'
    )


def format_meeting_invite_email(
    *,
    title: str,
    meeting_type: str = "Meeting",
    when_display: str,
    duration_minutes: int = 30,
    attendee_name: str = "",
    business_name: str = "",
    organizer_name: str = "",
    organizer_email: str = "",
    meeting_link: str = "",
    location: str = "",
    agenda: str = "",
    notes: str = "",
    calendar_link: str = "",
    changed: bool = False,
) -> Dict[str, str]:
    """Return {"subject", "text", "html"} for a polished meeting invitation or reschedule email."""
    action_label = "Updated Meeting Time" if changed else "Meeting Invitation"
    subject = f"{action_label}: {title}"
    greeting_name = attendee_name or business_name or "there"
    org_label = organizer_name or BRAND_NAME
    org_display = f"{org_label} ({organizer_email})" if organizer_email else org_label

    text_lines = [
        f"Hi {greeting_name},",
        "",
        f"{'Your meeting has been rescheduled' if changed else 'You are invited to a meeting'}: {title}",
        "",
        "MEETING DETAILS",
        f"  Type:      {meeting_type}",
        f"  Date/Time: {when_display}",
        f"  Duration:  {duration_minutes} minutes",
        f"  Organizer: {org_display}",
    ]
    if business_name:
        text_lines.append(f"  Company:   {business_name}")
    if location:
        text_lines.append(f"  Location:  {location}")
    if meeting_link:
        text_lines.append(f"  Join Link: {meeting_link}")
    if agenda:
        text_lines += ["", "AGENDA", agenda.strip()]
    if notes:
        text_lines += ["", "NOTES", notes.strip()]
    if calendar_link:
        text_lines += ["", f"Add to Google Calendar: {calendar_link}"]
    text_lines += ["", "Looking forward to speaking with you,", org_label]
    plain_text = "\n".join(text_lines)

    detail_rows: List[Tuple[str, str]] = [
        ("Meeting Type", meeting_type),
        ("Date & Time", when_display),
        ("Duration", f"{duration_minutes} minutes"),
        ("Organizer", org_display),
    ]
    if business_name:
        detail_rows.append(("Organization", business_name))
    if location:
        detail_rows.append(("Location", location))

    rows_html = ""
    for idx, (label, val) in enumerate(detail_rows):
        border = f"border-top:1px solid {BRAND_BORDER};" if idx > 0 else ""
        rows_html += (
            f'<tr>'
            f'<td style="padding:11px 16px;{border}color:{BRAND_MUTED};font-size:13px;font-weight:600;width:130px;vertical-align:top;">{_esc(label)}</td>'
            f'<td style="padding:11px 16px;{border}color:{BRAND_DARK};font-size:14px;font-weight:600;vertical-align:top;">{_esc(val)}</td>'
            f'</tr>'
        )

    safe_join = _safe_url(meeting_link)
    safe_cal = _safe_url(calendar_link)

    cta_html = ""
    if safe_join:
        cta_html += (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 18px 0;">'
            '<tr><td align="center">'
            f'<a href="{safe_join}" target="_blank" style="display:inline-block;padding:14px 30px;background-color:{BRAND_PRIMARY};color:#FFFFFF;text-decoration:none;font-size:15px;font-weight:700;border-radius:10px;letter-spacing:0.01em;">Join Meeting &rarr;</a>'
            '</td></tr>'
            '<tr><td align="center" style="padding-top:10px;">'
            f'<p style="margin:0;color:{BRAND_MUTED};font-size:12px;line-height:1.5;">Direct meeting link: <a href="{safe_join}" target="_blank" style="color:{BRAND_SECONDARY};word-break:break-all;">{safe_join}</a></p>'
            '</td></tr>'
            '</table>'
        )
    if safe_cal:
        cta_html += (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 22px 0;">'
            '<tr><td align="center">'
            f'<a href="{safe_cal}" target="_blank" style="display:inline-block;padding:9px 20px;background-color:{BRAND_SURFACE};color:{BRAND_DARK};border:1px solid {BRAND_BORDER};text-decoration:none;font-size:13px;font-weight:600;border-radius:8px;">+ Add to Google Calendar</a>'
            '</td></tr></table>'
        )

    agenda_html = ""
    if agenda and agenda.strip():
        agenda_lines = [ln.strip() for ln in agenda.strip().splitlines() if ln.strip()]
        bullet_re = re.compile(r"^\d+[.)]\s*|^[-*\u2022]\s*")
        agenda_items = "".join(
            f'<li style="margin:0 0 6px 0;color:{BRAND_TEXT};font-size:14px;line-height:1.6;">{_esc(bullet_re.sub("", ln))}</li>'
            for ln in agenda_lines
        )
        agenda_html = (
            f'<div style="margin:20px 0;padding:18px 20px;background-color:{BRAND_SURFACE};border-left:4px solid {BRAND_PRIMARY};border-radius:0 10px 10px 0;">'
            f'<div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:{BRAND_PRIMARY};margin-bottom:8px;">Meeting Agenda</div>'
            f'<ol style="margin:0;padding-left:18px;">{agenda_items}</ol>'
            '</div>'
        )

    notes_html = ""
    if notes and notes.strip():
        notes_html = (
            '<div style="margin:16px 0;padding:14px 18px;background-color:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;">'
            '<div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:#B45309;margin-bottom:6px;">Additional Notes</div>'
            f'<p style="margin:0;color:#78350F;font-size:14px;line-height:1.6;">{_esc(notes.strip()).replace(chr(10), "<br>")}</p>'
            '</div>'
        )

    intro_text = (
        f"Your meeting with <strong>{_esc(org_label)}</strong> has been updated to a new time. Here are the latest details:"
        if changed
        else f"<strong>{_esc(org_label)}</strong> has scheduled a meeting with you. Everything you need to join is below:"
    )

    body_html = (
        f'<p style="margin:0 0 12px 0;color:{BRAND_TEXT};font-size:15px;line-height:1.6;">Hi {_esc(greeting_name)},</p>'
        f'<p style="margin:0 0 20px 0;color:{BRAND_TEXT};font-size:15px;line-height:1.6;">{intro_text}</p>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{BRAND_SURFACE};border:1px solid {BRAND_BORDER};border-radius:12px;overflow:hidden;">'
        f'{rows_html}'
        '</table>'
        f'{cta_html}'
        f'{agenda_html}'
        f'{notes_html}'
        f'<p style="margin:22px 0 0 0;color:{BRAND_TEXT};font-size:14px;line-height:1.6;">Best regards,<br><strong>{_esc(org_label)}</strong></p>'
    )

    html_doc = _render_shell(
        preheader=f"{action_label}: {title} on {when_display}",
        badge="Rescheduled" if changed else "Scheduled",
        heading=title,
        subheading=f"{when_display}  \u00b7  {duration_minutes} min",
        body_html=body_html,
        footer_note="Need to adjust this time? Simply reply to this email.",
    )
    return {"subject": subject, "text": plain_text, "html": html_doc}


def format_outreach_email(
    *,
    subject: str,
    body: str,
    sender_name: str = "",
    sender_company: str = "",
    business_name: str = "",
    audit_highlights: Optional[List[str]] = None,
    cta_text: str = "",
    cta_url: str = "",
) -> str:
    """Wrap an outreach email in a clean, natural, executive-ready HTML layout."""
    body_parts = _paragraphs_html(body)

    highlights_html = ""
    if audit_highlights:
        items = "".join(
            f'<li style="margin:0 0 6px 0;color:{BRAND_TEXT};font-size:14px;line-height:1.55;">{_esc(item)}</li>'
            for item in audit_highlights[:4]
        )
        highlights_html = (
            f'<div style="margin:20px 0;padding:16px 20px;background-color:{BRAND_SURFACE};border:1px solid {BRAND_BORDER};border-left:4px solid {BRAND_PRIMARY};border-radius:0 10px 10px 0;">'
            f'<div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:{BRAND_PRIMARY};margin-bottom:8px;">Key Website Observations</div>'
            f'<ul style="margin:0;padding-left:18px;">{items}</ul>'
            '</div>'
        )

    safe_cta = _safe_url(cta_url)
    cta_html = ""
    if cta_text and safe_cta:
        cta_html = (
            '<div style="margin:22px 0;">'
            f'<a href="{safe_cta}" target="_blank" style="display:inline-block;padding:12px 24px;background-color:{BRAND_PRIMARY};color:#FFFFFF;text-decoration:none;font-size:14px;font-weight:700;border-radius:8px;">{_esc(cta_text)}</a>'
            '</div>'
        )

    brand = sender_company or BRAND_NAME
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1.0"><title>{_esc(subject)}</title></head>'
        f'<body style="margin:0;padding:0;background-color:{BRAND_BG};font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{BRAND_BG};padding:24px 12px;">'
        '<tr><td align="center">'
        f'<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;width:100%;background-color:#FFFFFF;border-radius:14px;overflow:hidden;border:1px solid {BRAND_BORDER};">'
        f'<tr><td style="height:4px;background:linear-gradient(90deg,{BRAND_PRIMARY},{BRAND_SECONDARY});font-size:0;line-height:0;">&nbsp;</td></tr>'
        f'<tr><td style="padding:30px 32px 26px 32px;">{body_parts}{highlights_html}{cta_html}</td></tr>'
        f'<tr><td style="padding:14px 32px;background-color:{BRAND_SURFACE};border-top:1px solid {BRAND_BORDER};">'
        f'<p style="margin:0;color:#94A3B8;font-size:11px;line-height:1.5;">'
        f'{_esc(sender_name + " · " if sender_name else "")}{_esc(brand)}'
        f'{(" · Prepared for " + _esc(business_name)) if business_name else ""}'
        '</p></td></tr>'
        '</table></td></tr></table></body></html>'
    )


def format_verification_email(*, verify_url: str, user_name: str = "") -> Dict[str, str]:
    """Return {"subject", "text", "html"} for account email verification."""
    safe_link = _safe_url(verify_url)
    greeting = f"Hi {user_name}," if user_name else "Welcome to OrbiScout,"
    subject = "Verify your OrbiScout email address"
    text = (
        f"{greeting}\n\n"
        "Thanks for creating your OrbiScout account. Please verify your email address to activate your workspace:\n\n"
        f"{verify_url}\n\n"
        "This verification link expires in 24 hours. If you did not create an account, you can safely ignore this email.\n\n"
        "Best regards,\nThe OrbiScout Team"
    )
    body_html = (
        f'<p style="margin:0 0 14px 0;color:{BRAND_TEXT};font-size:15px;line-height:1.65;">{_esc(greeting)}</p>'
        f'<p style="margin:0 0 22px 0;color:{BRAND_TEXT};font-size:15px;line-height:1.65;">'
        'Thanks for joining <strong>OrbiScout</strong>. Confirm your email address below to unlock your client discovery, website audit, and outreach workspace.</p>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0;">'
        '<tr><td align="center">'
        f'<a href="{safe_link}" target="_blank" style="display:inline-block;padding:14px 32px;background-color:{BRAND_PRIMARY};color:#FFFFFF;text-decoration:none;font-size:15px;font-weight:700;border-radius:10px;">Verify Email Address</a>'
        '</td></tr></table>'
        f'<p style="margin:18px 0 6px 0;color:{BRAND_MUTED};font-size:13px;">Or copy and paste this link into your browser:</p>'
        f'<p style="margin:0 0 18px 0;font-size:12px;word-break:break-all;"><a href="{safe_link}" style="color:{BRAND_SECONDARY};">{safe_link}</a></p>'
        f'<p style="margin:0;color:{BRAND_MUTED};font-size:13px;">This link expires in 24 hours.</p>'
    )
    html_doc = _render_shell(
        preheader="Confirm your email address to activate your OrbiScout workspace",
        badge="Account Verification",
        heading="Verify your email address",
        subheading="One quick step to activate your workspace",
        body_html=body_html,
        footer_note="If you did not sign up for OrbiScout, you can ignore this message.",
    )
    return {"subject": subject, "text": text, "html": html_doc}


def format_reminder_email(
    *,
    title: str,
    body: str,
    action_label: str = "",
    action_url: str = "",
) -> str:
    """Render a clean HTML email for automated meeting and follow-up reminders."""
    safe_url = _safe_url(action_url)
    btn = ""
    if action_label and safe_url:
        btn = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:22px 0 8px 0;">'
            '<tr><td align="center">'
            f'<a href="{safe_url}" target="_blank" style="display:inline-block;padding:12px 26px;background-color:{BRAND_PRIMARY};color:#FFFFFF;text-decoration:none;font-size:14px;font-weight:700;border-radius:10px;">{_esc(action_label)}</a>'
            '</td></tr></table>'
        )
    content = _paragraphs_html(body) + btn
    return _render_shell(
        preheader=title,
        badge="Reminder",
        heading=title,
        subheading="Automated schedule reminder",
        body_html=content,
    )

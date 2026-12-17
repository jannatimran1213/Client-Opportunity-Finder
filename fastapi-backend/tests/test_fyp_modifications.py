"""
Comprehensive verification suite for all 6 OrbiScout FYP modifications:
  1. Login & Registration Security (unique case-insensitive email + 8+ char strong password policy)
  2. Duplicate Cleanup & Shared Module Integrity
  3. Integrated Meeting Module + Automated Meeting Invite Emails (full details & link)
  4. Audit-Based AI Outreach Emails (LLM prompt + deterministic audit fallback + Copywriter)
  5. Live Website Visual Upgrade (Website Builder templates & responsive HTML/CSS renderer)
  6. Automated HTML Email Formatter (Meeting invites, outreach emails, verification emails)
"""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.core.security import security_manager
from app.schemas.auth import ChangePasswordRequest
from app.schemas.user import UserCreate
from app.services.agents.email_writing_service import EmailWritingAgent, analyze_audit_findings
from app.services.builder.renderer import render_email, render_page
from app.services.builder.templates import instantiate, list_templates
from app.services.copywriter import engine as copywriter_engine
from app.services.email import formatter as email_formatter
from app.services.email import store as email_store
from app.services.meetings import automation as meeting_auto


# ── 1. Auth & Password Security ──────────────────────────────────────────────

@pytest.mark.parametrize(
    "weak_pw",
    [
        "Short1!",          # < 8 chars
        "alllowercase1!",   # no uppercase
        "ALLUPPERCASE1!",   # no lowercase
        "NoNumberHere!",    # no digit
        "NoSpecial123",     # no special char
        "",                 # empty
    ],
)
def test_password_policy_rejects_weak_passwords(weak_pw):
    with pytest.raises(ValueError):
        security_manager.validate_password_policy(weak_pw)
    with pytest.raises(ValidationError):
        UserCreate(email="valid.user@example.com", full_name="Valid User", password=weak_pw)
    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password="OldPassword1!", new_password=weak_pw)


@pytest.mark.parametrize(
    "strong_pw",
    [
        "OrbiScout#2026",
        "StrongPass1!",
        "My$ecure99Pass",
    ],
)
def test_password_policy_accepts_strong_passwords(strong_pw):
    assert security_manager.validate_password_policy(strong_pw) == strong_pw
    u = UserCreate(email="  Alice.Smith@Example.COM  ", full_name="Alice Smith", password=strong_pw)
    assert u.email == "alice.smith@example.com"


def test_email_normalization_case_insensitive():
    assert security_manager.normalize_email("  Minahil.FYP@Example.COM ") == "minahil.fyp@example.com"
    assert security_manager.normalize_email("minahil.fyp@example.com") == security_manager.normalize_email("MINAHIL.FYP@EXAMPLE.COM")


def test_duplicate_email_check_enforced_in_auth_endpoint():
    """Verify signup endpoint enforces case-insensitive email uniqueness in code and DB query."""
    import inspect
    from app.api.v1.endpoints import auth as auth_ep
    src = inspect.getsource(auth_ep.signup)
    assert "func.lower" in src or "normalize_email" in src
    assert "409" in src or "already exists" in src.lower()


# ── 2. Duplicate Cleanup & Shared Utilities ──────────────────────────────────

def test_deduplicated_modules_import_and_routes_mount():
    from app.main import app
    assert app is not None
    paths = set(app.openapi().get("paths", {}).keys())
    assert any("/auth" in p for p in paths)
    assert any("/meetings" in p for p in paths)
    assert any("/outreach" in p for p in paths)
    assert any("/builder" in p for p in paths)
    assert callable(email_store.load_json_list)
    assert callable(email_store.save_json_list)


# ── 3. Integrated Meeting Module + Automated Meeting Emails ──────────────────

def test_meeting_templates_and_auto_link():
    tpls = meeting_auto.templates_list()
    assert len(tpls) >= 4
    link = meeting_auto.auto_meeting_link("Discovery Call with Cedar Dental")
    assert link.startswith("https://")
    assert "orbiscout" in link.lower()


def test_automated_meeting_invite_email_contains_details_and_link():
    start = datetime.now(timezone.utc) + timedelta(days=1)
    end = start + timedelta(minutes=30)
    fake_meeting = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000001",
        title="Website Audit Walkthrough — Cedar Dental",
        template="audit_walkthrough",
        start_at=start,
        end_at=end,
        duration_minutes=30,
        timezone="UTC",
        attendee_name="Dr. Sara",
        attendee_email="sara@cedardental.ae",
        attendee_phone="+971500000000",
        location="Online Video Call",
        meeting_link="https://meet.jit.si/orbiscout-cedar-dental",
        agenda="1. Review 6-point audit\n2. Prioritize mobile speed fixes\n3. Agree timeline",
        notes="Bring current hosting credentials if handy.",
    )
    payload = meeting_auto.build_invite_email_payload(
        fake_meeting,
        organizer_name="Minahil Fatima",
        organizer_email="minahil@orbiscout.io",
        business_name="Cedar Dental Studio",
        changed=False,
    )
    assert "Website Audit Walkthrough" in payload["subject"]
    assert "https://meet.jit.si/orbiscout-cedar-dental" in payload["text"]
    assert "https://meet.jit.si/orbiscout-cedar-dental" in payload["html"]
    assert "Join Meeting" in payload["html"]
    assert "Dr. Sara" in payload["html"]
    assert "Cedar Dental Studio" in payload["html"]
    assert "Review 6-point audit" in payload["html"]

    # Also verify reschedule email
    resched = meeting_auto.build_invite_email_payload(
        fake_meeting,
        organizer_name="Minahil Fatima",
        changed=True,
    )
    assert "Updated Meeting Time" in resched["subject"]
    assert "Rescheduled" in resched["html"]


# ── 4. Audit-Based AI Outreach Emails ────────────────────────────────────────

def test_outreach_email_uses_real_audit_findings_and_formats_html():
    agent = EmailWritingAgent()
    agent.groq_api_key = ""  # Exercise deterministic audit-driven fallback

    res = agent.generate_email(
        business_name="Cedar Dental Studio",
        website_url="https://www.cedardental.ae",
        seo_score=1.5,
        ssl_score=5.0,
        load_speed_score=1.2,
        responsiveness_score=2.0,
        social_links_score=4.5,
        image_alt_score=1.0,
        industry="Dental Clinic",
        location="Dubai",
        specific_issues=[
            "Homepage loads in 5.4s due to unoptimized hero media",
            "Missing meta description and H1 heading on homepage",
        ],
        sender_name="Minahil Fatima",
        sender_company="OrbiScout Digital",
    )

    assert len(res["subject_lines"]) == 3
    assert any("Cedar Dental Studio" in s for s in res["subject_lines"])
    body = res["email_body"]
    assert "Cedar Dental Studio" in body
    assert "cedardental.ae" in body
    assert "5.4s" in body or "meta description" in body.lower()
    assert "HTTPS/SSL" in body or "social" in body.lower()
    assert "I hope this email finds you well" not in body
    assert len(res["audit_findings"]) >= 2
    assert "<html" in res["html_body"].lower()
    assert "Key Website Observations" in res["html_body"]


def test_copywriter_engine_audit_grounded_outreach():
    lead = {
        "business_name": "Marina Roast House",
        "city": "Dubai Marina",
        "website": "https://marinaroast.ae",
        "category": "restaurant",
    }
    audit = {
        "speed_score": 32,
        "mobile_score": 45,
        "security_score": 95,
        "seo_score": 40,
        "leaks": ["Hero images exceed 4MB causing slow mobile load"],
    }
    with patch.object(copywriter_engine.llm, "available", return_value=False):
        out = asyncio.run(
            copywriter_engine.generate_email(
                lead, audit=audit, sender={"name": "Minahil", "company": "OrbiScout"}
            )
        )
    assert "Marina Roast House" in out["body"]
    assert "Hero images exceed 4MB" in out["body"]
    assert out["subject"] and "Marina Roast House" in out["subject"]
    assert "<html" in out["html_body"].lower()


# ── 5 & 6. Automated Email HTML + Website Builder Visual Templates ───────────

def test_outreach_html_formatter_renders_clean_html():
    html = email_formatter.format_outreach_email(
        subject="Quick note on Cedar Dental's page speed",
        body="Hi Cedar Dental team,\n\nWe noticed two easy wins on your site:\n- Slow hero image loading\n- Missing meta tags\n\nOpen to a quick chat?",
        sender_name="Minahil",
        sender_company="OrbiScout",
        business_name="Cedar Dental",
        audit_highlights=["Slow hero image loading — compress images for sub-2s speed."],
    )
    assert "<!DOCTYPE html>" in html
    assert "Key Website Observations" in html
    assert "Slow hero image loading" in html
    assert "OrbiScout" in html


def test_website_builder_templates_and_renderer_clean_utf8_and_modern_css():
    tpls = list_templates()
    assert len(tpls) >= 8
    for entry in tpls:
        inst = instantiate(entry["key"])
        if inst["kind"] == "page":
            html = render_page(inst["blocks"], inst["theme"], title=inst["name"])
            assert "<!DOCTYPE html>" in html
            assert "site-nav" in html
            assert "hero-inner" in html
            assert "fonts.googleapis.com" in html
            # Ensure zero mojibake artifacts remain
            for bad in ("Ã", "â€", "ðŸ", "Â©"):
                assert bad not in html, f"Mojibake {bad!r} found in template {entry['key']}"
        else:
            html = render_email(inst["blocks"], inst["theme"], title=inst["name"])
            assert "<!DOCTYPE html>" in html
            for bad in ("Ã", "â€", "ðŸ", "Â©"):
                assert bad not in html, f"Mojibake {bad!r} found in email template {entry['key']}"

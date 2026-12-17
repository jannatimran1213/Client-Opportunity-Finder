"""
Outreach Endpoints - Audit-based AI email generation, formatted HTML sending, and full pipeline.

The frontend calls:
    GET  /smtp-status           -> check if email sending is configured
    POST /generate              -> AI-generate an audit-grounded outreach email
    POST /send                  -> send formatted email + create inbox thread
    POST /generate-email        -> (legacy) generate email with audit scores
    POST /extract-business-data -> extract business info from website
    POST /send-email            -> (legacy) send via Resend/SMTP
    POST /full-pipeline         -> audit -> extract -> generate in one shot
"""
import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api import deps
from app.core.config import settings
from app.db.session import get_db
from app.models.email_account import EmailAccount
from app.models.user import User
from app.schemas.outreach import (
    EmailGenerationRequest,
    EmailSendRequest,
    EmailSendResponse,
    ExtractBusinessDataRequest,
)
from app.services.agents.business_Data_Extractor_Agent import BusinessDataExtractorAgent
from app.services.agents.email_writing_service import EmailWritingAgent
from app.services.email.formatter import format_outreach_email
from app.services.email.store import (
    MESSAGES_FILE,
    THREADS_FILE,
    any_email_configured as _any_email_configured,
    gmail_configured as _gmail_configured,
    load_json_list as _load,
    resend_configured as _resend_configured,
    save_json_list as _save,
    smtp_configured as _smtp_configured,
)

router = APIRouter()

executor = ThreadPoolExecutor(max_workers=4)


class QuickGenerateRequest(BaseModel):
    business_name: str
    business_email: Optional[str] = None
    business_website: Optional[str] = None
    business_industry: Optional[str] = None
    business_location: Optional[str] = None
    audit_data: Optional[dict] = None
    sender_name: Optional[str] = "Your Name"
    sender_company: Optional[str] = "Your Company"
    services_offered: Optional[str] = "Web development, SEO optimization, digital marketing"
    tone: Optional[str] = "professional"


class QuickSendRequest(BaseModel):
    to_email: str
    subject: str
    body: str
    to_name: Optional[str] = None
    business_name: Optional[str] = None
    html_body: Optional[str] = None
    account_id: Optional[str] = None


class GenerateReplyRequest(BaseModel):
    chat_history: list
    prompt_instruction: str


class PipelineRequest(BaseModel):
    website_url: str
    sender_name: Optional[str] = None
    sender_company: Optional[str] = None
    services_offered: Optional[str] = None


def _extract_section_score(audit: dict, *keys: str, default: float = 0.0) -> float:
    scores_obj = audit.get("scores") if isinstance(audit.get("scores"), dict) else {}
    for key in keys:
        if key in scores_obj and scores_obj[key] is not None:
            return float(scores_obj[key])
        section = audit.get(key)
        if isinstance(section, dict) and section.get("score") is not None:
            return float(section["score"])
        if isinstance(section, (int, float)):
            return float(section)
    return default


@router.get("/smtp-status")
async def smtp_status():
    """Return whether email sending is configured (Resend, Gmail, or SMTP)."""
    return {
        "configured": _any_email_configured(),
        "provider": (
            "resend" if _resend_configured()
            else "gmail" if _gmail_configured()
            else "smtp" if _smtp_configured()
            else "none"
        ),
    }


@router.post("/generate")
async def generate_outreach_email(request: QuickGenerateRequest):
    """Generate a personalized, audit-grounded outreach email using AI with deterministic fallback."""
    try:
        agent = EmailWritingAgent()
        audit = request.audit_data or {}

        seo = audit.get("seo_metadata", audit.get("seo", {}))
        ssl = audit.get("ssl_certificate", audit.get("ssl", {}))
        speed = audit.get("load_speed", {})
        mobile = audit.get("responsiveness", {})
        social = audit.get("social_links", {})
        images = audit.get("image_alt_tags", audit.get("image_alt", {}))

        seo_score = _extract_section_score(audit, "seo_metadata", "seo", "seo_score", default=0.0)
        ssl_score = _extract_section_score(audit, "ssl_certificate", "ssl", "ssl_score", "security_score", default=0.0)
        speed_score = _extract_section_score(audit, "load_speed", "load_speed_score", "speed_score", default=0.0)
        mobile_score = _extract_section_score(audit, "responsiveness", "responsiveness_score", "mobile_score", default=0.0)
        social_score = _extract_section_score(audit, "social_links", "social_links_score", default=0.0)
        images_score = _extract_section_score(audit, "image_alt_tags", "image_alt", "image_alt_score", default=0.0)

        specific_issues: List[str] = []
        for section in (seo, ssl, speed, mobile, social, images):
            if isinstance(section, dict):
                specific_issues.extend(section.get("flaws", [])[:2])
                specific_issues.extend(section.get("issues", [])[:2])
        if isinstance(audit.get("leaks"), list):
            specific_issues.extend(audit["leaks"][:3])
        if isinstance(audit.get("specific_issues"), list):
            specific_issues.extend(audit["specific_issues"][:4])

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            executor,
            lambda: agent.generate_email(
                business_name=request.business_name,
                website_url=request.business_website or "",
                seo_score=seo_score,
                ssl_score=ssl_score,
                load_speed_score=speed_score,
                responsiveness_score=mobile_score,
                social_links_score=social_score,
                image_alt_score=images_score,
                industry=request.business_industry,
                location=request.business_location,
                specific_issues=specific_issues[:8] if specific_issues else None,
                audit_details=audit,
                sender_name=request.sender_name,
                sender_company=request.sender_company,
                services_offered=request.services_offered,
                tone=request.tone,
            ),
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-reply")
async def generate_reply_email(request: GenerateReplyRequest):
    """Generate an email reply using AI context."""
    try:
        agent = EmailWritingAgent()
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            executor,
            lambda: agent.generate_reply(
                chat_history=request.chat_history,
                prompt_instruction=request.prompt_instruction,
            ),
        )
        return {"reply_body": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send")
async def send_outreach_email(
    request: QuickSendRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """Send a cleanly formatted HTML + text outreach email and record the inbox thread."""
    loop = asyncio.get_event_loop()
    from app.services.email.resend_sender import send_email as resend_send

    reply_to_email = None
    if db and current_user:
        result_accounts = await db.execute(
            select(EmailAccount).where(EmailAccount.user_id == current_user.id, EmailAccount.is_active == True)
        )
        accounts = result_accounts.scalars().all()
        if accounts:
            reply_to_email = accounts[0].email_address

    if not reply_to_email:
        reply_to_email = getattr(settings, "SMTP_USER", None) or getattr(settings, "IMAP_USER", None)

    rendered_html = request.html_body or format_outreach_email(
        subject=request.subject,
        body=request.body,
        sender_name=getattr(current_user, "full_name", "") or "",
        sender_company=settings.SMTP_FROM_NAME or settings.RESEND_FROM_NAME or "OrbiScout",
        business_name=request.business_name or request.to_name or "",
    )

    if _smtp_configured():
        from app.services.email.smtp_sender import send_email as smtp_send
        from_email = settings.SMTP_FROM_EMAIL or settings.SMTP_USER
        from_name = settings.SMTP_FROM_NAME or "OrbiScout"
        result = await loop.run_in_executor(
            executor,
            lambda: smtp_send(
                host=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                user=settings.SMTP_USER,
                password=settings.SMTP_PASSWORD,
                from_name=from_name,
                to_email=request.to_email,
                subject=request.subject,
                body=request.body,
                html_body=rendered_html,
                reply_to=reply_to_email if reply_to_email != settings.SMTP_USER else None,
            ),
        )
    else:
        from_email = settings.RESEND_FROM_EMAIL or "team@elvionsolutions.com"
        from_name = settings.RESEND_FROM_NAME or "OrbiScout"
        result = await loop.run_in_executor(
            executor,
            lambda: resend_send(
                to_email=request.to_email,
                subject=request.subject,
                body=request.body,
                html_body=rendered_html,
                from_name=from_name,
                from_email=from_email,
                to_name=request.to_name,
                reply_to=reply_to_email,
            ),
        )

    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("error", "Send failed"))

    message_id = result.get("message_id") or str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    threads = _load(THREADS_FILE)
    thread = next((t for t in threads if t.get("contact_email") == request.to_email), None)
    if not thread:
        thread_id = str(uuid.uuid4())
        thread = {
            "id": thread_id,
            "contact_email": request.to_email,
            "contact_name": request.to_name or request.business_name or request.to_email.split("@")[0],
            "subject": request.subject,
            "status": "active",
            "message_count": 1,
            "last_message_at": now,
            "created_at": now,
            "updated_at": now,
        }
        threads.append(thread)
    else:
        thread_id = thread["id"]
        thread["last_message_at"] = now
        thread["message_count"] = thread.get("message_count", 0) + 1
        thread["updated_at"] = now

    _save(THREADS_FILE, threads)

    messages = _load(MESSAGES_FILE)
    messages.append({
        "id": message_id,
        "thread_id": thread_id,
        "direction": "outbound",
        "from_email": from_email,
        "from_name": from_name,
        "to_email": request.to_email,
        "to_name": request.to_name or request.business_name or "",
        "subject": request.subject,
        "body": request.body,
        "html_body": rendered_html,
        "status": "sent",
        "sent_at": result.get("sent_at") or now,
        "created_at": now,
    })
    _save(MESSAGES_FILE, messages)

    return {
        "success": True,
        "message_id": message_id,
        "thread_id": thread_id,
        "sent_at": result.get("sent_at") or now,
    }


@router.post("/generate-email", response_model=dict)
async def generate_email(request: EmailGenerationRequest):
    """Generate a personalized audit-based outreach email using explicit audit scores."""
    try:
        agent = EmailWritingAgent()
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            executor,
            lambda: agent.generate_email(
                business_name=request.business_name,
                website_url=request.website_url,
                seo_score=request.seo_score,
                ssl_score=request.ssl_score,
                load_speed_score=request.load_speed_score,
                responsiveness_score=request.responsiveness_score,
                social_links_score=request.social_links_score,
                image_alt_score=request.image_alt_score,
                industry=request.industry,
                location=request.location,
                target_audience=request.target_audience,
                business_goal=request.business_goal,
                specific_issues=request.specific_issues,
                additional_notes=request.additional_notes,
            ),
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/extract-business-data", response_model=dict)
async def extract_business_data(request: ExtractBusinessDataRequest):
    """Extract business information from a website using AI."""
    try:
        agent = BusinessDataExtractorAgent()
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            executor,
            lambda: agent.extract_business_data(
                website_url=request.website_url,
                business_name=request.business_name,
            ),
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/full-pipeline")
async def run_full_pipeline(request: PipelineRequest):
    """Run the complete pipeline: 1. Audit website -> 2. Extract business data -> 3. Generate audit-based email."""
    try:
        from app.services.website_audit.orchestrator import WebsiteAuditOrchestrator

        loop = asyncio.get_event_loop()

        audit_orchestrator = WebsiteAuditOrchestrator()
        audit_result = await loop.run_in_executor(
            executor,
            lambda: audit_orchestrator.run_audit(request.website_url),
        )

        extractor = BusinessDataExtractorAgent()
        business_data = await loop.run_in_executor(
            executor,
            lambda: extractor.extract_business_data(request.website_url),
        )

        email_agent = EmailWritingAgent()

        scores = {
            "seo": audit_result.seo.score if audit_result.seo else 0,
            "ssl": audit_result.ssl.score if audit_result.ssl else 0,
            "load_speed": audit_result.load_speed.score if audit_result.load_speed else 0,
            "responsiveness": audit_result.responsiveness.score if audit_result.responsiveness else 0,
            "social_links": audit_result.social_links.score if audit_result.social_links else 0,
            "image_alt": audit_result.image_alt.score if audit_result.image_alt else 0,
        }

        specific_issues: List[str] = []
        for module in (
            audit_result.seo,
            audit_result.ssl,
            audit_result.load_speed,
            audit_result.responsiveness,
            audit_result.social_links,
            audit_result.image_alt,
        ):
            if module and getattr(module, "flaws", None):
                specific_issues.extend(module.flaws[:2])

        email_result = await loop.run_in_executor(
            executor,
            lambda: email_agent.generate_email(
                business_name=business_data.get("business_name", "Unknown"),
                website_url=request.website_url,
                seo_score=scores["seo"],
                ssl_score=scores["ssl"],
                load_speed_score=scores["load_speed"],
                responsiveness_score=scores["responsiveness"],
                social_links_score=scores["social_links"],
                image_alt_score=scores["image_alt"],
                industry=business_data.get("industry"),
                location=business_data.get("location"),
                target_audience=business_data.get("target_audience"),
                specific_issues=specific_issues[:8] if specific_issues else None,
                sender_name=request.sender_name,
                sender_company=request.sender_company,
                services_offered=request.services_offered,
            ),
        )

        return {
            "pipeline_status": "completed",
            "website_url": request.website_url,
            "audit": {
                "overall_score": audit_result.overall_score,
                "scores": scores,
                "summary": audit_result.summary,
                "recommendations": audit_result.recommendations,
            },
            "business": business_data,
            "email": email_result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send-email", response_model=EmailSendResponse)
async def send_email_legacy(
    request: EmailSendRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    """Send an email via configured provider (Resend preferred, SMTP fallback) with HTML formatting."""
    loop = asyncio.get_event_loop()

    reply_to_email = request.reply_to
    if not reply_to_email:
        result_accounts = await db.execute(
            select(EmailAccount).where(EmailAccount.user_id == current_user.id, EmailAccount.is_active == True)
        )
        accounts = result_accounts.scalars().all()
        if accounts:
            reply_to_email = accounts[0].email_address

    rendered_html = request.html_body or format_outreach_email(
        subject=request.subject,
        body=request.body,
        sender_name=getattr(current_user, "full_name", "") or "",
        sender_company=settings.SMTP_FROM_NAME or settings.RESEND_FROM_NAME or "OrbiScout",
        business_name=request.to_name or "",
    )

    if _resend_configured():
        from app.services.email.resend_sender import send_email as resend_send
        result = await loop.run_in_executor(
            executor,
            lambda: resend_send(
                to_email=request.to_email,
                subject=request.subject,
                body=request.body,
                html_body=rendered_html,
                to_name=request.to_name,
                reply_to=reply_to_email,
            ),
        )
        return EmailSendResponse(
            success=result["success"],
            message_id=result.get("message_id"),
            error=result.get("error"),
            sent_at=datetime.utcnow() if result["success"] else None,
        )

    if not _smtp_configured():
        raise HTTPException(
            status_code=400,
            detail="Email not configured. Set RESEND_API_KEY or SMTP_USER/PASSWORD in .env",
        )

    from app.services.email.smtp_sender import send_email as smtp_send
    result = await loop.run_in_executor(
        executor,
        lambda: smtp_send(
            host=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            user=settings.SMTP_USER,
            password=settings.SMTP_PASSWORD,
            from_name=settings.SMTP_FROM_NAME or "OrbiScout",
            to_email=request.to_email,
            subject=request.subject,
            body=request.body,
            html_body=rendered_html,
            reply_to=reply_to_email,
        ),
    )
    return EmailSendResponse(
        success=bool(result.get("success")),
        message_id=result.get("message_id"),
        error=result.get("error"),
        sent_at=datetime.utcnow() if result.get("success") else None,
    )

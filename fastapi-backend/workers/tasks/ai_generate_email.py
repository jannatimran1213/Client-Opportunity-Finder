"""Celery task: AI copywriter for one lead (icebreaker + email) without a database round-trip."""
import asyncio

from app.core.celery_app import celery_app


@celery_app.task(name="workers.tasks.ai_generate_email.generate")
def generate(lead: dict, audit: dict = None, sender: dict = None, channel: str = "email", tone: str = "professional") -> dict:
    from app.services.copywriter import engine
    return asyncio.run(engine.generate_email(lead, audit, sender, tone, channel))

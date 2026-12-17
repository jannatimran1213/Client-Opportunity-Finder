"""Celery task: send one email over SMTP (used for platform mail when the API should not block)."""
from app.core.celery_app import celery_app


@celery_app.task(name="workers.tasks.smtp_send.send_smtp_email", autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_smtp_email(host: str, port: int, user: str, password_encrypted: str, from_name: str, to_email: str,
                    subject: str, body: str, html_body: str = None) -> dict:
    from app.core.security import security_manager
    from app.services.email.smtp_sender import send_email
    return send_email(host=host, port=port, user=user, password=security_manager.decrypt(password_encrypted),
                      from_name=from_name, to_email=to_email, subject=subject, body=body, html_body=html_body)

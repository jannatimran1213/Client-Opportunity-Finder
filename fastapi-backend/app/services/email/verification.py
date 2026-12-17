"""Account verification email sender using the shared OrbiScout HTML email formatter."""
from app.services.email.formatter import format_verification_email
from app.services.email.resend_sender import send_email


def send_verification_email(email: str, token: str, frontend_url: str, user_name: str = "") -> bool:
    verify_url = f"{frontend_url.rstrip('/')}/verify-email?token={token}"
    rendered = format_verification_email(verify_url=verify_url, user_name=user_name)
    result = send_email(
        to_email=email,
        subject=rendered["subject"],
        body=rendered["text"],
        html_body=rendered["html"],
    )
    return bool(result.get("success", False))

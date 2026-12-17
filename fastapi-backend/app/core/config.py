"""
Application configuration using Pydantic Settings
"""
import os
from pathlib import Path
from functools import lru_cache
from typing import Optional, List

from pydantic_settings import BaseSettings
from pydantic import Field, model_validator


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Application
    APP_NAME: str = "OrbiScout - AI Client Hunting & Outreach"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    SECRET_KEY: str = Field(default="your-secret-key-change-in-production")
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Database (Supabase PostgreSQL)
    DATABASE_URL: str = Field(default="postgresql+asyncpg://postgres:postgres@localhost:5432/ai_client_hunt")
    
    # Redis (for caching/celery)
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    
    # CORS
    ALLOWED_ORIGINS: List[str] = ["*"]
    
    # OSM Configuration
    OSM_CONTACT_EMAIL: str = Field(default="your_email@gmail.com")
    OSM_DEFAULT_RADIUS: int = 8000
    OSM_MAX_RESULTS: int = 200
    
    # Groq API (for AI agents)
    GROQ_API_KEY: Optional[str] = Field(default=None)
    
    # OpenAI API (alternative)
    OPENAI_API_KEY: Optional[str] = Field(default=None)
    
    # Grok API (X.AI - for business data extraction)
    GROK_API_KEY: Optional[str] = Field(default=None)
    GROK_API_BASE_URL: str = "https://api.x.ai/v1"
    
    # Resend API (email sending)
    RESEND_API_KEY: Optional[str] = Field(default=None)
    RESEND_FROM_EMAIL: str = Field(default="team@elvionsolutions.com")
    RESEND_FROM_NAME: str = Field(default="Elvion Solutions")
    
    # Gmail API Configuration (preferred over SMTP/IMAP)
    # Run scripts/gmail_auth.py once to get GMAIL_REFRESH_TOKEN
    GMAIL_CLIENT_ID: Optional[str] = Field(default=None)
    GMAIL_CLIENT_SECRET: Optional[str] = Field(default=None)
    GMAIL_REFRESH_TOKEN: Optional[str] = Field(default=None)

    # SMTP Configuration (fallback when Gmail API is not configured)
    SMTP_HOST: str = Field(default="smtp.hostinger.com")
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = Field(default=None)
    SMTP_PASSWORD: Optional[str] = Field(default=None)
    SMTP_FROM_EMAIL: Optional[str] = Field(default=None)
    SMTP_FROM_NAME: str = "OrbiScout"
    
    # IMAP Configuration (system sender inbox - e.g. team@elvionsolutions.com)
    IMAP_HOST: str = Field(default="imap.hostinger.com")
    IMAP_PORT: int = 993
    IMAP_USER: Optional[str] = Field(default=None)
    IMAP_PASSWORD: Optional[str] = Field(default=None)

    # Google OAuth (for per-user email connections)
    GOOGLE_CLIENT_ID: Optional[str] = Field(default=None)
    GOOGLE_CLIENT_SECRET: Optional[str] = Field(default=None)


    # Encryption key for storing tokens/passwords at rest (Fernet)
    # If not set, a key is derived from SECRET_KEY automatically
    ENCRYPTION_KEY: Optional[str] = Field(default=None)

    # URLs (for OAuth callbacks and redirects)
    BACKEND_URL: str = Field(default="http://localhost:8000")
    FRONTEND_URL: str = Field(default="http://localhost:3000")

    # Admin Portal Credentials
    ADMIN_EMAIL: str = Field(default="admin@example.com")
    ADMIN_PASSWORD: str = Field(default="admin123")

    # == 32-feature release ===================================================
    # Module 1 - Sign Up & SaaS access
    ALLOW_PUBLIC_SIGNUP: bool = True
    # When True (and RESEND_API_KEY is set) new accounts must click the email link first
    REQUIRE_EMAIL_VERIFICATION: bool = False

    # Module 1 - Subscription engine (Stripe). Leave STRIPE_SECRET_KEY empty for test/mock mode.
    BILLING_MODE: str = "auto"  # auto (live if Stripe key present, else test) | test | live
    STRIPE_SECRET_KEY: Optional[str] = Field(default=None)
    STRIPE_WEBHOOK_SECRET: Optional[str] = Field(default=None)
    STRIPE_PRICE_BASIC_MONTHLY: Optional[str] = Field(default=None)
    STRIPE_PRICE_BASIC_YEARLY: Optional[str] = Field(default=None)
    STRIPE_PRICE_PRO_MONTHLY: Optional[str] = Field(default=None)
    STRIPE_PRICE_PRO_YEARLY: Optional[str] = Field(default=None)
    STRIPE_PRICE_ENTERPRISE_MONTHLY: Optional[str] = Field(default=None)
    STRIPE_PRICE_ENTERPRISE_YEARLY: Optional[str] = Field(default=None)

    # Background jobs: Celery + Redis (REDIS_URL above). When the broker is unreachable, jobs run in-process.
    CELERY_ENABLED: bool = True
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # Smart reminders: alert + auto follow-up when a contacted lead has not replied within N days
    NO_REPLY_DAYS: int = 3

    # Module 4 - Advanced audit (optional Google PageSpeed Insights key for real Lighthouse mobile data)
    PAGESPEED_API_KEY: Optional[str] = Field(default=None)

    # Module 5 - AI Copywriter (OpenAI-compatible chat API). Falls back to templates without a key.
    LLM_PROVIDER: str = "auto"  # auto | groq | openai | gemini | custom
    GEMINI_API_KEY: Optional[str] = Field(default=None)
    LLM_MODEL: Optional[str] = Field(default=None)
    LLM_BASE_URL: Optional[str] = Field(default=None)  # only for LLM_PROVIDER=custom
    LLM_API_KEY: Optional[str] = Field(default=None)   # only for LLM_PROVIDER=custom

    # Module 6 - WhatsApp Cloud API (Meta)
    WHATSAPP_ACCESS_TOKEN: Optional[str] = Field(default=None)
    WHATSAPP_PHONE_NUMBER_ID: Optional[str] = Field(default=None)
    WHATSAPP_VERIFY_TOKEN: str = Field(default="change-me-whatsapp-verify")
    WHATSAPP_APP_SECRET: Optional[str] = Field(default=None)
    WHATSAPP_API_VERSION: str = "v20.0"

    # Module 6 - LinkedIn (assisted mode: tasks are queued + prepared, a human clicks send)
    LINKEDIN_DAILY_LIMIT: int = 20

    # Module 6 - Tracking pixel engine (defaults to BACKEND_URL / SECRET_KEY)
    TRACKING_BASE_URL: Optional[str] = Field(default=None)
    TRACKING_SECRET: Optional[str] = Field(default=None)

    # Module 7 - Reminders loop (in-process scheduler; disable if you run a cron instead)
    REMINDER_LOOP_ENABLED: bool = True
    AUTO_COMPLETE_MEETINGS_AFTER_MINUTES: int = 120
    MEETING_AUTO_INVITE: bool = True
    REMINDER_LOOP_SECONDS: int = 60

    # Module 8 - Live subdomain hosting: pages publish to https://<sub>.<SITES_BASE_DOMAIN>
    SITES_BASE_DOMAIN: Optional[str] = Field(default=None)  # e.g. sites.yourplatform.com (wildcard DNS -> backend)
    SITES_SCHEME: str = "https"

    # Templates
    TEMPLATES_DIR: Path = Path(__file__).parent.parent / "templates"
    STATIC_DIR: Path = Path(__file__).parent.parent / "static"
    
    @model_validator(mode="after")
    def _remap_groq_key(self):
        # If user put their Groq key (gsk_...) under GROK_API_KEY by mistake,
        # move it to GROQ_API_KEY automatically.
        if not self.GROQ_API_KEY and self.GROK_API_KEY and self.GROK_API_KEY.startswith("gsk_"):
            self.GROQ_API_KEY = self.GROK_API_KEY
            self.GROK_API_KEY = None
        return self

    @property
    def billing_live(self) -> bool:
        if self.BILLING_MODE == "test":
            return False
        if self.BILLING_MODE == "live":
            return True
        return bool(self.STRIPE_SECRET_KEY)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()


settings = get_settings()


"""Configuration loading and validation for the Pod.ai notifier."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PORTAL_URL = "https://mitadt.pod.ai/d/OokXlQ/opportunities/?eligibilityType=2"
PLACEHOLDER_EMAILS = {"", "your_email@gmail.com"}
PLACEHOLDER_PASSWORDS = {"", "your_16_char_app_password"}


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from `.env` and environment variables."""

    pod_portal_url: str
    opportunities_base_url: str
    browser_channel: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    email_to: list[str]
    pod_email: str
    pod_password: str
    check_interval_minutes: int
    profile_dir: Path
    state_file: Path
    log_file: Path
    gist_id: str = ""
    gist_token: str = ""
    gist_filename: str = "seen_opportunities.json"
    timeout_ms: int = 30000


def _derive_opportunities_base_url(portal_url: str) -> str:
    """Extract base opportunities URL without query/fragment for item detail links."""
    parts = urlsplit(portal_url)
    clean_path = parts.path.rstrip("/") + "/"
    return f"{parts.scheme}://{parts.netloc}{clean_path}"


def load_settings(env_path: Path | None = None) -> Settings:
    """Load settings from `.env` in project root (or a specified path)."""
    target_env = env_path or (PROJECT_ROOT / ".env")
    if target_env.exists():
        load_dotenv(target_env, override=False)

    portal_url = os.getenv("POD_PORTAL_URL", DEFAULT_PORTAL_URL).strip() or DEFAULT_PORTAL_URL
    smtp_user = os.getenv("SMTP_USER", "").strip()
    raw_recipients = os.getenv("EMAIL_TO", "").strip() or smtp_user
    recipients = [addr.strip() for addr in raw_recipients.split(",") if addr.strip()]

    default_channel = "msedge" if sys.platform == "win32" else ""
    raw_channel = os.getenv("BROWSER_CHANNEL")
    browser_channel = default_channel if raw_channel is None else raw_channel.strip()

    raw_port = os.getenv("SMTP_PORT", "465").strip() or "465"
    raw_interval = os.getenv("CHECK_INTERVAL_MINUTES", "15").strip() or "15"
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    if smtp_host.lower() == "smtp.gmail.com" and len(smtp_password.replace(" ", "")) == 16:
        smtp_password = smtp_password.replace(" ", "")

    return Settings(
        pod_portal_url=portal_url,
        opportunities_base_url=_derive_opportunities_base_url(portal_url),
        browser_channel=browser_channel,
        smtp_host=smtp_host,
        smtp_port=int(raw_port),
        smtp_user=smtp_user,
        smtp_password=smtp_password,
        email_to=recipients,
        pod_email=os.getenv("POD_EMAIL", "").strip(),
        pod_password=os.getenv("POD_PASSWORD", "").strip(),
        check_interval_minutes=max(1, int(raw_interval)),
        profile_dir=PROJECT_ROOT / "browser_profile",
        state_file=PROJECT_ROOT / "seen_opportunities.json",
        log_file=PROJECT_ROOT / "logs" / "notifier.log",
        gist_id=os.getenv("GIST_ID", "").strip(),
        gist_token=os.getenv("GIST_TOKEN", "").strip(),
        gist_filename=os.getenv("GIST_FILENAME", "seen_opportunities.json").strip() or "seen_opportunities.json",
    )


def validate_email_settings(settings: Settings) -> None:
    """Raise a descriptive ValueError if required SMTP fields are unconfigured."""
    missing: list[str] = []
    if not settings.smtp_host:
        missing.append("SMTP_HOST")
    if settings.smtp_user in PLACEHOLDER_EMAILS:
        missing.append("SMTP_USER")
    if settings.smtp_password in PLACEHOLDER_PASSWORDS:
        missing.append("SMTP_PASSWORD")
    if not settings.email_to or any(addr in PLACEHOLDER_EMAILS for addr in settings.email_to):
        missing.append("EMAIL_TO")

    if missing:
        raise ValueError(
            "Email settings are incomplete in .env ("
            + ", ".join(missing)
            + "). Run setup.bat (Windows) or configure environment secrets."
        )

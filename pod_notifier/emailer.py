"""SMTP email delivery for Pod.ai notifications."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from pod_notifier.config import Settings, validate_email_settings


def send_email(settings: Settings, subject: str, text_body: str, html_body: str) -> None:
    """Send a multipart plain-text + HTML email using configured SMTP settings."""
    validate_email_settings(settings)

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_user
    message["To"] = ", ".join(settings.email_to)
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from ..config import settings

logger = logging.getLogger("localizehub.email")


def send_email(to: str, subject: str, text_body: str, html_body: str | None = None) -> bool:
    """Send an email through SMTP when configured. Otherwise log it.

    Returns True when the message was sent through SMTP.
    """
    if not settings.smtp_host:
        logger.info("SMTP not configured. Email to %s: %s\n%s", to, subject, text_body)
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.ehlo()
            if settings.smtp_port == 587:
                smtp.starttls()
                smtp.ehlo()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
        return True
    except Exception:  # noqa: BLE001 - never crash the request on mail failure
        logger.exception("Failed to send email to %s", to)
        return False


def verification_email(name: str, link: str) -> tuple[str, str]:
    subject = "Verify your LocalizeHub email"
    text = f"Hi {name},\n\nConfirm your email address to activate your LocalizeHub account:\n{link}\n\nThis link expires in 24 hours."
    html = f"<p>Hi {name},</p><p>Confirm your email address to activate your LocalizeHub account:</p><p><a href=\"{link}\">Verify email</a></p><p>This link expires in 24 hours.</p>"
    return subject, text + "\n\n" + html


def reset_email(name: str, link: str) -> tuple[str, str]:
    subject = "Reset your LocalizeHub password"
    text = f"Hi {name},\n\nUse this link to set a new password:\n{link}\n\nThis link expires in 60 minutes. If you did not ask for this, ignore this email."
    html = f"<p>Hi {name},</p><p>Use this link to set a new password:</p><p><a href=\"{link}\">Reset password</a></p><p>This link expires in 60 minutes.</p>"
    return subject, text + "\n\n" + html


def invite_email(inviter: str, workspace: str, link: str) -> tuple[str, str]:
    subject = f"{inviter} invited you to {workspace} on LocalizeHub"
    text = f"{inviter} invited you to join the workspace \"{workspace}\" on LocalizeHub.\n\nAccept the invite:\n{link}\n\nThis link expires in 7 days."
    html = f"<p>{inviter} invited you to join the workspace <strong>{workspace}</strong> on LocalizeHub.</p><p><a href=\"{link}\">Accept invite</a></p><p>This link expires in 7 days.</p>"
    return subject, text + "\n\n" + html

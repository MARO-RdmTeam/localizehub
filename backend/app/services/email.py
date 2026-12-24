from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from email.utils import parseaddr

import httpx

from ..config import settings

logger = logging.getLogger("localizehub.email")

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
MAILJET_API_URL = "https://api.mailjet.com/v3.1/send"
SENDGRID_API_URL = "https://api.sendgrid.com/v3/mail/send"
RESEND_API_URL = "https://api.resend.com/emails"


def _send_via_mailjet_api(to: str, subject: str, text_body: str, html_body: str | None) -> bool:
    """Send over HTTPS with the Mailjet Send API v3.1 (works on Render free)."""
    name, address = parseaddr(settings.smtp_from)
    message: dict = {
        "From": {"Email": address or settings.smtp_from, "Name": name or settings.app_name},
        "To": [{"Email": to}],
        "Subject": subject,
        "TextPart": text_body,
    }
    if html_body:
        message["HTMLPart"] = html_body
    resp = httpx.post(
        MAILJET_API_URL,
        auth=(settings.mailjet_api_key, settings.mailjet_api_secret),
        headers={"content-type": "application/json", "accept": "application/json"},
        json={"Messages": [message]},
        timeout=15,
    )
    if resp.status_code >= 400:
        logger.error("Mailjet API rejected the email to %s: %s %s", to, resp.status_code, resp.text[:500])
        return False
    try:
        status = resp.json()["Messages"][0]["Status"]
    except (ValueError, KeyError, IndexError, TypeError):
        status = ""
    if status and status != "success":
        logger.error("Mailjet API did not send the email to %s: %s", to, resp.text[:500])
        return False
    logger.info("Email sent to %s via Mailjet API", to)
    return True


def _send_via_sendgrid_api(to: str, subject: str, text_body: str, html_body: str | None) -> bool:
    """Send over HTTPS with the SendGrid v3 Mail Send API (works on Render free)."""
    name, address = parseaddr(settings.smtp_from)
    from_email = address or settings.smtp_from
    from_name = name or settings.app_name
    payload: dict = {
        "personalizations": [{"to": [{"email": to}]}],
        "from": {"email": from_email, "name": from_name},
        "subject": subject,
        "content": [{"type": "text/plain", "value": text_body}],
    }
    if html_body:
        payload["content"].append({"type": "text/html", "value": html_body})
    resp = httpx.post(
        SENDGRID_API_URL,
        headers={
            "Authorization": f"Bearer {settings.sendgrid_api_key}",
            "content-type": "application/json",
        },
        json=payload,
        timeout=15,
    )
    if resp.status_code >= 400:
        logger.error("SendGrid API rejected the email to %s: %s %s", to, resp.status_code, resp.text[:500])
        return False
    logger.info("Email sent to %s via SendGrid API", to)
    return True


def _send_via_resend_api(to: str, subject: str, text_body: str, html_body: str | None) -> bool:
    """Send over HTTPS with the Resend Email API (works on Render free)."""
    payload: dict = {
        "from": settings.smtp_from,
        "to": [to],
        "subject": subject,
        "text": text_body,
    }
    if html_body:
        payload["html"] = html_body
    resp = httpx.post(
        RESEND_API_URL,
        headers={
            "Authorization": f"Bearer {settings.resend_api_key}",
            "content-type": "application/json",
        },
        json=payload,
        timeout=15,
    )
    if resp.status_code >= 400:
        logger.error("Resend API rejected the email to %s: %s %s", to, resp.status_code, resp.text[:500])
        return False
    logger.info("Email sent to %s via Resend API", to)
    return True


def _send_via_brevo_api(to: str, subject: str, text_body: str, html_body: str | None) -> bool:
    """Send over HTTPS with the Brevo transactional email API.

    Render free web services block outbound SMTP ports (25, 465, 587), so the
    HTTPS API on port 443 is the way to send mail from a free Render service.
    """
    name, address = parseaddr(settings.smtp_from)
    payload: dict = {
        "sender": {"name": name or settings.app_name, "email": address or settings.smtp_from},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text_body,
    }
    if html_body:
        payload["htmlContent"] = html_body
    resp = httpx.post(
        BREVO_API_URL,
        headers={"api-key": settings.brevo_api_key, "content-type": "application/json", "accept": "application/json"},
        json=payload,
        timeout=15,
    )
    if resp.status_code >= 400:
        logger.error("Brevo API rejected the email to %s: %s %s", to, resp.status_code, resp.text[:500])
        return False
    logger.info("Email sent to %s via Brevo API", to)
    return True


def _send_via_smtp(to: str, subject: str, text_body: str, html_body: str | None) -> bool:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        smtp.ehlo()
        if settings.smtp_port == 587:
            smtp.starttls()
            smtp.ehlo()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)
    logger.info("Email sent to %s via SMTP (%s)", to, settings.smtp_host)
    return True


def send_email(to: str, subject: str, text_body: str, html_body: str | None = None) -> bool:
    """Send an email through Brevo API or SMTP when configured. Otherwise log it.

    Returns True when the message was sent.
    """
    if not settings.email_configured:
        logger.warning(
            "Email is not configured (no RESEND_API_KEY, SENDGRID_API_KEY, MAILJET_API_KEY/MAILJET_API_SECRET, "
            "BREVO_API_KEY or SMTP_HOST). Email to %s was not sent: %s\n%s",
            to,
            subject,
            text_body,
        )
        return False
    try:
        if settings.email_provider == "resend":
            return _send_via_resend_api(to, subject, text_body, html_body)
        if settings.email_provider == "sendgrid":
            return _send_via_sendgrid_api(to, subject, text_body, html_body)
        if settings.email_provider == "brevo":
            return _send_via_brevo_api(to, subject, text_body, html_body)
        if settings.email_provider == "mailjet":
            return _send_via_mailjet_api(to, subject, text_body, html_body)
        return _send_via_smtp(to, subject, text_body, html_body)
    except Exception:  # noqa: BLE001 - never crash the request on mail failure
        logger.exception("Failed to send email to %s", to)
        return False


def verification_email(name: str, link: str) -> tuple[str, str, str]:
    subject = "Verify your LocalizeHub email"
    text = f"Hi {name},\n\nConfirm your email address to activate your LocalizeHub account:\n{link}\n\nThis link expires in 24 hours."
    html = f"<p>Hi {name},</p><p>Confirm your email address to activate your LocalizeHub account:</p><p><a href=\"{link}\">Verify email</a></p><p>This link expires in 24 hours.</p>"
    return subject, text, html


def reset_email(name: str, link: str) -> tuple[str, str, str]:
    subject = "Reset your LocalizeHub password"
    text = f"Hi {name},\n\nUse this link to set a new password:\n{link}\n\nThis link expires in 60 minutes. If you did not ask for this, ignore this email."
    html = f"<p>Hi {name},</p><p>Use this link to set a new password:</p><p><a href=\"{link}\">Reset password</a></p><p>This link expires in 60 minutes.</p>"
    return subject, text, html


def invite_email(inviter: str, workspace: str, link: str) -> tuple[str, str, str]:
    subject = f"{inviter} invited you to {workspace} on LocalizeHub"
    text = f"{inviter} invited you to join the workspace \"{workspace}\" on LocalizeHub.\n\nAccept the invite:\n{link}\n\nThis link expires in 7 days."
    html = f"<p>{inviter} invited you to join the workspace <strong>{workspace}</strong> on LocalizeHub.</p><p><a href=\"{link}\">Accept invite</a></p><p>This link expires in 7 days.</p>"
    return subject, text, html

"""Plain-text email over SMTP, for watch confirmations and alerts.

Off unless ``AQUALENS_SMTP_HOST`` is set. Messages carry RFC 8058 one-click unsubscribe headers
when an unsubscribe URL is given. Sending never raises to the caller: a failure is logged and
reported as False, so an alert can never fail an assessment.
"""

from __future__ import annotations

import smtplib
from email import policy
from email.message import EmailMessage
from email.utils import make_msgid

from app.core.config import get_settings
from app.core.logging import get_logger

LOGGER = get_logger(__name__)
TIMEOUT_S = 20
# Header lines up to RFC 5322's 998-character limit: a long unsubscribe URL must stay a plain
# <URL>; the default 78-character folding turns it into an encoded word that clients ignore.
POLICY = policy.SMTP.clone(max_line_length=998)


def configured() -> bool:
    return bool(get_settings().aqualens_smtp_host)


def build(to: str, subject: str, text: str, unsubscribe_url: str | None = None) -> EmailMessage:
    settings = get_settings()
    msg = EmailMessage(policy=POLICY)
    msg["From"] = settings.aqualens_mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain="aqualens")
    if unsubscribe_url:
        msg["List-Unsubscribe"] = f"<{unsubscribe_url}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    msg.set_content(text)
    return msg


def send(msg: EmailMessage) -> bool:
    """Deliver one message; False (logged) on any SMTP or network error."""
    settings = get_settings()
    if not settings.aqualens_smtp_host:
        return False
    try:
        with smtplib.SMTP(
            settings.aqualens_smtp_host, settings.aqualens_smtp_port, timeout=TIMEOUT_S
        ) as smtp:
            if settings.aqualens_smtp_starttls:
                smtp.starttls()
            if settings.aqualens_smtp_user:
                smtp.login(settings.aqualens_smtp_user, settings.aqualens_smtp_password or "")
            smtp.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException) as exc:
        LOGGER.warning("Email to %s failed (%s)", msg["To"], exc)
        return False

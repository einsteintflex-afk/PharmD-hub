import logging
import smtplib
from email.message import EmailMessage
from sqlalchemy.orm import Session
from ..config import get_settings
from ..models import Outbox

log = logging.getLogger("pharmd.email")


def send_email(db: Session, to: str, subject: str, body: str) -> None:
    s = get_settings()
    if s.smtp_host:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        except Exception:  # never fail registration because mail is down
            log.exception("SMTP send failed")
    elif not s.is_prod:
        db.add(Outbox(to=to, subject=subject, body=body))
    else:
        log.error("SMTP not configured in production; email to %s not sent", "<redacted>")

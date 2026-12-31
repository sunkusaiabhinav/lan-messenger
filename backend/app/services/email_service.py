import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode, urlsplit, urlunsplit

from app.core.config import settings


def send_password_reset_email(recipient: str, token: str) -> None:
    if not settings.smtp_configured:
        raise RuntimeError("Password reset email is not configured")
    if settings.SMTP_USE_TLS and settings.SMTP_USE_SSL:
        raise RuntimeError("Configure SMTP to use either TLS or SSL, not both")

    link_parts = urlsplit(settings.PASSWORD_RESET_URL)
    query = urlencode({"token": token})
    reset_link = urlunsplit(
        (
            link_parts.scheme,
            link_parts.netloc,
            link_parts.path,
            query,
            link_parts.fragment,
        )
    )

    message = EmailMessage()
    message["Subject"] = "Reset your LAN Messenger password"
    message["From"] = settings.SMTP_FROM_ADDRESS
    message["To"] = recipient
    message.set_content(
        "We received a request to reset your LAN Messenger password.\n\n"
        f"Use this link within "
        f"{settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes:\n"
        f"{reset_link}\n\n"
        "If you did not request this, you can ignore this email."
    )

    if settings.SMTP_USE_SSL:
        with smtplib.SMTP_SSL(
            settings.SMTP_HOST,
            settings.SMTP_PORT,
            timeout=10,
        ) as server:
            _send_message(server, recipient, message)
    else:
        with smtplib.SMTP(
            settings.SMTP_HOST,
            settings.SMTP_PORT,
            timeout=10,
        ) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            _send_message(server, recipient, message)


def _send_message(
    server: smtplib.SMTP,
    recipient: str,
    message: EmailMessage,
) -> None:
    if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
        server.login(
            settings.SMTP_USERNAME,
            settings.SMTP_PASSWORD.get_secret_value(),
        )
    server.send_message(message, to_addrs=[recipient])

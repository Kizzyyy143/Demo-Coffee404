import os
import smtplib
from email.message import EmailMessage


def send_email_otp(destination: str, code: str, purpose: str) -> None:
    username = os.getenv("MAIL_USERNAME", "").strip()
    password = os.getenv("MAIL_PASSWORD", "").strip()
    sender = os.getenv("MAIL_FROM", "").strip() or username
    server = os.getenv("MAIL_SERVER", "smtp.gmail.com").strip()
    port = int(os.getenv("MAIL_PORT", "587"))
    starttls = os.getenv("MAIL_STARTTLS", "True").strip().lower() in {"1", "true", "yes", "on"}
    if not username or not password or not sender:
        raise RuntimeError("Email delivery is not configured")
    if not starttls:
        raise RuntimeError("SMTP STARTTLS must be enabled for credential safety")

    action = "verify your email address" if purpose == "verify" else "reset your password"
    message = EmailMessage()
    message["Subject"] = "Your Coffee-404 verification code"
    message["From"] = sender
    message["To"] = destination
    message.set_content(
        f"Your Coffee-404 code to {action} is {code}.\n\n"
        "This code expires in 5 minutes and can be used once. "
        "If you did not request it, you can ignore this email."
    )
    with smtplib.SMTP(server, port, timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(username, password)
        smtp.send_message(message)


def send_staff_invite_email(destination: str, full_name: str, invite_url: str) -> None:
    username = os.getenv("MAIL_USERNAME", "").strip()
    password = os.getenv("MAIL_PASSWORD", "").strip()
    sender = os.getenv("MAIL_FROM", "").strip() or username
    server = os.getenv("MAIL_SERVER", "smtp.gmail.com").strip()
    port = int(os.getenv("MAIL_PORT", "587"))
    starttls = os.getenv("MAIL_STARTTLS", "True").strip().lower() in {"1", "true", "yes", "on"}
    if not username or not password or not sender or not starttls:
        raise RuntimeError("Staff invitation email is not configured")
    message = EmailMessage()
    message["Subject"] = "Your Coffee-404 staff invitation"
    message["From"] = sender
    message["To"] = destination
    message.set_content(
        f"Hello {full_name},\n\n"
        "A Super Admin invited you to Coffee-404 staff access. "
        "Use this secure link to set your password and activate your account:\n\n"
        f"{invite_url}\n\nThis invitation expires in 24 hours."
    )
    with smtplib.SMTP(server, port, timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(username, password)
        smtp.send_message(message)

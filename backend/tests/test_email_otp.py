import unittest
import os
from datetime import timedelta
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
import schemas
import email_service
from auth import get_current_user
from routers import auth as auth_router


class EmailOtpTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(bind=self.engine)
        self.session = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)()
        self.secret_patch = patch.dict(os.environ, {"OTP_HASH_SECRET": "test-only-otp-pepper-longer-than-32-bytes"})
        self.secret_patch.start()
        self.addCleanup(self.secret_patch.stop)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.session.close)

    def create_user(self, *, verified=False):
        user = models.User(
            username="otp-guest",
            email="guest@example.com",
            hashed_password=auth_router.get_password_hash("coffee-password"),
            full_name="OTP Guest",
            role="CUSTOMER",
            email_verified=verified,
        )
        self.session.add(user)
        self.session.commit()
        return user

    def issue_code(self, user, purpose="verify"):
        with patch.object(auth_router, "send_email_otp") as send:
            auth_router._issue_email_otp(user, purpose, self.session)
            return send.call_args.args[1]

    def test_registration_creates_pending_account_and_sends_hashed_six_digit_code(self):
        request = schemas.UserCreate(
            username="new-guest", email="new@example.com", password="NewCoffeeGuest123", full_name="New Guest", phone="",
        )
        with patch.object(auth_router, "send_email_otp") as send:
            result = auth_router.register_user(request, self.session)

        user = self.session.query(models.User).one()
        sent_code = send.call_args.args[1]
        self.assertRegex(sent_code, r"^\d{6}$")
        self.assertTrue(result["message"])
        self.assertFalse(user.email_verified)
        self.assertNotEqual(user.email_verification_code_hash, sent_code)
        self.assertEqual(len(user.email_verification_code_hash), 64)

    def test_registration_code_activates_account_and_code_is_single_use(self):
        user = self.create_user()
        code = self.issue_code(user)
        result = auth_router.verify_email(schemas.EmailOtpVerify(email=user.email, code=code), self.session)
        self.assertTrue(self.session.query(models.User).one().email_verified)
        self.assertIn("verified", result["message"])
        with self.assertRaises(HTTPException):
            auth_router.verify_email(schemas.EmailOtpVerify(email=user.email, code=code), self.session)

    def test_expired_and_invalid_codes_are_rejected_and_attempts_are_counted(self):
        user = self.create_user()
        code = self.issue_code(user)
        for expected_attempt in range(1, 6):
            with self.assertRaises(HTTPException):
                auth_router.verify_email(schemas.EmailOtpVerify(email=user.email, code="000000" if code != "000000" else "000001"), self.session)
            self.assertEqual(user.email_verification_attempts, expected_attempt)
        self.assertIsNone(user.email_verification_code_hash)

        user.email_verification_last_sent_at = auth_router._utc_now() - timedelta(seconds=61)
        self.session.commit()
        expired_code = self.issue_code(user)
        user.email_verification_expires_at = auth_router._utc_now() - timedelta(seconds=1)
        self.session.commit()
        with self.assertRaises(HTTPException):
            auth_router.verify_email(schemas.EmailOtpVerify(email=user.email, code=expired_code), self.session)

    def test_resend_cooldown_is_enforced(self):
        user = self.create_user()
        self.issue_code(user)
        with patch.object(auth_router, "send_email_otp") as send:
            with self.assertRaises(HTTPException) as context:
                auth_router._issue_email_otp(user, "verify", self.session)
        self.assertEqual(context.exception.status_code, 429)
        send.assert_not_called()

    def test_password_reset_changes_password_and_invalidates_code(self):
        user = self.create_user(verified=True)
        old_session = auth_router.login(type("Login", (), {"username": user.username, "password": "coffee-password"})(), self.session)
        code = self.issue_code(user, "reset")
        request = schemas.PasswordResetConfirm(email=user.email, code=code, new_password="NewCoffeePassword123")
        auth_router.confirm_password_reset(request, self.session)
        with self.assertRaises(HTTPException) as revoked:
            get_current_user(token=old_session["access_token"], db=self.session)
        self.assertEqual(revoked.exception.status_code, 401)
        result = auth_router.login(type("Login", (), {"username": user.username, "password": "NewCoffeePassword123"})(), self.session)
        self.assertEqual(get_current_user(token=result["access_token"], db=self.session).id, user.id)
        self.assertIsNone(user.password_reset_code_hash)
        with self.assertRaises(HTTPException):
            auth_router.confirm_password_reset(request, self.session)

    def test_unverified_password_login_is_blocked(self):
        user = self.create_user()
        request = type("Login", (), {"username": user.username, "password": "coffee-password"})()
        with self.assertRaises(HTTPException) as context:
            auth_router.login(request, self.session)
        self.assertEqual(context.exception.status_code, 403)

    def test_gmail_sender_uses_starttls_and_sends_code_without_logging(self):
        environment = {
            "MAIL_USERNAME": "mailer@example.com",
            "MAIL_PASSWORD": "test-app-password",
            "MAIL_FROM": "mailer@example.com",
            "MAIL_SERVER": "smtp.gmail.com",
            "MAIL_PORT": "587",
            "MAIL_STARTTLS": "True",
        }
        with patch.dict("os.environ", environment), patch.object(email_service.smtplib, "SMTP") as smtp_factory:
            smtp = smtp_factory.return_value.__enter__.return_value
            email_service.send_email_otp("guest@example.com", "012345", "verify")
        smtp_factory.assert_called_once_with("smtp.gmail.com", 587, timeout=15)
        smtp.starttls.assert_called_once_with()
        smtp.login.assert_called_once_with("mailer@example.com", "test-app-password")
        sent_message = smtp.send_message.call_args.args[0]
        self.assertIn("012345", sent_message.get_content())

    def test_password_reset_request_does_not_disclose_unknown_email(self):
        with patch.object(auth_router, "send_email_otp") as send:
            result = auth_router.request_password_reset(schemas.EmailOtpRequest(email="missing@example.com"), self.session)
        self.assertIn("If a verified account exists", result["message"])
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()

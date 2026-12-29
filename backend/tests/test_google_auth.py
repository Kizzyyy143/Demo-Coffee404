import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from starlette.requests import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
import schemas
from auth import get_current_user, get_password_hash
from routers import auth as auth_router


class GoogleAuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.public_key = cls.private_key.public_key()

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        models.Base.metadata.create_all(bind=self.engine)
        self.session = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)()
        self.client_id_patch = patch.dict(os.environ, {
            "GOOGLE_CLIENT_ID": "coffee-web-test-client",
            "GOOGLE_CLIENT_SECRET": "test-only-secret",
            "GOOGLE_REDIRECT_URI": "http://127.0.0.1:5173",
        })
        self.client_id_patch.start()
        self.addCleanup(self.client_id_patch.stop)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.session.close)

    def make_google_token(self, **overrides):
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "coffee-web-test-client",
            "sub": "google-subject-123",
            "email": "guest@example.com",
            "email_verified": True,
            "name": "Guest Customer",
            "picture": "https://images.example.com/guest.png",
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
        }
        claims.update(overrides)
        return jwt.encode(claims, self.private_key, algorithm="RS256", headers={"kid": "test-google-key"})

    def google_key_client(self):
        return SimpleNamespace(get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=self.public_key))

    def login(self, token):
        with patch.object(auth_router.jose_jwt, "PyJWKClient", return_value=self.google_key_client()):
            claims, email, subject = auth_router._verified_social_claims("google", token)
            return auth_router._login_from_claims("google", claims, email, subject, self.session)

    def google_request(self, headers=None):
        request_headers = [(b"origin", b"http://127.0.0.1:5173"), (b"x-requested-with", b"XmlHttpRequest")]
        if headers is not None:
            request_headers = headers
        return Request({"type": "http", "method": "POST", "path": "/api/auth/google", "headers": request_headers})

    def test_google_code_exchange_uses_verified_google_profile_and_existing_jwt(self):
        token = self.make_google_token()
        profile = {"sub": "google-subject-123", "name": "Guest Customer", "picture": "https://images.example.com/guest.png"}
        request = self.google_request()
        with (
            patch.object(auth_router, "_exchange_google_code", return_value={"id_token": token, "access_token": "access-token"}) as exchange,
            patch.object(auth_router, "_google_userinfo", return_value=profile),
            patch.object(auth_router.jose_jwt, "PyJWKClient", return_value=self.google_key_client()),
        ):
            result = auth_router.login_with_google(schemas.GoogleCodeExchangeRequest(code="one-time-code"), request, self.session)

        exchange.assert_called_once_with("one-time-code")
        self.assertEqual(result["email"], "guest@example.com")
        self.assertEqual(get_current_user(token=result["access_token"], db=self.session).google_sub, "google-subject-123")

    def test_google_code_exchange_rejects_untrusted_origin_and_missing_ajax_header(self):
        requests = [
            self.google_request([(b"origin", b"https://attacker.example"), (b"x-requested-with", b"XmlHttpRequest")]),
            self.google_request([(b"origin", b"http://127.0.0.1:5173")]),
        ]
        for request in requests:
            with self.subTest(headers=request.headers), patch.object(auth_router, "_exchange_google_code") as exchange:
                with self.assertRaises(HTTPException) as context:
                    auth_router.login_with_google(schemas.GoogleCodeExchangeRequest(code="code"), request, self.session)
                self.assertEqual(context.exception.status_code, 403)
                exchange.assert_not_called()

    def test_new_google_account_is_created_with_verified_profile(self):
        result = self.login(self.make_google_token())

        user = self.session.query(models.User).one()
        self.assertEqual(result["user_id"], user.id)
        self.assertEqual(result["email"], "guest@example.com")
        self.assertEqual(result["full_name"], "Guest Customer")
        self.assertEqual(result["profile_picture_url"], "https://images.example.com/guest.png")
        self.assertEqual(user.google_sub, "google-subject-123")
        self.assertEqual(user.role, "CUSTOMER")
        self.assertTrue(user.email_verified)

        current_user = get_current_user(token=result["access_token"], db=self.session)
        self.assertEqual(current_user.id, user.id)

    def test_returning_google_account_does_not_duplicate_user(self):
        first = self.login(self.make_google_token())
        second = self.login(self.make_google_token())

        self.assertEqual(first["user_id"], second["user_id"])
        self.assertEqual(self.session.query(models.User).count(), 1)

    def test_existing_password_account_is_linked_by_verified_email(self):
        existing = models.User(
            username="existing-guest",
            email="guest@example.com",
            hashed_password=get_password_hash("existing-password"),
            full_name="Existing Guest",
            role="CUSTOMER",
        )
        self.session.add(existing)
        self.session.commit()

        result = self.login(self.make_google_token())

        self.assertEqual(result["user_id"], existing.id)
        self.assertEqual(self.session.query(models.User).count(), 1)
        self.assertEqual(self.session.query(models.User).one().google_sub, "google-subject-123")

    def test_verified_google_email_activates_existing_pending_account(self):
        pending = models.User(
            username="pending-guest",
            email="guest@example.com",
            hashed_password=get_password_hash("existing-password"),
            full_name="Pending Guest",
            role="CUSTOMER",
            email_verified=False,
        )
        self.session.add(pending)
        self.session.commit()

        result = self.login(self.make_google_token())

        self.assertEqual(result["user_id"], pending.id)
        self.assertTrue(pending.email_verified)
        self.assertEqual(self.session.query(models.User).count(), 1)

    def test_existing_password_login_still_returns_the_application_jwt(self):
        user = models.User(
            username="password-guest",
            email="password@example.com",
            hashed_password=get_password_hash("coffee-password"),
            full_name="Password Guest",
            role="CUSTOMER",
        )
        self.session.add(user)
        self.session.commit()

        result = auth_router.login(SimpleNamespace(username="password-guest", password="coffee-password"), self.session)

        self.assertEqual(result["user_id"], user.id)
        self.assertEqual(get_current_user(token=result["access_token"], db=self.session).username, "password-guest")

    def test_invalid_signature_is_rejected(self):
        wrong_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        bad_token = jwt.encode(
            {"iss": "https://accounts.google.com", "aud": "coffee-web-test-client", "sub": "x", "exp": int(time.time()) + 300},
            wrong_key,
            algorithm="RS256",
            headers={"kid": "test-google-key"},
        )
        with patch.object(auth_router.jose_jwt, "PyJWKClient", return_value=self.google_key_client()):
            with self.assertRaises(HTTPException) as context:
                auth_router._verified_social_claims("google", bad_token)
        self.assertEqual(context.exception.status_code, 401)

    def test_expired_wrong_audience_and_wrong_issuer_tokens_are_rejected(self):
        invalid_claims = [
            {"exp": int(time.time()) - 1},
            {"aud": "another-client"},
            {"iss": "https://malicious.example.com"},
        ]
        for overrides in invalid_claims:
            with self.subTest(overrides=overrides):
                token = self.make_google_token(**overrides)
                with patch.object(auth_router.jose_jwt, "PyJWKClient", return_value=self.google_key_client()):
                    with self.assertRaises(HTTPException) as context:
                        auth_router._verified_social_claims("google", token)
                self.assertEqual(context.exception.status_code, 401)

    def test_unverified_email_is_rejected(self):
        token = self.make_google_token(email_verified=False)
        with patch.object(auth_router.jose_jwt, "PyJWKClient", return_value=self.google_key_client()):
            with self.assertRaises(HTTPException) as context:
                auth_router._verified_social_claims("google", token)
        self.assertEqual(context.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()

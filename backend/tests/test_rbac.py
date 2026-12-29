import os
import unittest
from datetime import datetime, timedelta
import secrets
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request
from fastapi.security import OAuth2PasswordRequestForm

import models
import schemas
from auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    JWT_ALGORITHM,
    JWT_SECRET_KEY,
    create_access_token,
    get_current_super_admin,
    get_current_manager,
    get_current_user,
    get_password_hash,
    get_user_permission_keys,
    require_permission,
    verify_password,
)
from commands.create_super_admin import BootstrapError, bootstrap_super_admin
from migrations import migrate_existing_schema
from routers import admin as admin_router
from routers import auth as auth_router
from routers import orders as orders_router


def _make_request(method: str, path: str, token: str | None = None) -> Request:
    headers = [(b"authorization", f"Bearer {token}".encode())] if token else []
    return Request({"type": "http", "method": method, "path": path, "headers": headers})

def _issue_access_token(db, user):
    session_id = secrets.token_urlsafe(24)
    db.add(models.AuthSession(
        id=session_id, user_id=user.id, refresh_token_hash=secrets.token_hex(32),
        expires_at=datetime.utcnow() + timedelta(days=1),
    ))
    db.commit()
    return create_access_token({"sub": user.username, "role": user.role, "sid": session_id, "typ": "access"})


class RbacTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(bind=self.engine)
        self.session = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)()
        self.env_patch = patch.dict(os.environ, {"OTP_HASH_SECRET": "test-rbac-pepper-longer-than-32-bytes"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.session.close)
        self.super_admin = models.User(
            username="root-user", email="root@example.com", hashed_password=get_password_hash("RootAdminPass123"),
            full_name="Root User", role="SUPER_ADMIN", email_verified=True, is_active=True,
        )
        self.session.add(self.super_admin)
        for key, label in (
            ("manage_orders", "Manage orders"),
            ("manage_products", "Manage products"),
            ("manage_inventory", "Manage inventory"),
            ("manage_customers", "Manage customers"),
            ("view_reports", "View reports"),
        ):
            self.session.add(models.StaffPermission(key=key, label=label))
        self.session.commit()

    def _fresh_db(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(bind=engine)
        session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
        self.addCleanup(engine.dispose)
        self.addCleanup(session.close)
        return session

    def test_initial_super_admin_bootstrap_is_one_time_and_audited_without_password(self):
        fresh = self._fresh_db()
        secret_pw = "InitialOwnerPass99"
        admin = bootstrap_super_admin(
            fresh,
            email="Owner@CoffeeWeb.Example ",
            full_name="Shop Owner",
            password=secret_pw,
            source="cli",
        )
        self.assertEqual(admin.role, "SUPER_ADMIN")
        self.assertEqual(admin.email, "owner@coffeeweb.example")
        self.assertTrue(admin.is_active)
        self.assertTrue(admin.email_verified)
        self.assertFalse(admin.must_change_password)
        self.assertNotEqual(admin.hashed_password, secret_pw)
        self.assertTrue(verify_password(secret_pw, admin.hashed_password))
        self.assertEqual(fresh.query(models.SuperAdminBootstrap).count(), 1)

        audit = fresh.query(models.AuditLog).filter_by(action="super_admin.bootstrapped").one()
        self.assertNotIn(secret_pw, audit.details or "")
        self.assertNotIn(admin.hashed_password, audit.details or "")

        # Duplicate bootstrap must be refused.
        with self.assertRaises(BootstrapError):
            bootstrap_super_admin(
                fresh,
                email="second-owner@coffeeweb.example",
                full_name="Second Owner",
                password="SecondOwnerPass99",
                source="cli",
            )
        self.assertEqual(fresh.query(models.User).filter_by(role="SUPER_ADMIN").count(), 1)

    def test_bootstrap_refuses_to_elevate_existing_user_or_accept_weak_password(self):
        fresh = self._fresh_db()
        existing = models.User(
            username="existing",
            email="existing@example.com",
            hashed_password=get_password_hash("ExistingPass123"),
            full_name="Existing Customer",
            role="CUSTOMER",
            email_verified=True,
            is_active=True,
        )
        fresh.add(existing)
        fresh.commit()

        with self.assertRaises(BootstrapError):
            bootstrap_super_admin(
                fresh,
                email="existing@example.com",
                full_name="Existing Customer",
                password="StrongOwnerPass123",
                source="cli",
            )
        fresh.refresh(existing)
        self.assertEqual(existing.role, "CUSTOMER")

        with self.assertRaises(BootstrapError):
            bootstrap_super_admin(
                fresh,
                email="owner2@example.com",
                full_name="Weak Password Owner",
                password="weak",
                source="cli",
            )
        self.assertEqual(fresh.query(models.User).filter_by(role="SUPER_ADMIN").count(), 0)

    def test_public_registration_ignores_submitted_role_and_only_creates_customer(self):
        request = schemas.UserCreate(
            username="public-user", email="public@example.com", password="PublicCoffeePass123",
            full_name="Public User", role="SUPER_ADMIN",
        )
        with patch.object(auth_router, "_issue_email_otp"):
            auth_router.register_user(request, self.session)
        user = self.session.query(models.User).filter_by(email="public@example.com").one()
        self.assertEqual(user.role, "CUSTOMER")

    def test_role_specific_login_portals_only_issue_tokens_for_their_role(self):
        manager = models.User(
            username="portal-admin", email="portal-admin@example.com",
            hashed_password=get_password_hash("PortalAdminPass123"), full_name="Portal Admin",
            role="ADMIN", email_verified=True, is_active=True,
        )
        staff = models.User(
            username="portal-staff", email="portal-staff@example.com",
            hashed_password=get_password_hash("PortalStaffPass123"), full_name="Portal Staff",
            role="STAFF", email_verified=True, is_active=True,
        )
        customer = models.User(
            username="portal-customer", email="portal-customer@example.com",
            hashed_password=get_password_hash("PortalCustomerPass123"), full_name="Portal Customer",
            role="CUSTOMER", email_verified=True, is_active=True,
        )
        self.session.add_all([manager, staff, customer])
        self.session.commit()

        admin_result = auth_router.admin_login(
            OAuth2PasswordRequestForm(username="portal-admin", password="PortalAdminPass123"), self.session
        )
        super_result = auth_router.super_admin_login(
            OAuth2PasswordRequestForm(username="root-user", password="RootAdminPass123"), self.session
        )
        staff_result = auth_router.staff_login(
            OAuth2PasswordRequestForm(username="portal-staff", password="PortalStaffPass123"), self.session
        )
        self.assertEqual(admin_result["role"], "ADMIN")
        self.assertEqual(super_result["role"], "SUPER_ADMIN")
        self.assertEqual(staff_result["role"], "STAFF")

        for endpoint, username, password in (
            (auth_router.admin_login, "portal-staff", "PortalStaffPass123"),
            (auth_router.super_admin_login, "portal-admin", "PortalAdminPass123"),
            (auth_router.staff_login, "root-user", "RootAdminPass123"),
            (auth_router.admin_login, "portal-customer", "PortalCustomerPass123"),
            (auth_router.staff_login, "portal-customer", "PortalCustomerPass123"),
            (auth_router.super_admin_login, "portal-customer", "PortalCustomerPass123"),
        ):
            with self.subTest(endpoint=endpoint.__name__, username=username):
                with self.assertRaises(HTTPException) as denied:
                    endpoint(OAuth2PasswordRequestForm(username=username, password=password), self.session)
                self.assertEqual(denied.exception.status_code, 403)

    def test_admin_can_manage_shop_and_staff_but_never_super_admin_settings_or_accounts(self):
        manager = models.User(
            username="manager-user", email="manager@example.com", hashed_password="unused",
            role="ADMIN", email_verified=True, is_active=True,
        )
        cashier = models.User(
            username="manager-cashier", email="manager-cashier@example.com", hashed_password="unused",
            role="STAFF", email_verified=True, is_active=True,
        )
        self.session.add_all([manager, cashier])
        self.session.commit()

        self.assertIs(get_current_manager(current_user=manager), manager)
        self.assertIs(require_permission("manage_products")(current_user=manager, db=self.session), manager)
        self.assertIs(require_permission("manage_inventory")(current_user=manager, db=self.session), manager)
        self.assertIs(require_permission("view_reports")(current_user=manager, db=self.session), manager)
        self.assertIs(get_current_manager(current_user=self.super_admin), self.super_admin)

        with self.assertRaises(HTTPException) as admin_denied:
            get_current_super_admin(current_user=manager)
        self.assertEqual(admin_denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as staff_denied:
            get_current_manager(current_user=cashier)
        self.assertEqual(staff_denied.exception.status_code, 403)

        with self.assertRaises(HTTPException) as denied_staff_create:
            admin_router.create_staff(
                schemas.StaffCreate(
                    full_name="Manager Created Cashier", email="manager-created@example.com",
                    password="ManagerCreatedPass123", confirm_password="ManagerCreatedPass123",
                    permissions=["manage_orders"], is_active=True,
                ),
                self.session,
                manager,
            )
        self.assertEqual(denied_staff_create.exception.status_code, 403)

    def test_super_admin_can_create_admin_accounts_and_admins_cannot_self_promote(self):
        created = admin_router.create_admin_account(
            schemas.AdminCreate(
                full_name="Shop Manager", email="shop-manager@example.com",
                password="ShopManagerPass123", confirm_password="ShopManagerPass123", is_active=True,
            ),
            self.session,
            self.super_admin,
        )
        self.assertEqual(created.role, "ADMIN")
        self.assertTrue(created.must_change_password)
        self.assertNotEqual(created.hashed_password, "ShopManagerPass123")
        with self.assertRaises(HTTPException) as denied:
            get_current_super_admin(current_user=created)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(self.session.query(models.AuditLog).filter_by(action="admin.created").count(), 1)

    def test_staff_permission_dependencies_allow_only_assigned_permission(self):
        staff = models.User(
            username="staff-user", email="staff@example.com", hashed_password=get_password_hash("StaffPass1234"),
            role="STAFF", email_verified=True, is_active=True,
        )
        self.session.add(staff)
        permission = self.session.query(models.StaffPermission).filter_by(key="manage_orders").one()
        self.session.flush()
        self.session.add(models.UserPermission(user_id=staff.id, permission_id=permission.id, granted_by_user_id=self.super_admin.id))
        self.session.commit()

        self.assertIs(require_permission("manage_orders")(current_user=staff, db=self.session), staff)
        for denied_key in ("manage_products", "manage_inventory", "manage_customers", "view_reports"):
            with self.assertRaises(HTTPException) as denied:
                require_permission(denied_key)(current_user=staff, db=self.session)
            self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(get_user_permission_keys(self.session, staff.id), {"manage_orders"})
        with self.assertRaises(HTTPException) as admin_denied:
            get_current_super_admin(current_user=staff)
        self.assertEqual(admin_denied.exception.status_code, 403)
        self.assertIs(require_permission("manage_products")(current_user=self.super_admin, db=self.session), self.super_admin)

    def test_customer_cannot_pass_super_admin_guard_and_auth_responses_expose_db_roles(self):
        customer = models.User(
            username="schema-customer", email="schema@example.com", hashed_password=get_password_hash("CustomerPass12"),
            role="CUSTOMER", email_verified=True, is_active=True,
        )
        self.session.add(customer)
        self.session.commit()
        with self.assertRaises(HTTPException) as denied:
            get_current_super_admin(current_user=customer)
        self.assertEqual(denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as perm_denied:
            require_permission("manage_orders")(current_user=customer, db=self.session)
        self.assertEqual(perm_denied.exception.status_code, 403)
        response = schemas.UserResponse.model_validate(customer)
        self.assertEqual(response.role, "CUSTOMER")
        self.assertEqual(response.permissions, [])
        self.assertNotIn("hashed_password", response.model_dump())

    def test_super_admin_creates_staff_with_hashed_password_forced_change_and_audit(self):
        temp_pw = "TempStaffPass99"
        request = schemas.StaffCreate(
            full_name="Barista One",
            email="Barista@Example.com",
            password=temp_pw,
            confirm_password=temp_pw,
            permissions=["manage_orders", "view_reports"],
            is_active=True,
            role="SUPER_ADMIN",  # Must be ignored; server always assigns STAFF.
        )
        staff = admin_router.create_staff(request, self.session, self.super_admin)
        self.assertEqual(staff.role, "STAFF")
        self.assertEqual(staff.email, "barista@example.com")
        self.assertTrue(staff.is_active)
        self.assertTrue(staff.email_verified)
        self.assertTrue(staff.must_change_password)
        self.assertNotEqual(staff.hashed_password, temp_pw)
        self.assertTrue(verify_password(temp_pw, staff.hashed_password))
        self.assertEqual(set(staff.permissions), {"manage_orders", "view_reports"})

        response = schemas.StaffResponse.model_validate(staff, from_attributes=True)
        self.assertNotIn("hashed_password", response.model_dump())
        self.assertTrue(response.must_change_password)

        audit = self.session.query(models.AuditLog).filter_by(action="staff.created").one()
        self.assertNotIn(temp_pw, audit.details or "")
        self.assertNotIn(staff.hashed_password, audit.details or "")

        # Duplicate email (case-insensitive) must be rejected.
        with self.assertRaises(HTTPException) as dup:
            admin_router.create_staff(
                schemas.StaffCreate(
                    full_name="Duplicate Barista",
                    email="BARISTA@example.com",
                    password=temp_pw,
                    confirm_password=temp_pw,
                    permissions=[],
                ),
                self.session,
                self.super_admin,
            )
        self.assertEqual(dup.exception.status_code, 409)

        # Updating permissions logs explicit granted/revoked delta.
        admin_router.update_staff(
            staff.id,
            schemas.StaffUpdate(permissions=["manage_inventory"]),
            self.session,
            self.super_admin,
        )
        perm_audit = self.session.query(models.AuditLog).filter_by(action="staff.permissions_updated").one()
        self.assertIn("manage_inventory", perm_audit.details or "")
        self.assertIn("manage_orders", perm_audit.details or "")
        self.assertEqual(set(staff.permissions), {"manage_inventory"})

        with self.assertRaises(HTTPException) as admin_permission_denied:
            admin_router.update_staff(
                staff.id,
                schemas.StaffUpdate(permissions=["manage_orders"]),
                self.session,
                models.User(username="plain-manager", email="plain-manager@example.com", hashed_password="unused", role="ADMIN", is_active=True, email_verified=True),
            )
        self.assertEqual(admin_permission_denied.exception.status_code, 403)

        # Password reset enforces must_change_password and audits without exposing password.
        reset_pw = "NewTempPass88"
        admin_router.reset_staff_password(
            staff.id,
            schemas.StaffPasswordReset(password=reset_pw, confirm_password=reset_pw),
            self.session,
            self.super_admin,
        )
        self.session.refresh(staff)
        self.assertTrue(staff.must_change_password)
        self.assertTrue(verify_password(reset_pw, staff.hashed_password))
        reset_audit = self.session.query(models.AuditLog).filter_by(action="staff.password_reset").one()
        self.assertNotIn(reset_pw, reset_audit.details or "")

    def test_staff_cannot_create_accounts_with_weak_or_mismatched_password(self):
        with self.assertRaises(HTTPException) as mismatch:
            admin_router.create_staff(
                schemas.StaffCreate(
                    full_name="Mismatch Staff",
                    email="mismatch@example.com",
                    password="ValidPassword1",
                    confirm_password="ValidPassword2",
                    permissions=[],
                ),
                self.session,
                self.super_admin,
            )
        self.assertEqual(mismatch.exception.status_code, 400)

        with self.assertRaises(HTTPException) as weak:
            admin_router.create_staff(
                schemas.StaffCreate(
                    full_name="Weak Staff",
                    email="weak@example.com",
                    password="alllowercasepass",
                    confirm_password="alllowercasepass",
                    permissions=[],
                ),
                self.session,
                self.super_admin,
            )
        self.assertEqual(weak.exception.status_code, 400)

    def test_staff_must_change_temporary_password_before_using_operational_endpoints(self):
        temp_pw = "TempStaffPass77"
        staff = admin_router.create_staff(
            schemas.StaffCreate(
                full_name="New Hire",
                email="newhire@example.com",
                password=temp_pw,
                confirm_password=temp_pw,
                permissions=["manage_orders"],
                is_active=True,
            ),
            self.session,
            self.super_admin,
        )
        token = _issue_access_token(self.session, staff)

        # Blocked on operational APIs and PUT /api/auth/me.
        for method, path in (("GET", "/api/orders/"), ("PUT", "/api/auth/me")):
            with self.assertRaises(HTTPException) as blocked:
                get_current_user(token=token, db=self.session, request=_make_request(method, path))
            self.assertEqual(blocked.exception.status_code, 403)

        # Allowed on GET /api/auth/me and POST /api/auth/change-password.
        me = get_current_user(token=token, db=self.session, request=_make_request("GET", "/api/auth/me"))
        self.assertEqual(me.id, staff.id)
        allowed_for_change = get_current_user(
            token=token,
            db=self.session,
            request=_make_request("POST", "/api/auth/change-password"),
        )
        self.assertEqual(allowed_for_change.id, staff.id)

        new_pw = "PersonalStrongPass22"
        auth_router.change_password(
            schemas.PasswordChange(
                current_password=temp_pw,
                new_password=new_pw,
                confirm_password=new_pw,
            ),
            current_user=allowed_for_change,
            db=self.session,
            http_request=_make_request("POST", "/api/auth/change-password", token),
        )
        self.session.refresh(staff)
        self.assertFalse(staff.must_change_password)
        self.assertTrue(verify_password(new_pw, staff.hashed_password))

        # Now operational endpoint access succeeds.
        self.assertEqual(
            get_current_user(token=token, db=self.session, request=_make_request("GET", "/api/orders/")).id,
            staff.id,
        )
        pw_audit = self.session.query(models.AuditLog).filter_by(action="auth.password_changed").one()
        self.assertNotIn(new_pw, pw_audit.details or "")

    def test_staff_cannot_modify_order_payment_status_directly(self):
        staff = models.User(
            username="cashier-staff",
            email="cashier@example.com",
            hashed_password=get_password_hash("CashierPass123"),
            role="STAFF",
            email_verified=True,
            is_active=True,
        )
        order = models.Order(order_number="ORD-RBAC-1", customer_name="Guest", total_amount=5.0)
        self.session.add_all([staff, order])
        permission = self.session.query(models.StaffPermission).filter_by(key="manage_orders").one()
        self.session.flush()
        self.session.add(models.UserPermission(user_id=staff.id, permission_id=permission.id, granted_by_user_id=self.super_admin.id))
        self.session.commit()

        with self.assertRaises(HTTPException) as denied:
            orders_router.update_order_status(
                order.id,
                schemas.OrderUpdate(payment_status="Paid"),
                db=self.session,
                staff=staff,
            )
        self.assertEqual(denied.exception.status_code, 403)

    def test_staff_invite_activation_is_single_use_and_does_not_set_a_role_from_request(self):
        temp_pw = "InviteSeedPass12"
        request = schemas.StaffCreate(
            full_name="Barista Two",
            email="barista2@example.com",
            password=temp_pw,
            confirm_password=temp_pw,
            permissions=[],
        )
        staff = admin_router.create_staff(request, self.session, self.super_admin)
        with patch.object(admin_router, "send_staff_invite_email") as send_invite:
            admin_router.reset_staff_access(staff.id, self.session, self.super_admin)
        invite_url = send_invite.call_args.args[2]
        raw_token = invite_url.split("token=", 1)[1]
        result = auth_router.accept_staff_invite(
            schemas.StaffInviteAccept(token=raw_token, password="ASecurePassword123"),
            self.session,
        )
        self.assertEqual(staff.role, "STAFF")
        self.assertTrue(staff.is_active)
        self.assertTrue(staff.email_verified)
        self.assertTrue(staff.must_change_password)
        self.assertIn("ready", result["message"])
        with self.assertRaises(HTTPException):
            auth_router.accept_staff_invite(
                schemas.StaffInviteAccept(token=raw_token, password="AnotherPassword123"),
                self.session,
            )

    def test_unauthenticated_and_inactive_accounts_cannot_authenticate(self):
        with self.assertRaises(HTTPException) as missing:
            get_current_user(token="invalid", db=self.session)
        self.assertEqual(missing.exception.status_code, 401)
        inactive = models.User(
            username="inactive", email="inactive@example.com", hashed_password=get_password_hash("InactivePass12"),
            role="STAFF", is_active=False, email_verified=True,
        )
        self.session.add(inactive)
        self.session.commit()
        token = _issue_access_token(self.session, inactive)
        with self.assertRaises(HTTPException) as disabled:
            get_current_user(token=token, db=self.session)
        self.assertEqual(disabled.exception.status_code, 403)

    def test_jwt_uses_configured_strong_secret_and_rejects_expired_tokens(self):
        self.assertGreaterEqual(len(JWT_SECRET_KEY.encode("utf-8")), 32)
        self.assertIn(JWT_ALGORITHM, {"HS256", "HS384", "HS512"})
        self.assertGreater(ACCESS_TOKEN_EXPIRE_MINUTES, 0)
        self.assertNotIn("coffee-shop-super-secret", JWT_SECRET_KEY)
        user = models.User(
            username="expired-token-user", email="expired-token@example.com",
            hashed_password="not-used", role="CUSTOMER", email_verified=True, is_active=True,
        )
        self.session.add(user)
        self.session.commit()
        expired = create_access_token({"sub": user.username}, expires_delta=timedelta(seconds=-1))
        with self.assertRaises(HTTPException) as denied:
            get_current_user(token=expired, db=self.session, request=_make_request("GET", "/api/auth/me"))
        self.assertEqual(denied.exception.status_code, 401)

    def test_refresh_rotation_logout_revocation_and_login_audit(self):
        user = models.User(
            username="session-user", email="session@example.com", hashed_password=get_password_hash("SessionPass1234"),
            role="CUSTOMER", email_verified=True, is_active=True,
        )
        self.session.add(user)
        self.session.commit()
        first = auth_router.login(
            OAuth2PasswordRequestForm(username=user.username, password="SessionPass1234"),
            self.session,
        )
        self.assertTrue(first["refresh_token"])
        self.assertGreater(first["expires_in"], 0)
        self.assertEqual(get_current_user(token=first["access_token"], db=self.session).id, user.id)
        self.assertEqual(self.session.query(models.AuditLog).filter_by(action="auth.login").count(), 1)

        second = auth_router.refresh_login_tokens(schemas.RefreshTokenRequest(refresh_token=first["refresh_token"]), self.session)
        self.assertNotEqual(first["refresh_token"], second["refresh_token"])
        with self.assertRaises(HTTPException) as replayed:
            auth_router.refresh_login_tokens(schemas.RefreshTokenRequest(refresh_token=first["refresh_token"]), self.session)
        self.assertEqual(replayed.exception.status_code, 401)
        self.assertEqual(get_current_user(token=second["access_token"], db=self.session).id, user.id)

        auth_router.logout(schemas.RefreshTokenRequest(refresh_token=second["refresh_token"]), self.session)
        with self.assertRaises(HTTPException) as revoked:
            get_current_user(token=second["access_token"], db=self.session)
        self.assertEqual(revoked.exception.status_code, 401)
        self.assertEqual(self.session.query(models.AuditLog).filter_by(action="auth.logout").count(), 1)

    def test_login_failures_are_rate_limited_by_ip_and_identifier(self):
        request = _make_request("POST", "/api/auth/login")
        request.scope["client"] = ("198.51.100.12", 45678)
        for _ in range(auth_router.LOGIN_FAILURE_LIMIT):
            with self.assertRaises(HTTPException) as invalid:
                auth_router.login(OAuth2PasswordRequestForm(username="guess@example.com", password="IncorrectPass123"), self.session, request)
            self.assertEqual(invalid.exception.status_code, 401)
        with self.assertRaises(HTTPException) as throttled:
            auth_router.login(OAuth2PasswordRequestForm(username="guess@example.com", password="IncorrectPass123"), self.session, request)
        self.assertEqual(throttled.exception.status_code, 429)
        self.assertIn("Retry-After", throttled.exception.headers)

    def test_order_creation_ignores_client_prices_and_customer_ids_and_blocks_order_idor(self):
        owner = models.User(
            username="order-owner", email="order-owner@example.com", hashed_password="unused",
            role="CUSTOMER", email_verified=True, is_active=True,
        )
        other = models.User(
            username="other-owner", email="other-owner@example.com", hashed_password="unused",
            role="CUSTOMER", email_verified=True, is_active=True,
        )
        product = models.Product(name="Trusted Latte", price=4.0, is_available=True)
        self.session.add_all([owner, other, product])
        self.session.flush()
        other_customer = models.Customer(name="Other Owner", email="other-owner@example.com", user_id=other.id, total_orders=3)
        self.session.add(other_customer)
        self.session.commit()

        request = schemas.OrderCreate(
            customer_name="Fake Client Name", payment_method="Cash", customer_id=other_customer.id,
            items=[schemas.OrderItemCreate(
                product_id=product.id, quantity=1, size="Large", sugar="150%", beverage_type="frappe",
                product_name="Forged product", unit_price=0.01,
            )],
        )
        order = orders_router.create_order(request, self.session, owner)
        self.assertEqual(order.user_id, owner.id)
        self.assertIsNone(order.customer_id)
        self.assertEqual(order.customer_name, owner.email)
        self.assertEqual(order.items[0].product_name, "Trusted Latte (Large, 150% sugar, Frappe)")
        self.assertEqual(order.items[0].unit_price, 5.25)
        self.assertEqual(order.total_amount, 6.5)
        self.assertEqual(self.session.query(models.Customer).filter_by(id=other_customer.id).one().total_orders, 3)

        with self.assertRaises(HTTPException) as denied:
            orders_router.get_order(order.id, self.session, other)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(orders_router.get_order(order.id, self.session, owner).id, order.id)

        guest_request = schemas.OrderCreate(
            customer_name="Guest", payment_method="Cash", customer_id=other_customer.id,
            items=[schemas.OrderItemCreate(product_id=product.id, quantity=1)],
        )
        guest_order = orders_router.create_order(guest_request, self.session, None)
        self.assertIsNone(guest_order.customer_id)
        self.assertIsNone(guest_order.user_id)

    def test_existing_database_migration_preserves_rows_and_is_repeatable(self):
        legacy_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        try:
            with legacy_engine.begin() as connection:
                connection.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(50), email VARCHAR(100), hashed_password VARCHAR(255), full_name VARCHAR(100), role VARCHAR(20), phone VARCHAR(20), created_at DATETIME)")
                connection.exec_driver_sql("INSERT INTO users (id, username, email, hashed_password, role) VALUES (1, 'old-admin', 'old-admin@example.com', 'hashed', 'admin'), (2, 'old-customer', 'old-customer@example.com', 'hashed', 'customer')")
                connection.exec_driver_sql("CREATE TABLE customers (id INTEGER PRIMARY KEY, name VARCHAR(100))")
                connection.exec_driver_sql("INSERT INTO customers (id, name) VALUES (7, 'Existing Customer')")
                connection.exec_driver_sql("CREATE TABLE orders (id INTEGER PRIMARY KEY, order_number VARCHAR(50))")
                connection.exec_driver_sql("INSERT INTO orders (id, order_number) VALUES (9, 'ORD-OLD')")

            migrate_existing_schema(legacy_engine)
            with legacy_engine.begin() as connection:
                connection.exec_driver_sql("INSERT INTO users (id, username, email, hashed_password, role) VALUES (3, 'new-admin', 'new-admin@example.com', 'hashed', 'ADMIN')")
            migrate_existing_schema(legacy_engine)
            with legacy_engine.connect() as connection:
                roles = dict(connection.exec_driver_sql("SELECT username, role FROM users").all())
                self.assertEqual(roles, {"old-admin": "STAFF", "old-customer": "CUSTOMER", "new-admin": "ADMIN"})
                self.assertEqual(connection.exec_driver_sql("SELECT name FROM customers WHERE id = 7").scalar_one(), "Existing Customer")
                self.assertEqual(connection.exec_driver_sql("SELECT order_number FROM orders WHERE id = 9").scalar_one(), "ORD-OLD")
            self.assertIn("is_active", {column["name"] for column in inspect(legacy_engine).get_columns("users")})
            self.assertIn("user_id", {column["name"] for column in inspect(legacy_engine).get_columns("orders")})
        finally:
            legacy_engine.dispose()


if __name__ == "__main__":
    unittest.main()

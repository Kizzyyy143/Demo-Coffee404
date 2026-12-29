import unittest
import os
from pathlib import Path
from unittest.mock import patch

from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
import schemas
from auth import verify_password
from demo_mode import demo_seed_is_enabled, disable_demo_accounts_in_production
from routers.auth import admin_login, staff_login, super_admin_login
from seed_demo_users import DEMO_ACCOUNTS, seed_demo_users


class DemoSeedTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(bind=self.engine)
        self.db = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)()
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self.passwords = {
            "DEMO_STAFF_PASSWORD": "Staff@123",
            "DEMO_ADMIN_PASSWORD": "Admin@123",
            "DEMO_SUPERADMIN_PASSWORD": "Super@123",
        }
        self.env = patch.dict(os.environ, {"APP_ENV": "development", "ENABLE_DEMO_ACCOUNTS": "true"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_seed_creates_hashed_active_verified_accounts_and_is_idempotent(self):
        created, skipped, conflicts = seed_demo_users(self.db, self.passwords)
        self.assertEqual(created, ["staff", "admin", "superadmin"])
        self.assertEqual(skipped, [])
        self.assertEqual(conflicts, [])

        expected = {"staff": "STAFF", "admin": "ADMIN", "superadmin": "SUPER_ADMIN"}
        for username, role in expected.items():
            user = self.db.query(models.User).filter_by(username=username).one()
            password_env = next(item["password_env"] for item in DEMO_ACCOUNTS if item["username"] == username)
            self.assertEqual(user.role, role)
            self.assertTrue(user.is_active)
            self.assertTrue(user.is_demo_account)
            self.assertTrue(user.email_verified)
            self.assertFalse(user.must_change_password)
            # /auth/me serializes this model after the frontend stores its JWT.
            self.assertEqual(schemas.UserResponse.model_validate(user).username, username)
            self.assertNotEqual(user.hashed_password, self.passwords[password_env])
            self.assertTrue(verify_password(self.passwords[password_env], user.hashed_password))
            if username == "staff":
                self.assertEqual(set(user.permissions), {"manage_orders", "view_reports"})

        stored_hashes = {u.username: u.hashed_password for u in self.db.query(models.User).all()}
        created_again, skipped_again, conflicts_again = seed_demo_users(self.db, {
            **self.passwords,
            "DEMO_STAFF_PASSWORD": "OtherStaffPass123",
            "DEMO_ADMIN_PASSWORD": "OtherAdminPass123",
            "DEMO_SUPERADMIN_PASSWORD": "OtherSuperPass123",
        })
        self.assertEqual(created_again, [])
        self.assertEqual(skipped_again, ["staff", "admin", "superadmin"])
        self.assertEqual(conflicts_again, [])
        self.assertEqual(stored_hashes, {u.username: u.hashed_password for u in self.db.query(models.User).all()})

        staff = self.db.query(models.User).filter_by(username="staff").one()
        self.db.query(models.UserPermission).filter_by(user_id=staff.id).delete()
        self.db.commit()
        seed_demo_users(self.db, self.passwords)
        self.assertEqual(set(staff.permissions), {"manage_orders", "view_reports"})
        self.assertEqual(self.db.query(models.AuditLog).filter_by(action="demo_account.permission_seeded").count(), 1)

    def test_seeded_accounts_authenticate_through_existing_role_login_handlers(self):
        seed_demo_users(self.db, self.passwords)
        cases = (
            (staff_login, "staff", "Staff@123", "STAFF"),
            (admin_login, "admin", "Admin@123", "ADMIN"),
            (super_admin_login, "superadmin", "Super@123", "SUPER_ADMIN"),
        )
        for endpoint, username, password, role in cases:
            result = endpoint(OAuth2PasswordRequestForm(username=username, password=password), self.db)
            self.assertEqual(result["role"], role)
            self.assertEqual(result["username"], username)
            self.assertTrue(result["access_token"])

    def test_seed_refuses_identity_collision_without_elevating_account(self):
        existing = models.User(
            username="admin", email="somebody@example.com", hashed_password="unchanged",
            role="CUSTOMER", email_verified=True, is_active=True,
        )
        self.db.add(existing)
        self.db.commit()
        created, skipped, conflicts = seed_demo_users(self.db, self.passwords)
        self.assertEqual(existing.role, "CUSTOMER")
        self.assertEqual(created, ["staff", "superadmin"])
        self.assertEqual(skipped, [])
        self.assertEqual(conflicts, ["admin"])
        self.assertEqual(self.db.query(models.User).count(), 3)

    def test_production_or_disabled_mode_rejects_seed(self):
        self.assertFalse(demo_seed_is_enabled("production", "true"))
        self.assertFalse(demo_seed_is_enabled("development", "false"))
        with self.assertRaisesRegex(RuntimeError, "requires APP_ENV=development"):
            seed_demo_users(self.db, self.passwords, app_env="production", enabled="true")
        with self.assertRaisesRegex(RuntimeError, "requires APP_ENV=development"):
            seed_demo_users(self.db, self.passwords, app_env="development", enabled="false")
        self.assertEqual(self.db.query(models.User).count(), 0)

    def test_production_deactivates_only_marked_demo_accounts_and_audits(self):
        seed_demo_users(self.db, self.passwords)
        regular = models.User(
            username="ordinary-user", email="ordinary@example.com", hashed_password="not-a-demo-password",
            role="CUSTOMER", email_verified=True, is_active=True,
        )
        self.db.add(regular)
        self.db.commit()

        self.assertEqual(disable_demo_accounts_in_production(self.db), 3)
        self.assertTrue(regular.is_active)
        self.assertEqual(self.db.query(models.User).filter_by(is_demo_account=True, is_active=True).count(), 0)
        self.assertEqual(self.db.query(models.AuditLog).filter_by(action="demo_account.disabled_in_production").count(), 3)

    def test_frontend_sources_do_not_contain_demo_passwords(self):
        frontend_src = Path(__file__).resolve().parents[2] / "frontend" / "src"
        guarded_demo_component = frontend_src / "components" / "DevelopmentDemoAccounts.jsx"
        guarded_source = guarded_demo_component.read_text(encoding="utf-8")
        self.assertIn("if (!import.meta.env.DEV) return null", guarded_source)
        for path in frontend_src.rglob("*"):
            if path.is_file() and path != guarded_demo_component and path.suffix in {".js", ".jsx", ".ts", ".tsx", ".html"}:
                content = path.read_text(encoding="utf-8")
                for password in self.passwords.values():
                    self.assertNotIn(password, content, str(path))


if __name__ == "__main__":
    unittest.main()

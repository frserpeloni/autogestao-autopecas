import os
import unittest
from datetime import datetime, timezone

os.environ.setdefault("AUTOGESTAO_AUTH_SECRET", "authorization-tests-secret-with-32-bytes")

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.authorization import (
    effective_permissions,
    grant_permission,
    has_permission,
    revoke_permission,
    require_permission,
)
from backend.app.database import Base
from backend.app.models import AuthSession, AuthorizationAudit, PermissionGrant, User
from backend.app.security import get_current_user, issue_token, revoke_session, hash_password, _secret


class AuthorizationFoundationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.owner = User(
            company_id="company-a", username="owner",
            password_hash=hash_password("owner-pass"), role="owner",
        )
        self.operator = User(
            company_id="company-a", username="operator",
            password_hash=hash_password("operator-pass"), role="operator",
        )
        self.admin = User(
            company_id="company-a", username="admin",
            password_hash=hash_password("admin-pass"), role="admin",
        )
        self.foreign_operator = User(
            company_id="company-b", username="operator",
            password_hash=hash_password("foreign-pass"), role="operator",
        )
        self.db.add_all([self.owner, self.admin, self.operator, self.foreign_operator])
        self.db.commit()
        self.db.refresh(self.owner)
        self.db.refresh(self.operator)
        self.db.refresh(self.foreign_operator)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_auth_secret_rejects_values_shorter_than_32_bytes(self):
        from unittest.mock import patch

        with patch.dict(os.environ, {"AUTOGESTAO_AUTH_SECRET": "too-short"}):
            with self.assertRaises(RuntimeError):
                _secret()

    def test_auth_secret_requires_configuration_outside_development(self):
        from unittest.mock import patch

        with patch.dict(os.environ, {"AUTOGESTAO_ENV": "production"}, clear=False):
            os.environ.pop("AUTOGESTAO_AUTH_SECRET", None)
            with self.assertRaises(RuntimeError):
                _secret()

    def test_role_base_permissions_and_default_deny(self):
        self.assertTrue(has_permission(self.owner, self.db, "payable.pay"))
        self.assertTrue(has_permission(self.operator, self.db, "sale.create"))
        self.assertFalse(has_permission(self.operator, self.db, "payable.pay"))
        self.assertFalse(has_permission(self.operator, self.db, "permission.not.registered"))

    def test_admin_base_permissions_follow_approved_matrix(self):
        self.assertTrue(has_permission(self.admin, self.db, "purchase.receive"))
        self.assertTrue(has_permission(self.admin, self.db, "cash.close.others"))
        self.assertTrue(has_permission(self.admin, self.db, "payable.read"))
        self.assertFalse(has_permission(self.admin, self.db, "payable.pay"))
        self.assertFalse(has_permission(self.operator, self.db, "purchase.receive"))

    def test_denied_permission_check_is_audited(self):
        with self.assertRaises(HTTPException) as denied:
            require_permission(self.operator, self.db, "payable.pay", target_type="payable", target_id="42")
        self.assertEqual(denied.exception.status_code, 403)
        event = self.db.query(AuthorizationAudit).filter_by(
            actor_user_id=self.operator.id,
            action="permission.check",
            target_id="42",
        ).one()
        self.assertEqual(event.result, "DENY")
        self.assertEqual(event.metadata_json["permission_code"], "payable.pay")

    def test_owner_grants_permission_and_increments_version(self):
        initial_version = self.operator.permissions_version
        grant = grant_permission(
            self.db, self.owner, self.operator, "payable.pay",
            "Responsável financeiro designado",
        )
        self.assertIsNotNone(grant.id)
        self.assertEqual(self.operator.permissions_version, initial_version + 1)
        self.assertTrue(has_permission(self.operator, self.db, "payable.pay"))
        event = self.db.query(AuthorizationAudit).filter_by(
            action="permission.grant", target_id=str(self.operator.id)
        ).one()
        self.assertEqual(event.result, "CHANGE")

    def test_revoke_permission_increments_version_and_preserves_history(self):
        grant_permission(
            self.db, self.owner, self.operator, "inventory.adjust",
            "Responsável pelo inventário",
        )
        version_after_grant = self.operator.permissions_version
        revoke_permission(
            self.db, self.owner, self.operator, "inventory.adjust",
            "Fim da responsabilidade",
        )
        self.assertEqual(self.operator.permissions_version, version_after_grant + 1)
        self.assertFalse(has_permission(self.operator, self.db, "inventory.adjust"))
        grant = self.db.query(PermissionGrant).filter_by(id=1).one()
        self.assertIsNotNone(grant.revoked_at)
        self.assertEqual(grant.revoked_by_user_id, self.owner.id)

    def test_admin_cannot_grant_permission_and_cross_company_is_hidden(self):
        with self.assertRaises(HTTPException) as denied:
            grant_permission(
                self.db, self.operator, self.foreign_operator, "payable.pay",
                "Tentativa inválida",
            )
        self.assertEqual(denied.exception.status_code, 404)
        with self.assertRaises(HTTPException) as denied_admin:
            grant_permission(
                self.db, self.operator, self.operator, "payable.pay",
                "Autoconcessão",
            )
        self.assertEqual(denied_admin.exception.status_code, 403)

    def test_login_token_is_persisted_and_revocable(self):
        token = issue_token(self.operator, self.db)
        self.db.commit()
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        authenticated = get_current_user(credentials, self.db)
        self.assertEqual(authenticated.id, self.operator.id)
        self.assertTrue(revoke_session(token, self.db, self.operator))
        with self.assertRaises(HTTPException) as denied:
            get_current_user(credentials, self.db)
        self.assertEqual(denied.exception.status_code, 401)

    def test_permission_change_invalidates_existing_token(self):
        token = issue_token(self.operator, self.db)
        self.db.commit()
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        self.assertEqual(get_current_user(credentials, self.db).id, self.operator.id)
        grant_permission(
            self.db, self.owner, self.operator, "payable.pay",
            "Permissão concedida durante a sessão",
        )
        with self.assertRaises(HTTPException) as denied:
            get_current_user(credentials, self.db)
        self.assertEqual(denied.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()

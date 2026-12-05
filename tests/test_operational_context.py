import os
import unittest
from unittest.mock import patch
from datetime import datetime, timezone

os.environ.setdefault("AUTOGESTAO_AUTH_SECRET", "operational-context-tests-secret-32-bytes")

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from backend.app.database import Base
from backend.app.models import Branch, Company, PointOfSale, User, UserBranchAccess
from backend.app.security import (
    get_current_user, get_authenticated_user, hash_password,
    issue_context_token, issue_token, _decode_verified_token,
)


class OperationalContextTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add(Company(id="company-a", display_name="Empresa A"))
        self.owner = User(
            company_id="company-a", username="owner",
            password_hash=hash_password("secret"), role="owner",
        )
        self.operator = User(
            company_id="company-a", username="operator",
            password_hash=hash_password("secret"), role="operator",
        )
        self.db.add_all([self.owner, self.operator])
        self.db.flush()
        self.branch = Branch(company_id="company-a", code="01", name="Matriz")
        self.db.add(self.branch)
        self.db.flush()
        self.pos = PointOfSale(
            company_id="company-a", branch_id=self.branch.id,
            code="PDV-01", name="Balcão 1",
        )
        self.db.add(self.pos)
        self.db.add(UserBranchAccess(
            company_id="company-a", user_id=self.operator.id,
            branch_id=self.branch.id, granted_by_user_id=self.owner.id,
            reason="Acesso operacional", created_at=datetime.now(timezone.utc),
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def credentials(self, token):
        return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    def test_login_token_is_auth_only_and_requires_context_for_operations(self):
        token = issue_token(self.operator, self.db)
        self.db.commit()
        self.assertEqual(
            get_authenticated_user(self.credentials(token), self.db).id,
            self.operator.id,
        )
        with patch.dict(os.environ, {"AUTOGESTAO_REQUIRE_OPERATIONAL_CONTEXT": "true"}):
            with self.assertRaises(HTTPException) as denied:
                get_current_user(self.credentials(token), self.db)
            self.assertEqual(denied.exception.status_code, 409)

    def test_owner_can_select_operational_context_without_branch_grant(self):
        from backend.app.organization import ContextSelection, _select_operational_context

        result = _select_operational_context(
            ContextSelection(branch_id=self.branch.id, pos_id=self.pos.id),
            self.owner,
            self.db,
        )
        self.assertEqual(result["context"]["company_id"], "company-a")
        self.assertEqual(result["context"]["branch_id"], self.branch.id)
        self.assertEqual(result["context"]["pos_id"], self.pos.id)
        payload = _decode_verified_token(result["access_token"])
        self.assertEqual(payload["typ"], "operational")
        self.assertEqual(payload["sub"], self.owner.username)

    def test_context_token_binds_company_branch_and_pos_for_15_minutes(self):
        token = issue_context_token(self.operator, self.branch, self.pos, self.db)
        self.db.commit()
        payload = _decode_verified_token(token)
        self.assertEqual(payload["typ"], "operational")
        self.assertEqual(payload["branch_id"], self.branch.id)
        self.assertEqual(payload["pos_id"], self.pos.id)
        self.assertEqual(payload["exp"] - payload["iat"], 900)
        self.assertEqual(
            get_current_user(self.credentials(token), self.db).id,
            self.operator.id,
        )

    def test_revoked_branch_access_invalidates_existing_context(self):
        token = issue_context_token(self.operator, self.branch, self.pos, self.db)
        self.db.commit()
        access = self.db.query(UserBranchAccess).filter_by(
            user_id=self.operator.id, branch_id=self.branch.id,
            revoked_at=None,
        ).one()
        access.revoked_at = datetime.now(timezone.utc)
        self.db.commit()
        with self.assertRaises(HTTPException) as denied:
            get_current_user(self.credentials(token), self.db)
        self.assertEqual(denied.exception.status_code, 403)

    def test_inactive_or_wrong_branch_pos_context_is_rejected(self):
        other_branch = Branch(company_id="company-a", code="02", name="Filial 2")
        self.db.add(other_branch)
        self.db.flush()
        token = issue_context_token(self.owner, other_branch, self.pos, self.db)
        self.db.commit()
        with self.assertRaises(HTTPException) as denied:
            get_current_user(self.credentials(token), self.db)
        self.assertEqual(denied.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()

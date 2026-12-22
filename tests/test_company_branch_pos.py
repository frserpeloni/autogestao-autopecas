import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database import Base
from backend.app.models import Branch, Company, PointOfSale, User, UserBranchAccess
from backend.app.security import hash_password


class CompanyBranchPosModelTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add_all([
            Company(id="company-a", display_name="Empresa A"),
            Company(id="company-b", display_name="Empresa B"),
        ])
        self.owner = User(company_id="company-a", username="owner", password_hash=hash_password("secret"), role="owner")
        self.operator = User(company_id="company-a", username="operator", password_hash=hash_password("secret"), role="operator")
        self.other = User(company_id="company-b", username="other", password_hash=hash_password("secret"), role="operator")
        self.db.add_all([self.owner, self.operator, self.other])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_branch_and_pos_keep_company_relationship(self):
        branch = Branch(company_id="company-a", code="01", name="Matriz")
        self.db.add(branch)
        self.db.flush()
        pos = PointOfSale(company_id="company-a", branch_id=branch.id, code="PDV-01", name="Balcão 1")
        self.db.add(pos)
        self.db.commit()
        self.assertEqual(pos.branch_id, branch.id)
        self.assertEqual(pos.company_id, branch.company_id)

    def test_user_branch_scope_is_tenant_bound(self):
        branch = Branch(company_id="company-a", code="01", name="Matriz")
        self.db.add(branch)
        self.db.flush()
        access = UserBranchAccess(
            company_id="company-a", user_id=self.operator.id, branch_id=branch.id,
            granted_by_user_id=self.owner.id, reason="Operação da filial",
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(access)
        self.db.commit()
        self.assertEqual(self.db.scalar(select(UserBranchAccess).where(
            UserBranchAccess.user_id == self.operator.id
        )).branch_id, branch.id)

    def test_revoked_scope_can_be_regranted_but_active_scope_is_unique(self):
        branch = Branch(company_id="company-a", code="01", name="Matriz")
        self.db.add(branch)
        self.db.flush()
        first = UserBranchAccess(
            company_id="company-a", user_id=self.operator.id, branch_id=branch.id,
            granted_by_user_id=self.owner.id, reason="Primeira concessão",
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(first)
        self.db.commit()
        duplicate = UserBranchAccess(
            company_id="company-a", user_id=self.operator.id, branch_id=branch.id,
            granted_by_user_id=self.owner.id, reason="Duplicada",
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(duplicate)
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()
        first = self.db.get(UserBranchAccess, first.id)
        first.revoked_at = datetime.now(timezone.utc)
        first.revoked_by_user_id = self.owner.id
        self.db.commit()
        replacement = UserBranchAccess(
            company_id="company-a", user_id=self.operator.id, branch_id=branch.id,
            granted_by_user_id=self.owner.id, reason="Nova concessão",
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(replacement)
        self.db.commit()
        self.assertIsNotNone(replacement.id)

    def test_foreign_company_branch_reference_is_rejected_by_fk(self):
        branch = Branch(company_id="company-a", code="01", name="Matriz")
        self.db.add(branch)
        self.db.flush()
        access = UserBranchAccess(
            company_id="company-b", user_id=self.other.id, branch_id=branch.id,
            granted_by_user_id=self.other.id, reason="Cross tenant",
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(access)
        with self.assertRaises(IntegrityError):
            self.db.commit()


if __name__ == "__main__":
    unittest.main()

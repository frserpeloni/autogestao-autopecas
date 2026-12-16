"""Cria o administrador inicial e o primeiro contexto de operação local."""
import os
import sys
import subprocess
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select

from backend.app.database import SessionLocal
from backend.app.models import (
    Branch,
    Company,
    PointOfSale,
    User,
    UserBranchAccess,
)
from backend.app.security import hash_password


def main():
    company_id = os.environ["AUTOGESTAO_BOOTSTRAP_COMPANY"].strip()
    username = os.environ["AUTOGESTAO_BOOTSTRAP_USERNAME"].strip()
    password = os.environ["AUTOGESTAO_BOOTSTRAP_PASSWORD"]
    if not company_id or not username:
        raise SystemExit("Empresa e usuário são obrigatórios.")
    if len(password) < 12:
        raise SystemExit("A senha inicial deve ter pelo menos 12 caracteres.")

    # O launcher congelado já executa prepare_database.py antes do bootstrap.
    # Não iniciar outro processo com sys.executable, pois no PyInstaller ele
    # aponta para o próprio SERMAX-AUTOGESTAO.exe e causa reinicialização recursiva.
    if not getattr(sys, "frozen", False):
        prepare_script = PROJECT_ROOT / "scripts" / "prepare_database.py"
        subprocess.run([sys.executable, str(prepare_script)], cwd=PROJECT_ROOT, check=True)

    with SessionLocal() as db:
        existing = db.scalar(select(User).where(
            User.company_id == company_id,
            User.username == username,
        ))
        if existing:
            raise SystemExit("Usuário já existe. Nenhuma alteração realizada.")

        company = db.get(Company, company_id)
        if company is None:
            company = Company(
                id=company_id,
                display_name="Tiger Auto Peças" if company_id.lower() == "tiger" else company_id,
                active=True,
            )
            db.add(company)
            db.flush()
        elif not company.active:
            raise SystemExit("Empresa inativa. Nenhuma alteração realizada.")

        user = User(
            company_id=company_id,
            username=username,
            password_hash=hash_password(password),
            role="admin",
        )
        db.add(user)
        db.flush()

        branch = db.scalar(select(Branch).where(
            Branch.company_id == company_id,
            Branch.code == "01",
        ))
        if branch is None:
            branch = Branch(company_id=company_id, code="01", name="Matriz")
            db.add(branch)
            db.flush()

        pos = db.scalar(select(PointOfSale).where(
            PointOfSale.company_id == company_id,
            PointOfSale.branch_id == branch.id,
            PointOfSale.code == "PDV-01",
        ))
        if pos is None:
            pos = PointOfSale(
                company_id=company_id,
                branch_id=branch.id,
                code="PDV-01",
                name="Balcão 1",
            )
            db.add(pos)
            db.flush()

        db.add(UserBranchAccess(
            company_id=company_id,
            user_id=user.id,
            branch_id=branch.id,
            granted_by_user_id=user.id,
            reason="Acesso inicial criado pelo bootstrap local",
            created_at=datetime.now(timezone.utc),
        ))
        db.commit()

    print("Administrador inicial cadastrado.")
    print("Contexto inicial criado: Filial 01 / PDV-01 / Balcão 1.")
    print("O usuário já possui acesso ao primeiro PDV para iniciar a homologação.")


if __name__ == "__main__":
    main()

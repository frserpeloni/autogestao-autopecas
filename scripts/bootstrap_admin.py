"""Cria usuário inicial por variáveis de ambiente. Não expõe endpoint público de cadastro."""
import os
from sqlalchemy import select
from backend.app.database import Base, engine, SessionLocal
from backend.app.models import User
from backend.app.security import hash_password


def main():
    company = os.environ["AUTOGESTAO_BOOTSTRAP_COMPANY"].strip()
    username = os.environ["AUTOGESTAO_BOOTSTRAP_USERNAME"].strip()
    password = os.environ["AUTOGESTAO_BOOTSTRAP_PASSWORD"]
    if len(password) < 12:
        raise SystemExit("A senha inicial deve ter pelo menos 12 caracteres.")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.company_id == company, User.username == username))
        if existing:
            raise SystemExit("Usuário já existe. Nenhuma alteração realizada.")
        db.add(User(company_id=company, username=username, password_hash=hash_password(password), role="admin"))
        db.commit()
    print("Usuário administrador inicial cadastrado.")


if __name__ == "__main__":
    main()

"""Redefine a senha do administrador no banco da instalação Windows.

Cria um backup SQLite íntegro antes de alterar qualquer registro.
Altera somente o hash da senha e a versão de permissões do usuário.
"""
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select
from backend.app.database import SessionLocal
from backend.app.models import User
from backend.app.security import hash_password


def _sqlite_path(database_url: str) -> Path:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        raise SystemExit("Recuperação disponível somente para o banco SQLite local.")
    raw = database_url[len(prefix):]
    path = Path(raw)
    if not path.is_absolute():
        path = (PROJECT_ROOT / path).resolve()
    return path


def _backup_database(database_path: Path) -> Path:
    if not database_path.is_file():
        raise SystemExit("Banco local não encontrado. Nenhum dado foi alterado.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = database_path.with_name(database_path.name + ".backup-" + stamp)
    if backup_path.exists():
        raise SystemExit("Já existe um backup com esse identificador. Tente novamente.")
    source = sqlite3.connect(str(database_path), timeout=30)
    destination = sqlite3.connect(str(backup_path))
    try:
        source.backup(destination)
        result = destination.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            backup_path.unlink(missing_ok=True)
            raise SystemExit("Backup não passou na verificação de integridade. Senha não alterada.")
    except Exception:
        backup_path.unlink(missing_ok=True)
        raise
    finally:
        destination.close()
        source.close()
    return backup_path


def main() -> None:
    company_id = os.environ.get("AUTOGESTAO_BOOTSTRAP_COMPANY", "").strip()
    username = os.environ.get("AUTOGESTAO_BOOTSTRAP_USERNAME", "").strip()
    password = os.environ.get("AUTOGESTAO_BOOTSTRAP_PASSWORD", "")
    database_url = os.environ.get("AUTOGESTAO_DATABASE_URL", "")
    if not company_id or not username:
        raise SystemExit("Empresa e usuário são obrigatórios.")
    if len(password) < 12:
        raise SystemExit("A senha precisa ter pelo menos 12 caracteres.")
    database_path = _sqlite_path(database_url)
    if not database_path.exists():
        raise SystemExit("Banco local não encontrado. Nenhum dado foi alterado.")

    with SessionLocal() as db:
        user = db.scalar(select(User).where(
            User.company_id == company_id,
            User.username == username,
        ))
        if user is None:
            raise SystemExit("Administrador não encontrado para essa empresa. Nenhum dado foi alterado.")
        if not user.active:
            raise SystemExit("O usuário está inativo. Nenhum dado foi alterado.")
        if user.role not in {"admin", "owner"}:
            raise SystemExit("O usuário informado não possui perfil administrativo. Nenhum dado foi alterado.")

    backup_path = _backup_database(database_path)
    try:
        with SessionLocal() as db:
            user = db.scalar(select(User).where(
                User.company_id == company_id,
                User.username == username,
            ))
            if user is None or not user.active or user.role not in {"admin", "owner"}:
                raise SystemExit("O administrador mudou durante a recuperação. Backup preservado; senha não alterada.")
            user.password_hash = hash_password(password)
            user.permissions_version += 1
            db.commit()
    except Exception:
        raise

    print("Senha do administrador redefinida.")
    print("Backup íntegro salvo em: " + str(backup_path))
    print("As sessões anteriores foram invalidadas.")


if __name__ == "__main__":
    main()

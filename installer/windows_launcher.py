from __future__ import annotations

import os
import runpy
import secrets
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, simpledialog

APP_NAME = "SERMAX AUTOGESTÃO"
BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
DATA_ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SERMAX" / "AUTOGESTAO"
DB_PATH = DATA_ROOT / "autogestao.sqlite3"
SECRET_PATH = DATA_ROOT / "auth.secret"


def prepare_environment():
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    os.environ["AUTOGESTAO_ENV"] = "production"
    os.environ["AUTOGESTAO_AUTO_CREATE_SCHEMA"] = "false"
    os.environ["AUTOGESTAO_DATABASE_URL"] = "sqlite:///" + DB_PATH.as_posix()
    if not SECRET_PATH.exists():
        temporary = SECRET_PATH.with_suffix(".tmp")
        temporary.write_text(secrets.token_urlsafe(48), encoding="ascii")
        try:
            os.replace(temporary, SECRET_PATH)
        finally:
            temporary.unlink(missing_ok=True)
    os.environ["AUTOGESTAO_AUTH_SECRET"] = SECRET_PATH.read_text(encoding="ascii").strip()
    if len(os.environ["AUTOGESTAO_AUTH_SECRET"].encode("utf-8")) < 32:
        raise RuntimeError("O segredo local de autenticação está inválido.")


def run_script(path: Path):
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo necessário não encontrado: {path}")
    namespace = runpy.run_path(str(path), run_name="sermax_installer_script")
    entrypoint = namespace.get("main")
    if not callable(entrypoint):
        raise RuntimeError(f"O script não possui função main(): {path.name}")
    entrypoint()


def first_admin_setup():
    from sqlalchemy import select
    from backend.app.database import SessionLocal
    from backend.app.models import User

    with SessionLocal() as db:
        existing = db.scalar(select(User.id).limit(1))
    if existing is not None:
        return

    root = tk.Tk()
    root.withdraw()
    try:
        messagebox.showinfo(
            APP_NAME,
            "Configuração inicial. Cadastre a empresa e o administrador.",
            parent=root,
        )
        company = simpledialog.askstring(
            APP_NAME, "Identificador da empresa (ex.: tiger):", parent=root
        )
        username = simpledialog.askstring(
            APP_NAME, "Usuário administrador:", parent=root
        )
        password = simpledialog.askstring(
            APP_NAME,
            "Senha do administrador (mínimo 12 caracteres):",
            show="*",
            parent=root,
        )
        confirm = simpledialog.askstring(
            APP_NAME, "Confirme a senha:", show="*", parent=root
        )
    finally:
        root.destroy()

    if not company or not username or not password or password != confirm or len(password) < 12:
        raise RuntimeError(
            "Cadastro inicial cancelado ou inválido. Execute o SERMAX novamente para tentar de novo."
        )

    os.environ["AUTOGESTAO_BOOTSTRAP_COMPANY"] = company.strip()
    os.environ["AUTOGESTAO_BOOTSTRAP_USERNAME"] = username.strip()
    os.environ["AUTOGESTAO_BOOTSTRAP_PASSWORD"] = password
    try:
        run_script(BUNDLE_ROOT / "scripts" / "bootstrap_admin.py")
    finally:
        for key in (
            "AUTOGESTAO_BOOTSTRAP_COMPANY",
            "AUTOGESTAO_BOOTSTRAP_USERNAME",
            "AUTOGESTAO_BOOTSTRAP_PASSWORD",
        ):
            os.environ.pop(key, None)
        password = None
        confirm = None

    with SessionLocal() as db:
        created = db.scalar(select(User.id).limit(1))
    if created is None:
        raise RuntimeError("O cadastro terminou sem registrar o administrador.")


def main():
    os.chdir(BUNDLE_ROOT)
    if str(BUNDLE_ROOT) not in sys.path:
        sys.path.insert(0, str(BUNDLE_ROOT))

    prepare_environment()
    print("Preparando banco de dados SERMAX AUTOGESTÃO...", flush=True)
    run_script(BUNDLE_ROOT / "scripts" / "prepare_database.py")

    if os.environ.get("SERMAX_SMOKE_TEST") != "1":
        first_admin_setup()

    import uvicorn
    from backend.app.main import app

    if os.environ.get("SERMAX_SMOKE_TEST") != "1":
        threading.Thread(
            target=lambda: (time.sleep(1.5), webbrowser.open("http://127.0.0.1:8765")),
            daemon=True,
        ).start()

    print("Iniciando servidor local em http://127.0.0.1:8765", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=8765, log_level="info")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        traceback.print_exc()
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(APP_NAME, str(exc))
            root.destroy()
        except Exception:
            pass
        raise

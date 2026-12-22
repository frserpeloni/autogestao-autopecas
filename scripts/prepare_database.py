"""Prepara o banco SQLite sem recriar estruturas já existentes.

Se o banco já contém todo o esquema declarado pelos modelos, mas ainda não
possui alembic_version, registra o estado atual como baseline. Bancos vazios
seguem pelo fluxo normal de migrações. Bancos parciais ou divergentes falham
com diagnóstico, sem apagar ou recriar tabelas.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from backend.app.database import Base, engine
from backend.app import models  # noqa: F401


def main():
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    application_tables = existing_tables - {"alembic_version"}

    if "alembic_version" in existing_tables:
        print("Histórico Alembic encontrado. Aplicando migrações pendentes.")
        command.upgrade(config, "head")
        print("Migrações concluídas.")
        return

    expected = set(Base.metadata.tables.keys())
    if not application_tables:
        print("Banco vazio. Aplicando migrações iniciais.")
        command.upgrade(config, "head")
        print("Migrações concluídas.")
        return

    missing_tables = sorted(expected - application_tables)
    missing_columns = {}
    for table_name in sorted(expected & application_tables):
        actual = {column["name"] for column in inspector.get_columns(table_name)}
        expected_columns = {column.name for column in Base.metadata.tables[table_name].columns}
        missing = sorted(expected_columns - actual)
        if missing:
            missing_columns[table_name] = missing

    if not missing_tables and not missing_columns:
        print(
            "Esquema existente compatível com os modelos. "
            "Registrando baseline Alembic sem recriar tabelas."
        )
        command.stamp(config, "head")
        print("Baseline registrado. Nenhum dado foi apagado.")
        return

    details = []
    if missing_tables:
        details.append("Tabelas ausentes: " + ", ".join(missing_tables))
    for table_name, columns in missing_columns.items():
        details.append(f"Colunas ausentes em {table_name}: " + ", ".join(columns))
    raise SystemExit(
        "Banco existente sem histórico Alembic e com esquema incompleto. "
        "Nenhuma migração foi executada para evitar perda ou conflito. "
        + " | ".join(details)
    )


if __name__ == "__main__":
    main()

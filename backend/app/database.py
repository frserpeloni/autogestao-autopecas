import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("AUTOGESTAO_DATABASE_URL", "sqlite:///./data/autogestao_dev.sqlite3")
if DATABASE_URL.startswith("sqlite:///./"):
    Path("data").mkdir(exist_ok=True)

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=({**_connect_args, "timeout": 30} if DATABASE_URL.startswith("sqlite") else _connect_args), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

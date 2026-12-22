import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import AuthSession, User


TOKEN_TTL_SECONDS = 3600
PBKDF2_ITERATIONS = 310_000
bearer = HTTPBearer(auto_error=False)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _secret() -> bytes:
    value = os.getenv("AUTOGESTAO_AUTH_SECRET")
    if not value:
        if os.getenv("AUTOGESTAO_ENV", "development").lower() != "development":
            raise RuntimeError("AUTOGESTAO_AUTH_SECRET precisa estar configurado.")
        value = "development-only-change-this-secret-before-any-network-use"
    secret = value.encode("utf-8")
    if len(secret) < 32:
        raise RuntimeError("AUTOGESTAO_AUTH_SECRET precisa ter no mínimo 32 bytes.")
    return secret


def _decode_verified_token(token: str) -> dict:
    try:
        body, signature = token.split(".", 1)
        expected = _b64(hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if int(payload["exp"]) <= int(time.time()):
            raise ValueError("expired")
        return payload
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=401,
            detail="Autenticação necessária.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return "pbkdf2_sha256$" + str(PBKDF2_ITERATIONS) + "$" + _b64(salt) + "$" + _b64(digest)


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_text, digest_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(digest_text + "=" * (-len(digest_text) % 4))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def issue_token(user: User, db: Session) -> str:
    now = datetime.now(timezone.utc)
    jti = secrets.token_urlsafe(32)
    expires_at = now + timedelta(seconds=TOKEN_TTL_SECONDS)
    session = AuthSession(
        jti=jti,
        company_id=user.company_id,
        user_id=user.id,
        permissions_version=user.permissions_version,
        issued_at=now,
        expires_at=expires_at,
    )
    db.add(session)
    db.flush()
    payload = {
        "typ": "auth",
        "sub": user.username,
        "company": user.company_id,
        "role": user.role,
        "permissions_version": user.permissions_version,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = _b64(hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).digest())
    return body + "." + signature


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=401,
        detail="Autenticação necessária.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    payload = _decode_verified_token(credentials.credentials)
    if payload.get("typ") != "auth":
        raise unauthorized

    user = db.scalar(select(User).where(
        User.company_id == payload.get("company"),
        User.username == payload.get("sub"),
        User.active.is_(True),
    ))
    if user is None or user.role != payload.get("role"):
        raise unauthorized
    if payload.get("permissions_version") != user.permissions_version:
        raise unauthorized

    session = db.scalar(select(AuthSession).where(
        AuthSession.jti == payload.get("jti"),
        AuthSession.company_id == user.company_id,
        AuthSession.user_id == user.id,
        AuthSession.permissions_version == user.permissions_version,
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > datetime.now(timezone.utc),
    ))
    if session is None:
        raise unauthorized
    return user


def revoke_session(token: str, db: Session, user: User) -> bool:
    payload = _decode_verified_token(token)
    if payload.get("typ") != "auth" or payload.get("company") != user.company_id or payload.get("sub") != user.username:
        raise HTTPException(status_code=401, detail="Sessão inválida.")
    session = db.scalar(select(AuthSession).where(
        AuthSession.jti == payload.get("jti"),
        AuthSession.company_id == user.company_id,
        AuthSession.user_id == user.id,
        AuthSession.revoked_at.is_(None),
    ))
    if session is None:
        return False
    session.revoked_at = datetime.now(timezone.utc)
    session.revoked_by_user_id = user.id
    db.commit()
    return True

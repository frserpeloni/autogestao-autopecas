import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import AuthSession, Branch, PointOfSale, User, UserBranchAccess


TOKEN_TTL_SECONDS = 3600
CONTEXT_TTL_SECONDS = 900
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


def _encode_token(payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = _b64(hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).digest())
    return body + "." + signature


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
        raise HTTPException(status_code=401, detail="Autenticação necessária.",
                            headers={"WWW-Authenticate": "Bearer"})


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


def _persisted_session(user: User, payload: dict, db: Session) -> AuthSession:
    session = db.scalar(select(AuthSession).where(
        AuthSession.jti == payload.get("jti"),
        AuthSession.company_id == user.company_id,
        AuthSession.user_id == user.id,
        AuthSession.permissions_version == user.permissions_version,
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > datetime.now(timezone.utc),
    ))
    if session is None:
        raise HTTPException(status_code=401, detail="Sessão inválida ou revogada.")
    return session


def issue_token(user: User, db: Session) -> str:
    now = datetime.now(timezone.utc)
    jti = secrets.token_urlsafe(32)
    expires_at = now + timedelta(seconds=TOKEN_TTL_SECONDS)
    db.add(AuthSession(jti=jti, company_id=user.company_id, user_id=user.id,
                       permissions_version=user.permissions_version,
                       issued_at=now, expires_at=expires_at))
    db.flush()
    return _encode_token({
        "typ": "auth", "sub": user.username, "company": user.company_id,
        "role": user.role, "permissions_version": user.permissions_version,
        "jti": jti, "iat": int(now.timestamp()), "exp": int(expires_at.timestamp()),
    })


def issue_context_token(user: User, branch: Branch, pos: PointOfSale, db: Session) -> str:
    now = datetime.now(timezone.utc)
    jti = secrets.token_urlsafe(32)
    expires_at = now + timedelta(seconds=CONTEXT_TTL_SECONDS)
    db.add(AuthSession(jti=jti, company_id=user.company_id, user_id=user.id,
                       permissions_version=user.permissions_version,
                       issued_at=now, expires_at=expires_at))
    db.flush()
    return _encode_token({
        "typ": "operational", "sub": user.username, "company": user.company_id,
        "role": user.role, "permissions_version": user.permissions_version,
        "branch_id": branch.id, "pos_id": pos.id,
        "jti": jti, "iat": int(now.timestamp()), "exp": int(expires_at.timestamp()),
    })


def get_authenticated_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
    request: Request = None,
) -> User:
    trace_context = request is not None and request.url.path in {"/api/auth/context", "/api/auth/permissions"}
    trace_label = request.url.path if trace_context else ""
    if trace_context:
        print("[AUTH-TRACE] dependency:start", flush=True)
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Autenticação necessária.",
                            headers={"WWW-Authenticate": "Bearer"})
    payload = _decode_verified_token(credentials.credentials)
    if trace_context:
        print("[AUTH-TRACE] token:verified", flush=True)
    if payload.get("typ") not in {"auth", "operational"}:
        raise HTTPException(status_code=401, detail="Tipo de token inválido.")
    if trace_context:
        print("[AUTH-TRACE] user-query:start", flush=True)
    user = db.scalar(select(User).where(
        User.company_id == payload.get("company"),
        User.username == payload.get("sub"),
        User.active.is_(True),
    ))
    if trace_context:
        print("[AUTH-TRACE] user-query:complete", flush=True)
    if user is None or user.role != payload.get("role"):
        raise HTTPException(status_code=401, detail="Autenticação necessária.")
    if payload.get("permissions_version") != user.permissions_version:
        raise HTTPException(status_code=401, detail="Permissões alteradas. Faça login novamente.")
    if trace_context:
        print("[AUTH-TRACE] session-query:start", flush=True)
    _persisted_session(user, payload, db)
    if trace_context:
        print("[AUTH-TRACE] session-query:complete", flush=True)
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    user = get_authenticated_user(credentials, db)
    user.operational_branch_id = None
    user.operational_pos_id = None
    if credentials is None:
        raise HTTPException(status_code=401, detail="Contexto operacional obrigatório.")
    payload = _decode_verified_token(credentials.credentials)
    if payload.get("typ") != "operational":
        environment = os.getenv("AUTOGESTAO_ENV", "development").lower()
        require_context = os.getenv("AUTOGESTAO_REQUIRE_OPERATIONAL_CONTEXT", "false").lower() == "true"
        if environment not in {"development", "test"} or require_context:
            raise HTTPException(status_code=409, detail="Selecione uma filial e um PDV antes de operar.")
        return user
    branch = db.scalar(select(Branch).where(
        Branch.id == payload.get("branch_id"),
        Branch.company_id == user.company_id,
        Branch.active.is_(True),
    ))
    pos = db.scalar(select(PointOfSale).where(
        PointOfSale.id == payload.get("pos_id"),
        PointOfSale.company_id == user.company_id,
        PointOfSale.branch_id == payload.get("branch_id"),
        PointOfSale.active.is_(True),
    ))
    if branch is None or pos is None:
        raise HTTPException(status_code=401, detail="Filial ou PDV do contexto está inativo ou inválido.")
    if user.role != "owner":
        access = db.scalar(select(UserBranchAccess.id).where(
            UserBranchAccess.company_id == user.company_id,
            UserBranchAccess.user_id == user.id,
            UserBranchAccess.branch_id == branch.id,
            UserBranchAccess.revoked_at.is_(None),
        ))
        if access is None:
            raise HTTPException(status_code=403, detail="Acesso à filial revogado.")
    user.operational_branch_id = branch.id
    user.operational_pos_id = pos.id
    return user


def revoke_session(token: str, db: Session, user: User) -> bool:
    payload = _decode_verified_token(token)
    if payload.get("company") != user.company_id or payload.get("sub") != user.username:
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

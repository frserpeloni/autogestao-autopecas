import base64, hashlib, hmac, json, os, secrets, time
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models import User

TOKEN_TTL_SECONDS = 3600
PBKDF2_ITERATIONS = 310_000
bearer = HTTPBearer(auto_error=False)

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _secret() -> bytes:
    value = os.getenv("AUTOGESTAO_AUTH_SECRET")
    if not value:
        if os.getenv("AUTOGESTAO_ENV", "development") != "development":
            raise RuntimeError("AUTOGESTAO_AUTH_SECRET precisa estar configurado.")
        value = "development-only-change-this-secret-before-any-network-use"
    return value.encode("utf-8")

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return "pbkdf2_sha256$" + str(PBKDF2_ITERATIONS) + "$" + _b64(salt) + "$" + _b64(digest)

def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_text, digest_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256": return False
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(digest_text + "=" * (-len(digest_text) % 4))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

def issue_token(user: User) -> str:
    now = int(time.time())
    payload = {"sub": user.username, "company": user.company_id, "role": user.role, "iat": now, "exp": now + TOKEN_TTL_SECONDS}
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = _b64(hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).digest())
    return body + "." + signature

def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status_code=401, detail="Autenticação necessária.", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None or credentials.scheme.lower() != "bearer": raise unauthorized
    try:
        body, signature = credentials.credentials.split(".", 1)
        expected = _b64(hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected): raise unauthorized
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if int(payload["exp"]) <= int(time.time()): raise unauthorized
        user = db.scalar(select(User).where(User.company_id == payload["company"], User.username == payload["sub"], User.active.is_(True)))
        if user is None or user.role != payload["role"]: raise unauthorized
        return user
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise unauthorized

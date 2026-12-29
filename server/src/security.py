"""Модуль безопасности и авторизации FurniCount (интегрирован на базе Vault):
- Хеширование паролей Argon2id (параметры OWASP) + серверный pepper;
- Проверка стойкости пароля через zxcvbn при регистрации и создании пользователей;
- Асимметричные JWT-токены RS256 с публикацией открытого ключа (JWKS);
- Отзыв токенов по jti (blacklist) при выходе и удалении учетной записи;
- Аудит событий безопасности и проверка ролей на сервере.
"""

import base64
import secrets
import time
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from zxcvbn import zxcvbn

from config import (
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_ISSUER,
    PASSWORD_MIN_LENGTH,
    PASSWORD_PEPPER,
    RSA_KEY_ID,
    RSA_KEY_PATH,
)
from database import get_db
from models import AuditLog, DomainError, User

bearer_scheme = HTTPBearer(auto_error=False)


class WeakPasswordError(DomainError):
    """Пароль не соответствует политике стойкости (длина / оценка zxcvbn)."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=400, code="WEAK_PASSWORD")


# Конфигурация Argon2id по рекомендациям OWASP (64 МиБ памяти, 3 итерации, 1 поток)
_argon2_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def _with_pepper(raw_password: str) -> str:
    return f"{raw_password}{PASSWORD_PEPPER}"


def normalize_username(username: str) -> str:
    return username.strip().lower()


def validate_password_policy(password: str, user_inputs: Sequence[str] | None = None) -> None:
    """Проверка минимальной длины и стойкости пароля через zxcvbn (score >= 3)."""
    if not isinstance(password, str) or len(password) < PASSWORD_MIN_LENGTH:
        raise WeakPasswordError(f"Пароль должен содержать не менее {PASSWORD_MIN_LENGTH} символов")

    inputs = [x.strip() for x in (user_inputs or []) if x and x.strip()]
    result = zxcvbn(password, user_inputs=inputs)
    score = result.get("score", 0)
    if score < 3:
        raise WeakPasswordError(
            f"Слишком простой пароль (стойкость {score}/4). Используйте сочетание букв разного регистра, цифр и символов без повторения логина."
        )


def hash_password(raw_password: str) -> str:
    """Хеширование пароля алгоритмом Argon2id с серверным pepper."""
    if not isinstance(raw_password, str) or not raw_password:
        raise WeakPasswordError("Пароль не может быть пустым")
    return _argon2_hasher.hash(_with_pepper(raw_password))


def verify_password(raw_password: str, password_hash: str) -> bool:
    """Проверка пароля с защитой от ошибок формата хеша."""
    if not raw_password or not password_hash:
        return False
    try:
        return _argon2_hasher.verify(password_hash, _with_pepper(raw_password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# ---------------------------------------------------------------------------
# АСИММЕТРИЧНЫЕ КЛЮЧИ RSA-2048 И JWT RS256 + JWKS
# ---------------------------------------------------------------------------
def _ensure_rsa_keypair(private_path: Path) -> None:
    if private_path.exists():
        return
    private_path.parent.mkdir(parents=True, exist_ok=True)
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_path.write_bytes(priv_pem)
    private_path.with_name("rsa_public.pem").write_bytes(pub_pem)


@lru_cache(maxsize=1)
def _load_private_key(path_str: str) -> rsa.RSAPrivateKey:
    path = Path(path_str)
    _ensure_rsa_keypair(path)
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("Ожидался приватный RSA-ключ")
    return key


def _private_key_pem() -> bytes:
    return _load_private_key(str(RSA_KEY_PATH)).private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def _public_key_pem() -> bytes:
    return _load_private_key(str(RSA_KEY_PATH)).public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def _b64url_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8 or 1, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def build_jwks() -> dict[str, Any]:
    """Публикация открытого RSA-ключа в формате RFC 7517 (JWKS)."""
    pub_nums = _load_private_key(str(RSA_KEY_PATH)).public_key().public_numbers()
    return {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": JWT_ALGORITHM,
                "kid": RSA_KEY_ID,
                "n": _b64url_uint(pub_nums.n),
                "e": _b64url_uint(pub_nums.e),
            }
        ]
    }


# ---------------------------------------------------------------------------
# ХРАНИЛИЩЕ ОТОЗВАННЫХ ТОКЕНОВ (JTI BLACKLIST)
# ---------------------------------------------------------------------------
_revoked_jtis: dict[str, float] = {}
_user_active_jtis: dict[int, set[tuple[str, float]]] = {}


def _cleanup_expired_revocations() -> None:
    now = time.time()
    expired = [jti for jti, exp_ts in _revoked_jtis.items() if exp_ts <= now]
    for jti in expired:
        _revoked_jtis.pop(jti, None)


def revoke_token_jti(jti: str, exp_ts: float | None = None) -> None:
    _cleanup_expired_revocations()
    _revoked_jtis[jti] = exp_ts if exp_ts is not None else (time.time() + JWT_EXPIRE_MINUTES * 60)


def revoke_user_tokens(user_id: int) -> None:
    _cleanup_expired_revocations()
    tracked = _user_active_jtis.pop(user_id, set())
    for jti, exp_ts in tracked:
        _revoked_jtis[jti] = exp_ts


def is_jti_revoked(jti: str) -> bool:
    _cleanup_expired_revocations()
    return jti in _revoked_jtis


def create_access_token(user: User, expires_minutes: int | None = None) -> str:
    """Выпуск асимметричного JWT-токена RS256 с уникальным jti и ограниченным сроком жизни."""
    ttl = expires_minutes if expires_minutes is not None else JWT_EXPIRE_MINUTES
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=ttl)
    jti = secrets.token_urlsafe(16)

    payload = {
        "iss": JWT_ISSUER,
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": jti,
        "typ": "access",
    }
    headers = {"alg": JWT_ALGORITHM, "kid": RSA_KEY_ID, "typ": "JWT"}
    token = jwt.encode(payload, _private_key_pem(), algorithm=JWT_ALGORITHM, headers=headers)

    if user.id is not None:
        _user_active_jtis.setdefault(user.id, set()).add((jti, exp.timestamp()))
    return token


def decode_access_token(token: str) -> dict[str, Any]:
    """Проверка подписи RS256, издателя, срока действия и списка отозванных jti."""
    try:
        payload = jwt.decode(
            token,
            _public_key_pem(),
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Срок действия токена истек, выполните вход повторно")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Недействительный токен авторизации")

    jti = payload.get("jti")
    if payload.get("typ") != "access" or not jti or is_jti_revoked(jti):
        raise HTTPException(status_code=401, detail="Токен был отозван, выполните вход повторно")
    return payload


def write_audit(db: Session, action: str, details: str, user_id: int | None = None, request: Request | None = None) -> None:
    ip = None
    if request is not None and request.client is not None:
        ip = request.client.host
    entry = AuditLog(user_id=user_id, action=action, details=details, ip_address=ip)
    db.add(entry)
    db.commit()


def get_current_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Требуется авторизация (заголовок Authorization: Bearer)")
    return decode_access_token(credentials.credentials)


def get_current_user(
    payload: dict[str, Any] = Depends(get_current_token_payload),
    db: Session = Depends(get_db),
) -> User:
    user_id = int(payload["sub"])
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Пользователь не найден")
    return user


def require_roles(allowed_roles: Iterable[str]):
    allowed = tuple(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Недостаточно прав для роли «{current_user.role}»",
            )
        return current_user

    return _checker

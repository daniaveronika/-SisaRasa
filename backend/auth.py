
import base64
import hashlib
import hmac
import json
import os
import time
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .database import get_connection


# Konfigurasi token
SECRET_KEY = os.getenv("SISARASA_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "SISARASA_SECRET_KEY belum ditemukan di file .env"
    )

TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 hari

security = HTTPBearer(auto_error=False)
PASSWORD_HASH_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PASSWORD_HASH_ITERATIONS
    ).hex()

    return f"{salt}${password_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hash = stored_hash.split("$", 1)

        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            PASSWORD_HASH_ITERATIONS
        ).hex()

        return hmac.compare_digest(actual_hash, expected_hash)

    except (ValueError, TypeError):
        return False


def register_user(
    name: str,
    password: str,
    email: Optional[str] = None,
    username: Optional[str] = None,
    phone: str = ""
) -> dict:
    name = name.strip()
    email = email.strip().lower() if email else None
    username = username.strip().lower() if username else None
    phone = phone.strip()

    if not name:
        raise HTTPException(400, "Nama wajib diisi.")

    if not email and not username:
        raise HTTPException(
            400,
            "Email atau username wajib diisi."
        )

    if len(password) < 6:
        raise HTTPException(
            400,
            "Password minimal 6 karakter."
        )

    with get_connection() as conn:
        if email:
            existing = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = %s",
                (email,)
            ).fetchone()

            if existing:
                raise HTTPException(
                    409,
                    "Email sudah terdaftar."
                )

        if username:
            existing = conn.execute(
                "SELECT id FROM users WHERE LOWER(username) = %s",
                (username,)
            ).fetchone()

            if existing:
                raise HTTPException(
                    409,
                    "Username sudah digunakan."
                )

        password_hash = hash_password(password)

        user = conn.execute(
            """
            INSERT INTO users (
                role_id,
                name,
                email,
                username,
                password_hash,
                phone
            )
            VALUES (1, %s, %s, %s, %s, %s)
            RETURNING id, role_id, name, email, username, phone, created_at
            """,
            (
                name,
                email,
                username,
                password_hash,
                phone
            )
        ).fetchone()

        conn.commit()

    return dict(user)


def authenticate_user(identifier: str, password: str) -> Optional[dict]:
    identifier = identifier.strip().lower()

    if not identifier or not password:
        return None

    with get_connection() as conn:
        user = conn.execute(
            """
            SELECT
                u.id,
                u.role_id,
                u.name,
                u.email,
                u.username,
                u.phone,
                u.password_hash,
                u.created_at,
                r.name AS role
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE LOWER(u.email) = %s
               OR LOWER(u.username) = %s
            """,
            (identifier, identifier)
        ).fetchone()

    if not user:
        return None

    if not verify_password(password, user["password_hash"]):
        return None

    result = dict(user)
    result.pop("password_hash", None)

    return result


def login_user(identifier: str, password: str) -> dict:
    user = authenticate_user(identifier, password)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email/username atau password salah."
        )

    access_token = create_access_token(
        user_id=user["id"],
        email=user.get("email")
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }

def create_access_token(user_id: int, email: Optional[str] = None) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }

    payload_bytes = json.dumps(
        payload,
        separators=(",", ":")
    ).encode("utf-8")

    b64_payload = (
        base64.urlsafe_b64encode(payload_bytes)
        .decode("ascii")
        .rstrip("=")
    )

    signature = hmac.new(
        SECRET_KEY.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256
    ).hexdigest()

    return f"{b64_payload}.{signature}"


def decode_access_token(token: str) -> Optional[dict]:
    try:
        b64_payload, signature = token.split(".", 1)

        expected_signature = hmac.new(
            SECRET_KEY.encode("utf-8"),
            b64_payload.encode("ascii"),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(signature, expected_signature):
            return None

        padding = "=" * (-len(b64_payload) % 4)

        payload_bytes = base64.urlsafe_b64decode(
            b64_payload + padding
        )

        payload = json.loads(payload_bytes.decode("utf-8"))

        if not isinstance(payload, dict):
            return None

        user_id = payload.get("sub")
        expiration = payload.get("exp")

        if not isinstance(user_id, int) or isinstance(user_id, bool):
            return None

        if not isinstance(expiration, int):
            return None

        if expiration <= int(time.time()):
            return None

        return payload

    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> dict:

    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Silakan masuk terlebih dahulu."
        )

    payload = decode_access_token(credentials.credentials)

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi login telah berakhir atau tidak valid."
        )

    with get_connection() as conn:
        user = conn.execute(
            """
            SELECT
                u.id,
                u.name,
                u.email,
                u.username,
                u.phone,
                u.created_at,
                u.role_id,
                r.name AS role
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE u.id = %s
            """,
            (payload["sub"],)
        ).fetchone()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Akun pengguna tidak ditemukan."
        )

    return dict(user)

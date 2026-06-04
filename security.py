# -*- coding: utf-8 -*-
"""認証・認可（bcrypt によるパスワードハッシュ、JWT 発行/検証）。"""
import os
import datetime
import bcrypt
import jwt  # PyJWT

JWT_SECRET = os.environ.get("JWT_SECRET", "dev-secret-change-me")
JWT_ALGO = "HS256"
TOKEN_TTL_HOURS = 12
_BCRYPT_MAX = 72


def _prep(plain: str) -> bytes:
    return (plain or "").encode("utf-8")[:_BCRYPT_MAX]


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(_prep(plain), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_prep(plain), (hashed or "").encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_token(user_id: int, firm_id: int, role: str) -> str:
    payload = {
        "sub": str(user_id),
        "firm": int(firm_id),
        "role": role,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=TOKEN_TTL_HOURS),
        "iat": datetime.datetime.utcnow(),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


def decode_token(token: str):
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.PyJWTError:
        return None

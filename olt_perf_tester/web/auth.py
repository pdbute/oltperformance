"""Auth Service — Autenticación JWT con bcrypt para hashing de contraseñas."""

from __future__ import annotations

import logging
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

import bcrypt
import jwt

logger = logging.getLogger(__name__)

TOKEN_EXPIRY_SECONDS = 28800  # 8 horas


@dataclass
class User:
    """Registro de un usuario."""

    id: int | None
    username: str
    password_hash: str
    created_at: str


_CREATE_USERS_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_CREATE_REVOKED_TOKENS_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS revoked_tokens (
    token_jti TEXT PRIMARY KEY,
    revoked_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_INSERT_USER_SQL = """\
INSERT INTO users (username, password_hash) VALUES (?, ?)
"""

_SELECT_USER_BY_USERNAME_SQL = """\
SELECT id, username, password_hash, created_at FROM users WHERE username = ?
"""

_SELECT_REVOKED_TOKEN_SQL = """\
SELECT token_jti FROM revoked_tokens WHERE token_jti = ?
"""

_INSERT_REVOKED_TOKEN_SQL = """\
INSERT OR IGNORE INTO revoked_tokens (token_jti) VALUES (?)
"""


class AuthService:
    """Servicio de autenticación con JWT y bcrypt."""

    def __init__(self, db_path: str, secret_key: str) -> None:
        self._db_path = db_path
        self._secret_key = secret_key
        self._conn: sqlite3.Connection | None = None
        self._initialize()

    def _initialize(self) -> None:
        """Crea la base de datos y tablas si no existen."""
        db_dir = os.path.dirname(self._db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(_CREATE_USERS_TABLE_SQL)
        self._conn.execute(_CREATE_REVOKED_TOKENS_TABLE_SQL)
        self._conn.commit()

    def create_user(self, username: str, password: str) -> User:
        """Crea un nuevo usuario con contraseña hasheada con bcrypt.

        Lanza sqlite3.IntegrityError si el username ya existe.
        """
        if self._conn is None:
            raise RuntimeError("AuthService no inicializado")
        password_hash = bcrypt.hashpw(
            password.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")
        self._conn.execute(_INSERT_USER_SQL, (username, password_hash))
        self._conn.commit()
        return self._get_user_by_username(username)  # type: ignore[return-value]

    def authenticate(self, username: str, password: str) -> str | None:
        """Autentica un usuario y retorna un token JWT, o None si falla.

        El mensaje de error es uniforme ("Credenciales inválidas") para no
        revelar si el usuario o la contraseña son incorrectos.
        """
        user = self._get_user_by_username(username)
        if user is None:
            return None
        if not bcrypt.checkpw(
            password.encode("utf-8"), user.password_hash.encode("utf-8")
        ):
            return None
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user.username,
            "jti": str(uuid.uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=TOKEN_EXPIRY_SECONDS)).timestamp()),
        }
        return jwt.encode(payload, self._secret_key, algorithm="HS256")

    def verify_token(self, token: str) -> dict | None:
        """Verifica un token JWT. Retorna el payload decodificado o None."""
        try:
            payload = jwt.decode(
                token, self._secret_key, algorithms=["HS256"]
            )
        except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
            return None
        jti = payload.get("jti")
        if jti and self._is_token_revoked(jti):
            return None
        return payload

    def invalidate_token(self, token: str) -> None:
        """Invalida un token agregando su jti a la tabla revoked_tokens."""
        try:
            payload = jwt.decode(
                token,
                self._secret_key,
                algorithms=["HS256"],
                options={"verify_exp": False},
            )
        except jwt.InvalidTokenError:
            return
        jti = payload.get("jti")
        if jti and self._conn is not None:
            self._conn.execute(_INSERT_REVOKED_TOKEN_SQL, (jti,))
            self._conn.commit()

    def _get_user_by_username(self, username: str) -> User | None:
        """Busca un usuario por username."""
        if self._conn is None:
            return None
        row = self._conn.execute(
            _SELECT_USER_BY_USERNAME_SQL, (username,)
        ).fetchone()
        if row is None:
            return None
        return User(id=row[0], username=row[1], password_hash=row[2], created_at=row[3])

    def _is_token_revoked(self, jti: str) -> bool:
        """Verifica si un token ha sido revocado."""
        if self._conn is None:
            return False
        row = self._conn.execute(_SELECT_REVOKED_TOKEN_SQL, (jti,)).fetchone()
        return row is not None

    def close(self) -> None:
        """Cierra la conexión SQLite."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

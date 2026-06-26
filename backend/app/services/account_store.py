"""SQLite-backed users, auth sessions, chat history, and token usage."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class AuthUser:
    id: str
    name: str
    email: str
    created_at: str


@dataclass
class AuthSession:
    token: str
    user: AuthUser


@dataclass
class TokenTotals:
    input_tokens: int
    output_tokens: int
    total_tokens: int


@dataclass
class UsageSummary:
    today: TokenTotals
    monthly: TokenTotals
    lifetime: TokenTotals


class AccountStore:
    """Small SQLite store for local-development authentication and usage."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    title TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS token_usage (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
                    message_id TEXT REFERENCES messages(id) ON DELETE SET NULL,
                    event_type TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_token_usage_user_created
                    ON token_usage(user_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_token_usage_session
                    ON token_usage(session_id);
                """
            )

    def create_user(self, name: str, email: str, password: str) -> AuthSession:
        normalized_email = email.strip().lower()
        user_id = str(uuid.uuid4())
        now = _utc_now()
        password_hash = self._hash_password(password)

        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO users (id, name, email, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, name.strip(), normalized_email, password_hash, now),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("An account with this email already exists.") from exc

        return self.create_session_for_user(user_id)

    def authenticate(self, email: str, password: str) -> AuthSession:
        normalized_email = email.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, password_hash
                FROM users
                WHERE email = ?
                """,
                (normalized_email,),
            ).fetchone()

        if not row or not self._verify_password(password, row["password_hash"]):
            raise ValueError("Invalid email or password.")

        return self.create_session_for_user(row["id"])

    def create_session_for_user(self, user_id: str) -> AuthSession:
        token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(token)
        now = _utc_now()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO auth_sessions (token_hash, user_id, created_at, last_seen_at)
                VALUES (?, ?, ?, ?)
                """,
                (token_hash, user_id, now, now),
            )

        user = self.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found.")
        return AuthSession(token=token, user=user)

    def user_for_token(self, token: str) -> AuthUser | None:
        token_hash = self._hash_token(token)
        now = _utc_now()

        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.name, u.email, u.created_at
                FROM auth_sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()

            if row:
                conn.execute(
                    "UPDATE auth_sessions SET last_seen_at = ? WHERE token_hash = ?",
                    (now, token_hash),
                )

        if not row:
            return None
        return AuthUser(
            id=row["id"],
            name=row["name"],
            email=row["email"],
            created_at=row["created_at"],
        )

    def delete_session(self, token: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?",
                (self._hash_token(token),),
            )

    def get_user_by_id(self, user_id: str) -> AuthUser | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, name, email, created_at
                FROM users
                WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
        if not row:
            return None
        return AuthUser(
            id=row["id"],
            name=row["name"],
            email=row["email"],
            created_at=row["created_at"],
        )

    def ensure_chat_session(self, session_id: str, user_id: str, title: str | None = None) -> None:
        now = _utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT user_id FROM chat_sessions WHERE id = ?",
                (session_id,),
            ).fetchone()

            if existing:
                if existing["user_id"] != user_id:
                    raise ValueError("Chat session does not belong to this user.")
                conn.execute(
                    "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
                    (now, session_id),
                )
                return

            conn.execute(
                """
                INSERT INTO chat_sessions (id, user_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, user_id, title, now, now),
            )

    def save_message(
        self,
        session_id: str,
        user_id: str,
        role: str,
        content: str,
    ) -> str:
        message_id = str(uuid.uuid4())
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (id, session_id, user_id, role, content, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (message_id, session_id, user_id, role, content, now),
            )
            conn.execute(
                "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
        return message_id

    def record_token_usage(
        self,
        user_id: str,
        session_id: str,
        message_id: str | None,
        event_type: str,
        input_tokens: int,
        output_tokens: int,
        model: str,
    ) -> None:
        total_tokens = input_tokens + output_tokens
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO token_usage (
                    id, user_id, session_id, message_id, event_type,
                    input_tokens, output_tokens, total_tokens, model, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    user_id,
                    session_id,
                    message_id,
                    event_type,
                    input_tokens,
                    output_tokens,
                    total_tokens,
                    model,
                    _utc_now(),
                ),
            )

    def usage_summary(self, user_id: str) -> UsageSummary:
        now = datetime.now(timezone.utc)
        day_prefix = now.date().isoformat()
        month_prefix = f"{now.year:04d}-{now.month:02d}"

        with self._connect() as conn:
            lifetime = self._sum_tokens(conn, user_id)
            today = self._sum_tokens(conn, user_id, day_prefix)
            monthly = self._sum_tokens(conn, user_id, month_prefix)

        return UsageSummary(
            today=today,
            monthly=monthly,
            lifetime=lifetime,
        )

    def session_total(self, user_id: str, session_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(total_tokens), 0) AS total
                FROM token_usage
                WHERE user_id = ? AND session_id = ?
                """,
                (user_id, session_id),
            ).fetchone()
        return int(row["total"] if row else 0)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _sum_tokens(
        self,
        conn: sqlite3.Connection,
        user_id: str,
        created_prefix: str | None = None,
    ) -> TokenTotals:
        if created_prefix:
            row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(input_tokens), 0) AS input_total,
                    COALESCE(SUM(output_tokens), 0) AS output_total,
                    COALESCE(SUM(total_tokens), 0) AS total
                FROM token_usage
                WHERE user_id = ? AND created_at LIKE ?
                """,
                (user_id, f"{created_prefix}%"),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(input_tokens), 0) AS input_total,
                    COALESCE(SUM(output_tokens), 0) AS output_total,
                    COALESCE(SUM(total_tokens), 0) AS total
                FROM token_usage
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
        if not row:
            return TokenTotals(input_tokens=0, output_tokens=0, total_tokens=0)
        return TokenTotals(
            input_tokens=int(row["input_total"]),
            output_tokens=int(row["output_total"]),
            total_tokens=int(row["total"]),
        )

    def _hash_password(self, password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            120_000,
        )
        return f"pbkdf2_sha256$120000${salt.hex()}${digest.hex()}"

    def _verify_password(self, password: str, password_hash: str) -> bool:
        try:
            algorithm, iterations_raw, salt_hex, digest_hex = password_hash.split("$")
        except ValueError:
            return False

        if algorithm != "pbkdf2_sha256":
            return False

        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations_raw),
        )
        return hmac.compare_digest(digest.hex(), digest_hex)

    def _hash_token(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

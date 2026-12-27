"""Independent local-only account system using stdlib scrypt and SQLite.

Design invariants:
- Email address is strictly a **local account identifier**, NOT an email-verified identity.
  No verification email is sent and no external account server is required.
- All accounts, sessions, and isolated per-account data live strictly on this device.
- Passwords are hashed using memory-hard ``hashlib.scrypt`` with a per-user 16-byte salt
  and verified in constant time using ``hmac.compare_digest``.
- Repeated failed login attempts trigger escalating cooldown lockouts per account.
- Session tokens are 256-bit random values stored as SHA-256 digests so a DB leak cannot
  directly impersonate an active session.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import shutil
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# scrypt parameters (balanced for modern mobile/desktop security and responsiveness)
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SALT_BYTES = 16

# Brute-force protection
MAX_FAILED_ATTEMPTS = 5
BASE_LOCKOUT_SECONDS = 30.0
MAX_LOCKOUT_SECONDS = 900.0  # 15 minutes cap
SESSION_TTL_SECONDS = 60 * 60 * 24 * 30  # 30 days

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8

LOCAL_IDENTIFIER_NOTICE = (
    "Your email address is used strictly as a local identifier on this device. "
    "It is not email-verified and does not sync across devices."
)


class AuthError(ValueError):
    """Raised for authentication or account management errors."""


class AccountLockedError(AuthError):
    """Raised when an account is temporarily locked due to repeated failed attempts."""

    def __init__(self, message: str, retry_after_seconds: float) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class LocalUser:
    user_id: str
    email: str  # Local identifier only (unverified)
    display_name: str
    created_at: float
    data_dir: Path
    email_verified: bool = False  # Always False; no external verification service

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "email": self.email,
            "display_name": self.display_name,
            "created_at": self.created_at,
            "email_verified": False,
            "local_only": True,
            "sync_enabled": False,
            "notice": LOCAL_IDENTIFIER_NOTICE,
        }


@dataclass(frozen=True)
class SessionInfo:
    token: str
    user: LocalUser
    expires_at: float


def _normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise AuthError("Please enter a valid email address format (used as a local ID).")
    return cleaned


def _validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Hash a password with scrypt and return ``scrypt$n$r$p$salt_hex$hash_hex``."""
    raw_salt = salt if salt is not None else secrets.token_bytes(_SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=raw_salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${raw_salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
    except ValueError:
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class LocalAccountStore:
    """SQLite-backed local-only account store with isolated per-user directories."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir).expanduser().resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.base_dir / "local_accounts.db"
        self.users_root = self.base_dir / "users"
        self.users_root.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS local_users (
                    user_id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    failed_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until REAL NOT NULL DEFAULT 0.0
                );
                CREATE TABLE IF NOT EXISTS local_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES local_users(user_id) ON DELETE CASCADE
                );
                """
            )
            conn.commit()

    def _user_data_dir(self, user_id: str) -> Path:
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", user_id)
        path = (self.users_root / safe_id).resolve()
        if path.parent != self.users_root.resolve():
            raise AuthError("Invalid user data path.")
        return path

    def _row_to_user(self, row: sqlite3.Row) -> LocalUser:
        return LocalUser(
            user_id=row["user_id"],
            email=row["email"],
            display_name=row["display_name"],
            created_at=float(row["created_at"]),
            data_dir=self._user_data_dir(row["user_id"]),
            email_verified=False,
        )

    def has_accounts(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(1) AS c FROM local_users").fetchone()
            return bool(row and row["c"] > 0)

    def list_accounts_public(self) -> list[dict[str, Any]]:
        """List local accounts without exposing password hashes or tokens."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_id, email, display_name, created_at FROM local_users ORDER BY created_at"
            ).fetchall()
        return [self._row_to_user(r).to_public_dict() for r in rows]

    def register(
        self,
        email: str,
        password: str,
        display_name: str | None = None,
    ) -> SessionInfo:
        normalized = _normalize_email(email)
        _validate_password(password)
        user_id = f"u_{secrets.token_hex(12)}"
        name = (display_name or normalized.split("@", 1)[0]).strip() or "Local User"
        pw_hash = hash_password(password)
        now = time.time()

        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO local_users (user_id, email, display_name, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, normalized, name, pw_hash, now),
                )
                conn.commit()
        except sqlite3.IntegrityError as exc:
            raise AuthError("A local account with this email identifier already exists.") from exc

        data_dir = self._user_data_dir(user_id)
        data_dir.mkdir(parents=True, exist_ok=True)
        for sub in ("memory", "models", "agents", "mcp", "oauth", "chats"):
            (data_dir / sub).mkdir(exist_ok=True)

        user = LocalUser(
            user_id=user_id,
            email=normalized,
            display_name=name,
            created_at=now,
            data_dir=data_dir,
            email_verified=False,
        )
        return self._create_session(user, now)

    def _create_session(self, user: LocalUser, now: float | None = None) -> SessionInfo:
        ts = now if now is not None else time.time()
        token = secrets.token_urlsafe(32)
        expires_at = ts + SESSION_TTL_SECONDS
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO local_sessions (token_hash, user_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (_hash_token(token), user.user_id, ts, expires_at),
            )
            conn.commit()
        return SessionInfo(token=token, user=user, expires_at=expires_at)

    def login(self, email: str, password: str, *, now: float | None = None) -> SessionInfo:
        normalized = _normalize_email(email)
        ts = now if now is not None else time.time()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM local_users WHERE email = ?", (normalized,)
            ).fetchone()
            if row is None:
                raise AuthError("Invalid email identifier or password.")

            locked_until = float(row["locked_until"] or 0.0)
            if ts < locked_until:
                retry_after = locked_until - ts
                raise AccountLockedError(
                    f"Too many failed attempts. Try again in {int(retry_after) + 1} seconds.",
                    retry_after_seconds=retry_after,
                )

            if not verify_password(password, row["password_hash"]):
                attempts = int(row["failed_attempts"] or 0) + 1
                new_locked_until = 0.0
                if attempts >= MAX_FAILED_ATTEMPTS:
                    exponent = max(0, attempts - MAX_FAILED_ATTEMPTS)
                    cooldown = min(BASE_LOCKOUT_SECONDS * (2**exponent), MAX_LOCKOUT_SECONDS)
                    new_locked_until = ts + cooldown
                conn.execute(
                    "UPDATE local_users SET failed_attempts = ?, locked_until = ? WHERE user_id = ?",
                    (attempts, new_locked_until, row["user_id"]),
                )
                conn.commit()
                if new_locked_until > ts:
                    retry_after = new_locked_until - ts
                    raise AccountLockedError(
                        f"Account temporarily locked after {attempts} failed attempts. "
                        f"Try again in {int(retry_after) + 1} seconds.",
                        retry_after_seconds=retry_after,
                    )
                raise AuthError("Invalid email identifier or password.")

            conn.execute(
                "UPDATE local_users SET failed_attempts = 0, locked_until = 0.0 WHERE user_id = ?",
                (row["user_id"],),
            )
            conn.commit()
            user = self._row_to_user(row)
        return self._create_session(user, ts)

    def resolve_session(self, token: str | None, *, now: float | None = None) -> LocalUser | None:
        if not token:
            return None
        ts = now if now is not None else time.time()
        digest = _hash_token(token)
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.user_id, u.email, u.display_name, u.created_at, s.expires_at
                FROM local_sessions s
                JOIN local_users u ON u.user_id = s.user_id
                WHERE s.token_hash = ?
                """,
                (digest,),
            ).fetchone()
            if row is None:
                return None
            if float(row["expires_at"]) <= ts:
                conn.execute("DELETE FROM local_sessions WHERE token_hash = ?", (digest,))
                conn.commit()
                return None
            return self._row_to_user(row)

    def logout(self, token: str | None) -> bool:
        if not token:
            return False
        digest = _hash_token(token)
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM local_sessions WHERE token_hash = ?", (digest,))
            conn.commit()
            return cur.rowcount > 0

    def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        _validate_password(new_password)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT password_hash FROM local_users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                raise AuthError("Account not found.")
            if not verify_password(current_password, row["password_hash"]):
                raise AuthError("Current password is incorrect.")
            conn.execute(
                "UPDATE local_users SET password_hash = ?, failed_attempts = 0, locked_until = 0.0 WHERE user_id = ?",
                (hash_password(new_password), user_id),
            )
            conn.commit()

    def delete_account(self, user_id: str, password: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT password_hash FROM local_users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                raise AuthError("Account not found.")
            if not verify_password(password, row["password_hash"]):
                raise AuthError("Password verification failed. Account was not deleted.")
            conn.execute("DELETE FROM local_sessions WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM local_users WHERE user_id = ?", (user_id,))
            conn.commit()
        data_dir = self._user_data_dir(user_id)
        if data_dir.exists():
            shutil.rmtree(data_dir)
        return True

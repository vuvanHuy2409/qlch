"""Tài khoản đăng nhập: mật khẩu băm PBKDF2 có muối, không chấp nhận mật khẩu mặc định cũ."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any, Dict, Optional

from app.database.connection import get_connection, transaction

DEFAULT_PASSWORD = "123456"
_ITERATIONS = 200_000


def _hash(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _ITERATIONS)
    return f"pbkdf2${_ITERATIONS}${salt}${digest.hex()}"


def _verify(password: str, stored: str) -> bool:
    if stored.startswith("pbkdf2$"):
        _, iterations, salt, expected = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(digest.hex(), expected)
    # Định dạng cũ (SHA-256 không muối) của bản trước
    return hmac.compare_digest(hashlib.sha256(password.encode("utf-8")).hexdigest(), stored)


def _check_new_password(password: str) -> None:
    if len(password) < 6:
        raise ValueError("Mật khẩu cần ít nhất 6 ký tự.")
    if password == DEFAULT_PASSWORD:
        raise ValueError("Không dùng mật khẩu mặc định 123456.")


def needs_account_setup() -> bool:
    """True khi chưa có tài khoản nào dùng mật khẩu riêng."""
    with get_connection() as conn:
        rows = conn.execute("SELECT password_hash FROM users WHERE is_active = 1").fetchall()
    return all(_verify(DEFAULT_PASSWORD, r["password_hash"]) for r in rows)


def default_username() -> str:
    """Tên đăng nhập của tài khoản đang dùng, để điền sẵn ở màn hình đăng nhập."""
    with get_connection() as conn:
        row = conn.execute("SELECT username FROM users WHERE is_active = 1 ORDER BY id LIMIT 1").fetchone()
    return row["username"] if row else ""


def create_owner_account(username: str, full_name: str, password: str) -> Dict[str, Any]:
    username = username.strip().lower()
    if not username:
        raise ValueError("Vui lòng nhập tên đăng nhập.")
    _check_new_password(password)
    if not needs_account_setup():
        raise ValueError("Đã có tài khoản, vui lòng đăng nhập.")
    with transaction() as conn:
        conn.execute("DELETE FROM users")
        conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, 'OWNER')",
            (username, _hash(password), full_name.strip() or username),
        )
    user = authenticate(username, password)
    assert user is not None
    return user


def authenticate(username: str, password: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? AND is_active = 1", (username.strip().lower(),)
        ).fetchone()
    if not row or password == DEFAULT_PASSWORD or not _verify(password, row["password_hash"]):
        return None
    if not row["password_hash"].startswith("pbkdf2$"):
        with transaction() as conn:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (_hash(password), row["id"]))
    user = dict(row)
    user.pop("password_hash")
    return user


def change_password(user_id: int, old_password: str, new_password: str) -> None:
    _check_new_password(new_password)
    with transaction() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row or not _verify(old_password, row["password_hash"]):
            raise ValueError("Mật khẩu hiện tại không đúng.")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (_hash(new_password), user_id))

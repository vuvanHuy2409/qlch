"""Quản lý kết nối SQLite an toàn giao dịch, đóng handle dứt điểm tránh khoá file trên Windows .EXE."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import PathManager
from app.utils.text_format import fold_text


def get_db_path() -> Path:
    cfg = PathManager.load()
    cfg.ensure_directories()
    return cfg.db_file_path


def _open_raw_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0)
    conn.row_factory = sqlite3.Row
    # fold(cột): bỏ dấu + chữ thường để tìm "nguyen" ra "Nguyễn"
    conn.create_function("fold", 1, fold_text, deterministic=True)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager đọc dữ liệu đảm bảo luôn gọi conn.close() sau khi dùng xong."""
    conn = _open_raw_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager giao dịch ghi: tự động commit hoặc rollback và luôn đóng kết nối."""
    conn = _open_raw_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

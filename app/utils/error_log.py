"""Diễn giải lỗi theo đúng nguyên nhân và ghi nhật ký lỗi ra file."""

from __future__ import annotations

import sqlite3
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.config import PathManager

LOG_NAME = "nhat_ky_loi.log"
_MAX_BYTES = 1_000_000


def log_path() -> Path:
    return PathManager.load().data_path / LOG_NAME


def is_rule_violation(exc: Optional[BaseException]) -> bool:
    """ValueError do chính ứng dụng ném ra khi chặn thao tác sai; không phải hỏng hóc."""
    return exc is None or type(exc) is ValueError


def describe_error(exc: BaseException) -> str:
    """Câu tiếng Việt nói đúng nguyên nhân của lỗi kỹ thuật."""
    text = str(exc).lower()
    if isinstance(exc, sqlite3.IntegrityError):
        if "unique" in text:
            return "Mã hoặc dữ liệu này đã tồn tại, không thể lưu trùng."
        if "foreign key" in text:
            return "Dữ liệu đang được nơi khác sử dụng hoặc liên kết tới mục không còn tồn tại."
        return "Dữ liệu thiếu hoặc không hợp lệ nên cơ sở dữ liệu từ chối lưu."
    if isinstance(exc, sqlite3.Error):
        if "locked" in text:
            return "Cơ sở dữ liệu đang bận. Hãy đóng cửa sổ phần mềm đang mở trùng rồi thử lại."
        if "disk is full" in text:
            return "Ổ đĩa đã đầy, không ghi được dữ liệu."
        if "malformed" in text or "not a database" in text:
            return "File dữ liệu bị hỏng. Hãy khôi phục từ bản sao lưu."
        return "Không đọc / ghi được cơ sở dữ liệu."
    if isinstance(exc, PermissionError):
        return "Không có quyền ghi file, hoặc file đang mở ở chương trình khác (ví dụ Excel)."
    if isinstance(exc, FileNotFoundError):
        return "Không tìm thấy file hoặc thư mục. Kiểm tra lại đường dẫn, ổ USB."
    if isinstance(exc, OSError):
        return "Lỗi đọc / ghi ổ đĩa hoặc thiết bị."
    return "Lỗi phần mềm ngoài dự kiến."


def write_log(context: str, message: str, exc: Optional[BaseException] = None, level: str = "") -> None:
    """Thao tác bị chặn ghi 1 dòng; lỗi kỹ thuật ghi kèm loại lỗi và vị trí trong mã nguồn."""
    try:
        path = log_path()
        if path.exists() and path.stat().st_size > _MAX_BYTES:
            path.replace(path.with_suffix(".log.cu"))
        level = level or ("CHẶN" if is_rule_violation(exc) else "LỖI")
        entry = f"{datetime.now():%Y-%m-%d %H:%M:%S} [{level}] {context}: {' '.join(message.split())}\n"
        if not is_rule_violation(exc):
            entry += "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        with path.open("a", encoding="utf-8") as handle:
            handle.write(entry)
    except Exception:
        pass  # Ghi log thất bại không được làm hỏng thao tác đang chạy

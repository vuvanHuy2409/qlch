"""Hẹn lịch sao lưu hàng tuần / hàng tháng sang ổ khác. Lịch bị lỡ sẽ chạy bù ở lần mở kế tiếp."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import PathManager
from app.database.connection import get_connection, transaction
from app.services.settings_service import backup_database_now

WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
_STAMP = "%Y-%m-%d %H:%M:%S"
_DEFAULTS = {
    "backup_dest": "",
    "weekly_enabled": "1",
    "weekly_day": "0",
    "weekly_time": "18:00",
    "weekly_last": "",
    "monthly_enabled": "1",
    "monthly_day": "1",
    "monthly_time": "18:00",
    "monthly_last": "",
    "backup_error": "",
}
_FOLDERS = {"weekly": "hang_tuan", "monthly": "hang_thang"}


def get_app_setting(key: str, default: str = "") -> str:
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_app_settings(values: Dict[str, str]) -> None:
    with transaction() as conn:
        conn.executemany(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            [(k, str(v)) for k, v in values.items()],
        )


def get_schedule() -> Dict[str, str]:
    return {key: get_app_setting(key, default) for key, default in _DEFAULTS.items()}


def validate_destination(folder: str) -> Path:
    if not folder.strip():
        raise ValueError("Vui lòng chọn thư mục sao lưu (nên ở ổ khác hoặc USB).")
    dest = Path(folder.strip()).expanduser()
    if not dest.is_absolute() or not dest.is_dir():
        raise ValueError(f"Không tìm thấy thư mục sao lưu: {folder}. Hãy cắm ổ đĩa hoặc chọn lại.")
    dest = dest.resolve()
    if dest == PathManager.load().data_path:
        raise ValueError("Thư mục sao lưu phải khác thư mục đang chứa dữ liệu.")
    probe = dest / ".write_test_tlm"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        raise ValueError(f"Không ghi được vào thư mục sao lưu: {exc}") from exc
    return dest


def is_same_disk(folder: str) -> bool:
    try:
        return os.stat(folder).st_dev == os.stat(PathManager.load().data_path).st_dev
    except OSError:
        return False


def save_schedule(values: Dict[str, str], now: Optional[datetime] = None) -> None:
    now = now or datetime.now()
    old = get_schedule()
    new = {**old, **{k: str(v) for k, v in values.items()}}
    new["backup_dest"] = str(validate_destination(new["backup_dest"]))
    if new["weekly_enabled"] != "1" and new["monthly_enabled"] != "1":
        raise ValueError("Bật ít nhất một lịch: hàng tuần hoặc hàng tháng.")
    for kind in _FOLDERS:
        changed = any(old[f"{kind}_{f}"] != new[f"{kind}_{f}"] for f in ("enabled", "day", "time"))
        # Lịch mới đặt thì tính từ bây giờ, không chạy ngược về quá khứ
        if changed or not new[f"{kind}_last"]:
            new[f"{kind}_last"] = now.strftime(_STAMP)
    new["backup_error"] = ""
    set_app_settings(new)


def latest_due(kind: str, day: int, time_text: str, now: datetime) -> datetime:
    """Mốc hẹn gần nhất đã đến (<= now)."""
    hour, minute = (int(x) for x in time_text.split(":"))
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if kind == "weekly":
        due -= timedelta(days=(now.weekday() - day) % 7)
        return due if due <= now else due - timedelta(days=7)
    due = due.replace(day=day)
    if due <= now:
        return due
    previous = now.replace(day=1) - timedelta(days=1)
    return due.replace(year=previous.year, month=previous.month)


def _verify_backup(path: Path) -> None:
    conn = sqlite3.connect(str(path))
    try:
        result = conn.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        conn.close()
    if result != "ok":
        raise ValueError(f"Bản sao lưu bị lỗi: {result}")


def backup_to_destination(kind: str) -> Path:
    dest = validate_destination(get_schedule()["backup_dest"])
    out = backup_database_now(dest / _FOLDERS[kind])
    _verify_backup(out)
    return out


def run_due_backups(now: Optional[datetime] = None) -> List[Path]:
    """Chạy các lịch đã đến hạn. Lỗi (vd. rút ổ) được ghi lại và thử lại ở lần kiểm tra sau."""
    now = now or datetime.now()
    plan: Dict[str, Any] = get_schedule()
    if not plan["backup_dest"]:
        return []
    done: List[Path] = []
    for kind in _FOLDERS:
        if plan[f"{kind}_enabled"] != "1":
            continue
        due = latest_due(kind, int(plan[f"{kind}_day"]), plan[f"{kind}_time"], now)
        last = plan[f"{kind}_last"]
        if last and datetime.strptime(last, _STAMP) >= due:
            continue
        try:
            done.append(backup_to_destination(kind))
        except Exception as exc:
            set_app_settings({"backup_error": str(exc)})
            continue
        set_app_settings({f"{kind}_last": now.strftime(_STAMP), "backup_error": ""})
    return done

"""Dịch vụ Cài đặt Cửa hàng Thành Lương Mobile, Tài khoản Ngân hàng và Sao lưu SQLite."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import DEFAULT_SHOP_NAME, PathManager
from app.database.connection import get_connection, get_db_path, transaction
from app.database.schema import init_db


def _row_dict(row: Optional[sqlite3.Row]) -> Dict[str, Any]:
    return dict(row) if row is not None else {}


def get_shop_settings() -> Dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM shop_settings WHERE id = 1").fetchone()
        if not row:
            init_db()
            row = conn.execute("SELECT * FROM shop_settings WHERE id = 1").fetchone()
        return _row_dict(row)


def update_shop_settings(data: Dict[str, Any]) -> Dict[str, Any]:
    with transaction() as conn:
        conn.execute(
            """
            UPDATE shop_settings
            SET shop_name = ?,
                slogan = ?,
                phone_primary = ?,
                phone_secondary = ?,
                address = ?,
                email = ?,
                tax_code = ?,
                logo_path = ?,
                invoice_footer = ?,
                warranty_policy = ?,
                default_paper_size = ?,
                default_printer_name = ?,
                show_qr_on_invoice = ?,
                min_margin_warn_pct = ?,
                auto_backup_on_exit = ?,
                max_backup_files = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """,
            (
                (data.get("shop_name") or DEFAULT_SHOP_NAME).strip(),
                (data.get("slogan") or "").strip(),
                (data.get("phone_primary") or "").strip(),
                (data.get("phone_secondary") or "").strip(),
                (data.get("address") or "").strip(),
                (data.get("email") or "").strip(),
                (data.get("tax_code") or "").strip(),
                (data.get("logo_path") or "").strip(),
                (data.get("invoice_footer") or "").strip(),
                (data.get("warranty_policy") or "").strip(),
                (data.get("default_paper_size") or "A5").strip(),
                (data.get("default_printer_name") or "").strip(),
                1 if data.get("show_qr_on_invoice", True) else 0,
                float(data.get("min_margin_warn_pct", 10.0) or 10.0),
                1 if data.get("auto_backup_on_exit", True) else 0,
                int(data.get("max_backup_files", 30) or 30),
            ),
        )
        conn.execute(
            "INSERT INTO audit_logs (action, entity_type, detail) VALUES (?, ?, ?)",
            ("UPDATE_SETTINGS", "SHOP_SETTINGS", f"Cập nhật thông tin cửa hàng & SĐT: {data.get('phone_primary', '')}"),
        )
    return get_shop_settings()


# ==================== TÀI KHOẢN NGÂN HÀNG ====================

def list_bank_accounts(active_only: bool = False) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM bank_accounts"
    if active_only:
        sql += " WHERE is_active = 1"
    sql += " ORDER BY is_default DESC, id ASC"
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(sql).fetchall()]


def get_bank_account(bank_id: Optional[int]) -> Optional[Dict[str, Any]]:
    if not bank_id:
        return None
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM bank_accounts WHERE id = ?", (bank_id,)).fetchone()
        return dict(row) if row else None


def get_default_bank_account() -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM bank_accounts WHERE is_active = 1 ORDER BY is_default DESC, id ASC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def save_bank_account(data: Dict[str, Any]) -> int:
    bank_id = data.get("id")
    bank_code = (data.get("bank_code") or "").strip().upper()
    bank_bin = (data.get("bank_bin") or "").strip()
    bank_name = (data.get("bank_name") or bank_code).strip()
    acc_num = (data.get("account_number") or "").strip()
    acc_holder = (data.get("account_holder") or "").strip().upper()
    branch = (data.get("branch") or "").strip()
    opening_bal = float(data.get("opening_balance", 0) or 0)
    is_default = 1 if data.get("is_default") else 0
    is_active = 1 if data.get("is_active", True) else 0
    notes = (data.get("notes") or "").strip()

    if not bank_bin or not acc_num or not acc_holder:
        raise ValueError("Vui lòng nhập đầy đủ Ngân hàng, Số tài khoản và Tên chủ tài khoản.")

    with transaction() as conn:
        existing_count = conn.execute("SELECT COUNT(*) FROM bank_accounts").fetchone()[0]
        if existing_count == 0:
            is_default = 1

        if is_default:
            conn.execute("UPDATE bank_accounts SET is_default = 0")

        if bank_id:
            old = conn.execute("SELECT opening_balance, current_balance FROM bank_accounts WHERE id = ?", (bank_id,)).fetchone()
            diff = opening_bal - float(old["opening_balance"]) if old else 0.0
            new_curr = (float(old["current_balance"]) + diff) if old else opening_bal
            conn.execute(
                """
                UPDATE bank_accounts
                SET bank_code = ?, bank_bin = ?, bank_name = ?, account_number = ?,
                    account_holder = ?, branch = ?, opening_balance = ?, current_balance = ?,
                    is_default = ?, is_active = ?, notes = ?
                WHERE id = ?
                """,
                (bank_code, bank_bin, bank_name, acc_num, acc_holder, branch, opening_bal, new_curr, is_default, is_active, notes, bank_id),
            )
            return int(bank_id)
        else:
            cur = conn.execute(
                """
                INSERT INTO bank_accounts (
                    bank_code, bank_bin, bank_name, account_number, account_holder,
                    branch, opening_balance, current_balance, is_default, is_active, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (bank_code, bank_bin, bank_name, acc_num, acc_holder, branch, opening_bal, opening_bal, is_default, is_active, notes),
            )
            return int(cur.lastrowid)


def delete_bank_account(bank_id: int) -> str:
    """Tài khoản đã có chứng từ thì chỉ ngừng dùng để lịch sử không mất liên kết."""
    with transaction() as conn:
        used = any(
            conn.execute(f"SELECT 1 FROM {table} WHERE bank_account_id = ? LIMIT 1", (bank_id,)).fetchone()
            for table in ("sales_invoices", "purchase_invoices", "projects", "repair_tickets", "cashbook_transactions")
        )
        if used:
            conn.execute("UPDATE bank_accounts SET is_active = 0, is_default = 0 WHERE id = ?", (bank_id,))
        else:
            conn.execute("DELETE FROM bank_accounts WHERE id = ?", (bank_id,))
        rem = conn.execute("SELECT id FROM bank_accounts WHERE is_default = 1").fetchone()
        if not rem:
            first = conn.execute("SELECT id FROM bank_accounts WHERE is_active = 1 ORDER BY id ASC LIMIT 1").fetchone()
            if first:
                conn.execute("UPDATE bank_accounts SET is_default = 1 WHERE id = ?", (first["id"],))
    return "DEACTIVATED" if used else "DELETED"


# ==================== SAO LƯU & KHÔI PHỤC SQLITE ====================

def backup_database_now(custom_dir: Optional[Path] = None) -> Path:
    """Sao lưu an toàn bằng SQLite Online Backup API (không bị lỗi kể cả khi đang mở DB)."""
    src_db = get_db_path()
    cfg = PathManager.load()
    target_dir = custom_dir or cfg.backup_path
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = target_dir / f"backup_thanh_luong_{stamp}.db"

    src_conn = sqlite3.connect(str(src_db))
    dst_conn = sqlite3.connect(str(backup_file))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    # Dọn bản cũ vượt quá giới hạn max_backup_files
    settings = get_shop_settings()
    max_files = max(5, int(settings.get("max_backup_files", 30) or 30))
    all_backups = sorted(target_dir.glob("backup_thanh_luong_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old_b in all_backups[max_files:]:
        try:
            old_b.unlink()
        except Exception:
            pass

    return backup_file


def list_backups() -> List[Dict[str, Any]]:
    b_dir = PathManager.load().backup_path
    if not b_dir.exists():
        return []
    result: List[Dict[str, Any]] = []
    for f in sorted(b_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True):
        st = f.stat()
        result.append(
            {
                "filename": f.name,
                "path": str(f),
                "size_kb": round(st.st_size / 1024, 1),
                "created_at": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return result


def restore_database(backup_file: Path) -> None:
    if not backup_file.exists():
        raise FileNotFoundError(f"Không tìm thấy tệp sao lưu: {backup_file}")
    # Kiểm tra tính hợp lệ SQLite trước khi ghi đè
    test_conn = sqlite3.connect(str(backup_file))
    try:
        tables = test_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        if not tables:
            raise ValueError("Tệp sao lưu không phải cơ sở dữ liệu hợp lệ.")
    finally:
        test_conn.close()

    # Tạo 1 bản backup dự phòng trạng thái hiện tại trước khi khôi phục
    backup_database_now()

    active_db = get_db_path()
    src_conn = sqlite3.connect(str(backup_file))
    dst_conn = sqlite3.connect(str(active_db))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    init_db(active_db)


def run_auto_backup_if_enabled() -> Optional[Path]:
    try:
        settings = get_shop_settings()
        if int(settings.get("auto_backup_on_exit", 1)) == 1:
            return backup_database_now()
    except Exception:
        pass
    return None

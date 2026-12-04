"""Dịch vụ Quản lý Khách hàng, Nhà cung cấp và Thu/Trả Công nợ hai chiều."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.database.connection import get_connection, transaction
from app.utils.text_format import clean_spaces, format_name
from app.utils.vn_money import format_vnd


def list_customers(search: str = "", debt_only: bool = False) -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if debt_only:
        conds.append("debt_balance > 0")
    if search.strip():
        kw = f"%{search.strip()}%"
        conds.append("(full_name LIKE ? OR phone LIKE ? OR code LIKE ? OR id_card_number LIKE ?)")
        params.extend([kw, kw, kw, kw])
    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM customers {where_sql} ORDER BY debt_balance DESC, id DESC", params).fetchall()]


def save_customer(data: Dict[str, Any]) -> int:
    name = format_name(data.get("full_name"))
    if not name:
        raise ValueError("Họ tên khách hàng không được để trống.")
    cid = data.get("id")
    with transaction() as conn:
        if cid:
            conn.execute(
                """
                UPDATE customers
                SET full_name = ?, phone = ?, id_card_number = ?, email = ?,
                    address = ?, customer_group = ?, notes = ?
                WHERE id = ?
                """,
                (
                    name,
                    clean_spaces(data.get("phone")),
                    (data.get("id_card_number") or "").strip(),
                    (data.get("email") or "").strip(),
                    (data.get("address") or "").strip(),
                    (data.get("customer_group") or "RETAIL").strip(),
                    (data.get("notes") or "").strip(),
                    cid,
                ),
            )
            return int(cid)
        cnt = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] + 1
        code = f"KH{cnt:04d}"
        while conn.execute("SELECT 1 FROM customers WHERE code = ?", (code,)).fetchone():
            cnt += 1
            code = f"KH{cnt:04d}"
        cur = conn.execute(
            """
            INSERT INTO customers (code, full_name, phone, id_card_number, email, address, customer_group, debt_balance, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                name,
                clean_spaces(data.get("phone")),
                (data.get("id_card_number") or "").strip(),
                (data.get("email") or "").strip(),
                (data.get("address") or "").strip(),
                (data.get("customer_group") or "RETAIL").strip(),
                float(data.get("debt_balance", 0) or 0),
                (data.get("notes") or "").strip(),
            ),
        )
        return int(cur.lastrowid)


def collect_customer_debt(
    customer_id: int,
    amount: float,
    channel: str = "CASH",
    bank_account_id: Optional[int] = None,
    note: str = "",
) -> str:
    """Thu nợ khách hàng và tự động ghi vào Sổ quỹ Tiền mặt hoặc Ngân hàng."""
    amt = float(amount or 0)
    if amt <= 0:
        raise ValueError("Số tiền thu nợ phải lớn hơn 0.")

    with transaction() as conn:
        cust = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not cust:
            raise ValueError("Không tìm thấy khách hàng.")
        debt = float(cust["debt_balance"])
        if amt > debt + 0.5:
            raise ValueError(f"Khách chỉ còn nợ {format_vnd(debt)}, không thể thu {format_vnd(amt)}.")
        if channel == "BANK" and not bank_account_id:
            raise ValueError("Vui lòng chọn Tài khoản Ngân hàng nhận tiền.")
        new_debt = max(0.0, debt - amt)
        conn.execute("UPDATE customers SET debt_balance = ? WHERE id = ?", (new_debt, customer_id))

        cnt = conn.execute("SELECT COUNT(*) FROM cashbook_transactions").fetchone()[0] + 1
        tx_code = f"PTN-{datetime.now().strftime('%Y%m%d')}-{cnt:04d}"
        while conn.execute("SELECT 1 FROM cashbook_transactions WHERE tx_code = ?", (tx_code,)).fetchone():
            cnt += 1
            tx_code = f"PTN-{datetime.now().strftime('%Y%m%d')}-{cnt:04d}"
        today = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            """
            INSERT INTO cashbook_transactions (
                tx_code, tx_type, category, channel, bank_account_id, amount,
                reference_type, reference_id, reference_code, counterparty_name, description, tx_date
            ) VALUES (?, 'INCOME', 'CUSTOMER_DEBT_COLLECT', ?, ?, ?, 'CUSTOMER', ?, ?, ?, ?, ?)
            """,
            (
                tx_code,
                channel,
                bank_account_id if channel == "BANK" else None,
                amt,
                customer_id,
                cust["code"],
                cust["full_name"],
                note or f"Thu công nợ khách hàng {cust['full_name']}",
                today,
            ),
        )
        if channel == "BANK" and bank_account_id:
            conn.execute("UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?", (amt, bank_account_id))
        return tx_code


def list_suppliers(search: str = "", debt_only: bool = False) -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if debt_only:
        conds.append("debt_balance > 0")
    if search.strip():
        kw = f"%{search.strip()}%"
        conds.append("(name LIKE ? OR phone LIKE ? OR code LIKE ? OR contact_person LIKE ?)")
        params.extend([kw, kw, kw, kw])
    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM suppliers {where_sql} ORDER BY debt_balance DESC, id DESC", params).fetchall()]


def save_supplier(data: Dict[str, Any]) -> int:
    name = format_name(data.get("name"))
    if not name:
        raise ValueError("Tên nhà cung cấp không được để trống.")
    sid = data.get("id")
    with transaction() as conn:
        if sid:
            conn.execute(
                """
                UPDATE suppliers
                SET name = ?, contact_person = ?, phone = ?, address = ?,
                    bank_bin = ?, bank_name = ?, bank_account = ?, bank_holder = ?, notes = ?
                WHERE id = ?
                """,
                (
                    name,
                    format_name(data.get("contact_person")),
                    clean_spaces(data.get("phone")),
                    (data.get("address") or "").strip(),
                    (data.get("bank_bin") or "").strip(),
                    (data.get("bank_name") or "").strip(),
                    (data.get("bank_account") or "").strip(),
                    (data.get("bank_holder") or "").strip().upper(),
                    (data.get("notes") or "").strip(),
                    sid,
                ),
            )
            return int(sid)
        cnt = conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] + 1
        code = f"NCC{cnt:03d}"
        while conn.execute("SELECT 1 FROM suppliers WHERE code = ?", (code,)).fetchone():
            cnt += 1
            code = f"NCC{cnt:03d}"
        cur = conn.execute(
            """
            INSERT INTO suppliers (
                code, name, contact_person, phone, address,
                bank_bin, bank_name, bank_account, bank_holder, debt_balance, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                name,
                format_name(data.get("contact_person")),
                clean_spaces(data.get("phone")),
                (data.get("address") or "").strip(),
                (data.get("bank_bin") or "").strip(),
                (data.get("bank_name") or "").strip(),
                (data.get("bank_account") or "").strip(),
                (data.get("bank_holder") or "").strip().upper(),
                float(data.get("debt_balance", 0) or 0),
                (data.get("notes") or "").strip(),
            ),
        )
        return int(cur.lastrowid)


def pay_supplier_debt(
    supplier_id: int,
    amount: float,
    channel: str = "CASH",
    bank_account_id: Optional[int] = None,
    note: str = "",
) -> str:
    """Trả nợ Nhà cung cấp và ghi vào Sổ quỹ."""
    amt = float(amount or 0)
    if amt <= 0:
        raise ValueError("Số tiền trả nợ phải lớn hơn 0.")

    with transaction() as conn:
        sup = conn.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
        if not sup:
            raise ValueError("Không tìm thấy nhà cung cấp.")
        debt = float(sup["debt_balance"])
        if amt > debt + 0.5:
            raise ValueError(f"Chỉ còn nợ nhà cung cấp {format_vnd(debt)}, không thể trả {format_vnd(amt)}.")
        if channel == "BANK" and not bank_account_id:
            raise ValueError("Vui lòng chọn Tài khoản Ngân hàng chi tiền.")
        new_debt = max(0.0, debt - amt)
        conn.execute("UPDATE suppliers SET debt_balance = ? WHERE id = ?", (new_debt, supplier_id))

        cnt = conn.execute("SELECT COUNT(*) FROM cashbook_transactions").fetchone()[0] + 1
        tx_code = f"PCN-{datetime.now().strftime('%Y%m%d')}-{cnt:04d}"
        while conn.execute("SELECT 1 FROM cashbook_transactions WHERE tx_code = ?", (tx_code,)).fetchone():
            cnt += 1
            tx_code = f"PCN-{datetime.now().strftime('%Y%m%d')}-{cnt:04d}"
        today = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            """
            INSERT INTO cashbook_transactions (
                tx_code, tx_type, category, channel, bank_account_id, amount,
                reference_type, reference_id, reference_code, counterparty_name, description, tx_date
            ) VALUES (?, 'EXPENSE', 'SUPPLIER_DEBT_PAY', ?, ?, ?, 'SUPPLIER', ?, ?, ?, ?, ?)
            """,
            (
                tx_code,
                channel,
                bank_account_id if channel == "BANK" else None,
                amt,
                supplier_id,
                sup["code"],
                sup["name"],
                note or f"Thanh toán công nợ NCC {sup['name']}",
                today,
            ),
        )
        if channel == "BANK" and bank_account_id:
            conn.execute("UPDATE bank_accounts SET current_balance = current_balance - ? WHERE id = ?", (amt, bank_account_id))
        return tx_code


def get_supplier(supplier_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
        return dict(row) if row else None


def delete_supplier(supplier_id: int) -> None:
    with transaction() as conn:
        row = conn.execute("SELECT debt_balance FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
        if not row:
            return
        used = conn.execute("SELECT 1 FROM purchase_invoices WHERE supplier_id = ? LIMIT 1", (supplier_id,)).fetchone()
        if used or float(row["debt_balance"]) > 0:
            raise ValueError("Nhà cung cấp đã có phiếu nhập hoặc còn công nợ nên không thể xoá. Bạn vẫn có thể sửa thông tin.")
        conn.execute("DELETE FROM suppliers WHERE id = ?", (supplier_id,))


def get_customer(customer_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
        return dict(row) if row else None


def delete_customer(customer_id: int) -> None:
    with transaction() as conn:
        row = conn.execute("SELECT code, debt_balance FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not row:
            return
        used = conn.execute("SELECT 1 FROM sales_invoices WHERE customer_id = ? LIMIT 1", (customer_id,)).fetchone()
        if used or float(row["debt_balance"]) > 0 or row["code"] == "KH0000":
            raise ValueError("Khách hàng đã có hoá đơn, còn công nợ hoặc là khách mặc định nên không thể xoá.")
        conn.execute("DELETE FROM customers WHERE id = ?", (customer_id,))

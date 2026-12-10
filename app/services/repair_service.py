"""Dịch vụ Quản lý Phiếu Tiếp nhận Sửa chữa & Bảo hành Thiết bị."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.utils.text_format import clean_phone
from app.database.connection import get_connection, transaction
from app.database.search import like_any


def _next_repair_code(conn: Any) -> str:
    today_tag = datetime.now().strftime("%Y%m%d")
    cnt = conn.execute("SELECT COUNT(*) FROM repair_tickets WHERE ticket_code LIKE ?", (f"SC-{today_tag}-%",)).fetchone()[0] + 1
    while True:
        code = f"SC-{today_tag}-{cnt:03d}"
        if not conn.execute("SELECT 1 FROM repair_tickets WHERE ticket_code = ?", (code,)).fetchone():
            return code
        cnt += 1


def _find_customer_id(conn: Any, name: str, phone: str) -> Optional[int]:
    """Tìm khách theo SĐT (nếu có) hoặc theo tên không dấu (nếu không có SĐT)."""
    if not name:
        return None
    if phone:
        row = conn.execute(
            "SELECT id FROM customers WHERE REPLACE(REPLACE(REPLACE(phone, ' ', ''), '.', ''), '-', '') = ?", (phone,)
        ).fetchone()
    else:
        row = conn.execute("SELECT id FROM customers WHERE fold(full_name) = fold(?)", (name,)).fetchone()
    return int(row["id"]) if row else None


def _ensure_customer(conn: Any, name: str, phone: str) -> Optional[int]:
    """Tự tạo khách hàng (nếu chưa có) để hiện ở tab Khách hàng - Công nợ, trả về id khách."""
    if not name:
        return None
    found = _find_customer_id(conn, name, phone)
    if found:
        return found
    from app.services.sales_service import _insert_customer

    return _insert_customer(conn, name, phone, "")


def _apply_customer_amounts(conn: Any, customer_id: Optional[int], total: float, paid: float, sign: int) -> None:
    """Cộng (sign=1) hoặc hoàn lại (sign=-1) tiền phiếu vào Tổng đã mua và Công nợ của khách."""
    if not customer_id:
        return
    total = max(0.0, float(total or 0))
    debt = max(0.0, total - max(0.0, float(paid or 0)))
    conn.execute(
        "UPDATE customers SET total_spent = MAX(0, total_spent + ?), debt_balance = MAX(0, debt_balance + ?) WHERE id = ?",
        (sign * total, sign * debt, customer_id),
    )


def link_existing_tickets() -> int:
    """Phiếu cũ (làm trước khi có tính năng này) chưa gắn khách: tạo/gắn khách và cộng tiền vào công nợ một lần."""
    n = 0
    with transaction() as conn:
        for t in conn.execute("SELECT * FROM repair_tickets WHERE customer_id IS NULL").fetchall():
            cid = _ensure_customer(conn, (t["customer_name"] or "").strip(), clean_phone(t["customer_phone"]))
            if not cid:
                continue
            conn.execute("UPDATE repair_tickets SET customer_id = ? WHERE id = ?", (cid, t["id"]))
            _apply_customer_amounts(conn, cid, t["total_charge"], t["paid_amount"], 1)
            n += 1
    return n


def save_repair_ticket(data: Dict[str, Any]) -> Dict[str, Any]:
    cust_name = (data.get("customer_name") or "").strip()
    device_model = (data.get("device_model") or "").strip()
    problem_desc = (data.get("problem_desc") or "").strip()
    if not cust_name or not device_model or not problem_desc:
        raise ValueError("Vui lòng nhập đầy đủ Tên khách, Tên máy/thiết bị và Mô tả lỗi.")

    tid = data.get("id")
    parts_cost = max(0.0, float(data.get("parts_cost_total", 0) or 0))
    parts_price = max(0.0, float(data.get("parts_price_total", 0) or 0))
    labor_fee = max(0.0, float(data.get("labor_fee", 0) or 0))
    total_charge = parts_price + labor_fee
    paid_amount = max(0.0, float(data.get("paid_amount", 0) or 0))
    status = (data.get("status") or "RECEIVED").strip()

    with transaction() as conn:
        cust_id = _ensure_customer(conn, cust_name, clean_phone(data.get("customer_phone")))
        bank_id = data.get("bank_account_id")
        if not bank_id:
            b = conn.execute("SELECT id FROM bank_accounts WHERE is_active = 1 ORDER BY is_default DESC, id ASC LIMIT 1").fetchone()
            if b:
                bank_id = int(b["id"])

        if tid:
            old = conn.execute("SELECT paid_amount, total_charge, customer_id, ticket_code FROM repair_tickets WHERE id = ?", (tid,)).fetchone()
            old_paid = float(old["paid_amount"]) if old else 0.0
            tcode = old["ticket_code"] if old else ""
            if paid_amount < old_paid:
                raise ValueError(
                    "Không giảm được số tiền đã thu vì Sổ quỹ đã ghi nhận. Nếu nhập sai, hãy xoá phiếu rồi lập lại."
                )
            if old:
                _apply_customer_amounts(conn, old["customer_id"], old["total_charge"], old["paid_amount"], -1)
            _apply_customer_amounts(conn, cust_id, total_charge, paid_amount, 1)
            conn.execute(
                """
                UPDATE repair_tickets
                SET customer_id = ?, ticket_type = ?, customer_name = ?, customer_phone = ?, device_model = ?,
                    imei_serial = ?, device_passcode = ?, accessories = ?, condition_in = ?,
                    problem_desc = ?, diagnosis_note = ?, parts_cost_total = ?, parts_price_total = ?,
                    labor_fee = ?, total_charge = ?, paid_amount = ?, bank_account_id = ?,
                    status = ?, promised_date = ?, notes = ?,
                    delivered_date = CASE WHEN ? = 'DELIVERED' AND delivered_date = '' THEN CURRENT_TIMESTAMP ELSE delivered_date END
                WHERE id = ?
                """,
                (
                    cust_id,
                    (data.get("ticket_type") or "REPAIR").strip(),
                    cust_name,
                    clean_phone(data.get("customer_phone")),
                    device_model,
                    (data.get("imei_serial") or "").strip(),
                    (data.get("device_passcode") or "").strip(),
                    (data.get("accessories") or "").strip(),
                    (data.get("condition_in") or "").strip(),
                    problem_desc,
                    (data.get("diagnosis_note") or "").strip(),
                    parts_cost,
                    parts_price,
                    labor_fee,
                    total_charge,
                    paid_amount,
                    bank_id,
                    status,
                    (data.get("promised_date") or "").strip(),
                    (data.get("notes") or "").strip(),
                    status,
                    tid,
                ),
            )
            diff_pay = paid_amount - old_paid
            if diff_pay > 0:
                channel = data.get("payment_channel", "CASH")
                conn.execute(
                    """
                    INSERT INTO cashbook_transactions (
                        tx_code, tx_type, category, channel, bank_account_id, amount,
                        reference_type, reference_id, reference_code, counterparty_name, description, tx_date
                    ) VALUES (?, 'INCOME', 'REPAIR', ?, ?, ?, 'REPAIR_TICKET', ?, ?, ?, ?, ?)
                    """,
                    (
                        f"PT-{tcode}-{datetime.now().strftime('%H%M%S')}",
                        channel,
                        bank_id if channel == "BANK" else None,
                        diff_pay,
                        tid,
                        tcode,
                        cust_name,
                        f"Thu tiền sửa chữa máy {device_model} ({tcode})",
                        datetime.now().strftime("%Y-%m-%d %H:%M"),
                    ),
                )
                if channel == "BANK" and bank_id:
                    conn.execute("UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?", (diff_pay, bank_id))
            target_id = int(tid)
        else:
            tcode = _next_repair_code(conn)
            rec_date = (data.get("received_date") or datetime.now().strftime("%Y-%m-%d %H:%M")).strip()
            cur = conn.execute(
                """
                INSERT INTO repair_tickets (
                    ticket_code, customer_id, ticket_type, customer_name, customer_phone, device_model,
                    imei_serial, device_passcode, accessories, condition_in, problem_desc,
                    diagnosis_note, parts_cost_total, parts_price_total, labor_fee, total_charge,
                    paid_amount, bank_account_id, status, received_date, promised_date, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tcode,
                    cust_id,
                    (data.get("ticket_type") or "REPAIR").strip(),
                    cust_name,
                    clean_phone(data.get("customer_phone")),
                    device_model,
                    (data.get("imei_serial") or "").strip(),
                    (data.get("device_passcode") or "").strip(),
                    (data.get("accessories") or "").strip(),
                    (data.get("condition_in") or "").strip(),
                    problem_desc,
                    (data.get("diagnosis_note") or "").strip(),
                    parts_cost,
                    parts_price,
                    labor_fee,
                    total_charge,
                    paid_amount,
                    bank_id,
                    status,
                    rec_date,
                    (data.get("promised_date") or "").strip(),
                    (data.get("notes") or "").strip(),
                ),
            )
            target_id = int(cur.lastrowid)
            _apply_customer_amounts(conn, cust_id, total_charge, paid_amount, 1)
            if paid_amount > 0:
                channel = data.get("payment_channel", "CASH")
                conn.execute(
                    """
                    INSERT INTO cashbook_transactions (
                        tx_code, tx_type, category, channel, bank_account_id, amount,
                        reference_type, reference_id, reference_code, counterparty_name, description, tx_date
                    ) VALUES (?, 'INCOME', 'REPAIR', ?, ?, ?, 'REPAIR_TICKET', ?, ?, ?, ?, ?)
                    """,
                    (
                        f"PT-{tcode}",
                        channel,
                        bank_id if channel == "BANK" else None,
                        paid_amount,
                        target_id,
                        tcode,
                        cust_name,
                        f"Tạm ứng/Thu sửa chữa {device_model}",
                        rec_date,
                    ),
                )
                if channel == "BANK" and bank_id:
                    conn.execute("UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?", (paid_amount, bank_id))

    return get_repair_ticket(target_id)


def list_repair_tickets(search: str = "", status: str = "", date_from: str = "", date_to: str = "") -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if status:
        conds.append("status = ?")
        params.append(status)
    if search.strip():
        cond, args = like_any(("ticket_code", "customer_name", "customer_phone", "device_model", "imei_serial"), search)
        conds.append(cond)
        params.extend(args)
    if date_from:
        conds.append("substr(received_date, 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        conds.append("substr(received_date, 1, 10) <= ?")
        params.append(date_to)
    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM repair_tickets {where_sql} ORDER BY id DESC", params).fetchall()]


def get_repair_ticket(ticket_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM repair_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not row:
            raise ValueError("Không tìm thấy phiếu sửa chữa.")
        d = dict(row)
        if d.get("bank_account_id"):
            b = conn.execute("SELECT * FROM bank_accounts WHERE id = ?", (d["bank_account_id"],)).fetchone()
            d["bank_account"] = dict(b) if b else None
        return d


def delete_repair_ticket(ticket_id: int) -> None:
    """Xoá phiếu và hoàn tác mọi khoản tiền phiếu đã ghi vào Sổ quỹ / tài khoản."""
    with transaction() as conn:
        txs = conn.execute(
            "SELECT * FROM cashbook_transactions WHERE reference_type = 'REPAIR_TICKET' AND reference_id = ?",
            (ticket_id,),
        ).fetchall()
        for tx in txs:
            if tx["channel"] == "BANK" and tx["bank_account_id"]:
                conn.execute(
                    "UPDATE bank_accounts SET current_balance = current_balance - ? WHERE id = ?",
                    (tx["amount"], tx["bank_account_id"]),
                )
        conn.execute(
            "DELETE FROM cashbook_transactions WHERE reference_type = 'REPAIR_TICKET' AND reference_id = ?",
            (ticket_id,),
        )
        tk = conn.execute("SELECT customer_id, total_charge, paid_amount FROM repair_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if tk:
            _apply_customer_amounts(conn, tk["customer_id"], tk["total_charge"], tk["paid_amount"], -1)
        conn.execute("DELETE FROM repair_tickets WHERE id = ?", (ticket_id,))

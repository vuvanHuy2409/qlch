"""Dịch vụ Quản lý Dự án & Build Tiền Thiết kế / Tiền Đầu vào / Giá bán (Project & Cost Builder)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.utils.text_format import clean_phone
from app.services.product_service import sync_product_imei_stock
from app.database.connection import get_connection, transaction
from app.database.search import like_any
from app.services.sales_service import create_sales_invoice


def calculate_project_financials(
    items: List[Dict[str, Any]],
    other_expense: float = 0.0,
    discount_amount: float = 0.0,
    tax_pct: float = 0.0,
    deposit_received: float = 0.0,
) -> Dict[str, float]:
    """Tính toán tức thời toàn bộ chỉ số Tài chính Dự án: Giá vốn đầu vào, Tiền thiết kế, Giá bán & Biên lợi nhuận."""
    material_cost_total = 0.0
    material_sell_total = 0.0
    design_cost_total = 0.0
    design_sell_total = 0.0

    for it in items:
        rtype = (it.get("row_type") or "MATERIAL").strip().upper()
        qty = float(it.get("quantity", 1) or 0)
        ucost = float(it.get("unit_cost", 0) or 0)
        uprice = float(it.get("unit_price", 0) or 0)
        tcost = qty * ucost
        tprice = qty * uprice

        if rtype in ("DESIGN", "LABOR", "OTHER"):
            design_cost_total += tcost
            design_sell_total += tprice
        else:
            material_cost_total += tcost
            material_sell_total += tprice

    other_exp = max(0.0, float(other_expense or 0))
    disc = max(0.0, float(discount_amount or 0))
    tpct = max(0.0, float(tax_pct or 0))
    dep = max(0.0, float(deposit_received or 0))

    raw_quote = material_sell_total + design_sell_total
    after_disc = max(0.0, raw_quote - disc)
    tax_amt = round(after_disc * tpct / 100.0)
    total_quote_price = after_disc + tax_amt
    total_input_cost = material_cost_total + design_cost_total + other_exp
    expected_profit = total_quote_price - total_input_cost
    margin_pct = (expected_profit / total_quote_price * 100.0) if total_quote_price > 0 else 0.0
    remaining = max(0.0, total_quote_price - dep)

    return {
        "material_cost_total": material_cost_total,
        "material_sell_total": material_sell_total,
        "design_cost_total": design_cost_total,
        "design_sell_total": design_sell_total,
        "other_expense": other_exp,
        "discount_amount": disc,
        "tax_pct": tpct,
        "tax_amount": tax_amt,
        "total_input_cost": total_input_cost,
        "total_quote_price": total_quote_price,
        "expected_profit": expected_profit,
        "profit_margin_pct": round(margin_pct, 2),
        "deposit_received": dep,
        "remaining_amount": remaining,
    }


def _next_project_code(conn: Any) -> str:
    today_tag = datetime.now().strftime("%Y%m%d")
    cnt = conn.execute("SELECT COUNT(*) FROM projects WHERE project_code LIKE ?", (f"DA-{today_tag}-%",)).fetchone()[0] + 1
    while True:
        code = f"DA-{today_tag}-{cnt:03d}"
        if not conn.execute("SELECT 1 FROM projects WHERE project_code = ?", (code,)).fetchone():
            return code
        cnt += 1


def save_project(payload: Dict[str, Any]) -> Dict[str, Any]:
    project_name = (payload.get("project_name") or "").strip()
    if not project_name:
        raise ValueError("Tên dự án / gói thiết kế không được để trống.")

    items = payload.get("items") or []
    proj_id = payload.get("id")

    with transaction() as conn:
        existing_dep = 0.0
        if proj_id:
            old_p = conn.execute("SELECT deposit_received FROM projects WHERE id = ?", (proj_id,)).fetchone()
            if old_p:
                existing_dep = float(old_p["deposit_received"])

        dep_val = float(payload.get("deposit_received", existing_dep) or 0)
        fin = calculate_project_financials(
            items=items,
            other_expense=float(payload.get("other_expense", 0) or 0),
            discount_amount=float(payload.get("discount_amount", 0) or 0),
            tax_pct=float(payload.get("tax_pct", 0) or 0),
            deposit_received=dep_val,
        )

        bank_id = payload.get("bank_account_id")
        if not bank_id:
            b = conn.execute("SELECT id FROM bank_accounts WHERE is_active = 1 ORDER BY is_default DESC, id ASC LIMIT 1").fetchone()
            if b:
                bank_id = int(b["id"])

        if proj_id:
            conn.execute(
                """
                UPDATE projects
                SET project_name = ?, customer_id = ?, customer_name = ?, customer_phone = ?, customer_address = ?,
                    status = ?, material_cost_total = ?, material_sell_total = ?, design_cost_total = ?, design_sell_total = ?,
                    other_expense = ?, discount_amount = ?, tax_pct = ?, tax_amount = ?,
                    total_input_cost = ?, total_quote_price = ?, expected_profit = ?, profit_margin_pct = ?,
                    deposit_received = ?, remaining_amount = ?, bank_account_id = ?,
                    start_date = ?, due_date = ?, scope_description = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    project_name,
                    payload.get("customer_id"),
                    (payload.get("customer_name") or "").strip(),
                    clean_phone(payload.get("customer_phone")),
                    (payload.get("customer_address") or "").strip(),
                    (payload.get("status") or "DRAFT").strip(),
                    fin["material_cost_total"],
                    fin["material_sell_total"],
                    fin["design_cost_total"],
                    fin["design_sell_total"],
                    fin["other_expense"],
                    fin["discount_amount"],
                    fin["tax_pct"],
                    fin["tax_amount"],
                    fin["total_input_cost"],
                    fin["total_quote_price"],
                    fin["expected_profit"],
                    fin["profit_margin_pct"],
                    fin["deposit_received"],
                    fin["remaining_amount"],
                    bank_id,
                    (payload.get("start_date") or datetime.now().strftime("%Y-%m-%d")).strip(),
                    (payload.get("due_date") or "").strip(),
                    (payload.get("scope_description") or "").strip(),
                    (payload.get("notes") or "").strip(),
                    proj_id,
                ),
            )
            conn.execute("DELETE FROM project_items WHERE project_id = ?", (proj_id,))
            target_id = int(proj_id)
        else:
            p_code = _next_project_code(conn)
            cur = conn.execute(
                """
                INSERT INTO projects (
                    project_code, project_name, customer_id, customer_name, customer_phone, customer_address,
                    status, material_cost_total, material_sell_total, design_cost_total, design_sell_total,
                    other_expense, discount_amount, tax_pct, tax_amount,
                    total_input_cost, total_quote_price, expected_profit, profit_margin_pct,
                    deposit_received, remaining_amount, bank_account_id,
                    start_date, due_date, scope_description, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    p_code,
                    project_name,
                    payload.get("customer_id"),
                    (payload.get("customer_name") or "").strip(),
                    clean_phone(payload.get("customer_phone")),
                    (payload.get("customer_address") or "").strip(),
                    (payload.get("status") or "DRAFT").strip(),
                    fin["material_cost_total"],
                    fin["material_sell_total"],
                    fin["design_cost_total"],
                    fin["design_sell_total"],
                    fin["other_expense"],
                    fin["discount_amount"],
                    fin["tax_pct"],
                    fin["tax_amount"],
                    fin["total_input_cost"],
                    fin["total_quote_price"],
                    fin["expected_profit"],
                    fin["profit_margin_pct"],
                    fin["deposit_received"],
                    fin["remaining_amount"],
                    bank_id,
                    (payload.get("start_date") or datetime.now().strftime("%Y-%m-%d")).strip(),
                    (payload.get("due_date") or "").strip(),
                    (payload.get("scope_description") or "").strip(),
                    (payload.get("notes") or "").strip(),
                ),
            )
            target_id = int(cur.lastrowid)

        for it in items:
            qty = float(it.get("quantity", 1) or 1)
            uc = float(it.get("unit_cost", 0) or 0)
            up = float(it.get("unit_price", 0) or 0)
            tc = qty * uc
            tp = qty * up
            conn.execute(
                """
                INSERT INTO project_items (
                    project_id, row_type, product_id, imei_id, item_name, spec_note,
                    unit, quantity, unit_cost, total_cost, unit_price, total_price, line_profit, warranty_months
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    target_id,
                    (it.get("row_type") or "MATERIAL").strip().upper(),
                    it.get("product_id"),
                    it.get("imei_id"),
                    (it.get("item_name") or "Hạng mục").strip(),
                    (it.get("spec_note") or "").strip(),
                    (it.get("unit") or "Bộ").strip(),
                    qty,
                    uc,
                    tc,
                    up,
                    tp,
                    tp - tc,
                    int(it.get("warranty_months", 0) or 0),
                ),
            )

    return get_project_detail(target_id)


def list_projects(search: str = "", status: str = "", date_from: str = "", date_to: str = "") -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if status:
        conds.append("status = ?")
        params.append(status)
    if search.strip():
        cond, args = like_any(("project_code", "project_name", "customer_name", "customer_phone"), search)
        conds.append(cond)
        params.extend(args)
    if date_from:
        conds.append("date(created_at, 'localtime') >= ?")
        params.append(date_from)
    if date_to:
        conds.append("date(created_at, 'localtime') <= ?")
        params.append(date_to)
    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM projects {where_sql} ORDER BY id DESC", params).fetchall()]


def get_project_detail(project_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise ValueError("Không tìm thấy dự án.")
        items = [dict(r) for r in conn.execute("SELECT * FROM project_items WHERE project_id = ? ORDER BY id ASC", (project_id,)).fetchall()]
        bank = None
        if proj["bank_account_id"]:
            brow = conn.execute("SELECT * FROM bank_accounts WHERE id = ?", (proj["bank_account_id"],)).fetchone()
            if brow:
                bank = dict(brow)
        res = dict(proj)
        res["items"] = items
        res["bank_account"] = bank
        return res


def record_project_deposit(
    project_id: int,
    amount: float,
    channel: str = "BANK",
    bank_account_id: Optional[int] = None,
    note: str = "",
) -> Dict[str, Any]:
    """Thu tiền đặt cọc / tạm ứng dự án và cập nhật Sổ quỹ."""
    amt = float(amount or 0)
    if amt <= 0:
        raise ValueError("Số tiền đặt cọc phải lớn hơn 0.")
    with transaction() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise ValueError("Không tìm thấy dự án.")
        new_dep = float(proj["deposit_received"]) + amt
        new_rem = max(0.0, float(proj["total_quote_price"]) - new_dep)
        new_status = "IN_PROGRESS" if proj["status"] in ("DRAFT", "QUOTED") else proj["status"]
        conn.execute(
            "UPDATE projects SET deposit_received = ?, remaining_amount = ?, status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (new_dep, new_rem, new_status, project_id),
        )
        tx_code = f"COC-{proj['project_code']}-{datetime.now().strftime('%H%M%S')}"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            """
            INSERT INTO cashbook_transactions (
                tx_code, tx_type, category, channel, bank_account_id, amount,
                reference_type, reference_id, reference_code, counterparty_name, description, tx_date
            ) VALUES (?, 'INCOME', 'PROJECT_DEPOSIT', ?, ?, ?, 'PROJECT', ?, ?, ?, ?, ?)
            """,
            (
                tx_code,
                channel,
                bank_account_id if channel == "BANK" else None,
                amt,
                project_id,
                proj["project_code"],
                proj["customer_name"],
                note or f"Thu đặt cọc dự án {proj['project_name']}",
                now_str,
            ),
        )
        if channel == "BANK" and bank_account_id:
            conn.execute("UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?", (amt, bank_account_id))
    return get_project_detail(project_id)


def convert_project_to_sales_invoice(
    project_id: int,
    paid_cash: float = 0.0,
    paid_bank: float = 0.0,
    bank_account_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Chuyển toàn bộ Dự án đã chốt thành Hoá đơn Xuất chính thức (trừ kho thiết bị & trừ cọc đã nhận)."""
    proj = get_project_detail(project_id)
    if proj.get("converted_invoice_id"):
        raise ValueError("Dự án này đã được xuất thành Hoá đơn trước đó.")

    sales_items_payload: List[Dict[str, Any]] = []
    for pit in proj["items"]:
        rtype = pit["row_type"]
        is_service = rtype in ("DESIGN", "LABOR", "OTHER", "EXTERNAL") and not pit.get("product_id")
        sales_items_payload.append(
            {
                "item_type": "DESIGN_SERVICE" if is_service or rtype in ("DESIGN", "LABOR", "OTHER") else "PRODUCT",
                "product_id": pit.get("product_id"),
                "imei_id": pit.get("imei_id"),
                "item_name": pit["item_name"],
                "unit": pit["unit"],
                "quantity": pit["quantity"],
                "unit_cost": pit["unit_cost"],
                "unit_price": pit["unit_price"],
                "discount_line": 0,
                "warranty_months": pit.get("warranty_months", 0),
            }
        )

    invoice = create_sales_invoice(
        {
            "invoice_type": "PROJECT",
            "project_id": project_id,
            "customer_id": proj.get("customer_id"),
            "customer_name": proj.get("customer_name") or "Khách dự án",
            "customer_phone": proj.get("customer_phone") or "",
            "customer_address": proj.get("customer_address") or "",
            "discount_amount": proj.get("discount_amount", 0),
            "tax_pct": proj.get("tax_pct", 0),
            "deposit_deduct": proj.get("deposit_received", 0),
            "paid_cash": paid_cash,
            "paid_bank": paid_bank,
            "bank_account_id": bank_account_id or proj.get("bank_account_id"),
            "notes": f"Nghiệm thu & Xuất từ Dự án {proj['project_code']} - {proj['project_name']}",
            "items": sales_items_payload,
        }
    )

    with transaction() as conn:
        conn.execute(
            "UPDATE projects SET status = 'COMPLETED', converted_invoice_id = ?, remaining_amount = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (invoice["id"], project_id),
        )
    return invoice


def delete_project(project_id: int) -> None:
    """Xoá hẳn báo giá. Chưa xuất hoá đơn thì xoá luôn phiếu thu cọc; đã xuất thì giữ vì tiền thuộc hoá đơn."""
    with transaction() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise ValueError("Không tìm thấy báo giá.")
        if not proj["converted_invoice_id"]:
            deposit = "reference_type = 'PROJECT' AND reference_id = ?"
            for tx in conn.execute(f"SELECT * FROM cashbook_transactions WHERE {deposit}", (project_id,)).fetchall():
                if tx["channel"] == "BANK" and tx["bank_account_id"]:
                    conn.execute(
                        "UPDATE bank_accounts SET current_balance = current_balance - ? WHERE id = ?",
                        (tx["amount"], tx["bank_account_id"]),
                    )
            conn.execute(f"DELETE FROM cashbook_transactions WHERE {deposit}", (project_id,))
        held = conn.execute(
            "SELECT id, product_id FROM product_imeis WHERE project_id = ? AND status = 'RESERVED_PROJECT'", (project_id,)
        ).fetchall()
        for row in held:
            conn.execute("UPDATE product_imeis SET status = 'IN_STOCK', project_id = NULL WHERE id = ?", (row["id"],))
            sync_product_imei_stock(conn, int(row["product_id"]))
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

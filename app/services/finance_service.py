"""Dịch vụ Sổ quỹ Tiền mặt - Ngân hàng, Báo cáo Lãi lỗ Hộ kinh doanh và Thống kê Dashboard."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.database.connection import get_connection, transaction
from app.database.search import like_any
from app.utils.text_format import fold_text


def create_cashbook_voucher(data: Dict[str, Any]) -> int:
    """Lập Phiếu Thu / Phiếu Chi ngoài (Tiền điện, mặt bằng, vận chuyển, thu nhập khác...)."""
    tx_type = (data.get("tx_type") or "EXPENSE").strip().upper()
    channel = (data.get("channel") or "CASH").strip().upper()
    amount = float(data.get("amount", 0) or 0)
    if amount <= 0:
        raise ValueError("Số tiền giao dịch phải lớn hơn 0.")

    bank_id = data.get("bank_account_id") if channel == "BANK" else None
    if channel == "BANK" and not bank_id:
        raise ValueError("Vui lòng chọn Tài khoản Ngân hàng.")
    category = (data.get("category") or ("OTHER_INCOME" if tx_type == "INCOME" else "OPERATING_EXPENSE")).strip()
    prefix = "PT" if tx_type == "INCOME" else "PC"
    tx_date = (data.get("tx_date") or datetime.now().strftime("%Y-%m-%d %H:%M")).strip()

    with transaction() as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM cashbook_transactions").fetchone()[0] + 1
        tx_code = f"{prefix}-{datetime.now().strftime('%Y%m%d')}-{cnt:04d}"
        while conn.execute("SELECT 1 FROM cashbook_transactions WHERE tx_code = ?", (tx_code,)).fetchone():
            cnt += 1
            tx_code = f"{prefix}-{datetime.now().strftime('%Y%m%d')}-{cnt:04d}"

        cur = conn.execute(
            """
            INSERT INTO cashbook_transactions (
                tx_code, tx_type, category, channel, bank_account_id, amount,
                counterparty_name, description, tx_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tx_code,
                tx_type,
                category,
                channel,
                bank_id,
                amount,
                (data.get("counterparty_name") or "").strip(),
                (data.get("description") or "").strip(),
                tx_date,
            ),
        )
        if channel == "BANK" and bank_id:
            delta = amount if tx_type == "INCOME" else -amount
            conn.execute("UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?", (delta, bank_id))
        return int(cur.lastrowid)


def list_cashbook_transactions(
    date_from: str = "",
    date_to: str = "",
    channel: str = "",
    tx_type: str = "",
    search: str = "",
    category_codes: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """category_codes: chỉ lấy phiếu bán hàng có điện thoại ("DM-DT") / máy tính bảng ("DM-MTB")."""
    conds: List[str] = []
    params: List[Any] = []
    if date_from:
        conds.append("substr(c.tx_date, 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        conds.append("substr(c.tx_date, 1, 10) <= ?")
        params.append(date_to)
    if channel:
        conds.append("c.channel = ?")
        params.append(channel)
    if tx_type:
        conds.append("c.tx_type = ?")
        params.append(tx_type)
    if search.strip():
        cond, args = like_any(("c.tx_code", "c.description", "c.counterparty_name", "c.reference_code"), search)
        item_cond, item_args = like_any(("si.item_name", "si.imei_display"), search)
        conds.append(
            f"({cond} OR (c.reference_type = 'SALES_INVOICE' AND EXISTS "
            f"(SELECT 1 FROM sales_items si WHERE si.sales_invoice_id = c.reference_id AND {item_cond})))"
        )
        params.extend(args + item_args)
    if category_codes:
        ids = sorted({sale["invoice_id"] for sale in _sold_devices(category_codes)})
        conds.append(f"c.reference_type = 'SALES_INVOICE' AND c.reference_id IN ({', '.join('?' * len(ids)) or 'NULL'})")
        params.extend(ids)
    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"""
        SELECT c.*, COALESCE(b.bank_code || ' - ' || b.account_number,
               CASE WHEN c.channel = 'BANK' THEN 'TK đã xoá' ELSE 'Tiền mặt' END) AS account_label,
               CASE WHEN c.reference_type = 'SALES_INVOICE' THEN (
                   SELECT group_concat(si.item_name || CASE WHEN si.quantity != 1 THEN printf(' x%g', si.quantity) ELSE '' END, ', ')
                   FROM sales_items si WHERE si.sales_invoice_id = c.reference_id
               ) END AS sold_items
        FROM cashbook_transactions c
        LEFT JOIN bank_accounts b ON b.id = c.bank_account_id
        {where_sql}
        ORDER BY c.id DESC
    """
    with get_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    # Ghép tên hàng lúc đọc (không sửa dữ liệu) nên phiếu bán cũ cũng hiện nội dung
    for row in rows:
        sold = row.pop("sold_items")
        if sold:
            row["description"] = f"Bán {sold} — {row['description']}"
    return rows


# Tên máy bắt đầu bằng hãng / dòng máy; phụ kiện kiểu "Cường lực iPhone", "Dây sạc iPad" vì thế không lọt
_PHONE_NAME = re.compile(
    r"^(dien thoai|dt |iphone|ip ?\d|samsung|ss |galaxy|oppo|vivo|xiaomi|redmi|poco|realme|nokia|itel|masstel|tecno|honor|huawei)"
)
_TABLET_NAME = re.compile(r"^(may tinh bang|ipad|tablet|(samsung |ss |xiaomi |redmi |oppo |lenovo )?(galaxy )?(tab|pad)\b)")
_NOT_DEVICE = re.compile(
    r"\b(sac|cap|op|kinh|cuong luc|dan|tai nghe|bao da|cu|day|adapter|chuot|ban phim|but|loa|dong ho|watch|buds|airpods"
    r"|man hinh|camera|the nho|tivi|tv|router|wifi|du phong|thay)\b"
)


def _device_kind(name: str, category_code: str, category_name: str, tracking: str) -> str:
    """"DM-DT" (điện thoại), "DM-MTB" (máy tính bảng) hoặc "" nếu không phải máy.

    Ưu tiên danh mục đã xếp; chưa xếp đúng danh mục thì đoán theo tên để hoá đơn cũ vẫn lọc được.
    """
    if category_code in ("DM-DT", "DM-MTB"):
        return category_code
    if tracking == "SERVICE" or category_code == "DM-DV":
        return ""
    group = fold_text(category_name)
    if not re.search(r"phu kien|linh kien", group):
        if "may tinh bang" in group:
            return "DM-MTB"
        if "dien thoai" in group:
            return "DM-DT"
    title = fold_text(name).strip()
    title = re.sub(r"^(may (?!tinh bang))", "", title)
    if _NOT_DEVICE.search(title):
        return ""
    if _TABLET_NAME.search(title):
        return "DM-MTB"
    return "DM-DT" if _PHONE_NAME.search(title) else ""


def _sold_devices(category_codes: List[str], date_from: str = "", date_to: str = "") -> List[Dict[str, Any]]:
    """Các dòng máy đã bán (bỏ hoá đơn đã huỷ), đọc từ toàn bộ hoá đơn đang lưu."""
    sql = """
        SELECT s.id AS invoice_id, si.quantity, si.item_name, si.item_type,
               p.tracking_type, cat.code AS category_code, cat.name AS category_name
        FROM sales_items si
        JOIN sales_invoices s ON s.id = si.sales_invoice_id
        LEFT JOIN products p ON p.id = si.product_id
        LEFT JOIN categories cat ON cat.id = p.category_id
        WHERE s.status = 'COMPLETED'
    """
    params: List[Any] = []
    if date_from:
        sql += " AND substr(s.invoice_date, 1, 10) >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND substr(s.invoice_date, 1, 10) <= ?"
        params.append(date_to)
    with get_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return [
        r for r in rows
        if r["item_type"] != "DESIGN_SERVICE"
        and _device_kind(r["item_name"], r["category_code"] or "", r["category_name"] or "", r["tracking_type"] or "")
        in category_codes
    ]


def count_sold_units(category_codes: List[str], date_from: str = "", date_to: str = "") -> float:
    """Số máy đã bán theo ngày hoá đơn, tính cả bán nợ."""
    return float(sum(r["quantity"] for r in _sold_devices(category_codes, date_from, date_to)))


def get_fund_balances() -> Dict[str, Any]:
    with get_connection() as conn:
        cash_in = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM cashbook_transactions WHERE channel = 'CASH' AND tx_type = 'INCOME'").fetchone()[0]
        cash_out = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM cashbook_transactions WHERE channel = 'CASH' AND tx_type = 'EXPENSE'").fetchone()[0]
        banks = [dict(r) for r in conn.execute("SELECT * FROM bank_accounts WHERE is_active = 1 ORDER BY is_default DESC, id ASC").fetchall()]
        bank_total = sum(float(b["current_balance"]) for b in banks)
        return {
            "cash_balance": float(cash_in) - float(cash_out),
            "bank_total_balance": bank_total,
            "total_liquid_funds": (float(cash_in) - float(cash_out)) + bank_total,
            "banks": banks,
        }


def get_business_report(date_from: str, date_to: str) -> Dict[str, Any]:
    """Báo cáo Kết quả Kinh doanh chi tiết (Doanh thu hàng + Tiền thiết kế - Giá vốn - Chi phí = Lãi ròng)."""
    with get_connection() as conn:
        sales_agg = conn.execute(
            """
            SELECT
                COUNT(*) AS invoice_count,
                COALESCE(SUM(goods_subtotal), 0) AS goods_revenue,
                COALESCE(SUM(design_service_total), 0) AS design_service_revenue,
                COALESCE(SUM(discount_amount), 0) AS total_discount,
                COALESCE(SUM(final_total), 0) AS net_revenue,
                COALESCE(SUM(total_cost_amount), 0) AS cogs,
                COALESCE(SUM(gross_profit), 0) AS gross_profit
            FROM sales_invoices
            WHERE status = 'COMPLETED'
              AND substr(invoice_date, 1, 10) >= ?
              AND substr(invoice_date, 1, 10) <= ?
            """,
            (date_from, date_to),
        ).fetchone()

        repair_extra = conn.execute(
            """
            SELECT
                COALESCE(SUM(total_charge), 0) AS repair_rev,
                COALESCE(SUM(parts_cost_total), 0) AS repair_cost
            FROM repair_tickets
            WHERE status = 'DELIVERED'
              AND sales_invoice_id IS NULL
              AND substr(received_date, 1, 10) >= ?
              AND substr(received_date, 1, 10) <= ?
            """,
            (date_from, date_to),
        ).fetchone()

        op_exp = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0)
            FROM cashbook_transactions
            WHERE tx_type = 'EXPENSE'
              AND category = 'OPERATING_EXPENSE'
              AND substr(tx_date, 1, 10) >= ?
              AND substr(tx_date, 1, 10) <= ?
            """,
            (date_from, date_to),
        ).fetchone()[0]

        other_inc = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0)
            FROM cashbook_transactions
            WHERE tx_type = 'INCOME'
              AND category = 'OTHER_INCOME'
              AND substr(tx_date, 1, 10) >= ?
              AND substr(tx_date, 1, 10) <= ?
            """,
            (date_from, date_to),
        ).fetchone()[0]

        inv_val = conn.execute(
            "SELECT COALESCE(SUM(stock_qty * cost_price), 0) FROM products WHERE is_active = 1 AND tracking_type != 'SERVICE'"
        ).fetchone()[0]

        cust_debt = conn.execute("SELECT COALESCE(SUM(debt_balance), 0) FROM customers").fetchone()[0]
        sup_debt = conn.execute("SELECT COALESCE(SUM(debt_balance), 0) FROM suppliers").fetchone()[0]

        goods_rev = float(sales_agg["goods_revenue"])
        design_rev = float(sales_agg["design_service_revenue"]) + float(repair_extra["repair_rev"])
        net_rev = float(sales_agg["net_revenue"]) + float(repair_extra["repair_rev"])
        cogs = float(sales_agg["cogs"]) + float(repair_extra["repair_cost"])
        gross_profit = net_rev - cogs
        net_profit = gross_profit + float(other_inc) - float(op_exp)

        return {
            "invoice_count": int(sales_agg["invoice_count"]),
            "goods_revenue": goods_rev,
            "design_service_revenue": design_rev,
            "total_discount": float(sales_agg["total_discount"]),
            "net_revenue": net_rev,
            "cogs": cogs,
            "gross_profit": gross_profit,
            "other_income": float(other_inc),
            "operating_expense": float(op_exp),
            "net_profit": net_profit,
            "inventory_value": float(inv_val),
            "customer_receivable": float(cust_debt),
            "supplier_payable": float(sup_debt),
        }


def get_dashboard_overview() -> Dict[str, Any]:
    today = datetime.now().strftime("%Y-%m-%d")
    month_start = datetime.now().strftime("%Y-%m-01")
    today_rep = get_business_report(today, today)
    month_rep = get_business_report(month_start, today)
    funds = get_fund_balances()

    with get_connection() as conn:
        low_stock = [
            dict(r)
            for r in conn.execute(
                """
                SELECT sku, name, stock_qty, min_stock_qty, unit
                FROM products
                WHERE is_active = 1 AND tracking_type != 'SERVICE' AND min_stock_qty > 0 AND stock_qty <= min_stock_qty
                ORDER BY stock_qty ASC LIMIT 12
                """
            ).fetchall()
        ]
        active_projects = [
            dict(r)
            for r in conn.execute(
                """
                SELECT project_code, project_name, customer_name, total_quote_price, expected_profit, status, due_date
                FROM projects
                WHERE status IN ('DRAFT', 'QUOTED', 'IN_PROGRESS')
                ORDER BY id DESC LIMIT 10
                """
            ).fetchall()
        ]
        pending_repairs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT ticket_code, customer_name, device_model, status, promised_date, total_charge
                FROM repair_tickets
                WHERE status IN ('RECEIVED', 'REPAIRING', 'DONE')
                ORDER BY id DESC LIMIT 10
                """
            ).fetchall()
        ]

        # Dữ liệu 7 ngày gần nhất vẽ biểu đồ trực quan
        daily_series: List[Dict[str, Any]] = []
        for offset in range(6, -1, -1):
            d_str = (datetime.now() - timedelta(days=offset)).strftime("%Y-%m-%d")
            row_d = conn.execute(
                """
                SELECT
                    COALESCE(SUM(final_total), 0) AS rev,
                    COALESCE(SUM(total_cost_amount), 0) AS cost,
                    COALESCE(SUM(gross_profit), 0) AS prof
                FROM sales_invoices
                WHERE status = 'COMPLETED' AND substr(invoice_date, 1, 10) = ?
                """,
                (d_str,),
            ).fetchone()
            daily_series.append(
                {
                    "date": d_str[5:],
                    "revenue": float(row_d["rev"]),
                    "cost": float(row_d["cost"]),
                    "profit": float(row_d["prof"]),
                }
            )

    return {
        "today": today_rep,
        "month": month_rep,
        "funds": funds,
        "low_stock": low_stock,
        "active_projects": active_projects,
        "pending_repairs": pending_repairs,
        "daily_series": daily_series,
    }


def _reopen_payment(conn: Any, tx: Any) -> None:
    """Phiếu tự sinh bị xoá thì khoản tiền đó trở lại thành chưa trả / chưa thu ở chứng từ gốc."""
    kind, ref, amount = tx["reference_type"], tx["reference_id"], float(tx["amount"])
    paid_column = "paid_bank" if tx["channel"] == "BANK" else "paid_cash"
    if kind in ("PURCHASE_INVOICE", "SALES_INVOICE"):
        table, partners, partner_key = (
            ("purchase_invoices", "suppliers", "supplier_id")
            if kind == "PURCHASE_INVOICE"
            else ("sales_invoices", "customers", "customer_id")
        )
        invoice = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (ref,)).fetchone()
        if not invoice or invoice["status"] == "CANCELLED":
            return
        conn.execute(
            f"UPDATE {table} SET {paid_column} = MAX(0, {paid_column} - ?), paid_total = MAX(0, paid_total - ?), "
            "debt_amount = debt_amount + ? WHERE id = ?",
            (amount, amount, amount, ref),
        )
        conn.execute(f"UPDATE {partners} SET debt_balance = debt_balance + ? WHERE id = ?", (amount, invoice[partner_key]))
    elif kind in ("SUPPLIER", "CUSTOMER"):
        partners = "suppliers" if kind == "SUPPLIER" else "customers"
        conn.execute(f"UPDATE {partners} SET debt_balance = debt_balance + ? WHERE id = ?", (amount, ref))
    elif kind == "REPAIR_TICKET":
        conn.execute("UPDATE repair_tickets SET paid_amount = MAX(0, paid_amount - ?) WHERE id = ?", (amount, ref))
    elif kind == "PROJECT":
        project = conn.execute("SELECT * FROM projects WHERE id = ?", (ref,)).fetchone()
        if not project:
            return
        conn.execute("UPDATE projects SET deposit_received = MAX(0, deposit_received - ?) WHERE id = ?", (amount, ref))
        invoice_id = project["converted_invoice_id"]
        if not invoice_id:
            conn.execute("UPDATE projects SET remaining_amount = remaining_amount + ? WHERE id = ?", (amount, ref))
            return
        # Đã xuất hoá đơn: tiền cọc từng được trừ vào hoá đơn nên giờ khách còn nợ lại
        invoice = conn.execute("SELECT * FROM sales_invoices WHERE id = ?", (invoice_id,)).fetchone()
        if invoice and invoice["status"] != "CANCELLED":
            conn.execute(
                "UPDATE sales_invoices SET deposit_deduct = MAX(0, deposit_deduct - ?), debt_amount = debt_amount + ? WHERE id = ?",
                (amount, amount, invoice_id),
            )
            conn.execute("UPDATE customers SET debt_balance = debt_balance + ? WHERE id = ?", (amount, invoice["customer_id"]))


def delete_cashbook_voucher(tx_id: int) -> None:
    """Xoá hẳn phiếu thu/chi, tính lại số dư quỹ và công nợ liên quan."""
    with transaction() as conn:
        tx = conn.execute("SELECT * FROM cashbook_transactions WHERE id = ?", (tx_id,)).fetchone()
        if not tx:
            raise ValueError("Không tìm thấy phiếu.")
        if tx["channel"] == "BANK" and tx["bank_account_id"]:
            delta = -tx["amount"] if tx["tx_type"] == "INCOME" else tx["amount"]
            conn.execute("UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?", (delta, tx["bank_account_id"]))
        _reopen_payment(conn, tx)
        conn.execute("DELETE FROM cashbook_transactions WHERE id = ?", (tx_id,))

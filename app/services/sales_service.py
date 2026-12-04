"""Dịch vụ Bán hàng POS, Quản lý Hoá đơn Xuất (Hàng hoá + Tiền thiết kế), Hoàn kho & Tra cứu Bảo hành."""

from __future__ import annotations

import calendar
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from app.utils.text_format import clean_phone
from app.database.connection import get_connection, transaction
from app.services.product_service import sync_product_imei_stock
from app.utils.vietqr import strip_accents_ascii


def _next_sales_code(conn: Any) -> str:
    today_tag = datetime.now().strftime("%Y%m%d")
    cnt = conn.execute("SELECT COUNT(*) FROM sales_invoices WHERE invoice_code LIKE ?", (f"HDX-{today_tag}-%",)).fetchone()[0] + 1
    while True:
        code = f"HDX-{today_tag}-{cnt:03d}"
        if not conn.execute("SELECT 1 FROM sales_invoices WHERE invoice_code = ?", (code,)).fetchone():
            return code
        cnt += 1


def _calc_warranty_expire(base_date_str: str, months: int) -> str:
    if months <= 0:
        return ""
    try:
        dt = datetime.strptime(base_date_str[:10], "%Y-%m-%d")
    except Exception:
        dt = datetime.now()
    extra_years, month0 = divmod(dt.month - 1 + months, 12)
    year, month = dt.year + extra_years, month0 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).strftime("%Y-%m-%d")


def _insert_customer(conn: Any, name: str, phone: str, address: str) -> int:
    cnt = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] + 1
    code = f"KH{cnt:04d}"
    while conn.execute("SELECT 1 FROM customers WHERE code = ?", (code,)).fetchone():
        cnt += 1
        code = f"KH{cnt:04d}"
    cur = conn.execute(
        "INSERT INTO customers (code, full_name, phone, address, customer_group) VALUES (?, ?, ?, ?, 'RETAIL')",
        (code, name, phone, address),
    )
    return int(cur.lastrowid)


def create_sales_invoice(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Lập Hoá đơn Xuất bán lẻ / bán sỉ / xuất từ Dự án thiết kế:
    - Trừ kho số lượng hoặc chuyển trạng thái IMEI -> SOLD
    - Tách bạch Tiền hàng hoá vs Tiền thiết kế/lắp đặt vs Tổng Giá vốn đầu vào -> Tính Lãi gộp
    - Gắn tài khoản ngân hàng & mã nội dung VietQR
    - Tự động ghi Sổ quỹ Tiền mặt / Ngân hàng và Công nợ phải thu khách hàng
    """
    items = payload.get("items") or []
    if not items:
        raise ValueError("Hoá đơn xuất phải có ít nhất 1 sản phẩm hoặc dịch vụ thiết kế.")

    invoice_type = (payload.get("invoice_type") or "RETAIL").strip()
    customer_id = payload.get("customer_id")
    invoice_date = (payload.get("invoice_date") or datetime.now().strftime("%Y-%m-%d %H:%M")).strip()

    discount_pct = max(0.0, float(payload.get("discount_pct", 0) or 0))
    discount_amount = max(0.0, float(payload.get("discount_amount", 0) or 0))
    tax_pct = max(0.0, float(payload.get("tax_pct", 0) or 0))
    tradein_deduct = max(0.0, float(payload.get("tradein_deduct", 0) or 0))
    deposit_deduct = max(0.0, float(payload.get("deposit_deduct", 0) or 0))
    extra_design_fee = max(0.0, float(payload.get("extra_design_fee", 0) or 0))
    extra_design_note = (payload.get("extra_design_note") or "Phí thiết kế / Lắp đặt kỹ thuật").strip()

    all_items = list(items)
    if extra_design_fee > 0:
        all_items.append(
            {
                "item_type": "DESIGN_SERVICE",
                "product_id": None,
                "imei_id": None,
                "item_name": extra_design_note,
                "unit": "Gói",
                "quantity": 1,
                "unit_cost": float(payload.get("extra_design_cost", 0) or 0),
                "unit_price": extra_design_fee,
                "discount_line": 0,
                "warranty_months": 0,
            }
        )

    goods_subtotal = 0.0
    design_service_total = 0.0
    total_cost_amount = 0.0

    with transaction() as conn:
        inv_code = _next_sales_code(conn)
        cust_name = (payload.get("customer_name") or "").strip()
        cust_phone = clean_phone(payload.get("customer_phone"))
        cust_addr = (payload.get("customer_address") or "").strip()

        if customer_id:
            crow = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if crow:
                cust_name = cust_name or crow["full_name"]
                cust_phone = cust_phone or crow["phone"]
                cust_addr = cust_addr or crow["address"]
        elif cust_name and cust_phone:
            # Tự động tìm hoặc tạo khách hàng mới theo SĐT để lưu lịch sử bảo hành!
            found_c = conn.execute("SELECT id, address FROM customers WHERE REPLACE(REPLACE(phone, ' ', ''), '.', '') = ?", (cust_phone,)).fetchone()
            if found_c:
                customer_id = int(found_c["id"])
                cust_addr = cust_addr or found_c["address"]
            else:
                customer_id = _insert_customer(conn, cust_name, cust_phone, cust_addr)

        cust_name = cust_name or "Khách lẻ"

        prepared_rows: List[Dict[str, Any]] = []
        used_qty: Dict[int, float] = {}
        used_imeis: set = set()
        for it in all_items:
            prod_id = it.get("product_id")
            imei_id = it.get("imei_id")
            qty = float(it.get("quantity", 1) or 1)
            unit_price = float(it.get("unit_price", 0) or 0)
            disc_line = float(it.get("discount_line", 0) or 0)
            w_months = int(it.get("warranty_months", 0) or 0)
            item_type = (it.get("item_type") or "PRODUCT").strip()
            imei_display = (it.get("imei_display") or "").strip()
            unit_name = (it.get("unit") or "Chiếc").strip()
            item_name = (it.get("item_name") or "").strip()
            unit_cost = float(it.get("unit_cost", 0) or 0)

            if qty <= 0:
                raise ValueError(f"Số lượng của '{item_name}' phải lớn hơn 0.")

            if prod_id:
                prod = conn.execute("SELECT * FROM products WHERE id = ?", (prod_id,)).fetchone()
                if not prod:
                    raise ValueError(f"Sản phẩm ID={prod_id} không tồn tại.")
                item_name = item_name or prod["name"]
                unit_name = unit_name or prod["unit"]
                if prod["tracking_type"] == "SERVICE":
                    item_type = "DESIGN_SERVICE"
                    unit_cost = unit_cost or float(prod["cost_price"])
                elif prod["tracking_type"] == "IMEI":
                    if not imei_id and imei_display:
                        im_lookup = conn.execute(
                            "SELECT * FROM product_imeis WHERE imei_1 = ? AND product_id = ?",
                            (imei_display, prod_id),
                        ).fetchone()
                        if im_lookup:
                            imei_id = int(im_lookup["id"])
                    if not imei_id:
                        raise ValueError(f"Sản phẩm '{prod['name']}' yêu cầu chọn mã IMEI cụ thể khi xuất bán.")
                    im_row = conn.execute("SELECT * FROM product_imeis WHERE id = ?", (imei_id,)).fetchone()
                    if not im_row or im_row["status"] not in ("IN_STOCK", "RESERVED_PROJECT"):
                        raise ValueError(f"IMEI '{im_row['imei_1'] if im_row else imei_id}' không còn khả dụng trong kho.")
                    if int(imei_id) in used_imeis:
                        raise ValueError(f"IMEI '{im_row['imei_1']}' đang bị thêm 2 lần trong hoá đơn.")
                    used_imeis.add(int(imei_id))
                    qty = 1.0
                    unit_cost = float(im_row["cost_price"])
                    imei_display = im_row["imei_1"]
                    w_months = w_months if "warranty_months" in it else int(im_row["warranty_months"] or prod["warranty_months"] or 6)
                else:
                    avail = float(prod["stock_qty"])
                    used_qty[prod_id] = used_qty.get(prod_id, 0.0) + qty
                    if avail < used_qty[prod_id]:
                        raise ValueError(f"Sản phẩm '{prod['name']}' không đủ tồn kho (Tồn: {avail:g}, Xuất: {used_qty[prod_id]:g}).")
                    unit_cost = float(prod["cost_price"]) if unit_cost == 0 else unit_cost
                    w_months = w_months if "warranty_months" in it else int(prod["warranty_months"] or 0)

            line_total = max(0.0, qty * unit_price - disc_line)
            line_cost_total = qty * unit_cost
            line_profit = line_total - line_cost_total

            if item_type == "DESIGN_SERVICE":
                design_service_total += line_total
            else:
                goods_subtotal += line_total
            total_cost_amount += line_cost_total

            prepared_rows.append(
                {
                    "item_type": item_type,
                    "product_id": prod_id,
                    "imei_id": imei_id,
                    "imei_display": imei_display,
                    "item_name": item_name,
                    "unit": unit_name,
                    "quantity": qty,
                    "unit_cost": unit_cost,
                    "unit_price": unit_price,
                    "discount_line": disc_line,
                    "line_total": line_total,
                    "line_profit": line_profit,
                    "warranty_months": w_months,
                    "warranty_expire_date": _calc_warranty_expire(invoice_date, w_months),
                }
            )

        raw_sum = goods_subtotal + design_service_total
        if discount_pct > 0 and discount_amount == 0:
            discount_amount = round(raw_sum * discount_pct / 100.0)
        after_disc = max(0.0, raw_sum - discount_amount)
        tax_amount = round(after_disc * tax_pct / 100.0)
        final_total = after_disc + tax_amount
        amount_to_collect = max(0.0, final_total - tradein_deduct - deposit_deduct)

        paid_cash = max(0.0, float(payload.get("paid_cash", 0) or 0))
        paid_bank = max(0.0, float(payload.get("paid_bank", 0) or 0))
        raw_paid = paid_cash + paid_bank
        change_cash = max(0.0, raw_paid - amount_to_collect)
        effective_paid = min(amount_to_collect, raw_paid)
        debt_amount = max(0.0, amount_to_collect - effective_paid)
        gross_profit = final_total - total_cost_amount

        if debt_amount > 0.5 and not customer_id:
            if cust_name == "Khách lẻ":
                raise ValueError("Bán ghi nợ: vui lòng nhập Tên khách (và SĐT) để theo dõi công nợ.")
            customer_id = _insert_customer(conn, cust_name, cust_phone, cust_addr)

        bank_account_id = payload.get("bank_account_id")
        if not bank_account_id:
            def_b = conn.execute("SELECT id FROM bank_accounts WHERE is_active = 1 ORDER BY is_default DESC, id ASC LIMIT 1").fetchone()
            if def_b:
                bank_account_id = int(def_b["id"])

        payment_method = payload.get("payment_method") or (
            "DEBT" if effective_paid == 0 and debt_amount > 0 else (
                "BANK_QR" if paid_bank > 0 and paid_cash == 0 else (
                    "MIXED" if paid_bank > 0 and paid_cash > 0 else "CASH"
                )
            )
        )
        qr_note = strip_accents_ascii(f"TLM {inv_code} {cust_phone}".strip(), 45)

        cur = conn.execute(
            """
            INSERT INTO sales_invoices (
                invoice_code, invoice_type, customer_id, customer_name, customer_phone, customer_address,
                project_id, repair_ticket_id, goods_subtotal, design_service_total, total_cost_amount,
                discount_pct, discount_amount, tax_pct, tax_amount, tradein_deduct, deposit_deduct,
                final_total, amount_to_collect, paid_cash, paid_bank, paid_total, change_cash, debt_amount,
                gross_profit, payment_method, bank_account_id, qr_transfer_note, status, notes, invoice_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'COMPLETED', ?, ?)
            """,
            (
                inv_code,
                invoice_type,
                customer_id,
                cust_name,
                cust_phone,
                cust_addr,
                payload.get("project_id"),
                payload.get("repair_ticket_id"),
                goods_subtotal,
                design_service_total,
                total_cost_amount,
                discount_pct,
                discount_amount,
                tax_pct,
                tax_amount,
                tradein_deduct,
                deposit_deduct,
                final_total,
                amount_to_collect,
                max(0.0, paid_cash - change_cash),
                paid_bank,
                effective_paid,
                change_cash,
                debt_amount,
                gross_profit,
                payment_method,
                bank_account_id,
                qr_note,
                (payload.get("notes") or "").strip(),
                invoice_date,
            ),
        )
        sales_id = int(cur.lastrowid)

        for pr in prepared_rows:
            conn.execute(
                """
                INSERT INTO sales_items (
                    sales_invoice_id, item_type, product_id, imei_id, imei_display, item_name,
                    unit, quantity, unit_cost, unit_price, discount_line, line_total, line_profit,
                    warranty_months, warranty_expire_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sales_id,
                    pr["item_type"],
                    pr["product_id"],
                    pr["imei_id"],
                    pr["imei_display"],
                    pr["item_name"],
                    pr["unit"],
                    pr["quantity"],
                    pr["unit_cost"],
                    pr["unit_price"],
                    pr["discount_line"],
                    pr["line_total"],
                    pr["line_profit"],
                    pr["warranty_months"],
                    pr["warranty_expire_date"],
                ),
            )

            if pr["product_id"]:
                p_row = conn.execute("SELECT tracking_type, stock_qty FROM products WHERE id = ?", (pr["product_id"],)).fetchone()
                if p_row and p_row["tracking_type"] == "IMEI" and pr["imei_id"]:
                    before_q = float(p_row["stock_qty"])
                    conn.execute(
                        "UPDATE product_imeis SET status = 'SOLD', sales_invoice_id = ?, sold_at = ? WHERE id = ?",
                        (sales_id, invoice_date, pr["imei_id"]),
                    )
                    after_q = sync_product_imei_stock(conn, int(pr["product_id"]))
                    conn.execute(
                        """
                        INSERT INTO stock_movements (product_id, movement_type, qty_before, qty_change, qty_after, unit_cost, reference_code, note)
                        VALUES (?, 'SALES_OUT', ?, -1, ?, ?, ?, ?)
                        """,
                        (pr["product_id"], before_q, after_q, pr["unit_cost"], inv_code, f"Xuất IMEI {pr['imei_display']}"),
                    )
                elif p_row and p_row["tracking_type"] == "QUANTITY":
                    before_q = float(p_row["stock_qty"])
                    after_q = before_q - pr["quantity"]
                    conn.execute(
                        "UPDATE products SET stock_qty = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        (after_q, pr["product_id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO stock_movements (product_id, movement_type, qty_before, qty_change, qty_after, unit_cost, reference_code, note)
                        VALUES (?, 'SALES_OUT', ?, ?, ?, ?, ?, ?)
                        """,
                        (pr["product_id"], before_q, -pr["quantity"], after_q, pr["unit_cost"], inv_code, f"Xuất bán cho {cust_name}"),
                    )

        if customer_id:
            conn.execute(
                """
                UPDATE customers
                SET total_spent = total_spent + ?,
                    debt_balance = debt_balance + ?
                WHERE id = ?
                """,
                (final_total, debt_amount, customer_id),
            )

        net_cash = max(0.0, paid_cash - change_cash)
        if net_cash > 0:
            conn.execute(
                """
                INSERT INTO cashbook_transactions (
                    tx_code, tx_type, category, channel, amount,
                    reference_type, reference_id, reference_code, counterparty_name, description, tx_date
                ) VALUES (?, 'INCOME', 'SALES', 'CASH', ?, 'SALES_INVOICE', ?, ?, ?, ?, ?)
                """,
                (f"PT-{inv_code}-TM", net_cash, sales_id, inv_code, cust_name, f"Thu tiền mặt HĐ {inv_code}", invoice_date),
            )
        if paid_bank > 0:
            conn.execute(
                """
                INSERT INTO cashbook_transactions (
                    tx_code, tx_type, category, channel, bank_account_id, amount,
                    reference_type, reference_id, reference_code, counterparty_name, description, tx_date
                ) VALUES (?, 'INCOME', 'SALES', 'BANK', ?, ?, 'SALES_INVOICE', ?, ?, ?, ?, ?)
                """,
                (f"PT-{inv_code}-CK", bank_account_id, paid_bank, sales_id, inv_code, cust_name, f"Nhận chuyển khoản HĐ {inv_code}", invoice_date),
            )
            if bank_account_id:
                conn.execute("UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?", (paid_bank, bank_account_id))

    return get_sales_invoice_detail(sales_id)


def list_sales_invoices(search: str = "", date_from: str = "", date_to: str = "", include_cancelled: bool = True) -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if not include_cancelled:
        conds.append("s.status = 'COMPLETED'")
    if search.strip():
        kw = f"%{search.strip()}%"
        conds.append(
            """(
                s.invoice_code LIKE ? OR s.customer_name LIKE ? OR s.customer_phone LIKE ?
                OR EXISTS (SELECT 1 FROM sales_items si WHERE si.sales_invoice_id = s.id AND (si.imei_display LIKE ? OR si.item_name LIKE ?))
            )"""
        )
        params.extend([kw, kw, kw, kw, kw])
    if date_from:
        conds.append("substr(s.invoice_date, 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        conds.append("substr(s.invoice_date, 1, 10) <= ?")
        params.append(date_to)

    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"""
        SELECT s.*, b.bank_code, b.account_number
        FROM sales_invoices s
        LEFT JOIN bank_accounts b ON b.id = s.bank_account_id
        {where_sql}
        ORDER BY s.id DESC
    """
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_sales_invoice_detail(invoice_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        inv = conn.execute("SELECT * FROM sales_invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not inv:
            raise ValueError("Không tìm thấy hoá đơn xuất.")
        items = [dict(r) for r in conn.execute("SELECT * FROM sales_items WHERE sales_invoice_id = ? ORDER BY id ASC", (invoice_id,)).fetchall()]
        bank = None
        if inv["bank_account_id"]:
            b_row = conn.execute("SELECT * FROM bank_accounts WHERE id = ?", (inv["bank_account_id"],)).fetchone()
            if b_row:
                bank = dict(b_row)
        data = dict(inv)
        data["items"] = items
        data["bank_account"] = bank
        return data


def cancel_sales_invoice(invoice_id: int, reason: str = "Huỷ đơn & hoàn kho") -> None:
    """Huỷ Hoá đơn Xuất, hoàn trả lại tồn kho + khôi phục IMEI về IN_STOCK và hoàn tác Sổ quỹ/Công nợ."""
    with transaction() as conn:
        inv = conn.execute("SELECT * FROM sales_invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not inv:
            raise ValueError("Hoá đơn không tồn tại.")
        if inv["status"] == "CANCELLED":
            raise ValueError("Hoá đơn này đã được huỷ trước đó.")

        items = conn.execute("SELECT * FROM sales_items WHERE sales_invoice_id = ?", (invoice_id,)).fetchall()
        for it in items:
            pid = it["product_id"]
            if not pid:
                continue
            p_row = conn.execute("SELECT tracking_type, stock_qty FROM products WHERE id = ?", (pid,)).fetchone()
            if not p_row:
                continue
            if p_row["tracking_type"] == "IMEI" and it["imei_id"]:
                conn.execute(
                    "UPDATE product_imeis SET status = 'IN_STOCK', sales_invoice_id = NULL, sold_at = '' WHERE id = ?",
                    (it["imei_id"],),
                )
                sync_product_imei_stock(conn, int(pid))
            elif p_row["tracking_type"] == "QUANTITY":
                before_q = float(p_row["stock_qty"])
                after_q = before_q + float(it["quantity"])
                conn.execute("UPDATE products SET stock_qty = ? WHERE id = ?", (after_q, pid))
                conn.execute(
                    """
                    INSERT INTO stock_movements (product_id, movement_type, qty_before, qty_change, qty_after, unit_cost, reference_code, note)
                    VALUES (?, 'SALES_RETURN', ?, ?, ?, ?, ?, ?)
                    """,
                    (pid, before_q, float(it["quantity"]), after_q, float(it["unit_cost"]), inv["invoice_code"], reason),
                )

        if inv["customer_id"]:
            conn.execute(
                """
                UPDATE customers
                SET total_spent = MAX(0, total_spent - ?),
                    debt_balance = MAX(0, debt_balance - ?)
                WHERE id = ?
                """,
                (float(inv["final_total"]), float(inv["debt_amount"]), inv["customer_id"]),
            )

        if float(inv["paid_bank"]) > 0 and inv["bank_account_id"]:
            conn.execute(
                "UPDATE bank_accounts SET current_balance = current_balance - ? WHERE id = ?",
                (float(inv["paid_bank"]), inv["bank_account_id"]),
            )
        conn.execute(
            "UPDATE projects SET status = 'IN_PROGRESS', converted_invoice_id = NULL WHERE converted_invoice_id = ?",
            (invoice_id,),
        )
        conn.execute("DELETE FROM cashbook_transactions WHERE reference_type = 'SALES_INVOICE' AND reference_id = ?", (invoice_id,))
        conn.execute("UPDATE sales_invoices SET status = 'CANCELLED', notes = notes || ' | [ĐÃ HUỶ: ' || ? || ']' WHERE id = ?", (reason, invoice_id))


def lookup_warranty_records(keyword: str = "") -> List[Dict[str, Any]]:
    """Danh sách bảo hành: máy bán ra có bảo hành và thiết bị thêm tay.

    Để trống thì liệt kê mọi máy có bảo hành; có từ khoá thì tìm theo tên hàng, IMEI, khách, SĐT, mã hoá đơn.
    """
    word = keyword.strip()
    kw = f"%{word}%"
    # SĐT lưu dạng số liền nên cho phép gõ kèm dấu chấm / khoảng trắng
    phone_kw = f"%{clean_phone(word)}%"
    sold = """
        SELECT si.item_name, si.imei_display, si.warranty_months, si.warranty_expire_date, si.line_total,
               s.id AS invoice_id, s.invoice_code, s.invoice_date, s.customer_name, s.customer_phone,
               si.id AS sales_item_id, NULL AS device_id
        FROM sales_items si
        JOIN sales_invoices s ON s.id = si.sales_invoice_id
        WHERE s.status = 'COMPLETED' AND {cond}
    """
    manual = """
        SELECT item_name, imei_serial, warranty_months, expire_date, 0,
               NULL, 'Thêm tay', start_date, customer_name, customer_phone,
               NULL, id
        FROM warranty_devices
        WHERE {cond}
    """
    if word:
        sold_cond = (
            "(si.item_name LIKE ? OR si.imei_display LIKE ? OR s.customer_phone LIKE ? "
            "OR s.customer_name LIKE ? OR s.invoice_code LIKE ?)"
        )
        manual_cond = "(item_name LIKE ? OR imei_serial LIKE ? OR customer_phone LIKE ? OR customer_name LIKE ?)"
        params = [kw, kw, phone_kw, kw, kw, kw, kw, phone_kw, kw]
    else:
        sold_cond, manual_cond, params = "si.warranty_months > 0", "1 = 1", []
    sql = (
        f"{sold.format(cond=sold_cond)} UNION ALL {manual.format(cond=manual_cond)} "
        "ORDER BY invoice_date DESC LIMIT 500"
    )
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def add_warranty_device(data: Dict[str, Any]) -> int:
    """Gán bảo hành cho một thiết bị không đi qua hoá đơn bán."""
    item_name = (data.get("item_name") or "").strip()
    if not item_name:
        raise ValueError("Vui lòng nhập tên thiết bị.")
    months = int(data.get("warranty_months", 0) or 0)
    if months <= 0:
        raise ValueError("Số tháng bảo hành phải lớn hơn 0.")
    start = (data.get("start_date") or datetime.now().strftime("%Y-%m-%d")).strip()
    try:
        datetime.strptime(start, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Ngày bắt đầu cần đúng dạng NĂM-THÁNG-NGÀY, ví dụ 2026-12-31.") from None
    with transaction() as conn:
        cur = conn.execute(
            """INSERT INTO warranty_devices
               (customer_name, customer_phone, item_name, imei_serial, start_date, warranty_months, expire_date, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                (data.get("customer_name") or "").strip(),
                clean_phone(data.get("customer_phone")),
                item_name,
                (data.get("imei_serial") or "").strip(),
                start,
                months,
                _calc_warranty_expire(start, months),
                (data.get("notes") or "").strip(),
            ),
        )
        return int(cur.lastrowid)


def remove_warranty_record(sales_item_id: Optional[int] = None, device_id: Optional[int] = None) -> None:
    """Gỡ khỏi danh sách bảo hành: xoá hẳn thiết bị thêm tay, hoặc bỏ bảo hành của dòng hàng đã bán."""
    with transaction() as conn:
        if device_id:
            conn.execute("DELETE FROM warranty_devices WHERE id = ?", (device_id,))
        elif sales_item_id:
            conn.execute(
                "UPDATE sales_items SET warranty_months = 0, warranty_expire_date = '' WHERE id = ?", (sales_item_id,)
            )

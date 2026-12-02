"""Dịch vụ Quản lý Hoá đơn Nhập kho từ Nhà cung cấp và Thu mua máy cũ từ khách lẻ."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.database.connection import get_connection, transaction
from app.services.product_service import sync_product_imei_stock


def _next_purchase_code(conn: Any) -> str:
    today_tag = datetime.now().strftime("%Y%m%d")
    cnt = conn.execute("SELECT COUNT(*) FROM purchase_invoices WHERE invoice_code LIKE ?", (f"HDN-{today_tag}-%",)).fetchone()[0] + 1
    while True:
        code = f"HDN-{today_tag}-{cnt:03d}"
        if not conn.execute("SELECT 1 FROM purchase_invoices WHERE invoice_code = ?", (code,)).fetchone():
            return code
        cnt += 1


def create_purchase_invoice(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Tạo Hoá đơn Nhập hàng (hoặc Thu mua máy cũ), cập nhật giá vốn đầu vào,
    tăng tồn kho / thêm IMEI, ghi công nợ NCC và ghi Sổ quỹ chi tiền.
    """
    items = payload.get("items") or []
    if not items:
        raise ValueError("Hoá đơn nhập phải có ít nhất 1 mặt hàng.")

    import_type = (payload.get("import_type") or "SUPPLIER").strip()
    supplier_id = payload.get("supplier_id")
    discount = max(0.0, float(payload.get("discount_amount", 0) or 0))
    shipping_fee = max(0.0, float(payload.get("shipping_fee", 0) or 0))
    paid_cash = max(0.0, float(payload.get("paid_cash", 0) or 0))
    paid_bank = max(0.0, float(payload.get("paid_bank", 0) or 0))
    bank_account_id = payload.get("bank_account_id")
    invoice_date = (payload.get("invoice_date") or datetime.now().strftime("%Y-%m-%d %H:%M")).strip()

    subtotal = 0.0
    total_units = 0.0
    for it in items:
        qty = float(it.get("quantity", 0) or 0)
        ucost = float(it.get("unit_cost", 0) or 0)
        if qty <= 0:
            raise ValueError(f"Số lượng của '{it.get('product_name', '')}' phải lớn hơn 0.")
        subtotal += qty * ucost
        total_units += qty

    total_amount = max(0.0, subtotal - discount + shipping_fee)
    paid_total = min(total_amount, paid_cash + paid_bank)
    debt_amount = max(0.0, total_amount - paid_total)
    ship_per_unit = (shipping_fee / total_units) if total_units > 0 else 0.0

    with transaction() as conn:
        inv_code = _next_purchase_code(conn)
        seller_name = (payload.get("seller_name") or "").strip()
        seller_phone = (payload.get("seller_phone") or "").strip()
        seller_cccd = (payload.get("seller_id_card") or "").strip()

        if supplier_id and not seller_name:
            sup_row = conn.execute("SELECT name, phone FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
            if sup_row:
                seller_name = sup_row["name"]
                seller_phone = seller_phone or sup_row["phone"]

        pay_method = payload.get("payment_method") or ("DEBT" if paid_total == 0 else ("BANK_QR" if paid_bank > 0 and paid_cash == 0 else ("MIXED" if paid_bank > 0 and paid_cash > 0 else "CASH")))

        cur = conn.execute(
            """
            INSERT INTO purchase_invoices (
                invoice_code, import_type, supplier_id, seller_name, seller_phone, seller_id_card,
                subtotal, discount_amount, shipping_fee, total_amount,
                paid_cash, paid_bank, paid_total, debt_amount, payment_method, bank_account_id,
                status, notes, invoice_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'COMPLETED', ?, ?)
            """,
            (
                inv_code,
                import_type,
                supplier_id,
                seller_name,
                seller_phone,
                seller_cccd,
                subtotal,
                discount,
                shipping_fee,
                total_amount,
                paid_cash,
                paid_bank,
                paid_total,
                debt_amount,
                pay_method,
                bank_account_id,
                (payload.get("notes") or "").strip(),
                invoice_date,
            ),
        )
        purchase_id = int(cur.lastrowid)

        for it in items:
            prod_id = int(it["product_id"])
            prod = conn.execute("SELECT * FROM products WHERE id = ?", (prod_id,)).fetchone()
            if not prod:
                raise ValueError(f"Không tìm thấy sản phẩm ID={prod_id}.")

            qty = float(it["quantity"])
            unit_cost = float(it["unit_cost"])
            effective_cost = unit_cost + ship_per_unit
            line_total = qty * unit_cost
            imeis_raw: List[str] = [str(x).strip() for x in (it.get("imeis") or []) if str(x).strip()]

            if prod["tracking_type"] == "IMEI":
                if len(imeis_raw) != int(qty):
                    raise ValueError(
                        f"Sản phẩm '{prod['name']}' quản lý theo IMEI: số lượng ({int(qty)}) phải khớp số mã IMEI nhập vào ({len(imeis_raw)})."
                    )
                for im_str in imeis_raw:
                    dup = conn.execute("SELECT 1 FROM product_imeis WHERE imei_1 = ?", (im_str,)).fetchone()
                    if dup:
                        raise ValueError(f"Mã IMEI '{im_str}' đã tồn tại trong hệ thống.")
                    conn.execute(
                        """
                        INSERT INTO product_imeis (
                            product_id, imei_1, color, storage, condition_grade, battery_health,
                            cost_price, sell_price_suggest, status, purchase_invoice_id, supplier_id,
                            tradein_seller_info, warranty_months, notes
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'IN_STOCK', ?, ?, ?, ?, ?)
                        """,
                        (
                            prod_id,
                            im_str,
                            (it.get("color") or "").strip(),
                            (it.get("storage") or "").strip(),
                            (it.get("condition_grade") or ("Máy cũ thu lại" if import_type == "TRADE_IN" else "Mới 100%")).strip(),
                            int(it.get("battery_health", 100) or 100),
                            effective_cost,
                            float(it.get("retail_price_update", prod["retail_price"]) or prod["retail_price"]),
                            purchase_id,
                            supplier_id,
                            f"{seller_name} - {seller_phone} - CCCD:{seller_cccd}" if import_type == "TRADE_IN" else "",
                            int(prod["warranty_months"] or 6),
                            (it.get("notes") or "").strip(),
                        ),
                    )
                old_qty = float(prod["stock_qty"])
                new_qty = sync_product_imei_stock(conn, prod_id)
                conn.execute(
                    "UPDATE products SET cost_price = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (effective_cost, prod_id),
                )
            else:
                old_qty = float(prod["stock_qty"])
                old_cost = float(prod["cost_price"])
                new_qty = old_qty + qty
                # Tính giá vốn bình quân gia quyền an toàn
                if old_qty > 0 and new_qty > 0:
                    avg_cost = ((old_qty * old_cost) + (qty * effective_cost)) / new_qty
                else:
                    avg_cost = effective_cost
                conn.execute(
                    "UPDATE products SET stock_qty = ?, cost_price = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_qty, round(avg_cost, 2), prod_id),
                )

            if float(it.get("retail_price_update", 0) or 0) > 0:
                conn.execute("UPDATE products SET retail_price = ? WHERE id = ?", (float(it["retail_price_update"]), prod_id))

            conn.execute(
                """
                INSERT INTO purchase_items (
                    purchase_invoice_id, product_id, product_sku, product_name, unit, tracking_type,
                    quantity, unit_cost, allocated_ship_unit, effective_unit_cost, line_total, imeis_json, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    purchase_id,
                    prod_id,
                    prod["sku"],
                    prod["name"],
                    prod["unit"],
                    prod["tracking_type"],
                    qty,
                    unit_cost,
                    ship_per_unit,
                    effective_cost,
                    line_total,
                    json.dumps(imeis_raw, ensure_ascii=False),
                    (it.get("notes") or "").strip(),
                ),
            )

            conn.execute(
                """
                INSERT INTO stock_movements (product_id, movement_type, qty_before, qty_change, qty_after, unit_cost, reference_code, note)
                VALUES (?, 'PURCHASE_IN', ?, ?, ?, ?, ?, ?)
                """,
                (prod_id, old_qty, qty, new_qty, effective_cost, inv_code, f"Nhập hàng {seller_name}"),
            )

        if supplier_id:
            conn.execute(
                """
                UPDATE suppliers
                SET total_purchased = total_purchased + ?,
                    debt_balance = debt_balance + ?
                WHERE id = ?
                """,
                (total_amount, debt_amount, supplier_id),
            )

        # Ghi nhận chi tiền mặt & ngân hàng vào Sổ quỹ
        if paid_cash > 0:
            conn.execute(
                """
                INSERT INTO cashbook_transactions (
                    tx_code, tx_type, category, channel, amount,
                    reference_type, reference_id, reference_code, counterparty_name, description, tx_date
                ) VALUES (?, 'EXPENSE', 'PURCHASE', 'CASH', ?, 'PURCHASE_INVOICE', ?, ?, ?, ?, ?)
                """,
                (f"PC-{inv_code}-TM", paid_cash, purchase_id, inv_code, seller_name, f"Chi tiền mặt nhập hàng {inv_code}", invoice_date),
            )
        if paid_bank > 0:
            conn.execute(
                """
                INSERT INTO cashbook_transactions (
                    tx_code, tx_type, category, channel, bank_account_id, amount,
                    reference_type, reference_id, reference_code, counterparty_name, description, tx_date
                ) VALUES (?, 'EXPENSE', 'PURCHASE', 'BANK', ?, ?, 'PURCHASE_INVOICE', ?, ?, ?, ?, ?)
                """,
                (f"PC-{inv_code}-CK", bank_account_id, paid_bank, purchase_id, inv_code, seller_name, f"Chuyển khoản nhập hàng {inv_code}", invoice_date),
            )
            if bank_account_id:
                conn.execute("UPDATE bank_accounts SET current_balance = current_balance - ? WHERE id = ?", (paid_bank, bank_account_id))

    return get_purchase_invoice_detail(purchase_id)


def list_purchase_invoices(search: str = "", date_from: str = "", date_to: str = "") -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if search.strip():
        kw = f"%{search.strip()}%"
        conds.append("(invoice_code LIKE ? OR seller_name LIKE ? OR seller_phone LIKE ?)")
        params.extend([kw, kw, kw])
    if date_from:
        conds.append("substr(invoice_date, 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        conds.append("substr(invoice_date, 1, 10) <= ?")
        params.append(date_to)

    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM purchase_invoices {where_sql} ORDER BY id DESC", params).fetchall()]


def get_purchase_invoice_detail(invoice_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        inv = conn.execute("SELECT * FROM purchase_invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not inv:
            raise ValueError("Không tìm thấy hoá đơn nhập.")
        items_raw = conn.execute("SELECT * FROM purchase_items WHERE purchase_invoice_id = ? ORDER BY id ASC", (invoice_id,)).fetchall()
        items: List[Dict[str, Any]] = []
        for r in items_raw:
            d = dict(r)
            try:
                im_list = json.loads(d.get("imeis_json") or "[]")
            except Exception:
                im_list = []
            d["imeis_list"] = im_list
            d["imeis_display"] = ", ".join(im_list)
            items.append(d)
        res = dict(inv)
        res["items"] = items
        return res

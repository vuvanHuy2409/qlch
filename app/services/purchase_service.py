"""Dịch vụ Quản lý Hoá đơn Nhập kho từ Nhà cung cấp và Thu mua máy cũ từ khách lẻ."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.database.connection import get_connection, transaction
from app.database.search import like_any
from app.services.product_service import sync_product_imei_stock
from app.utils.text_format import clean_phone, clean_spaces, format_name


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
    if paid_cash + paid_bank > total_amount + 0.5:
        raise ValueError("Tiền mặt + Chuyển khoản đang lớn hơn Tổng giá trị phiếu nhập. Vui lòng kiểm tra lại số tiền chi.")
    if paid_bank > 0 and not bank_account_id:
        raise ValueError("Có chi Chuyển khoản nhưng chưa chọn Tài khoản Ngân hàng.")
    paid_total = min(total_amount, paid_cash + paid_bank)
    debt_amount = max(0.0, total_amount - paid_total)
    ship_per_unit = (shipping_fee / total_units) if total_units > 0 else 0.0

    if import_type == "TRADE_IN":
        supplier_id = None
        if not clean_spaces(payload.get("seller_name")):
            raise ValueError("Thu mua máy cũ: vui lòng nhập Tên người bán.")
        if debt_amount > 0.5:
            raise ValueError("Thu mua máy cũ phải thanh toán đủ (hệ thống không theo dõi nợ khách bán máy).")
    elif debt_amount > 0.5 and not supplier_id:
        raise ValueError("Phiếu còn nợ: vui lòng chọn Nhà cung cấp để theo dõi công nợ.")

    with transaction() as conn:
        inv_code = _next_purchase_code(conn)
        seller_name = format_name(payload.get("seller_name"))
        seller_phone = clean_phone(payload.get("seller_phone"))
        seller_cccd = (payload.get("seller_id_card") or "").strip()

        # seller_name = người giao/bán; tên Nhà cung cấp lấy riêng từ bảng suppliers
        partner_name = seller_name
        if supplier_id:
            sup_row = conn.execute("SELECT name, contact_person, phone FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
            if not sup_row:
                raise ValueError("Nhà cung cấp không tồn tại.")
            partner_name = sup_row["name"]
            seller_name = seller_name or sup_row["contact_person"]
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
                            int(6 if prod["warranty_months"] is None else prod["warranty_months"]),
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
                (prod_id, old_qty, qty, new_qty, effective_cost, inv_code, f"Nhập hàng {partner_name}"),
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
                (f"PC-{inv_code}-TM", paid_cash, purchase_id, inv_code, partner_name, f"Chi tiền mặt nhập hàng {inv_code}", invoice_date),
            )
        if paid_bank > 0:
            conn.execute(
                """
                INSERT INTO cashbook_transactions (
                    tx_code, tx_type, category, channel, bank_account_id, amount,
                    reference_type, reference_id, reference_code, counterparty_name, description, tx_date
                ) VALUES (?, 'EXPENSE', 'PURCHASE', 'BANK', ?, ?, 'PURCHASE_INVOICE', ?, ?, ?, ?, ?)
                """,
                (f"PC-{inv_code}-CK", bank_account_id, paid_bank, purchase_id, inv_code, partner_name, f"Chuyển khoản nhập hàng {inv_code}", invoice_date),
            )
            if bank_account_id:
                conn.execute("UPDATE bank_accounts SET current_balance = current_balance - ? WHERE id = ?", (paid_bank, bank_account_id))

    return get_purchase_invoice_detail(purchase_id)


_SELECT_WITH_SUPPLIER = """
    SELECT p.*,
           COALESCE(s.name, '') AS supplier_name,
           COALESCE(s.phone, '') AS supplier_phone,
           COALESCE(s.address, '') AS supplier_address
    FROM purchase_invoices p
    LEFT JOIN suppliers s ON s.id = p.supplier_id
"""


def _clean_row(row: Any) -> Dict[str, Any]:
    """Phiếu lập từ bản cũ ghi tên NCC vào ô người giao: bỏ phần lặp khi hiển thị."""
    data = dict(row)
    if data["supplier_name"] and data["seller_name"].casefold() == data["supplier_name"].casefold():
        data["seller_name"] = ""
    return data


def list_purchase_invoices(search: str = "", date_from: str = "", date_to: str = "") -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if search.strip():
        cond, args = like_any(("p.invoice_code", "p.seller_name", "p.seller_phone", "s.name", "s.phone"), search)
        conds.append(cond)
        params.extend(args)
    if date_from:
        conds.append("substr(p.invoice_date, 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        conds.append("substr(p.invoice_date, 1, 10) <= ?")
        params.append(date_to)

    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    with get_connection() as conn:
        return [_clean_row(r) for r in conn.execute(f"{_SELECT_WITH_SUPPLIER} {where_sql} ORDER BY p.id DESC", params).fetchall()]


def get_purchase_invoice_detail(invoice_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        inv = conn.execute(f"{_SELECT_WITH_SUPPLIER} WHERE p.id = ?", (invoice_id,)).fetchone()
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
        res = _clean_row(inv)
        res["items"] = items
        return res


def cancel_purchase_invoice(invoice_id: int) -> None:
    """Huỷ phiếu nhập sai: trừ lại kho, xoá IMEI đã nhập, hoàn tác công nợ NCC và Sổ quỹ."""
    with transaction() as conn:
        inv = conn.execute("SELECT * FROM purchase_invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not inv:
            raise ValueError("Phiếu nhập không tồn tại.")
        if inv["status"] == "CANCELLED":
            raise ValueError("Phiếu nhập này đã được huỷ trước đó.")

        for it in conn.execute("SELECT * FROM purchase_items WHERE purchase_invoice_id = ?", (invoice_id,)).fetchall():
            pid = it["product_id"]
            if not pid:
                continue
            prod = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            qty = float(it["quantity"])
            before = float(prod["stock_qty"])
            if it["tracking_type"] == "IMEI":
                for imei in json.loads(it["imeis_json"] or "[]"):
                    row = conn.execute(
                        "SELECT status FROM product_imeis WHERE imei_1 = ? AND purchase_invoice_id = ?", (imei, invoice_id)
                    ).fetchone()
                    if not row or row["status"] != "IN_STOCK":
                        raise ValueError(f"Không thể huỷ: máy IMEI '{imei}' đã bán hoặc không còn trong kho.")
                    conn.execute("DELETE FROM product_imeis WHERE imei_1 = ? AND purchase_invoice_id = ?", (imei, invoice_id))
                after = sync_product_imei_stock(conn, int(pid))
            else:
                if before < qty:
                    raise ValueError(f"Không thể huỷ: '{prod['name']}' chỉ còn {before:g}, phiếu đã nhập {qty:g}.")
                after = before - qty
                cost = float(prod["cost_price"])
                if after > 0:
                    restored = (before * cost - qty * float(it["effective_unit_cost"])) / after
                    cost = round(restored, 2) if restored > 0 else cost
                conn.execute("UPDATE products SET stock_qty = ?, cost_price = ? WHERE id = ?", (after, cost, pid))
            conn.execute(
                """
                INSERT INTO stock_movements (product_id, movement_type, qty_before, qty_change, qty_after, unit_cost, reference_code, note)
                VALUES (?, 'PURCHASE_CANCEL', ?, ?, ?, ?, ?, 'Huỷ phiếu nhập')
                """,
                (pid, before, -qty, after, float(it["effective_unit_cost"]), inv["invoice_code"]),
            )

        if inv["supplier_id"]:
            conn.execute(
                """
                UPDATE suppliers
                SET total_purchased = MAX(0, total_purchased - ?), debt_balance = MAX(0, debt_balance - ?)
                WHERE id = ?
                """,
                (float(inv["total_amount"]), float(inv["debt_amount"]), inv["supplier_id"]),
            )
        if float(inv["paid_bank"]) > 0 and inv["bank_account_id"]:
            conn.execute(
                "UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?",
                (float(inv["paid_bank"]), inv["bank_account_id"]),
            )
        conn.execute("DELETE FROM cashbook_transactions WHERE reference_type = 'PURCHASE_INVOICE' AND reference_id = ?", (invoice_id,))
        conn.execute("UPDATE purchase_invoices SET status = 'CANCELLED' WHERE id = ?", (invoice_id,))


def delete_purchase_invoice(invoice_id: int) -> None:
    """Xoá hẳn phiếu nhập kể cả khi hàng đã bán: gỡ phần còn trong kho, công nợ và Sổ quỹ của phiếu."""
    with transaction() as conn:
        inv = conn.execute("SELECT * FROM purchase_invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not inv:
            raise ValueError("Phiếu nhập không tồn tại.")

        if inv["status"] != "CANCELLED":  # phiếu đã huỷ thì kho và tiền đã hoàn tác rồi
            for it in conn.execute("SELECT * FROM purchase_items WHERE purchase_invoice_id = ?", (invoice_id,)).fetchall():
                prod = conn.execute("SELECT * FROM products WHERE id = ?", (it["product_id"],)).fetchone()
                if not prod:
                    continue
                if it["tracking_type"] == "IMEI":
                    # Máy đã bán giữ lại để tra bảo hành, chỉ gỡ máy còn trong kho
                    conn.execute(
                        "DELETE FROM product_imeis WHERE purchase_invoice_id = ? AND product_id = ? AND status = 'IN_STOCK'",
                        (invoice_id, prod["id"]),
                    )
                    sync_product_imei_stock(conn, int(prod["id"]))
                    continue
                before, qty = float(prod["stock_qty"]), float(it["quantity"])
                after = max(0.0, before - qty)
                cost = float(prod["cost_price"])
                if after > 0:
                    restored = (before * cost - qty * float(it["effective_unit_cost"])) / after
                    cost = round(restored, 2) if restored > 0 else cost
                conn.execute("UPDATE products SET stock_qty = ?, cost_price = ? WHERE id = ?", (after, cost, prod["id"]))

            conn.execute(
                "UPDATE suppliers SET total_purchased = MAX(0, total_purchased - ?), debt_balance = MAX(0, debt_balance - ?) "
                "WHERE id = ?",
                (float(inv["total_amount"]), float(inv["debt_amount"]), inv["supplier_id"]),
            )

        paid = "reference_type = 'PURCHASE_INVOICE' AND reference_id = ?"
        for tx in conn.execute(f"SELECT * FROM cashbook_transactions WHERE {paid}", (invoice_id,)).fetchall():
            if tx["channel"] == "BANK" and tx["bank_account_id"]:
                conn.execute(
                    "UPDATE bank_accounts SET current_balance = current_balance + ? WHERE id = ?",
                    (tx["amount"], tx["bank_account_id"]),
                )
        conn.execute(f"DELETE FROM cashbook_transactions WHERE {paid}", (invoice_id,))
        conn.execute("DELETE FROM stock_movements WHERE reference_code = ?", (inv["invoice_code"],))
        conn.execute("DELETE FROM purchase_invoices WHERE id = ?", (invoice_id,))

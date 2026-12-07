"""Dịch vụ Quản lý Danh mục, Sản phẩm, Linh kiện, Kho IMEI/Serial và Kiểm kê kho."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.database.connection import get_connection, transaction
from app.database.search import like_any


def list_categories() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM categories ORDER BY sort_order ASC, name ASC").fetchall()
        return [dict(r) for r in rows]


def save_category(name: str, code: str = "", description: str = "", cat_id: Optional[int] = None) -> int:
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Tên danh mục không được để trống.")
    clean_code = (code or "").strip().upper()
    if not clean_code:
        raise ValueError("Mã danh mục không được để trống (dùng để đánh mã SKU sản phẩm).")
    with transaction() as conn:
        dup = conn.execute("SELECT name FROM categories WHERE code = ? AND id != ?", (clean_code, cat_id or 0)).fetchone()
        if dup:
            raise ValueError(f"Mã danh mục '{clean_code}' đã dùng cho '{dup['name']}'.")
        if cat_id:
            conn.execute(
                "UPDATE categories SET code = ?, name = ?, description = ? WHERE id = ?",
                (clean_code, clean_name, description.strip(), cat_id),
            )
            return int(cat_id)
        cur = conn.execute(
            "INSERT INTO categories (code, name, description, sort_order) "
            "VALUES (?, ?, ?, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM categories))",
            (clean_code, clean_name, description.strip()),
        )
        return int(cur.lastrowid)


def sync_product_imei_stock(conn: sqlite3.Connection, product_id: int) -> float:
    """Đồng bộ số lượng tồn kho của sản phẩm quản lý theo IMEI bằng đúng số máy IN_STOCK."""
    p_row = conn.execute("SELECT tracking_type FROM products WHERE id = ?", (product_id,)).fetchone()
    if not p_row or p_row["tracking_type"] != "IMEI":
        return 0.0
    cnt = conn.execute(
        "SELECT COUNT(*) FROM product_imeis WHERE product_id = ? AND status = 'IN_STOCK'",
        (product_id,),
    ).fetchone()[0]
    conn.execute(
        "UPDATE products SET stock_qty = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (float(cnt), product_id),
    )
    return float(cnt)


def _generate_sku(conn: sqlite3.Connection, prefix: str = "SP") -> str:
    cnt = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] + 1
    while True:
        candidate = f"{prefix}{cnt:04d}"
        exists = conn.execute("SELECT 1 FROM products WHERE sku = ?", (candidate,)).fetchone()
        if not exists:
            return candidate
        cnt += 1


def _category_sku(conn: sqlite3.Connection, category_id: Optional[int]) -> str:
    """SKU theo dạng <mã danh mục>-<stt>, stt tăng từ 1 trong từng mã. Chưa chọn danh mục thì dùng SPxxxx."""
    row = conn.execute("SELECT code FROM categories WHERE id = ?", (category_id,)).fetchone() if category_id else None
    if not row:
        return _generate_sku(conn)
    prefix = f"{row['code'].strip().upper()}-"
    numbers = [0]
    for (sku,) in conn.execute("SELECT sku FROM products"):
        tail = sku[len(prefix):]
        if sku.upper().startswith(prefix) and tail.isascii() and tail.isdigit():
            numbers.append(int(tail))
    return f"{prefix}{max(numbers) + 1}"


def preview_sku(category_id: Optional[int]) -> str:
    """Mã SKU sẽ được cấp nếu lưu sản phẩm mới vào danh mục này."""
    with get_connection() as conn:
        return _category_sku(conn, category_id)


def list_products(
    search: str = "",
    category_id: Optional[int] = None,
    tracking_type: str = "",
    low_stock_only: bool = False,
    active_only: bool = True,
) -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if active_only:
        conds.append("p.is_active = 1")
    if category_id:
        conds.append("p.category_id = ?")
        params.append(category_id)
    if tracking_type:
        conds.append("p.tracking_type = ?")
        params.append(tracking_type)
    if low_stock_only:
        conds.append("p.tracking_type != 'SERVICE' AND p.min_stock_qty > 0 AND p.stock_qty <= p.min_stock_qty")
    if search.strip():
        cond, args = like_any(("p.name", "p.sku", "p.barcode", "p.brand"), search)
        imei_cond, imei_args = like_any(("im.imei_1", "im.imei_2", "im.serial_number"), search)
        conds.append(
            f"({cond} OR EXISTS (SELECT 1 FROM product_imeis im WHERE im.product_id = p.id AND {imei_cond}))"
        )
        params.extend(args + imei_args)

    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"""
        SELECT p.*, COALESCE(c.name, 'Chưa phân loại') AS category_name
        FROM products p
        LEFT JOIN categories c ON c.id = p.category_id
        {where_sql}
        ORDER BY p.id DESC
    """
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_product(product_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT p.*, COALESCE(c.name, 'Chưa phân loại') AS category_name
            FROM products p
            LEFT JOIN categories c ON c.id = p.category_id
            WHERE p.id = ?
            """,
            (product_id,),
        ).fetchone()
        return dict(row) if row else None


def save_product(data: Dict[str, Any]) -> int:
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("Tên sản phẩm / linh kiện / dịch vụ không được để trống.")

    prod_id = data.get("id")
    tracking = (data.get("tracking_type") or "QUANTITY").strip().upper()
    if tracking not in ("QUANTITY", "IMEI", "SERVICE"):
        tracking = "QUANTITY"

    cost_price = float(data.get("cost_price", 0) or 0)
    retail_price = float(data.get("retail_price", 0) or 0)
    wholesale_price = float(data.get("wholesale_price", 0) or 0)
    design_fee = float(data.get("default_design_fee", 0) or 0)
    stock_qty = 0.0 if tracking == "SERVICE" else float(data.get("stock_qty", 0) or 0)
    min_stock = float(data.get("min_stock_qty", 2) or 0)
    warranty = int(data.get("warranty_months", 6) or 0)

    with transaction() as conn:
        sku = (data.get("sku") or "").strip().upper() or _category_sku(conn, data.get("category_id"))
        dup = conn.execute("SELECT name FROM products WHERE sku = ? AND id != ?", (sku, prod_id or 0)).fetchone()
        if dup:
            raise ValueError(f"Mã SKU '{sku}' đã được dùng cho sản phẩm '{dup['name']}'.")
        if prod_id:
            old = conn.execute("SELECT stock_qty, tracking_type FROM products WHERE id = ?", (prod_id,)).fetchone()
            if old and old["tracking_type"] != tracking:
                used = conn.execute(
                    """SELECT 1 FROM sales_items WHERE product_id = ?
                       UNION SELECT 1 FROM purchase_items WHERE product_id = ?
                       UNION SELECT 1 FROM product_imeis WHERE product_id = ?""",
                    (prod_id, prod_id, prod_id),
                ).fetchone()
                if used:
                    raise ValueError("Sản phẩm đã có phát sinh nhập/xuất nên không thể đổi Phương thức quản lý.")
            # Sửa thông tin không được làm thay đổi tồn kho (dùng 'Cân bằng Tồn kho' hoặc phiếu nhập)
            final_stock = 0.0 if (tracking == "SERVICE" or not old) else float(old["stock_qty"])
            conn.execute(
                """
                UPDATE products
                SET sku = ?, barcode = ?, name = ?, category_id = ?, brand = ?, unit = ?,
                    tracking_type = ?, cost_price = ?, retail_price = ?, wholesale_price = ?,
                    default_design_fee = ?, stock_qty = ?, min_stock_qty = ?, warranty_months = ?,
                    specifications = ?, image_path = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    sku,
                    (data.get("barcode") or "").strip(),
                    name,
                    data.get("category_id"),
                    (data.get("brand") or "").strip(),
                    (data.get("unit") or "Chiếc").strip(),
                    tracking,
                    cost_price,
                    retail_price,
                    wholesale_price,
                    design_fee,
                    final_stock,
                    min_stock,
                    warranty,
                    (data.get("specifications") or "").strip(),
                    (data.get("image_path") or "").strip(),
                    prod_id,
                ),
            )
            if tracking == "IMEI":
                sync_product_imei_stock(conn, int(prod_id))
            return int(prod_id)
        else:
            init_stock = 0.0 if tracking in ("IMEI", "SERVICE") else stock_qty
            cur = conn.execute(
                """
                INSERT INTO products (
                    sku, barcode, name, category_id, brand, unit, tracking_type,
                    cost_price, retail_price, wholesale_price, default_design_fee,
                    stock_qty, min_stock_qty, warranty_months, specifications, image_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sku,
                    (data.get("barcode") or "").strip(),
                    name,
                    data.get("category_id"),
                    (data.get("brand") or "").strip(),
                    (data.get("unit") or "Chiếc").strip(),
                    tracking,
                    cost_price,
                    retail_price,
                    wholesale_price,
                    design_fee,
                    init_stock,
                    min_stock,
                    warranty,
                    (data.get("specifications") or "").strip(),
                    (data.get("image_path") or "").strip(),
                ),
            )
            new_id = int(cur.lastrowid)
            if init_stock > 0:
                conn.execute(
                    """
                    INSERT INTO stock_movements (product_id, movement_type, qty_before, qty_change, qty_after, unit_cost, reference_code, note)
                    VALUES (?, 'INIT', 0, ?, ?, ?, ?, 'Tồn kho ban đầu khi tạo sản phẩm')
                    """,
                    (new_id, init_stock, init_stock, cost_price, sku),
                )
            return new_id


def delete_product(product_id: int) -> None:
    """Xoá hẳn sản phẩm cùng IMEI và lịch sử kho; dòng hàng trên chứng từ cũ vẫn giữ tên."""
    with transaction() as conn:
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))


def adjust_stock_quantity(product_id: int, actual_qty: float, reason: str = "Kiểm kê cân bằng kho") -> None:
    with transaction() as conn:
        row = conn.execute("SELECT sku, tracking_type, stock_qty, cost_price FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            raise ValueError("Không tìm thấy sản phẩm.")
        if row["tracking_type"] == "IMEI":
            raise ValueError("Sản phẩm quản lý theo IMEI được tính tồn kho tự động theo danh sách IMEI trong kho.")
        before = float(row["stock_qty"])
        diff = float(actual_qty) - before
        conn.execute("UPDATE products SET stock_qty = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (float(actual_qty), product_id))
        conn.execute(
            """
            INSERT INTO stock_movements (product_id, movement_type, qty_before, qty_change, qty_after, unit_cost, reference_code, note)
            VALUES (?, 'ADJUST', ?, ?, ?, ?, ?, ?)
            """,
            (product_id, before, diff, float(actual_qty), float(row["cost_price"]), row["sku"], reason),
        )


def list_imeis(
    product_id: Optional[int] = None,
    status: str = "",
    search: str = "",
    date_from: str = "",
    date_to: str = "",
) -> List[Dict[str, Any]]:
    conds: List[str] = []
    params: List[Any] = []
    if product_id:
        conds.append("im.product_id = ?")
        params.append(product_id)
    if status:
        conds.append("im.status = ?")
        params.append(status)
    if search.strip():
        cond, args = like_any(("im.imei_1", "im.imei_2", "im.serial_number", "p.name", "p.sku"), search)
        conds.append(cond)
        params.extend(args)
    if date_from:
        conds.append("date(im.imported_at, 'localtime') >= ?")
        params.append(date_from)
    if date_to:
        conds.append("date(im.imported_at, 'localtime') <= ?")
        params.append(date_to)

    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"""
        SELECT im.*, p.sku AS product_sku, p.name AS product_name, p.retail_price AS default_retail_price
        FROM product_imeis im
        JOIN products p ON p.id = im.product_id
        {where_sql}
        ORDER BY im.id DESC
    """
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def add_imei_direct(data: Dict[str, Any]) -> int:
    """Thêm trực tiếp 1 máy có IMEI vào kho (khởi tạo kho đầu kỳ)."""
    prod_id = int(data["product_id"])
    imei_1 = (data.get("imei_1") or "").strip()
    if not imei_1:
        raise ValueError("Số IMEI / Serial không được để trống.")

    with transaction() as conn:
        p = conn.execute("SELECT cost_price, retail_price, warranty_months FROM products WHERE id = ?", (prod_id,)).fetchone()
        if not p:
            raise ValueError("Sản phẩm không tồn tại.")
        cost = float(data.get("cost_price", p["cost_price"]) or p["cost_price"])
        sell_sug = float(data.get("sell_price_suggest", p["retail_price"]) or p["retail_price"])
        if conn.execute("SELECT 1 FROM product_imeis WHERE imei_1 = ?", (imei_1,)).fetchone():
            raise ValueError(f"Mã IMEI '{imei_1}' đã tồn tại trong hệ thống.")
        cur = conn.execute(
            """
            INSERT INTO product_imeis (
                product_id, imei_1, imei_2, serial_number, color, storage,
                condition_grade, battery_health, cost_price, sell_price_suggest,
                status, warranty_months, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'IN_STOCK', ?, ?)
            """,
            (
                prod_id,
                imei_1,
                (data.get("imei_2") or "").strip(),
                (data.get("serial_number") or "").strip(),
                (data.get("color") or "").strip(),
                (data.get("storage") or "").strip(),
                (data.get("condition_grade") or "Mới 100%").strip(),
                int(data.get("battery_health", 100) or 100),
                cost,
                sell_sug,
                int(data["warranty_months"] if data.get("warranty_months") is not None else (6 if p["warranty_months"] is None else p["warranty_months"])),
                (data.get("notes") or "").strip(),
            ),
        )
        sync_product_imei_stock(conn, prod_id)
        return int(cur.lastrowid)


def bulk_import_products(rows: List[Dict[str, Any]]) -> int:
    count = 0
    with transaction() as conn:
        cat_map = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM categories").fetchall()}
        for r in rows:
            if not r.get("name"):
                continue
            cat_name = (r.get("category_name") or "").strip()
            cat_id = cat_map.get(cat_name.lower()) if cat_name else None
            if cat_name and not cat_id:
                c_cur = conn.execute(
                    "INSERT INTO categories (code, name) VALUES (?, ?)",
                    (f"DM-{datetime.now().strftime('%y%m%d%H%M%S')}-{len(cat_map)}", cat_name),
                )
                cat_id = int(c_cur.lastrowid)
                cat_map[cat_name.lower()] = cat_id

            sku = (r.get("sku") or "").strip().upper()
            existing = conn.execute("SELECT id FROM products WHERE sku = ?", (sku,)).fetchone() if sku else None
            if existing:
                conn.execute(
                    """
                    UPDATE products
                    SET name = ?, barcode = ?, category_id = ?, brand = ?, unit = ?,
                        cost_price = ?, retail_price = ?, wholesale_price = ?,
                        default_design_fee = ?, warranty_months = ?, specifications = ?
                    WHERE id = ?
                    """,
                    (
                        r["name"],
                        r.get("barcode", ""),
                        cat_id,
                        r.get("brand", ""),
                        r.get("unit", "Chiếc"),
                        float(r.get("cost_price", 0)),
                        float(r.get("retail_price", 0)),
                        float(r.get("wholesale_price", 0)),
                        float(r.get("default_design_fee", 0)),
                        int(r.get("warranty_months", 6)),
                        r.get("specifications", ""),
                        existing["id"],
                    ),
                )
            else:
                new_sku = sku or _category_sku(conn, cat_id)
                tr_type = r.get("tracking_type", "QUANTITY")
                if tr_type not in ("QUANTITY", "IMEI", "SERVICE"):
                    tr_type = "QUANTITY"
                init_qty = float(r.get("stock_qty", 0)) if tr_type == "QUANTITY" else 0.0
                conn.execute(
                    """
                    INSERT INTO products (
                        sku, barcode, name, category_id, brand, unit, tracking_type,
                        cost_price, retail_price, wholesale_price, default_design_fee,
                        stock_qty, warranty_months, specifications
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_sku,
                        r.get("barcode", ""),
                        r["name"],
                        cat_id,
                        r.get("brand", ""),
                        r.get("unit", "Chiếc"),
                        tr_type,
                        float(r.get("cost_price", 0)),
                        float(r.get("retail_price", 0)),
                        float(r.get("wholesale_price", 0)),
                        float(r.get("default_design_fee", 0)),
                        init_qty,
                        int(r.get("warranty_months", 6)),
                        r.get("specifications", ""),
                    ),
                )
            count += 1
    return count


def delete_category(cat_id: int) -> None:
    """Xoá hẳn danh mục; sản phẩm bên trong chuyển thành chưa phân loại."""
    with transaction() as conn:
        conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))


def _editable_imei(conn: sqlite3.Connection, imei_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM product_imeis WHERE id = ?", (imei_id,)).fetchone()
    if not row:
        raise ValueError("Không tìm thấy máy.")
    if row["status"] != "IN_STOCK":
        raise ValueError("Chỉ sửa / xoá được máy đang ở trong kho (máy đã bán hoặc đang giữ thì không).")
    return row


def update_imei(imei_id: int, data: Dict[str, Any]) -> None:
    imei_1 = (data.get("imei_1") or "").strip()
    if not imei_1:
        raise ValueError("Số IMEI / Serial không được để trống.")
    with transaction() as conn:
        _editable_imei(conn, imei_id)
        if conn.execute("SELECT 1 FROM product_imeis WHERE imei_1 = ? AND id != ?", (imei_1, imei_id)).fetchone():
            raise ValueError(f"Mã IMEI '{imei_1}' đã tồn tại trong hệ thống.")
        conn.execute(
            """UPDATE product_imeis SET imei_1 = ?, color = ?, storage = ?, condition_grade = ?,
                   battery_health = ?, sell_price_suggest = ?, warranty_months = ?, notes = ?
               WHERE id = ?""",
            (
                imei_1,
                (data.get("color") or "").strip(),
                (data.get("storage") or "").strip(),
                (data.get("condition_grade") or "").strip(),
                int(data.get("battery_health", 100)),
                float(data.get("sell_price_suggest", 0) or 0),
                int(data.get("warranty_months", 0)),
                (data.get("notes") or "").strip(),
                imei_id,
            ),
        )


def delete_imei(imei_id: int) -> None:
    with transaction() as conn:
        row = conn.execute("SELECT product_id FROM product_imeis WHERE id = ?", (imei_id,)).fetchone()
        if not row:
            raise ValueError("Không tìm thấy máy.")
        conn.execute("DELETE FROM product_imeis WHERE id = ?", (imei_id,))
        sync_product_imei_stock(conn, int(row["product_id"]))

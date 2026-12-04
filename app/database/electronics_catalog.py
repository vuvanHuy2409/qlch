"""Danh mục mẫu thiết bị điện tử: thêm nhóm hàng và sản phẩm khung (tồn 0, giá 0) để cửa hàng tự điền."""

from __future__ import annotations

from typing import Dict, List, Tuple

from app.database.connection import transaction

Item = Tuple[str, str, str, int]  # (tên, đơn vị tính, kiểu quản lý, số tháng bảo hành)

_Q, _S = "QUANTITY", "IMEI"

CATALOG: List[Tuple[str, str, List[Item]]] = [
    ("DM-TV", "Tivi & Màn hình", [
        ("Smart Tivi 32 inch", "Chiếc", _S, 24), ("Smart Tivi 43 inch 4K", "Chiếc", _S, 24),
        ("Smart Tivi 55 inch 4K", "Chiếc", _S, 24), ("Màn hình máy tính 24 inch", "Chiếc", _Q, 24),
        ("Android TV Box", "Chiếc", _Q, 12), ("Giá treo Tivi", "Bộ", _Q, 6),
    ]),
    ("DM-AT", "Âm thanh: Loa & Tai nghe", [
        ("Loa Bluetooth mini", "Chiếc", _Q, 6), ("Loa kéo karaoke", "Chiếc", _Q, 12),
        ("Tai nghe Bluetooth", "Chiếc", _Q, 6), ("Tai nghe có dây", "Chiếc", _Q, 3),
        ("Micro không dây", "Bộ", _Q, 12), ("Amply mini", "Chiếc", _Q, 12),
    ]),
    ("DM-CAM", "Camera & An ninh", [
        ("Camera Wifi trong nhà", "Chiếc", _Q, 12), ("Camera Wifi ngoài trời", "Chiếc", _Q, 12),
        ("Đầu ghi camera 4 kênh", "Chiếc", _Q, 24), ("Chuông cửa có hình", "Bộ", _Q, 12),
        ("Khoá cửa thông minh", "Bộ", _Q, 12),
    ]),
    ("DM-NET", "Thiết bị mạng", [
        ("Router Wifi", "Chiếc", _Q, 24), ("Bộ kích sóng Wifi", "Chiếc", _Q, 12),
        ("Switch mạng 8 cổng", "Chiếc", _Q, 24), ("Bộ phát Wifi 4G", "Chiếc", _Q, 12),
        ("Dây mạng Cat6", "Mét", _Q, 0),
    ]),
    ("DM-PC", "Máy tính & Linh kiện PC", [
        ("Laptop văn phòng", "Chiếc", _S, 12), ("Máy tính để bàn", "Bộ", _S, 12),
        ("Bàn phím", "Chiếc", _Q, 12), ("Chuột máy tính", "Chiếc", _Q, 12),
        ("Ổ cứng SSD 256GB", "Chiếc", _Q, 36), ("RAM 8GB", "Thanh", _Q, 36),
    ]),
    ("DM-LT", "Lưu trữ: USB & Thẻ nhớ", [
        ("USB 32GB", "Chiếc", _Q, 12), ("USB 64GB", "Chiếc", _Q, 12),
        ("Thẻ nhớ 64GB", "Chiếc", _Q, 12), ("Ổ cứng di động 1TB", "Chiếc", _Q, 24),
    ]),
    ("DM-DH", "Đồng hồ & Thiết bị đeo", [
        ("Đồng hồ thông minh", "Chiếc", _S, 12), ("Vòng đeo tay thông minh", "Chiếc", _Q, 6),
        ("Đồng hồ định vị trẻ em", "Chiếc", _S, 6),
    ]),
    ("DM-GD", "Điện gia dụng", [
        ("Quạt điện", "Chiếc", _Q, 12), ("Nồi cơm điện", "Chiếc", _Q, 12),
        ("Ấm siêu tốc", "Chiếc", _Q, 12), ("Bếp từ", "Chiếc", _Q, 12),
        ("Máy lọc không khí", "Chiếc", _Q, 12), ("Robot hút bụi", "Chiếc", _S, 12),
    ]),
    ("DM-DIEN", "Thiết bị điện & Chiếu sáng", [
        ("Ổ cắm điện đa năng", "Chiếc", _Q, 6), ("Bóng đèn LED", "Chiếc", _Q, 12),
        ("Công tắc thông minh Wifi", "Chiếc", _Q, 12), ("Pin tiểu AA", "Vỉ", _Q, 0),
        ("Sạc dự phòng 10000mAh", "Chiếc", _Q, 12),
    ]),
    ("DM-VP", "Máy in & Văn phòng", [
        ("Máy in laser", "Chiếc", _S, 12), ("Máy in hoá đơn K80", "Chiếc", _Q, 12),
        ("Máy quét mã vạch", "Chiếc", _Q, 12), ("Mực in", "Hộp", _Q, 0),
    ]),
]


def add_electronics_catalog() -> Dict[str, int]:
    """Chạy nhiều lần vẫn an toàn: nhóm/sản phẩm đã có mã thì giữ nguyên, không ghi đè."""
    added_categories = added_products = 0
    with transaction() as conn:
        order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM categories").fetchone()[0]
        for cat_code, cat_name, items in CATALOG:
            order += 1
            added_categories += conn.execute(
                "INSERT OR IGNORE INTO categories (code, name, sort_order) VALUES (?, ?, ?)",
                (cat_code, cat_name, order),
            ).rowcount
            cat_id = conn.execute("SELECT id FROM categories WHERE code = ?", (cat_code,)).fetchone()[0]
            for index, (name, unit, tracking, warranty) in enumerate(items, start=1):
                sku = f"{cat_code[3:]}-{index:03d}"
                exists = conn.execute(
                    "SELECT 1 FROM products WHERE sku = ? OR name = ?", (sku, name)
                ).fetchone()
                if exists:
                    continue
                conn.execute(
                    """INSERT INTO products (sku, name, category_id, unit, tracking_type,
                           stock_qty, min_stock_qty, warranty_months)
                       VALUES (?, ?, ?, ?, ?, 0, 0, ?)""",
                    (sku, name, cat_id, unit, tracking, warranty),
                )
                added_products += 1
    return {"categories": added_categories, "products": added_products}

"""Bộ khởi tạo dữ liệu mẫu (Mock Data) thực tế cho cửa hàng Thành Lương Mobile."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict

from app.config import PathManager
from app.database.connection import get_connection
from app.database.schema import init_db
from app.services.finance_service import create_cashbook_voucher
from app.services.partner_service import save_customer, save_supplier
from app.services.product_service import list_categories, list_imeis, save_product
from app.services.project_service import record_project_deposit, save_project
from app.services.purchase_service import create_purchase_invoice
from app.services.repair_service import save_repair_ticket
from app.services.sales_service import create_sales_invoice
from app.services.settings_service import (
    get_shop_settings,
    save_bank_account,
    update_shop_settings,
)


def seed_mock_data(force: bool = False) -> Dict[str, int]:
    """Nạp dữ liệu mẫu đa dạng để test đầy đủ 10 phân hệ của Thành Lương Mobile."""
    cfg = PathManager.load()
    init_db(cfg.db_file_path)

    with get_connection() as conn:
        existing_prods = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if existing_prods > 0 and not force:
            return {"skipped": 1, "products": int(existing_prods)}

    # 1. Cập nhật thông tin mẫu Thành Lương Mobile + SĐT (có thể đổi bất kỳ lúc nào trong Cài đặt)
    shop = get_shop_settings()
    update_shop_settings(
        {
            **shop,
            "shop_name": "Thành Lương Mobile",
            "slogan": "Chuyên Điện thoại - Đồ Điện tử - Sửa chữa & Thiết kế Kỹ thuật",
            "phone_primary": shop.get("phone_primary") or "0988.686.868",
            "phone_secondary": shop.get("phone_secondary") or "0912.345.678 (Zalo Kỹ thuật)",
            "address": shop.get("address") or "168 Nguyễn Trãi, Thanh Xuân, Hà Nội",
            "email": "lienhe@thanhluongmobile.vn",
            "default_paper_size": "A5",
            "show_qr_on_invoice": True,
        }
    )

    # 2. Tạo 2 Tài khoản Ngân hàng nhận tiền & in VietQR
    mb_id = save_bank_account(
        {
            "bank_code": "MB",
            "bank_bin": "970422",
            "bank_name": "MBBank - Ngân hàng TMCP Quân đội",
            "account_number": "0988686868",
            "account_holder": "THANH LUONG MOBILE",
            "branch": "CN Thanh Xuân",
            "opening_balance": 85_000_000,
            "is_default": True,
            "notes": "TK chính in Hoá đơn & Nhận chuyển khoản VietQR",
        }
    )
    vcb_id = save_bank_account(
        {
            "bank_code": "VCB",
            "bank_bin": "970436",
            "bank_name": "Vietcombank - Ngân hàng TMCP Ngoại thương VN",
            "account_number": "1028889999",
            "account_holder": "NGUYEN THANH LUONG",
            "branch": "CN Hà Nội",
            "opening_balance": 40_000_000,
            "is_default": False,
            "notes": "TK nhận thanh toán Dự án & Thiết kế",
        }
    )

    # 3. Tạo Nhà cung cấp & Khách hàng mẫu
    sup_apple = save_supplier(
        {
            "name": "Tổng Kho Di Động Sài Gòn - Hà Nội",
            "contact_person": "Anh Hùng",
            "phone": "0903.111.222",
            "address": "Cầu Giấy, Hà Nội",
            "bank_bin": "970407",
            "bank_name": "Techcombank",
            "bank_account": "1903666888999",
            "bank_holder": "TONG KHO DI DONG",
        }
    )
    sup_elec = save_supplier(
        {
            "name": "Công ty Thiết bị Điện tử & IoT Minh Khang",
            "contact_person": "Chị Thảo",
            "phone": "0936.555.777",
            "address": "Hai Bà Trưng, Hà Nội",
            "bank_bin": "970416",
            "bank_name": "ACB",
            "bank_account": "88996655",
            "bank_holder": "CTY DIEN TU MINH KHANG",
        }
    )

    c_vip = save_customer(
        {
            "full_name": "Anh Nguyễn Minh Tuấn",
            "phone": "0979.888.999",
            "address": "KĐT Royal City, Hà Nội",
            "customer_group": "VIP",
            "notes": "Khách VIP hay nâng cấp máy đời mới",
        }
    )
    c_proj = save_customer(
        {
            "full_name": "Xưởng Cơ Điện & Tự Động Hoá Tân Phát",
            "phone": "0945.222.333",
            "address": "KCN Ngọc Hồi, Thanh Trì, Hà Nội",
            "customer_group": "PROJECT",
            "notes": "Khách đặt thiết kế mạch & lắp hệ thống giám sát",
        }
    )
    c_dealer = save_customer(
        {
            "full_name": "Cửa hàng Điện thoại Quốc Bảo (Thợ)",
            "phone": "0962.444.666",
            "address": "Hà Đông, Hà Nội",
            "customer_group": "DEALER",
        }
    )
    c_retail = save_customer(
        {
            "full_name": "Chị Lê Phương Thảo",
            "phone": "0915.777.888",
            "address": "Đống Đa, Hà Nội",
            "customer_group": "RETAIL",
        }
    )

    # Map danh mục
    cat_map = {c["code"]: c["id"] for c in list_categories()}

    # 4. Tạo Danh mục Sản phẩm đa dạng (IMEI + Số lượng + Dịch vụ)
    p_ip16pm = save_product(
        {
            "sku": "IP16PM-256-TN",
            "barcode": "8930001600256",
            "name": "iPhone 16 Pro Max 256GB Titan Tự Nhiên VN/A",
            "category_id": cat_map.get("DM-DT"),
            "brand": "Apple",
            "unit": "Chiếc",
            "tracking_type": "IMEI",
            "cost_price": 29_800_000,
            "retail_price": 33_490_000,
            "wholesale_price": 32_200_000,
            "warranty_months": 12,
            "specifications": "Chip A18 Pro, Màn 6.9 inch, Chính hãng VN/A",
        }
    )
    p_ip15pm_old = save_product(
        {
            "sku": "IP15PM-256-99",
            "barcode": "8930001500256",
            "name": "iPhone 15 Pro Max 256GB Titan Xanh (Like New 99%)",
            "category_id": cat_map.get("DM-DT"),
            "brand": "Apple",
            "unit": "Chiếc",
            "tracking_type": "IMEI",
            "cost_price": 22_500_000,
            "retail_price": 25_900_000,
            "wholesale_price": 24_600_000,
            "warranty_months": 6,
            "specifications": "Zin nguyên bản, Pin 95-99%",
        }
    )
    p_s24u = save_product(
        {
            "sku": "SS-S24U-256",
            "barcode": "8806095411223",
            "name": "Samsung Galaxy S24 Ultra 5G 12GB/256GB",
            "category_id": cat_map.get("DM-DT"),
            "brand": "Samsung",
            "unit": "Chiếc",
            "tracking_type": "IMEI",
            "cost_price": 21_800_000,
            "retail_price": 25_200_000,
            "wholesale_price": 23_900_000,
            "warranty_months": 12,
            "specifications": "Bút S-Pen, Galaxy AI Tiếng Việt",
        }
    )
    p_ipad = save_product(
        {
            "sku": "IPAD-AIRM2-128",
            "barcode": "8930001100128",
            "name": "iPad Air 6 M2 11 inch Wifi 128GB",
            "category_id": cat_map.get("DM-MTB"),
            "brand": "Apple",
            "unit": "Chiếc",
            "tracking_type": "IMEI",
            "cost_price": 14_200_000,
            "retail_price": 16_490_000,
            "wholesale_price": 15_600_000,
            "warranty_months": 12,
            "specifications": "Chip Apple M2, Màn Liquid Retina",
        }
    )
    p_marshall = save_product(
        {
            "sku": "LOA-STANMORE3",
            "barcode": "7340055384117",
            "name": "Loa Điện Tử Bluetooth Marshall Stanmore III",
            "category_id": cat_map.get("DM-DTU"),
            "brand": "Marshall",
            "unit": "Bộ",
            "tracking_type": "IMEI",
            "cost_price": 6_900_000,
            "retail_price": 8_690_000,
            "wholesale_price": 7_950_000,
            "warranty_months": 12,
            "specifications": "Công suất 80W, Bluetooth 5.2, AUX/RCA",
        }
    )
    p_charger = save_product(
        {
            "sku": "PK-ANKER-30W",
            "barcode": "848061024551",
            "name": "Củ sạc nhanh Anker Nano 3 GaN 30W Type-C",
            "category_id": cat_map.get("DM-PK"),
            "brand": "Anker",
            "unit": "Củ",
            "tracking_type": "QUANTITY",
            "cost_price": 240_000,
            "retail_price": 390_000,
            "wholesale_price": 310_000,
            "stock_qty": 0,
            "min_stock_qty": 5,
            "warranty_months": 12,
        }
    )
    p_cable = save_product(
        {
            "sku": "PK-CAP-C100W",
            "barcode": "893500112233",
            "name": "Cáp sạc bọc dù Type-C to Type-C 100W 1.2m",
            "category_id": cat_map.get("DM-PK"),
            "brand": "Baseus",
            "unit": "Sợi",
            "tracking_type": "QUANTITY",
            "cost_price": 65_000,
            "retail_price": 150_000,
            "wholesale_price": 95_000,
            "stock_qty": 30,
            "min_stock_qty": 8,
            "warranty_months": 6,
        }
    )
    p_glass = save_product(
        {
            "sku": "PK-CL-KK16",
            "barcode": "893500998877",
            "name": "Kính cường lực chống nhìn trộm KingKong iPhone",
            "category_id": cat_map.get("DM-PK"),
            "brand": "WK",
            "unit": "Miếng",
            "tracking_type": "QUANTITY",
            "cost_price": 35_000,
            "retail_price": 150_000,
            "wholesale_price": 65_000,
            "stock_qty": 2,  # Tồn thấp để hiển thị cảnh báo Dashboard
            "min_stock_qty": 10,
            "warranty_months": 0,
        }
    )
    p_plc = save_product(
        {
            "sku": "DTU-ESP32-PLC",
            "barcode": "893888000111",
            "name": "Bộ điều khiển điện tử thông minh ESP32-RS485 Công nghiệp",
            "category_id": cat_map.get("DM-LK"),
            "brand": "TLM Tech",
            "unit": "Bộ",
            "tracking_type": "QUANTITY",
            "cost_price": 850_000,
            "retail_price": 1_450_000,
            "wholesale_price": 1_150_000,
            "default_design_fee": 300_000,
            "stock_qty": 0,
            "min_stock_qty": 3,
            "warranty_months": 12,
            "specifications": "8 Relay Output, Wifi/Ethernet, Modbus RTU",
        }
    )
    p_cam = save_product(
        {
            "sku": "DTU-CAM-IMOU4M",
            "barcode": "6971927231234",
            "name": "Camera AI Wifi Imou Cruiser 2 4MP Full Color",
            "category_id": cat_map.get("DM-DTU"),
            "brand": "Imou",
            "unit": "Bộ",
            "tracking_type": "QUANTITY",
            "cost_price": 920_000,
            "retail_price": 1_390_000,
            "wholesale_price": 1_120_000,
            "default_design_fee": 200_000,
            "stock_qty": 0,
            "min_stock_qty": 3,
            "warranty_months": 24,
        }
    )
    p_psu = save_product(
        {
            "sku": "VT-NGUON-24V10A",
            "barcode": "893666777888",
            "name": "Nguồn tổ ong MeanWell 24V - 10A Chống nhiễu",
            "category_id": cat_map.get("DM-VT"),
            "brand": "MeanWell",
            "unit": "Bộ",
            "tracking_type": "QUANTITY",
            "cost_price": 420_000,
            "retail_price": 680_000,
            "wholesale_price": 550_000,
            "stock_qty": 1,  # Tồn thấp để hiển thị cảnh báo Dashboard
            "min_stock_qty": 4,
            "warranty_months": 12,
        }
    )
    save_product(
        {
            "sku": "DV-TK-MACH",
            "name": "Dịch vụ Thiết kế Mạch điện tử & Lập trình Tự động hoá",
            "category_id": cat_map.get("DM-DV"),
            "brand": "Thành Lương Mobile",
            "unit": "Gói",
            "tracking_type": "SERVICE",
            "cost_price": 500_000,
            "retail_price": 3_500_000,
            "wholesale_price": 2_800_000,
            "warranty_months": 12,
        }
    )

    now = datetime.now()
    d_minus_5 = (now - timedelta(days=5)).strftime("%Y-%m-%d 09:30")
    d_minus_4 = (now - timedelta(days=4)).strftime("%Y-%m-%d 14:15")
    d_minus_3 = (now - timedelta(days=3)).strftime("%Y-%m-%d 10:20")
    d_minus_2 = (now - timedelta(days=2)).strftime("%Y-%m-%d 16:45")
    d_minus_1 = (now - timedelta(days=1)).strftime("%Y-%m-%d 11:10")
    d_today = now.strftime("%Y-%m-%d 10:05")

    # 5. Lập 3 Hoá đơn Nhập kho (2 đơn NCC + 1 đơn Thu mua máy cũ khách lẻ có CCCD)
    create_purchase_invoice(
        {
            "import_type": "SUPPLIER",
            "supplier_id": sup_apple,
            "shipping_fee": 200_000,
            "discount_amount": 500_000,
            "paid_bank": 150_000_000,
            "bank_account_id": mb_id,
            "invoice_date": d_minus_5,
            "notes": "Nhập lô iPhone 16 Pro Max, Samsung S24U, iPad & Loa Marshall",
            "items": [
                {
                    "product_id": p_ip16pm,
                    "product_name": "iPhone 16 Pro Max 256GB Titan Tự Nhiên VN/A",
                    "quantity": 3,
                    "unit_cost": 29_800_000,
                    "color": "Titan Tự Nhiên",
                    "storage": "256GB",
                    "imeis": ["356899160000101", "356899160000102", "356899160000103"],
                },
                {
                    "product_id": p_s24u,
                    "product_name": "Samsung Galaxy S24 Ultra 5G 12GB/256GB",
                    "quantity": 2,
                    "unit_cost": 21_800_000,
                    "color": "Xám Titan",
                    "storage": "256GB",
                    "imeis": ["354411240000201", "354411240000202"],
                },
                {
                    "product_id": p_ipad,
                    "product_name": "iPad Air 6 M2 11 inch Wifi 128GB",
                    "quantity": 2,
                    "unit_cost": 14_200_000,
                    "color": "Xanh Dương",
                    "storage": "128GB",
                    "imeis": ["DLXIPAD2026001", "DLXIPAD2026002"],
                },
                {
                    "product_id": p_marshall,
                    "product_name": "Loa Điện Tử Bluetooth Marshall Stanmore III",
                    "quantity": 2,
                    "unit_cost": 6_900_000,
                    "color": "Đen Classic",
                    "imeis": ["MSSTAN3-88001", "MSSTAN3-88002"],
                },
            ],
        }
    )

    create_purchase_invoice(
        {
            "import_type": "SUPPLIER",
            "supplier_id": sup_elec,
            "shipping_fee": 150_000,
            "paid_bank": 20_000_000,
            "bank_account_id": vcb_id,
            "invoice_date": d_minus_4,
            "notes": "Nhập thiết bị điện tử dự án, Camera & Củ sạc Anker",
            "items": [
                {
                    "product_id": p_plc,
                    "product_name": "Bộ điều khiển điện tử thông minh ESP32-RS485 Công nghiệp",
                    "quantity": 12,
                    "unit_cost": 850_000,
                    "imeis": [],
                },
                {
                    "product_id": p_cam,
                    "product_name": "Camera AI Wifi Imou Cruiser 2 4MP Full Color",
                    "quantity": 10,
                    "unit_cost": 920_000,
                    "imeis": [],
                },
                {
                    "product_id": p_charger,
                    "product_name": "Củ sạc nhanh Anker Nano 3 GaN 30W Type-C",
                    "quantity": 20,
                    "unit_cost": 240_000,
                    "imeis": [],
                },
            ],
        }
    )

    create_purchase_invoice(
        {
            "import_type": "TRADE_IN",
            "seller_name": "Anh Trần Văn Hoàng",
            "seller_phone": "0983.222.111",
            "seller_id_card": "001095012345",
            "paid_cash": 44_500_000,
            "invoice_date": d_minus_3,
            "notes": "Thu mua lại 2 máy iPhone 15 Pro Max khách lên đời",
            "items": [
                {
                    "product_id": p_ip15pm_old,
                    "product_name": "iPhone 15 Pro Max 256GB Titan Xanh (Like New 99%)",
                    "quantity": 2,
                    "unit_cost": 22_250_000,
                    "color": "Titan Xanh",
                    "storage": "256GB",
                    "condition_grade": "Like New 99%",
                    "battery_health": 97,
                    "imeis": ["359115000888901", "359115000888902"],
                }
            ],
        }
    )

    # 6. Lập các Hoá đơn Xuất trải đều nhiều ngày để biểu đồ & lịch sử sống động
    ip16_imeis = list_imeis(product_id=p_ip16pm, status="IN_STOCK")
    s24_imeis = list_imeis(product_id=p_s24u, status="IN_STOCK")
    marshall_imeis = list_imeis(product_id=p_marshall, status="IN_STOCK")

    # Đơn 1 (4 ngày trước): Khách VIP mua iPhone 16 Pro Max + Sạc Anker + Cường lực
    create_sales_invoice(
        {
            "invoice_type": "RETAIL",
            "customer_id": c_vip,
            "discount_amount": 300_000,
            "paid_bank": 33_730_000,
            "bank_account_id": mb_id,
            "invoice_date": d_minus_4,
            "notes": "Khách VIP chuyển khoản VietQR đủ",
            "items": [
                {
                    "item_type": "PRODUCT",
                    "product_id": p_ip16pm,
                    "imei_id": ip16_imeis[0]["id"],
                    "item_name": "iPhone 16 Pro Max 256GB Titan Tự Nhiên VN/A",
                    "unit": "Chiếc",
                    "quantity": 1,
                    "unit_price": 33_490_000,
                    "warranty_months": 12,
                },
                {
                    "item_type": "PRODUCT",
                    "product_id": p_charger,
                    "item_name": "Củ sạc nhanh Anker Nano 3 GaN 30W Type-C",
                    "unit": "Củ",
                    "quantity": 1,
                    "unit_price": 390_000,
                    "warranty_months": 12,
                },
                {
                    "item_type": "DESIGN_SERVICE",
                    "item_name": "Sao lưu dữ liệu & Cài đặt phần mềm bản quyền",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 0,
                    "unit_price": 150_000,
                    "warranty_months": 0,
                },
            ],
        }
    )

    # Đơn 2 (2 ngày trước): Lắp đặt 3 bộ Camera AI kèm Tiền thiết kế & đi dây (Khách còn nợ 1.5tr để test công nợ)
    create_sales_invoice(
        {
            "invoice_type": "RETAIL",
            "customer_id": c_retail,
            "paid_cash": 2_000_000,
            "paid_bank": 1_670_000,
            "bank_account_id": mb_id,
            "invoice_date": d_minus_2,
            "notes": "Lắp 3 mắt Camera + Thiết kế đường nguồn, khách hẹn cuối tuần thanh toán nốt 1.5tr",
            "items": [
                {
                    "item_type": "PRODUCT",
                    "product_id": p_cam,
                    "item_name": "Camera AI Wifi Imou Cruiser 2 4MP Full Color",
                    "unit": "Bộ",
                    "quantity": 3,
                    "unit_price": 1_390_000,
                    "warranty_months": 24,
                },
                {
                    "item_type": "DESIGN_SERVICE",
                    "item_name": "Tiền thiết kế sơ đồ góc quay & Công thi công đi dây",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 250_000,
                    "unit_price": 1_000_000,
                    "warranty_months": 12,
                },
            ],
        }
    )

    # Đơn 3 (1 ngày trước): Bán sỉ cho Thợ 1 Samsung S24 Ultra
    create_sales_invoice(
        {
            "invoice_type": "WHOLESALE",
            "customer_id": c_dealer,
            "paid_bank": 23_900_000,
            "bank_account_id": mb_id,
            "invoice_date": d_minus_1,
            "notes": "Xuất giá thợ cửa hàng Quốc Bảo",
            "items": [
                {
                    "item_type": "PRODUCT",
                    "product_id": p_s24u,
                    "imei_id": s24_imeis[0]["id"],
                    "item_name": "Samsung Galaxy S24 Ultra 5G 12GB/256GB",
                    "unit": "Chiếc",
                    "quantity": 1,
                    "unit_price": 23_900_000,
                    "warranty_months": 6,
                }
            ],
        }
    )

    # Đơn 4 (Hôm nay): Bán Loa Marshall + Cáp sạc + Tiền thiết kế kệ âm thanh
    create_sales_invoice(
        {
            "invoice_type": "RETAIL",
            "customer_name": "Anh Đặng Quốc Khánh",
            "customer_phone": "0904.666.888",
            "paid_bank": 9_390_000,
            "bank_account_id": mb_id,
            "invoice_date": d_today,
            "notes": "Bán loa Marshall + cân chỉnh âm thanh tại nhà",
            "items": [
                {
                    "item_type": "PRODUCT",
                    "product_id": p_marshall,
                    "imei_id": marshall_imeis[0]["id"],
                    "item_name": "Loa Điện Tử Bluetooth Marshall Stanmore III",
                    "unit": "Bộ",
                    "quantity": 1,
                    "unit_price": 8_690_000,
                    "warranty_months": 12,
                },
                {
                    "item_type": "PRODUCT",
                    "product_id": p_cable,
                    "item_name": "Cáp sạc bọc dù Type-C to Type-C 100W 1.2m",
                    "unit": "Sợi",
                    "quantity": 2,
                    "unit_price": 150_000,
                    "warranty_months": 6,
                },
                {
                    "item_type": "DESIGN_SERVICE",
                    "item_name": "Phí thiết kế bố trí âm thanh & lắp đặt tận nơi",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 100_000,
                    "unit_price": 400_000,
                    "warranty_months": 6,
                },
            ],
        }
    )

    # 7. Tạo 2 Dự án & Build Tiền Thiết kế (Project & Cost Builder)
    proj_1 = save_project(
        {
            "project_name": "Thiết kế Tủ Điều Khiển Điện Tử & Camera Giám Sát Xưởng Tân Phát",
            "customer_id": c_proj,
            "customer_name": "Xưởng Cơ Điện & Tự Động Hoá Tân Phát",
            "customer_phone": "0945.222.333",
            "status": "QUOTED",
            "other_expense": 350_000,
            "discount_amount": 500_000,
            "bank_account_id": vcb_id,
            "due_date": (now + timedelta(days=7)).strftime("%Y-%m-%d"),
            "scope_description": "Thiết kế sơ đồ nguyên lý tủ điều khiển 4 nhánh, lập trình ESP32-RS485 cảnh báo qua điện thoại & lắp 4 Camera AI.",
            "items": [
                {
                    "row_type": "MATERIAL",
                    "product_id": p_plc,
                    "item_name": "Bộ điều khiển điện tử thông minh ESP32-RS485 Công nghiệp",
                    "spec_note": "Điều khiển trung tâm Modbus",
                    "unit": "Bộ",
                    "quantity": 3,
                    "unit_cost": 855_000,
                    "unit_price": 1_450_000,
                    "warranty_months": 12,
                },
                {
                    "row_type": "MATERIAL",
                    "product_id": p_cam,
                    "item_name": "Camera AI Wifi Imou Cruiser 2 4MP Full Color",
                    "spec_note": "Giám sát cổng & kho xưởng",
                    "unit": "Bộ",
                    "quantity": 4,
                    "unit_cost": 925_000,
                    "unit_price": 1_390_000,
                    "warranty_months": 24,
                },
                {
                    "row_type": "EXTERNAL",
                    "item_name": "Vỏ tủ điện sơn tĩnh điện + Aptomat + Dây tín hiệu chống nhiễu",
                    "spec_note": "Vật tư phụ đặt ngoài theo kích thước xưởng",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 1_400_000,
                    "unit_price": 2_200_000,
                    "warranty_months": 12,
                },
                {
                    "row_type": "DESIGN",
                    "item_name": "Tiền thiết kế bản vẽ mạch nguyên lý & Lập trình App giám sát",
                    "spec_note": "Bàn giao sơ đồ PDF + Mã nguồn cấu hình",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 600_000,
                    "unit_price": 4_000_000,
                    "warranty_months": 12,
                },
                {
                    "row_type": "LABOR",
                    "item_name": "Công thi công lắp đặt, đấu nối & hướng dẫn vận hành tại xưởng",
                    "spec_note": "2 kỹ thuật viên thi công 1.5 ngày",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 800_000,
                    "unit_price": 2_500_000,
                    "warranty_months": 12,
                },
            ],
        }
    )
    record_project_deposit(proj_1["id"], 6_000_000, channel="BANK", bank_account_id=vcb_id, note="Đặt cọc đợt 1 dự án Xưởng Tân Phát")

    ipad_imeis = list_imeis(product_id=p_ipad, status="IN_STOCK")
    save_project(
        {
            "project_name": "Combo Thiết bị Điều hành Quầy POS & Màn hình iPad Order Cafe",
            "customer_name": "Quán Ла떼 Specialty Coffee",
            "customer_phone": "0938.999.111",
            "status": "DRAFT",
            "other_expense": 150_000,
            "discount_amount": 300_000,
            "bank_account_id": mb_id,
            "due_date": (now + timedelta(days=5)).strftime("%Y-%m-%d"),
            "scope_description": "Cung cấp iPad Air M2 làm máy POS trung tâm, chân đế xoay kim loại & thiết kế mạng Wifi chịu tải.",
            "items": [
                {
                    "row_type": "MATERIAL",
                    "product_id": p_ipad,
                    "imei_id": ipad_imeis[0]["id"] if ipad_imeis else None,
                    "item_name": "iPad Air 6 M2 11 inch Wifi 128GB",
                    "spec_note": f"SN: {ipad_imeis[0]['imei_1']}" if ipad_imeis else "",
                    "unit": "Chiếc",
                    "quantity": 1,
                    "unit_cost": 14_200_000,
                    "unit_price": 16_490_000,
                    "warranty_months": 12,
                },
                {
                    "row_type": "EXTERNAL",
                    "item_name": "Chân đế hợp kim chống trộm cho iPad + Bộ chia mạng Gigabit",
                    "unit": "Bộ",
                    "quantity": 1,
                    "unit_cost": 950_000,
                    "unit_price": 1_650_000,
                    "warranty_months": 12,
                },
                {
                    "row_type": "DESIGN",
                    "item_name": "Tiền thiết kế sơ đồ mạng POS & Cấu hình phần mềm bán hàng",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 0,
                    "unit_price": 1_500_000,
                    "warranty_months": 6,
                },
            ],
        }
    )

    # 8. Tạo 2 Phiếu Sửa chữa & Bảo hành mẫu
    save_repair_ticket(
        {
            "ticket_type": "REPAIR",
            "customer_name": "Chị Phạm Thu Trang",
            "customer_phone": "0987.321.654",
            "device_model": "iPhone 14 Pro Max 256GB Tím",
            "imei_serial": "357722140099881",
            "device_passcode": "160899",
            "accessories": "Ốp lưng trong suốt",
            "condition_in": "Nứt kính lưng, sọc nhẹ màn hình góc phải",
            "problem_desc": "Thay kính lưng & ép cổ cáp màn hình",
            "diagnosis_note": "Đã ép cáp thành công, test cảm ứng ổn định 100%",
            "parts_cost_total": 650_000,
            "parts_price_total": 1_200_000,
            "labor_fee": 600_000,
            "paid_amount": 500_000,
            "payment_channel": "CASH",
            "bank_account_id": mb_id,
            "status": "DONE",
            "promised_date": now.strftime("%Y-%m-%d 18:30"),
        }
    )
    save_repair_ticket(
        {
            "ticket_type": "REPAIR",
            "customer_name": "Anh Vũ Đức Đạt",
            "customer_phone": "0919.456.123",
            "device_model": "Trạm sạc dự phòng EcoFlow River 2",
            "imei_serial": "EF-RV2-992211",
            "accessories": "Dây nguồn AC",
            "condition_in": "Vỏ nguyên vẹn, cắm sạc không nhận công suất",
            "problem_desc": "Lỗi mạch công suất đầu vào 220V",
            "diagnosis_note": "Đang đo kiểm MOSFET & IC nguồn điều khiển",
            "parts_cost_total": 350_000,
            "parts_price_total": 750_000,
            "labor_fee": 500_000,
            "paid_amount": 0,
            "bank_account_id": mb_id,
            "status": "REPAIRING",
            "promised_date": (now + timedelta(days=1)).strftime("%Y-%m-%d 17:00"),
        }
    )

    # 9. Ghi nhận Chi phí vận hành mẫu để Báo cáo Lãi ròng thực tế có số liệu đầy đủ
    create_cashbook_voucher(
        {
            "tx_type": "EXPENSE",
            "channel": "BANK",
            "bank_account_id": mb_id,
            "amount": 6_500_000,
            "counterparty_name": "Chủ nhà 168 Nguyễn Trãi",
            "description": "Chi tiền thuê mặt bằng cửa hàng Thành Lương Mobile tháng này",
            "tx_date": d_minus_3,
        }
    )
    create_cashbook_voucher(
        {
            "tx_type": "EXPENSE",
            "channel": "CASH",
            "amount": 1_150_000,
            "counterparty_name": "Điện lực & FPT Telecom",
            "description": "Tiền điện + Cáp quang Internet cửa hàng",
            "tx_date": d_minus_1,
        }
    )

    return {"skipped": 0, "products": 12}

"""Bộ kiểm thử tự động toàn diện hệ thống Thành Lương Mobile (DB, Thư mục EXE, VietQR, Kho IMEI, Dự án Thiết kế, Excel, PDF & UI)."""

from __future__ import annotations

import os
from pathlib import Path

import openpyxl
import pytest


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cfg_file = tmp_path / "cfg" / "bootstrap_config.json"
    monkeypatch.setenv("TLM_CONFIG_FILE", str(cfg_file))

    from app.config import PathManager, StoragePathsConfig
    from app.database.schema import init_db

    PathManager._instance = None
    init_cfg = StoragePathsConfig(
        data_dir=str(tmp_path / "store_a" / "data"),
        export_dir=str(tmp_path / "store_a" / "exports"),
        backup_dir=str(tmp_path / "store_a" / "backups"),
        portable_mode=False,
    )
    PathManager.save(init_cfg)
    init_db(init_cfg.db_file_path)
    return tmp_path


def test_shop_branding_phone_settings_and_directory_migration(isolated_env: Path) -> None:
    from app.config import PathManager
    from app.services.settings_service import (
        backup_database_now,
        get_shop_settings,
        update_shop_settings,
    )

    shop = get_shop_settings()
    assert shop["shop_name"] == "Thành Lương Mobile"

    updated = update_shop_settings(
        {
            **shop,
            "shop_name": "Thành Lương Mobile",
            "phone_primary": "0988.123.456",
            "phone_secondary": "0912.654.321",
            "address": "123 Đường Trần Hưng Đạo",
        }
    )
    assert updated["phone_primary"] == "0988.123.456"
    assert updated["phone_secondary"] == "0912.654.321"

    # Kiểm tra đổi thư mục lưu trữ (như khi cấu hình bản .EXE sang ổ D:) có tự chuyển DB
    new_root = isolated_env / "drive_d_thanh_luong"
    migrated = PathManager.update_paths(
        new_data_dir=str(new_root / "Data"),
        new_export_dir=str(new_root / "Exports"),
        new_backup_dir=str(new_root / "Backups"),
        portable_mode=False,
        migrate_existing_data=True,
    )
    assert migrated.db_file_path.exists()
    reloaded_shop = get_shop_settings()
    assert reloaded_shop["phone_primary"] == "0988.123.456"

    bk = backup_database_now()
    assert bk.exists() and bk.parent == migrated.backup_path


def test_bank_vietqr_purchase_sales_project_and_excel_qr(isolated_env: Path) -> None:
    from app.services.finance_service import create_cashbook_voucher, get_business_report
    from app.services.partner_service import save_supplier
    from app.services.product_service import list_imeis, list_products, save_product
    from app.services.project_service import (
        convert_project_to_sales_invoice,
        record_project_deposit,
        save_project,
    )
    from app.services.purchase_service import create_purchase_invoice
    from app.services.sales_service import (
        cancel_sales_invoice,
        create_sales_invoice,
        lookup_warranty_records,
    )
    from app.services.settings_service import (
        get_bank_account,
        get_shop_settings,
        save_bank_account,
    )
    from app.utils.excel_engine import (
        export_business_report_excel,
        export_project_excel,
        export_purchase_invoice_excel,
        export_sales_invoice_excel,
    )
    from app.utils.printer_engine import render_receipt_qimage, render_sales_invoice_html
    from app.utils.vietqr import build_vietqr_payload

    # 1. Thêm Tài khoản Ngân hàng & kiểm tra chuẩn VietQR Napas247
    bank_id = save_bank_account(
        {
            "bank_code": "MB",
            "bank_bin": "970422",
            "bank_name": "MBBank",
            "account_number": "0988123456",
            "account_holder": "THANH LUONG MOBILE",
            "opening_balance": 10_000_000,
            "is_default": True,
        }
    )
    bank = get_bank_account(bank_id)
    assert bank is not None
    qr_payload = build_vietqr_payload(bank["bank_bin"], bank["account_number"], 25_500_000, "TLM HDX001")
    assert qr_payload.startswith("000201010212")
    assert "A000000727" in qr_payload
    assert "970422" in qr_payload
    assert "25500000" in qr_payload

    # 2. Tạo Sản phẩm IMEI (Điện thoại) & Sản phẩm Số lượng (Linh kiện/Thiết bị điện tử)
    iphone_id = save_product(
        {
            "sku": "IP15PM-256",
            "name": "iPhone 15 Pro Max 256GB Titan",
            "tracking_type": "IMEI",
            "cost_price": 24_000_000,
            "retail_price": 27_500_000,
            "warranty_months": 12,
        }
    )
    module_id = save_product(
        {
            "sku": "MOD-ESP32",
            "name": "Bộ điều khiển điện tử thông minh ESP32 Industrial",
            "unit": "Bộ",
            "tracking_type": "QUANTITY",
            "cost_price": 800_000,
            "retail_price": 1_350_000,
            "stock_qty": 0,
            "warranty_months": 6,
        }
    )

    # 3. Lập Hoá đơn Nhập kho (2 IMEI iPhone + 10 Bộ điều khiển)
    sup_id = save_supplier({"name": "Tổng kho Điện tử Miền Bắc", "phone": "0909111222"})
    purch = create_purchase_invoice(
        {
            "import_type": "SUPPLIER",
            "supplier_id": sup_id,
            "shipping_fee": 120_000,
            "paid_bank": 50_000_000,
            "bank_account_id": bank_id,
            "items": [
                {
                    "product_id": iphone_id,
                    "product_name": "iPhone 15 Pro Max 256GB Titan",
                    "quantity": 2,
                    "unit_cost": 24_000_000,
                    "imeis": ["359999000000001", "359999000000002"],
                },
                {
                    "product_id": module_id,
                    "product_name": "Bộ điều khiển điện tử thông minh ESP32 Industrial",
                    "quantity": 10,
                    "unit_cost": 800_000,
                    "imeis": [],
                },
            ],
        }
    )
    assert purch["total_amount"] == 56_120_000
    assert purch["debt_amount"] == 6_120_000

    imeis_in_stock = list_imeis(product_id=iphone_id, status="IN_STOCK")
    assert len(imeis_in_stock) == 2

    # 4. Bán lẻ POS 1 chiếc iPhone kèm Tiền thiết kế/cài đặt + Sinh Hoá đơn Xuất & Excel nhúng QR
    picked_imei = imeis_in_stock[0]
    sales_inv = create_sales_invoice(
        {
            "invoice_type": "RETAIL",
            "customer_name": "Anh Minh",
            "customer_phone": "0977888999",
            "discount_amount": 200_000,
            "paid_bank": 27_600_000,
            "bank_account_id": bank_id,
            "items": [
                {
                    "item_type": "PRODUCT",
                    "product_id": iphone_id,
                    "imei_id": picked_imei["id"],
                    "item_name": "iPhone 15 Pro Max 256GB Titan",
                    "unit": "Chiếc",
                    "quantity": 1,
                    "unit_price": 27_500_000,
                    "warranty_months": 12,
                },
                {
                    "item_type": "DESIGN_SERVICE",
                    "item_name": "Cài đặt chuyên sâu & Chuyển dữ liệu",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 0,
                    "unit_price": 300_000,
                    "warranty_months": 0,
                },
            ],
        }
    )
    assert sales_inv["final_total"] == 27_600_000
    assert len(list_imeis(product_id=iphone_id, status="IN_STOCK")) == 1
    assert len(lookup_warranty_records(picked_imei["imei_1"])) == 1

    shop = get_shop_settings()
    xl_sales = export_sales_invoice_excel(sales_inv, sales_inv["items"], shop, sales_inv["bank_account"])
    assert xl_sales.exists()
    wb = openpyxl.load_workbook(str(xl_sales))
    assert len(wb.active._images) == 1  # Đã nhúng ảnh VietQR vào Excel!

    xl_purch = export_purchase_invoice_excel(purch, purch["items"], shop)
    assert xl_purch.exists()

    html_k80 = render_sales_invoice_html(sales_inv, sales_inv["items"], shop, sales_inv["bank_account"], paper_size="K80")
    assert "Thành Lương Mobile" in html_k80

    # 5. Quản lý Dự án & Build Tiền Thiết kế -> Đặt cọc -> Xuất Báo giá Excel -> Nghiệm thu thành Hoá đơn Xuất
    proj = save_project(
        {
            "project_name": "Dự án Thiết kế & Lắp đặt Tủ Điều Khiển Điện Tử Tự Động",
            "customer_name": "Xưởng Cơ Điện Thành Đạt",
            "customer_phone": "0933444555",
            "other_expense": 200_000,
            "discount_amount": 500_000,
            "bank_account_id": bank_id,
            "items": [
                {
                    "row_type": "MATERIAL",
                    "product_id": module_id,
                    "item_name": "Bộ điều khiển điện tử thông minh ESP32 Industrial",
                    "unit": "Bộ",
                    "quantity": 4,
                    "unit_cost": 810_000,
                    "unit_price": 1_350_000,
                    "warranty_months": 12,
                },
                {
                    "row_type": "DESIGN",
                    "item_name": "Tiền thiết kế sơ đồ nguyên lý & lập trình điều khiển",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 500_000,
                    "unit_price": 3_500_000,
                    "warranty_months": 12,
                },
                {
                    "row_type": "LABOR",
                    "item_name": "Công thi công lắp đặt tại xưởng",
                    "unit": "Gói",
                    "quantity": 1,
                    "unit_cost": 400_000,
                    "unit_price": 1_600_000,
                    "warranty_months": 6,
                },
            ],
        }
    )
    # Thiết bị bán: 5.4M | Thiết kế+Công: 5.1M | Trừ CK 0.5M -> Tổng báo giá = 10.0M
    # Vốn đầu vào: (4*810k=3.24M) + 0.5M + 0.4M + 0.2M phụ phí = 4.34M -> Lãi dự kiến = 5.66M (56.6%)
    assert proj["total_quote_price"] == 10_000_000
    assert proj["total_input_cost"] == 4_340_000
    assert proj["expected_profit"] == 5_660_000

    proj_after_dep = record_project_deposit(proj["id"], 3_000_000, channel="BANK", bank_account_id=bank_id)
    assert proj_after_dep["remaining_amount"] == 7_000_000

    xl_quote_client = export_project_excel(proj_after_dep, proj_after_dep["items"], shop, proj_after_dep["bank_account"], internal_mode=False)
    xl_quote_internal = export_project_excel(proj_after_dep, proj_after_dep["items"], shop, proj_after_dep["bank_account"], internal_mode=True)
    assert xl_quote_client.exists() and xl_quote_internal.exists()

    proj_inv = convert_project_to_sales_invoice(proj["id"], paid_bank=7_000_000, bank_account_id=bank_id)
    assert proj_inv["final_total"] == 10_000_000
    assert proj_inv["amount_to_collect"] == 7_000_000

    # Kiểm tra tồn kho module_id giảm từ 10 xuống 6
    mod_prod = [p for p in list_products(search="MOD-ESP32") if p["id"] == module_id][0]
    assert mod_prod["stock_qty"] == 6

    # 6. Chi phí vận hành & Báo cáo Lãi lỗ Hộ kinh doanh
    create_cashbook_voucher({"tx_type": "EXPENSE", "channel": "CASH", "amount": 1_500_000, "description": "Tiền điện & Internet cửa hàng"})
    today = proj_inv["invoice_date"][:10]
    rep = get_business_report(today, today)
    assert rep["net_revenue"] == 37_600_000
    assert rep["operating_expense"] == 1_500_000
    xl_rep = export_business_report_excel(rep, [sales_inv, proj_inv], [], shop, today, today)
    assert xl_rep.exists()

    # 7. Kiểm tra Huỷ đơn hoàn kho IMEI
    cancel_sales_invoice(sales_inv["id"])
    assert len(list_imeis(product_id=iphone_id, status="IN_STOCK")) == 2


def test_pyside6_main_window_offscreen(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    assert "Thành Lương Mobile" in win.windowTitle()

    # Duyệt qua tất cả 9 trang và thử chế độ Ẩn/Hiện giá vốn F9
    for idx in range(win.stack.count()):
        win.switch_page(idx)
    win.toggle_cost_visibility()
    assert win.hide_cost_mode is True
    win.toggle_cost_visibility()
    assert win.hide_cost_mode is False
    win.close()
    assert app is not None

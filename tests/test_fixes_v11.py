"""Kiểm thử hồi quy cho các lỗi nhập/xuất và thao tác đã sửa ở bản 1.1."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from tests.test_full_system import isolated_env  # noqa: F401


def _product(**extra):
    from app.services.product_service import get_product, save_product

    data = {"sku": "SP-A", "name": "Cáp sạc", "tracking_type": "QUANTITY", "cost_price": 10_000, "retail_price": 30_000, **extra}
    return get_product(save_product(data))


def test_zero_min_stock_and_stock_survive_edit(isolated_env: Path) -> None:
    from app.services.product_service import get_product, save_product

    prod = _product(stock_qty=7, min_stock_qty=0, warranty_months=0)
    save_product({**prod, "name": "Cáp sạc nhanh", "stock_qty": 0})
    after = get_product(prod["id"])
    assert (after["min_stock_qty"], after["warranty_months"], after["stock_qty"]) == (0, 0, 7)
    with pytest.raises(ValueError, match="SKU"):
        save_product({"sku": "SP-A", "name": "Trùng mã"})


def test_purchase_partner_names_validation_and_cancel(isolated_env: Path) -> None:
    from app.services.finance_service import get_fund_balances
    from app.services.partner_service import delete_supplier, get_supplier, save_supplier
    from app.services.product_service import get_product
    from app.services.purchase_service import cancel_purchase_invoice, create_purchase_invoice
    from app.services.settings_service import get_shop_settings
    from app.utils.printer_engine import render_purchase_invoice_html

    prod = _product()
    sid = save_supplier({"name": "công ty minh anh", "contact_person": "trần văn bình", "phone": "0909111222"})
    line = {"product_id": prod["id"], "quantity": 10, "unit_cost": 12_000}

    with pytest.raises(ValueError, match="lớn hơn"):
        create_purchase_invoice({"supplier_id": sid, "paid_cash": 120_000, "paid_bank": 50_000, "items": [line]})
    with pytest.raises(ValueError, match="Nhà cung cấp"):
        create_purchase_invoice({"items": [line]})

    inv = create_purchase_invoice({"supplier_id": sid, "seller_name": "lê thị hoa", "paid_cash": 20_000, "items": [line]})
    assert (inv["supplier_name"], inv["seller_name"]) == ("Công Ty Minh Anh", "Lê Thị Hoa")
    page = render_purchase_invoice_html(inv, inv["items"], get_shop_settings())
    assert "Công Ty Minh Anh" in page and "Lê Thị Hoa" in page and "0909 111 222" in page

    with pytest.raises(ValueError):
        delete_supplier(sid)

    cancel_purchase_invoice(inv["id"])
    assert get_product(prod["id"])["stock_qty"] == 0
    assert get_supplier(sid)["debt_balance"] == 0
    assert get_fund_balances()["cash_balance"] == 0
    with pytest.raises(ValueError):
        cancel_purchase_invoice(inv["id"])


def test_sales_guards(isolated_env: Path) -> None:
    from app.services.product_service import get_product
    from app.services.sales_service import _calc_warranty_expire, create_sales_invoice

    prod = _product(stock_qty=3)
    line = {"product_id": prod["id"], "quantity": 2, "unit_price": 30_000}
    with pytest.raises(ValueError, match="không đủ tồn"):
        create_sales_invoice({"items": [line, line], "paid_cash": 120_000})
    with pytest.raises(ValueError, match="ghi nợ"):
        create_sales_invoice({"items": [line]})
    assert get_product(prod["id"])["stock_qty"] == 3
    assert _calc_warranty_expire("2026-01-31", 1) == "2026-02-28"
    assert _calc_warranty_expire("2026-12-04", 12) == "2027-12-04"


def test_excel_import_text_numbers(isolated_env: Path, tmp_path: Path) -> None:
    from app.utils.excel_engine import import_products_excel

    wb = openpyxl.Workbook()
    wb.active.append(["h"] * 14)
    wb.active.append(["A1", "", "Hàng A", "", "", "", "", "1.200.000 ₫", 1500000, None, None, 5, 0])
    path = tmp_path / "in.xlsx"
    wb.save(path)
    row = import_products_excel(path)[0]
    assert (row["cost_price"], row["warranty_months"], row["stock_qty"]) == (1_200_000, 0, 5)


def test_enter_moves_to_next_field_and_edit_dialog_keeps_zero(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from app.ui.dialogs.partner_dialogs import SupplierDialog
    from app.ui.main_window import MainWindow
    from app.ui.views.products_view import ProductEditorDialog

    app = QApplication.instance() or QApplication([])
    win = MainWindow()

    def press_enter_through(widgets) -> None:
        widgets[0].setFocus()
        app.processEvents()
        for expected in widgets[1:]:
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Return)
            app.processEvents()
            assert QApplication.focusWidget() is expected

    dlg = SupplierDialog(parent=win)
    dlg.show()
    dlg.activateWindow()
    press_enter_through([dlg.inp_name, dlg.inp_contact, dlg.inp_phone, dlg.inp_addr])
    assert dlg.isVisible()
    dlg.close()

    prod = _product(min_stock_qty=0)
    editor = ProductEditorDialog(product=prod, parent=win)
    editor.show()
    editor.activateWindow()
    assert editor.spn_min_stock.value() == 0
    press_enter_through([editor.inp_sku, editor.inp_barcode, editor.inp_name, editor.cmb_cat, editor.inp_brand])
    assert editor.isVisible()
    editor.close()

    win.show()
    win.activateWindow()
    win.switch_page(4)
    view = win.view_purchase
    press_enter_through([view.cmb_prod, view.spn_qty, view.spn_unit_cost, view.spn_sell_update])
    press_enter_through([view.inp_seller_name, view.inp_seller_phone, view.spn_ship, view.spn_disc])
    win.close()


def test_date_filter_ranges_and_list_filters(isolated_env: Path) -> None:
    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QApplication

    from app.services.finance_service import list_cashbook_transactions
    from app.services.product_service import list_imeis
    from app.services.project_service import list_projects
    from app.services.repair_service import list_repair_tickets
    from app.ui.widgets.date_filter import DateFilter

    app = QApplication.instance() or QApplication([])
    flt = DateFilter()
    assert flt.date_range() == ("", "")
    flt.dt_from.setDate(QDate(2024, 2, 15))
    expected = {
        "DAY": ("2024-02-15", "2024-02-15"),
        "MONTH": ("2024-02-01", "2024-02-29"),
        "YEAR": ("2024-01-01", "2024-12-31"),
    }
    for mode, result in expected.items():
        flt.cmb_mode.setCurrentIndex(flt.cmb_mode.findData(mode))
        assert flt.date_range() == result
    flt.cmb_mode.setCurrentIndex(flt.cmb_mode.findData("RANGE"))
    flt.dt_to.setDate(QDate(2024, 1, 10))
    assert flt.date_range() == ("2024-01-10", "2024-02-15")

    # Câu truy vấn lọc ngày chạy được trên mọi danh sách
    for func in (list_repair_tickets, list_projects, list_imeis, list_cashbook_transactions):
        assert func(date_from="1990-01-01", date_to="1990-01-02") == []
    assert list_cashbook_transactions(search="khong-co-giao-dich-nay") == []


def test_electronics_catalog_is_additive_and_repeatable(isolated_env: Path) -> None:
    from app.database.electronics_catalog import CATALOG, add_electronics_catalog
    from app.services.product_service import list_categories, list_products

    before = len(list_products())
    first = add_electronics_catalog()
    total = sum(len(items) for _, _, items in CATALOG)
    assert first == {"categories": len(CATALOG), "products": total}
    assert add_electronics_catalog() == {"categories": 0, "products": 0}
    assert len(list_products()) == before + total
    added = [p for p in list_products() if p["sku"].startswith("TV-")]
    assert added and all(p["stock_qty"] == 0 and p["retail_price"] == 0 for p in added)
    assert list_products(low_stock_only=True) == [] or all(p not in added for p in list_products(low_stock_only=True))
    codes = {c["code"] for c in list_categories()}
    assert {code for code, _, _ in CATALOG} <= codes


def test_list_export_buttons_and_layout(isolated_env: Path) -> None:
    import openpyxl
    from PySide6.QtWidgets import QApplication, QTabWidget

    from app.database.mock_data import seed_mock_data
    from app.ui.main_window import MainWindow
    from app.ui.widgets.export_button import ExportButton, table_sheet
    from app.utils.excel_engine import export_table_excel

    app = QApplication.instance() or QApplication([])
    seed_mock_data()
    window = MainWindow()
    window.resize(1280, 760)
    window.show()
    for index in range(window.stack.count()):
        window.switch_page(index)
        tabs = window.views[index].findChildren(QTabWidget)
        for tab in range(tabs[0].count() if tabs else 1):
            if tabs:
                tabs[0].setCurrentIndex(tab)
            app.processEvents()
            overflow = window.stack.widget(index).horizontalScrollBar().maximum()
            assert overflow == 0, (index, tab, overflow)

    # Mọi nút xuất đều đọc được bảng và ghi ra file mở được
    buttons = window.findChildren(ExportButton)
    assert len(buttons) == 11
    for number, button in enumerate(buttons):
        window.switch_page(next(i for i, v in enumerate(window.views) if v.isAncestorOf(button)))
        sheets = [table_sheet(button.table)] + ([button.extra()] if button.extra else [])
        out = export_table_excel(button.title, sheets, "Shop", output_path=isolated_env / f"{number}.xlsx")
        book = openpyxl.load_workbook(out)
        assert len(book.sheetnames) == len(sheets)
        assert "ID" not in sheets[0][1] and "Xoá" not in sheets[0][1]

    sample = export_table_excel(
        "Thử", [("A", ["Tiền", "SĐT", "SL", "Chữ"], [["1.200.000 ₫", "0909 111 222", "3", "=1+1"]])],
        "Shop", output_path=isolated_env / "sample.xlsx",
    )
    row = next(openpyxl.load_workbook(sample).active.iter_rows(min_row=5, max_row=5))
    assert [c.value for c in row] == [1200000, "0909 111 222", 3, "=1+1"]
    assert row[3].data_type == "s"
    window.close()


def test_login_requires_own_password(isolated_env: Path) -> None:
    from app.database.schema import init_db
    from app.services.auth_service import (
        authenticate,
        change_password,
        create_owner_account,
        needs_account_setup,
    )

    assert needs_account_setup()
    assert authenticate("admin", "123456") is None
    with pytest.raises(ValueError):
        create_owner_account("chu", "Chủ", "123456")
    with pytest.raises(ValueError):
        create_owner_account("chu", "Chủ", "abc")
    user = create_owner_account("Chu", "Chủ shop", "mat-khau-1")
    init_db()  # không được tạo lại tài khoản admin mặc định
    assert authenticate("admin", "123456") is None and not needs_account_setup()
    assert authenticate("chu", "sai-mat-khau") is None
    with pytest.raises(ValueError):
        change_password(user["id"], "sai-mat-khau", "mat-khau-2")
    change_password(user["id"], "mat-khau-1", "mat-khau-2")
    assert authenticate("chu", "mat-khau-1") is None and authenticate("chu", "mat-khau-2")


def test_scheduled_backup_runs_once_and_retries_when_drive_missing(isolated_env: Path) -> None:
    from datetime import datetime

    from app.services.schedule_service import get_schedule, latest_due, run_due_backups, save_schedule

    # 2026-12-04 là Thứ Sáu
    now = datetime(2026, 12, 4, 10, 0)
    assert latest_due("weekly", 4, "09:00", now) == datetime(2026, 12, 4, 9, 0)
    assert latest_due("weekly", 4, "11:00", now) == datetime(2026, 11, 27, 11, 0)
    assert latest_due("monthly", 1, "18:00", now) == datetime(2026, 12, 1, 18, 0)
    assert latest_due("monthly", 15, "18:00", datetime(2027, 1, 3)) == datetime(2026, 12, 15, 18, 0)

    assert run_due_backups(now) == []  # chưa đặt lịch
    drive = isolated_env / "o_khac"
    with pytest.raises(ValueError):
        save_schedule({"backup_dest": str(drive)}, now)
    drive.mkdir()
    save_schedule({"backup_dest": str(drive), "weekly_day": "0", "monthly_day": "10"}, now)
    assert run_due_backups(now) == []

    later = datetime(2026, 12, 11, 8, 0)  # đã qua cả mốc tuần (07/12) và mốc tháng (10/12)
    away = isolated_env / "rut_o"
    drive.rename(away)
    assert run_due_backups(later) == []
    assert get_schedule()["backup_error"] and not drive.exists()
    away.rename(drive)
    done = run_due_backups(later)
    assert sorted(p.parent.name for p in done) == ["hang_thang", "hang_tuan"]
    assert get_schedule()["backup_error"] == "" and run_due_backups(later) == []


def test_setup_dialog_blocks_until_complete(isolated_env: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from app.ui.dialogs.setup_dialog import SetupDialog, setup_required

    app = QApplication.instance() or QApplication([])
    assert setup_required()
    dialog = SetupDialog()
    dialog.inp_phone.clear()
    dialog._submit()
    assert setup_required() and dialog.lbl_error.text()

    drive = isolated_env / "o_khac"
    drive.mkdir()
    dialog.inp_name.setText("Cửa hàng A")
    dialog.inp_phone.setText("0909111222")
    dialog.inp_address.setText("1 Đường B")
    dialog.cmb_bank.setCurrentIndex(1)
    dialog.inp_account.setText("0123456789")
    dialog.inp_holder.setText("nguyen van a")
    dialog.schedule_form.inp_dest.setText(str(drive))
    dialog._submit()
    assert setup_required()  # chưa đánh dấu xác nhận
    dialog.chk_confirm.setChecked(True)
    dialog._submit()
    assert dialog.lbl_error.text() == "" or not setup_required()
    assert not setup_required()
    app.processEvents()


def test_printer_paper_detection_and_test_page(isolated_env: Path) -> None:
    from PySide6.QtGui import QPageLayout
    from PySide6.QtPrintSupport import QPrinter
    from PySide6.QtWidgets import QApplication

    from app.services.printer_service import (
        paper_from_width,
        print_test_page,
        probe_printer,
        recommend_paper,
    )

    app = QApplication.instance() or QApplication([])
    assert [paper_from_width(w) for w in (58, 80, 148, 210, 0)] == ["K58", "K80", "A5", "A4", ""]
    assert recommend_paper(210, "XP-58 Printer") == "K58"
    assert recommend_paper(210, "EPSON TM-T82 Receipt") == "K80"
    assert recommend_paper(210, "HP LaserJet 1580") == "A4"
    assert recommend_paper(72, "Generic") == "K80"
    assert probe_printer("may-in-khong-ton-tai") is None

    for paper, width_mm in (("K80", 80), ("K58", 58), ("A4", 210)):
        out = isolated_env / f"{paper}.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(out))
        assert print_test_page(printer, paper, "Shop")
        assert out.stat().st_size > 500
        assert abs(printer.pageLayout().fullRect(QPageLayout.Unit.Millimeter).width() - width_mm) < 2
    app.processEvents()


def test_edit_and_delete_rules(isolated_env: Path) -> None:
    from app.database.connection import get_connection
    from app.database.schema import init_db
    from app.services.finance_service import create_cashbook_voucher, delete_cashbook_voucher
    from app.services.product_service import (
        add_imei_direct, delete_category, delete_imei, get_product, list_categories,
        list_imeis, save_category, save_product, update_imei,
    )
    from app.services.project_service import delete_project, record_project_deposit, save_project
    from app.services.repair_service import delete_repair_ticket, list_repair_tickets, save_repair_ticket
    from app.services.settings_service import delete_bank_account, get_bank_account, save_bank_account

    def scalar(sql):
        with get_connection() as conn:
            return conn.execute(sql).fetchone()[0]

    # Danh mục: sửa được, còn hàng thì chặn xoá, xoá rồi không tự hiện lại
    cat = save_category("Nhóm thử", "DM-THU")
    save_category("Nhóm đã sửa", "DM-THU", "", cat)
    with pytest.raises(ValueError):
        save_category("Trùng mã", "DM-THU")
    pid = save_product({"name": "Máy thử", "tracking_type": "IMEI", "category_id": cat})
    with pytest.raises(ValueError):
        delete_category(cat)
    default_cat = next(c for c in list_categories() if c["code"] == "DM-VT")
    delete_category(default_cat["id"])
    init_db()
    assert "DM-VT" not in {c["code"] for c in list_categories()}

    imei_id = add_imei_direct({"product_id": pid, "imei_1": "111"})
    add_imei_direct({"product_id": pid, "imei_1": "222"})
    with pytest.raises(ValueError):
        update_imei(imei_id, {"imei_1": "222"})
    update_imei(imei_id, {"imei_1": "333", "warranty_months": 0})
    assert {i["imei_1"] for i in list_imeis(product_id=pid)} == {"333", "222"}
    delete_imei(imei_id)
    assert get_product(pid)["stock_qty"] == 1

    bank = save_bank_account({"bank_code": "MB", "bank_bin": "970422", "account_number": "999999", "account_holder": "A"})
    voucher = create_cashbook_voucher({"tx_type": "EXPENSE", "channel": "BANK", "bank_account_id": bank, "amount": 500})
    assert get_bank_account(bank)["current_balance"] == -500
    assert delete_bank_account(bank) == "DEACTIVATED" and get_bank_account(bank)["is_active"] == 0
    delete_cashbook_voucher(voucher)
    assert get_bank_account(bank)["current_balance"] == 0
    assert delete_bank_account(bank) == "DELETED"

    data = {"customer_name": "K", "device_model": "M", "problem_desc": "hỏng", "labor_fee": 300, "paid_amount": 200}
    ticket = save_repair_ticket(data)
    with pytest.raises(ValueError):
        save_repair_ticket({**data, "id": ticket["id"], "paid_amount": 100})
    auto_tx = scalar("SELECT id FROM cashbook_transactions WHERE reference_type = 'REPAIR_TICKET'")
    with pytest.raises(ValueError):
        delete_cashbook_voucher(auto_tx)
    delete_repair_ticket(ticket["id"])
    assert list_repair_tickets() == [] and scalar("SELECT COUNT(*) FROM cashbook_transactions") == 0

    quote = {"project_name": "Gói thử", "items": [{"item_name": "x", "quantity": 1, "sell_unit_price": 1000}]}
    first = save_project(quote)
    delete_project(first["id"])
    second = save_project(quote)
    record_project_deposit(second["id"], 100, channel="CASH")
    with pytest.raises(ValueError):
        delete_project(second["id"])

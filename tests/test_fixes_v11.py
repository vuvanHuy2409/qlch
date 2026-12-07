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
    from app.services.partner_service import get_supplier, save_supplier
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
    assert "Công Ty Minh Anh" in page and "Lê Thị Hoa" in page and "0909.111.222" in page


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


def test_list_export_buttons_and_layout(isolated_env: Path) -> None:
    import openpyxl
    from PySide6.QtWidgets import QApplication, QTabWidget

    from app.database.schema import init_db
    from app.services.partner_service import save_customer, save_supplier
    from app.services.sales_service import create_sales_invoice
    from app.ui.main_window import MainWindow
    from app.ui.widgets.export_button import ExportButton, table_sheet
    from app.utils.excel_engine import export_table_excel

    app = QApplication.instance() or QApplication([])
    # Dữ liệu tối thiểu, có chữ dài để kiểm tra bố cục không tràn
    init_db()
    long_name = "Công ty Thiết bị Điện tử và Tự động hoá Minh Khang Hà Nội"
    save_supplier({"name": long_name, "phone": "0936555777"})
    save_customer({"full_name": long_name, "phone": "0979888999"})
    product = _product(stock_qty=5)
    create_sales_invoice({"items": [{"product_id": product["id"], "item_name": long_name, "quantity": 1, "unit_price": 30_000}],
                          "customer_name": long_name, "paid_cash": 30_000})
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
    delete_cashbook_voucher(voucher)
    assert get_bank_account(bank)["current_balance"] == 0
    delete_bank_account(bank)
    assert get_bank_account(bank) is None

    data = {"customer_name": "K", "device_model": "M", "problem_desc": "hỏng", "labor_fee": 300, "paid_amount": 200}
    ticket = save_repair_ticket(data)
    with pytest.raises(ValueError):
        save_repair_ticket({**data, "id": ticket["id"], "paid_amount": 100})
    auto_tx = scalar("SELECT id FROM cashbook_transactions WHERE reference_type = 'REPAIR_TICKET'")
    delete_cashbook_voucher(auto_tx)
    assert list_repair_tickets()[0]["paid_amount"] == 0
    delete_repair_ticket(ticket["id"])
    assert list_repair_tickets() == [] and scalar("SELECT COUNT(*) FROM cashbook_transactions") == 0

    quote = {"project_name": "Gói thử", "items": [{"item_name": "x", "quantity": 1, "sell_unit_price": 1000}]}
    first = save_project(quote)
    delete_project(first["id"])
    second = save_project(quote)
    record_project_deposit(second["id"], 100, channel="CASH")
    delete_project(second["id"])
    assert scalar("SELECT COUNT(*) FROM cashbook_transactions") == 0

def test_number_inputs_insert_dots_while_typing(isolated_env: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit

    from app.ui.theme import make_money_spinbox
    from app.ui.widgets.number_inputs import install_phone_format
    from app.utils.text_format import clean_phone

    app = QApplication.instance() or QApplication([])
    money = make_money_spinbox()
    money.selectAll()
    QTest.keyClicks(money, "1500000")
    assert money.text() == "1.500.000 ₫" and money.value() == 1_500_000
    QTest.keyClick(money, Qt.Key.Key_Backspace)
    assert money.text() == "150.000 ₫" and money.value() == 150_000
    money.lineEdit().setCursorPosition(1)
    QTest.keyClicks(money, "2")
    assert money.value() == 1_250_000 and money.lineEdit().cursorPosition() == 3
    money.selectAll()
    QTest.keyClick(money, Qt.Key.Key_Delete)
    QTest.keyClicks(money, "70000")
    assert money.value() == 70_000

    phone = QLineEdit()
    install_phone_format(phone)
    QTest.keyClicks(phone, "0355730922")
    assert phone.text() == "0355.730.922" and clean_phone(phone.text()) == "0355730922"
    for _ in range(4):
        QTest.keyClick(phone, Qt.Key.Key_Backspace)
    assert phone.text() == "0355.73"
    app.processEvents()


def test_error_log_separates_blocked_actions_from_failures(isolated_env: Path) -> None:
    import sqlite3

    from app.utils.error_log import describe_error, log_path, write_log

    write_log("Không thể xoá", "Phiếu thuộc\nphiếu nhập", ValueError("x"))
    try:
        raise sqlite3.OperationalError("database is locked")
    except sqlite3.OperationalError as exc:
        assert "đang bận" in describe_error(exc)
        write_log("Lỗi lưu", str(exc), exc)
    text = log_path().read_text(encoding="utf-8")
    assert "[CHẶN] Không thể xoá: Phiếu thuộc phiếu nhập\n" in text
    assert "[LỖI] Lỗi lưu: database is locked" in text and "Traceback" in text
    assert text.count("Traceback") == 1


def test_login_prefills_username_and_focuses_password(isolated_env: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.auth_service import create_owner_account
    from app.ui.dialogs.login_dialog import LoginDialog

    app = QApplication.instance() or QApplication([])
    init_db()
    create_owner_account("chuquan", "Chủ Quán", "matkhau88")
    dialog = LoginDialog()
    assert dialog.inp_username.text() == "chuquan"
    assert dialog.focusWidget() is dialog.inp_password
    dialog.inp_password.setText("matkhau88")
    dialog._submit()
    assert dialog.user and dialog.user["username"] == "chuquan"
    app.processEvents()


def test_sync_schema_adds_missing_columns_and_keeps_data(isolated_env: Path) -> None:
    from app.config import PathManager
    from app.database.connection import get_connection, transaction
    from app.database.schema import init_db, sync_schema

    init_db()
    with transaction() as conn:
        for sql in ("DROP INDEX idx_products_barcode", "ALTER TABLE products DROP COLUMN barcode",
                    "ALTER TABLE products DROP COLUMN min_stock_qty", "ALTER TABLE products DROP COLUMN created_at"):
            conn.execute(sql)
        conn.execute("INSERT INTO products (sku, name) VALUES ('CU', 'Hàng cũ')")
    init_db()
    with get_connection() as conn:
        conn.execute("INSERT INTO products (sku, name) VALUES ('MOI', 'Hàng mới')")
        rows = {r["sku"]: dict(r) for r in conn.execute("SELECT * FROM products")}
    assert rows["CU"]["name"] == "Hàng cũ" and rows["CU"]["barcode"] == "" and rows["CU"]["min_stock_qty"] == 2
    assert rows["CU"]["created_at"] and rows["MOI"]["created_at"]
    assert list(PathManager.load().backup_path.glob("truoc_dong_bo_*.db"))
    assert sync_schema() == []


def test_hard_delete_purchase_and_payment_vouchers(isolated_env: Path) -> None:
    from app.database.connection import get_connection, transaction
    from app.database.schema import init_db
    from app.services.finance_service import delete_cashbook_voucher
    from app.services.partner_service import delete_supplier, get_supplier, pay_supplier_debt, save_supplier
    from app.services.product_service import get_product, save_product
    from app.services.purchase_service import (
        create_purchase_invoice, delete_purchase_invoice, get_purchase_invoice_detail, list_purchase_invoices,
    )

    def one(sql):
        with get_connection() as conn:
            return conn.execute(sql).fetchone()[0]

    init_db()
    sid = save_supplier({"name": "Đại Phát"})
    pid = save_product({"name": "Cáp"})
    line = [{"product_id": pid, "quantity": 10, "unit_cost": 100}]
    inv = create_purchase_invoice({"supplier_id": sid, "items": line, "paid_cash": 400})

    delete_cashbook_voucher(one("SELECT id FROM cashbook_transactions"))
    after = get_purchase_invoice_detail(inv["id"])
    assert after["paid_total"] == 0 and after["debt_amount"] == 1000 and get_supplier(sid)["debt_balance"] == 1000

    pay_supplier_debt(sid, 300)
    delete_cashbook_voucher(one("SELECT id FROM cashbook_transactions"))
    assert get_supplier(sid)["debt_balance"] == 1000

    # Đã bán bớt vẫn xoá được
    with transaction() as conn:
        conn.execute("UPDATE products SET stock_qty = 3 WHERE id = ?", (pid,))
    delete_purchase_invoice(inv["id"])
    assert list_purchase_invoices() == [] and get_product(pid)["stock_qty"] == 0
    assert get_supplier(sid)["debt_balance"] == 0 and one("SELECT COUNT(*) FROM purchase_items") == 0

    create_purchase_invoice({"supplier_id": sid, "items": line})
    delete_supplier(sid)
    assert get_supplier(sid) is None and list_purchase_invoices()[0]["seller_name"] == "Đại Phát"


def test_sku_follows_category_code(isolated_env: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.product_service import delete_product, get_product, save_category, save_product
    from app.ui.views.products_view import ProductEditorDialog

    app = QApplication.instance() or QApplication([])
    init_db()
    with pytest.raises(ValueError, match="Mã danh mục"):
        save_category("Thiếu mã")
    cat = save_category("Củ sạc", "cs")
    other = save_category("Cáp", "CAP")

    def make(name, category):
        pid = save_product({"name": name, "category_id": category})
        return pid, get_product(pid)["sku"]

    first, second = make("A", cat), make("B", cat)
    assert (first[1], second[1], make("C", other)[1]) == ("CS-1", "CS-2", "CAP-1")
    delete_product(first[0])
    assert make("D", cat)[1] == "CS-3"

    dialog = ProductEditorDialog()
    dialog.cmb_cat.setCurrentIndex(dialog.cmb_cat.findData(cat))
    assert dialog.inp_sku.text() == "CS-4" and dialog.inp_sku.isReadOnly()
    dialog.inp_name.setText("E")
    dialog._save()
    assert get_product(dialog.saved_id)["sku"] == "CS-4"
    editing = ProductEditorDialog(get_product(second[0]))
    editing.cmb_cat.setCurrentIndex(editing.cmb_cat.findData(other))
    editing._save()
    assert get_product(second[0])["sku"] == "CS-2"
    app.processEvents()


def test_pos_suggests_existing_customers(isolated_env: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.partner_service import list_customers, save_customer
    from app.ui.views.pos_sales_view import PosSalesView

    app = QApplication.instance() or QApplication([])
    init_db()
    cid = save_customer({"full_name": "Nguyễn Văn Quân", "phone": "0355730922"})
    view = PosSalesView()
    view.show()
    by_name, by_phone = view.cust_completers
    for completer, typed in ((by_name, "quan"), (by_name, "Quân"), (by_phone, "0355.7"), (by_phone, "730.9")):
        completer.setCompletionPrefix(typed)
        assert completer.completionCount() == 1, typed

    by_name.setCompletionPrefix("quan")
    index = by_name.completionModel().index(0, 0)
    assert by_name.pathFromIndex(index) == "Nguyễn Văn Quân"
    by_name.activated[type(index)].emit(index)
    app.processEvents()
    assert view.inp_cust_name.text() == "Nguyễn Văn Quân" and view.inp_cust_phone.text() == "0355.730.922"
    assert view._picked_customer_id() == cid
    view.inp_cust_name.setText("Người khác")
    assert view._picked_customer_id() is None
    assert len([c for c in list_customers() if c["code"] != "KH0000"]) == 1
    view.close()


def test_form_fields_suggest_values_from_database(isolated_env: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.partner_service import save_customer
    from app.services.repair_service import save_repair_ticket
    from app.services.suggestion_service import SOURCES, suggestion_values
    from app.ui.views.repairs_warranty_view import RepairsWarrantyView

    app = QApplication.instance() or QApplication([])
    init_db()
    for kind in SOURCES:
        suggestion_values(kind)  # mọi bảng/cột khai báo đều phải tồn tại
    base = {"customer_name": "K", "problem_desc": "Vỡ màn"}
    for device in ("iPhone 13", "iPhone 13", "Galaxy S24"):
        save_repair_ticket({**base, "device_model": device})
    assert suggestion_values("device_model")[0] == "iPhone 13"
    assert suggestion_values("problem_desc") == ["Vỡ màn"]

    save_customer({"full_name": "Trần Bình", "phone": "0909111222"})
    view = RepairsWarrantyView()
    assert view.inp_device.completer().model().rowCount() == 2
    by_name = view.cust_completers[0]
    by_name.setCompletionPrefix("binh")
    assert by_name.completionCount() == 1
    app.processEvents()


def test_pos_find_and_quick_add_customer(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.partner_service import list_customers, save_customer
    from app.ui.dialogs.partner_dialogs import CustomerDialog
    from app.ui.views.pos_sales_view import PosSalesView

    app = QApplication.instance() or QApplication([])
    init_db()
    save_customer({"full_name": "Trần Bình", "phone": "0909111222"})
    view = PosSalesView()
    for typed in ("0909111", "binh"):
        view.inp_cust_name.clear()
        view.inp_cust_find.setText(typed)
        view._pick_first_match()
        assert view.inp_cust_name.text() == "Trần Bình" and view.inp_cust_find.text() == ""

    def fill_and_save(dialog):
        assert dialog.inp_phone.text() == "0355.730.922"  # điền sẵn từ ô tìm
        dialog.inp_name.setText("Lê Hoa")
        dialog._save()
        return 1

    monkeypatch.setattr(CustomerDialog, "exec", fill_and_save)
    view.inp_cust_name.clear()
    view.inp_cust_phone.clear()
    view.inp_cust_find.setText("0355730922")
    view._quick_add_customer()
    assert view.inp_cust_name.text() == "Lê Hoa" and view._picked_customer_id()
    assert any(c["phone"] == "0355730922" for c in list_customers())
    app.processEvents()


def test_pos_finds_products_by_name_or_code(isolated_env: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.product_service import save_product
    from app.ui.views.pos_sales_view import PosSalesView

    app = QApplication.instance() or QApplication([])
    init_db()
    pid = save_product({"name": "Củ sạc nhanh", "sku": "CS-9", "retail_price": 50_000, "stock_qty": 5})
    view = PosSalesView()
    save_product({"name": "Cáp sạc", "sku": "CAP-1", "retail_price": 30_000, "stock_qty": 2})
    # Gõ từ khoá (có hoặc không dấu) rồi Enter: lọc danh sách, chưa thêm vào đơn
    for typed, expect in (("cu sac", 1), ("Củ sạc", 1), ("sac", 2)):
        view.inp_search.setText(typed)
        view._on_search_enter()
        assert view.tbl_catalog.rowCount() == expect, typed
        assert view.cart == [] and view.inp_search.text() == typed
    # Chọn dòng trong danh sách rồi Enter để bán
    view.inp_search.setText("cu sac")
    view._on_search_enter()
    view._sell_selected_catalog_row()
    # Quét đúng mã SKU / mã vạch thì đưa thẳng vào đơn
    for _ in range(2):
        view.inp_search.setText("CS-9")
        view._on_search_enter()
        assert view.inp_search.text() == ""
    assert len(view.cart) == 1 and view.cart[0]["product_id"] == pid and view.cart[0]["quantity"] == 3

    quick = view.quick_completer
    quick.setCompletionPrefix("sac nhanh")
    index = quick.completionModel().index(0, 0)
    quick.activated[type(index)].emit(index)
    app.processEvents()
    assert view.cart[0]["quantity"] == 4 and view.inp_quick_name.text() == ""
    view.close()


def test_warranty_list_includes_sales_and_manual_devices(isolated_env: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.sales_service import (
        add_warranty_device, create_sales_invoice, lookup_warranty_records, remove_warranty_record,
    )
    from app.ui.views.repairs_warranty_view import RepairsWarrantyView

    app = QApplication.instance() or QApplication([])
    init_db()
    item = {"item_name": "Loa", "quantity": 1, "unit_price": 100, "warranty_months": 3}
    create_sales_invoice({"items": [item, {**item, "item_name": "Dây", "warranty_months": 0}], "paid_cash": 200})
    add_warranty_device({"item_name": "iPhone cũ", "customer_phone": "0355.730.922", "start_date": "2026-01-31",
                         "warranty_months": 1})
    with pytest.raises(ValueError, match="NĂM"):
        add_warranty_device({"item_name": "x", "start_date": "31/12/2026", "warranty_months": 1})
    rows = lookup_warranty_records()
    assert {r["item_name"] for r in rows} == {"Loa", "iPhone cũ"}
    assert [r["item_name"] for r in lookup_warranty_records("0355.730")] == ["iPhone cũ"]

    view = RepairsWarrantyView()
    assert view.tbl_warranty.rowCount() == 2
    for r in rows:
        remove_warranty_record(r["sales_item_id"], r["device_id"])
    assert lookup_warranty_records() == []
    app.processEvents()


def test_double_click_copies_table_cell(isolated_env: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem

    from app.ui.widgets.enter_navigation import install_input_helpers

    app = QApplication.instance() or QApplication([])
    install_input_helpers(app)
    table = QTableWidget(1, 2)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    for col, value in enumerate(("PC-001", "Quân (0355.730.922)")):
        table.setItem(0, col, QTableWidgetItem(value))
    table.resize(500, 200)
    table.show()
    app.processEvents()
    for col, expected in ((0, "PC-001"), (1, "Quân (0355730922)")):
        point = table.visualItemRect(table.item(0, col)).center()
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
        assert app.clipboard().text() == expected
    table.close()


def test_upgrade_moves_data_out_of_app_folder_once(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sqlite3

    from app import config

    app_dir, home = isolated_env / "ban_cu", isolated_env / "home"
    old = app_dir / "storage"
    cfg = config.StoragePathsConfig(str(old / "data"), str(old / "exports"), str(isolated_env / "usb"))
    cfg.ensure_directories()
    (app_dir / "ThanhLuongMobile.exe").write_text("x")
    with sqlite3.connect(cfg.db_file_path) as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("INSERT INTO t VALUES ('giữ nguyên')")
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config.Path, "home", classmethod(lambda cls: home))

    moved = config.move_data_out_of_app_folder(cfg)
    assert moved.data_path == (home / "Documents" / "ThanhLuongMobile" / "data").resolve()
    assert moved.backup_path == cfg.backup_path  # thư mục người dùng tự chọn được giữ
    with sqlite3.connect(moved.db_file_path) as conn:
        assert conn.execute("SELECT v FROM t").fetchone()[0] == "giữ nguyên"
    assert cfg.db_file_path.exists()
    assert config.move_data_out_of_app_folder(cfg) is cfg  # đã có dữ liệu mới thì không ghi đè


def test_upgrade_backs_up_once_when_schema_changes(isolated_env: Path) -> None:
    from app.config import PathManager
    from app.database.connection import get_connection, transaction
    from app.database.schema import init_db

    def backups():
        return list(PathManager.load().backup_path.glob("truoc_dong_bo_*.db"))

    init_db()
    init_db()
    assert backups() == []
    with transaction() as conn:
        conn.execute("DROP TABLE warranty_devices")
        conn.execute("PRAGMA user_version = 1")  # CSDL do bản cũ tạo
    init_db()
    assert len(backups()) == 1
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM warranty_devices").fetchone()[0] == 0


def test_click_on_empty_field_shows_suggestions(isolated_env: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from app.database.schema import init_db
    from app.services.partner_service import save_customer
    from app.services.suggestion_service import SOURCES, suggestion_values
    from app.ui.views.invoices_history_view import InvoicesHistoryView
    from app.ui.views.partners_finance_view import PartnersFinanceView
    from app.ui.widgets.enter_navigation import install_input_helpers

    app = QApplication.instance() or QApplication([])
    install_input_helpers(app)
    init_db()
    for kind in SOURCES:
        suggestion_values(kind)
    save_customer({"full_name": "Trần Bình", "phone": "0909111222"})
    InvoicesHistoryView()
    view = PartnersFinanceView()
    view.show()
    edit = view.inp_c_search
    edit.show()
    QTest.mouseClick(edit, Qt.MouseButton.LeftButton)
    for _ in range(3):
        app.processEvents()
    completer = edit.completer()
    assert completer.completionCount() >= 2
    assert completer.popup().isVisibleTo(completer.popup().parentWidget()) or completer.popup().isVisible()
    completer.popup().hide()
    view.close()


def test_search_ignores_accents_everywhere(isolated_env: Path) -> None:
    from PySide6.QtWidgets import QApplication, QLineEdit

    from app.database.schema import init_db
    from app.services.partner_service import list_customers, list_suppliers, save_customer, save_supplier
    from app.services.product_service import list_products, save_product
    from app.services.repair_service import list_repair_tickets, save_repair_ticket
    from app.ui.widgets.suggest import attach_suggestions

    app = QApplication.instance() or QApplication([])
    init_db()
    save_customer({"full_name": "Nguyễn Đức Quân", "phone": "0355730922"})
    save_supplier({"name": "Điện Máy Hoà Phát", "phone": "0909111222"})
    save_product({"name": "Ốp lưng iPhone", "sku": "OP-1", "retail_price": 10_000})
    save_repair_ticket({"customer_name": "Trần Bình", "device_model": "Galaxy", "problem_desc": "Vỡ màn"})

    for typed in ("nguyen duc", "NGUYỄN", "quan", "0355.730"):
        assert len(list_customers(search=typed)) == 1, typed
    assert len(list_suppliers(search="dien may hoa")) == 1
    assert [p["sku"] for p in list_products(search="op lung")] == ["OP-1"]
    assert len(list_repair_tickets(search="tran binh")) == 1

    edit = QLineEdit()
    suggester = attach_suggestions(edit, "search_customer")
    assert suggester.matches("duc") == ["Nguyễn Đức Quân"]
    assert suggester.matches("0355") == ["0355730922"]
    edit.textEdited.emit("quan")
    assert suggester.shown() == ["Nguyễn Đức Quân"]
    assert suggester.completer.completionCount() == 1
    index = suggester.completer.completionModel().index(0, 0)
    assert suggester.completer.pathFromIndex(index) == "Nguyễn Đức Quân"
    app.processEvents()

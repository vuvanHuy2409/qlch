"""Màn hình Hoá đơn Nhập kho từ Nhà cung cấp & Thu mua máy cũ từ khách lẻ."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from app.services.partner_service import list_suppliers, save_supplier
from app.services.product_service import list_products
from app.services.purchase_service import (
    create_purchase_invoice,
    get_purchase_invoice_detail,
    list_purchase_invoices,
)
from app.services.settings_service import get_shop_settings, list_bank_accounts
from app.ui.theme import make_money_spinbox, open_path_in_os, show_error, show_info
from app.ui.views.products_view import ProductEditorDialog
from app.utils.excel_engine import export_purchase_invoice_excel
from app.utils.printer_engine import open_print_preview_dialog, render_purchase_invoice_html
from app.utils.vn_money import format_vnd


class PurchaseView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cart: List[Dict[str, Any]] = []
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_create_tab(), "Lập Hoá đơn Nhập hàng / Thu mua máy cũ")
        self.tabs.addTab(self._build_history_tab(), "Lịch sử Hoá đơn Nhập kho")
        root.addWidget(self.tabs)

    def _build_create_tab(self) -> QWidget:
        w = QWidget()
        split = QSplitter(Qt.Orientation.Horizontal, w)
        lay = QHBoxLayout(w)
        lay.addWidget(split)

        # Panel trái: Chọn mặt hàng + Giỏ nhập
        left = QWidget()
        l_lay = QVBoxLayout(left)

        top_bar = QHBoxLayout()
        self.cmb_prod = QComboBox()
        self.cmb_prod.setEditable(True)
        btn_new_prod = QPushButton("+ Tạo SP mới")
        btn_new_prod.clicked.connect(self._create_new_product_inline)

        self.spn_qty = QDoubleSpinBox()
        self.spn_qty.setRange(1, 100_000)
        self.spn_qty.setDecimals(0)
        self.spn_qty.setValue(1)

        self.spn_unit_cost = make_money_spinbox()
        self.spn_sell_update = make_money_spinbox()

        self.cmb_prod.currentIndexChanged.connect(self._on_prod_selected)

        btn_add_line = QPushButton("+ Đưa vào Phiếu Nhập")
        btn_add_line.setProperty("variant", "primary")
        btn_add_line.clicked.connect(self._add_to_purchase_cart)

        top_bar.addWidget(QLabel("Sản phẩm:"))
        top_bar.addWidget(self.cmb_prod, 2)
        top_bar.addWidget(btn_new_prod)
        l_lay.addLayout(top_bar)

        price_bar = QHBoxLayout()
        price_bar.addWidget(QLabel("SL:"))
        price_bar.addWidget(self.spn_qty)
        price_bar.addWidget(QLabel("Giá đầu vào:"))
        price_bar.addWidget(self.spn_unit_cost)
        price_bar.addWidget(QLabel("Cập nhật Giá bán lẻ:"))
        price_bar.addWidget(self.spn_sell_update)
        price_bar.addWidget(btn_add_line)
        l_lay.addLayout(price_bar)

        imei_bar = QHBoxLayout()
        self.inp_imeis = QLineEdit()
        self.inp_imeis.setPlaceholderText("Nếu là máy quản lý IMEI: nhập các IMEI cách nhau bằng dấu phẩy (VD: 35678901, 35678902)")
        imei_bar.addWidget(QLabel("Danh sách IMEI:"))
        imei_bar.addWidget(self.inp_imeis, 1)
        l_lay.addLayout(imei_bar)

        self.tbl_cart = QTableWidget(0, 6)
        self.tbl_cart.setHorizontalHeaderLabels(["Tên hàng hoá", "SL", "Đơn giá đầu vào", "Thành tiền", "IMEI nhập", "Xoá"])
        self.tbl_cart.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        l_lay.addWidget(self.tbl_cart, 1)

        # Panel phải: Thông tin đối tác & Thanh toán
        right = QGroupBox("Thông tin Chứng từ Nhập & Thanh toán")
        right.setMaximumWidth(400)
        form = QFormLayout(right)

        self.cmb_import_type = QComboBox()
        self.cmb_import_type.addItem("Nhập hàng từ Nhà cung cấp", "SUPPLIER")
        self.cmb_import_type.addItem("Thu mua máy cũ từ Khách lẻ (Trade-in)", "TRADE_IN")
        self.cmb_import_type.currentIndexChanged.connect(self._toggle_import_mode)

        sup_row = QHBoxLayout()
        self.cmb_supplier = QComboBox()
        btn_new_sup = QPushButton("+ NCC")
        btn_new_sup.clicked.connect(self._quick_add_supplier)
        sup_row.addWidget(self.cmb_supplier, 1)
        sup_row.addWidget(btn_new_sup)

        self.inp_seller_name = QLineEdit()
        self.inp_seller_phone = QLineEdit()
        self.inp_seller_cccd = QLineEdit()
        self.inp_seller_cccd.setPlaceholderText("Số CCCD người bán máy cũ (nếu có)")

        self.spn_ship = make_money_spinbox()
        self.spn_disc = make_money_spinbox()
        self.spn_ship.valueChanged.connect(self._recalc_summary)
        self.spn_disc.valueChanged.connect(self._recalc_summary)

        self.lbl_total = QLabel("0 ₫")
        self.lbl_total.setStyleSheet("font-size:17px; font-weight:bold; color:#0f766e;")

        self.spn_paid_cash = make_money_spinbox()
        self.spn_paid_bank = make_money_spinbox()
        self.spn_paid_cash.valueChanged.connect(self._recalc_summary)
        self.spn_paid_bank.valueChanged.connect(self._recalc_summary)

        self.cmb_bank = QComboBox()
        self.lbl_debt = QLabel("0 ₫")
        self.lbl_debt.setStyleSheet("font-weight:bold; color:#dc2626;")
        self.inp_notes = QLineEdit()

        form.addRow("Loại phiếu nhập:", self.cmb_import_type)
        form.addRow("Nhà cung cấp:", sup_row)
        form.addRow("Tên người giao/bán:", self.inp_seller_name)
        form.addRow("SĐT liên hệ:", self.inp_seller_phone)
        form.addRow("Số CCCD:", self.inp_seller_cccd)
        form.addRow("Phí vận chuyển đầu vào:", self.spn_ship)
        form.addRow("Chiết khấu NCC:", self.spn_disc)
        form.addRow("TỔNG GIÁ TRỊ NHẬP:", self.lbl_total)
        form.addRow("Chi Tiền mặt:", self.spn_paid_cash)
        form.addRow("Chi Chuyển khoản:", self.spn_paid_bank)
        form.addRow("Trừ từ TK Ngân hàng:", self.cmb_bank)
        form.addRow("Còn nợ lại NCC:", self.lbl_debt)
        form.addRow("Ghi chú:", self.inp_notes)

        btn_save_print = QPushButton("Lưu & In Hoá Đơn Nhập")
        btn_save_print.setProperty("variant", "primary")
        btn_save_print.clicked.connect(lambda: self._submit_purchase(do_print=True))

        btn_save_excel = QPushButton("Lưu & Xuất Excel")
        btn_save_excel.setProperty("variant", "success")
        btn_save_excel.clicked.connect(lambda: self._submit_purchase(do_excel=True))

        btn_save_only = QPushButton("Chỉ Lưu Phiếu Nhập")
        btn_save_only.clicked.connect(lambda: self._submit_purchase())

        form.addRow(btn_save_print)
        form.addRow(btn_save_excel)
        form.addRow(btn_save_only)

        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        return w

    def _build_history_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        bar = QHBoxLayout()
        self.inp_hist_search = QLineEdit()
        self.inp_hist_search.setPlaceholderText("Tìm theo Mã phiếu HDN, tên NCC hoặc SĐT người bán...")
        self.inp_hist_search.textChanged.connect(self._load_history)

        btn_print = QPushButton("Xem trước & In Phiếu Nhập")
        btn_print.setProperty("variant", "primary")
        btn_print.clicked.connect(self._print_selected_history)

        btn_excel = QPushButton("Xuất Excel Phiếu Nhập")
        btn_excel.setProperty("variant", "success")
        btn_excel.clicked.connect(self._excel_selected_history)

        bar.addWidget(self.inp_hist_search, 1)
        bar.addWidget(btn_print)
        bar.addWidget(btn_excel)
        lay.addLayout(bar)

        self.tbl_history = QTableWidget(0, 8)
        self.tbl_history.setHorizontalHeaderLabels(
            ["ID", "Mã Phiếu", "Ngày nhập", "Loại", "Nhà cung cấp / Người bán", "Tổng tiền nhập", "Đã chi", "Còn nợ NCC"]
        )
        self.tbl_history.setColumnHidden(0, True)
        self.tbl_history.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tbl_history.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.tbl_history)
        return w

    def refresh_data(self) -> None:
        self.products_cache = [p for p in list_products() if p["tracking_type"] != "SERVICE"]
        self.cmb_prod.blockSignals(True)
        self.cmb_prod.clear()
        for p in self.products_cache:
            self.cmb_prod.addItem(f"[{p['sku']}] {p['name']} (Tồn: {p['stock_qty']:g})", p)
        self.cmb_prod.blockSignals(False)
        self._on_prod_selected()

        self.cmb_supplier.clear()
        self.cmb_supplier.addItem("-- Chọn Nhà cung cấp --", None)
        for s in list_suppliers():
            self.cmb_supplier.addItem(f"{s['name']} ({s['phone']})", s["id"])

        self.cmb_bank.clear()
        self.cmb_bank.addItem("-- Chọn TK Ngân hàng --", None)
        for b in list_bank_accounts(active_only=True):
            self.cmb_bank.addItem(f"{b['bank_code']} - {b['account_number']} ({b['account_holder']})", b["id"])

        self._load_history()

    def _on_prod_selected(self) -> None:
        p = self.cmb_prod.currentData()
        if isinstance(p, dict):
            self.spn_unit_cost.setValue(float(p.get("cost_price", 0)))
            self.spn_sell_update.setValue(float(p.get("retail_price", 0)))

    def _toggle_import_mode(self) -> None:
        is_trade = self.cmb_import_type.currentData() == "TRADE_IN"
        self.cmb_supplier.setEnabled(not is_trade)

    def _create_new_product_inline(self) -> None:
        dlg = ProductEditorDialog(parent=self)
        if dlg.exec():
            self.refresh_data()

    def _quick_add_supplier(self) -> None:
        name, ok = QInputDialog.getText(self, "Thêm Nhà cung cấp", "Tên Nhà cung cấp (*):")
        if ok and name.strip():
            phone, _ = QInputDialog.getText(self, "SĐT Nhà cung cấp", "Số điện thoại:")
            sid = save_supplier({"name": name.strip(), "phone": phone.strip()})
            self.refresh_data()
            for i in range(self.cmb_supplier.count()):
                if self.cmb_supplier.itemData(i) == sid:
                    self.cmb_supplier.setCurrentIndex(i)
                    break

    def _add_to_purchase_cart(self) -> None:
        p = self.cmb_prod.currentData()
        if not isinstance(p, dict):
            show_info(self, "Chọn sản phẩm", "Vui lòng chọn 1 mặt hàng hợp lệ từ danh sách.")
            return
        qty = float(self.spn_qty.value())
        imeis = [x.strip() for x in self.inp_imeis.text().replace("\n", ",").split(",") if x.strip()]
        if p["tracking_type"] == "IMEI":
            if not imeis:
                show_error(self, "Thiếu IMEI", f"Sản phẩm '{p['name']}' quản lý theo IMEI. Hãy nhập danh sách IMEI.")
                return
            qty = float(len(imeis))

        self.cart.append(
            {
                "product_id": p["id"],
                "product_name": p["name"],
                "tracking_type": p["tracking_type"],
                "quantity": qty,
                "unit_cost": self.spn_unit_cost.value(),
                "retail_price_update": self.spn_sell_update.value(),
                "imeis": imeis,
            }
        )
        self.inp_imeis.clear()
        self._render_cart()

    def _render_cart(self) -> None:
        self.tbl_cart.setRowCount(len(self.cart))
        for idx, it in enumerate(self.cart):
            self.tbl_cart.setItem(idx, 0, QTableWidgetItem(it["product_name"]))
            self.tbl_cart.setItem(idx, 1, QTableWidgetItem(f"{it['quantity']:g}"))
            self.tbl_cart.setItem(idx, 2, QTableWidgetItem(format_vnd(it["unit_cost"])))
            self.tbl_cart.setItem(idx, 3, QTableWidgetItem(format_vnd(it["quantity"] * it["unit_cost"])))
            self.tbl_cart.setItem(idx, 4, QTableWidgetItem(", ".join(it["imeis"])))
            btn_rm = QPushButton("Xoá")
            btn_rm.setProperty("variant", "danger")
            btn_rm.clicked.connect(lambda _, r=idx: self._remove_row(r))
            self.tbl_cart.setCellWidget(idx, 5, btn_rm)

        subtotal = sum(x["quantity"] * x["unit_cost"] for x in self.cart)
        tot = max(0.0, subtotal + self.spn_ship.value() - self.spn_disc.value())
        self.spn_paid_cash.setValue(tot)
        self._recalc_summary()

    def _remove_row(self, idx: int) -> None:
        if 0 <= idx < len(self.cart):
            self.cart.pop(idx)
            self._render_cart()

    def _recalc_summary(self) -> None:
        subtotal = sum(x["quantity"] * x["unit_cost"] for x in self.cart)
        tot = max(0.0, subtotal + self.spn_ship.value() - self.spn_disc.value())
        paid = self.spn_paid_cash.value() + self.spn_paid_bank.value()
        debt = max(0.0, tot - paid)
        self.lbl_total.setText(format_vnd(tot))
        self.lbl_debt.setText(format_vnd(debt))

    def _submit_purchase(self, do_print: bool = False, do_excel: bool = False) -> None:
        if not self.cart:
            show_info(self, "Giỏ nhập trống", "Vui lòng thêm ít nhất 1 mặt hàng vào phiếu nhập.")
            return
        try:
            inv = create_purchase_invoice(
                {
                    "import_type": self.cmb_import_type.currentData(),
                    "supplier_id": self.cmb_supplier.currentData() if self.cmb_import_type.currentData() == "SUPPLIER" else None,
                    "seller_name": self.inp_seller_name.text(),
                    "seller_phone": self.inp_seller_phone.text(),
                    "seller_id_card": self.inp_seller_cccd.text(),
                    "shipping_fee": self.spn_ship.value(),
                    "discount_amount": self.spn_disc.value(),
                    "paid_cash": self.spn_paid_cash.value(),
                    "paid_bank": self.spn_paid_bank.value(),
                    "bank_account_id": self.cmb_bank.currentData(),
                    "notes": self.inp_notes.text(),
                    "items": self.cart,
                }
            )
            self.cart.clear()
            self.inp_seller_name.clear()
            self.inp_seller_phone.clear()
            self.inp_seller_cccd.clear()
            self.inp_notes.clear()
            self.spn_ship.setValue(0)
            self.spn_disc.setValue(0)
            self._render_cart()
            self.refresh_data()

            shop = get_shop_settings()
            if do_print:
                html_doc = render_purchase_invoice_html(inv, inv["items"], shop)
                open_print_preview_dialog(self, html_doc, paper_size="A4", default_printer_name=shop.get("default_printer_name", ""))
            elif do_excel:
                out = export_purchase_invoice_excel(inv, inv["items"], shop)
                show_info(self, "Đã lưu & Xuất Excel", f"Hoá đơn nhập {inv['invoice_code']} đã xuất tại:\n{out}")
                open_path_in_os(out.parent)
            else:
                show_info(self, "Thành công", f"Đã lưu Hoá đơn Nhập {inv['invoice_code']} và cập nhật kho!")
        except Exception as exc:
            show_error(self, "Lỗi lập Hoá đơn Nhập", str(exc))

    def _load_history(self) -> None:
        rows = list_purchase_invoices(search=self.inp_hist_search.text())
        self.tbl_history.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.tbl_history.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.tbl_history.setItem(i, 1, QTableWidgetItem(r["invoice_code"]))
            self.tbl_history.setItem(i, 2, QTableWidgetItem(r["invoice_date"]))
            self.tbl_history.setItem(i, 3, QTableWidgetItem("Thu mua lẻ" if r["import_type"] == "TRADE_IN" else "Nhập NCC"))
            self.tbl_history.setItem(i, 4, QTableWidgetItem(f"{r['seller_name']} {r['seller_phone']}".strip()))
            self.tbl_history.setItem(i, 5, QTableWidgetItem(format_vnd(r["total_amount"])))
            self.tbl_history.setItem(i, 6, QTableWidgetItem(format_vnd(r["paid_total"])))
            self.tbl_history.setItem(i, 7, QTableWidgetItem(format_vnd(r["debt_amount"])))

    def _selected_hist_id(self) -> Optional[int]:
        row = self.tbl_history.currentRow()
        if row < 0:
            return None
        it = self.tbl_history.item(row, 0)
        return int(it.text()) if it else None

    def _print_selected_history(self) -> None:
        hid = self._selected_hist_id()
        if not hid:
            show_info(self, "Chọn phiếu nhập", "Hãy chọn 1 phiếu nhập trong danh sách.")
            return
        inv = get_purchase_invoice_detail(hid)
        shop = get_shop_settings()
        html_doc = render_purchase_invoice_html(inv, inv["items"], shop)
        open_print_preview_dialog(self, html_doc, paper_size="A4", default_printer_name=shop.get("default_printer_name", ""))

    def _excel_selected_history(self) -> None:
        hid = self._selected_hist_id()
        if not hid:
            show_info(self, "Chọn phiếu nhập", "Hãy chọn 1 phiếu nhập trong danh sách.")
            return
        inv = get_purchase_invoice_detail(hid)
        shop = get_shop_settings()
        out = export_purchase_invoice_excel(inv, inv["items"], shop)
        show_info(self, "Xuất Excel thành công", f"Đã lưu file Excel tại:\n{out}")
        open_path_in_os(out.parent)

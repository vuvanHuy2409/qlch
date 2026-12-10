"""Màn hình Hoá đơn Nhập kho từ Nhà cung cấp & Thu mua máy cũ từ khách lẻ."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor

from app.ui.widgets.suggest import attach_suggestions
from app.ui.widgets.number_inputs import install_phone_format
from app.services.partner_service import get_supplier, list_suppliers
from app.services.product_service import list_products
from app.services.purchase_service import (
    cancel_purchase_invoice,
    create_purchase_invoice,
    delete_purchase_invoice,
    get_purchase_invoice_detail,
    list_purchase_invoices,
)
from app.services.settings_service import get_shop_settings, list_bank_accounts
from app.ui.dialogs.partner_dialogs import SupplierDialog
from app.ui.theme import ask_confirm, make_money_spinbox, open_path_in_os, show_error, show_info
from app.ui.views.products_view import ProductEditorDialog
from app.ui.widgets.date_filter import DateFilter
from app.ui.widgets.export_button import ExportButton
from app.utils.excel_engine import export_purchase_invoice_excel
from app.utils.printer_engine import open_print_preview_dialog, render_purchase_invoice_html
from app.utils.text_format import format_phone
from app.utils.vn_money import format_vnd, parse_money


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
        self.tabs.addTab(self._build_create_tab(), "Lập phiếu nhập")
        self.tabs.addTab(self._build_history_tab(), "Lịch sử nhập")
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
        self.cmb_prod.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.cmb_prod.lineEdit().setClearButtonEnabled(True)
        self.cmb_prod.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.cmb_prod.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.cmb_prod.setMinimumContentsLength(24)
        self.cmb_prod.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        btn_new_prod = QPushButton("Tạo mới")
        btn_new_prod.clicked.connect(self._create_new_product_inline)

        self.spn_qty = QDoubleSpinBox()
        self.spn_qty.setRange(1, 100_000)
        self.spn_qty.setDecimals(0)
        self.spn_qty.setValue(1)

        self.spn_unit_cost = make_money_spinbox()
        self.spn_sell_update = make_money_spinbox()

        self.cmb_prod.currentIndexChanged.connect(self._on_prod_selected)

        btn_add_line = QPushButton("Thêm vào phiếu")
        btn_add_line.setProperty("variant", "primary")
        btn_add_line.clicked.connect(self._add_to_purchase_cart)

        top_bar.addWidget(QLabel("Sản phẩm:"))
        top_bar.addWidget(self.cmb_prod, 2)
        top_bar.addWidget(btn_new_prod)
        l_lay.addLayout(top_bar)

        price_bar = QGridLayout()
        for col, (caption, field) in enumerate(
            (("Số lượng", self.spn_qty), ("Giá đầu vào", self.spn_unit_cost), ("Giá bán lẻ mới", self.spn_sell_update))
        ):
            price_bar.addWidget(QLabel(caption), 0, col)
            price_bar.addWidget(field, 1, col)
        price_bar.addWidget(btn_add_line, 1, 3)
        l_lay.addLayout(price_bar)

        imei_bar = QHBoxLayout()
        self.inp_imeis = QLineEdit()
        self.inp_imeis.setPlaceholderText("Cách nhau bằng dấu phẩy")
        self.inp_imeis.setClearButtonEnabled(True)
        imei_bar.addWidget(QLabel("IMEI:"))
        imei_bar.addWidget(self.inp_imeis, 1)
        l_lay.addLayout(imei_bar)

        self.tbl_cart = QTableWidget(0, 6)
        self.tbl_cart.setHorizontalHeaderLabels(["Tên hàng hoá", "SL", "Đơn giá đầu vào", "Thành tiền", "IMEI nhập", "Xoá"])
        self.tbl_cart.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_cart.setColumnWidth(1, 60)
        self.tbl_cart.setColumnWidth(2, 130)
        self.tbl_cart.setColumnWidth(3, 130)
        self.tbl_cart.setColumnWidth(5, 70)
        self.tbl_cart.itemChanged.connect(self._on_cart_edited)
        l_lay.addWidget(self.tbl_cart, 1)

        # Panel phải: Thông tin đối tác & Thanh toán
        right = QGroupBox("Thanh toán")
        form = QFormLayout(right)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.cmb_import_type = QComboBox()
        self.cmb_import_type.addItem("Nhập hàng từ Nhà cung cấp", "SUPPLIER")
        self.cmb_import_type.addItem("Thu mua máy cũ từ Khách lẻ (Trade-in)", "TRADE_IN")
        self.cmb_import_type.currentIndexChanged.connect(self._toggle_import_mode)
        self.cmb_import_type.setMinimumContentsLength(14)
        self.cmb_import_type.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        sup_row = QHBoxLayout()
        self.cmb_supplier = QComboBox()
        self.cmb_supplier.setMinimumContentsLength(14)
        self.cmb_supplier.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_supplier.currentIndexChanged.connect(self._on_supplier_selected)
        btn_new_sup = QPushButton("Thêm")
        btn_new_sup.clicked.connect(self._quick_add_supplier)
        self.btn_edit_sup = QPushButton("Sửa")
        self.btn_edit_sup.clicked.connect(self._edit_supplier)
        sup_btns = QHBoxLayout()
        sup_btns.addWidget(btn_new_sup)
        sup_btns.addWidget(self.btn_edit_sup)
        sup_btns.addStretch()
        sup_row.addWidget(self.cmb_supplier, 1)

        self.inp_seller_name = QLineEdit()

        self.inp_seller_name.setClearButtonEnabled(True)
        attach_suggestions(self.inp_seller_name, "seller_name")
        self.inp_seller_phone = QLineEdit()
        self.inp_seller_phone.setClearButtonEnabled(True)
        install_phone_format(self.inp_seller_phone)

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

        self._cash_edited = False
        self.spn_paid_cash.lineEdit().textEdited.connect(self._mark_cash_edited)
        self.cmb_bank = QComboBox()
        self.cmb_bank.setMinimumContentsLength(14)
        self.cmb_bank.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.lbl_debt = QLabel("0 ₫")
        self.lbl_debt.setStyleSheet("font-weight:bold; color:#dc2626;")
        self.inp_notes = QLineEdit()
        attach_suggestions(self.inp_notes, "purchase_note")

        form.addRow("Loại phiếu nhập:", self.cmb_import_type)
        form.addRow("Nhà cung cấp:", sup_row)
        form.addRow("", sup_btns)
        self.lbl_seller = QLabel("Người giao hàng:")
        form.addRow(self.lbl_seller, self.inp_seller_name)
        form.addRow("SĐT liên hệ:", self.inp_seller_phone)
        form.addRow("Phí vận chuyển đầu vào:", self.spn_ship)
        form.addRow("Chiết khấu NCC:", self.spn_disc)
        form.addRow("TỔNG GIÁ TRỊ NHẬP:", self.lbl_total)
        form.addRow("Chi Tiền mặt:", self.spn_paid_cash)
        form.addRow("Chi Chuyển khoản:", self.spn_paid_bank)
        form.addRow("Trừ từ TK Ngân hàng:", self.cmb_bank)
        form.addRow("Còn nợ lại NCC:", self.lbl_debt)
        form.addRow("Ghi chú:", self.inp_notes)

        btn_save_print = QPushButton("Lưu và in")
        btn_save_print.setProperty("variant", "primary")
        btn_save_print.clicked.connect(lambda: self._submit_purchase(do_print=True))

        btn_save_excel = QPushButton("Lưu và xuất Excel")
        btn_save_excel.setProperty("variant", "success")
        btn_save_excel.clicked.connect(lambda: self._submit_purchase(do_excel=True))

        btn_save_only = QPushButton("Lưu")
        btn_save_only.clicked.connect(lambda: self._submit_purchase())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(right)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Nút lưu nằm ngoài vùng cuộn để luôn nhìn thấy
        side = QWidget()
        side.setMinimumWidth(420)
        side.setMaximumWidth(480)
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.addWidget(scroll, 1)
        side_lay.addWidget(btn_save_print)
        save_row = QHBoxLayout()
        save_row.addWidget(btn_save_excel)
        save_row.addWidget(btn_save_only)
        side_lay.addLayout(save_row)

        split.addWidget(left)
        split.addWidget(side)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setChildrenCollapsible(False)
        return w

    def _build_history_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        bar = QHBoxLayout()
        self.inp_hist_search = QLineEdit()
        attach_suggestions(self.inp_hist_search, "search_purchase")
        self.inp_hist_search.setPlaceholderText("Tìm mã phiếu, nhà cung cấp, SĐT")
        self.inp_hist_search.setClearButtonEnabled(True)
        self.inp_hist_search.textChanged.connect(self._load_history)

        btn_print = QPushButton("Xem và in")
        btn_print.setProperty("variant", "primary")
        btn_print.clicked.connect(self._print_selected_history)

        btn_excel = QPushButton("Xuất Excel")
        btn_excel.setProperty("variant", "success")
        btn_excel.clicked.connect(self._excel_selected_history)

        bar.addWidget(self.inp_hist_search, 1)
        bar.addWidget(btn_print)
        bar.addWidget(btn_excel)
        btn_cancel = QPushButton("Huỷ phiếu")
        btn_cancel.setProperty("variant", "danger")
        btn_cancel.clicked.connect(self._cancel_selected_history)
        bar.addWidget(btn_cancel)
        btn_delete = QPushButton("Xoá phiếu")
        btn_delete.setProperty("variant", "danger")
        btn_delete.clicked.connect(self._delete_selected_history)
        bar.addWidget(btn_delete)
        lay.addLayout(bar)

        filter_row = QHBoxLayout()
        self.date_filter = DateFilter()
        self.date_filter.changed.connect(self._load_history)
        self.lbl_hist_summary = QLabel("")
        self.lbl_hist_summary.setStyleSheet("font-weight:bold; color:#1e3a8a;")
        filter_row.addWidget(self.date_filter)
        filter_row.addStretch()
        filter_row.addWidget(self.lbl_hist_summary)
        lay.addLayout(filter_row)

        self.tbl_history = QTableWidget(0, 10)
        self.tbl_history.setHorizontalHeaderLabels(
            ["ID", "Mã Phiếu", "Ngày nhập", "Loại", "Nhà cung cấp", "Người giao / bán", "Tổng tiền nhập", "Đã chi", "Còn nợ NCC", "Trạng thái"]
        )
        self.tbl_history.setColumnHidden(0, True)
        self.tbl_history.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tbl_history.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_history.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        for col, width in ((1, 150), (2, 135), (3, 100), (4, 190), (6, 125)):
            self.tbl_history.setColumnWidth(col, width)
        lay.addWidget(self.tbl_history)
        filter_row.addWidget(
            ExportButton(
                self.tbl_history,
                "Danh sách phiếu nhập",
                "Xuất danh sách",
                note=self.date_filter.describe,
                extra=self._history_detail_sheet,
            )
        )
        return w

    @staticmethod
    def _reselect(combo: QComboBox, value: Any, fallback: int = 0) -> None:
        idx = combo.findData(value) if value is not None else -1
        combo.setCurrentIndex(idx if idx >= 0 else fallback)

    def refresh_data(self) -> None:
        # Giữ nguyên lựa chọn đang làm dở khi quay lại màn hình
        current = self.cmb_prod.currentData()
        cur_prod = current["id"] if isinstance(current, dict) else None
        cur_sup = self.cmb_supplier.currentData()
        cur_bank = self.cmb_bank.currentData()
        cur_cost, cur_sell = self.spn_unit_cost.value(), self.spn_sell_update.value()

        self.products_cache = [p for p in list_products() if p["tracking_type"] != "SERVICE"]
        self.cmb_prod.blockSignals(True)
        self.cmb_prod.clear()
        selected, found = 0, False
        for p in self.products_cache:
            self.cmb_prod.addItem(f"[{p['sku']}] {p['name']} (Tồn: {p['stock_qty']:g})", p)
            if p["id"] == cur_prod:
                selected, found = self.cmb_prod.count() - 1, True
        self.cmb_prod.setCurrentIndex(selected if self.products_cache else -1)
        self.cmb_prod.blockSignals(False)
        if found:
            self.spn_unit_cost.setValue(cur_cost)
            self.spn_sell_update.setValue(cur_sell)
        else:
            self._on_prod_selected()

        self.cmb_supplier.blockSignals(True)
        self.cmb_supplier.clear()
        self.cmb_supplier.addItem("-- Chọn Nhà cung cấp --", None)
        for s in list_suppliers():
            phone = format_phone(s["phone"])
            self.cmb_supplier.addItem(f"{s['name']} - {phone}" if phone else s["name"], s["id"])
        self._reselect(self.cmb_supplier, cur_sup)
        self.cmb_supplier.blockSignals(False)
        self._on_supplier_selected()

        self.cmb_bank.clear()
        self.cmb_bank.addItem("-- Chọn TK Ngân hàng --", None)
        banks = list_bank_accounts(active_only=True)
        for b in banks:
            self.cmb_bank.addItem(f"{b['bank_code']} - {b['account_number']} ({b['account_holder']})", b["id"])
        self._reselect(self.cmb_bank, cur_bank, 1 if banks else 0)

        self._load_history()

    def _on_prod_selected(self) -> None:
        p = self.cmb_prod.currentData()
        if isinstance(p, dict):
            self.spn_unit_cost.setValue(float(p.get("cost_price", 0)))
            self.spn_sell_update.setValue(float(p.get("retail_price", 0)))

    def _on_supplier_selected(self) -> None:
        sid = self.cmb_supplier.currentData()
        sup = get_supplier(sid) if sid else None
        self.btn_edit_sup.setEnabled(bool(sup) and self.cmb_supplier.isEnabled())
        if not self.cmb_supplier.isEnabled():
            sup = None
        self.inp_seller_name.setPlaceholderText((sup or {}).get("contact_person") or "Họ và tên")
        self.inp_seller_phone.setPlaceholderText(format_phone((sup or {}).get("phone")) or "Số điện thoại")

    def _toggle_import_mode(self) -> None:
        is_trade = self.cmb_import_type.currentData() == "TRADE_IN"
        self.cmb_supplier.setEnabled(not is_trade)
        self.lbl_seller.setText("Người bán (*):" if is_trade else "Người giao hàng:")
        self._on_supplier_selected()

    def _create_new_product_inline(self) -> None:
        dlg = ProductEditorDialog(parent=self)
        if dlg.exec():
            self.refresh_data()
            for i in range(self.cmb_prod.count()):
                if self.cmb_prod.itemData(i)["id"] == dlg.saved_id:
                    self.cmb_prod.setCurrentIndex(i)
                    break

    def _quick_add_supplier(self) -> None:
        dlg = SupplierDialog(parent=self)
        if dlg.exec():
            self.refresh_data()
            self._reselect(self.cmb_supplier, dlg.saved_id)

    def _edit_supplier(self) -> None:
        sid = self.cmb_supplier.currentData()
        if sid and SupplierDialog(get_supplier(sid), self).exec():
            self.refresh_data()

    def _add_to_purchase_cart(self) -> None:
        p = self.cmb_prod.currentData()
        # Chữ đang gõ phải khớp đúng 1 sản phẩm, tránh thêm nhầm mặt hàng chọn trước đó
        if self.cmb_prod.currentText() != self.cmb_prod.itemText(self.cmb_prod.currentIndex()):
            p = None
        if not isinstance(p, dict):
            show_info(self, "Chọn sản phẩm", "Vui lòng chọn 1 mặt hàng hợp lệ từ danh sách.")
            return
        qty = float(self.spn_qty.value())
        imeis = [x.strip() for x in self.inp_imeis.text().replace("\n", ",").split(",") if x.strip()]
        if p["tracking_type"] != "IMEI":
            imeis = []
        else:
            in_cart = {x for line in self.cart for x in line["imeis"]}
            repeated = sorted({x for x in imeis if imeis.count(x) > 1 or x in in_cart})
            if repeated:
                show_error(self, "Trùng IMEI", f"IMEI bị nhập trùng: {', '.join(repeated)}")
                return
            if not imeis:
                show_error(self, "Thiếu IMEI", f"Sản phẩm '{p['name']}' quản lý theo IMEI. Hãy nhập danh sách IMEI.")
                return
            qty = float(len(imeis))

        if self.spn_unit_cost.value() <= 0 and not ask_confirm(
            self, "Giá nhập bằng 0", f"Giá nhập của '{p['name']}' đang là 0 ₫. Vẫn thêm vào phiếu?"
        ):
            return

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
        self.spn_qty.setValue(1)
        self._render_cart()
        self.cmb_prod.setFocus()

    def _render_cart(self) -> None:
        self.tbl_cart.blockSignals(True)
        self.tbl_cart.setRowCount(len(self.cart))
        for idx, it in enumerate(self.cart):
            values = [
                it["product_name"],
                f"{it['quantity']:g}",
                format_vnd(it["unit_cost"]),
                format_vnd(it["quantity"] * it["unit_cost"]),
                ", ".join(it["imeis"]),
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                editable = col == 2 or (col == 1 and it["tracking_type"] != "IMEI")
                if not editable:
                    cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tbl_cart.setItem(idx, col, cell)
            btn_rm = QPushButton("Xoá")
            btn_rm.setProperty("variant", "danger")
            btn_rm.clicked.connect(lambda _, r=idx: self._remove_row(r))
            self.tbl_cart.setCellWidget(idx, 5, btn_rm)
        self.tbl_cart.blockSignals(False)
        if not self.cart:
            self._cash_edited = False
        self._recalc_summary()

    def _on_cart_edited(self, item: QTableWidgetItem) -> None:
        row, col = item.row(), item.column()
        if not 0 <= row < len(self.cart):
            return
        if col == 1:
            self.cart[row]["quantity"] = max(1.0, parse_money(item.text()))
        elif col == 2:
            self.cart[row]["unit_cost"] = max(0.0, parse_money(item.text()))
        # Vẽ lại sau khi trình sửa ô đã đóng
        QTimer.singleShot(0, self._render_cart)

    def _remove_row(self, idx: int) -> None:
        if 0 <= idx < len(self.cart):
            self.cart.pop(idx)
            self._render_cart()

    def _mark_cash_edited(self, _text: str) -> None:
        self._cash_edited = True

    def _total_amount(self) -> float:
        if not self.cart:
            return 0.0
        subtotal = sum(x["quantity"] * x["unit_cost"] for x in self.cart)
        return max(0.0, subtotal + self.spn_ship.value() - self.spn_disc.value())

    def _recalc_summary(self) -> None:
        tot = self._total_amount()
        # Tiền mặt tự bám theo tổng phiếu cho đến khi người dùng tự gõ số khác
        if not self._cash_edited:
            self.spn_paid_cash.blockSignals(True)
            self.spn_paid_cash.setValue(max(0.0, tot - self.spn_paid_bank.value()))
            self.spn_paid_cash.blockSignals(False)
        paid = self.spn_paid_cash.value() + self.spn_paid_bank.value()
        self.lbl_total.setText(format_vnd(tot))
        if paid > tot + 0.5:
            self.lbl_debt.setText(f"Đang chi dư {format_vnd(paid - tot)}")
        else:
            self.lbl_debt.setText(format_vnd(max(0.0, tot - paid)))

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
            self.inp_notes.clear()
            self.spn_ship.setValue(0)
            self.spn_disc.setValue(0)
            self.inp_imeis.clear()
            self.spn_paid_bank.setValue(0)
            self.cmb_supplier.setCurrentIndex(0)
            self._cash_edited = False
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

    def _history_detail_sheet(self):
        rows = []
        d1, d2 = self.date_filter.date_range()
        for inv in list_purchase_invoices(search=self.inp_hist_search.text(), date_from=d1, date_to=d2):
            if inv["status"] == "CANCELLED":
                continue
            for it in get_purchase_invoice_detail(inv["id"])["items"]:
                rows.append([
                    inv["invoice_code"], inv["invoice_date"], inv["supplier_name"] or inv["seller_name"],
                    it["product_name"], it["quantity"], format_vnd(it["unit_cost"]), format_vnd(it["line_total"]),
                ])
        headers = ["Mã phiếu", "Ngày nhập", "Nhà cung cấp / người bán", "Sản phẩm", "SL", "Đơn giá", "Thành tiền"]
        return "Chi tiết hàng nhập", headers, rows

    def _load_history(self) -> None:
        d1, d2 = self.date_filter.date_range()
        rows = list_purchase_invoices(search=self.inp_hist_search.text(), date_from=d1, date_to=d2)
        done = [r for r in rows if r["status"] != "CANCELLED"]
        self.lbl_hist_summary.setText(
            f"{len(done)} phiếu | Tổng nhập: {format_vnd(sum(r['total_amount'] for r in done))}"
            f" | Còn nợ: {format_vnd(sum(r['debt_amount'] for r in done))}"
        )
        self.tbl_history.setRowCount(len(rows))
        for i, r in enumerate(rows):
            trade = r["import_type"] == "TRADE_IN"
            person = " - ".join(x for x in (r["seller_name"], format_phone(r["seller_phone"])) if x)
            cancelled = r["status"] == "CANCELLED"
            values = [
                str(r["id"]),
                r["invoice_code"],
                r["invoice_date"],
                "Thu mua lẻ" if trade else "Nhập NCC",
                "—" if trade else (r["supplier_name"] or "—"),
                person or "—",
                format_vnd(r["total_amount"]),
                format_vnd(r["paid_total"]),
                format_vnd(r["debt_amount"]),
                "ĐÃ HUỶ" if cancelled else "Hoàn tất",
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if cancelled:
                    cell.setForeground(QColor("#94a3b8"))
                self.tbl_history.setItem(i, col, cell)

    def _cancel_selected_history(self) -> None:
        hid = self._selected_hist_id()
        if not hid:
            show_info(self, "Chọn phiếu nhập", "Hãy chọn 1 phiếu nhập trong danh sách.")
            return
        if ask_confirm(self, "Huỷ phiếu nhập", "Huỷ phiếu sẽ trừ lại kho, hoàn tác công nợ và sổ quỹ. Bạn chắc chắn?"):
            try:
                cancel_purchase_invoice(hid)
                self.refresh_data()
                show_info(self, "Đã huỷ", "Đã huỷ phiếu nhập và cập nhật lại kho.")
            except Exception as exc:
                show_error(self, "Không thể huỷ phiếu", str(exc))

    def _delete_selected_history(self) -> None:
        hid = self._selected_hist_id()
        if not hid:
            show_info(self, "Chọn phiếu nhập", "Hãy chọn 1 phiếu nhập trong danh sách.")
            return
        code = self.tbl_history.item(self.tbl_history.currentRow(), 1).text()
        question = (
            f"Xoá hẳn phiếu {code}? Không khôi phục được.\n"
            "Hàng còn trong kho, công nợ và sổ quỹ của phiếu được trừ lại; máy đã bán vẫn giữ trong lịch sử bán."
        )
        if not ask_confirm(self, "Xoá phiếu nhập", question):
            return
        try:
            delete_purchase_invoice(hid)
        except Exception as exc:
            show_error(self, "Không thể xoá", str(exc))
            return
        self.refresh_data()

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

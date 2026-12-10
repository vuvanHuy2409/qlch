"""
Màn hình Bán hàng & Xuất Hoá đơn tối giản — Tập trung bán nhanh sản phẩm điện tử
kèm Khung Xem Trước Trực Tiếp Hoá Đơn Khổ Nhỏ Dài (K80) + Mã QR Ngân Hàng.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.suggest import attach_suggestions
from app.services.partner_service import get_customer, list_customers
from app.ui.dialogs.partner_dialogs import CustomerDialog
from app.ui.widgets.customer_suggest import CustomerCompleter
from app.utils.text_format import clean_phone
from app.ui.views.products_view import ProductEditorDialog
from app.ui.widgets.product_suggest import ProductCompleter
from app.ui.widgets.number_inputs import install_phone_format
from app.services.product_service import get_product, list_categories, list_imeis, list_products
from app.services.sales_service import create_sales_invoice
from app.services.settings_service import get_bank_account, get_shop_settings, list_bank_accounts
from app.ui.theme import make_money_spinbox, open_path_in_os, show_error, show_info
from app.utils.excel_engine import export_sales_invoice_excel
from app.utils.printer_engine import LiveReceiptPreviewWidget, open_tall_receipt_preview
from app.utils.vn_money import format_vnd, parse_money


class PosSalesView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cart: List[Dict[str, Any]] = []
        self._updating_cart = False

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self._render_live_receipt)

        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        split = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(split)

        # =====================================================================
        # CỘT 1 (TRÁI): CHỌN NHANH SẢN PHẨM HOẶC NHẬP TAY 1 MÓN BẤT KỲ
        # =====================================================================
        col_left = QWidget()
        l_lay = QVBoxLayout(col_left)
        l_lay.setContentsMargins(0, 0, 6, 0)
        l_lay.setSpacing(8)

        lbl_step1 = QLabel("SẢN PHẨM")
        lbl_step1.setStyleSheet("font-size:14px; font-weight:bold; color:#1e3a8a;")
        l_lay.addWidget(lbl_step1)

        filter_bar = QHBoxLayout()
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("Tìm tên, mã, IMEI")
        self.inp_search.textChanged.connect(self._load_catalog)
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.setProperty("keepEnter", True)
        # Giống tab Sản phẩm: gợi ý tên / mã, gõ từ khoá rồi Enter để lọc danh sách bên dưới
        attach_suggestions(self.inp_search, "search_product")
        self.inp_search.returnPressed.connect(self._on_search_enter)

        self.cmb_cat = QComboBox()
        self.cmb_cat.setMinimumContentsLength(7)
        self.cmb_cat.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_cat.currentIndexChanged.connect(self._load_catalog)

        filter_bar.addWidget(self.inp_search, 2)
        filter_bar.addWidget(self.cmb_cat, 1)
        btn_new_prod = QPushButton("Thêm hàng")
        btn_new_prod.setAutoDefault(False)
        btn_new_prod.clicked.connect(self._quick_add_product)
        filter_bar.addWidget(btn_new_prod)
        l_lay.addLayout(filter_bar)

        self.tbl_catalog = QTableWidget(0, 6)
        self.tbl_catalog.setHorizontalHeaderLabels(["ID", "Mã SKU", "Tên sản phẩm", "Tồn", "Giá bán", "Chọn"])
        self.tbl_catalog.setColumnHidden(0, True)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_catalog.setColumnWidth(1, 100)
        self.tbl_catalog.setColumnWidth(3, 45)
        self.tbl_catalog.setColumnWidth(4, 95)
        self.tbl_catalog.setColumnWidth(5, 60)
        self.tbl_catalog.verticalHeader().setVisible(False)
        self.tbl_catalog.setAlternatingRowColors(True)
        self.tbl_catalog.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_catalog.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tbl_catalog.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        # Chọn dòng bằng phím mũi tên rồi Enter để bán
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            sc = QShortcut(QKeySequence(key), self.tbl_catalog)
            sc.setContext(Qt.ShortcutContext.WidgetShortcut)
            sc.activated.connect(self._sell_selected_catalog_row)
        col_left.setMinimumWidth(360)
        l_lay.addWidget(self.tbl_catalog, 1)

        # Khung bán nhanh 1 món ngoài kho (cực tiện khi bán nhanh 1 món đồ điện tử bất kỳ)
        quick_box = QGroupBox("Hàng ngoài kho")
        q_lay = QVBoxLayout(quick_box)
        q_row1 = QHBoxLayout()
        self.inp_quick_name = QLineEdit()
        self.inp_quick_name.setPlaceholderText("Tên hàng")
        # Trùng hàng trong kho thì chọn gợi ý để bán đúng mã và trừ tồn
        self.quick_completer = ProductCompleter(self.inp_quick_name, self._pick_suggested_product)
        self.inp_quick_imei = QLineEdit()
        self.inp_quick_imei.setPlaceholderText("IMEI")
        self.inp_quick_imei.setMaximumWidth(120)
        q_row1.addWidget(self.inp_quick_name, 2)
        q_row1.addWidget(self.inp_quick_imei, 1)

        q_row2 = QHBoxLayout()
        self.spn_quick_price = make_money_spinbox()
        self.spn_quick_bh = QSpinBox()
        self.spn_quick_bh.setRange(0, 60)
        self.spn_quick_bh.setValue(6)
        self.spn_quick_bh.setSuffix(" tháng BH")
        btn_quick_add = QPushButton("Thêm vào đơn")
        btn_quick_add.setProperty("variant", "primary")
        btn_quick_add.clicked.connect(self._add_quick_custom_product)

        q_row2.addWidget(QLabel("Giá bán:"))
        q_row2.addWidget(self.spn_quick_price, 1)
        q_lay.addLayout(q_row1)
        q_lay.addLayout(q_row2)
        q_lay.addWidget(self.spn_quick_bh)
        q_lay.addWidget(btn_quick_add)
        l_lay.addWidget(quick_box)

        # =====================================================================
        # CỘT 2 (GIỮA): ĐƠN HÀNG GỌN GÀNG & CHỐT THANH TOÁN ĐƠN GIẢN
        # =====================================================================
        col_mid = QWidget()
        m_lay = QVBoxLayout(col_mid)
        m_lay.setContentsMargins(4, 0, 6, 0)
        m_lay.setSpacing(8)

        hdr_mid = QHBoxLayout()
        lbl_step2 = QLabel("ĐƠN HÀNG")
        lbl_step2.setStyleSheet("font-size:14px; font-weight:bold; color:#1e3a8a;")
        btn_clear = QPushButton("Làm mới")
        btn_clear.clicked.connect(self.clear_order)
        hdr_mid.addWidget(lbl_step2)
        hdr_mid.addStretch()
        hdr_mid.addWidget(btn_clear)
        m_lay.addLayout(hdr_mid)

        self.tbl_cart = QTableWidget(0, 5)
        self.tbl_cart.setHorizontalHeaderLabels(["Sản phẩm", "SL", "Đơn giá bán", "BH", "Xoá"])
        self.tbl_cart.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_cart.setColumnWidth(1, 38)
        self.tbl_cart.setColumnWidth(2, 100)
        self.tbl_cart.setColumnWidth(3, 40)
        self.tbl_cart.setColumnWidth(4, 62)
        self.tbl_cart.itemChanged.connect(self._on_cart_edited)
        m_lay.addWidget(self.tbl_cart, 1)

        # Khung thông tin khách & thanh toán cực kỳ tinh gọn
        pay_card = QFrame()
        pay_card.setObjectName("Card")
        p_form = QFormLayout(pay_card)
        p_form.setContentsMargins(12, 12, 12, 12)
        p_form.setSpacing(8)

        find_row = QHBoxLayout()
        self.inp_cust_find = QLineEdit()
        self.inp_cust_find.setPlaceholderText("Tìm khách theo SĐT hoặc tên")
        self.inp_cust_find.setClearButtonEnabled(True)
        self.inp_cust_find.setProperty("keepEnter", True)
        self.inp_cust_find.returnPressed.connect(self._pick_first_match)
        btn_add_cust = QPushButton("Thêm khách")
        btn_add_cust.setAutoDefault(False)
        btn_add_cust.clicked.connect(self._quick_add_customer)
        find_row.addWidget(self.inp_cust_find, 1)
        find_row.addWidget(btn_add_cust)

        cust_row = QHBoxLayout()
        self.inp_cust_name = QLineEdit()
        self.inp_cust_name.setClearButtonEnabled(True)
        self.inp_cust_name.setPlaceholderText("Tên khách")
        self.inp_cust_name.textChanged.connect(self._schedule_preview)
        self.inp_cust_phone = QLineEdit()
        self.inp_cust_phone.setClearButtonEnabled(True)
        install_phone_format(self.inp_cust_phone)
        self.inp_cust_phone.setPlaceholderText("SĐT")
        self.inp_cust_phone.textChanged.connect(self._schedule_preview)
        cust_row.addWidget(self.inp_cust_name, 3)
        cust_row.addWidget(self.inp_cust_phone, 2)
        self._picked_customer: Optional[Dict[str, Any]] = None
        self.cust_completers = (
            CustomerCompleter(self.inp_cust_name, "full_name", self._pick_customer),
            CustomerCompleter(self.inp_cust_phone, "phone", self._pick_customer),
        )
        self.find_completer = CustomerCompleter(self.inp_cust_find, "label", self._pick_customer)

        self.spn_extra_fee = make_money_spinbox()
        self.spn_extra_fee.valueChanged.connect(self._recalc_and_preview)
        self.spn_discount = make_money_spinbox()
        self.spn_discount.valueChanged.connect(self._recalc_and_preview)

        self.cmb_bank = QComboBox()
        self.cmb_bank.setMinimumContentsLength(10)
        self.cmb_bank.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_bank.currentIndexChanged.connect(self._schedule_preview)

        # 3 Nút radio chọn kiểu thanh toán trực quan
        pm_row = QHBoxLayout()
        self.rad_qr = QRadioButton("CK QR")
        self.rad_cash = QRadioButton("Tiền mặt")
        self.rad_debt = QRadioButton("Ghi nợ")
        self.rad_qr.setChecked(True)
        self.pm_group = QButtonGroup(self)
        for rb in (self.rad_qr, self.rad_cash, self.rad_debt):
            self.pm_group.addButton(rb)
            rb.toggled.connect(self._on_pay_mode_toggled)
            pm_row.addWidget(rb)

        self.w_partial = QWidget()
        part_lay = QHBoxLayout(self.w_partial)
        part_lay.setContentsMargins(0, 0, 0, 0)
        self.spn_prepaid = make_money_spinbox()
        self.spn_prepaid.valueChanged.connect(self._recalc_and_preview)
        self.lbl_remain_debt = QLabel("Còn nợ: 0 ₫")
        self.lbl_remain_debt.setStyleSheet("color:#dc2626; font-weight:bold;")
        part_lay.addWidget(QLabel("Khách trả trước:"))
        part_lay.addWidget(self.spn_prepaid, 1)
        part_lay.addWidget(self.lbl_remain_debt)
        self.w_partial.setVisible(False)

        self.inp_notes = QLineEdit()
        attach_suggestions(self.inp_notes, "sales_note")
        self.inp_notes.setPlaceholderText("")
        self.inp_notes.textChanged.connect(self._schedule_preview)

        p_form.addRow("Tìm khách:", find_row)
        p_form.addRow("Khách hàng:", cust_row)
        p_form.addRow("Phụ phí:", self.spn_extra_fee)
        p_form.addRow("Giảm giá:", self.spn_discount)
        p_form.addRow("Ngân hàng:", self.cmb_bank)
        p_form.addRow("Thanh toán:", pm_row)
        p_form.addRow("", self.w_partial)
        p_form.addRow("Ghi chú:", self.inp_notes)
        m_lay.addWidget(pay_card)

        # Hộp Tổng cộng nổi bật
        total_banner = QFrame()
        total_banner.setStyleSheet(
            "background:#eff6ff; border:1.5px solid #2563eb; border-radius:8px; padding:6px 10px;"
        )
        tb_lay = QHBoxLayout(total_banner)
        lbl_t_cap = QLabel("TỔNG THANH TOÁN:")
        lbl_t_cap.setStyleSheet("font-size:14px; font-weight:bold; color:#1e3a8a; border:none;")
        self.lbl_grand_total = QLabel("0 ₫")
        self.lbl_grand_total.setStyleSheet("font-size:22px; font-weight:900; color:#dc2626; border:none;")
        self.lbl_profit_hint = QLabel("")
        self.lbl_profit_hint.setStyleSheet("font-size:11px; color:#15803d; font-weight:bold; border:none;")
        tb_lay.addWidget(lbl_t_cap)
        tb_lay.addWidget(self.lbl_profit_hint)
        tb_lay.addStretch()
        tb_lay.addWidget(self.lbl_grand_total)
        m_lay.addWidget(total_banner)

        # Nút xuất hoá đơn to, dễ bấm
        btn_print_big = QPushButton("In hoá đơn")
        btn_print_big.setProperty("variant", "primary")
        btn_print_big.setMinimumHeight(44)
        btn_print_big.setStyleSheet("font-size:14px; font-weight:bold;")
        btn_print_big.clicked.connect(lambda: self._checkout(mode="PRINT"))
        m_lay.addWidget(btn_print_big)

        sub_btns = QHBoxLayout()
        btn_copy_zalo = QPushButton("Copy ảnh bill")
        btn_copy_zalo.setProperty("variant", "success")
        btn_copy_zalo.setMinimumHeight(36)
        btn_copy_zalo.clicked.connect(lambda: self._checkout(mode="COPY_IMAGE"))

        btn_excel = QPushButton("Xuất Excel")
        btn_excel.setMinimumHeight(36)
        btn_excel.clicked.connect(lambda: self._checkout(mode="EXCEL"))

        sub_btns.addWidget(btn_copy_zalo, 3)
        sub_btns.addWidget(btn_excel, 2)
        m_lay.addLayout(sub_btns)

        # =====================================================================
        # CỘT 3 (PHẢI): XEM TRƯỚC TRỰC TIẾP TỜ HOÁ ĐƠN NHỎ DÀI (LIVE RECEIPT)
        # =====================================================================
        col_right = QWidget()
        col_right.setMinimumWidth(300)
        col_right.setMaximumWidth(420)
        r_lay = QVBoxLayout(col_right)
        r_lay.setContentsMargins(4, 0, 0, 0)
        r_lay.setSpacing(6)

        hdr_r = QHBoxLayout()
        lbl_prev = QLabel("HOÁ ĐƠN")
        lbl_prev.setStyleSheet("font-size:13px; font-weight:bold; color:#0f172a;")
        self.cmb_paper = QComboBox()
        self.cmb_paper.addItem("Khổ K80", "K80")
        self.cmb_paper.addItem("Khổ K58", "K58")
        self.cmb_paper.currentIndexChanged.connect(self._schedule_preview)
        hdr_r.addWidget(lbl_prev)
        hdr_r.addStretch()
        hdr_r.addWidget(self.cmb_paper)
        r_lay.addLayout(hdr_r)

        self.live_receipt = LiveReceiptPreviewWidget(self)
        r_lay.addWidget(self.live_receipt, 1)

        split.addWidget(col_left)
        split.addWidget(col_mid)
        split.addWidget(col_right)
        split.setChildrenCollapsible(False)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 5)
        split.setStretchFactor(2, 4)

    def load_items_from_builder(
        self,
        items: List[Dict[str, Any]],
        cust_name: str = "",
        cust_phone: str = "",
        design_fee: float = 0.0,
        note: str = "",
    ) -> None:
        """Nhận cấu hình từ màn hình Bảng Tính Giá & Báo Giá chuyển thẳng sang Bán hàng."""
        self.cart = list(items)
        self.inp_cust_name.setText(cust_name)
        self.inp_cust_phone.setText(cust_phone)
        self.spn_extra_fee.setValue(design_fee)
        self.inp_notes.setText(note)
        self._refresh_cart_table()

    def _pick_customer(self, customer: Dict[str, Any]) -> None:
        self._picked_customer = customer
        self.inp_cust_find.clear()
        self.inp_cust_name.setText(customer["full_name"])
        self.inp_cust_phone.setText(customer["phone"] or "")

    def _pick_first_match(self) -> None:
        """Gõ SĐT / tên rồi bấm Enter: lấy khách khớp đầu tiên."""
        text = self.inp_cust_find.text().strip()
        if not text:
            return
        self.find_completer.setCompletionPrefix(text)
        if not self.find_completer.completionCount():
            show_info(self, "Không tìm thấy", f"Chưa có khách '{text}'. Bấm 'Thêm khách' để tạo mới.")
            return
        self._pick_customer(self.find_completer.first_match())

    def _quick_add_customer(self) -> None:
        dlg = CustomerDialog(parent=self)
        # Chữ đang gõ dở ở ô tìm kiếm được điền sẵn vào đúng ô SĐT hoặc tên
        typed = self.inp_cust_find.text().strip()
        is_phone = bool(typed) and not any(ch.isalpha() for ch in typed)
        dlg.inp_name.setText(self.inp_cust_name.text() or ("" if is_phone else typed))
        dlg.inp_phone.setText(self.inp_cust_phone.text() or (typed if is_phone else ""))
        if dlg.exec():
            self.refresh_data()
            self._pick_customer(get_customer(dlg.saved_id))

    def _picked_customer_id(self) -> Optional[int]:
        """Chỉ gắn khách đã chọn khi tên và SĐT trên màn hình vẫn đúng là của khách đó."""
        c = self._picked_customer
        if not c or self.inp_cust_name.text().strip() != c["full_name"].strip():
            return None
        return c["id"] if clean_phone(self.inp_cust_phone.text()) == clean_phone(c["phone"]) else None

    def refresh_data(self) -> None:
        customers = list_customers()
        for completer in (*self.cust_completers, self.find_completer):
            completer.set_customers(customers)
        shop_paper = get_shop_settings().get("default_paper_size")
        if shop_paper != getattr(self, "_shop_paper", None):
            # Theo khổ của máy in đã cài đặt; người dùng vẫn đổi tay được
            self._shop_paper = shop_paper
            if self.cmb_paper.findData(shop_paper) >= 0:
                self.cmb_paper.setCurrentIndex(self.cmb_paper.findData(shop_paper))
        cur_cat = self.cmb_cat.currentData()
        self.cmb_cat.blockSignals(True)
        self.cmb_cat.clear()
        self.cmb_cat.addItem("Tất cả nhóm hàng", None)
        for c in list_categories():
            self.cmb_cat.addItem(c["name"], c["id"])
            if c["id"] == cur_cat:
                self.cmb_cat.setCurrentIndex(self.cmb_cat.count() - 1)
        self.cmb_cat.blockSignals(False)

        cur_bank = self.cmb_bank.currentData()
        self.cmb_bank.blockSignals(True)
        self.cmb_bank.clear()
        self.cmb_bank.addItem("-- Không in QR Ngân hàng --", None)
        banks = list_bank_accounts(active_only=True)
        selected_idx = 1 if banks else 0
        for idx, b in enumerate(banks, 1):
            self.cmb_bank.addItem(f"{b['bank_code']} • {b['account_number']} ({b['account_holder']})", b["id"])
            if b["id"] == cur_bank:
                selected_idx = idx
        self.cmb_bank.setCurrentIndex(selected_idx)
        self.cmb_bank.blockSignals(False)

        everything = list_products()
        self.quick_completer.set_products(everything)
        self._load_catalog()
        self._render_live_receipt()

    def _pick_suggested_product(self, product: Dict[str, Any]) -> None:
        self.inp_search.clear()
        self.inp_quick_name.clear()
        self.catalog_map[product["id"]] = product
        self._pick_product_by_id(product["id"])

    def _on_search_enter(self) -> None:
        """Gõ từ khoá rồi Enter: hiện danh sách hàng chứa từ khoá để chọn.

        Quét mã vạch / mã SKU / IMEI khớp đúng 1 món thì đưa thẳng vào đơn như trước.
        """
        text = self.inp_search.text().strip()
        self._load_catalog()
        if not text:
            return
        rows = list(self.catalog_map.values())
        if not rows:
            show_info(self, "Không tìm thấy", f"Chưa có hàng '{text}'. Bấm 'Thêm hàng' để tạo mới.")
            return
        key = text.lower()
        exact = [p for p in rows if key in ((p["sku"] or "").lower(), (p["barcode"] or "").lower())]
        if not exact and len(rows) == 1 and text.isdigit() and len(text) >= 14:
            exact = rows  # IMEI quét đủ số
        if len(exact) == 1:
            self._pick_suggested_product(exact[0])
            return
        self.tbl_catalog.selectRow(0)
        self.tbl_catalog.setFocus(Qt.FocusReason.OtherFocusReason)

    def _sell_selected_catalog_row(self) -> None:
        row = self.tbl_catalog.currentRow()
        item = self.tbl_catalog.item(row, 0) if row >= 0 else None
        if item is not None:
            self._pick_product_by_id(int(item.text()))

    def _quick_add_product(self) -> None:
        dlg = ProductEditorDialog(parent=self)
        dlg.inp_name.setText(self.inp_search.text().strip())
        if dlg.exec():
            self.inp_search.clear()
            self.refresh_data()

    def _load_catalog(self) -> None:
        text = self.inp_search.text().strip()
        cat_id = self.cmb_cat.currentData()
        # Tìm có hoặc không dấu theo tên / mã / mã vạch / hãng / IMEI
        rows = list_products(search=text, category_id=cat_id)
        # Hàng còn tồn và dịch vụ lên đầu, mặt hàng chưa nhập kho xuống cuối
        rows.sort(key=lambda p: p["tracking_type"] != "SERVICE" and p["stock_qty"] <= 0)
        self.catalog_map = {p["id"]: p for p in rows}
        self.tbl_catalog.setRowCount(len(rows))
        for i, p in enumerate(rows):
            self.tbl_catalog.setItem(i, 0, QTableWidgetItem(str(p["id"])))
            self.tbl_catalog.setItem(i, 1, QTableWidgetItem(p["sku"] or ""))
            self.tbl_catalog.setItem(i, 2, QTableWidgetItem(p["name"]))
            stock_txt = "DV" if p["tracking_type"] == "SERVICE" else f"{p['stock_qty']:g}"
            stock_item = QTableWidgetItem(stock_txt)
            stock_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if p["tracking_type"] != "SERVICE" and p["stock_qty"] <= 0:
                stock_item.setForeground(QColor("#dc2626"))
            self.tbl_catalog.setItem(i, 3, stock_item)
            price_item = QTableWidgetItem(format_vnd(p["retail_price"]))
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tbl_catalog.setItem(i, 4, price_item)

            btn_pick = QPushButton("Bán")
            btn_pick.setProperty("variant", "primary")
            btn_pick.clicked.connect(lambda _, pid=p["id"]: self._pick_product_by_id(pid))
            self.tbl_catalog.setCellWidget(i, 5, btn_pick)

    def _pick_product_by_id(self, pid: int) -> None:
        prod = self.catalog_map.get(pid)
        if not prod:
            return
        price = float(prod["retail_price"])

        if prod["tracking_type"] == "IMEI":
            avail = list_imeis(product_id=pid, status="IN_STOCK")
            used_ids = {c.get("imei_id") for c in self.cart if c.get("imei_id")}
            avail = [im for im in avail if im["id"] not in used_ids]
            if not avail:
                show_info(self, "Hết IMEI trong kho", f"Sản phẩm '{prod['name']}' hiện đã hết IMEI khả dụng trong kho.")
                return
            if len(avail) == 1:
                sel_im = avail[0]
            else:
                opts = [
                    f"{im['imei_1']}  |  {im['color']} {im['storage']}  |  {format_vnd(im['sell_price_suggest'] or price)}"
                    for im in avail
                ]
                picked, ok = QInputDialog.getItem(self, "Chọn IMEI xuất bán", f"{prod['name']}:", opts, 0, False)
                if not ok:
                    return
                sel_im = avail[opts.index(picked)]

            self.cart.append(
                {
                    "item_type": "PRODUCT",
                    "product_id": pid,
                    "imei_id": sel_im["id"],
                    "imei_display": sel_im["imei_1"],
                    "item_name": prod["name"],
                    "unit": prod["unit"],
                    "quantity": 1.0,
                    "unit_cost": float(sel_im["cost_price"]),
                    "unit_price": float(sel_im["sell_price_suggest"] or price),
                    "warranty_months": int(6 if sel_im["warranty_months"] is None else sel_im["warranty_months"]),
                }
            )
        else:
            if prod["tracking_type"] == "QUANTITY" and float(prod["stock_qty"]) <= 0:
                show_error(self, "Hết hàng", f"Sản phẩm '{prod['name']}' đã hết tồn kho.")
                return
            for ex in self.cart:
                if ex.get("product_id") == pid and prod["tracking_type"] == "QUANTITY":
                    if ex["quantity"] + 1 > float(prod["stock_qty"]):
                        show_error(self, "Không đủ tồn kho", f"'{prod['name']}' chỉ còn {prod['stock_qty']:g} trong kho.")
                        return
                    ex["quantity"] += 1.0
                    self._refresh_cart_table()
                    return
            self.cart.append(
                {
                    "item_type": "DESIGN_SERVICE" if prod["tracking_type"] == "SERVICE" else "PRODUCT",
                    "product_id": pid,
                    "imei_id": None,
                    "imei_display": "",
                    "item_name": prod["name"],
                    "unit": prod["unit"],
                    "quantity": 1.0,
                    "unit_cost": float(prod["cost_price"]),
                    "unit_price": price,
                    "warranty_months": int(prod["warranty_months"] or 0),
                }
            )
        self._refresh_cart_table()

    def _add_quick_custom_product(self) -> None:
        name = self.inp_quick_name.text().strip()
        if not name:
            show_info(self, "Nhập tên sản phẩm", "Hãy nhập tên sản phẩm hoặc thiết bị điện tử cần bán.")
            return
        imei_txt = self.inp_quick_imei.text().strip()
        self.cart.append(
            {
                "item_type": "PRODUCT",
                "product_id": None,
                "imei_id": None,
                "imei_display": imei_txt,
                "item_name": name,
                "unit": "Chiếc",
                "quantity": 1.0,
                "unit_cost": 0.0,
                "unit_price": self.spn_quick_price.value(),
                "warranty_months": self.spn_quick_bh.value(),
            }
        )
        self.inp_quick_name.clear()
        self.inp_quick_imei.clear()
        self.spn_quick_price.setValue(0)
        self._refresh_cart_table()

    def _refresh_cart_table(self) -> None:
        self._updating_cart = True
        self.tbl_cart.setRowCount(len(self.cart))
        for idx, it in enumerate(self.cart):
            disp_name = it["item_name"]
            if it.get("imei_display"):
                disp_name += f"\n(IMEI: {it['imei_display']})"
            c_name = QTableWidgetItem(disp_name)
            if it.get("product_id"):
                c_name.setFlags(c_name.flags() & ~Qt.ItemFlag.ItemIsEditable)

            c_qty = QTableWidgetItem(f"{it['quantity']:g}")
            if it.get("imei_id"):
                c_qty.setFlags(c_qty.flags() & ~Qt.ItemFlag.ItemIsEditable)

            c_price = QTableWidgetItem(format_vnd(it["unit_price"], ""))
            c_bh = QTableWidgetItem(str(int(it["warranty_months"])))

            self.tbl_cart.setItem(idx, 0, c_name)
            self.tbl_cart.setItem(idx, 1, c_qty)
            self.tbl_cart.setItem(idx, 2, c_price)
            self.tbl_cart.setItem(idx, 3, c_bh)
            self.tbl_cart.setRowHeight(idx, 42 if it.get("imei_display") else 32)

            btn_rm = QPushButton("Xoá")
            btn_rm.setProperty("variant", "danger")
            btn_rm.clicked.connect(lambda _, r=idx: self._remove_cart_item(r))
            self.tbl_cart.setCellWidget(idx, 4, btn_rm)

        self._updating_cart = False
        self._recalc_and_preview()

    def _on_cart_edited(self, item: QTableWidgetItem) -> None:
        if self._updating_cart:
            return
        r, c = item.row(), item.column()
        if not (0 <= r < len(self.cart)):
            return
        row_d = self.cart[r]
        if c == 1 and not row_d.get("imei_id"):
            qty = max(1.0, parse_money(item.text()) or 1.0)
            prod = get_product(row_d["product_id"]) if row_d.get("product_id") else None
            if prod and prod["tracking_type"] == "QUANTITY" and qty > float(prod["stock_qty"]):
                qty = max(1.0, float(prod["stock_qty"]))
                message = f"'{prod['name']}' chỉ còn {prod['stock_qty']:g} trong kho."
                QTimer.singleShot(0, lambda: show_info(self, "Không đủ tồn kho", message))
            row_d["quantity"] = qty
        elif c == 2:
            row_d["unit_price"] = max(0.0, parse_money(item.text()))
        elif c == 3:
            row_d["warranty_months"] = int(max(0.0, parse_money(item.text())))
        self._refresh_cart_table()

    def _remove_cart_item(self, idx: int) -> None:
        if 0 <= idx < len(self.cart):
            self.cart.pop(idx)
            self._refresh_cart_table()

    def _on_pay_mode_toggled(self) -> None:
        self.w_partial.setVisible(self.rad_debt.isChecked())
        self._recalc_and_preview()

    def _compute_draft_data(self) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
        items_sum = sum(x["quantity"] * x["unit_price"] for x in self.cart)
        cost_sum = sum(x["quantity"] * x["unit_cost"] for x in self.cart)
        extra_fee = self.spn_extra_fee.value()
        disc = self.spn_discount.value()
        final_total = max(0.0, items_sum + extra_fee - disc)

        if self.rad_debt.isChecked():
            paid_total = min(final_total, self.spn_prepaid.value())
            debt_amt = max(0.0, final_total - paid_total)
        else:
            paid_total = final_total
            debt_amt = 0.0

        preview_items = [
            {
                **x,
                "line_total": x["quantity"] * x["unit_price"],
            }
            for x in self.cart
        ]

        draft_invoice = {
            "invoice_code": "XEM-TRUOC",
            "invoice_date": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "customer_id": self._picked_customer_id(),
            "customer_name": self.inp_cust_name.text().strip() or "Khách lẻ",
            "customer_phone": self.inp_cust_phone.text().strip(),
            "goods_subtotal": items_sum,
            "design_service_total": extra_fee,
            "discount_amount": disc,
            "final_total": final_total,
            "amount_to_collect": final_total,
            "paid_total": paid_total,
            "debt_amount": debt_amt,
            "gross_profit": final_total - cost_sum,
            "qr_transfer_note": f"TLM {self.inp_cust_phone.text().strip() or 'THANHTOAN'}",
            "notes": self.inp_notes.text().strip(),
        }
        return draft_invoice, preview_items

    def _recalc_and_preview(self) -> None:
        draft, _ = self._compute_draft_data()
        self.lbl_grand_total.setText(format_vnd(draft["final_total"]))
        self.lbl_remain_debt.setText(f"Còn nợ: {format_vnd(draft['debt_amount'])}")
        if not self.cart:
            self.lbl_profit_hint.setText("")
        else:
            self.lbl_profit_hint.setText(f"(Lãi đơn: {format_vnd(draft['gross_profit'])})")
        self._schedule_preview()

    def _schedule_preview(self) -> None:
        self._preview_timer.start()

    def _render_live_receipt(self) -> None:
        draft, prev_items = self._compute_draft_data()
        shop = get_shop_settings()
        bank = get_bank_account(self.cmb_bank.currentData())
        ps = self.cmb_paper.currentData() or "K80"
        self.live_receipt.update_receipt(draft, prev_items, shop, bank, paper_size=ps)

    def clear_order(self) -> None:
        self.cart.clear()
        self.inp_cust_name.clear()
        self.inp_cust_phone.clear()
        self.spn_extra_fee.setValue(0)
        self.spn_discount.setValue(0)
        self.spn_prepaid.setValue(0)
        self.inp_notes.clear()
        self.rad_qr.setChecked(True)
        self._refresh_cart_table()

    def _checkout(self, mode: str = "PRINT") -> None:
        if not self.cart and self.spn_extra_fee.value() <= 0:
            show_info(self, "Đơn hàng trống", "Hãy chọn ít nhất 1 sản phẩm ở cột bên trái trước khi xuất hoá đơn.")
            return

        draft, _ = self._compute_draft_data()
        total_due = draft["final_total"]
        bank_id = self.cmb_bank.currentData()

        if self.rad_debt.isChecked():
            pre = min(total_due, self.spn_prepaid.value())
            paid_cash = pre if not bank_id else 0.0
            paid_bank = pre if bank_id else 0.0
        elif self.rad_qr.isChecked():
            paid_cash = 0.0
            paid_bank = total_due
        else:
            paid_cash = total_due
            paid_bank = 0.0

        try:
            inv = create_sales_invoice(
                {
                    "invoice_type": "RETAIL",
                    "customer_id": self._picked_customer_id(),
                    "customer_name": self.inp_cust_name.text().strip() or "Khách lẻ",
                    "customer_phone": self.inp_cust_phone.text().strip(),
                    "extra_design_fee": self.spn_extra_fee.value(),
                    "extra_design_note": "Phụ phí lắp đặt / cài đặt kỹ thuật",
                    "discount_amount": self.spn_discount.value(),
                    "paid_cash": paid_cash,
                    "paid_bank": paid_bank,
                    "bank_account_id": bank_id,
                    "notes": self.inp_notes.text().strip(),
                    "items": self.cart,
                }
            )
            ps = self.cmb_paper.currentData() or "K80"
            shop = get_shop_settings()
            self.clear_order()
            self.refresh_data()

            if mode == "PRINT":
                open_tall_receipt_preview(self, inv, inv["items"], shop, inv.get("bank_account"), paper_size=ps)
            elif mode == "COPY_IMAGE":
                self.live_receipt.update_receipt(inv, inv["items"], shop, inv.get("bank_account"), paper_size=ps)
                self.live_receipt.copy_to_clipboard()
                show_info(
                    self,
                    "Đã lưu & Copy Ảnh Hoá Đơn",
                    f"Đã lưu hoá đơn {inv['invoice_code']} và copy ảnh bill sắc nét vào bộ nhớ tạm!\nBạn mở Zalo bấm Ctrl+V (hoặc Cmd+V) để gửi khách ngay.",
                )
            elif mode == "EXCEL":
                out = export_sales_invoice_excel(inv, inv["items"], shop, inv.get("bank_account"))
                show_info(self, "Đã xuất Excel", f"Hoá đơn {inv['invoice_code']} đã xuất kèm mã QR tại:\n{out}")
                open_path_in_os(out.parent)
        except Exception as exc:
            show_error(self, "Không thể xuất Hoá đơn", str(exc))

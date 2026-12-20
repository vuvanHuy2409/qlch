"""Màn hình Quản lý Khách hàng, Nhà cung cấp, Công nợ, Tài khoản Ngân hàng (VietQR) & Sổ Quỹ Thu Chi."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.suggest import attach_suggestions
from app.services.finance_service import (
    count_sold_units,
    create_cashbook_voucher,
    delete_cashbook_voucher,
    get_fund_balances,
    list_cashbook_transactions,
)
from app.services.partner_service import (
    collect_customer_debt,
    delete_customer,
    delete_supplier,
    get_customer,
    get_supplier,
    list_customers,
    list_suppliers,
    pay_supplier_debt,
)
from app.services.settings_service import (
    delete_bank_account,
    get_default_bank_account,
    list_bank_accounts,
    save_bank_account,
)
from app.ui.dialogs.partner_dialogs import CustomerDialog, SupplierDialog
from app.ui.dialogs.qr_preview_dialog import QrPaymentDialog
from app.ui.theme import ask_confirm, make_money_spinbox, show_error, show_info
from app.ui.widgets.date_filter import DateFilter
from app.ui.widgets.export_button import ExportButton
from app.utils.constants import CUSTOMER_GROUP_LABELS, VIETNAM_BANKS
from app.utils.text_format import format_phone
from app.utils.vn_money import format_vnd


class PartnersFinanceView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.editing_bank_id: Optional[int] = None
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        tabs = QTabWidget()
        tabs.addTab(self._build_bank_tab(), "Ngân hàng")
        tabs.addTab(self._build_cashbook_tab(), "Sổ quỹ")
        tabs.addTab(self._build_customers_tab(), "Khách hàng")
        tabs.addTab(self._build_suppliers_tab(), "Nhà cung cấp")
        root.addWidget(tabs)

    # ==================== TAB 1: TÀI KHOẢN NGÂN HÀNG ====================
    def _build_bank_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp = QGroupBox("Tài khoản")
        grp.setMaximumWidth(410)
        form = QFormLayout(grp)

        self.cmb_vn_bank = QComboBox()
        for b in VIETNAM_BANKS:
            self.cmb_vn_bank.addItem(f"{b['code']} ({b['bin']}) - {b['name']}", b)

        self.inp_acc_num = QLineEdit()
        self.inp_acc_num.setPlaceholderText("")
        self.inp_acc_holder = QLineEdit()
        attach_suggestions(self.inp_acc_holder, "bank_holder")
        self.inp_acc_holder.setPlaceholderText("")
        self.inp_branch = QLineEdit()
        attach_suggestions(self.inp_branch, "bank_branch")
        self.spn_open_bal = make_money_spinbox()
        self.chk_default_bank = QCheckBox("Mặc định")
        self.chk_default_bank.setChecked(True)
        self.inp_bank_note = QLineEdit()
        attach_suggestions(self.inp_bank_note, "bank_note")

        btn_save_b = QPushButton("Lưu")
        btn_save_b.setProperty("variant", "primary")
        btn_save_b.clicked.connect(self._save_bank)

        btn_reset_b = QPushButton("Làm mới")
        btn_reset_b.clicked.connect(self._reset_bank_form)

        form.addRow("Chọn Ngân hàng (*):", self.cmb_vn_bank)
        form.addRow("Số tài khoản (*):", self.inp_acc_num)
        form.addRow("Tên chủ tài khoản (*):", self.inp_acc_holder)
        form.addRow("Chi nhánh:", self.inp_branch)
        form.addRow("Số dư đầu kỳ:", self.spn_open_bal)
        form.addRow("", self.chk_default_bank)
        form.addRow("Ghi chú:", self.inp_bank_note)
        form.addRow(btn_save_b)
        form.addRow(btn_reset_b)

        right = QVBoxLayout()
        act_row = QHBoxLayout()
        btn_test_qr = QPushButton("Xem mã QR")
        btn_test_qr.setProperty("variant", "success")
        btn_test_qr.clicked.connect(self._test_selected_bank_qr)

        btn_del_b = QPushButton("Xoá")
        btn_del_b.setProperty("variant", "danger")
        btn_del_b.clicked.connect(self._delete_selected_bank)
        act_row.addWidget(QLabel("<b>Danh sách tài khoản</b>"))
        act_row.addStretch()
        act_row.addWidget(btn_test_qr)
        act_row.addWidget(btn_del_b)
        right.addLayout(act_row)

        self.tbl_banks = QTableWidget(0, 7)
        self.tbl_banks.setHorizontalHeaderLabels(
            ["ID", "Ngân hàng", "Mã BIN", "Số tài khoản", "Chủ tài khoản", "Số dư hiện tại", "Mặc định"]
        )
        self.tbl_banks.setColumnHidden(0, True)
        self.tbl_banks.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_banks.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_banks.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_banks.itemSelectionChanged.connect(self._load_bank_to_form)
        right.addWidget(self.tbl_banks, 1)

        lay.addWidget(grp)
        lay.addLayout(right, 1)
        return w

    # ==================== TAB 2: SỔ QUỸ THU CHI ====================
    def _build_cashbook_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp = QGroupBox("Phiếu thu / chi")
        grp.setMaximumWidth(370)
        form = QFormLayout(grp)

        self.lbl_fund_summary = QLabel("")
        self.lbl_fund_summary.setWordWrap(True)
        self.lbl_fund_summary.setStyleSheet("background:#eff6ff; padding:8px; border-radius:6px; font-weight:bold; color:#1e3a8a;")

        self.cmb_tx_type = QComboBox()
        self.cmb_tx_type.addItem("Phiếu chi", "EXPENSE")
        self.cmb_tx_type.addItem("Phiếu thu", "INCOME")

        self.cmb_tx_channel = QComboBox()
        self.cmb_tx_channel.addItem("Quỹ Tiền mặt", "CASH")
        self.cmb_tx_channel.addItem("Tài khoản Ngân hàng", "BANK")

        self.cmb_tx_bank = QComboBox()
        self.spn_tx_amt = make_money_spinbox()
        self.inp_tx_partner = QLineEdit()
        self.inp_tx_partner.setClearButtonEnabled(True)
        attach_suggestions(self.inp_tx_partner, "tx_partner")
        self.inp_tx_desc = QLineEdit()
        attach_suggestions(self.inp_tx_desc, "tx_desc")
        self.inp_tx_desc.setPlaceholderText("")

        btn_add_tx = QPushButton("Ghi sổ")
        btn_add_tx.setProperty("variant", "primary")
        btn_add_tx.clicked.connect(self._save_voucher)

        form.addRow(self.lbl_fund_summary)
        form.addRow("Loại chứng từ:", self.cmb_tx_type)
        form.addRow("Nguồn tiền:", self.cmb_tx_channel)
        form.addRow("TK Ngân hàng:", self.cmb_tx_bank)
        form.addRow("Số tiền (*):", self.spn_tx_amt)
        form.addRow("Người nhận / nộp:", self.inp_tx_partner)
        form.addRow("Diễn giải (*):", self.inp_tx_desc)
        form.addRow("", btn_add_tx)

        self.tbl_cashbook = QTableWidget(0, 7)
        self.tbl_cashbook.setHorizontalHeaderLabels(["Mã GD", "Thời gian", "Thu / Chi", "Kênh quỹ", "Số tiền", "Đối tác", "Diễn giải"])
        self.tbl_cashbook.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.tbl_cashbook.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(0, 0, 0, 0)
        self.inp_tx_search = QLineEdit()
        self.inp_tx_search.setClearButtonEnabled(True)
        attach_suggestions(self.inp_tx_search, "search_cashbook")
        self.inp_tx_search.setPlaceholderText("Tìm mã, đối tác, diễn giải")
        self.inp_tx_search.textChanged.connect(self._load_cashbook)
        r_lay.addWidget(self.inp_tx_search)

        filter_row = QHBoxLayout()
        self.cmb_filter_type = QComboBox()
        self.cmb_filter_type.addItem("Thu và chi", "")
        self.cmb_filter_type.addItem("Chỉ thu", "INCOME")
        self.cmb_filter_type.addItem("Chỉ chi", "EXPENSE")
        self.cmb_filter_channel = QComboBox()
        self.cmb_filter_channel.addItem("Mọi nguồn tiền", "")
        self.cmb_filter_channel.addItem("Tiền mặt", "CASH")
        self.cmb_filter_channel.addItem("Ngân hàng", "BANK")
        self.cmb_filter_type.currentIndexChanged.connect(self._load_cashbook)
        self.cmb_filter_channel.currentIndexChanged.connect(self._load_cashbook)
        self.date_filter = DateFilter()
        self.date_filter.changed.connect(self._load_cashbook)
        filter_row.addWidget(self.cmb_filter_type)
        filter_row.addWidget(self.cmb_filter_channel)
        filter_row.addWidget(self.date_filter)
        self.category_buttons = []
        for label, code in (("Điện thoại", "DM-DT"), ("Máy tính bảng", "DM-MTB")):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setStyleSheet("QPushButton:checked { background:#2563eb; color:white; border-color:#2563eb; }")
            btn.setToolTip("Chỉ xem phiếu bán hàng thuộc danh mục này. Bấm lần nữa để bỏ lọc.")
            btn.setProperty("category_code", code)
            btn.toggled.connect(self._load_cashbook)
            self.category_buttons.append(btn)
            filter_row.addWidget(btn)
        filter_row.addStretch()
        r_lay.addLayout(filter_row)

        r_lay.addWidget(self.tbl_cashbook, 1)
        self.lbl_tx_summary = QLabel("")
        self.lbl_tx_summary.setStyleSheet("font-weight:bold; color:#1e3a8a;")
        tx_footer = QHBoxLayout()
        self.lbl_tx_summary.setWordWrap(True)
        tx_footer.addWidget(self.lbl_tx_summary, 1)
        btn_del_tx = QPushButton("Xoá phiếu")
        btn_del_tx.setProperty("variant", "danger")
        btn_del_tx.clicked.connect(self._delete_voucher)
        tx_footer.addWidget(btn_del_tx)
        tx_footer.addWidget(
            ExportButton(self.tbl_cashbook, "Sổ quỹ thu chi", note=self.date_filter.describe)
        )
        r_lay.addLayout(tx_footer)

        lay.addWidget(grp)
        lay.addWidget(right, 1)
        return w

    # ==================== TAB 3 & 4: KHÁCH HÀNG / NHÀ CUNG CẤP ====================
    def _build_partner_tab(self, search: QLineEdit, table: QTableWidget, headers, actions) -> QWidget:
        """actions: danh sách (chữ nút, kiểu, hàm xử lý); phần tử thứ 2 là hành động Sửa."""
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        bar.addWidget(search, 1)
        for text, variant, handler in actions:
            btn = QPushButton(text)
            if variant:
                btn.setProperty("variant", variant)
            btn.clicked.connect(lambda _=False, h=handler: h())
            bar.addWidget(btn)
        title = "Công nợ khách hàng" if table is self.tbl_customers else "Công nợ nhà cung cấp"
        bar.addWidget(ExportButton(table, title))
        lay.addLayout(bar)

        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setColumnHidden(0, True)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for col in range(3, len(headers)):
            table.setColumnWidth(col, 135)
        lay.addWidget(table, 1)
        return w

    def _build_customers_tab(self) -> QWidget:
        self.inp_c_search = QLineEdit()
        self.inp_c_search.setClearButtonEnabled(True)
        attach_suggestions(self.inp_c_search, "search_customer")
        self.inp_c_search.setPlaceholderText("Tìm tên, SĐT")
        self.inp_c_search.textChanged.connect(self._load_customers)
        self.tbl_customers = QTableWidget()
        return self._build_partner_tab(
            self.inp_c_search,
            self.tbl_customers,
            ["ID", "Mã KH", "Họ tên Khách hàng", "SĐT", "Nhóm", "Tổng đã mua", "Công nợ Phải thu"],
            [
                ("Thêm", "primary", self._add_customer),
                ("Sửa", "", self._edit_customer),
                ("Xoá", "danger", self._delete_customer),
                ("Thu nợ", "success", self._collect_debt),
            ],
        )

    def _build_suppliers_tab(self) -> QWidget:
        self.inp_s_search = QLineEdit()
        self.inp_s_search.setClearButtonEnabled(True)
        attach_suggestions(self.inp_s_search, "search_supplier")
        self.inp_s_search.setPlaceholderText("Tìm tên, SĐT, người liên hệ")
        self.inp_s_search.textChanged.connect(self._load_suppliers)
        self.tbl_suppliers = QTableWidget()
        return self._build_partner_tab(
            self.inp_s_search,
            self.tbl_suppliers,
            ["ID", "Mã NCC", "Tên Nhà cung cấp", "Người liên hệ", "SĐT", "Địa chỉ", "Tổng đã nhập", "Nợ Phải trả"],
            [
                ("Thêm", "primary", self._add_supplier),
                ("Sửa", "", self._edit_supplier),
                ("Xoá", "danger", self._delete_supplier),
                ("Trả nợ", "warning", self._pay_sup_debt),
            ],
        )

    # ==================== XỬ LÝ DỮ LIỆU ====================
    def refresh_data(self) -> None:
        banks = list_bank_accounts()
        self.banks_cache = {b["id"]: b for b in banks}
        self.tbl_banks.setRowCount(len(banks))
        self.cmb_tx_bank.clear()
        for i, b in enumerate(banks):
            self.tbl_banks.setItem(i, 0, QTableWidgetItem(str(b["id"])))
            self.tbl_banks.setItem(i, 1, QTableWidgetItem(b["bank_name"]))
            self.tbl_banks.setItem(i, 2, QTableWidgetItem(b["bank_bin"]))
            self.tbl_banks.setItem(i, 3, QTableWidgetItem(b["account_number"]))
            self.tbl_banks.setItem(i, 4, QTableWidgetItem(b["account_holder"]))
            self.tbl_banks.setItem(i, 5, QTableWidgetItem(format_vnd(b["current_balance"])))
            self.tbl_banks.setItem(i, 6, QTableWidgetItem("Mặc định" if b["is_default"] else ""))
            self.cmb_tx_bank.addItem(f"{b['bank_code']} - {b['account_number']}", b["id"])

        funds = get_fund_balances()
        self.lbl_fund_summary.setText(
            f"Quỹ Tiền mặt: {format_vnd(funds['cash_balance'])}\n"
            f"Tổng Ngân hàng: {format_vnd(funds['bank_total_balance'])}\n"
            f"Tổng Thanh khoản: {format_vnd(funds['total_liquid_funds'])}"
        )

        self._load_cashbook()
        self._load_customers()
        self._load_suppliers()

    def _load_cashbook(self) -> None:
        d1, d2 = self.date_filter.date_range()
        codes = [b.property("category_code") for b in self.category_buttons if b.isChecked()]
        txs = list_cashbook_transactions(
            date_from=d1,
            date_to=d2,
            channel=self.cmb_filter_channel.currentData() or "",
            tx_type=self.cmb_filter_type.currentData() or "",
            search=self.inp_tx_search.text(),
            category_codes=codes,
        )
        income = sum(t["amount"] for t in txs if t["tx_type"] == "INCOME")
        expense = sum(t["amount"] for t in txs if t["tx_type"] != "INCOME")
        sold = f"Đã bán: {count_sold_units(codes, d1, d2):g} máy | " if codes else ""
        self.lbl_tx_summary.setText(
            sold +
            f"{len(txs)} giao dịch | Thu: {format_vnd(income)} | Chi: {format_vnd(expense)}"
            f" | Chênh lệch: {format_vnd(income - expense)}"
        )
        self.tbl_cashbook.setRowCount(len(txs))
        for i, tx in enumerate(txs):
            code_item = QTableWidgetItem(tx["tx_code"])
            code_item.setData(Qt.ItemDataRole.UserRole, tx["id"])
            self.tbl_cashbook.setItem(i, 0, code_item)
            self.tbl_cashbook.setItem(i, 1, QTableWidgetItem(tx["tx_date"]))
            is_in = tx["tx_type"] == "INCOME"
            t_it = QTableWidgetItem("THU (+)" if is_in else "CHI (-)")
            t_it.setForeground(QColor("#16a34a" if is_in else "#dc2626"))
            self.tbl_cashbook.setItem(i, 2, t_it)
            self.tbl_cashbook.setItem(i, 3, QTableWidgetItem(tx["account_label"]))
            self.tbl_cashbook.setItem(i, 4, QTableWidgetItem(format_vnd(tx["amount"])))
            self.tbl_cashbook.setItem(i, 5, QTableWidgetItem(tx["counterparty_name"]))
            d_it = QTableWidgetItem(tx["description"])
            d_it.setToolTip(tx["description"])  # hoá đơn nhiều món: rê chuột để xem đủ
            self.tbl_cashbook.setItem(i, 6, d_it)

    def _reset_bank_form(self) -> None:
        self.editing_bank_id = None
        self.inp_acc_num.clear()
        self.inp_acc_holder.clear()
        self.inp_branch.clear()
        self.spn_open_bal.setValue(0)
        self.inp_bank_note.clear()

    def _load_bank_to_form(self) -> None:
        row = self.tbl_banks.currentRow()
        if row < 0:
            return
        bid = int(self.tbl_banks.item(row, 0).text())
        b = self.banks_cache.get(bid)
        if not b:
            return
        self.editing_bank_id = bid
        for i in range(self.cmb_vn_bank.count()):
            info = self.cmb_vn_bank.itemData(i)
            if info and info["bin"] == b["bank_bin"]:
                self.cmb_vn_bank.setCurrentIndex(i)
                break
        self.inp_acc_num.setText(b["account_number"])
        self.inp_acc_holder.setText(b["account_holder"])
        self.inp_branch.setText(b["branch"])
        self.spn_open_bal.setValue(float(b["opening_balance"]))
        self.chk_default_bank.setChecked(bool(b["is_default"]))
        self.inp_bank_note.setText(b["notes"])

    def _save_bank(self) -> None:
        b_meta = self.cmb_vn_bank.currentData()
        try:
            save_bank_account(
                {
                    "id": self.editing_bank_id,
                    "bank_code": b_meta["code"],
                    "bank_bin": b_meta["bin"],
                    "bank_name": b_meta["name"],
                    "account_number": self.inp_acc_num.text(),
                    "account_holder": self.inp_acc_holder.text(),
                    "branch": self.inp_branch.text(),
                    "opening_balance": self.spn_open_bal.value(),
                    "is_default": self.chk_default_bank.isChecked(),
                    "notes": self.inp_bank_note.text(),
                }
            )
            self._reset_bank_form()
            self.refresh_data()
            show_info(self, "Đã lưu Ngân hàng", "Tài khoản ngân hàng đã sẵn sàng để in Hoá đơn & tạo mã VietQR!")
        except Exception as exc:
            show_error(self, "Lỗi lưu Ngân hàng", str(exc))

    def _test_selected_bank_qr(self) -> None:
        row = self.tbl_banks.currentRow()
        bank = self.banks_cache.get(int(self.tbl_banks.item(row, 0).text())) if row >= 0 else get_default_bank_account()
        if not bank:
            show_info(self, "Chọn Ngân hàng", "Hãy lưu ít nhất 1 Tài khoản Ngân hàng trước.")
            return
        QrPaymentDialog(bank, 100_000, "TEST QR THANH LUONG MOBILE", self).exec()

    def _delete_selected_bank(self) -> None:
        row = self.tbl_banks.currentRow()
        if row < 0:
            return
        bid = int(self.tbl_banks.item(row, 0).text())
        if ask_confirm(self, "Xoá tài khoản", "Xoá hẳn tài khoản ngân hàng này? Chứng từ cũ vẫn giữ lại."):
            try:
                delete_bank_account(bid)
            except Exception as exc:
                show_error(self, "Không thể xoá", str(exc))
                return
            self._reset_bank_form()
            self.refresh_data()

    def _delete_voucher(self) -> None:
        row = self.tbl_cashbook.currentRow()
        if row < 0:
            show_info(self, "Chọn phiếu", "Hãy chọn phiếu thu / chi cần xoá.")
            return
        item = self.tbl_cashbook.item(row, 0)
        if not ask_confirm(self, "Xoá phiếu", f"Xoá hẳn phiếu {item.text()}? Số dư quỹ và công nợ liên quan sẽ được tính lại."):
            return
        try:
            delete_cashbook_voucher(item.data(Qt.ItemDataRole.UserRole))
        except Exception as exc:
            show_error(self, "Không thể xoá", str(exc))
            return
        self.refresh_data()

    def _save_voucher(self) -> None:
        try:
            create_cashbook_voucher(
                {
                    "tx_type": self.cmb_tx_type.currentData(),
                    "channel": self.cmb_tx_channel.currentData(),
                    "bank_account_id": self.cmb_tx_bank.currentData(),
                    "amount": self.spn_tx_amt.value(),
                    "counterparty_name": self.inp_tx_partner.text(),
                    "description": self.inp_tx_desc.text() or "Giao dịch thu chi vận hành",
                }
            )
            self.spn_tx_amt.setValue(0)
            self.inp_tx_desc.clear()
            self.refresh_data()
            show_info(self, "Thành công", "Đã ghi nhận vào Sổ quỹ!")
        except Exception as exc:
            show_error(self, "Lỗi", str(exc))

    @staticmethod
    def _selected_row_id(table: QTableWidget) -> Optional[int]:
        row = table.currentRow()
        if row < 0 or table.item(row, 0) is None:
            return None
        return int(table.item(row, 0).text())

    @staticmethod
    def _fill_row(table: QTableWidget, row: int, values) -> None:
        for col, value in enumerate(values):
            table.setItem(row, col, QTableWidgetItem(str(value or "")))

    def _load_customers(self) -> None:
        rows = list_customers(search=self.inp_c_search.text())
        self.tbl_customers.setRowCount(len(rows))
        for i, c in enumerate(rows):
            self._fill_row(
                self.tbl_customers,
                i,
                [
                    c["id"], c["code"], c["full_name"], format_phone(c["phone"]),
                    CUSTOMER_GROUP_LABELS.get(c["customer_group"], c["customer_group"]),
                    format_vnd(c["total_spent"]), format_vnd(c["debt_balance"]),
                ],
            )
            if float(c["debt_balance"]) > 0:
                self.tbl_customers.item(i, 6).setForeground(QColor("#dc2626"))

    def _load_suppliers(self) -> None:
        rows = list_suppliers(search=self.inp_s_search.text())
        self.tbl_suppliers.setRowCount(len(rows))
        for i, s in enumerate(rows):
            self._fill_row(
                self.tbl_suppliers,
                i,
                [
                    s["id"], s["code"], s["name"], s["contact_person"], format_phone(s["phone"]), s["address"],
                    format_vnd(s["total_purchased"]), format_vnd(s["debt_balance"]),
                ],
            )
            if float(s["debt_balance"]) > 0:
                self.tbl_suppliers.item(i, 7).setForeground(QColor("#dc2626"))

    def _add_customer(self) -> None:
        if CustomerDialog(parent=self).exec():
            self._load_customers()

    def _edit_customer(self) -> None:
        cid = self._selected_row_id(self.tbl_customers)
        if not cid:
            show_info(self, "Chọn khách hàng", "Hãy chọn khách hàng cần sửa.")
            return
        if CustomerDialog(get_customer(cid), self).exec():
            self._load_customers()

    def _delete_customer(self) -> None:
        cid = self._selected_row_id(self.tbl_customers)
        if cid and ask_confirm(self, "Xoá khách hàng", "Xoá hẳn khách hàng này? Công nợ còn lại của khách cũng mất."):
            try:
                delete_customer(cid)
                self._load_customers()
            except Exception as exc:
                show_error(self, "Không thể xoá", str(exc))

    def _add_supplier(self) -> None:
        if SupplierDialog(parent=self).exec():
            self._load_suppliers()

    def _edit_supplier(self) -> None:
        sid = self._selected_row_id(self.tbl_suppliers)
        if not sid:
            show_info(self, "Chọn Nhà cung cấp", "Hãy chọn Nhà cung cấp cần sửa.")
            return
        if SupplierDialog(get_supplier(sid), self).exec():
            self._load_suppliers()

    def _delete_supplier(self) -> None:
        sid = self._selected_row_id(self.tbl_suppliers)
        if sid and ask_confirm(self, "Xoá Nhà cung cấp", "Xoá hẳn nhà cung cấp này? Công nợ còn lại cũng mất."):
            try:
                delete_supplier(sid)
                self._load_suppliers()
            except Exception as exc:
                show_error(self, "Không thể xoá", str(exc))

    def _ask_payment(self, title: str, prompt: str, debt: float):
        """Hỏi số tiền (mặc định bằng số nợ) và nguồn tiền. Trả None nếu người dùng huỷ."""
        amt, ok = QInputDialog.getDouble(self, title, prompt, debt, 1, debt, 0)
        if not ok:
            return None
        bank = get_default_bank_account()
        options = ["Tiền mặt"]
        if bank:
            options.append(f"Chuyển khoản {bank['bank_code']} - {bank['account_number']}")
        picked, ok = QInputDialog.getItem(self, title, "Nguồn tiền:", options, 0, False)
        if not ok:
            return None
        use_bank = bank is not None and picked != options[0]
        return amt, ("BANK" if use_bank else "CASH"), (bank if use_bank else None)

    def _collect_debt(self) -> None:
        cid = self._selected_row_id(self.tbl_customers)
        if not cid:
            show_info(self, "Chọn khách hàng", "Hãy chọn khách hàng cần thu công nợ.")
            return
        cust = get_customer(cid)
        debt = float(cust["debt_balance"])
        if debt <= 0:
            show_info(self, "Không có công nợ", f"Khách '{cust['full_name']}' không còn nợ.")
            return
        picked = self._ask_payment("Thu Công nợ Khách hàng", f"Khách '{cust['full_name']}' đang nợ {format_vnd(debt)}. Số tiền thu:", debt)
        if not picked:
            return
        amt, channel, bank = picked
        try:
            if bank:
                QrPaymentDialog(bank, amt, f"THUNO {cust['code']}", self).exec()
                if not ask_confirm(self, "Xác nhận đã nhận tiền", f"Đã nhận được {format_vnd(amt)} vào tài khoản?"):
                    return
            collect_customer_debt(cid, amt, channel=channel, bank_account_id=bank["id"] if bank else None)
            self.refresh_data()
        except Exception as exc:
            show_error(self, "Lỗi thu nợ", str(exc))

    def _pay_sup_debt(self) -> None:
        sid = self._selected_row_id(self.tbl_suppliers)
        if not sid:
            show_info(self, "Chọn Nhà cung cấp", "Hãy chọn Nhà cung cấp cần trả nợ.")
            return
        sup = get_supplier(sid)
        debt = float(sup["debt_balance"])
        if debt <= 0:
            show_info(self, "Không có công nợ", f"Không còn nợ '{sup['name']}'.")
            return
        picked = self._ask_payment("Trả nợ Nhà cung cấp", f"Đang nợ '{sup['name']}' {format_vnd(debt)}. Số tiền trả:", debt)
        if not picked:
            return
        amt, channel, bank = picked
        try:
            pay_supplier_debt(sid, amt, channel=channel, bank_account_id=bank["id"] if bank else None)
            self.refresh_data()
            show_info(self, "Đã thanh toán", f"Đã ghi nhận trả công nợ {format_vnd(amt)} cho {sup['name']}.")
        except Exception as exc:
            show_error(self, "Lỗi trả nợ", str(exc))

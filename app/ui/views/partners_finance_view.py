"""Màn hình Quản lý Khách hàng, Nhà cung cấp, Công nợ, Tài khoản Ngân hàng (VietQR) & Sổ Quỹ Thu Chi."""

from __future__ import annotations

from typing import Optional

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

from app.services.finance_service import (
    create_cashbook_voucher,
    get_fund_balances,
    list_cashbook_transactions,
)
from app.services.partner_service import (
    collect_customer_debt,
    list_customers,
    list_suppliers,
    pay_supplier_debt,
    save_customer,
    save_supplier,
)
from app.services.settings_service import (
    delete_bank_account,
    get_default_bank_account,
    list_bank_accounts,
    save_bank_account,
)
from app.ui.dialogs.qr_preview_dialog import QrPaymentDialog
from app.ui.theme import ask_confirm, make_money_spinbox, show_error, show_info
from app.utils.constants import VIETNAM_BANKS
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
        tabs.addTab(self._build_bank_tab(), "Tài khoản Ngân hàng (In Hoá đơn & VietQR)")
        tabs.addTab(self._build_cashbook_tab(), "Sổ Quỹ Tiền mặt - Ngân hàng & Thu Chi")
        tabs.addTab(self._build_customers_tab(), "Khách hàng & Công nợ Phải thu")
        tabs.addTab(self._build_suppliers_tab(), "Nhà cung cấp & Công nợ Phải trả")
        root.addWidget(tabs)

    # ==================== TAB 1: TÀI KHOẢN NGÂN HÀNG ====================
    def _build_bank_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp = QGroupBox("Thêm / Cập nhật Tài khoản Ngân hàng nhận tiền")
        grp.setMaximumWidth(410)
        form = QFormLayout(grp)

        self.cmb_vn_bank = QComboBox()
        for b in VIETNAM_BANKS:
            self.cmb_vn_bank.addItem(f"{b['code']} ({b['bin']}) - {b['name']}", b)

        self.inp_acc_num = QLineEdit()
        self.inp_acc_num.setPlaceholderText("Nhập chính xác Số tài khoản ngân hàng...")
        self.inp_acc_holder = QLineEdit()
        self.inp_acc_holder.setPlaceholderText("VD: NGUYEN THANH LUONG")
        self.inp_branch = QLineEdit()
        self.spn_open_bal = make_money_spinbox()
        self.chk_default_bank = QCheckBox("Đặt làm Tài khoản mặc định khi in Hoá đơn & QR")
        self.chk_default_bank.setChecked(True)
        self.inp_bank_note = QLineEdit()

        btn_save_b = QPushButton("Lưu Tài khoản Ngân hàng")
        btn_save_b.setProperty("variant", "primary")
        btn_save_b.clicked.connect(self._save_bank)

        btn_reset_b = QPushButton("Làm mới Form")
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
        btn_test_qr = QPushButton("Xem thử Mã VietQR Chuyển khoản")
        btn_test_qr.setProperty("variant", "success")
        btn_test_qr.clicked.connect(self._test_selected_bank_qr)

        btn_del_b = QPushButton("Xoá Tài khoản")
        btn_del_b.setProperty("variant", "danger")
        btn_del_b.clicked.connect(self._delete_selected_bank)
        act_row.addWidget(QLabel("<b>Danh sách Tài khoản Ngân hàng của Thành Lương Mobile:</b>"))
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

        grp = QGroupBox("Lập Phiếu Thu / Phiếu Chi Vận hành")
        grp.setMaximumWidth(370)
        form = QFormLayout(grp)

        self.lbl_fund_summary = QLabel("")
        self.lbl_fund_summary.setWordWrap(True)
        self.lbl_fund_summary.setStyleSheet("background:#eff6ff; padding:8px; border-radius:6px; font-weight:bold; color:#1e3a8a;")

        self.cmb_tx_type = QComboBox()
        self.cmb_tx_type.addItem("Phiếu CHI (Mặt bằng, Điện nước, Ship, Vật tư...)", "EXPENSE")
        self.cmb_tx_type.addItem("Phiếu THU ngoài bán hàng", "INCOME")

        self.cmb_tx_channel = QComboBox()
        self.cmb_tx_channel.addItem("Quỹ Tiền mặt", "CASH")
        self.cmb_tx_channel.addItem("Tài khoản Ngân hàng", "BANK")

        self.cmb_tx_bank = QComboBox()
        self.spn_tx_amt = make_money_spinbox()
        self.inp_tx_partner = QLineEdit()
        self.inp_tx_desc = QLineEdit()
        self.inp_tx_desc.setPlaceholderText("VD: Trả tiền điện tháng 12 / Phí gửi hàng ViettelPost...")

        btn_add_tx = QPushButton("Ghi Sổ Quỹ")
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

        lay.addWidget(grp)
        lay.addWidget(self.tbl_cashbook, 1)
        return w

    # ==================== TAB 3: KHÁCH HÀNG & CÔNG NỢ ====================
    def _build_customers_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp = QGroupBox("Thêm Khách hàng mới")
        grp.setMaximumWidth(340)
        form = QFormLayout(grp)
        self.inp_c_name = QLineEdit()
        self.inp_c_phone = QLineEdit()
        self.inp_c_cccd = QLineEdit()
        self.inp_c_addr = QLineEdit()
        self.cmb_c_group = QComboBox()
        for code, lbl in [("RETAIL", "Khách lẻ"), ("VIP", "Khách thân thiết VIP"), ("DEALER", "Thợ / Đại lý"), ("PROJECT", "Khách Dự án")]:
            self.cmb_c_group.addItem(lbl, code)
        btn_save_c = QPushButton("Lưu Khách hàng")
        btn_save_c.setProperty("variant", "primary")
        btn_save_c.clicked.connect(self._save_customer)
        form.addRow("Họ tên (*):", self.inp_c_name)
        form.addRow("Số điện thoại:", self.inp_c_phone)
        form.addRow("Số CCCD:", self.inp_c_cccd)
        form.addRow("Địa chỉ:", self.inp_c_addr)
        form.addRow("Nhóm khách:", self.cmb_c_group)
        form.addRow("", btn_save_c)

        right = QVBoxLayout()
        bar = QHBoxLayout()
        self.inp_c_search = QLineEdit()
        self.inp_c_search.setPlaceholderText("Tìm khách hàng theo tên, SĐT...")
        self.inp_c_search.textChanged.connect(self._load_customers)
        btn_collect = QPushButton("Thu Công Nợ Khách + Tạo Mã QR")
        btn_collect.setProperty("variant", "success")
        btn_collect.clicked.connect(self._collect_debt)
        bar.addWidget(self.inp_c_search, 1)
        bar.addWidget(btn_collect)
        right.addLayout(bar)

        self.tbl_customers = QTableWidget(0, 7)
        self.tbl_customers.setHorizontalHeaderLabels(["ID", "Mã KH", "Họ tên Khách hàng", "SĐT", "Nhóm", "Tổng đã mua", "Công nợ Phải thu"])
        self.tbl_customers.setColumnHidden(0, True)
        self.tbl_customers.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_customers.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_customers.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        right.addWidget(self.tbl_customers, 1)

        lay.addWidget(grp)
        lay.addLayout(right, 1)
        return w

    # ==================== TAB 4: NHÀ CUNG CẤP ====================
    def _build_suppliers_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp = QGroupBox("Thêm Nhà cung cấp")
        grp.setMaximumWidth(360)
        form = QFormLayout(grp)
        self.inp_s_name = QLineEdit()
        self.inp_s_phone = QLineEdit()
        self.inp_s_addr = QLineEdit()
        self.cmb_s_bank = QComboBox()
        self.cmb_s_bank.addItem("-- Ngân hàng của NCC (nếu có) --", None)
        for b in VIETNAM_BANKS:
            self.cmb_s_bank.addItem(f"{b['code']} - {b['bin']}", b)
        self.inp_s_acc = QLineEdit()
        self.inp_s_holder = QLineEdit()
        btn_save_s = QPushButton("Lưu Nhà cung cấp")
        btn_save_s.setProperty("variant", "primary")
        btn_save_s.clicked.connect(self._save_supplier)
        form.addRow("Tên Nhà cung cấp (*):", self.inp_s_name)
        form.addRow("SĐT liên hệ:", self.inp_s_phone)
        form.addRow("Địa chỉ:", self.inp_s_addr)
        form.addRow("Ngân hàng NCC:", self.cmb_s_bank)
        form.addRow("Số TK NCC:", self.inp_s_acc)
        form.addRow("Chủ TK NCC:", self.inp_s_holder)
        form.addRow("", btn_save_s)

        right = QVBoxLayout()
        bar = QHBoxLayout()
        self.inp_s_search = QLineEdit()
        self.inp_s_search.setPlaceholderText("Tìm nhà cung cấp...")
        self.inp_s_search.textChanged.connect(self._load_suppliers)
        btn_pay_sup = QPushButton("Trả Công Nợ NCC")
        btn_pay_sup.setProperty("variant", "warning")
        btn_pay_sup.clicked.connect(self._pay_sup_debt)
        bar.addWidget(self.inp_s_search, 1)
        bar.addWidget(btn_pay_sup)
        right.addLayout(bar)

        self.tbl_suppliers = QTableWidget(0, 6)
        self.tbl_suppliers.setHorizontalHeaderLabels(["ID", "Mã NCC", "Tên Nhà cung cấp", "SĐT", "Tổng đã nhập", "Nợ Phải trả NCC"])
        self.tbl_suppliers.setColumnHidden(0, True)
        self.tbl_suppliers.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_suppliers.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_suppliers.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        right.addWidget(self.tbl_suppliers, 1)

        lay.addWidget(grp)
        lay.addLayout(right, 1)
        return w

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
            self.tbl_banks.setItem(i, 6, QTableWidgetItem("Mặc định ★" if b["is_default"] else ""))
            self.cmb_tx_bank.addItem(f"{b['bank_code']} - {b['account_number']}", b["id"])

        funds = get_fund_balances()
        self.lbl_fund_summary.setText(
            f"Quỹ Tiền mặt: {format_vnd(funds['cash_balance'])}\n"
            f"Tổng Ngân hàng: {format_vnd(funds['bank_total_balance'])}\n"
            f"Tổng Thanh khoản: {format_vnd(funds['total_liquid_funds'])}"
        )

        txs = list_cashbook_transactions()
        self.tbl_cashbook.setRowCount(len(txs))
        for i, tx in enumerate(txs):
            self.tbl_cashbook.setItem(i, 0, QTableWidgetItem(tx["tx_code"]))
            self.tbl_cashbook.setItem(i, 1, QTableWidgetItem(tx["tx_date"]))
            is_in = tx["tx_type"] == "INCOME"
            t_it = QTableWidgetItem("THU (+)" if is_in else "CHI (-)")
            t_it.setForeground(QColor("#16a34a" if is_in else "#dc2626"))
            self.tbl_cashbook.setItem(i, 2, t_it)
            self.tbl_cashbook.setItem(i, 3, QTableWidgetItem(tx["account_label"]))
            self.tbl_cashbook.setItem(i, 4, QTableWidgetItem(format_vnd(tx["amount"])))
            self.tbl_cashbook.setItem(i, 5, QTableWidgetItem(tx["counterparty_name"]))
            self.tbl_cashbook.setItem(i, 6, QTableWidgetItem(tx["description"]))

        self._load_customers()
        self._load_suppliers()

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
        if ask_confirm(self, "Xoá tài khoản", "Bạn muốn xoá tài khoản ngân hàng này?"):
            delete_bank_account(bid)
            self._reset_bank_form()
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

    def _load_customers(self) -> None:
        rows = list_customers(search=self.inp_c_search.text())
        self.tbl_customers.setRowCount(len(rows))
        for i, c in enumerate(rows):
            self.tbl_customers.setItem(i, 0, QTableWidgetItem(str(c["id"])))
            self.tbl_customers.setItem(i, 1, QTableWidgetItem(c["code"]))
            self.tbl_customers.setItem(i, 2, QTableWidgetItem(c["full_name"]))
            self.tbl_customers.setItem(i, 3, QTableWidgetItem(c["phone"]))
            self.tbl_customers.setItem(i, 4, QTableWidgetItem(c["customer_group"]))
            self.tbl_customers.setItem(i, 5, QTableWidgetItem(format_vnd(c["total_spent"])))
            d_it = QTableWidgetItem(format_vnd(c["debt_balance"]))
            if float(c["debt_balance"]) > 0:
                d_it.setForeground(QColor("#dc2626"))
            self.tbl_customers.setItem(i, 6, d_it)

    def _save_customer(self) -> None:
        try:
            save_customer(
                {
                    "full_name": self.inp_c_name.text(),
                    "phone": self.inp_c_phone.text(),
                    "id_card_number": self.inp_c_cccd.text(),
                    "address": self.inp_c_addr.text(),
                    "customer_group": self.cmb_c_group.currentData(),
                }
            )
            self.inp_c_name.clear()
            self.inp_c_phone.clear()
            self.inp_c_cccd.clear()
            self.inp_c_addr.clear()
            self._load_customers()
        except Exception as exc:
            show_error(self, "Lỗi", str(exc))

    def _collect_debt(self) -> None:
        row = self.tbl_customers.currentRow()
        if row < 0:
            show_info(self, "Chọn khách hàng", "Hãy chọn khách hàng cần thu công nợ.")
            return
        cid = int(self.tbl_customers.item(row, 0).text())
        cname = self.tbl_customers.item(row, 2).text()
        amt, ok = QInputDialog.getDouble(self, "Thu Công nợ Khách hàng", f"Nhập số tiền khách '{cname}' thanh toán:", 500_000, 1_000, 99_000_000_000, 0)
        if not ok:
            return
        def_bank = get_default_bank_account()
        collect_customer_debt(cid, amt, channel="BANK" if def_bank else "CASH", bank_account_id=def_bank["id"] if def_bank else None)
        self.refresh_data()
        if def_bank:
            QrPaymentDialog(def_bank, amt, f"THUNO {cname}", self).exec()

    def _load_suppliers(self) -> None:
        rows = list_suppliers(search=self.inp_s_search.text())
        self.tbl_suppliers.setRowCount(len(rows))
        for i, s in enumerate(rows):
            self.tbl_suppliers.setItem(i, 0, QTableWidgetItem(str(s["id"])))
            self.tbl_suppliers.setItem(i, 1, QTableWidgetItem(s["code"]))
            self.tbl_suppliers.setItem(i, 2, QTableWidgetItem(s["name"]))
            self.tbl_suppliers.setItem(i, 3, QTableWidgetItem(s["phone"]))
            self.tbl_suppliers.setItem(i, 4, QTableWidgetItem(format_vnd(s["total_purchased"])))
            self.tbl_suppliers.setItem(i, 5, QTableWidgetItem(format_vnd(s["debt_balance"])))

    def _save_supplier(self) -> None:
        b_meta = self.cmb_s_bank.currentData()
        try:
            save_supplier(
                {
                    "name": self.inp_s_name.text(),
                    "phone": self.inp_s_phone.text(),
                    "address": self.inp_s_addr.text(),
                    "bank_bin": b_meta["bin"] if b_meta else "",
                    "bank_name": b_meta["name"] if b_meta else "",
                    "bank_account": self.inp_s_acc.text(),
                    "bank_holder": self.inp_s_holder.text(),
                }
            )
            self.inp_s_name.clear()
            self.inp_s_phone.clear()
            self.inp_s_acc.clear()
            self._load_suppliers()
        except Exception as exc:
            show_error(self, "Lỗi", str(exc))

    def _pay_sup_debt(self) -> None:
        row = self.tbl_suppliers.currentRow()
        if row < 0:
            show_info(self, "Chọn Nhà cung cấp", "Hãy chọn Nhà cung cấp cần trả nợ.")
            return
        sid = int(self.tbl_suppliers.item(row, 0).text())
        sname = self.tbl_suppliers.item(row, 2).text()
        amt, ok = QInputDialog.getDouble(self, "Trả nợ Nhà cung cấp", f"Nhập số tiền thanh toán cho '{sname}':", 1_000_000, 1_000, 99_000_000_000, 0)
        if not ok:
            return
        def_bank = get_default_bank_account()
        pay_supplier_debt(sid, amt, channel="BANK" if def_bank else "CASH", bank_account_id=def_bank["id"] if def_bank else None)
        self.refresh_data()
        show_info(self, "Đã thanh toán", f"Đã ghi nhận trả công nợ {format_vnd(amt)} cho {sname}.")

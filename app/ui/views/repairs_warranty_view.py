"""Màn hình Tiếp nhận Sửa chữa & Tra cứu Bảo hành theo IMEI / SĐT."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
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

from app.ui.widgets.customer_suggest import attach_customer_suggestions
from app.ui.widgets.suggest import attach_suggestions
from app.utils.text_format import format_phone
from app.ui.widgets.number_inputs import install_phone_format
from app.services.repair_service import delete_repair_ticket, get_repair_ticket, list_repair_tickets, save_repair_ticket
from app.services.sales_service import lookup_warranty_records, remove_warranty_record
from app.ui.dialogs.warranty_dialog import WarrantyDeviceDialog
from app.services.settings_service import get_shop_settings, list_bank_accounts
from app.ui.dialogs.qr_preview_dialog import QrPaymentDialog
from app.ui.theme import ask_confirm, make_money_spinbox, show_error, show_info
from app.ui.widgets.date_filter import DateFilter
from app.ui.widgets.export_button import ExportButton
from app.utils.constants import REPAIR_STATUS_LABELS
from app.utils.printer_engine import open_print_preview_dialog, render_repair_ticket_html
from app.utils.vn_money import format_vnd


class RepairsWarrantyView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.current_ticket_id: Optional[int] = None
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        tabs = QTabWidget()
        tabs.addTab(self._build_repairs_tab(), "Phiếu sửa chữa")
        tabs.addTab(self._build_warranty_lookup_tab(), "Tra bảo hành")
        root.addWidget(tabs)

    def _build_repairs_tab(self) -> QWidget:
        w = QWidget()
        split = QSplitter(Qt.Orientation.Horizontal, w)
        lay = QHBoxLayout(w)
        lay.addWidget(split)

        left = QWidget()
        l_lay = QVBoxLayout(left)
        bar = QHBoxLayout()
        self.inp_rep_search = QLineEdit()
        self.inp_rep_search.setClearButtonEnabled(True)
        attach_suggestions(self.inp_rep_search, "search_repair")
        self.inp_rep_search.setPlaceholderText("Tìm mã, khách, SĐT, máy")
        self.inp_rep_search.textChanged.connect(self._load_tickets)
        btn_new = QPushButton("Phiếu mới")
        btn_new.setProperty("variant", "primary")
        btn_new.clicked.connect(self._clear_form)
        bar.addWidget(self.inp_rep_search, 1)
        bar.addWidget(btn_new)
        l_lay.addLayout(bar)

        filter_row = QHBoxLayout()
        self.date_filter = DateFilter()
        self.date_filter.changed.connect(self._load_tickets)
        self.cmb_status_filter = QComboBox()
        self.cmb_status_filter.addItem("Tất cả trạng thái", "")
        for key, label in REPAIR_STATUS_LABELS.items():
            self.cmb_status_filter.addItem(label, key)
        self.cmb_status_filter.currentIndexChanged.connect(self._load_tickets)
        filter_row.addWidget(self.cmb_status_filter)
        filter_row.addStretch()
        self.repair_filter_row = filter_row
        l_lay.addLayout(filter_row)
        l_lay.addWidget(self.date_filter)

        self.tbl_tickets = QTableWidget(0, 6)
        self.tbl_tickets.setHorizontalHeaderLabels(["ID", "Mã Phiếu", "Khách hàng", "Thiết bị", "Tổng thu", "Trạng thái"])
        self.repair_filter_row.addWidget(
            ExportButton(self.tbl_tickets, "Danh sách phiếu sửa chữa", note=self.date_filter.describe)
        )
        self.tbl_tickets.setColumnHidden(0, True)
        self.tbl_tickets.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tbl_tickets.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_tickets.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_tickets.itemSelectionChanged.connect(self._on_ticket_picked)
        l_lay.addWidget(self.tbl_tickets, 1)

        right = QGroupBox("Chi tiết phiếu")
        right.setMinimumWidth(420)
        form = QFormLayout(right)

        self.cmb_type = QComboBox()
        self.cmb_type.addItem("Sửa chữa dịch vụ có thu phí", "REPAIR")
        self.cmb_type.addItem("Bảo hành miễn phí / Hỗ trợ", "WARRANTY")

        self.inp_cust_name = QLineEdit()

        self.inp_cust_name.setClearButtonEnabled(True)
        self.inp_cust_phone = QLineEdit()
        self.inp_cust_phone.setClearButtonEnabled(True)
        install_phone_format(self.inp_cust_phone)
        self.cust_completers = attach_customer_suggestions(self.inp_cust_name, self.inp_cust_phone)
        self.inp_device = QLineEdit()
        attach_suggestions(self.inp_device, "device_model")
        self.inp_imei = QLineEdit()
        self.inp_passcode = QLineEdit()
        self.inp_accessories = QLineEdit("Chỉ thân máy")
        attach_suggestions(self.inp_accessories, "accessories")
        self.inp_cond = QLineEdit()
        attach_suggestions(self.inp_cond, "condition_in")
        self.inp_cond.setPlaceholderText("")
        self.inp_problem = QLineEdit()
        attach_suggestions(self.inp_problem, "problem_desc")
        self.inp_diagnosis = QLineEdit()
        attach_suggestions(self.inp_diagnosis, "diagnosis_note")
        self.inp_promised = QLineEdit(datetime.now().strftime("%Y-%m-%d 18:00"))

        self.spn_parts_cost = make_money_spinbox()
        self.spn_parts_price = make_money_spinbox()
        self.spn_labor = make_money_spinbox()
        self.spn_paid = make_money_spinbox()

        self.spn_parts_price.valueChanged.connect(self._update_total_lbl)
        self.spn_labor.valueChanged.connect(self._update_total_lbl)
        self.lbl_total = QLabel("0 ₫")
        self.lbl_total.setStyleSheet("font-size:16px; font-weight:bold; color:#dc2626;")

        self.cmb_status = QComboBox()
        for k, lbl in REPAIR_STATUS_LABELS.items():
            self.cmb_status.addItem(lbl, k)

        self.cmb_channel = QComboBox()
        self.cmb_channel.addItem("Thu Tiền mặt", "CASH")
        self.cmb_channel.addItem("Chuyển khoản Ngân hàng (QR)", "BANK")
        self.cmb_bank = QComboBox()

        form.addRow("Loại phiếu:", self.cmb_type)
        form.addRow("Tên khách hàng (*):", self.inp_cust_name)
        form.addRow("Số điện thoại:", self.inp_cust_phone)
        form.addRow("Tên máy / Thiết bị (*):", self.inp_device)
        form.addRow("IMEI / Serial:", self.inp_imei)
        form.addRow("Mật khẩu màn hình:", self.inp_passcode)
        form.addRow("Phụ kiện kèm theo:", self.inp_accessories)
        form.addRow("Tình trạng lúc nhận:", self.inp_cond)
        form.addRow("Mô tả lỗi (*):", self.inp_problem)
        form.addRow("Xử lý kỹ thuật:", self.inp_diagnosis)
        form.addRow("Vốn linh kiện đầu vào:", self.spn_parts_cost)
        form.addRow("Giá linh kiện thu khách:", self.spn_parts_price)
        form.addRow("Tiền công sửa / Thiết kế:", self.spn_labor)
        form.addRow("TỔNG CHI PHÍ:", self.lbl_total)
        form.addRow("Khách đã thanh toán:", self.spn_paid)
        form.addRow("Kênh thanh toán:", self.cmb_channel)
        form.addRow("TK Ngân hàng (QR):", self.cmb_bank)
        form.addRow("Ngày giờ hẹn trả:", self.inp_promised)
        form.addRow("Trạng thái xử lý:", self.cmb_status)

        act = QHBoxLayout()
        btn_save = QPushButton("Lưu")
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(lambda: self._save_ticket(do_print=False))

        btn_print = QPushButton("Lưu và in")
        btn_print.setProperty("variant", "success")
        btn_print.clicked.connect(lambda: self._save_ticket(do_print=True))

        btn_qr = QPushButton("Mã QR")
        btn_qr.clicked.connect(self._show_qr)
        act.addWidget(btn_save)
        act.addWidget(btn_print)
        act.addWidget(btn_qr)
        btn_delete = QPushButton("Xoá")
        btn_delete.setProperty("variant", "danger")
        btn_delete.clicked.connect(self._delete_ticket)
        act.addWidget(btn_delete)
        form.addRow(act)

        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        return w

    def _build_warranty_lookup_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        s_row = QHBoxLayout()
        self.inp_w_query = QLineEdit()
        self.inp_w_query.setClearButtonEnabled(True)
        attach_suggestions(self.inp_w_query, "search_warranty")
        self.inp_w_query.setProperty("keepEnter", True)
        self.inp_w_query.setPlaceholderText("Tên máy, IMEI, khách, SĐT hoặc mã hoá đơn")
        self.inp_w_query.textChanged.connect(self._run_warranty_lookup)
        btn_check = QPushButton("Tra cứu")
        btn_check.setProperty("variant", "primary")
        btn_check.clicked.connect(self._run_warranty_lookup)
        s_row.addWidget(self.inp_w_query, 1)
        s_row.addWidget(btn_check)
        btn_add_device = QPushButton("Thêm thiết bị")
        btn_add_device.clicked.connect(self._add_warranty_device)
        s_row.addWidget(btn_add_device)
        btn_remove = QPushButton("Xoá")
        btn_remove.setProperty("variant", "danger")
        btn_remove.clicked.connect(self._remove_warranty)
        s_row.addWidget(btn_remove)
        lay.addLayout(s_row)

        self.tbl_warranty = QTableWidget(0, 7)
        self.tbl_warranty.setHorizontalHeaderLabels(
            ["Mã Hoá đơn", "Ngày bắt đầu", "Khách hàng - SĐT", "Sản phẩm", "IMEI / Serial", "Hạn Bảo hành", "Tình trạng BH"]
        )
        self.tbl_warranty.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tbl_warranty.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_warranty.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        lay.addWidget(self.tbl_warranty, 1)
        s_row.addWidget(ExportButton(self.tbl_warranty, "Tra cứu bảo hành"))
        return w

    def refresh_data(self) -> None:
        self.cmb_bank.clear()
        self.cmb_bank.addItem("-- Không chọn --", None)
        banks = list_bank_accounts(active_only=True)
        for b in banks:
            self.cmb_bank.addItem(f"{b['bank_code']} - {b['account_number']}", b["id"])
        if banks:
            self.cmb_bank.setCurrentIndex(1)
        self._load_tickets()
        self._run_warranty_lookup()

    def _load_tickets(self) -> None:
        d1, d2 = self.date_filter.date_range()
        rows = list_repair_tickets(
            search=self.inp_rep_search.text(),
            status=self.cmb_status_filter.currentData() or "",
            date_from=d1,
            date_to=d2,
        )
        self.tbl_tickets.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.tbl_tickets.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.tbl_tickets.setItem(i, 1, QTableWidgetItem(r["ticket_code"]))
            self.tbl_tickets.setItem(i, 2, QTableWidgetItem(f"{r['customer_name']} ({format_phone(r['customer_phone'])})"))
            self.tbl_tickets.setItem(i, 3, QTableWidgetItem(r["device_model"]))
            self.tbl_tickets.setItem(i, 4, QTableWidgetItem(format_vnd(r["total_charge"])))
            self.tbl_tickets.setItem(i, 5, QTableWidgetItem(REPAIR_STATUS_LABELS.get(r["status"], r["status"])))

    def _clear_form(self) -> None:
        self.current_ticket_id = None
        self.inp_cust_name.clear()
        self.inp_cust_phone.clear()
        self.inp_device.clear()
        self.inp_imei.clear()
        self.inp_passcode.clear()
        self.inp_cond.clear()
        self.inp_problem.clear()
        self.inp_diagnosis.clear()
        self.spn_parts_cost.setValue(0)
        self.spn_parts_price.setValue(0)
        self.spn_labor.setValue(0)
        self.spn_paid.setValue(0)
        self.cmb_status.setCurrentIndex(0)
        self.cmb_type.setCurrentIndex(0)
        self.cmb_channel.setCurrentIndex(0)
        self.inp_accessories.setText("Chỉ thân máy")
        self.inp_promised.setText(datetime.now().strftime("%Y-%m-%d 18:00"))

    def _delete_ticket(self) -> None:
        if not self.current_ticket_id:
            show_info(self, "Chọn phiếu", "Hãy chọn phiếu sửa chữa cần xoá.")
            return
        if not ask_confirm(
            self, "Xoá phiếu sửa chữa", "Xoá phiếu này? Tiền phiếu đã ghi vào Sổ quỹ cũng được hoàn tác."
        ):
            return
        try:
            delete_repair_ticket(self.current_ticket_id)
        except Exception as exc:
            show_error(self, "Không thể xoá", str(exc))
            return
        self._clear_form()
        self._load_tickets()

    def _on_ticket_picked(self) -> None:
        row = self.tbl_tickets.currentRow()
        if row < 0:
            return
        tid = int(self.tbl_tickets.item(row, 0).text())
        tk = get_repair_ticket(tid)
        self.current_ticket_id = tid
        self.cmb_type.setCurrentIndex(max(0, self.cmb_type.findData(tk["ticket_type"])))
        self.cmb_bank.setCurrentIndex(max(0, self.cmb_bank.findData(tk["bank_account_id"])))
        self.inp_cust_name.setText(tk["customer_name"])
        self.inp_cust_phone.setText(tk["customer_phone"])
        self.inp_device.setText(tk["device_model"])
        self.inp_imei.setText(tk["imei_serial"])
        self.inp_passcode.setText(tk["device_passcode"])
        self.inp_accessories.setText(tk["accessories"])
        self.inp_cond.setText(tk["condition_in"])
        self.inp_problem.setText(tk["problem_desc"])
        self.inp_diagnosis.setText(tk["diagnosis_note"])
        self.spn_parts_cost.setValue(float(tk["parts_cost_total"]))
        self.spn_parts_price.setValue(float(tk["parts_price_total"]))
        self.spn_labor.setValue(float(tk["labor_fee"]))
        self.spn_paid.setValue(float(tk["paid_amount"]))
        self.inp_promised.setText(tk["promised_date"])
        for i in range(self.cmb_status.count()):
            if self.cmb_status.itemData(i) == tk["status"]:
                self.cmb_status.setCurrentIndex(i)
                break

    def _update_total_lbl(self) -> None:
        self.lbl_total.setText(format_vnd(self.spn_parts_price.value() + self.spn_labor.value()))

    def _save_ticket(self, do_print: bool = False) -> None:
        try:
            tk = save_repair_ticket(
                {
                    "id": self.current_ticket_id,
                    "ticket_type": self.cmb_type.currentData(),
                    "customer_name": self.inp_cust_name.text(),
                    "customer_phone": self.inp_cust_phone.text(),
                    "device_model": self.inp_device.text(),
                    "imei_serial": self.inp_imei.text(),
                    "device_passcode": self.inp_passcode.text(),
                    "accessories": self.inp_accessories.text(),
                    "condition_in": self.inp_cond.text(),
                    "problem_desc": self.inp_problem.text(),
                    "diagnosis_note": self.inp_diagnosis.text(),
                    "parts_cost_total": self.spn_parts_cost.value(),
                    "parts_price_total": self.spn_parts_price.value(),
                    "labor_fee": self.spn_labor.value(),
                    "paid_amount": self.spn_paid.value(),
                    "payment_channel": self.cmb_channel.currentData(),
                    "bank_account_id": self.cmb_bank.currentData(),
                    "promised_date": self.inp_promised.text(),
                    "status": self.cmb_status.currentData(),
                }
            )
            self.current_ticket_id = tk["id"]
            self._load_tickets()
            if do_print:
                shop = get_shop_settings()
                html_doc = render_repair_ticket_html(tk, shop, tk.get("bank_account"))
                open_print_preview_dialog(self, html_doc, paper_size="A5", default_printer_name=shop.get("default_printer_name", ""))
            else:
                show_info(self, "Đã lưu", f"Đã lưu phiếu {tk['ticket_code']}!")
        except Exception as exc:
            show_error(self, "Lỗi lưu phiếu sửa chữa", str(exc))

    def _show_qr(self) -> None:
        if not self.current_ticket_id:
            show_info(self, "Lưu phiếu trước", "Vui lòng lưu phiếu trước khi mở mã QR.")
            return
        tk = get_repair_ticket(self.current_ticket_id)
        bank = tk.get("bank_account")
        if not bank:
            show_info(self, "Chưa có Ngân hàng", "Vui lòng chọn Tài khoản Ngân hàng cho phiếu.")
            return
        remain = max(0.0, float(tk["total_charge"]) - float(tk["paid_amount"]))
        QrPaymentDialog(bank, remain or float(tk["total_charge"]), f"TLM {tk['ticket_code']}", self).exec()

    def _add_warranty_device(self) -> None:
        if WarrantyDeviceDialog(self).exec():
            self.inp_w_query.clear()
            self._run_warranty_lookup()

    def _remove_warranty(self) -> None:
        row = self.tbl_warranty.currentRow()
        if row < 0:
            show_info(self, "Chọn thiết bị", "Hãy chọn thiết bị cần xoá khỏi danh sách bảo hành.")
            return
        name = self.tbl_warranty.item(row, 3).text()
        if not ask_confirm(self, "Xoá bảo hành", f"Xoá '{name}' khỏi danh sách bảo hành?"):
            return
        try:
            remove_warranty_record(*self.tbl_warranty.item(row, 0).data(Qt.ItemDataRole.UserRole))
        except Exception as exc:
            show_error(self, "Không thể xoá", str(exc))
            return
        self._run_warranty_lookup()

    def set_warranty_search(self, query: str) -> None:
        self.inp_w_query.setText(query)
        self._run_warranty_lookup()

    def _run_warranty_lookup(self) -> None:
        rows = lookup_warranty_records(self.inp_w_query.text())
        today = datetime.now().strftime("%Y-%m-%d")
        self.tbl_warranty.setRowCount(len(rows))
        for i, r in enumerate(rows):
            first = QTableWidgetItem(r["invoice_code"])
            first.setData(Qt.ItemDataRole.UserRole, (r["sales_item_id"], r["device_id"]))
            self.tbl_warranty.setItem(i, 0, first)
            self.tbl_warranty.setItem(i, 1, QTableWidgetItem(r["invoice_date"]))
            self.tbl_warranty.setItem(i, 2, QTableWidgetItem(f"{r['customer_name']} ({format_phone(r['customer_phone'])})"))
            self.tbl_warranty.setItem(i, 3, QTableWidgetItem(r["item_name"]))
            self.tbl_warranty.setItem(i, 4, QTableWidgetItem(r["imei_display"] or "—"))
            exp = r["warranty_expire_date"] or ""
            self.tbl_warranty.setItem(i, 5, QTableWidgetItem(exp or "Không BH"))
            if not exp:
                st = QTableWidgetItem("Không BH")
            elif exp >= today:
                st = QTableWidgetItem("CÒN BẢO HÀNH")
                st.setForeground(QColor("#16a34a"))
            else:
                st = QTableWidgetItem("HẾT HẠN BH")
                st.setForeground(QColor("#dc2626"))
            self.tbl_warranty.setItem(i, 6, st)

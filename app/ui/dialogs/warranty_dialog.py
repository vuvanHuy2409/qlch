"""Hộp thoại thêm tay một thiết bị vào danh sách bảo hành."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget

from app.services.sales_service import add_warranty_device
from app.ui.theme import show_error
from app.ui.widgets.customer_suggest import attach_customer_suggestions
from app.ui.widgets.number_inputs import install_phone_format
from app.ui.widgets.suggest import attach_suggestions


class WarrantyDeviceDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Thêm thiết bị bảo hành")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)

        self.inp_item = QLineEdit()
        attach_suggestions(self.inp_item, "device_model")
        self.inp_imei = QLineEdit()
        self.inp_name = QLineEdit()
        self.inp_phone = QLineEdit()
        install_phone_format(self.inp_phone)
        self.cust_completers = attach_customer_suggestions(self.inp_name, self.inp_phone)
        self.inp_start = QLineEdit(datetime.now().strftime("%Y-%m-%d"))
        self.spn_months = QSpinBox()
        self.spn_months.setRange(1, 120)
        self.spn_months.setValue(6)
        self.spn_months.setSuffix(" tháng")
        self.inp_notes = QLineEdit()
        attach_suggestions(self.inp_notes, "warranty_note")

        form.addRow("Thiết bị (*):", self.inp_item)
        form.addRow("IMEI / Serial:", self.inp_imei)
        form.addRow("Tên khách:", self.inp_name)
        form.addRow("Số điện thoại:", self.inp_phone)
        form.addRow("Ngày bắt đầu:", self.inp_start)
        form.addRow("Thời hạn bảo hành:", self.spn_months)
        form.addRow("Ghi chú:", self.inp_notes)

        buttons = QHBoxLayout()
        buttons.addStretch()
        btn_cancel = QPushButton("Huỷ")
        btn_cancel.setAutoDefault(False)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Lưu")
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self._save)
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_save)
        lay.addLayout(buttons)

    def _save(self) -> None:
        try:
            add_warranty_device(
                {
                    "item_name": self.inp_item.text(),
                    "imei_serial": self.inp_imei.text(),
                    "customer_name": self.inp_name.text(),
                    "customer_phone": self.inp_phone.text(),
                    "start_date": self.inp_start.text(),
                    "warranty_months": self.spn_months.value(),
                    "notes": self.inp_notes.text(),
                }
            )
        except Exception as exc:
            show_error(self, "Không thể lưu", str(exc))
            return
        self.accept()

"""Hộp thoại Thêm / Sửa Nhà cung cấp và Khách hàng (dùng chung cho nhiều màn hình)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtWidgets import QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app.ui.widgets.suggest import attach_suggestions
from app.ui.widgets.number_inputs import install_phone_format
from app.services.partner_service import save_customer, save_supplier
from app.ui.theme import show_error
from app.utils.constants import CUSTOMER_GROUP_LABELS, VIETNAM_BANKS


class _PartnerDialog(QDialog):
    def __init__(self, title: str, parent: Optional[QWidget]) -> None:
        super().__init__(parent)
        self.saved_id: Optional[int] = None
        self.setWindowTitle(title)
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        self.form = QFormLayout()
        lay.addLayout(self.form)
        self._buttons = QHBoxLayout()
        lay.addLayout(self._buttons)

    def _add_buttons(self, save_text: str) -> None:
        btn_cancel = QPushButton("Huỷ")
        btn_cancel.setAutoDefault(False)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton(save_text)
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self._save)
        self._buttons.addStretch()
        self._buttons.addWidget(btn_cancel)
        self._buttons.addWidget(btn_save)

    def _save(self) -> None:
        try:
            self.saved_id = self._persist()
            self.accept()
        except Exception as exc:
            show_error(self, "Không thể lưu", str(exc))

    def _persist(self) -> int:
        raise NotImplementedError


class SupplierDialog(_PartnerDialog):
    def __init__(self, supplier: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__("Sửa Nhà cung cấp" if supplier else "Thêm Nhà cung cấp", parent)
        self.data = supplier or {}
        get = lambda key: str(self.data.get(key) or "")

        self.inp_name = QLineEdit(get("name"))
        self.inp_contact = QLineEdit(get("contact_person"))
        attach_suggestions(self.inp_contact, "contact_person")
        self.inp_phone = QLineEdit(get("phone"))
        install_phone_format(self.inp_phone)
        self.inp_addr = QLineEdit(get("address"))
        attach_suggestions(self.inp_addr, "supplier_address")
        self.cmb_bank = QComboBox()
        self.cmb_bank.addItem("-- Không có --", None)
        for b in VIETNAM_BANKS:
            self.cmb_bank.addItem(f"{b['code']} - {b['name']}", b)
            if get("bank_bin") == b["bin"]:
                self.cmb_bank.setCurrentIndex(self.cmb_bank.count() - 1)
        self.inp_acc = QLineEdit(get("bank_account"))
        self.inp_holder = QLineEdit(get("bank_holder"))
        attach_suggestions(self.inp_holder, "bank_holder")
        self.inp_notes = QLineEdit(get("notes"))
        attach_suggestions(self.inp_notes, "partner_note")

        self.form.addRow("Tên Nhà cung cấp (*):", self.inp_name)
        self.form.addRow("Người liên hệ / giao hàng:", self.inp_contact)
        self.form.addRow("Số điện thoại:", self.inp_phone)
        self.form.addRow("Địa chỉ:", self.inp_addr)
        self.form.addRow("Ngân hàng:", self.cmb_bank)
        self.form.addRow("Số tài khoản:", self.inp_acc)
        self.form.addRow("Chủ tài khoản:", self.inp_holder)
        self.form.addRow("Ghi chú:", self.inp_notes)
        self._add_buttons("Lưu Nhà cung cấp")

    def _persist(self) -> int:
        bank = self.cmb_bank.currentData()
        return save_supplier(
            {
                "id": self.data.get("id"),
                "name": self.inp_name.text(),
                "contact_person": self.inp_contact.text(),
                "phone": self.inp_phone.text(),
                "address": self.inp_addr.text(),
                "bank_bin": bank["bin"] if bank else "",
                "bank_name": bank["name"] if bank else "",
                "bank_account": self.inp_acc.text(),
                "bank_holder": self.inp_holder.text(),
                "notes": self.inp_notes.text(),
            }
        )


class CustomerDialog(_PartnerDialog):
    def __init__(self, customer: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__("Sửa Khách hàng" if customer else "Thêm Khách hàng", parent)
        self.data = customer or {}
        get = lambda key: str(self.data.get(key) or "")

        self.inp_name = QLineEdit(get("full_name"))
        self.inp_phone = QLineEdit(get("phone"))
        install_phone_format(self.inp_phone)
        self.cmb_group = QComboBox()
        for code, label in CUSTOMER_GROUP_LABELS.items():
            self.cmb_group.addItem(label, code)
            if get("customer_group") == code:
                self.cmb_group.setCurrentIndex(self.cmb_group.count() - 1)
        self.inp_notes = QLineEdit(get("notes"))
        attach_suggestions(self.inp_notes, "partner_note")

        self.form.addRow("Họ tên (*):", self.inp_name)
        self.form.addRow("Số điện thoại:", self.inp_phone)
        self.form.addRow("Nhóm khách:", self.cmb_group)
        self.form.addRow("Ghi chú:", self.inp_notes)
        self._add_buttons("Lưu Khách hàng")

    def _persist(self) -> int:
        return save_customer(
            {
                "id": self.data.get("id"),
                "full_name": self.inp_name.text(),
                "phone": self.inp_phone.text(),
                "id_card_number": self.data.get("id_card_number", ""),
                "email": self.data.get("email", ""),
                "address": self.data.get("address", ""),
                "customer_group": self.cmb_group.currentData(),
                "notes": self.inp_notes.text(),
            }
        )

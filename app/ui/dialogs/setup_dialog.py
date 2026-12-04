"""Bắt buộc nhập đủ thông tin nền tảng của cửa hàng trước khi vào hệ thống."""

from __future__ import annotations

import re
from typing import List, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.number_inputs import install_phone_format
from app.services.schedule_service import (
    get_app_setting,
    get_schedule,
    save_schedule,
    set_app_settings,
    validate_destination,
)
from app.services.settings_service import (
    get_default_bank_account,
    get_shop_settings,
    save_bank_account,
    update_shop_settings,
)
from app.ui.widgets.backup_schedule import BackupScheduleForm
from app.utils.constants import VIETNAM_BANKS


def setup_required() -> bool:
    shop = get_shop_settings()
    bank = get_default_bank_account()
    required = [shop.get("shop_name"), shop.get("phone_primary"), shop.get("address"), get_schedule()["backup_dest"]]
    return get_app_setting("setup_completed") != "1" or bank is None or not all(str(v or "").strip() for v in required)


class SetupDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Thiết lập hệ thống")
        self.setMinimumWidth(640)
        shop = get_shop_settings()
        bank = get_default_bank_account() or {}
        self.bank = bank

        lay = QVBoxLayout(self)
        note = QLabel(
            "Nhập đủ các mục có dấu (*) để vào hệ thống. Kiểm tra kỹ thông tin điền sẵn, "
            "nhất là số tài khoản nhận tiền."
        )
        note.setWordWrap(True)
        lay.addWidget(note)

        grp_shop = QGroupBox("Cửa hàng")
        form = QFormLayout(grp_shop)
        self.inp_name = QLineEdit(shop.get("shop_name", ""))
        self.inp_phone = QLineEdit(shop.get("phone_primary", ""))
        install_phone_format(self.inp_phone)
        self.inp_address = QLineEdit(shop.get("address", ""))
        form.addRow("Tên cửa hàng (*):", self.inp_name)
        form.addRow("Số điện thoại (*):", self.inp_phone)
        form.addRow("Địa chỉ (*):", self.inp_address)
        lay.addWidget(grp_shop)

        grp_bank = QGroupBox("Tài khoản nhận tiền (in mã QR trên hoá đơn)")
        form = QFormLayout(grp_bank)
        self.cmb_bank = QComboBox()
        self.cmb_bank.addItem("-- Chọn ngân hàng --", None)
        for item in VIETNAM_BANKS:
            self.cmb_bank.addItem(f"{item['code']} - {item['name']}", item)
            if item["bin"] == bank.get("bank_bin"):
                self.cmb_bank.setCurrentIndex(self.cmb_bank.count() - 1)
        self.inp_account = QLineEdit(bank.get("account_number", ""))
        self.inp_holder = QLineEdit(bank.get("account_holder", ""))
        form.addRow("Ngân hàng (*):", self.cmb_bank)
        form.addRow("Số tài khoản (*):", self.inp_account)
        form.addRow("Chủ tài khoản (*):", self.inp_holder)
        lay.addWidget(grp_bank)

        grp_backup = QGroupBox("Hẹn lịch sao lưu")
        QVBoxLayout(grp_backup).addWidget(schedule := BackupScheduleForm())
        self.schedule_form = schedule
        lay.addWidget(grp_backup)

        self.chk_confirm = QCheckBox("Tôi đã kiểm tra, thông tin trên đúng là của cửa hàng (*)")
        lay.addWidget(self.chk_confirm)
        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet("color:#dc2626;")
        lay.addWidget(self.lbl_error)

        buttons = QHBoxLayout()
        btn_exit = QPushButton("Thoát")
        btn_exit.setAutoDefault(False)
        btn_exit.clicked.connect(self.reject)
        btn_save = QPushButton("Hoàn thành")
        btn_save.setProperty("variant", "primary")
        btn_save.setDefault(True)
        btn_save.clicked.connect(self._submit)
        buttons.addStretch()
        buttons.addWidget(btn_exit)
        buttons.addWidget(btn_save)
        lay.addLayout(buttons)

    def problems(self) -> List[str]:
        errors = []
        if not self.inp_name.text().strip():
            errors.append("Chưa nhập tên cửa hàng.")
        if len(re.sub(r"\D", "", self.inp_phone.text())) < 9:
            errors.append("Số điện thoại cần ít nhất 9 chữ số.")
        if not self.inp_address.text().strip():
            errors.append("Chưa nhập địa chỉ.")
        if not self.cmb_bank.currentData():
            errors.append("Chưa chọn ngân hàng.")
        if len(re.sub(r"\W", "", self.inp_account.text())) < 6:
            errors.append("Số tài khoản cần ít nhất 6 ký tự.")
        if not self.inp_holder.text().strip():
            errors.append("Chưa nhập tên chủ tài khoản.")
        try:
            values = self.schedule_form.values()
            validate_destination(values["backup_dest"])
            if values["weekly_enabled"] != "1" and values["monthly_enabled"] != "1":
                errors.append("Bật ít nhất một lịch sao lưu.")
        except ValueError as exc:
            errors.append(str(exc))
        if not self.chk_confirm.isChecked():
            errors.append("Hãy đánh dấu xác nhận đã kiểm tra thông tin.")
        return errors

    def _submit(self) -> None:
        errors = self.problems()
        if errors:
            self.lbl_error.setText("\n".join(errors))
            return
        try:
            update_shop_settings({
                **get_shop_settings(),
                "shop_name": self.inp_name.text(),
                "phone_primary": self.inp_phone.text(),
                "address": self.inp_address.text(),
            })
            chosen = self.cmb_bank.currentData()
            same_bank = chosen["bin"] == self.bank.get("bank_bin")
            save_bank_account({
                **self.bank,
                "bank_code": chosen["code"],
                "bank_bin": chosen["bin"],
                "bank_name": self.bank.get("bank_name") if same_bank else chosen["name"],
                "account_number": self.inp_account.text(),
                "account_holder": self.inp_holder.text(),
                "is_default": True,
            })
            save_schedule(self.schedule_form.values())
            set_app_settings({"setup_completed": "1"})
        except Exception as exc:
            self.lbl_error.setText(str(exc))
            return
        self.accept()

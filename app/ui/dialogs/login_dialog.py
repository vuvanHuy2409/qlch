"""Hộp thoại đăng nhập, tạo tài khoản lần đầu và đổi mật khẩu."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app.services.auth_service import authenticate, change_password, create_owner_account, default_username, needs_account_setup


def _password_input() -> QLineEdit:
    edit = QLineEdit()
    edit.setEchoMode(QLineEdit.EchoMode.Password)
    return edit


class _FormDialog(QDialog):
    def __init__(self, title: str, hint: str, submit_text: str, cancel_text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setStyleSheet("font-size:18px; font-weight:bold; color:#1e3a8a;")
        lay.addWidget(heading)
        if hint:
            lbl = QLabel(hint)
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
        self.form = QFormLayout()
        lay.addLayout(self.form)
        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet("color:#dc2626;")
        lay.addWidget(self.lbl_error)
        buttons = QHBoxLayout()
        btn_cancel = QPushButton(cancel_text)
        btn_cancel.setAutoDefault(False)
        btn_cancel.clicked.connect(self.reject)
        self.btn_submit = QPushButton(submit_text)
        self.btn_submit.setProperty("variant", "primary")
        self.btn_submit.setDefault(True)
        self.btn_submit.clicked.connect(self._submit)
        buttons.addStretch()
        buttons.addWidget(btn_cancel)
        buttons.addWidget(self.btn_submit)
        lay.addLayout(buttons)

    def _submit(self) -> None:
        try:
            self.apply()
        except ValueError as exc:
            self.lbl_error.setText(str(exc))
            return
        self.accept()

    def apply(self) -> None:
        raise NotImplementedError


class LoginDialog(_FormDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        self.first_run = needs_account_setup()
        super().__init__(
            "Tạo tài khoản" if self.first_run else "Đăng nhập",
            "Lần đầu sử dụng: đặt mật khẩu riêng và ghi nhớ kỹ, hệ thống không tự khôi phục được." if self.first_run else "",
            "Tạo tài khoản" if self.first_run else "Đăng nhập",
            "Thoát",
            parent,
        )
        self.user: Optional[Dict[str, Any]] = None
        self.inp_username = QLineEdit("admin" if self.first_run else default_username())
        self.inp_full_name = QLineEdit()
        self.inp_password = _password_input()
        self.inp_confirm = _password_input()
        self.form.addRow("Tên đăng nhập:", self.inp_username)
        if self.first_run:
            self.form.addRow("Họ tên:", self.inp_full_name)
        self.form.addRow("Mật khẩu:", self.inp_password)
        if self.first_run:
            self.form.addRow("Nhập lại mật khẩu:", self.inp_confirm)
        # Tên đăng nhập đã điền sẵn thì đưa con trỏ thẳng vào ô mật khẩu
        (self.inp_password if not self.first_run and self.inp_username.text() else self.inp_username).setFocus()

    def apply(self) -> None:
        if self.first_run:
            if self.inp_password.text() != self.inp_confirm.text():
                raise ValueError("Hai lần nhập mật khẩu không giống nhau.")
            self.user = create_owner_account(
                self.inp_username.text(), self.inp_full_name.text(), self.inp_password.text()
            )
            return
        self.user = authenticate(self.inp_username.text(), self.inp_password.text())
        if not self.user:
            self.inp_password.clear()
            raise ValueError("Sai tên đăng nhập hoặc mật khẩu.")


class ChangePasswordDialog(_FormDialog):
    def __init__(self, user_id: int, parent: Optional[QWidget] = None) -> None:
        super().__init__("Đổi mật khẩu", "", "Lưu", "Huỷ", parent)
        self.user_id = user_id
        self.inp_old = _password_input()
        self.inp_new = _password_input()
        self.inp_confirm = _password_input()
        self.form.addRow("Mật khẩu hiện tại:", self.inp_old)
        self.form.addRow("Mật khẩu mới:", self.inp_new)
        self.form.addRow("Nhập lại:", self.inp_confirm)

    def apply(self) -> None:
        if self.inp_new.text() != self.inp_confirm.text():
            raise ValueError("Hai lần nhập mật khẩu mới không giống nhau.")
        change_password(self.user_id, self.inp_old.text(), self.inp_new.text())

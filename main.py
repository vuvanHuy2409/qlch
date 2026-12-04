"""Điểm khởi chạy chính của ứng dụng Desktop Thành Lương Mobile."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

from app.config import PathManager
from app.database.schema import init_db
from app.ui.dialogs.login_dialog import LoginDialog
from app.ui.dialogs.setup_dialog import SetupDialog, setup_required
from app.ui.main_window import MainWindow
from app.ui.theme import apply_light_theme
from app.ui.widgets.enter_navigation import install_input_helpers


def main() -> int:
    # Khởi tạo cấu hình thư mục lưu trữ & cơ sở dữ liệu SQLite trước khi mở giao diện
    cfg = PathManager.load()
    init_db(cfg.db_file_path)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("Thành Lương Mobile")
    app.setOrganizationName("ThanhLuongMobile")
    apply_light_theme(app)
    install_input_helpers(app)

    while True:
        # Đăng nhập -> nhập đủ thông tin bắt buộc -> mới được vào hệ thống
        login = LoginDialog()
        if login.exec() != QDialog.DialogCode.Accepted:
            return 0
        if setup_required() and SetupDialog().exec() != QDialog.DialogCode.Accepted:
            return 0

        window = MainWindow(user=login.user)
        window.showMaximized()
        code = app.exec()
        if not window.logout_requested:
            return code


if __name__ == "__main__":
    raise SystemExit(main())

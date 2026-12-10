"""Điểm khởi chạy chính của ứng dụng Desktop Thành Lương Mobile."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog

from app.config import PathManager, get_bundle_dir
from app.database.schema import init_db
from app.ui.dialogs.login_dialog import LoginDialog
from app.ui.dialogs.setup_dialog import SetupDialog, setup_required
from app.ui.main_window import MainWindow
from app.ui.theme import apply_light_theme, report_uncaught
from app.ui.widgets.enter_navigation import install_input_helpers


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    sys.excepthook = report_uncaught
    app.setApplicationName("Thành Lương Mobile")
    app.setOrganizationName("ThanhLuongMobile")
    app.setWindowIcon(QIcon(str(get_bundle_dir() / "app" / "assets" / "icon.png")))
    apply_light_theme(app)
    install_input_helpers(app)

    # Đồng bộ CSDL trước khi mở giao diện; lỗi thì báo rõ thay vì tắt im lặng
    try:
        init_db(PathManager.load().db_file_path)
        from app.services.repair_service import link_existing_tickets

        link_existing_tickets()  # phiếu sửa chữa cũ -> khách hàng + công nợ (chạy một lần cho mỗi phiếu)
    except Exception as exc:
        report_uncaught(type(exc), exc, exc.__traceback__)
        return 1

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

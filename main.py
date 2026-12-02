"""Điểm khởi chạy chính của ứng dụng Desktop Thành Lương Mobile."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.config import PathManager
from app.database.schema import init_db
from app.ui.main_window import MainWindow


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

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

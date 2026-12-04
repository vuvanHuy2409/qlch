"""Bộ giao diện QSS hiện đại và các hàm tiện ích UI dùng chung cho Thành Lương Mobile."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFrame,
    QGroupBox,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.number_inputs import MoneySpinBox
from app.utils.error_log import describe_error, is_rule_violation, log_path, write_log

APP_QSS = """
QMainWindow, QDialog, QWidget#CentralRoot { background-color: #f4f6fb; color: #0f172a; }
QWidget { font-size: 13px; }

QFrame#TopBar { background-color: #0f172a; border-bottom: 3px solid #2563eb; }
QFrame#SideBar { background-color: #111c33; }

QPushButton#NavButton {
    text-align: left; padding: 11px 14px; border: none; border-radius: 8px;
    color: #cbd5e1; background-color: transparent; font-size: 13px; font-weight: 600;
}
QPushButton#NavButton:hover { background-color: #1e2d4d; color: #ffffff; }
QPushButton#NavButton[active="true"] { background-color: #2563eb; color: #ffffff; }

QFrame#Card { background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; }

QGroupBox {
    background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px;
    margin-top: 12px; padding: 16px 8px 8px 8px; font-weight: bold; color: #1e3a8a;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit, QPlainTextEdit {
    background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 7px;
    padding: 6px 9px; color: #0f172a; selection-background-color: #2563eb; selection-color: #ffffff;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {
    border: 2px solid #2563eb; background-color: #eff6ff; padding: 5px 8px;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background-color: #f1f5f9; color: #94a3b8;
}

QPushButton {
    background-color: #ffffff; color: #1e293b; border: 1px solid #cbd5e1;
    border-radius: 7px; padding: 7px 14px; font-weight: 600;
}
QPushButton:hover { background-color: #eef2ff; border-color: #93c5fd; }
QPushButton:focus { border: 2px solid #0f172a; }
QPushButton:disabled { color: #94a3b8; background-color: #f1f5f9; }
QPushButton[variant="primary"] { background-color: #2563eb; color: #ffffff; border-color: #2563eb; }
QPushButton[variant="primary"]:hover { background-color: #1d4ed8; }
QPushButton[variant="success"] { background-color: #16a34a; color: #ffffff; border-color: #16a34a; }
QPushButton[variant="success"]:hover { background-color: #15803d; }
QPushButton[variant="warning"] { background-color: #d97706; color: #ffffff; border-color: #d97706; }
QPushButton[variant="warning"]:hover { background-color: #b45309; }
QPushButton[variant="danger"] { background-color: #dc2626; color: #ffffff; border-color: #dc2626; }
QPushButton[variant="danger"]:hover { background-color: #b91c1c; }
QTableWidget QPushButton { padding: 2px 6px; margin: 3px; border-radius: 5px; }

QTableWidget {
    background-color: #ffffff; alternate-background-color: #f8fafc; gridline-color: #eef2f7;
    border: 1px solid #e2e8f0; border-radius: 8px;
    selection-background-color: #bfdbfe; selection-color: #0f172a;
}
QTableWidget QLineEdit { padding: 0 4px; border-radius: 0; }
QLabel#RowNumberTitle { background-color: #eef4ff; color: #1e3a8a; font-weight: bold; font-size: 12px; }
QHeaderView::section {
    background-color: #eef2ff; color: #1e3a8a; font-weight: bold; padding: 8px 6px;
    border: none; border-bottom: 2px solid #c7d2fe;
}
QHeaderView::section:vertical { padding: 0; font-weight: normal; color: #64748b; }

QTabWidget::pane { border: 1px solid #e2e8f0; background: #ffffff; border-radius: 8px; top: -1px; }
QTabBar::tab {
    background: #e2e8f0; color: #475569; padding: 9px 18px; margin-right: 4px;
    border-top-left-radius: 8px; border-top-right-radius: 8px; font-weight: 600;
}
QTabBar::tab:selected { background: #2563eb; color: #ffffff; }
QStatusBar { color: #64748b; font-size: 11px; }
"""


def _combo_arrow_qss() -> str:
    """Mũi tên ComboBox sắc nét (tạo file SVG tạm để không phụ thuộc tài nguyên đóng gói)."""
    svg = Path(tempfile.gettempdir()) / "tlm_combo_arrow.svg"
    try:
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="8">'
            '<path d="M1 1l5 5 5-5" fill="none" stroke="#475569" stroke-width="2"/></svg>',
            encoding="utf-8",
        )
    except OSError:
        return ""
    return (
        "QComboBox::drop-down, QDateEdit::drop-down { border: none; width: 26px; }"
        f'QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url("{svg.as_posix()}"); width: 12px; height: 8px; }}'
    )


def _show_row_numbers(table: QTableWidget) -> None:
    """Cột số thứ tự bên trái; dùng tiêu đề dòng nên không làm lệch chỉ số cột dữ liệu."""
    header = table.verticalHeader()
    header.setVisible(True)
    header.setFixedWidth(46)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
    header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    corner = table.findChild(QAbstractButton)
    if corner is not None and corner.layout() is None:
        label = QLabel("STT")
        label.setObjectName("RowNumberTitle")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box = QVBoxLayout(corner)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(label)


def polish_widgets(root: QWidget) -> None:
    """Chỉnh đồng loạt: bảng sọc dòng, ô số bỏ nút tăng giảm, hiện đúng ký tự '&' trên nút/tab."""
    for table in root.findChildren(QTableWidget):
        table.setAlternatingRowColors(True)
        table.verticalHeader().setDefaultSectionSize(36)
        _show_row_numbers(table)
    for spin in root.findChildren(QAbstractSpinBox):
        if isinstance(spin, QDateTimeEdit):
            continue
        spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    for button in root.findChildren(QPushButton):
        if " & " in button.text():
            shortcut = button.shortcut()
            button.setText(button.text().replace(" & ", " && "))
            button.setShortcut(shortcut)
    for tabs in root.findChildren(QTabWidget):
        for i in range(tabs.count()):
            tabs.setTabText(i, tabs.tabText(i).replace(" & ", " && "))
    for group in root.findChildren(QGroupBox):
        group.setTitle(group.title().replace(" & ", " && "))


def apply_light_theme(app: QApplication) -> None:
    """Giao diện sáng thống nhất trên Windows/macOS, kể cả khi hệ điều hành bật chế độ tối."""
    app.setStyle("Fusion")
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: "#f4f6fb",
        QPalette.ColorRole.WindowText: "#0f172a",
        QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.AlternateBase: "#f8fafc",
        QPalette.ColorRole.Text: "#0f172a",
        QPalette.ColorRole.Button: "#ffffff",
        QPalette.ColorRole.ButtonText: "#0f172a",
        QPalette.ColorRole.ToolTipBase: "#ffffff",
        QPalette.ColorRole.ToolTipText: "#0f172a",
        QPalette.ColorRole.PlaceholderText: "#94a3b8",
        QPalette.ColorRole.Highlight: "#2563eb",
        QPalette.ColorRole.HighlightedText: "#ffffff",
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(APP_QSS + _combo_arrow_qss())


def make_money_spinbox(max_val: float = 99_000_000_000.0, step: float = 50_000.0) -> QDoubleSpinBox:
    sb = MoneySpinBox()
    sb.setDecimals(0)
    sb.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    sb.setRange(0.0, max_val)
    sb.setSingleStep(step)
    sb.setSuffix(" ₫")
    return sb


class KpiCard(QFrame):
    def __init__(self, title: str, accent_color: str = "#2563eb", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setStyleSheet(f"QFrame#Card {{ border-left: 4px solid {accent_color}; background: #ffffff; border-radius: 8px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(4)

        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("color: #64748b; font-size: 12px; font-weight: 600;")
        self.lbl_value = QLabel("0 ₫")
        self.lbl_value.setStyleSheet(f"color: {accent_color}; font-size: 18px; font-weight: bold;")
        self.lbl_sub = QLabel("")
        self.lbl_sub.setStyleSheet("color: #475569; font-size: 11px;")

        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_value)
        lay.addWidget(self.lbl_sub)

    def set_values(self, main_text: str, sub_text: str = "") -> None:
        self.lbl_value.setText(main_text)
        self.lbl_sub.setText(sub_text)


def pixmap_from_png_bytes(png_bytes: bytes, size: int = 180) -> QPixmap:
    pix = QPixmap()
    pix.loadFromData(png_bytes, "PNG")
    return pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def show_info(parent: Optional[QWidget], title: str, message: str) -> None:
    QMessageBox.information(parent, title, message)


def show_error(parent: Optional[QWidget], title: str, message: str) -> None:
    """Gọi trong khối except: lỗi kỹ thuật được diễn giải và ghi log; thao tác bị chặn chỉ cảnh báo."""
    exc = sys.exc_info()[1]
    write_log(title, message, exc)
    if is_rule_violation(exc):
        QMessageBox.warning(parent, title, message)
        return
    QMessageBox.critical(
        parent,
        "Lỗi hệ thống",
        f"{title}\n\n{describe_error(exc)}\n\nChi tiết: {type(exc).__name__}: {message}\nĐã ghi vào: {log_path()}",
    )


def report_uncaught(exc_type, exc, tb) -> None:
    """Lỗi chưa được bắt ở bất kỳ đâu: vẫn ghi log và báo cho người dùng."""
    sys.__excepthook__(exc_type, exc, tb)
    if not issubclass(exc_type, Exception):
        return
    write_log("Lỗi chưa được xử lý", str(exc), exc)
    if QApplication.instance():
        QMessageBox.critical(
            None,
            "Lỗi hệ thống",
            f"{describe_error(exc)}\n\nChi tiết: {exc_type.__name__}: {exc}\nĐã ghi vào: {log_path()}",
        )


def ask_confirm(parent: Optional[QWidget], title: str, question: str) -> bool:
    ans = QMessageBox.question(
        parent,
        title,
        question,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return ans == QMessageBox.StandardButton.Yes


def open_path_in_os(path: Path) -> None:
    """Mở thư mục hoặc tệp tin trực tiếp bằng Finder (macOS) / Explorer (Windows)."""
    target = str(path)
    try:
        if os.name == "nt":
            os.startfile(target)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
    except Exception:
        pass

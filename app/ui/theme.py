"""Bộ giao diện QSS hiện đại và các hàm tiện ích UI dùng chung cho Thành Lương Mobile."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFrame,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

APP_QSS = """
QMainWindow, QWidget#CentralRoot {
    background-color: #f1f5f9;
    color: #0f172a;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    font-size: 13px;
}

QFrame#TopBar {
    background-color: #0f172a;
    border-bottom: 2px solid #1d4ed8;
}

QFrame#SideBar {
    background-color: #1e293b;
    border-right: 1px solid #334155;
}

QPushButton#NavButton {
    text-align: left;
    padding: 11px 14px;
    border: none;
    border-radius: 6px;
    color: #cbd5e1;
    background-color: transparent;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#NavButton:hover {
    background-color: #334155;
    color: #ffffff;
}

QPushButton#NavButton[active="true"] {
    background-color: #2563eb;
    color: #ffffff;
}

QFrame#Card {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
}

QGroupBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 12px;
    font-weight: bold;
    color: #1e3a8a;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit, QPlainTextEdit {
    background-color: #ffffff;
    border: 1px solid #94a3b8;
    border-radius: 5px;
    padding: 5px 8px;
    color: #0f172a;
    selection-background-color: #2563eb;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {
    border: 1.5px solid #2563eb;
}

QPushButton {
    background-color: #e2e8f0;
    color: #0f172a;
    border: 1px solid #94a3b8;
    border-radius: 5px;
    padding: 6px 12px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #cbd5e1;
}

QPushButton[variant="primary"] {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #1d4ed8;
}
QPushButton[variant="primary"]:hover {
    background-color: #1d4ed8;
}

QPushButton[variant="success"] {
    background-color: #16a34a;
    color: #ffffff;
    border: 1px solid #15803d;
}
QPushButton[variant="success"]:hover {
    background-color: #15803d;
}

QPushButton[variant="warning"] {
    background-color: #d97706;
    color: #ffffff;
    border: 1px solid #b45309;
}
QPushButton[variant="warning"]:hover {
    background-color: #b45309;
}

QPushButton[variant="danger"] {
    background-color: #dc2626;
    color: #ffffff;
    border: 1px solid #b91c1c;
}
QPushButton[variant="danger"]:hover {
    background-color: #b91c1c;
}

QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    gridline-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
}

QHeaderView::section {
    background-color: #f1f5f9;
    color: #1e293b;
    font-weight: bold;
    padding: 7px 6px;
    border: none;
    border-bottom: 2px solid #cbd5e1;
    border-right: 1px solid #e2e8f0;
}

QTabWidget::pane {
    border: 1px solid #cbd5e1;
    background: #ffffff;
    border-radius: 6px;
}

QTabBar::tab {
    background: #e2e8f0;
    color: #334155;
    padding: 8px 16px;
    margin-right: 3px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background: #2563eb;
    color: #ffffff;
}
"""


def make_money_spinbox(max_val: float = 99_000_000_000.0, step: float = 50_000.0) -> QDoubleSpinBox:
    sb = QDoubleSpinBox()
    sb.setDecimals(0)
    sb.setRange(0.0, max_val)
    sb.setSingleStep(step)
    sb.setGroupSeparatorShown(True)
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
    QMessageBox.critical(parent, title, message)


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

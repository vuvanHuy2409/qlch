"""Bấm đúp vào một ô trong bảng để sao chép nhanh nội dung ô đó (áp dụng cho toàn bộ ứng dụng)."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QTableWidget, QToolTip

_PHONE = re.compile(r"0\d{3}\.\d{3}\.\d{3,4}")


def copy_text(value: str) -> str:
    """SĐT chép dạng số liền để dán vào Zalo / ô tìm kiếm; ô "Tên (SĐT)" giữ nguyên phần còn lại."""
    return _PHONE.sub(lambda m: m[0].replace(".", ""), value.strip())


class CopyOnDoubleClick(QObject):
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.MouseButtonDblClick or event.button() != Qt.MouseButton.LeftButton:
            return False
        table = obj.parent()
        if not isinstance(table, QTableWidget) or obj is not table.viewport():
            return False
        item = table.itemAt(event.position().toPoint())
        if item is None:
            return False
        # Ô cho phép sửa (số lượng, đơn giá trong giỏ) giữ thao tác bấm đúp để sửa
        if item.flags() & Qt.ItemFlag.ItemIsEditable and table.editTriggers() != QTableWidget.EditTrigger.NoEditTriggers:
            return False
        value = copy_text(item.text())
        if value:
            QApplication.clipboard().setText(value)
            QToolTip.showText(QCursor.pos(), f"Đã sao chép: {value[:60]}", table)
        return False

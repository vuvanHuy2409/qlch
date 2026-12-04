"""Gợi ý hàng hoá trong kho khi gõ tên (có hoặc không dấu), mã SKU hoặc mã vạch."""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QCompleter, QLineEdit

from app.utils.vietqr import strip_accents_ascii
from app.utils.vn_money import format_vnd

_PRODUCT = Qt.ItemDataRole.UserRole + 1
_SEARCH = Qt.ItemDataRole.UserRole + 2


class ProductCompleter(QCompleter):
    def __init__(self, edit: QLineEdit, on_pick: Callable[[Dict[str, Any]], None]) -> None:
        super().__init__(edit)
        self.setModel(QStandardItemModel(self))
        self.setCompletionRole(_SEARCH)
        self.setFilterMode(Qt.MatchFlag.MatchContains)
        self.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setMaxVisibleItems(10)
        edit.setCompleter(self)
        # Chờ ô nhập nhận chữ của mục vừa chọn xong rồi mới xử lý (và xoá ô)
        self.activated[QModelIndex].connect(
            lambda index: on_pick(index.data(_PRODUCT)), Qt.ConnectionType.QueuedConnection
        )

    def set_products(self, products: List[Dict[str, Any]]) -> None:
        model: QStandardItemModel = self.model()
        model.clear()
        for p in products:
            stock = "Dịch vụ" if p["tracking_type"] == "SERVICE" else f"Tồn {p['stock_qty']:g}"
            item = QStandardItem(f"{p['name']} - {format_vnd(p['retail_price'])} ({stock})")
            item.setData(dict(p), _PRODUCT)
            keys = (p["name"], strip_accents_ascii(p["name"], 200), p["sku"], p["barcode"] or "")
            item.setData(" | ".join(keys), _SEARCH)
            model.appendRow(item)

    def first_match(self, text: str) -> Dict[str, Any] | None:
        self.setCompletionPrefix(text)
        return self.completionModel().index(0, 0).data(_PRODUCT) if self.completionCount() else None

    def pathFromIndex(self, index: QModelIndex) -> str:
        product = index.data(_PRODUCT)
        return product["name"] if product else ""

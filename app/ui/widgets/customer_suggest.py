"""Gợi ý khách hàng cũ khi gõ tên hoặc SĐT ở màn hình bán hàng."""

from __future__ import annotations

from typing import Any, Callable, Dict

from PySide6.QtCore import QEvent, QModelIndex, QObject, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QCompleter, QLineEdit

from app.services.partner_service import list_customers
from app.utils.text_format import format_phone
from app.utils.vietqr import strip_accents_ascii
from app.utils.vn_money import format_vnd

_CUSTOMER = Qt.ItemDataRole.UserRole + 1
_SEARCH = Qt.ItemDataRole.UserRole + 2


class CustomerCompleter(QCompleter):
    """Tìm theo tên (có hoặc không dấu) và SĐT; ô gắn vào chỉ nhận đúng giá trị của ô đó."""

    def __init__(self, edit: QLineEdit, field: str, on_pick: Callable[[Dict[str, Any]], None]) -> None:
        super().__init__(edit)
        self.field = field
        self.setModel(QStandardItemModel(self))
        self.setCompletionRole(_SEARCH)
        self.setFilterMode(Qt.MatchFlag.MatchContains)
        self.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setMaxVisibleItems(8)
        edit.setCompleter(self)
        # Chờ ô nhập nhận chữ của mục vừa chọn xong rồi mới điền cả hai ô
        self.activated[QModelIndex].connect(
            lambda index: on_pick(index.data(_CUSTOMER)), Qt.ConnectionType.QueuedConnection
        )

    def set_customers(self, customers) -> None:
        model: QStandardItemModel = self.model()
        model.clear()
        for c in customers:
            if c["code"] == "KH0000":
                continue
            name, phone = c["full_name"], format_phone(c["phone"])
            label = " - ".join(x for x in (name, phone) if x)
            if float(c["debt_balance"]) > 0:
                label += f" (nợ {format_vnd(c['debt_balance'])})"
            item = QStandardItem(label)
            item.setData(dict(c), _CUSTOMER)
            item.setData(" | ".join((name, strip_accents_ascii(name, 100), phone, c["phone"] or "")), _SEARCH)
            model.appendRow(item)

    def first_match(self) -> Dict[str, Any]:
        return self.completionModel().index(0, 0).data(_CUSTOMER)

    def pathFromIndex(self, index: QModelIndex) -> str:
        customer = index.data(_CUSTOMER)
        if not customer:
            return ""
        if self.field == "label":
            return index.data(Qt.ItemDataRole.DisplayRole) or customer["full_name"]
        return customer["full_name"] if self.field == "full_name" else format_phone(customer["phone"])


class _ReloadOnFocus(QObject):
    def __init__(self, completer: CustomerCompleter) -> None:
        super().__init__(completer)
        self.completer = completer

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.FocusIn:
            self.completer.set_customers(list_customers())
        return False


def attach_customer_suggestions(name_edit: QLineEdit, phone_edit: QLineEdit):
    """Chọn khách ở ô tên hoặc ô SĐT sẽ điền cả hai ô."""

    def pick(customer: Dict[str, Any]) -> None:
        name_edit.setText(customer["full_name"])
        phone_edit.setText(customer["phone"] or "")

    completers = []
    for edit, field in ((name_edit, "full_name"), (phone_edit, "phone")):
        completer = CustomerCompleter(edit, field, pick)
        completer.set_customers(list_customers())
        edit.installEventFilter(_ReloadOnFocus(completer))
        completers.append(completer)
    return tuple(completers)

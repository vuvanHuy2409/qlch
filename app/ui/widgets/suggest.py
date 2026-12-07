"""Gắn danh sách gợi ý từ CSDL vào ô nhập; tải lại mỗi lần bấm vào ô nên luôn mới.

Gõ tới đâu gợi ý tới đó, không phân biệt hoa thường hay có dấu ("nguyen" ra "Nguyễn"),
khớp ở bất kỳ vị trí nào trong chuỗi; mục bắt đầu bằng từ khoá xếp trước.
"""

from __future__ import annotations

from typing import List

from PySide6.QtCore import QEvent, QModelIndex, QObject, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QCompleter, QLineEdit

from app.services.suggestion_service import suggestion_values
from app.utils.text_format import fold_text

MAX_SHOWN = 50
_SEARCH = Qt.ItemDataRole.UserRole + 1


class _FoldCompleter(QCompleter):
    """Danh sách đã được lọc bỏ dấu sẵn; chọn mục thì điền đúng chữ hiển thị."""

    def pathFromIndex(self, index: QModelIndex) -> str:
        return index.data(Qt.ItemDataRole.DisplayRole) or ""


class _Suggester(QObject):
    def __init__(self, edit: QLineEdit, kind: str) -> None:
        super().__init__(edit)
        self.edit = edit
        self.kind = kind
        self.values: List[str] = []
        self.folded: List[str] = []
        self.completer = _FoldCompleter(edit)
        self.model = QStandardItemModel(self.completer)
        self.completer.setModel(self.model)
        self.completer.setCompletionRole(_SEARCH)
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setMaxVisibleItems(8)
        edit.setCompleter(self.completer)
        edit.installEventFilter(self)
        edit.textEdited.connect(self._on_edited)

    def _fill(self, values: List[str], typed: str = "") -> None:
        # Gắn kèm chữ đang gõ vào khoá lọc để completer giữ nguyên danh sách đã lọc bỏ dấu
        self.model.clear()
        for value in values:
            item = QStandardItem(value)
            item.setData(f"{typed}\n{value}" if typed else value, _SEARCH)
            self.model.appendRow(item)

    def shown(self) -> List[str]:
        return [self.model.item(r).text() for r in range(self.model.rowCount())]

    def reload(self) -> None:
        self.values = suggestion_values(self.kind)
        self.folded = [fold_text(v) for v in self.values]
        self._fill(self.values)

    def matches(self, text: str) -> List[str]:
        key = fold_text(text.strip())
        if not key:
            return self.values[:MAX_SHOWN]
        starts, contains = [], []
        for value, folded in zip(self.values, self.folded):
            pos = folded.find(key)
            if pos == 0:
                starts.append(value)
            elif pos > 0:
                contains.append(value)
        return (starts + contains)[:MAX_SHOWN]

    def _on_edited(self, text: str) -> None:
        if not text.strip():
            self._fill(self.values)
            return
        found = self.matches(text)
        self._fill(found, text)
        if found and not (len(found) == 1 and found[0] == text):
            self.completer.setCompletionPrefix(text)
            self.completer.complete()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.FocusIn:
            self.reload()
        return False


def attach_suggestions(edit: QLineEdit, kind: str) -> _Suggester:
    suggester = _Suggester(edit, kind)
    suggester.reload()
    return suggester

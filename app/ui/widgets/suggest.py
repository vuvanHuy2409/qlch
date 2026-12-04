"""Gắn danh sách gợi ý từ CSDL vào ô nhập; tải lại mỗi lần bấm vào ô nên luôn mới."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QStringListModel, Qt
from PySide6.QtWidgets import QCompleter, QLineEdit

from app.services.suggestion_service import suggestion_values


class _Suggester(QObject):
    def __init__(self, edit: QLineEdit, kind: str) -> None:
        super().__init__(edit)
        self.kind = kind
        self.model = QStringListModel(self)
        completer = QCompleter(self.model, edit)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setMaxVisibleItems(8)
        edit.setCompleter(completer)
        edit.installEventFilter(self)

    def reload(self) -> None:
        self.model.setStringList(suggestion_values(self.kind))

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.FocusIn:
            self.reload()
        return False


def attach_suggestions(edit: QLineEdit, kind: str) -> _Suggester:
    suggester = _Suggester(edit, kind)
    suggester.reload()
    return suggester

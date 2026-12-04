"""Gõ xong bấm Enter thì nhảy xuống ô tiếp theo (áp dụng cho toàn bộ ứng dụng)."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from app.ui.widgets.table_copy import CopyOnDoubleClick

_INPUTS = (QLineEdit, QAbstractSpinBox, QComboBox, QCheckBox)


def _inside(widget: QWidget, types: tuple) -> bool:
    node = widget
    while node is not None:
        if isinstance(node, types):
            return True
        node = node.parentWidget()
    return False


def _is_stop(candidate: QWidget) -> bool:
    """Ô nhập liệu hoặc nút hành động chính; bỏ qua nút phụ nằm xen giữa các ô."""
    if not (candidate.isVisible() and candidate.isEnabled()):
        return False
    if not (candidate.focusPolicy() & Qt.FocusPolicy.TabFocus):
        return False
    if candidate.focusProxy() is not None:
        return False
    # Bỏ ô nhập nội bộ của SpinBox / ComboBox
    if isinstance(candidate.parentWidget(), (QAbstractSpinBox, QComboBox)):
        return False
    if isinstance(candidate, QPushButton):
        return candidate.property("variant") == "primary"
    if isinstance(candidate, QLineEdit) and candidate.isReadOnly():
        return False
    return isinstance(candidate, _INPUTS)


def next_stop(current: QWidget) -> QWidget | None:
    node = current.nextInFocusChain()
    for _ in range(2000):
        if node is None or node is current:
            return None
        if node.window() is current.window() and _is_stop(node):
            return node
        node = node.nextInFocusChain()
    return None


class EnterNavigator(QObject):
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.KeyPress or event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return False
        if event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            return False
        if not isinstance(obj, QWidget) or obj is not QApplication.focusWidget():
            return False
        # Ô đang sửa trong bảng và các hộp thoại hệ thống giữ hành vi mặc định
        if _inside(obj, (QAbstractItemView, QMessageBox, QInputDialog, QFileDialog)):
            return False

        if isinstance(obj, QPushButton):
            obj.click()
            return True
        if not isinstance(obj, _INPUTS) or obj.property("keepEnter"):
            return False

        if isinstance(obj, QAbstractSpinBox):
            obj.interpretText()
        target = next_stop(obj)
        if target is not None:
            target.setFocus(Qt.FocusReason.TabFocusReason)
            if isinstance(target, QLineEdit):
                target.selectAll()
            elif isinstance(target, QAbstractSpinBox):
                target.selectAll()
        return True


class ShowSuggestionsOnClick(QObject):
    """Bấm vào ô đang trống có gợi ý thì hiện luôn danh sách, không cần gõ trước."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and isinstance(obj, QLineEdit)
            and obj.completer() is not None
            and not obj.text()
            and not obj.isReadOnly()
        ):
            QTimer.singleShot(0, obj, lambda: show_suggestions(obj))
        return False


def show_suggestions(edit: QLineEdit) -> None:
    completer = edit.completer()
    if completer is None or edit.text():
        return
    completer.setCompletionPrefix("")
    if completer.completionCount():
        completer.complete()


class SelectAllOnFocus(QObject):
    """Bấm vào ô số là bôi đen sẵn, gõ đè luôn không phải xoá số 0."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.FocusIn and isinstance(obj, QAbstractSpinBox):
            QTimer.singleShot(0, obj, obj.selectAll)
        return False


def install_input_helpers(app: QApplication) -> None:
    if getattr(app, "_tlm_input_helpers", None):
        return
    helpers = (EnterNavigator(app), SelectAllOnFocus(app), CopyOnDoubleClick(app), ShowSuggestionsOnClick(app))
    for h in helpers:
        app.installEventFilter(h)
    app._tlm_input_helpers = helpers  # type: ignore[attr-defined]

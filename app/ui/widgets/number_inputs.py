"""Ô nhập số tiền và số điện thoại tự chèn dấu chấm ngay trong lúc gõ."""

from __future__ import annotations

import re

from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QDoubleSpinBox, QLineEdit

from app.utils.text_format import format_phone
from app.utils.vn_money import format_vnd, parse_money


def _cursor_after_digits(text: str, count: int) -> int:
    """Vị trí con trỏ ngay sau chữ số thứ `count` của chuỗi đã định dạng."""
    if count <= 0:
        return 0
    positions = [i for i, ch in enumerate(text) if ch.isdigit()]
    return positions[min(count, len(positions)) - 1] + 1 if positions else 0


class MoneySpinBox(QDoubleSpinBox):
    """Gõ 1500000 hiện 1.500.000 ₫, không phụ thuộc cài đặt vùng của Windows."""

    def textFromValue(self, value: float) -> str:
        return format_vnd(value, suffix="")

    def valueFromText(self, text: str) -> float:
        return parse_money(text)

    def validate(self, text: str, pos: int):
        body = text.removesuffix(self.suffix()).strip()
        if not re.fullmatch(r"[\d., ]*", body):
            return QValidator.State.Invalid, text, pos
        digits = re.sub(r"\D", "", body)
        if not digits:
            return QValidator.State.Intermediate, text, pos
        if int(digits) > self.maximum():
            return QValidator.State.Invalid, text, pos
        formatted = format_vnd(int(digits), suffix="")
        typed = len(re.sub(r"\D", "", text[:pos]))
        typed -= len(digits) - len(str(int(digits)))  # bỏ các số 0 thừa ở đầu
        return QValidator.State.Acceptable, formatted + self.suffix(), _cursor_after_digits(formatted, typed)


def install_phone_format(edit: QLineEdit) -> None:
    """Gõ 0355730922 hiện 0355.730.922. Áp dụng cả khi chương trình tự điền sẵn."""

    def reformat(text: str) -> None:
        formatted = format_phone(text, partial=True)
        if formatted == text:
            return
        typed = len(re.sub(r"\D", "", text[: edit.cursorPosition()]))
        edit.setText(formatted)
        edit.setCursorPosition(_cursor_after_digits(formatted, typed))

    edit.textChanged.connect(reformat)
    reformat(edit.text())

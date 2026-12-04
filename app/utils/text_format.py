"""Chuẩn hoá và định dạng tên người, tên đơn vị, số điện thoại."""

from __future__ import annotations

import re


def clean_spaces(raw: str | None) -> str:
    return " ".join(str(raw or "").split())


def format_name(raw: str | None) -> str:
    """Viết hoa chữ đầu mỗi từ khi người dùng gõ toàn chữ thường; giữ nguyên nếu đã có chữ hoa (FPT, iCare...)."""
    text = clean_spaces(raw)
    if text and text == text.lower():
        return " ".join(w[:1].upper() + w[1:] for w in text.split(" "))
    return text


def format_phone(raw: str | None) -> str:
    """0909111222 -> 0909 111 222. Chuỗi không phải số điện thoại thông thường được giữ nguyên."""
    text = clean_spaces(raw)
    if not re.fullmatch(r"[\d .\-]+", text):
        return text
    digits = re.sub(r"\D", "", text)
    if len(digits) == 10:
        return f"{digits[:4]} {digits[4:7]} {digits[7:]}"
    if len(digits) == 11:
        return f"{digits[:4]} {digits[4:7]} {digits[7:]}"
    return text

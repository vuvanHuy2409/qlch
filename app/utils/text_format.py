"""Chuẩn hoá và định dạng tên người, tên đơn vị, số điện thoại."""

from __future__ import annotations

import re
import unicodedata


def clean_spaces(raw: str | None) -> str:
    return " ".join(str(raw or "").split())


def format_name(raw: str | None) -> str:
    """Viết hoa chữ đầu mỗi từ khi người dùng gõ toàn chữ thường; giữ nguyên nếu đã có chữ hoa (FPT, iCare...)."""
    text = clean_spaces(raw)
    if text and text == text.lower():
        return " ".join(w[:1].upper() + w[1:] for w in text.split(" "))
    return text


def format_phone(raw: str | None, partial: bool = False) -> str:
    """0909111222 -> 0909.111.222. Chuỗi không phải số điện thoại thông thường được giữ nguyên.

    partial=True dùng khi đang gõ dở: chèn dấu chấm ngay khi đủ nhóm.
    """
    text = str(raw or "") if partial else clean_spaces(raw)
    if not re.fullmatch(r"[\d .\-]+", text):
        return text
    digits = re.sub(r"\D", "", text)
    if len(digits) > 11 or (not partial and len(digits) < 10):
        return text
    return ".".join(part for part in (digits[:4], digits[4:7], digits[7:]) if part)


def clean_phone(raw: str | None) -> str:
    """Bỏ dấu chấm / khoảng trắng trước khi lưu để tìm kiếm và đối chiếu khách hàng được chính xác."""
    text = clean_spaces(raw)
    return re.sub(r"\D", "", text) if re.fullmatch(r"[\d .\-]+", text) else text


def fold_text(raw: str | None) -> str:
    """Chữ thường, bỏ dấu Tiếng Việt: "Nguyễn Đức" -> "nguyen duc". Dùng để tìm kiếm không phân biệt dấu."""
    text = str(raw or "").lower().replace("đ", "d")
    return "".join(ch for ch in unicodedata.normalize("NFD", text) if not unicodedata.combining(ch))

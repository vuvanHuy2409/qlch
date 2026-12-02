"""Tiện ích định dạng tiền tệ VNĐ và đọc số tiền thành chữ Tiếng Việt chuẩn kế toán."""

from __future__ import annotations

import re

_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def format_vnd(amount: float | int | None, suffix: str = " ₫") -> str:
    if amount is None:
        amount = 0
    val = round(float(amount))
    sign = "-" if val < 0 else ""
    formatted = f"{abs(val):,}".replace(",", ".")
    return f"{sign}{formatted}{suffix}"


def parse_money(raw: str | int | float | None) -> float:
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw)
    cleaned = str(raw).strip()
    if not cleaned:
        return 0.0
    neg = cleaned.startswith("-")
    digits_only = re.sub(r"[^\d]", "", cleaned)
    if not digits_only:
        return 0.0
    val = float(digits_only)
    return -val if neg else val


def _read_three_digits(num: int, full: bool) -> str:
    hundreds = num // 100
    tens = (num % 100) // 10
    units = num % 10
    parts: list[str] = []

    if full or hundreds > 0:
        parts.append(f"{_DIGITS[hundreds]} trăm")
        if tens == 0 and units > 0:
            parts.append("linh")

    if tens > 1:
        parts.append(f"{_DIGITS[tens]} mươi")
        if units == 1:
            parts.append("mốt")
        elif units == 4:
            parts.append("tư")
        elif units == 5:
            parts.append("lăm")
        elif units > 0:
            parts.append(_DIGITS[units])
    elif tens == 1:
        parts.append("mười")
        if units == 5:
            parts.append("lăm")
        elif units > 0:
            parts.append(_DIGITS[units])
    elif tens == 0 and units > 0:
        parts.append(_DIGITS[units])

    return " ".join(parts)


def number_to_vietnamese_words(amount: float | int | None) -> str:
    """Chuyển số tiền VNĐ sang câu chữ Tiếng Việt (VD: 15500000 -> Mười lăm triệu năm trăm nghìn đồng chẵn)."""
    if amount is None:
        return "Không đồng"
    n = int(round(float(amount)))
    if n == 0:
        return "Không đồng"
    prefix = "Âm " if n < 0 else ""
    n = abs(n)

    scales = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ"]
    groups: list[int] = []
    while n > 0:
        groups.append(n % 1000)
        n //= 1000

    words_blocks: list[str] = []
    highest_idx = len(groups) - 1
    for idx in range(highest_idx, -1, -1):
        grp = groups[idx]
        if grp == 0:
            continue
        is_full = idx < highest_idx
        block_text = _read_three_digits(grp, full=is_full)
        scale_name = scales[idx] if idx < len(scales) else ""
        words_blocks.append(f"{block_text} {scale_name}".strip())

    sentence = f"{prefix}{' '.join(words_blocks)} đồng chẵn".strip()
    return sentence[0].upper() + sentence[1:]

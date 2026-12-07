"""Điều kiện tìm kiếm dùng chung: không phân biệt hoa thường, có dấu hay không dấu, SĐT gõ kèm dấu chấm."""

from __future__ import annotations

from typing import Any, List, Sequence, Tuple

from app.utils.text_format import clean_phone, fold_text


def search_params(text: str) -> Tuple[str, str]:
    """(mẫu LIKE theo chữ đã bỏ dấu, mẫu LIKE theo SĐT số liền)."""
    word = text.strip()
    return f"%{fold_text(word)}%", f"%{fold_text(clean_phone(word))}%"


def like_any(columns: Sequence[str], text: str) -> Tuple[str, List[Any]]:
    """Ghép "(fold(c1) LIKE ? OR fold(c2) LIKE ? ...)"; tên cột chỉ lấy từ hằng số trong mã nguồn."""
    key, phone = search_params(text)
    parts = [f"fold({c}) LIKE ?" for c in columns]
    params: List[Any] = [key] * len(columns)
    if phone != key:  # gõ "0355.730" vẫn tìm ra SĐT lưu dạng 0355730...
        parts += [f"fold({c}) LIKE ?" for c in columns]
        params += [phone] * len(columns)
    return "(" + " OR ".join(parts) + ")", params

"""Bộ sinh mã QR chuyển khoản chuẩn EMVCo VietQR Napas247 hoạt động Offline 100%."""

from __future__ import annotations

import base64
import io
import re
import unicodedata
from pathlib import Path

import qrcode
from PIL import Image


def strip_accents_ascii(text: str, max_len: int = 50) -> str:
    """Chuyển chuỗi Tiếng Việt sang không dấu chuẩn ASCII cho nội dung chuyển khoản EMVCo."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", text)
    ascii_str = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^A-Za-z0-9 \-._]", " ", ascii_str)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def crc16_ccitt(payload_str: str) -> str:
    """Tính CRC-16/CCITT-FALSE (poly=0x1021, init=0xFFFF) chuẩn EMVCo QR."""
    crc = 0xFFFF
    for byte in payload_str.encode("ascii"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def build_vietqr_payload(
    bank_bin: str,
    account_number: str,
    amount: float | int = 0,
    add_info: str = "",
) -> str:
    """Tạo chuỗi dữ liệu VietQR chuẩn Napas247 quét được bằng mọi ứng dụng ngân hàng VN."""
    clean_bin = re.sub(r"\D", "", str(bank_bin or "").strip())
    clean_acc = re.sub(r"[^A-Za-z0-9]", "", str(account_number or "").strip())
    if not clean_bin or not clean_acc:
        raise ValueError("Thiếu mã BIN ngân hàng hoặc Số tài khoản để sinh mã VietQR.")

    amt_int = int(round(float(amount or 0)))
    initiation_method = "12" if amt_int > 0 else "11"

    beneficiary = _tlv("00", clean_bin) + _tlv("01", clean_acc)
    merchant_account = (
        _tlv("00", "A000000727")
        + _tlv("01", beneficiary)
        + _tlv("02", "QRIBFTTA")
    )

    parts = [
        _tlv("00", "01"),
        _tlv("01", initiation_method),
        _tlv("38", merchant_account),
        _tlv("53", "704"),
    ]
    if amt_int > 0:
        parts.append(_tlv("54", str(amt_int)))

    parts.append(_tlv("58", "VN"))

    clean_note = strip_accents_ascii(add_info, max_len=50)
    if clean_note:
        parts.append(_tlv("62", _tlv("08", clean_note)))

    raw_without_crc = "".join(parts) + "6304"
    checksum = crc16_ccitt(raw_without_crc)
    return raw_without_crc + checksum


def generate_vietqr_pil_image(
    bank_bin: str,
    account_number: str,
    amount: float | int = 0,
    add_info: str = "",
    box_size: int = 8,
    border: int = 2,
) -> Image.Image:
    payload = build_vietqr_payload(bank_bin, account_number, amount, add_info)
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    return img


def generate_vietqr_png_bytes(
    bank_bin: str,
    account_number: str,
    amount: float | int = 0,
    add_info: str = "",
    box_size: int = 7,
) -> bytes:
    img = generate_vietqr_pil_image(bank_bin, account_number, amount, add_info, box_size=box_size)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_vietqr_data_uri(
    bank_bin: str,
    account_number: str,
    amount: float | int = 0,
    add_info: str = "",
    box_size: int = 6,
) -> str:
    png_bytes = generate_vietqr_png_bytes(bank_bin, account_number, amount, add_info, box_size=box_size)
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{b64}"


def save_vietqr_png(
    dest_path: Path,
    bank_bin: str,
    account_number: str,
    amount: float | int = 0,
    add_info: str = "",
) -> Path:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    png_bytes = generate_vietqr_png_bytes(bank_bin, account_number, amount, add_info, box_size=6)
    dest_path.write_bytes(png_bytes)
    return dest_path

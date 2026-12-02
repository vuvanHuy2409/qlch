"""Hộp thoại hiển thị Mã QR Chuyển khoản Ngân hàng (VietQR) phóng lớn tại quầy."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.theme import pixmap_from_png_bytes, show_error, show_info
from app.utils.vietqr import generate_vietqr_png_bytes, save_vietqr_png
from app.utils.vn_money import format_vnd


class QrPaymentDialog(QDialog):
    def __init__(
        self,
        bank: Dict[str, Any],
        amount: float,
        transfer_note: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.bank = bank
        self.amount = max(0.0, float(amount or 0))
        self.transfer_note = transfer_note
        self.setWindowTitle("Mã QR Chuyển Khoản - Thành Lương Mobile")
        self.setMinimumWidth(390)

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        title = QLabel("QUÉT MÃ VIETQR CHUYỂN KHOẢN NHANH")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size:15px; font-weight:bold; color:#1e3a8a;")
        lay.addWidget(title)

        self.qr_label = QLabel()
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        png_bytes = generate_vietqr_png_bytes(
            bank_bin=bank["bank_bin"],
            account_number=bank["account_number"],
            amount=self.amount,
            add_info=self.transfer_note,
            box_size=8,
        )
        self.qr_label.setPixmap(pixmap_from_png_bytes(png_bytes, size=250))
        lay.addWidget(self.qr_label)

        info = QLabel(
            f"<b>Ngân hàng:</b> {bank.get('bank_name')} ({bank.get('bank_code')})<br/>"
            f"<b>Số tài khoản:</b> <span style='font-size:15px; color:#1d4ed8;'><b>{bank.get('account_number')}</b></span><br/>"
            f"<b>Chủ tài khoản:</b> {bank.get('account_holder')}<br/>"
            f"<b>Số tiền:</b> <span style='font-size:15px; color:#dc2626;'><b>{format_vnd(self.amount)}</b></span><br/>"
            f"<b>Nội dung CK:</b> <b>{self.transfer_note}</b>"
        )
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info.setWordWrap(True)
        info.setStyleSheet("background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px;")
        lay.addWidget(info)

        btns = QHBoxLayout()
        btn_save = QPushButton("Lưu ảnh QR (.png)")
        btn_save.clicked.connect(self._save_qr)
        btn_close = QPushButton("Đóng")
        btn_close.setProperty("variant", "primary")
        btn_close.clicked.connect(self.accept)
        btns.addWidget(btn_save)
        btns.addWidget(btn_close)
        lay.addLayout(btns)

    def _save_qr(self) -> None:
        fpath, _ = QFileDialog.getSaveFileName(
            self,
            "Lưu ảnh mã QR chuyển khoản",
            f"VietQR_{self.transfer_note.replace(' ', '_')}.png",
            "PNG Image (*.png)",
        )
        if not fpath:
            return
        try:
            save_vietqr_png(
                Path(fpath),
                bank_bin=self.bank["bank_bin"],
                account_number=self.bank["account_number"],
                amount=self.amount,
                add_info=self.transfer_note,
            )
            show_info(self, "Đã lưu", f"Đã lưu ảnh QR tại:\n{fpath}")
        except Exception as exc:
            show_error(self, "Lỗi lưu QR", str(exc))

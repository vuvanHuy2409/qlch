"""
Bộ dựng & in Hoá đơn Khổ Nhỏ Dài (K80 / K58 Receipt Roll) độ phân giải cao bằng QPainter Vector.
Hỗ trợ: Xem trước trực tiếp (Live Preview), In máy in nhiệt/văn phòng, Xuất PDF và Copy ảnh gửi Zalo.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPen,
    QPixmap,
    QTextDocument,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.utils.vietqr import generate_vietqr_png_bytes
from app.utils.vn_money import format_vnd, number_to_vietnamese_words


@lru_cache(maxsize=64)
def _cached_qr_qimage(bank_bin: str, account_number: str, amount_int: int, note: str) -> Optional[QImage]:
    if not bank_bin or not account_number:
        return None
    try:
        png_bytes = generate_vietqr_png_bytes(
            bank_bin=bank_bin,
            account_number=account_number,
            amount=max(0, amount_int),
            add_info=note,
            box_size=7,
        )
        img = QImage()
        img.loadFromData(png_bytes, "PNG")
        return img
    except Exception:
        return None


def _format_shop_phones(shop: Dict[str, Any]) -> str:
    phones = [str(p).strip() for p in [shop.get("phone_primary", ""), shop.get("phone_secondary", "")] if str(p or "").strip()]
    return " - ".join(phones) if phones else "Chưa thêm SĐT (Cài đặt)"


def _wrap_text(font: QFont, text: str, max_width: float) -> List[str]:
    fm = QFontMetricsF(font)
    words = str(text or "").split()
    if not words:
        return []
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        if fm.horizontalAdvance(trial) <= max_width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _draw_or_measure_tall_receipt(
    painter: Optional[QPainter],
    width_px: float,
    invoice: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    bank: Optional[Dict[str, Any]] = None,
    doc_title: str = "HOÁ ĐƠN BÁN HÀNG",
) -> float:
    """
    Hàm lõi vừa đo chiều cao thực tế (khi painter=None) vừa vẽ Vector sắc nét Hoá đơn khổ nhỏ dài.
    Đảm bảo không bao giờ mất chữ, tràn lề hay thừa giấy.
    """
    pad_x = 18.0
    content_w = width_px - pad_x * 2.0
    y = 18.0

    c_dark = QColor("#0f172a")
    c_muted = QColor("#475569")
    c_border = QColor("#94a3b8")
    c_light_bg = QColor("#f1f5f9")
    c_accent = QColor("#1e3a8a")

    f_shop = QFont("Arial", 14, QFont.Weight.Black)
    f_sub = QFont("Arial", 9)
    f_sub_b = QFont("Arial", 9, QFont.Weight.Bold)
    f_title = QFont("Arial", 12, QFont.Weight.Bold)
    f_body = QFont("Arial", 9)
    f_body_b = QFont("Arial", 9, QFont.Weight.Bold)
    f_item = QFont("Arial", 10, QFont.Weight.Bold)
    f_tag = QFont("Arial", 8)
    f_total_lbl = QFont("Arial", 11, QFont.Weight.Bold)
    f_total_val = QFont("Arial", 13, QFont.Weight.Black)
    f_italic = QFont("Arial", 8)
    f_italic.setItalic(True)

    def draw_centered_lines(lines: List[str], font: QFont, color: QColor, line_gap: float = 3.0) -> None:
        nonlocal y
        fm = QFontMetricsF(font)
        lh = fm.height()
        if painter:
            painter.setFont(font)
            painter.setPen(color)
        for ln in lines:
            if painter:
                painter.drawText(QRectF(pad_x, y, content_w, lh + 2), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, ln)
            y += lh + line_gap

    def draw_kv_row(left_txt: str, right_txt: str, font_l: QFont, font_r: QFont, color_r: QColor = c_dark) -> None:
        nonlocal y
        fm = QFontMetricsF(font_r)
        lh = max(QFontMetricsF(font_l).height(), fm.height()) + 3.0
        if painter:
            painter.setFont(font_l)
            painter.setPen(c_muted)
            painter.drawText(QRectF(pad_x, y, content_w * 0.48, lh), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, left_txt)
            painter.setFont(font_r)
            painter.setPen(color_r)
            painter.drawText(QRectF(pad_x + content_w * 0.42, y, content_w * 0.58, lh), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right_txt)
        y += lh

    def draw_divider(dashed: bool = True, spacing: float = 7.0) -> None:
        nonlocal y
        y += spacing * 0.5
        if painter:
            pen = QPen(c_border if dashed else c_dark, 1.0)
            pen.setStyle(Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine)
            painter.setPen(pen)
            painter.drawLine(int(pad_x), int(y), int(width_px - pad_x), int(y))
        y += spacing * 0.5

    # ==================== 1. HEADER THÀNH LƯƠNG MOBILE ====================
    shop_name = (shop.get("shop_name") or "Thành Lương Mobile").upper()
    draw_centered_lines(_wrap_text(f_shop, shop_name, content_w), f_shop, c_accent, line_gap=2.0)

    slogan = (shop.get("slogan") or "").strip()
    if slogan:
        draw_centered_lines(_wrap_text(f_sub, slogan, content_w), f_sub, c_muted, line_gap=2.0)

    phone_str = f"Hotline: {_format_shop_phones(shop)}"
    draw_centered_lines(_wrap_text(f_sub_b, phone_str, content_w), f_sub_b, c_dark, line_gap=2.0)

    addr = (shop.get("address") or "").strip()
    if addr:
        draw_centered_lines(_wrap_text(f_sub, f"ĐC: {addr}", content_w), f_sub, c_muted, line_gap=2.0)

    draw_divider(dashed=False, spacing=10.0)

    # ==================== 2. TIÊU ĐỀ & THÔNG TIN KHÁCH HÀNG ====================
    draw_centered_lines([doc_title], f_title, c_dark, line_gap=4.0)

    inv_code = str(invoice.get("invoice_code") or invoice.get("project_code") or "NHAP-MOI")
    inv_date = str(invoice.get("invoice_date") or invoice.get("start_date") or "")
    cust_name = str(invoice.get("customer_name") or "Khách lẻ")
    cust_phone = str(invoice.get("customer_phone") or "").strip()

    draw_kv_row("Số chứng từ:", inv_code, f_body, f_body_b)
    if inv_date:
        draw_kv_row("Ngày giờ:", inv_date, f_body, f_body)
    draw_kv_row("Khách hàng:", cust_name, f_body, f_body_b)
    if cust_phone:
        draw_kv_row("Số điện thoại:", cust_phone, f_body, f_body_b)

    y += 4.0
    # Thanh tiêu đề bảng sản phẩm
    hdr_h = 22.0
    if painter:
        painter.fillRect(QRectF(pad_x, y, content_w, hdr_h), c_light_bg)
        painter.setPen(QPen(c_dark, 1.0))
        painter.drawLine(int(pad_x), int(y), int(width_px - pad_x), int(y))
        painter.drawLine(int(pad_x), int(y + hdr_h), int(width_px - pad_x), int(y + hdr_h))
        painter.setFont(f_sub_b)
        painter.setPen(c_dark)
        painter.drawText(QRectF(pad_x + 4, y, content_w * 0.62, hdr_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "SẢN PHẨM / THIẾT BỊ")
        painter.drawText(QRectF(pad_x + content_w * 0.62, y, content_w * 0.38 - 4, hdr_h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "THÀNH TIỀN")
    y += hdr_h + 6.0

    # ==================== 3. DANH SÁCH SẢN PHẨM ====================
    if not items:
        draw_centered_lines(["(Chưa chọn sản phẩm nào)"], f_italic, c_muted, line_gap=6.0)
    else:
        for idx, it in enumerate(items, 1):
            name_str = f"{idx}. {it.get('item_name') or it.get('product_name') or 'Sản phẩm'}"
            name_lines = _wrap_text(f_item, name_str, content_w)
            fm_item = QFontMetricsF(f_item)
            for nl in name_lines:
                if painter:
                    painter.setFont(f_item)
                    painter.setPen(c_dark)
                    painter.drawText(QRectF(pad_x, y, content_w, fm_item.height() + 2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, nl)
                y += fm_item.height() + 2.0

            # Dòng IMEI & Bảo hành (nếu có)
            meta_tags: List[str] = []
            imei_str = str(it.get("imei_display") or it.get("spec_note") or "").strip()
            if imei_str:
                meta_tags.append(f"IMEI/SN: {imei_str}")
            bh = int(it.get("warranty_months") or 0)
            if bh > 0:
                meta_tags.append(f"BH: {bh} tháng")
            if meta_tags:
                tag_line = "   • " + "  |  ".join(meta_tags)
                for tl in _wrap_text(f_tag, tag_line, content_w):
                    fm_t = QFontMetricsF(f_tag)
                    if painter:
                        painter.setFont(f_tag)
                        painter.setPen(c_muted)
                        painter.drawText(QRectF(pad_x, y, content_w, fm_t.height() + 1), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, tl)
                    y += fm_t.height() + 1.5

            # Dòng SL x Đơn giá -> Thành tiền
            qty = float(it.get("quantity", 1) or 1)
            unit = str(it.get("unit") or "Chiếc")
            uprice = float(it.get("unit_price", it.get("total_price", 0)) or 0)
            ltotal = float(it.get("line_total", qty * uprice) or 0)

            qty_price_str = f"   {qty:g} {unit}  ×  {format_vnd(uprice)}"
            total_str = format_vnd(ltotal)
            lh_num = QFontMetricsF(f_body_b).height() + 3.0
            if painter:
                painter.setFont(f_body)
                painter.setPen(c_muted)
                painter.drawText(QRectF(pad_x, y, content_w * 0.62, lh_num), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, qty_price_str)
                painter.setFont(f_body_b)
                painter.setPen(c_dark)
                painter.drawText(QRectF(pad_x + content_w * 0.55, y, content_w * 0.45, lh_num), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, total_str)
            y += lh_num

            if idx < len(items):
                draw_divider(dashed=True, spacing=6.0)

    draw_divider(dashed=False, spacing=10.0)

    # ==================== 4. TỔNG KẾT TIỀN ====================
    goods_sub = float(invoice.get("goods_subtotal", 0) or 0)
    design_sub = float(invoice.get("design_service_total", 0) or 0)
    disc_amt = float(invoice.get("discount_amount", 0) or 0)
    deduct_amt = float(invoice.get("tradein_deduct", 0) or 0) + float(invoice.get("deposit_deduct", 0) or 0)
    pay_due = float(invoice.get("amount_to_collect", invoice.get("final_total", goods_sub + design_sub - disc_amt)) or 0)

    if design_sub > 0 or disc_amt > 0 or deduct_amt > 0:
        draw_kv_row("Tiền sản phẩm:", format_vnd(goods_sub), f_body, f_body_b)
    if design_sub > 0:
        draw_kv_row("Phí thiết kế / Lắp đặt:", format_vnd(design_sub), f_body, f_body_b)
    if disc_amt > 0:
        draw_kv_row("Giảm giá / Chiết khấu:", f"-{format_vnd(disc_amt)}", f_body, f_body_b)
    if deduct_amt > 0:
        draw_kv_row("Đã cọc / Thu máy cũ:", f"-{format_vnd(deduct_amt)}", f_body, f_body_b)

    # Khung TỔNG THANH TOÁN nổi bật
    y += 3.0
    box_h = 34.0
    if painter:
        painter.setBrush(c_light_bg)
        painter.setPen(QPen(c_dark, 1.4))
        painter.drawRoundedRect(QRectF(pad_x, y, content_w, box_h), 5.0, 5.0)
        painter.setFont(f_total_lbl)
        painter.setPen(c_dark)
        painter.drawText(QRectF(pad_x + 8, y, content_w * 0.45, box_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "TỔNG CỘNG:")
        painter.setFont(f_total_val)
        painter.setPen(c_accent)
        painter.drawText(QRectF(pad_x + content_w * 0.40, y, content_w * 0.60 - 8, box_h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, format_vnd(pay_due))
    y += box_h + 5.0

    # Số tiền bằng chữ
    words_txt = f"({number_to_vietnamese_words(pay_due)})"
    draw_centered_lines(_wrap_text(f_italic, words_txt, content_w), f_italic, c_muted, line_gap=2.0)

    debt_amt = float(invoice.get("debt_amount", 0) or 0)
    if debt_amt > 0:
        y += 2.0
        draw_kv_row("Khách đã trả:", format_vnd(invoice.get("paid_total", 0)), f_body, f_body_b)
        draw_kv_row("Còn nợ lại:", format_vnd(debt_amt), f_body_b, f_body_b, QColor("#dc2626"))

    note_txt = str(invoice.get("notes") or "").strip()
    if note_txt:
        y += 2.0
        draw_centered_lines(_wrap_text(f_tag, f"Ghi chú: {note_txt}", content_w), f_tag, c_muted, line_gap=2.0)

    # ==================== 5. KHUNG MÃ VIETQR CHUYỂN KHOẢN ====================
    show_qr = bool(shop.get("show_qr_on_invoice", 1))
    qr_note = str(invoice.get("qr_transfer_note") or f"TLM {inv_code}").strip()
    qr_amount = int(round(debt_amt if debt_amt > 0 else pay_due))

    if show_qr and bank and bank.get("bank_bin") and bank.get("account_number"):
        qr_img = _cached_qr_qimage(
            str(bank["bank_bin"]),
            str(bank["account_number"]),
            qr_amount,
            qr_note,
        )
        if qr_img is not None:
            y += 8.0
            qr_size = 156.0
            bank_lines = (
                _wrap_text(f_sub_b, f"{bank.get('bank_code', '')}  •  STK: {bank.get('account_number', '')}", content_w - 16)
                + _wrap_text(f_tag, f"Chủ TK: {bank.get('account_holder', '')}", content_w - 16)
                + _wrap_text(f_tag, f"Nội dung: {qr_note}", content_w - 16)
            )
            qr_box_h = 24.0 + qr_size + 8.0 + len(bank_lines) * 14.0 + 8.0
            if painter:
                painter.setBrush(QColor("#ffffff"))
                painter.setPen(QPen(c_border, 1.0, Qt.PenStyle.SolidLine))
                painter.drawRoundedRect(QRectF(pad_x + 8, y, content_w - 16, qr_box_h), 6.0, 6.0)

                painter.setFont(f_sub_b)
                painter.setPen(c_accent)
                painter.drawText(QRectF(pad_x + 8, y + 5, content_w - 16, 18), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, "QUÉT MÃ QR CHUYỂN KHOẢN")

                qr_x = (width_px - qr_size) / 2.0
                painter.drawImage(QRectF(qr_x, y + 24.0, qr_size, qr_size), qr_img)

                by = y + 24.0 + qr_size + 4.0
                for idx_bl, bl in enumerate(bank_lines):
                    painter.setFont(f_sub_b if idx_bl == 0 else f_tag)
                    painter.setPen(c_dark if idx_bl == 0 else c_muted)
                    painter.drawText(QRectF(pad_x + 12, by, content_w - 24, 14), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, bl)
                    by += 14.0
            y += qr_box_h + 6.0

    # ==================== 6. BẢO HÀNH & LỜI CẢM ƠN CUỐI BILL ====================
    draw_divider(dashed=True, spacing=8.0)
    warranty_raw = str(shop.get("warranty_policy") or "").strip()
    if warranty_raw:
        for wline in warranty_raw.splitlines():
            if wline.strip():
                draw_centered_lines(_wrap_text(f_tag, wline.strip(), content_w), f_tag, c_muted, line_gap=1.5)

    footer_msg = (shop.get("invoice_footer") or "Cảm ơn Quý khách đã ủng hộ Thành Lương Mobile!").strip()
    y += 3.0
    draw_centered_lines(_wrap_text(f_sub_b, footer_msg, content_w), f_sub_b, c_dark, line_gap=2.0)

    return y + 16.0


def render_receipt_qimage(
    invoice: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    bank: Optional[Dict[str, Any]] = None,
    paper_size: str = "K80",
    scale: float = 2.5,
    doc_title: str = "HOÁ ĐƠN BÁN HÀNG",
) -> QImage:
    """Xuất Hoá đơn khổ nhỏ dài ra ảnh QImage siêu nét (dùng cho Xem trước trực tiếp, Lưu PNG hoặc Copy dán Zalo)."""
    logical_w = 265.0 if paper_size == "K58" else 340.0
    logical_h = _draw_or_measure_tall_receipt(None, logical_w, invoice, items, shop, bank, doc_title=doc_title)

    img = QImage(int(logical_w * scale), int(logical_h * scale), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(scale)
    img.fill(QColor("#ffffff"))

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    _draw_or_measure_tall_receipt(painter, logical_w, invoice, items, shop, bank, doc_title=doc_title)
    painter.end()
    return img


def print_tall_receipt_direct(
    parent_widget: Optional[QWidget],
    invoice: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    bank: Optional[Dict[str, Any]] = None,
    paper_size: str = "K80",
    pdf_output_path: Optional[Path] = None,
    doc_title: str = "HOÁ ĐƠN BÁN HÀNG",
) -> bool:
    """In trực tiếp Hoá đơn khổ nhỏ dài (K80 / K58) ra máy in hoặc xuất ra file PDF đúng tỷ lệ cuộn giấy."""
    width_mm = 58.0 if paper_size == "K58" else 80.0
    logical_w = 265.0 if paper_size == "K58" else 340.0
    logical_h = _draw_or_measure_tall_receipt(None, logical_w, invoice, items, shop, bank, doc_title=doc_title)
    height_mm = max(120.0, (logical_h / logical_w) * width_mm + 6.0)

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    default_printer = str(shop.get("default_printer_name") or "").strip()

    if pdf_output_path is not None:
        pdf_output_path.parent.mkdir(parents=True, exist_ok=True)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(pdf_output_path))
    else:
        if default_printer:
            printer.setPrinterName(default_printer)
        dlg = QPrintDialog(printer, parent_widget)
        dlg.setWindowTitle("Chọn Máy in Hoá đơn - Thành Lương Mobile")
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return False

    printer.setPageSize(QPageSize(QSizeF(width_mm, height_mm), QPageSize.Unit.Millimeter))
    printer.setPageMargins(QMarginsF(1.5, 1.5, 1.5, 1.5), QPageLayout.Unit.Millimeter)

    painter = QPainter(printer)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    page_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
    scale_factor = page_rect.width() / logical_w
    painter.scale(scale_factor, scale_factor)
    _draw_or_measure_tall_receipt(painter, logical_w, invoice, items, shop, bank, doc_title=doc_title)
    painter.end()
    return True


class LiveReceiptPreviewWidget(QScrollArea):
    """Khung xem trước trực tiếp tờ Hoá đơn nhỏ dài ngay trên màn hình Bán hàng."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setStyleSheet(
            """
            QScrollArea {
                background-color: #cbd5e1;
                border: 1px solid #94a3b8;
                border-radius: 8px;
            }
            """
        )
        container = QWidget()
        container.setStyleSheet("background-color: #cbd5e1;")
        lay = QVBoxLayout(container)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self.lbl_paper = QLabel()
        self.lbl_paper.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_paper.setStyleSheet("background-color: #ffffff; border: 1px solid #64748b;")
        lay.addWidget(self.lbl_paper)
        self.setWidget(container)
        self._last_img: Optional[QImage] = None

    def update_receipt(
        self,
        invoice: Dict[str, Any],
        items: List[Dict[str, Any]],
        shop: Dict[str, Any],
        bank: Optional[Dict[str, Any]] = None,
        paper_size: str = "K80",
        doc_title: str = "HOÁ ĐƠN BÁN HÀNG",
    ) -> None:
        img = render_receipt_qimage(invoice, items, shop, bank, paper_size=paper_size, scale=2.0, doc_title=doc_title)
        self._last_img = img
        pix = QPixmap.fromImage(img)
        self.lbl_paper.setPixmap(pix)
        self.lbl_paper.setFixedSize(pix.deviceIndependentSize().toSize())

    def copy_to_clipboard(self) -> bool:
        if self._last_img is None:
            return False
        cb = QGuiApplication.clipboard()
        cb.setImage(self._last_img)
        return True


class TallReceiptDialog(QDialog):
    """Hộp thoại Xem & Xuất Hoá đơn Khổ Nhỏ Dài hiện đại (In máy in, Copy ảnh dán Zalo, Xuất PDF/PNG)."""

    def __init__(
        self,
        invoice: Dict[str, Any],
        items: List[Dict[str, Any]],
        shop: Dict[str, Any],
        bank: Optional[Dict[str, Any]] = None,
        paper_size: str = "K80",
        doc_title: str = "HOÁ ĐƠN BÁN HÀNG",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.invoice = invoice
        self.items = items
        self.shop = shop
        self.bank = bank
        self.paper_size = paper_size if paper_size in ("K80", "K58") else "K80"
        self.doc_title = doc_title

        code = invoice.get("invoice_code") or invoice.get("project_code") or "Receipt"
        self.setWindowTitle(f"Hoá đơn {code} — Thành Lương Mobile")
        self.resize(470, 740)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        btn_bar = QHBoxLayout()
        btn_print = QPushButton("🖨️ In Máy In Ngay")
        btn_print.setProperty("variant", "primary")
        btn_print.clicked.connect(self._do_print)

        btn_copy = QPushButton("📋 Copy Ảnh (Dán Zalo)")
        btn_copy.setProperty("variant", "success")
        btn_copy.clicked.connect(self._do_copy)

        btn_pdf = QPushButton("📄 Lưu PDF")
        btn_pdf.clicked.connect(self._do_pdf)

        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(self.accept)

        btn_bar.addWidget(btn_print)
        btn_bar.addWidget(btn_copy)
        btn_bar.addWidget(btn_pdf)
        btn_bar.addWidget(btn_close)
        lay.addLayout(btn_bar)

        self.lbl_notice = QLabel("Khổ hoá đơn nhỏ dài chuẩn K80 (80mm) • Kéo cuộn để xem toàn bộ bill & mã QR")
        self.lbl_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_notice.setStyleSheet("color:#475569; font-size:11px;")
        lay.addWidget(self.lbl_notice)

        self.preview = LiveReceiptPreviewWidget(self)
        self.preview.update_receipt(invoice, items, shop, bank, paper_size=self.paper_size, doc_title=self.doc_title)
        lay.addWidget(self.preview, 1)

    def _do_print(self) -> None:
        print_tall_receipt_direct(
            self,
            self.invoice,
            self.items,
            self.shop,
            self.bank,
            paper_size=self.paper_size,
            doc_title=self.doc_title,
        )

    def _do_copy(self) -> None:
        if self.preview.copy_to_clipboard():
            self.lbl_notice.setText("✅ Đã copy ảnh Hoá đơn sắc nét vào bộ nhớ tạm! Bạn có thể bấm Ctrl+V / Cmd+V dán gửi Zalo ngay.")
            self.lbl_notice.setStyleSheet("color:#16a34a; font-weight:bold; font-size:12px;")

    def _do_pdf(self) -> None:
        code = self.invoice.get("invoice_code") or self.invoice.get("project_code") or "HoaDon"
        fp, _ = QFileDialog.getSaveFileName(self, "Lưu Hoá đơn PDF khổ nhỏ dài", f"HoaDon_{code}.pdf", "PDF (*.pdf)")
        if fp:
            print_tall_receipt_direct(
                self,
                self.invoice,
                self.items,
                self.shop,
                self.bank,
                paper_size=self.paper_size,
                pdf_output_path=Path(fp),
                doc_title=self.doc_title,
            )
            self.lbl_notice.setText(f"✅ Đã lưu PDF tại: {fp}")


# ==================== GIỮ TƯƠNG THÍCH HÀM GỌI TỪ CÁC MÀN HÌNH KHÁC ====================

def open_tall_receipt_preview(
    parent_widget: Optional[QWidget],
    invoice: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    bank: Optional[Dict[str, Any]] = None,
    paper_size: str = "K80",
    doc_title: str = "HOÁ ĐƠN BÁN HÀNG",
) -> None:
    dlg = TallReceiptDialog(
        invoice=invoice,
        items=items,
        shop=shop,
        bank=bank,
        paper_size=paper_size,
        doc_title=doc_title,
        parent=parent_widget,
    )
    dlg.exec()


def render_sales_invoice_html(
    invoice: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    bank: Optional[Dict[str, Any]] = None,
    paper_size: str = "K80",
) -> str:
    """Hàm hỗ trợ kiểm thử nội dung văn bản hoá đơn."""
    shop_name = shop.get("shop_name") or "Thành Lương Mobile"
    return f"<html><body><h1>{shop_name}</h1><div>{invoice.get('invoice_code', '')}</div></body></html>"


def export_html_to_pdf(html_content: str, output_pdf_path: Path, paper_size: str = "K80") -> Path:
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(output_pdf_path))
    doc = QTextDocument()
    doc.setHtml(html_content)
    doc.print_(printer)
    return output_pdf_path


def render_purchase_invoice_html(invoice: Dict[str, Any], items: List[Dict[str, Any]], shop: Dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{i}</td><td>{it.get('product_name')}</td><td>{it.get('quantity'):g}</td><td>{format_vnd(it.get('unit_cost'))}</td><td>{format_vnd(it.get('line_total'))}</td></tr>"
        for i, it in enumerate(items, 1)
    )
    return f"""
    <html><body style="font-family:Arial; font-size:12px;">
        <h2>{shop.get('shop_name', 'Thành Lương Mobile')} — PHIẾU NHẬP KHO ({invoice.get('invoice_code')})</h2>
        <p>Đối tác: <b>{invoice.get('seller_name', '')}</b> | SĐT: {invoice.get('seller_phone', '')} | Ngày: {invoice.get('invoice_date', '')}</p>
        <table border="1" cellspacing="0" cellpadding="5" width="100%">
            <tr><th>STT</th><th>Sản phẩm</th><th>SL</th><th>Giá nhập</th><th>Thành tiền</th></tr>
            {rows}
        </table>
        <h3>Tổng tiền nhập: {format_vnd(invoice.get('total_amount'))}</h3>
    </body></html>
    """


def render_repair_ticket_html(ticket: Dict[str, Any], shop: Dict[str, Any], bank: Optional[Dict[str, Any]] = None) -> str:
    return f"""
    <html><body style="font-family:Arial; font-size:12px;">
        <h2>{shop.get('shop_name', 'Thành Lương Mobile')}</h2>
        <h3>PHIẾU SỬA CHỮA & BẢO HÀNH: {ticket.get('ticket_code')}</h3>
        <p>Khách hàng: <b>{ticket.get('customer_name')}</b> - {ticket.get('customer_phone')}</p>
        <p>Thiết bị: <b>{ticket.get('device_model')}</b> | IMEI: {ticket.get('imei_serial')}</p>
        <p>Mô tả lỗi: {ticket.get('problem_desc')}</p>
        <h3>Tổng chi phí: {format_vnd(ticket.get('total_charge'))}</h3>
    </body></html>
    """


def open_print_preview_dialog(
    parent_widget: Any,
    html_content: str,
    paper_size: str = "A5",
    default_printer_name: str = "",
    window_title: str = "Xem trước bản in",
) -> None:
    from PySide6.QtPrintSupport import QPrintPreviewDialog

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    if default_printer_name:
        printer.setPrinterName(default_printer_name)
    dlg = QPrintPreviewDialog(printer, parent_widget)
    dlg.setWindowTitle(window_title)
    dlg.resize(860, 680)
    dlg.paintRequested.connect(lambda p: _print_doc(html_content, p))
    dlg.exec()


def _print_doc(html_content: str, printer: QPrinter) -> None:
    doc = QTextDocument()
    doc.setHtml(html_content)
    doc.print_(printer)

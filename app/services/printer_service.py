"""Kiểm tra máy in: đọc thông tin hệ điều hành cung cấp, suy ra khổ giấy và in trang thử."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPainter, QTextDocument
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo

THERMAL_PAPERS = ("K58", "K80")
_THERMAL_WORDS = re.compile(r"(thermal|receipt|pos|xprinter|xp-|tm-t|rp-?\d|k58|k80|58\s?mm|80\s?mm)", re.I)
_STATE_TEXT = {
    QPrinter.PrinterState.Idle: "Sẵn sàng",
    QPrinter.PrinterState.Active: "Đang in",
    QPrinter.PrinterState.Aborted: "Đã huỷ lệnh in",
    QPrinter.PrinterState.Error: "Đang lỗi / ngoại tuyến",
}


def paper_from_width(width_mm: float) -> str:
    if width_mm <= 0:
        return ""
    if width_mm <= 65:
        return "K58"
    if width_mm <= 90:
        return "K80"
    if width_mm <= 160:
        return "A5"
    return "A4"


def recommend_paper(default_width_mm: float, model_text: str) -> str:
    """Ưu tiên khổ cuộn mà driver khai báo; nếu driver để A4 thì dựa vào tên dòng máy in nhiệt."""
    by_width = paper_from_width(default_width_mm)
    if by_width in THERMAL_PAPERS:
        return by_width
    if _THERMAL_WORDS.search(model_text or ""):
        return "K58" if re.search(r"(?<!\d)58(?!\d)", model_text) else "K80"
    return by_width or "A4"


def probe_printer(name: str = "") -> Optional[Dict[str, Any]]:
    """None nghĩa là hệ điều hành không thấy máy in (chưa cài driver / chưa thêm máy in)."""
    if name:
        if name not in QPrinterInfo.availablePrinterNames():
            return None
        info = QPrinterInfo.printerInfo(name)
    else:
        info = QPrinterInfo.defaultPrinter()
    if info.isNull():
        return None
    page = info.defaultPageSize()
    size = page.size(QPageSize.Unit.Millimeter) if page.isValid() else QSizeF()
    width, height = max(0.0, size.width()), max(0.0, size.height())
    model_text = f"{info.printerName()} {info.makeAndModel()} {info.description()}"
    sizes: List[str] = [p.name() for p in info.supportedPageSizes()]
    return {
        "name": info.printerName(),
        "model": info.makeAndModel(),
        "description": info.description(),
        "location": info.location(),
        "remote": info.isRemote(),
        "state": _STATE_TEXT.get(info.state(), "Không rõ"),
        "ready": info.state() in (QPrinter.PrinterState.Idle, QPrinter.PrinterState.Active),
        "default_page": page.name() if page.isValid() else "",
        "width_mm": width,
        "height_mm": height,
        "page_sizes": sizes,
        "resolutions": list(info.supportedResolutions()),
        "paper": recommend_paper(width, model_text),
    }


def describe_printer(info: Dict[str, Any]) -> str:
    lines = [
        f"Máy in: {info['name']}",
        f"Trạng thái: {info['state']}",
        f"Dòng máy: {info['model'] or 'Driver không cung cấp'}",
        f"Kết nối: {'Máy in mạng' if info['remote'] else 'Máy in tại máy này'}",
    ]
    if info["location"]:
        lines.append(f"Vị trí: {info['location']}")
    if info["default_page"]:
        lines.append(f"Giấy mặc định: {info['default_page']} ({info['width_mm']:.0f} x {info['height_mm']:.0f} mm)")
    if info["resolutions"]:
        lines.append(f"Độ phân giải: {max(info['resolutions'])} dpi")
    if info["page_sizes"]:
        shown = ", ".join(info["page_sizes"][:6])
        lines.append(f"Khổ hỗ trợ: {shown}{'…' if len(info['page_sizes']) > 6 else ''}")
    lines.append(f"Khổ sẽ dùng: {info['paper']}")
    return "\n".join(lines)


def print_test_page(printer: QPrinter, paper: str, shop_name: str) -> bool:
    lines = [
        shop_name.upper(),
        "TRANG IN THỬ",
        f"Khổ giấy: {paper}",
        f"Thời gian: {datetime.now():%d/%m/%Y %H:%M}",
        "Tiếng Việt: ă â đ ê ô ơ ư - Bảo hành",
        "1234567890  |  25.900.000 ₫",
    ]
    if paper in THERMAL_PAPERS:
        width_mm, logical_w = (58.0, 265.0) if paper == "K58" else (80.0, 340.0)
        printer.setPageSize(QPageSize(QSizeF(width_mm, 70.0), QPageSize.Unit.Millimeter))
        printer.setPageMargins(QMarginsF(1.5, 1.5, 1.5, 1.5), QPageLayout.Unit.Millimeter)
        painter = QPainter()
        if not painter.begin(printer):
            return False
        factor = printer.pageRect(QPrinter.Unit.DevicePixel).width() / logical_w
        painter.scale(factor, factor)
        font = QFont("Arial")
        font.setPixelSize(14)
        painter.setFont(font)
        for index, line in enumerate(lines):
            painter.drawText(QRectF(0, 6 + index * 24, logical_w, 22), Qt.AlignmentFlag.AlignCenter, line)
        # Hai vạch sát mép: in ra thiếu vạch nào là chọn sai khổ
        painter.drawLine(1, 0, 1, 160)
        painter.drawLine(int(logical_w) - 2, 0, int(logical_w) - 2, 160)
        return painter.end()

    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A5 if paper == "A5" else QPageSize.PageSizeId.A4))
    doc = QTextDocument()
    doc.setDefaultFont(QFont("Arial", 14))
    doc.setHtml("".join(f"<p align='center'>{line}</p>" for line in lines))
    doc.print_(printer)
    return printer.printerState() != QPrinter.PrinterState.Error

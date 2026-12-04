"""Bộ xuất/nhập Excel chuyên nghiệp (.xlsx) có công thức tự động và nhúng trực tiếp Mã QR Ngân hàng."""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.config import PathManager
from app.utils.text_format import format_phone
from app.utils.vietqr import generate_vietqr_png_bytes
from app.utils.vn_money import number_to_vietnamese_words

VND_FORMAT = '#,##0 "₫"'

THIN_SIDE = Side(border_style="thin", color="94A3B8")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
HEADER_FILL = PatternFill("solid", fgColor="1E3A8A")
SUBHEADER_FILL = PatternFill("solid", fgColor="EFF6FF")
PROFIT_FILL = PatternFill("solid", fgColor="DCFCE7")
WARN_FILL = PatternFill("solid", fgColor="FEF3C7")


def _default_export_file(filename: str) -> Path:
    export_dir = PathManager.load().export_path
    export_dir.mkdir(parents=True, exist_ok=True)
    return export_dir / filename


def _shop_phone_text(shop: Dict[str, Any]) -> str:
    phones = [str(p).strip() for p in [shop.get("phone_primary", ""), shop.get("phone_secondary", "")] if str(p or "").strip()]
    return " - ".join(phones) if phones else "Chưa cài đặt SĐT"


def _auto_fit_columns(ws: Any, min_width: int = 10, max_width: int = 46) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            val_str = str(cell.value or "")
            if val_str.startswith("="):
                val_str = "123,456,789 ₫"
            longest = max(longest, len(val_str))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, longest + 4))


def _embed_qr_into_sheet(
    ws: Any,
    anchor_cell: str,
    bank: Optional[Dict[str, Any]],
    amount: float,
    transfer_note: str,
) -> None:
    if not bank or not bank.get("bank_bin") or not bank.get("account_number"):
        return
    png_bytes = generate_vietqr_png_bytes(
        bank_bin=bank["bank_bin"],
        account_number=bank["account_number"],
        amount=max(0.0, float(amount or 0)),
        add_info=transfer_note,
        box_size=5,
    )
    img_stream = io.BytesIO(png_bytes)
    xl_img = XLImage(img_stream)
    xl_img.width = 145
    xl_img.height = 145
    ws.add_image(xl_img, anchor_cell)


def export_sales_invoice_excel(
    invoice: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    bank: Optional[Dict[str, Any]] = None,
    output_path: Optional[Path] = None,
) -> Path:
    """Xuất Hoá đơn Xuất ra Excel chuẩn in ấn kèm công thức và ảnh Mã QR chuyển khoản."""
    code = invoice.get("invoice_code", f"HDX_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    target = output_path or _default_export_file(f"HoaDonXuat_{code}.xlsx")
    target.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "HoaDonBanHang"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    shop_name = shop.get("shop_name") or "Thành Lương Mobile"
    ws["A1"] = shop_name.upper()
    ws["A1"].font = Font(name="Arial", size=15, bold=True, color="1E3A8A")
    ws["A2"] = f"Hotline / Zalo: {_shop_phone_text(shop)}"
    ws["A2"].font = Font(name="Arial", size=10, bold=True)
    ws["A3"] = f"Địa chỉ: {shop.get('address') or '—'}"

    ws["E1"] = "HOÁ ĐƠN BÁN HÀNG & BẢO HÀNH"
    ws["E1"].font = Font(name="Arial", size=14, bold=True, color="B91C1C")
    ws["E2"] = f"Số HĐ: {code}"
    ws["E2"].font = Font(name="Arial", size=10, bold=True)
    ws["E3"] = f"Ngày lập: {invoice.get('invoice_date', '')}"

    ws["A5"] = f"Khách hàng: {invoice.get('customer_name') or 'Khách lẻ'}"
    ws["A5"].font = Font(bold=True)
    ws["D5"] = f"SĐT Khách: {invoice.get('customer_phone') or '—'}"
    ws["A6"] = f"Địa chỉ: {invoice.get('customer_address') or '—'} | Ghi chú: {invoice.get('notes') or '—'}"

    headers = ["STT", "Tên sản phẩm / Dịch vụ Thiết kế", "IMEI / Serial", "ĐVT", "SL", "Đơn giá bán", "Giảm dòng", "Bảo hành (Tháng)", "Thành tiền"]
    header_row = 8
    for col_idx, text in enumerate(headers, 1):
        c = ws.cell(row=header_row, column=col_idx, value=text)
        c.font = Font(color="FFFFFF", bold=True, size=10)
        c.fill = HEADER_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = CELL_BORDER

    start_row = 9
    for idx, it in enumerate(items, 1):
        r = start_row + idx - 1
        ws.cell(row=r, column=1, value=idx).alignment = Alignment(horizontal="center")
        ws.cell(row=r, column=2, value=it.get("item_name", ""))
        ws.cell(row=r, column=3, value=it.get("imei_display", ""))
        ws.cell(row=r, column=4, value=it.get("unit", "Chiếc")).alignment = Alignment(horizontal="center")
        ws.cell(row=r, column=5, value=float(it.get("quantity", 1)))
        ws.cell(row=r, column=6, value=float(it.get("unit_price", 0))).number_format = VND_FORMAT
        ws.cell(row=r, column=7, value=float(it.get("discount_line", 0))).number_format = VND_FORMAT
        ws.cell(row=r, column=8, value=int(it.get("warranty_months", 0))).alignment = Alignment(horizontal="center")
        formula_cell = ws.cell(row=r, column=9, value=f"=E{r}*F{r}-G{r}")
        formula_cell.number_format = VND_FORMAT
        formula_cell.font = Font(bold=True)
        for col_i in range(1, 10):
            ws.cell(row=r, column=col_i).border = CELL_BORDER

    end_row = max(start_row, start_row + len(items) - 1)
    sum_row = end_row + 2
    pay_due = float(invoice.get("amount_to_collect", invoice.get("final_total", 0)) or 0)

    summary_lines = [
        ("Tổng thành tiền dòng:", f"=SUM(I{start_row}:I{end_row})", False),
        ("Chiết khấu tổng đơn:", float(invoice.get("discount_amount", 0)), False),
        ("Thuế VAT:", float(invoice.get("tax_amount", 0)), False),
        ("Trừ Đặt cọc / Thu máy cũ:", float(invoice.get("tradein_deduct", 0)) + float(invoice.get("deposit_deduct", 0)), False),
        ("TỔNG CẦN THANH TOÁN:", pay_due, True),
        ("Khách đã thanh toán:", float(invoice.get("paid_total", 0)), False),
        ("Còn nợ lại:", float(invoice.get("debt_amount", 0)), False),
    ]
    for offset, (label, val, highlight) in enumerate(summary_lines):
        rr = sum_row + offset
        lbl_cell = ws.cell(row=rr, column=7, value=label)
        ws.merge_cells(start_row=rr, start_column=7, end_row=rr, end_column=8)
        lbl_cell.font = Font(bold=highlight)
        val_cell = ws.cell(row=rr, column=9, value=val)
        val_cell.number_format = VND_FORMAT
        val_cell.font = Font(bold=True, color="1E3A8A" if highlight else "0F172A")
        if highlight:
            lbl_cell.fill = SUBHEADER_FILL
            val_cell.fill = SUBHEADER_FILL
        for cc in (7, 8, 9):
            ws.cell(row=rr, column=cc).border = CELL_BORDER

    ws.cell(row=sum_row, column=1, value=f"Bằng chữ: {number_to_vietnamese_words(pay_due)}").font = Font(italic=True, bold=True)

    if bank and bank.get("account_number"):
        qr_note = invoice.get("qr_transfer_note") or f"TLM {code}"
        ws.cell(row=sum_row + 2, column=1, value="THÔNG TIN CHUYỂN KHOẢN NGÂN HÀNG:").font = Font(bold=True, color="1E3A8A")
        ws.cell(row=sum_row + 3, column=1, value=f"Ngân hàng: {bank.get('bank_name')} ({bank.get('bank_code')})")
        ws.cell(row=sum_row + 4, column=1, value=f"Số tài khoản: {bank.get('account_number')} - Chủ TK: {bank.get('account_holder')}")
        ws.cell(row=sum_row + 5, column=1, value=f"Nội dung CK: {qr_note}")
        _embed_qr_into_sheet(ws, f"D{sum_row + 2}", bank, pay_due, qr_note)

    _auto_fit_columns(ws)
    wb.save(str(target))
    return target


def export_purchase_invoice_excel(
    invoice: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    output_path: Optional[Path] = None,
) -> Path:
    """Xuất Hoá đơn Nhập kho / Thu mua máy ra Excel."""
    code = invoice.get("invoice_code", "HDN")
    target = output_path or _default_export_file(f"HoaDonNhap_{code}.xlsx")
    target.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "HoaDonNhap"

    ws["A1"] = (shop.get("shop_name") or "Thành Lương Mobile").upper()
    ws["A1"].font = Font(size=14, bold=True, color="0F766E")
    ws["A2"] = f"SĐT: {_shop_phone_text(shop)}"
    ws["D1"] = "HOÁ ĐƠN NHẬP HÀNG / THU MUA"
    ws["D1"].font = Font(size=13, bold=True)
    ws["D2"] = f"Mã phiếu: {code} | Ngày: {invoice.get('invoice_date', '')}"
    if invoice.get("import_type") == "TRADE_IN":
        ws["A4"] = f"Người bán: {invoice.get('seller_name') or '—'} | SĐT: {format_phone(invoice.get('seller_phone')) or '—'} | CCCD: {invoice.get('seller_id_card') or '—'}"
    else:
        ws["A4"] = f"Nhà cung cấp: {invoice.get('supplier_name') or '—'}"
        ws["A5"] = f"Người giao hàng: {invoice.get('seller_name') or '—'} | SĐT: {format_phone(invoice.get('seller_phone')) or '—'}"

    headers = ["STT", "Mã SP", "Tên sản phẩm / Linh kiện", "ĐVT", "SL", "Đơn giá đầu vào", "Phí VC phân bổ/ĐV", "Thành tiền nhập", "Danh sách IMEI"]
    for idx, h in enumerate(headers, 1):
        c = ws.cell(row=6, column=idx, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
        c.border = CELL_BORDER

    start_row = 7
    for i, it in enumerate(items, 1):
        r = start_row + i - 1
        ws.cell(row=r, column=1, value=i)
        ws.cell(row=r, column=2, value=it.get("product_sku", ""))
        ws.cell(row=r, column=3, value=it.get("product_name", ""))
        ws.cell(row=r, column=4, value=it.get("unit", "Chiếc"))
        ws.cell(row=r, column=5, value=float(it.get("quantity", 1)))
        ws.cell(row=r, column=6, value=float(it.get("unit_cost", 0))).number_format = VND_FORMAT
        ws.cell(row=r, column=7, value=float(it.get("allocated_ship_unit", 0))).number_format = VND_FORMAT
        c_tot = ws.cell(row=r, column=8, value=f"=E{r}*F{r}")
        c_tot.number_format = VND_FORMAT
        ws.cell(row=r, column=9, value=it.get("imeis_display", ""))
        for col_i in range(1, 10):
            ws.cell(row=r, column=col_i).border = CELL_BORDER

    end_r = max(start_row, start_row + len(items) - 1)
    sr = end_r + 2
    ws.cell(row=sr, column=7, value="Phí vận chuyển lô hàng:").font = Font(bold=True)
    ws.cell(row=sr, column=8, value=float(invoice.get("shipping_fee", 0))).number_format = VND_FORMAT
    ws.cell(row=sr + 1, column=7, value="Chiết khấu NCC:").font = Font(bold=True)
    ws.cell(row=sr + 1, column=8, value=float(invoice.get("discount_amount", 0))).number_format = VND_FORMAT
    ws.cell(row=sr + 2, column=7, value="TỔNG TIỀN NHẬP:").font = Font(bold=True, color="0F766E")
    ws.cell(row=sr + 2, column=8, value=float(invoice.get("total_amount", 0))).number_format = VND_FORMAT
    ws.cell(row=sr + 3, column=7, value="Đã thanh toán:")
    ws.cell(row=sr + 3, column=8, value=float(invoice.get("paid_total", 0))).number_format = VND_FORMAT
    ws.cell(row=sr + 4, column=7, value="Còn nợ NCC:").font = Font(bold=True, color="B91C1C")
    ws.cell(row=sr + 4, column=8, value=float(invoice.get("debt_amount", 0))).number_format = VND_FORMAT

    _auto_fit_columns(ws)
    ws.column_dimensions["A"].width = 8  # dòng tiêu đề dài không được kéo giãn cột STT
    wb.save(str(target))
    return target


def export_project_excel(
    project: Dict[str, Any],
    items: List[Dict[str, Any]],
    shop: Dict[str, Any],
    bank: Optional[Dict[str, Any]] = None,
    internal_mode: bool = False,
    output_path: Optional[Path] = None,
) -> Path:
    """Xuất Dự án & Build Tiền Thiết kế ra Excel (Bản Báo giá Khách hàng hoặc Bản Tính Lãi Nội Bộ)."""
    code = project.get("project_code", "DA")
    suffix = "NoiBo_GiaVon" if internal_mode else "BaoGiaKhach"
    target = output_path or _default_export_file(f"DuAn_{code}_{suffix}.xlsx")
    target.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DuAnThietKe"

    shop_name = shop.get("shop_name") or "Thành Lương Mobile"
    ws["A1"] = shop_name.upper()
    ws["A1"].font = Font(size=15, bold=True, color="1E3A8A")
    ws["A2"] = f"Hotline / Zalo: {_shop_phone_text(shop)}"
    ws["E1"] = "BẢNG TÍNH ĐẦU VÀO - THIẾT KẾ - GIÁ BÁN (NỘI BỘ)" if internal_mode else "BẢNG BÁO GIÁ DỰ ÁN & THIẾT KẾ"
    ws["E1"].font = Font(size=13, bold=True, color="B91C1C" if internal_mode else "1E3A8A")
    ws["E2"] = f"Mã dự án: {code} | Tên dự án: {project.get('project_name', '')}"
    ws["A4"] = f"Khách hàng: {project.get('customer_name') or '—'} | SĐT: {project.get('customer_phone') or '—'}"
    ws["A5"] = f"Phạm vi thiết kế: {project.get('scope_description') or '—'}"

    if internal_mode:
        headers = ["STT", "Loại hạng mục", "Tên Thiết bị / Hạng mục Thiết kế", "Thông số", "ĐVT", "SL", "Đơn giá Đầu vào", "Tổng vốn Đầu vào", "Đơn giá Báo khách", "Thành tiền Bán", "Lãi gộp dòng"]
    else:
        headers = ["STT", "Hạng mục Thiết bị / Vật tư / Dịch vụ Thiết kế", "Thông số / Mô tả", "ĐVT", "SL", "Đơn giá", "Thành tiền", "Bảo hành (Tháng)"]

    h_row = 7
    for c_idx, h_text in enumerate(headers, 1):
        c = ws.cell(row=h_row, column=c_idx, value=h_text)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
        c.border = CELL_BORDER
        c.alignment = Alignment(horizontal="center", wrap_text=True)

    start_row = 8
    for idx, it in enumerate(items, 1):
        r = start_row + idx - 1
        if internal_mode:
            ws.cell(row=r, column=1, value=idx)
            ws.cell(row=r, column=2, value=it.get("row_type", ""))
            ws.cell(row=r, column=3, value=it.get("item_name", ""))
            ws.cell(row=r, column=4, value=it.get("spec_note", ""))
            ws.cell(row=r, column=5, value=it.get("unit", "Bộ"))
            ws.cell(row=r, column=6, value=float(it.get("quantity", 1)))
            ws.cell(row=r, column=7, value=float(it.get("unit_cost", 0))).number_format = VND_FORMAT
            ws.cell(row=r, column=8, value=f"=F{r}*G{r}").number_format = VND_FORMAT
            ws.cell(row=r, column=9, value=float(it.get("unit_price", 0))).number_format = VND_FORMAT
            ws.cell(row=r, column=10, value=f"=F{r}*I{r}").number_format = VND_FORMAT
            prof_c = ws.cell(row=r, column=11, value=f"=J{r}-H{r}")
            prof_c.number_format = VND_FORMAT
            prof_c.fill = PROFIT_FILL
            for ci in range(1, 12):
                ws.cell(row=r, column=ci).border = CELL_BORDER
        else:
            ws.cell(row=r, column=1, value=idx)
            ws.cell(row=r, column=2, value=it.get("item_name", ""))
            ws.cell(row=r, column=3, value=it.get("spec_note", ""))
            ws.cell(row=r, column=4, value=it.get("unit", "Bộ"))
            ws.cell(row=r, column=5, value=float(it.get("quantity", 1)))
            ws.cell(row=r, column=6, value=float(it.get("unit_price", 0))).number_format = VND_FORMAT
            ws.cell(row=r, column=7, value=f"=E{r}*F{r}").number_format = VND_FORMAT
            ws.cell(row=r, column=8, value=int(it.get("warranty_months", 0)))
            for ci in range(1, 9):
                ws.cell(row=r, column=ci).border = CELL_BORDER

    end_r = max(start_row, start_row + len(items) - 1)
    sr = end_r + 2
    remain = float(project.get("remaining_amount", project.get("total_quote_price", 0)) or 0)

    if internal_mode:
        ws.cell(row=sr, column=9, value="Tổng vốn đầu vào (+Chi phí phụ):").font = Font(bold=True)
        ws.cell(row=sr, column=10, value=float(project.get("total_input_cost", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 1, column=9, value="Tổng tiền Thiết kế thu khách:").font = Font(bold=True)
        ws.cell(row=sr + 1, column=10, value=float(project.get("design_sell_total", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 2, column=9, value="TỔNG BÁO GIÁ SAU CK & THUẾ:").font = Font(bold=True, color="1E3A8A")
        ws.cell(row=sr + 2, column=10, value=float(project.get("total_quote_price", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 3, column=9, value=f"LỢI NHUẬN DỰ KIẾN ({project.get('profit_margin_pct', 0):.1f}%):").font = Font(bold=True, color="166534")
        c_p = ws.cell(row=sr + 3, column=10, value=float(project.get("expected_profit", 0)))
        c_p.number_format = VND_FORMAT
        c_p.fill = PROFIT_FILL
    else:
        ws.cell(row=sr, column=6, value="Tổng Thiết bị & Vật tư:").font = Font(bold=True)
        ws.cell(row=sr, column=7, value=float(project.get("material_sell_total", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 1, column=6, value="Chi phí Thiết kế & Thi công:").font = Font(bold=True)
        ws.cell(row=sr + 1, column=7, value=float(project.get("design_sell_total", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 2, column=6, value="Chiết khấu:").font = Font(bold=True)
        ws.cell(row=sr + 2, column=7, value=float(project.get("discount_amount", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 3, column=6, value="TỔNG GIÁ TRỊ DỰ ÁN:").font = Font(bold=True, color="1E3A8A")
        ws.cell(row=sr + 3, column=7, value=float(project.get("total_quote_price", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 4, column=6, value="Đã đặt cọc:")
        ws.cell(row=sr + 4, column=7, value=float(project.get("deposit_received", 0))).number_format = VND_FORMAT
        ws.cell(row=sr + 5, column=6, value="CÒN PHẢI THANH TOÁN:").font = Font(bold=True, color="B91C1C")
        ws.cell(row=sr + 5, column=7, value=remain).number_format = VND_FORMAT

        if bank and bank.get("account_number"):
            note = f"TLM {code}"
            ws.cell(row=sr, column=1, value=f"Chuyển khoản: {bank.get('bank_code')} - {bank.get('account_number')} ({bank.get('account_holder')})").font = Font(bold=True)
            _embed_qr_into_sheet(ws, f"B{sr + 1}", bank, remain, note)

    _auto_fit_columns(ws)
    wb.save(str(target))
    return target


def export_products_excel(products: List[Dict[str, Any]], output_path: Optional[Path] = None) -> Path:
    """Xuất toàn bộ Danh mục Sản phẩm & Giá đầu vào/Giá bán ra Excel."""
    target = output_path or _default_export_file(f"DanhSachSanPham_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "SanPham"

    headers = ["Mã SKU", "Mã vạch", "Tên sản phẩm", "Danh mục", "Thương hiệu", "ĐVT", "Kiểu quản lý", "Giá đầu vào", "Giá bán lẻ", "Giá bán thợ", "Phí thiết kế gợi ý", "Tồn kho", "Bảo hành (Tháng)", "Thông số kỹ thuật"]
    for idx, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=idx, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER_FILL

    for r_idx, p in enumerate(products, 2):
        ws.cell(row=r_idx, column=1, value=p.get("sku", ""))
        ws.cell(row=r_idx, column=2, value=p.get("barcode", ""))
        ws.cell(row=r_idx, column=3, value=p.get("name", ""))
        ws.cell(row=r_idx, column=4, value=p.get("category_name", ""))
        ws.cell(row=r_idx, column=5, value=p.get("brand", ""))
        ws.cell(row=r_idx, column=6, value=p.get("unit", "Chiếc"))
        ws.cell(row=r_idx, column=7, value=p.get("tracking_type", "QUANTITY"))
        ws.cell(row=r_idx, column=8, value=float(p.get("cost_price", 0))).number_format = VND_FORMAT
        ws.cell(row=r_idx, column=9, value=float(p.get("retail_price", 0))).number_format = VND_FORMAT
        ws.cell(row=r_idx, column=10, value=float(p.get("wholesale_price", 0))).number_format = VND_FORMAT
        ws.cell(row=r_idx, column=11, value=float(p.get("default_design_fee", 0))).number_format = VND_FORMAT
        ws.cell(row=r_idx, column=12, value=float(p.get("stock_qty", 0)))
        ws.cell(row=r_idx, column=13, value=int(p.get("warranty_months", 6)))
        ws.cell(row=r_idx, column=14, value=p.get("specifications", ""))

    _auto_fit_columns(ws)
    wb.save(str(target))
    return target


def _cell_number(value: Any, row_no: int, default: float = 0.0) -> float:
    """Đọc ô số, chấp nhận cả dạng chữ '1.200.000 ₫'. Ô trống dùng mặc định, số 0 giữ nguyên."""
    if value is None or str(value).strip() == "":
        return default
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).replace("₫", "").replace("đ", "").replace(" ", "").replace(".", "").replace(",", "")
        if not text.lstrip("-").isdigit():
            raise ValueError(f"Dòng {row_no}: giá trị '{value}' không phải là số hợp lệ.")
        number = float(text)
    if number < 0:
        raise ValueError(f"Dòng {row_no}: không được nhập số âm ({value}).")
    return number


def import_products_excel(file_path: Path) -> List[Dict[str, Any]]:
    """Đọc danh sách sản phẩm từ file Excel mẫu để thêm/cập nhật nhanh hàng loạt."""
    wb = openpyxl.load_workbook(str(file_path), data_only=True)
    ws = wb.active
    rows: List[Dict[str, Any]] = []
    for row_no, raw in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
        row = tuple(raw) + (None,) * max(0, 14 - len(raw))
        if not (row[2] or row[0]):
            continue

        def text(i: int) -> str:
            return str(row[i] if row[i] is not None else "").strip()

        rows.append(
            {
                "sku": text(0),
                "barcode": text(1),
                "name": text(2),
                "category_name": text(3),
                "brand": text(4),
                "unit": text(5) or "Chiếc",
                "tracking_type": (text(6) or "QUANTITY").upper(),
                "cost_price": _cell_number(row[7], row_no),
                "retail_price": _cell_number(row[8], row_no),
                "wholesale_price": _cell_number(row[9], row_no),
                "default_design_fee": _cell_number(row[10], row_no),
                "stock_qty": _cell_number(row[11], row_no),
                "warranty_months": int(_cell_number(row[12], row_no, 6)),
                "specifications": text(13),
            }
        )
    return rows


def export_business_report_excel(
    summary: Dict[str, Any],
    sales_rows: List[Dict[str, Any]],
    cashbook_rows: List[Dict[str, Any]],
    shop: Dict[str, Any],
    date_from: str,
    date_to: str,
    output_path: Optional[Path] = None,
) -> Path:
    """Xuất Báo cáo Kết quả Kinh doanh & Sổ Doanh thu Hộ kinh doanh nhiều Sheet."""
    target = output_path or _default_export_file(f"BaoCaoKinhDoanh_{date_from}_{date_to}.xlsx")
    wb = openpyxl.Workbook()

    ws1 = wb.active
    ws1.title = "TongHopLaiLo"
    ws1["A1"] = f"BÁO CÁO KẾT QUẢ KINH DOANH - {(shop.get('shop_name') or 'Thành Lương Mobile').upper()}"
    ws1["A1"].font = Font(size=14, bold=True, color="1E3A8A")
    ws1["A2"] = f"Kỳ báo cáo: Từ {date_from} đến {date_to} | SĐT: {_shop_phone_text(shop)}"

    kpi_items = [
        ("1. Tổng doanh thu bán hàng hoá", summary.get("goods_revenue", 0)),
        ("2. Tổng doanh thu Tiền thiết kế & Dịch vụ kỹ thuật", summary.get("design_service_revenue", 0)),
        ("3. Chiết khấu / Giảm giá hoá đơn", -abs(summary.get("total_discount", 0))),
        ("4. TỔNG DOANH THU THUẦN", summary.get("net_revenue", 0)),
        ("5. Tổng Giá vốn đầu vào hàng đã xuất", summary.get("cogs", 0)),
        ("6. LỢI NHUẬN GỘP (4 - 5)", summary.get("gross_profit", 0)),
        ("7. Thu nhập khác ngoài bán hàng", summary.get("other_income", 0)),
        ("8. Chi phí vận hành cửa hàng (Mặt bằng, Điện, Ship...)", summary.get("operating_expense", 0)),
        ("9. LỢI NHUẬN RÒNG THỰC TẾ (6 + 7 - 8)", summary.get("net_profit", 0)),
    ]
    for idx, (lbl, val) in enumerate(kpi_items, 4):
        c1 = ws1.cell(row=idx, column=1, value=lbl)
        c2 = ws1.cell(row=idx, column=2, value=float(val))
        c2.number_format = VND_FORMAT
        if idx in (7, 9, 12):
            c1.font = Font(bold=True, color="1E3A8A" if idx != 12 else "166534")
            c2.font = Font(bold=True, color="1E3A8A" if idx != 12 else "166534")
            c1.fill = PROFIT_FILL if idx == 12 else SUBHEADER_FILL
            c2.fill = PROFIT_FILL if idx == 12 else SUBHEADER_FILL
        c1.border = CELL_BORDER
        c2.border = CELL_BORDER
    _auto_fit_columns(ws1)

    ws2 = wb.create_sheet("SoDoanhThuHoaDon")
    h2 = ["Mã HĐ", "Ngày", "Khách hàng", "SĐT", "Tiền hàng", "Tiền Thiết kế/DV", "Tổng thanh toán", "Giá vốn đầu vào", "Lãi gộp", "Còn nợ"]
    for i, h in enumerate(h2, 1):
        c = ws2.cell(row=1, column=i, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
    for r_i, s in enumerate(sales_rows, 2):
        ws2.cell(row=r_i, column=1, value=s.get("invoice_code"))
        ws2.cell(row=r_i, column=2, value=s.get("invoice_date"))
        ws2.cell(row=r_i, column=3, value=s.get("customer_name"))
        ws2.cell(row=r_i, column=4, value=s.get("customer_phone"))
        ws2.cell(row=r_i, column=5, value=float(s.get("goods_subtotal", 0))).number_format = VND_FORMAT
        ws2.cell(row=r_i, column=6, value=float(s.get("design_service_total", 0))).number_format = VND_FORMAT
        ws2.cell(row=r_i, column=7, value=float(s.get("final_total", 0))).number_format = VND_FORMAT
        ws2.cell(row=r_i, column=8, value=float(s.get("total_cost_amount", 0))).number_format = VND_FORMAT
        ws2.cell(row=r_i, column=9, value=float(s.get("gross_profit", 0))).number_format = VND_FORMAT
        ws2.cell(row=r_i, column=10, value=float(s.get("debt_amount", 0))).number_format = VND_FORMAT
    _auto_fit_columns(ws2)

    ws3 = wb.create_sheet("SoQuyThuChi")
    h3 = ["Mã GD", "Ngày", "Loại", "Hạng mục", "Kênh", "Số tiền", "Đối tác", "Diễn giải"]
    for i, h in enumerate(h3, 1):
        c = ws3.cell(row=1, column=i, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
    for r_i, tx in enumerate(cashbook_rows, 2):
        ws3.cell(row=r_i, column=1, value=tx.get("tx_code"))
        ws3.cell(row=r_i, column=2, value=tx.get("tx_date"))
        ws3.cell(row=r_i, column=3, value="THU" if tx.get("tx_type") == "INCOME" else "CHI")
        ws3.cell(row=r_i, column=4, value=tx.get("category"))
        ws3.cell(row=r_i, column=5, value=tx.get("channel"))
        ws3.cell(row=r_i, column=6, value=float(tx.get("amount", 0))).number_format = VND_FORMAT
        ws3.cell(row=r_i, column=7, value=tx.get("counterparty_name"))
        ws3.cell(row=r_i, column=8, value=tx.get("description"))
    _auto_fit_columns(ws3)

    wb.save(str(target))
    return target


_MONEY_TEXT = re.compile(r"^-?\d{1,3}(\.\d{3})*\s*₫$")
_COUNT_TEXT = re.compile(r"^(0|[1-9]\d{0,5})$")


def _typed_cell(cell: Any, value: Any) -> None:
    """Ghi số tiền/số lượng thành số thật; mã, SĐT, IMEI giữ nguyên dạng chữ."""
    if isinstance(value, (int, float)):
        cell.value = value
        return
    text = str(value or "").strip()
    if _MONEY_TEXT.match(text):
        cell.value = int(re.sub(r"[^\d-]", "", text))
        cell.number_format = VND_FORMAT
    elif _COUNT_TEXT.match(text):
        cell.value = int(text)
    else:
        cell.value = text
        cell.data_type = "s"  # không để nội dung bắt đầu bằng "=" thành công thức


def export_table_excel(
    title: str,
    sheets: List[Tuple[str, List[str], List[List[Any]]]],
    shop_name: str,
    note: str = "",
    output_path: Optional[Path] = None,
) -> Path:
    """Xuất một hoặc nhiều bảng danh sách ra Excel. sheets = [(tên sheet, tiêu đề cột, dòng)]."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sheet_name, headers, rows in sheets:
        ws = wb.create_sheet(sheet_name[:31])
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=4, column=col, value=header)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = HEADER_FILL
            cell.border = CELL_BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row_no, row in enumerate(rows, start=5):
            for col, value in enumerate(row, start=1):
                cell = ws.cell(row=row_no, column=col)
                _typed_cell(cell, value)
                cell.border = CELL_BORDER
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        _auto_fit_columns(ws)
        # Tiêu đề ghi sau khi canh cột để không làm cột đầu bị kéo rộng
        ws["A1"] = f"{shop_name.upper()} - {title.upper()}"
        ws["A1"].font = Font(bold=True, size=14, color="1E3A8A")
        ws["A2"] = f"Xuất lúc {datetime.now():%d/%m/%Y %H:%M} | {len(rows)} dòng" + (f" | {note}" if note else "")
        ws.freeze_panes = "A5"
        if headers:
            ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{4 + len(rows)}"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "4:4"

    if output_path is None:
        ascii_title = unicodedata.normalize("NFD", title.replace("đ", "d").replace("Đ", "D"))
        slug = re.sub(r"[^A-Za-z0-9]+", "_", ascii_title.encode("ascii", "ignore").decode()).strip("_")
        output_path = _default_export_file(f"{slug}_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
    wb.save(output_path)
    return output_path

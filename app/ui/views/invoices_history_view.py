"""Màn hình Lịch sử Hoá đơn Xuất — Xem & In lại Hoá đơn Khổ Nhỏ Dài, Copy gửi Zalo, Xuất Excel & Hoàn kho."""

from __future__ import annotations

from typing import Optional

from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.sales_service import (
    cancel_sales_invoice,
    get_sales_invoice_detail,
    list_sales_invoices,
)
from app.services.settings_service import get_shop_settings
from app.ui.theme import ask_confirm, open_path_in_os, show_error, show_info
from app.utils.excel_engine import export_sales_invoice_excel
from app.utils.printer_engine import open_tall_receipt_preview, render_receipt_qimage
from app.utils.vn_money import format_vnd


class InvoicesHistoryView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.hide_cost = False
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)

        top = QHBoxLayout()
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 Tìm Mã Hoá đơn, Tên khách, SĐT hoặc số IMEI...")
        self.inp_search.textChanged.connect(self.refresh_data)

        self.cmb_paper = QComboBox()
        self.cmb_paper.addItem("Khổ K80 (80mm nhỏ dài)", "K80")
        self.cmb_paper.addItem("Khổ K58 (58mm nhỏ)", "K58")

        btn_print = QPushButton("🖨️ Xem & In Hoá Đơn (Khổ Nhỏ Dài)")
        btn_print.setProperty("variant", "primary")
        btn_print.clicked.connect(self._print_selected)

        btn_copy = QPushButton("📋 Copy Ảnh Bill (Dán Zalo)")
        btn_copy.setProperty("variant", "success")
        btn_copy.clicked.connect(self._copy_selected_image)

        btn_excel = QPushButton("📊 Xuất Excel + QR")
        btn_excel.clicked.connect(self._excel_selected)

        btn_cancel = QPushButton("Huỷ Đơn & Hoàn Kho")
        btn_cancel.setProperty("variant", "danger")
        btn_cancel.clicked.connect(self._cancel_selected)

        top.addWidget(self.inp_search, 2)
        top.addWidget(self.cmb_paper)
        top.addWidget(btn_print)
        top.addWidget(btn_copy)
        top.addWidget(btn_excel)
        top.addWidget(btn_cancel)
        root.addLayout(top)

        self.tbl_invoices = QTableWidget(0, 9)
        self.tbl_invoices.setHorizontalHeaderLabels(
            ["ID", "Mã Hoá đơn", "Ngày giờ", "Khách hàng", "SĐT", "Tiền SP", "Phụ phí/TK", "Tổng Thanh Toán", "Trạng thái"]
        )
        self.tbl_invoices.setColumnHidden(0, True)
        self.tbl_invoices.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tbl_invoices.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_invoices.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_invoices.itemSelectionChanged.connect(self._load_items_detail)
        self.tbl_invoices.doubleClicked.connect(self._print_selected)
        root.addWidget(self.tbl_invoices, 2)

        lbl_d = QLabel("Chi tiết sản phẩm trong hoá đơn đang chọn (Click đúp vào hoá đơn để mở Bill nhỏ dài):")
        lbl_d.setStyleSheet("font-weight:bold; color:#1e3a8a;")
        root.addWidget(lbl_d)

        self.tbl_detail = QTableWidget(0, 6)
        self.tbl_detail.setHorizontalHeaderLabels(["Sản phẩm / Thiết bị", "IMEI / Serial", "SL", "Đơn giá", "Thành tiền", "Hạn Bảo hành"])
        self.tbl_detail.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_detail.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.tbl_detail, 1)

    def set_cost_hidden(self, hidden: bool) -> None:
        self.hide_cost = hidden

    def refresh_data(self) -> None:
        rows = list_sales_invoices(search=self.inp_search.text())
        self.tbl_invoices.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.tbl_invoices.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.tbl_invoices.setItem(i, 1, QTableWidgetItem(r["invoice_code"]))
            self.tbl_invoices.setItem(i, 2, QTableWidgetItem(r["invoice_date"]))
            self.tbl_invoices.setItem(i, 3, QTableWidgetItem(r["customer_name"]))
            self.tbl_invoices.setItem(i, 4, QTableWidgetItem(r["customer_phone"]))
            self.tbl_invoices.setItem(i, 5, QTableWidgetItem(format_vnd(r["goods_subtotal"])))
            self.tbl_invoices.setItem(i, 6, QTableWidgetItem(format_vnd(r["design_service_total"])))
            self.tbl_invoices.setItem(i, 7, QTableWidgetItem(format_vnd(r["final_total"])))

            if r["status"] == "CANCELLED":
                st = QTableWidgetItem("ĐÃ HUỶ")
                st.setForeground(QColor("#dc2626"))
            elif float(r["debt_amount"]) > 0:
                st = QTableWidgetItem(f"Còn nợ: {format_vnd(r['debt_amount'])}")
                st.setForeground(QColor("#d97706"))
            else:
                st = QTableWidgetItem("Đã thanh toán")
                st.setForeground(QColor("#16a34a"))
            self.tbl_invoices.setItem(i, 8, st)

        self.tbl_detail.setRowCount(0)

    def _selected_id(self) -> Optional[int]:
        row = self.tbl_invoices.currentRow()
        if row < 0:
            return None
        it = self.tbl_invoices.item(row, 0)
        return int(it.text()) if it else None

    def _load_items_detail(self) -> None:
        sid = self._selected_id()
        if not sid:
            return
        inv = get_sales_invoice_detail(sid)
        items = inv["items"]
        self.tbl_detail.setRowCount(len(items))
        for i, it in enumerate(items):
            self.tbl_detail.setItem(i, 0, QTableWidgetItem(it["item_name"]))
            self.tbl_detail.setItem(i, 1, QTableWidgetItem(it["imei_display"]))
            self.tbl_detail.setItem(i, 2, QTableWidgetItem(f"{it['quantity']:g} {it['unit']}"))
            self.tbl_detail.setItem(i, 3, QTableWidgetItem(format_vnd(it["unit_price"])))
            self.tbl_detail.setItem(i, 4, QTableWidgetItem(format_vnd(it["line_total"])))
            self.tbl_detail.setItem(i, 5, QTableWidgetItem(it["warranty_expire_date"] or "—"))

    def _print_selected(self) -> None:
        sid = self._selected_id()
        if not sid:
            show_info(self, "Chọn hoá đơn", "Hãy chọn 1 hoá đơn trong danh sách.")
            return
        inv = get_sales_invoice_detail(sid)
        shop = get_shop_settings()
        ps = self.cmb_paper.currentData() or "K80"
        open_tall_receipt_preview(self, inv, inv["items"], shop, inv.get("bank_account"), paper_size=ps)

    def _copy_selected_image(self) -> None:
        sid = self._selected_id()
        if not sid:
            show_info(self, "Chọn hoá đơn", "Hãy chọn 1 hoá đơn để copy ảnh.")
            return
        inv = get_sales_invoice_detail(sid)
        shop = get_shop_settings()
        ps = self.cmb_paper.currentData() or "K80"
        img = render_receipt_qimage(inv, inv["items"], shop, inv.get("bank_account"), paper_size=ps, scale=2.2)
        QGuiApplication.clipboard().setImage(img)
        show_info(self, "Đã copy ảnh Bill", f"Đã copy ảnh Hoá đơn {inv['invoice_code']} vào Clipboard! Mở Zalo bấm Ctrl+V / Cmd+V gửi khách ngay.")

    def _excel_selected(self) -> None:
        sid = self._selected_id()
        if not sid:
            show_info(self, "Chọn hoá đơn", "Hãy chọn 1 hoá đơn trong danh sách.")
            return
        inv = get_sales_invoice_detail(sid)
        shop = get_shop_settings()
        out = export_sales_invoice_excel(inv, inv["items"], shop, inv.get("bank_account"))
        show_info(self, "Đã xuất Excel", f"Đã xuất file Excel kèm ảnh mã QR tại:\n{out}")
        open_path_in_os(out.parent)

    def _cancel_selected(self) -> None:
        sid = self._selected_id()
        if not sid:
            return
        if ask_confirm(self, "Xác nhận Huỷ & Hoàn kho", "Huỷ hoá đơn này sẽ hoàn trả hàng/IMEI về kho. Bạn chắc chắn tiếp tục?"):
            try:
                cancel_sales_invoice(sid)
                self.refresh_data()
                show_info(self, "Đã hoàn kho", "Đã huỷ hoá đơn và hoàn trả sản phẩm về kho.")
            except Exception as exc:
                show_error(self, "Lỗi", str(exc))

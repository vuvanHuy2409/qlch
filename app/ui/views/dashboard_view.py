"""Màn hình Bàn làm việc Tổng quan (Dashboard) - Thành Lương Mobile."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.finance_service import get_dashboard_overview
from app.ui.theme import KpiCard
from app.ui.widgets.export_button import ExportButton
from app.utils.constants import PROJECT_STATUS_LABELS, REPAIR_STATUS_LABELS
from app.utils.vn_money import format_vnd


class SevenDayBarChart(QFrame):
    """Biểu đồ cột trực quan so sánh Doanh thu - Giá vốn - Lợi nhuận 7 ngày gần nhất."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(210)
        self.series: List[Dict[str, Any]] = []
        self.hide_cost: bool = False

    def set_data(self, series: List[Dict[str, Any]], hide_cost: bool = False) -> None:
        self.series = series
        self.hide_cost = hide_cost
        self.update()

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        painter.setPen(QColor("#0f172a"))
        title_font = QFont("Arial", 11, QFont.Weight.Bold)
        painter.setFont(title_font)
        legend = "Biểu đồ 7 ngày: Doanh thu (Xanh dương)" + ("" if self.hide_cost else " | Giá vốn (Cam) | Lãi gộp (Xanh lá)")
        painter.drawText(14, 24, legend)

        if not self.series:
            return

        left_pad, right_pad, top_pad, bottom_pad = 20, 20, 40, 32
        plot_w = max(100, w - left_pad - right_pad)
        plot_h = max(80, h - top_pad - bottom_pad)

        max_val = max(
            [max(float(d.get("revenue", 0)), float(d.get("cost", 0)), 1.0) for d in self.series]
        )

        # Đường trục ngang cơ sở
        painter.setPen(QPen(QColor("#cbd5e1"), 1))
        base_y = top_pad + plot_h
        painter.drawLine(left_pad, base_y, left_pad + plot_w, base_y)

        group_w = plot_w / len(self.series)
        bar_w = max(8.0, min(20.0, group_w / 4.2))
        small_font = QFont("Arial", 9)
        painter.setFont(small_font)

        for idx, item in enumerate(self.series):
            cx = left_pad + idx * group_w + group_w / 2.0
            rev = float(item.get("revenue", 0))
            cost = float(item.get("cost", 0))
            prof = max(0.0, float(item.get("profit", 0)))

            rev_h = (rev / max_val) * (plot_h - 14)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#2563eb"))
            rx = cx - (bar_w * 1.6 if not self.hide_cost else bar_w * 0.5)
            painter.drawRoundedRect(QRectF(rx, base_y - rev_h, bar_w, rev_h), 3, 3)

            if not self.hide_cost:
                cost_h = (cost / max_val) * (plot_h - 14)
                prof_h = (prof / max_val) * (plot_h - 14)
                painter.setBrush(QColor("#f59e0b"))
                painter.drawRoundedRect(QRectF(cx - bar_w * 0.45, base_y - cost_h, bar_w, cost_h), 3, 3)
                painter.setBrush(QColor("#16a34a"))
                painter.drawRoundedRect(QRectF(cx + bar_w * 0.7, base_y - prof_h, bar_w, prof_h), 3, 3)

            painter.setPen(QColor("#334155"))
            painter.drawText(QRectF(cx - 28, base_y + 6, 56, 20), Qt.AlignmentFlag.AlignCenter, str(item.get("date", "")))


class DashboardView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.hide_cost = False
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        top_row = QHBoxLayout()
        lbl = QLabel("TỔNG QUAN")
        lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #1e3a8a;")
        btn_refresh = QPushButton("Làm mới")
        btn_refresh.setProperty("variant", "primary")
        btn_refresh.clicked.connect(self.refresh_data)
        top_row.addWidget(lbl)
        top_row.addStretch()
        top_row.addWidget(btn_refresh)
        root.addLayout(top_row)

        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)
        self.card_today_rev = KpiCard("Doanh thu Hôm nay", "#2563eb")
        self.card_month_rev = KpiCard("Doanh thu Tháng này", "#1d4ed8")
        self.card_month_profit = KpiCard("Lợi nhuận Ròng Tháng", "#16a34a")
        self.card_cash = KpiCard("Quỹ Tiền mặt tại Quầy", "#0f766e")
        self.card_bank = KpiCard("Tổng số dư Ngân hàng", "#7c3aed")
        self.card_inv = KpiCard("Giá trị Vốn Tồn kho", "#d97706")

        cards = [
            self.card_today_rev,
            self.card_month_rev,
            self.card_month_profit,
            self.card_cash,
            self.card_bank,
            self.card_inv,
        ]
        for idx, c in enumerate(cards):
            kpi_grid.addWidget(c, idx // 3, idx % 3)
        root.addLayout(kpi_grid)

        self.chart = SevenDayBarChart()
        root.addWidget(self.chart)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(10)

        # Cảnh báo sắp hết hàng
        grp_stock = QGroupBox("Sắp hết hàng")
        lay_s = QVBoxLayout(grp_stock)
        self.tbl_low_stock = QTableWidget(0, 4)
        self.tbl_low_stock.setHorizontalHeaderLabels(["Mã SKU", "Sản phẩm / Linh kiện", "Tồn", "Tối thiểu"])
        self.tbl_low_stock.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_low_stock.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay_s.addWidget(self.tbl_low_stock)
        lay_s.addWidget(ExportButton(self.tbl_low_stock, "Hàng sắp hết"))

        # Dự án đang triển khai
        grp_proj = QGroupBox("Dự án")
        lay_p = QVBoxLayout(grp_proj)
        self.tbl_projects = QTableWidget(0, 4)
        self.tbl_projects.setHorizontalHeaderLabels(["Mã DA", "Tên dự án", "Báo giá", "Trạng thái"])
        self.tbl_projects.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_projects.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay_p.addWidget(self.tbl_projects)

        # Máy sửa chữa chờ giao
        grp_rep = QGroupBox("Sửa chữa")
        lay_r = QVBoxLayout(grp_rep)
        self.tbl_repairs = QTableWidget(0, 4)
        self.tbl_repairs.setHorizontalHeaderLabels(["Mã Phiếu", "Khách - Máy", "Hẹn trả", "Trạng thái"])
        self.tbl_repairs.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_repairs.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay_r.addWidget(self.tbl_repairs)

        bottom_row.addWidget(grp_stock, 1)
        bottom_row.addWidget(grp_proj, 1)
        bottom_row.addWidget(grp_rep, 1)
        root.addLayout(bottom_row, 1)

    def set_cost_hidden(self, hidden: bool) -> None:
        self.hide_cost = hidden
        self.refresh_data()

    def refresh_data(self) -> None:
        data = get_dashboard_overview()
        td = data["today"]
        mo = data["month"]
        funds = data["funds"]

        self.card_today_rev.set_values(
            format_vnd(td["net_revenue"]),
            f"{td['invoice_count']} hoá đơn | Thiết kế/DV: {format_vnd(td['design_service_revenue'])}",
        )
        self.card_month_rev.set_values(
            format_vnd(mo["net_revenue"]),
            f"Công nợ phải thu khách: {format_vnd(mo['customer_receivable'])}",
        )

        if self.hide_cost:
            self.card_month_profit.set_values("•••••••• ₫", "Đang bật chế độ ẩn giá vốn & lợi nhuận")
            self.card_inv.set_values("•••••••• ₫", "Đang ẩn giá vốn tồn kho")
        else:
            self.card_month_profit.set_values(
                format_vnd(mo["net_profit"]),
                f"Lãi gộp: {format_vnd(mo['gross_profit'])} | Chi VH: {format_vnd(mo['operating_expense'])}",
            )
            self.card_inv.set_values(
                format_vnd(mo["inventory_value"]),
                f"Công nợ phải trả NCC: {format_vnd(mo['supplier_payable'])}",
            )

        self.card_cash.set_values(format_vnd(funds["cash_balance"]), "Tiền mặt thực tế trong két")
        self.card_bank.set_values(
            format_vnd(funds["bank_total_balance"]),
            f"{len(funds['banks'])} tài khoản ngân hàng hoạt động",
        )

        self.chart.set_data(data["daily_series"], hide_cost=self.hide_cost)

        # Bảng tồn kho thấp
        low = data["low_stock"]
        self.tbl_low_stock.setRowCount(len(low))
        for i, r in enumerate(low):
            self.tbl_low_stock.setItem(i, 0, QTableWidgetItem(str(r["sku"])))
            self.tbl_low_stock.setItem(i, 1, QTableWidgetItem(str(r["name"])))
            qty_it = QTableWidgetItem(f"{r['stock_qty']:g} {r['unit']}")
            qty_it.setForeground(QColor("#dc2626"))
            self.tbl_low_stock.setItem(i, 2, qty_it)
            self.tbl_low_stock.setItem(i, 3, QTableWidgetItem(f"{r['min_stock_qty']:g}"))

        # Bảng dự án
        projs = data["active_projects"]
        self.tbl_projects.setRowCount(len(projs))
        for i, p in enumerate(projs):
            self.tbl_projects.setItem(i, 0, QTableWidgetItem(str(p["project_code"])))
            self.tbl_projects.setItem(i, 1, QTableWidgetItem(f"{p['project_name']} ({p['customer_name']})"))
            self.tbl_projects.setItem(i, 2, QTableWidgetItem(format_vnd(p["total_quote_price"])))
            self.tbl_projects.setItem(i, 3, QTableWidgetItem(PROJECT_STATUS_LABELS.get(p["status"], p["status"])))

        # Bảng sửa chữa
        reps = data["pending_repairs"]
        self.tbl_repairs.setRowCount(len(reps))
        for i, rp in enumerate(reps):
            self.tbl_repairs.setItem(i, 0, QTableWidgetItem(str(rp["ticket_code"])))
            self.tbl_repairs.setItem(i, 1, QTableWidgetItem(f"{rp['customer_name']} - {rp['device_model']}"))
            self.tbl_repairs.setItem(i, 2, QTableWidgetItem(str(rp["promised_date"] or "—")))
            self.tbl_repairs.setItem(i, 3, QTableWidgetItem(REPAIR_STATUS_LABELS.get(rp["status"], rp["status"])))

"""Cửa sổ chính Desktop PySide6 - Hệ thống Quản lý Thành Lương Mobile (Tập trung Bán hàng & Xuất Hoá đơn nhỏ dài)."""

from __future__ import annotations

from typing import Any, Dict, List

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from app.config import PathManager
from app.services.settings_service import get_shop_settings, run_auto_backup_if_enabled
from app.ui.theme import APP_QSS
from app.ui.views.dashboard_view import DashboardView
from app.ui.views.invoices_history_view import InvoicesHistoryView
from app.ui.views.partners_finance_view import PartnersFinanceView
from app.ui.views.pos_sales_view import PosSalesView
from app.ui.views.products_view import ProductsView
from app.ui.views.projects_view import ProjectsView
from app.ui.views.purchase_view import PurchaseView
from app.ui.views.repairs_warranty_view import RepairsWarrantyView
from app.ui.views.reports_settings_view import ReportsSettingsView


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.hide_cost_mode = False
        self.nav_buttons: List[QPushButton] = []
        self.setStyleSheet(APP_QSS)
        self.resize(1420, 860)

        self._build_layout()
        self.refresh_branding_and_status()
        # Mở thẳng vào Màn hình Bán hàng & Xuất Hoá đơn (Trang 0)
        self.switch_page(0)

    def _build_layout(self) -> None:
        central = QWidget()
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)
        root_v = QVBoxLayout(central)
        root_v.setContentsMargins(0, 0, 0, 0)
        root_v.setSpacing(0)

        # ==================== THANH TIÊU ĐỀ TRÊN CÙNG (TOPBAR) ====================
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(54)
        tb_lay = QHBoxLayout(topbar)
        tb_lay.setContentsMargins(16, 6, 16, 6)

        self.lbl_brand = QLabel("THÀNH LƯƠNG MOBILE")
        self.lbl_brand.setStyleSheet("color:#ffffff; font-size:18px; font-weight:800; letter-spacing:0.5px;")

        self.lbl_hotline = QLabel("")
        self.lbl_hotline.setStyleSheet("color:#93c5fd; font-size:12px; font-weight:600; margin-left:10px;")

        self.inp_global_lookup = QLineEdit()
        self.inp_global_lookup.setPlaceholderText("🔍 Tra nhanh Bảo hành theo IMEI / SĐT khách (Enter)...")
        self.inp_global_lookup.setMaximumWidth(330)
        self.inp_global_lookup.returnPressed.connect(self._on_global_lookup)

        self.btn_toggle_cost = QPushButton("👁️ Hiện Giá Vốn (F9)")
        self.btn_toggle_cost.setProperty("variant", "warning")
        self.btn_toggle_cost.clicked.connect(self.toggle_cost_visibility)

        btn_quick_settings = QPushButton("⚙️ Cài đặt SĐT & Thư mục")
        btn_quick_settings.clicked.connect(lambda: self.switch_page(8))

        tb_lay.addWidget(self.lbl_brand)
        tb_lay.addWidget(self.lbl_hotline)
        tb_lay.addStretch()
        tb_lay.addWidget(self.inp_global_lookup)
        tb_lay.addWidget(self.btn_toggle_cost)
        tb_lay.addWidget(btn_quick_settings)
        root_v.addWidget(topbar)

        act_f9 = QAction("Toggle Cost", self)
        act_f9.setShortcut(QKeySequence(Qt.Key.Key_F9))
        act_f9.triggered.connect(self.toggle_cost_visibility)
        self.addAction(act_f9)

        # ==================== SIDEBAR TRÁI + STACKED VIEWS ====================
        body_h = QHBoxLayout()
        body_h.setContentsMargins(0, 0, 0, 0)
        body_h.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("SideBar")
        sidebar.setFixedWidth(220)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(8, 12, 8, 12)
        sb_lay.setSpacing(5)

        self.stack = QStackedWidget()
        self.view_pos = PosSalesView()
        self.view_invoices = InvoicesHistoryView()
        self.view_projects = ProjectsView(on_push_to_pos=self._handle_push_from_builder_to_pos)
        self.view_products = ProductsView()
        self.view_purchase = PurchaseView()
        self.view_repairs = RepairsWarrantyView()
        self.view_finance = PartnersFinanceView()
        self.view_dashboard = DashboardView()
        self.view_settings = ReportsSettingsView(on_settings_saved=self._on_any_settings_changed)

        pages: List[tuple[str, QWidget]] = [
            ("1. Bán hàng & Xuất HĐ", self.view_pos),
            ("2. Lịch sử Hoá đơn", self.view_invoices),
            ("3. Bảng Tính Giá & Báo Giá", self.view_projects),
            ("4. Sản phẩm & Kho IMEI", self.view_products),
            ("5. Nhập hàng & Thu cũ", self.view_purchase),
            ("6. Sửa chữa & Bảo hành", self.view_repairs),
            ("7. Ngân hàng QR & Quỹ", self.view_finance),
            ("8. Tổng quan Doanh số", self.view_dashboard),
            ("9. Báo cáo & Cài đặt", self.view_settings),
        ]

        for idx, (label, widget) in enumerate(pages):
            self.stack.addWidget(widget)
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, i=idx: self.switch_page(i))
            sb_lay.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_lay.addStretch()
        lbl_ver = QLabel("Hoá đơn Nhỏ Dài K80 • VietQR\nSQLite Local • Sẵn sàng .EXE")
        lbl_ver.setStyleSheet("color:#64748b; font-size:11px; padding:6px;")
        sb_lay.addWidget(lbl_ver)

        body_h.addWidget(sidebar)
        body_h.addWidget(self.stack, 1)
        root_v.addLayout(body_h, 1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

    def _handle_push_from_builder_to_pos(
        self,
        items: List[Dict[str, Any]],
        cust_name: str,
        cust_phone: str,
        design_fee: float,
        note: str,
    ) -> None:
        self.switch_page(0)
        self.view_pos.load_items_from_builder(items, cust_name, cust_phone, design_fee, note)

    def switch_page(self, index: int) -> None:
        if not (0 <= index < self.stack.count()):
            return
        self.stack.setCurrentIndex(index)
        for idx, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if idx == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        current_w: Any = self.stack.currentWidget()
        if hasattr(current_w, "refresh_data"):
            current_w.refresh_data()

    def toggle_cost_visibility(self) -> None:
        self.hide_cost_mode = not self.hide_cost_mode
        if self.hide_cost_mode:
            self.btn_toggle_cost.setText("🙈 Đang Ẩn Giá Vốn (F9)")
            self.btn_toggle_cost.setProperty("variant", "success")
        else:
            self.btn_toggle_cost.setText("👁️ Hiện Giá Vốn (F9)")
            self.btn_toggle_cost.setProperty("variant", "warning")
        self.btn_toggle_cost.style().unpolish(self.btn_toggle_cost)
        self.btn_toggle_cost.style().polish(self.btn_toggle_cost)

        for view in (self.view_dashboard, self.view_pos, self.view_projects, self.view_invoices, self.view_products):
            if hasattr(view, "set_cost_hidden"):
                view.set_cost_hidden(self.hide_cost_mode)

    def _on_global_lookup(self) -> None:
        q = self.inp_global_lookup.text().strip()
        if not q:
            return
        self.switch_page(5)
        self.view_repairs.set_warranty_search(q)

    def _on_any_settings_changed(self) -> None:
        self.refresh_branding_and_status()
        for idx in range(self.stack.count()):
            w: Any = self.stack.widget(idx)
            if hasattr(w, "refresh_data"):
                w.refresh_data()

    def refresh_branding_and_status(self) -> None:
        shop = get_shop_settings()
        shop_name = shop.get("shop_name") or "Thành Lương Mobile"
        phones = [p.strip() for p in [shop.get("phone_primary", ""), shop.get("phone_secondary", "")] if str(p or "").strip()]
        phone_str = " | ".join(phones) if phones else "Chưa thêm SĐT (Vào 9. Báo cáo & Cài đặt để thêm)"

        self.setWindowTitle(f"{shop_name} — Bán hàng Điện tử, Hoá đơn Nhỏ Dài & Bảng Tính Giá")
        self.lbl_brand.setText(shop_name.upper())
        self.lbl_hotline.setText(f"Hotline: {phone_str}")

        cfg = PathManager.load()
        self.status_bar.showMessage(
            f"CSDL SQLite: {cfg.db_file_path}   |   Xuất Excel/PDF: {cfg.export_path}   |   Khổ in chuẩn: Nhỏ dài K80 (80mm)"
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        run_auto_backup_if_enabled()
        super().closeEvent(event)

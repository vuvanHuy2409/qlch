"""Màn hình Quản lý Sản phẩm, Linh kiện, Dịch vụ và Kho IMEI/Serial."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.ui.dialogs.imei_dialog import ImeiDialog
from app.database.electronics_catalog import add_electronics_catalog
from app.services.product_service import (
    add_imei_direct,
    delete_category,
    delete_imei,
    adjust_stock_quantity,
    bulk_import_products,
    delete_product,
    get_product,
    list_categories,
    list_imeis,
    list_products,
    save_category,
    save_product,
)
from app.ui.theme import ask_confirm, make_money_spinbox, open_path_in_os, show_error, show_info
from app.ui.widgets.date_filter import DateFilter
from app.ui.widgets.export_button import ExportButton
from app.utils.constants import IMEI_STATUS_LABELS, TRACKING_TYPES
from app.utils.excel_engine import export_products_excel, import_products_excel
from app.utils.vn_money import format_vnd


class ProductEditorDialog(QDialog):
    def __init__(self, product: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.product = product or {}
        self.saved_id: Optional[int] = None
        self.setWindowTitle("Thêm / Cập nhật Sản phẩm & Linh kiện" if not product else f"Sửa Sản phẩm: {product.get('sku')}")
        self.setMinimumWidth(520)

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.inp_sku = QLineEdit(self.product.get("sku", ""))
        self.inp_sku.setPlaceholderText("Tự sinh nếu để trống")
        self.inp_barcode = QLineEdit(self.product.get("barcode", ""))
        self.inp_name = QLineEdit(self.product.get("name", ""))
        self.inp_name.setPlaceholderText("")

        self.cmb_cat = QComboBox()
        self.cmb_cat.addItem("-- Chọn danh mục --", None)
        for c in list_categories():
            self.cmb_cat.addItem(c["name"], c["id"])
            if self.product.get("category_id") == c["id"]:
                self.cmb_cat.setCurrentIndex(self.cmb_cat.count() - 1)

        self.inp_brand = QLineEdit(self.product.get("brand", ""))
        self.inp_unit = QLineEdit(self.product.get("unit", "Chiếc"))

        self.cmb_tracking = QComboBox()
        for k, label in TRACKING_TYPES.items():
            self.cmb_tracking.addItem(label, k)
            if self.product.get("tracking_type", "QUANTITY") == k:
                self.cmb_tracking.setCurrentIndex(self.cmb_tracking.count() - 1)

        self.spn_cost = make_money_spinbox()
        self.spn_cost.setValue(float(self.product.get("cost_price", 0) or 0))

        self.spn_retail = make_money_spinbox()
        self.spn_retail.setValue(float(self.product.get("retail_price", 0) or 0))

        self.spn_wholesale = make_money_spinbox()
        self.spn_wholesale.setValue(float(self.product.get("wholesale_price", 0) or 0))

        self.spn_design = make_money_spinbox()
        self.spn_design.setValue(float(self.product.get("default_design_fee", 0) or 0))

        self.spn_stock = QDoubleSpinBox()
        self.spn_stock.setRange(0, 1_000_000)
        self.spn_stock.setDecimals(0)
        self.spn_stock.setValue(float(self.product.get("stock_qty", 0) or 0))

        self.spn_min_stock = QDoubleSpinBox()
        self.spn_min_stock.setRange(0, 100_000)
        self.spn_min_stock.setDecimals(0)
        min_stock = self.product.get("min_stock_qty")
        self.spn_min_stock.setValue(float(2 if min_stock is None else min_stock))
        self.spn_min_stock.setToolTip("Đặt 0 nếu không muốn cảnh báo sắp hết hàng")

        self.spn_warranty = QSpinBox()
        self.spn_warranty.setRange(0, 120)
        self.spn_warranty.setSuffix(" tháng")
        warranty = self.product.get("warranty_months")
        self.spn_warranty.setValue(int(6 if warranty is None else warranty))

        self.inp_spec = QLineEdit(self.product.get("specifications", ""))
        self.inp_spec.setPlaceholderText("")

        self.cmb_tracking.currentIndexChanged.connect(self._on_tracking_changed)
        self._on_tracking_changed()

        form.addRow("Mã SKU:", self.inp_sku)
        form.addRow("Mã vạch (Barcode):", self.inp_barcode)
        form.addRow("Tên Sản phẩm / Dịch vụ (*):", self.inp_name)
        form.addRow("Danh mục:", self.cmb_cat)
        form.addRow("Thương hiệu:", self.inp_brand)
        form.addRow("Đơn vị tính:", self.inp_unit)
        form.addRow("Phương thức quản lý:", self.cmb_tracking)
        form.addRow("Giá đầu vào (Giá vốn):", self.spn_cost)
        form.addRow("Giá bán lẻ niêm yết:", self.spn_retail)
        form.addRow("Giá bán thợ / Bán sỉ:", self.spn_wholesale)
        form.addRow("Phí thiết kế / Lắp đặt gợi ý:", self.spn_design)
        form.addRow("Tồn kho hiện tại:", self.spn_stock)
        form.addRow("Định mức cảnh báo tồn tối thiểu:", self.spn_min_stock)
        form.addRow("Thời hạn bảo hành mặc định:", self.spn_warranty)
        form.addRow("Thông số kỹ thuật:", self.inp_spec)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Huỷ")
        btn_cancel.setAutoDefault(False)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Lưu Sản phẩm")
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self._save)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_save)
        lay.addLayout(btns)

    def _on_tracking_changed(self) -> None:
        tr = self.cmb_tracking.currentData()
        self.spn_stock.setEnabled(tr == "QUANTITY" and not self.product.get("id"))

    def _save(self) -> None:
        try:
            self.saved_id = save_product(
                {
                    "id": self.product.get("id"),
                    "sku": self.inp_sku.text(),
                    "barcode": self.inp_barcode.text(),
                    "name": self.inp_name.text(),
                    "category_id": self.cmb_cat.currentData(),
                    "brand": self.inp_brand.text(),
                    "unit": self.inp_unit.text(),
                    "tracking_type": self.cmb_tracking.currentData(),
                    "cost_price": self.spn_cost.value(),
                    "retail_price": self.spn_retail.value(),
                    "wholesale_price": self.spn_wholesale.value(),
                    "default_design_fee": self.spn_design.value(),
                    "stock_qty": self.spn_stock.value(),
                    "min_stock_qty": self.spn_min_stock.value(),
                    "warranty_months": self.spn_warranty.value(),
                    "specifications": self.inp_spec.text(),
                }
            )
            self.accept()
        except Exception as exc:
            show_error(self, "Không thể lưu sản phẩm", str(exc))


class ProductsView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.hide_cost = False
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)

        tabs = QTabWidget()
        tabs.addTab(self._build_products_tab(), "Sản phẩm")
        tabs.addTab(self._build_imei_tab(), "Kho IMEI")
        tabs.addTab(self._build_category_tab(), "Danh mục")
        root.addWidget(tabs)

    def _build_products_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        filter_row = QHBoxLayout()
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("Tìm tên, mã, IMEI")
        self.inp_search.textChanged.connect(self._load_products)

        self.cmb_filter_cat = QComboBox()
        self.cmb_filter_cat.currentIndexChanged.connect(self._load_products)

        self.cmb_filter_track = QComboBox()
        self.cmb_filter_track.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_filter_track.setMinimumContentsLength(10)
        self.cmb_filter_track.addItem("Tất cả loại quản lý", "")
        for k, v in TRACKING_TYPES.items():
            self.cmb_filter_track.addItem(v, k)
        self.cmb_filter_track.currentIndexChanged.connect(self._load_products)

        btn_add = QPushButton("Thêm")
        btn_add.setProperty("variant", "primary")
        btn_add.clicked.connect(self._add_product)

        btn_edit = QPushButton("Sửa")
        btn_edit.clicked.connect(self._edit_selected_product)

        btn_adjust = QPushButton("Kiểm kho")
        btn_adjust.clicked.connect(self._adjust_stock)

        btn_del = QPushButton("Xoá")
        btn_del.setProperty("variant", "danger")
        btn_del.clicked.connect(self._delete_selected_product)

        btn_imp = QPushButton("Nhập Excel")
        btn_imp.clicked.connect(self._import_excel)

        btn_exp = QPushButton("Xuất Excel")
        btn_exp.setProperty("variant", "success")
        btn_exp.clicked.connect(self._export_excel)

        filter_row.addWidget(self.inp_search, 2)
        filter_row.addWidget(self.cmb_filter_cat, 1)
        filter_row.addWidget(self.cmb_filter_track, 1)
        filter_row.addWidget(btn_add)
        filter_row.addWidget(btn_edit)
        filter_row.addWidget(btn_adjust)
        filter_row.addWidget(btn_imp)
        filter_row.addWidget(btn_exp)
        filter_row.addWidget(btn_del)
        lay.addLayout(filter_row)

        self.tbl_products = QTableWidget(0, 11)
        self.tbl_products.setHorizontalHeaderLabels(
            [
                "ID",
                "Mã SKU",
                "Tên Sản phẩm / Linh kiện",
                "Danh mục",
                "Kiểu QL",
                "ĐVT",
                "Tồn kho",
                "Giá Đầu vào",
                "Giá Bán lẻ",
                "Phí TK Gợi ý",
                "Bảo hành",
            ]
        )
        self.tbl_products.setColumnHidden(0, True)
        self.tbl_products.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_products.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_products.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for col, width in ((1, 150), (3, 210), (4, 85), (5, 65), (6, 70), (7, 115), (8, 115), (9, 100), (10, 85)):
            self.tbl_products.setColumnWidth(col, width)
        self.tbl_products.doubleClicked.connect(self._edit_selected_product)
        lay.addWidget(self.tbl_products)
        return w

    def _build_imei_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        bar = QHBoxLayout()
        self.inp_imei_search = QLineEdit()
        self.inp_imei_search.setPlaceholderText("Tìm IMEI, tên máy")
        self.inp_imei_search.textChanged.connect(self._load_imeis)

        self.cmb_imei_status = QComboBox()
        self.cmb_imei_status.addItem("Tất cả trạng thái", "")
        for k, v in IMEI_STATUS_LABELS.items():
            self.cmb_imei_status.addItem(v, k)
        self.cmb_imei_status.currentIndexChanged.connect(self._load_imeis)

        btn_add_imei = QPushButton("Thêm máy")
        btn_add_imei.setProperty("variant", "primary")
        btn_add_imei.clicked.connect(self._quick_add_imei)

        bar.addWidget(self.inp_imei_search, 2)
        bar.addWidget(self.cmb_imei_status, 1)
        bar.addWidget(btn_add_imei)
        btn_edit_imei = QPushButton("Sửa")
        btn_edit_imei.clicked.connect(self._edit_selected_imei)
        btn_del_imei = QPushButton("Xoá")
        btn_del_imei.setProperty("variant", "danger")
        btn_del_imei.clicked.connect(self._delete_selected_imei)
        bar.addWidget(btn_edit_imei)
        bar.addWidget(btn_del_imei)
        lay.addLayout(bar)

        filter_row = QHBoxLayout()
        self.imei_date_filter = DateFilter()
        self.imei_date_filter.changed.connect(self._load_imeis)
        filter_row.addWidget(QLabel("Ngày nhập:"))
        filter_row.addWidget(self.imei_date_filter)
        filter_row.addStretch()
        lay.addLayout(filter_row)

        self.tbl_imeis = QTableWidget(0, 9)
        filter_row.addWidget(
            ExportButton(self.tbl_imeis, "Kho IMEI Serial", note=self.imei_date_filter.describe)
        )
        self.tbl_imeis.setHorizontalHeaderLabels(
            ["IMEI / Serial", "Tên Máy", "Màu / Dung lượng", "Tình trạng & Pin", "Giá nhập đích danh", "Giá bán gợi ý", "Trạng thái", "BH", "Ghi chú / Nguồn"]
        )
        self.tbl_imeis.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_imeis.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_imeis.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_imeis.doubleClicked.connect(lambda _=None: self._edit_selected_imei())
        lay.addWidget(self.tbl_imeis)
        return w

    def _build_category_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp = QGroupBox("Danh mục")
        form = QFormLayout(grp)
        self.inp_cat_code = QLineEdit()
        self.inp_cat_name = QLineEdit()
        self.inp_cat_desc = QLineEdit()
        btn_save_cat = QPushButton("Lưu")
        btn_save_cat.setProperty("variant", "primary")
        btn_save_cat.clicked.connect(self._save_cat)
        form.addRow("Mã danh mục:", self.inp_cat_code)
        form.addRow("Tên danh mục (*):", self.inp_cat_name)
        form.addRow("Mô tả:", self.inp_cat_desc)
        btn_new_cat = QPushButton("Thêm mới")
        btn_new_cat.clicked.connect(self._reset_cat_form)
        btn_del_cat = QPushButton("Xoá")
        btn_del_cat.setProperty("variant", "danger")
        btn_del_cat.clicked.connect(self._delete_cat)
        cat_buttons = QHBoxLayout()
        cat_buttons.addWidget(btn_save_cat)
        cat_buttons.addWidget(btn_new_cat)
        cat_buttons.addWidget(btn_del_cat)
        form.addRow(cat_buttons)
        btn_catalog = QPushButton("Thêm mẫu thiết bị điện tử")
        btn_catalog.clicked.connect(self._add_electronics_catalog)
        form.addRow("", btn_catalog)
        grp.setMaximumWidth(360)

        self.tbl_cats = QTableWidget(0, 3)
        self.tbl_cats.setHorizontalHeaderLabels(["Mã DM", "Tên Danh mục", "Mô tả"])
        self.tbl_cats.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_cats.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_cats.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_cats.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_cats.itemSelectionChanged.connect(self._load_cat_to_form)
        self.editing_cat_id: Optional[int] = None
        form.addRow("", ExportButton(self.tbl_cats, "Danh mục hàng hoá"))

        lay.addWidget(grp)
        lay.addWidget(self.tbl_cats, 1)
        return w

    def _add_electronics_catalog(self) -> None:
        if not ask_confirm(
            self,
            "Thêm mẫu thiết bị điện tử",
            "Thêm các nhóm hàng và sản phẩm mẫu (tồn kho 0, giá 0). Dữ liệu đang có được giữ nguyên. Tiếp tục?",
        ):
            return
        try:
            result = add_electronics_catalog()
        except Exception as exc:
            show_error(self, "Lỗi", str(exc))
            return
        self.refresh_data()
        show_info(self, "Đã thêm", f"Thêm {result['categories']} danh mục và {result['products']} sản phẩm.")

    def set_cost_hidden(self, hidden: bool) -> None:
        self.hide_cost = hidden
        self.tbl_products.setColumnHidden(7, hidden)
        self.tbl_imeis.setColumnHidden(4, hidden)

    def refresh_data(self) -> None:
        cur_cat = self.cmb_filter_cat.currentData()
        self.cmb_filter_cat.blockSignals(True)
        self.cmb_filter_cat.clear()
        self.cmb_filter_cat.addItem("Tất cả danh mục", None)
        cats = list_categories()
        for c in cats:
            self.cmb_filter_cat.addItem(c["name"], c["id"])
            if c["id"] == cur_cat:
                self.cmb_filter_cat.setCurrentIndex(self.cmb_filter_cat.count() - 1)
        self.cmb_filter_cat.blockSignals(False)

        self.tbl_cats.setRowCount(len(cats))
        for idx, c in enumerate(cats):
            code_item = QTableWidgetItem(c["code"])
            code_item.setData(Qt.ItemDataRole.UserRole, c["id"])
            self.tbl_cats.setItem(idx, 0, code_item)
            self.tbl_cats.setItem(idx, 1, QTableWidgetItem(c["name"]))
            self.tbl_cats.setItem(idx, 2, QTableWidgetItem(c["description"]))

        self._load_products()
        self._load_imeis()

    def _load_products(self) -> None:
        rows = list_products(
            search=self.inp_search.text(),
            category_id=self.cmb_filter_cat.currentData(),
            tracking_type=self.cmb_filter_track.currentData() or "",
        )
        self.tbl_products.setRowCount(len(rows))
        for i, p in enumerate(rows):
            self.tbl_products.setItem(i, 0, QTableWidgetItem(str(p["id"])))
            self.tbl_products.setItem(i, 1, QTableWidgetItem(p["sku"]))
            self.tbl_products.setItem(i, 2, QTableWidgetItem(p["name"]))
            self.tbl_products.setItem(i, 3, QTableWidgetItem(p["category_name"]))
            self.tbl_products.setItem(i, 4, QTableWidgetItem({"QUANTITY": "Số lượng", "IMEI": "IMEI", "SERVICE": "Dịch vụ"}.get(p["tracking_type"], "")))
            self.tbl_products.setItem(i, 5, QTableWidgetItem(p["unit"]))
            st_item = QTableWidgetItem("Dịch vụ" if p["tracking_type"] == "SERVICE" else f"{p['stock_qty']:g}")
            if p["tracking_type"] != "SERVICE" and float(p["min_stock_qty"]) > 0 and float(p["stock_qty"]) <= float(p["min_stock_qty"]):
                st_item.setForeground(QColor("#dc2626"))
            self.tbl_products.setItem(i, 6, st_item)
            self.tbl_products.setItem(i, 7, QTableWidgetItem(format_vnd(p["cost_price"])))
            self.tbl_products.setItem(i, 8, QTableWidgetItem(format_vnd(p["retail_price"])))
            self.tbl_products.setItem(i, 9, QTableWidgetItem(format_vnd(p["default_design_fee"])))
            self.tbl_products.setItem(i, 10, QTableWidgetItem(f"{p['warranty_months']} tháng"))
        self.tbl_products.setColumnHidden(7, self.hide_cost)

    def _load_imeis(self) -> None:
        d1, d2 = self.imei_date_filter.date_range()
        rows = list_imeis(
            date_from=d1,
            date_to=d2,
            status=self.cmb_imei_status.currentData() or "",
            search=self.inp_imei_search.text(),
        )
        self.tbl_imeis.setRowCount(len(rows))
        for i, im in enumerate(rows):
            first = QTableWidgetItem(im["imei_1"])
            first.setData(Qt.ItemDataRole.UserRole, im["id"])
            self.tbl_imeis.setItem(i, 0, first)
            self.tbl_imeis.setItem(i, 1, QTableWidgetItem(im["product_name"]))
            self.tbl_imeis.setItem(i, 2, QTableWidgetItem(f"{im['color']} {im['storage']}".strip() or "—"))
            self.tbl_imeis.setItem(i, 3, QTableWidgetItem(f"{im['condition_grade']} (Pin {im['battery_health']}%)"))
            self.tbl_imeis.setItem(i, 4, QTableWidgetItem(format_vnd(im["cost_price"])))
            self.tbl_imeis.setItem(i, 5, QTableWidgetItem(format_vnd(im["sell_price_suggest"] or im["default_retail_price"])))
            st_lbl = IMEI_STATUS_LABELS.get(im["status"], im["status"])
            st_item = QTableWidgetItem(st_lbl)
            st_item.setForeground(QColor("#16a34a" if im["status"] == "IN_STOCK" else "#64748b"))
            self.tbl_imeis.setItem(i, 6, st_item)
            self.tbl_imeis.setItem(i, 7, QTableWidgetItem(f"{im['warranty_months']}T"))
            self.tbl_imeis.setItem(i, 8, QTableWidgetItem(im["tradein_seller_info"] or im["notes"]))
        self.tbl_imeis.setColumnHidden(4, self.hide_cost)

    def _selected_product_id(self) -> Optional[int]:
        row = self.tbl_products.currentRow()
        if row < 0:
            return None
        it = self.tbl_products.item(row, 0)
        return int(it.text()) if it else None

    def _add_product(self) -> None:
        dlg = ProductEditorDialog(parent=self)
        if dlg.exec():
            self.refresh_data()

    def _edit_selected_product(self) -> None:
        pid = self._selected_product_id()
        if not pid:
            show_info(self, "Chọn dòng", "Vui lòng chọn 1 sản phẩm trên bảng để sửa.")
            return
        prod = get_product(pid)
        dlg = ProductEditorDialog(product=prod, parent=self)
        if dlg.exec():
            self.refresh_data()

    def _adjust_stock(self) -> None:
        pid = self._selected_product_id()
        if not pid:
            show_info(self, "Chọn sản phẩm", "Vui lòng chọn 1 sản phẩm quản lý theo số lượng để kiểm kê.")
            return
        prod = get_product(pid)
        if not prod:
            return
        if prod["tracking_type"] == "IMEI":
            show_info(self, "Thông báo", "Hàng quản lý theo IMEI tự động tính tồn theo danh sách IMEI trong kho.")
            return
        val, ok = QInputDialog.getDouble(
            self,
            "Kiểm kê cân bằng kho",
            f"Nhập tồn kho thực tế của '{prod['name']}' (Hiện tại: {prod['stock_qty']:g}):",
            float(prod["stock_qty"]),
            0,
            1_000_000,
            0,
        )
        if ok:
            try:
                adjust_stock_quantity(pid, val)
                self.refresh_data()
            except Exception as exc:
                show_error(self, "Lỗi", str(exc))

    def _delete_selected_product(self) -> None:
        pid = self._selected_product_id()
        if not pid:
            return
        if ask_confirm(self, "Xoá sản phẩm", "Bạn có chắc chắn muốn xoá / ngừng kinh doanh sản phẩm này?"):
            try:
                delete_product(pid)
                self.refresh_data()
            except Exception as exc:
                show_error(self, "Không thể xoá", str(exc))

    def _quick_add_imei(self) -> None:
        imei_prods = list_products(tracking_type="IMEI")
        if not imei_prods:
            show_info(self, "Chưa có dòng máy IMEI", "Hãy tạo ít nhất 1 sản phẩm có kiểu quản lý 'Theo IMEI / Serial' trước.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Thêm nhanh Máy có IMEI vào kho")
        dlg.setMinimumWidth(420)
        fl = QFormLayout(dlg)
        cmb_p = QComboBox()
        for p in imei_prods:
            cmb_p.addItem(f"{p['sku']} - {p['name']}", p["id"])
        inp_im = QLineEdit()
        inp_color = QLineEdit()
        inp_storage = QLineEdit()
        inp_cond = QLineEdit("Mới 100%")
        spn_pin = QSpinBox()
        spn_pin.setRange(1, 100)
        spn_pin.setValue(100)
        spn_cost = make_money_spinbox()
        spn_sell = make_money_spinbox()

        def _sync_price() -> None:
            pid = cmb_p.currentData()
            pr = get_product(int(pid)) if pid else None
            if pr:
                spn_cost.setValue(float(pr["cost_price"]))
                spn_sell.setValue(float(pr["retail_price"]))

        cmb_p.currentIndexChanged.connect(_sync_price)
        _sync_price()

        fl.addRow("Dòng máy (*):", cmb_p)
        fl.addRow("Số IMEI / Serial (*):", inp_im)
        fl.addRow("Màu sắc:", inp_color)
        fl.addRow("Dung lượng:", inp_storage)
        fl.addRow("Ngoại hình:", inp_cond)
        fl.addRow("Tình trạng Pin (%):", spn_pin)
        fl.addRow("Giá nhập đích danh:", spn_cost)
        fl.addRow("Giá bán dự kiến:", spn_sell)

        btn_ok = QPushButton("Thêm vào kho")
        btn_ok.setProperty("variant", "primary")
        fl.addRow("", btn_ok)

        def _do_add() -> None:
            try:
                add_imei_direct(
                    {
                        "product_id": cmb_p.currentData(),
                        "imei_1": inp_im.text(),
                        "color": inp_color.text(),
                        "storage": inp_storage.text(),
                        "condition_grade": inp_cond.text(),
                        "battery_health": spn_pin.value(),
                        "cost_price": spn_cost.value(),
                        "sell_price_suggest": spn_sell.value(),
                    }
                )
                dlg.accept()
            except Exception as exc:
                show_error(dlg, "Lỗi thêm IMEI", str(exc))

        btn_ok.clicked.connect(_do_add)
        if dlg.exec():
            self.refresh_data()

    def _reset_cat_form(self) -> None:
        self.editing_cat_id = None
        self.tbl_cats.clearSelection()
        for field in (self.inp_cat_code, self.inp_cat_name, self.inp_cat_desc):
            field.clear()

    def _load_cat_to_form(self) -> None:
        row = self.tbl_cats.currentRow()
        if row < 0 or not self.tbl_cats.selectedItems():
            return
        self.editing_cat_id = self.tbl_cats.item(row, 0).data(Qt.ItemDataRole.UserRole)
        for column, field in enumerate((self.inp_cat_code, self.inp_cat_name, self.inp_cat_desc)):
            field.setText(self.tbl_cats.item(row, column).text())

    def _delete_cat(self) -> None:
        if not self.editing_cat_id:
            show_info(self, "Chọn danh mục", "Hãy chọn danh mục cần xoá trong bảng.")
            return
        if not ask_confirm(self, "Xoá danh mục", f"Xoá danh mục '{self.inp_cat_name.text()}'?"):
            return
        try:
            delete_category(self.editing_cat_id)
        except Exception as exc:
            show_error(self, "Không thể xoá", str(exc))
            return
        self._reset_cat_form()
        self.refresh_data()

    def _selected_imei(self) -> Optional[Dict[str, Any]]:
        row = self.tbl_imeis.currentRow()
        if row < 0:
            show_info(self, "Chọn máy", "Hãy chọn một máy trong danh sách.")
            return None
        imei_id = self.tbl_imeis.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((im for im in list_imeis() if im["id"] == imei_id), None)

    def _edit_selected_imei(self) -> None:
        imei = self._selected_imei()
        if not imei:
            return
        if imei["status"] != "IN_STOCK":
            show_info(self, "Không sửa được", "Chỉ sửa được máy đang ở trong kho.")
            return
        if ImeiDialog(imei, self).exec():
            self.refresh_data()

    def _delete_selected_imei(self) -> None:
        imei = self._selected_imei()
        if not imei or not ask_confirm(self, "Xoá máy", f"Xoá máy có IMEI {imei['imei_1']} khỏi kho?"):
            return
        try:
            delete_imei(imei["id"])
        except Exception as exc:
            show_error(self, "Không thể xoá", str(exc))
            return
        self.refresh_data()

    def _save_cat(self) -> None:
        try:
            save_category(
                self.inp_cat_name.text(), self.inp_cat_code.text(), self.inp_cat_desc.text(), self.editing_cat_id
            )
            self._reset_cat_form()
            self.refresh_data()
        except Exception as exc:
            show_error(self, "Lỗi", str(exc))

    def _export_excel(self) -> None:
        try:
            prods = list_products()
            out = export_products_excel(prods)
            show_info(self, "Xuất Excel thành công", f"Đã lưu danh sách sản phẩm tại:\n{out}")
            open_path_in_os(out.parent)
        except Exception as exc:
            show_error(self, "Lỗi xuất Excel", str(exc))

    def _import_excel(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Chọn file Excel danh sách sản phẩm", "", "Excel (*.xlsx)")
        if not fp:
            return
        try:
            rows = import_products_excel(Path(fp))
            cnt = bulk_import_products(rows)
            self.refresh_data()
            show_info(self, "Nhập Excel thành công", f"Đã nhập / cập nhật {cnt} sản phẩm vào kho.")
        except Exception as exc:
            show_error(self, "Lỗi nhập Excel", str(exc))

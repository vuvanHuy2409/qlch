"""
Màn hình Bảng Tính Giá & Báo Giá (Đổi tên & Thiết kế lại trực quan, gọn gàng):
Giúp chủ quán tính nhanh: Vốn Linh kiện Đầu vào + Tiền Công Thiết kế + Phụ phí ➔ Giá Bán & Tiền Lãi.
Hỗ trợ In Phiếu Báo Giá khổ nhỏ dài kèm QR, Xuất Excel hoặc Chuyển 1-Click sang Bán hàng.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.customer_suggest import attach_customer_suggestions
from app.ui.widgets.suggest import attach_suggestions
from app.ui.widgets.number_inputs import install_phone_format
from app.services.project_service import delete_project
from app.services.product_service import list_imeis, list_products
from app.services.project_service import (
    get_project_detail,
    list_projects,
    save_project,
)
from app.services.settings_service import get_bank_account, get_shop_settings, list_bank_accounts
from app.ui.theme import KpiCard, ask_confirm, make_money_spinbox, open_path_in_os, show_error, show_info
from app.ui.widgets.date_filter import DateFilter
from app.ui.widgets.export_button import ExportButton
from app.utils.excel_engine import export_project_excel
from app.utils.printer_engine import open_tall_receipt_preview
from app.utils.vn_money import format_vnd, parse_money


class ProjectsView(QWidget):
    """Màn hình Bảng Tính Giá & Báo Giá (Cost & Design Price Builder)."""

    def __init__(
        self,
        on_push_to_pos: Optional[Callable[[List[Dict[str, Any]], str, str, float, str], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.on_push_to_pos = on_push_to_pos
        self.current_id: Optional[int] = None
        self.part_rows: List[Dict[str, Any]] = []
        self._updating_tbl = False
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        split = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(split)

        # =====================================================================
        # BÊN TRÁI: DANH SÁCH BẢNG TÍNH ĐÃ LƯU
        # =====================================================================
        left = QGroupBox("Đã lưu")
        left.setMinimumWidth(230)
        left.setMaximumWidth(330)
        l_lay = QVBoxLayout(left)

        s_bar = QVBoxLayout()
        self.inp_search = QLineEdit()
        self.inp_search.setClearButtonEnabled(True)
        attach_suggestions(self.inp_search, "search_project")
        self.inp_search.setPlaceholderText("Tìm tên, khách")
        self.inp_search.textChanged.connect(self._load_saved_list)
        btn_new = QPushButton("Tạo mới")
        btn_new.setProperty("variant", "primary")
        btn_new.clicked.connect(self._reset_builder)
        s_bar.addWidget(self.inp_search)
        s_bar.addWidget(btn_new)
        l_lay.addLayout(s_bar)
        self.date_filter = DateFilter(vertical=True)
        self.date_filter.changed.connect(self._load_saved_list)
        l_lay.addWidget(self.date_filter)

        self.tbl_saved = QTableWidget(0, 3)
        self.tbl_saved.setHorizontalHeaderLabels(["ID", "Tên gói", "Giá bán"])
        self.tbl_saved.setColumnHidden(0, True)
        self.tbl_saved.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_saved.setColumnWidth(2, 110)
        self.tbl_saved.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_saved.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_saved.itemSelectionChanged.connect(self._on_saved_selected)
        l_lay.addWidget(self.tbl_saved, 1)
        btn_delete = QPushButton("Xoá báo giá")
        btn_delete.setProperty("variant", "danger")
        btn_delete.clicked.connect(self._delete_current)
        l_lay.addWidget(btn_delete)
        l_lay.addWidget(ExportButton(self.tbl_saved, "Danh sách báo giá", note=self.date_filter.describe))

        # =====================================================================
        # BÊN PHẢI: BẢNG TÍNH VỐN ĐẦU VÀO • TIỀN THIẾT KẾ • GIÁ BÁN
        # =====================================================================
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(6, 0, 0, 0)
        r_lay.setSpacing(8)


        # 4 Thẻ kết quả to rõ tức thời
        cards_row = QHBoxLayout()
        self.card_input_cost = KpiCard("1. Tổng Tiền Đầu Vào (Giá Vốn)", "#d97706")
        self.card_design_fee = KpiCard("2. Tiền Thiết Kế / Công Làm", "#7c3aed")
        self.card_sell_total = KpiCard("3. TỔNG GIÁ BÁN BÁO KHÁCH", "#2563eb")
        self.card_profit = KpiCard("4. TIỀN LÃI DỰ KIẾN THU VỀ", "#16a34a")
        for c in (self.card_input_cost, self.card_design_fee, self.card_sell_total, self.card_profit):
            cards_row.addWidget(c, 1)
        r_lay.addLayout(cards_row)

        # Thông tin tên gói & khách hàng gọn 2 dòng
        meta_grp = QGroupBox("Thông tin")
        m_form = QFormLayout(meta_grp)
        m_row1 = QHBoxLayout()
        self.inp_title = QLineEdit()
        attach_suggestions(self.inp_title, "project_name")
        self.inp_title.setPlaceholderText("")
        self.cmb_bank = QComboBox()
        m_row1.addWidget(self.inp_title, 2)
        m_row1.addWidget(QLabel("TK Ngân hàng in QR:"))
        m_row1.addWidget(self.cmb_bank, 1)

        m_row2 = QHBoxLayout()
        self.inp_cust_name = QLineEdit()
        self.inp_cust_name.setClearButtonEnabled(True)
        self.inp_cust_name.setPlaceholderText("Tên khách")
        self.inp_cust_phone = QLineEdit()
        self.inp_cust_phone.setClearButtonEnabled(True)
        install_phone_format(self.inp_cust_phone)
        self.cust_completers = attach_customer_suggestions(self.inp_cust_name, self.inp_cust_phone)
        self.inp_cust_phone.setPlaceholderText("Số điện thoại")
        self.inp_note = QLineEdit()
        attach_suggestions(self.inp_note, "project_note")
        self.inp_note.setPlaceholderText("Ghi chú")
        m_row2.addWidget(self.inp_cust_name, 1)
        m_row2.addWidget(self.inp_cust_phone, 1)
        m_row2.addWidget(self.inp_note, 2)

        m_form.addRow("Tên Gói / SP (*):", m_row1)
        m_form.addRow("Khách & Ghi chú:", m_row2)
        r_lay.addWidget(meta_grp)

        # Thanh nút thêm linh kiện/thiết bị cực kỳ đơn giản
        bar_items = QHBoxLayout()
        lbl_it = QLabel("<b>Linh kiện</b>")
        btn_pick_stock = QPushButton("Chọn từ kho")
        btn_pick_stock.setProperty("variant", "primary")
        btn_pick_stock.clicked.connect(self._pick_from_stock)

        btn_add_manual = QPushButton("Thêm ngoài kho")
        btn_add_manual.clicked.connect(self._add_manual_part)

        bar_items.addWidget(lbl_it)
        bar_items.addStretch()
        bar_items.addWidget(btn_pick_stock)
        bar_items.addWidget(btn_add_manual)
        r_lay.addLayout(bar_items)

        self.tbl_parts = QTableWidget(0, 6)
        self.tbl_parts.setHorizontalHeaderLabels(
            ["Linh kiện", "SL", "Giá vốn", "Giá bán", "Thành tiền", "Xoá"]
        )
        self.tbl_parts.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_parts.setColumnWidth(1, 55)
        self.tbl_parts.setColumnWidth(2, 120)
        self.tbl_parts.setColumnWidth(3, 120)
        self.tbl_parts.setColumnWidth(4, 115)
        self.tbl_parts.setColumnWidth(5, 64)
        self.tbl_parts.itemChanged.connect(self._on_part_cell_edited)
        r_lay.addWidget(self.tbl_parts, 1)

        # Khung nhập Tiền Thiết Kế & Chi Phí Phụ cực kỳ rõ ràng (không cần tạo dòng phức tạp)
        fee_grp = QGroupBox("Công và giảm giá")
        fee_lay = QHBoxLayout(fee_grp)

        self.spn_design_sell = make_money_spinbox()
        self.spn_design_sell.valueChanged.connect(self._recalc_cards)

        self.spn_design_cost = make_money_spinbox()
        self.spn_design_cost.valueChanged.connect(self._recalc_cards)

        self.spn_discount = make_money_spinbox()
        self.spn_discount.valueChanged.connect(self._recalc_cards)

        f_left = QFormLayout()
        f_left.addRow("Tiền công:", self.spn_design_sell)
        self.lbl_design_cost_row = QLabel("Chi phí phụ:")
        f_left.addRow(self.lbl_design_cost_row, self.spn_design_cost)

        f_right = QFormLayout()
        f_right.addRow("Giảm giá:", self.spn_discount)

        fee_lay.addLayout(f_left, 3)
        fee_lay.addLayout(f_right, 2)
        r_lay.addWidget(fee_grp)

        # Thanh nút hành động cuối trang
        act_row = QHBoxLayout()
        btn_save = QPushButton("Lưu")
        btn_save.clicked.connect(self._save_builder)

        btn_print_quote = QPushButton("In báo giá")
        btn_print_quote.setProperty("variant", "primary")
        btn_print_quote.setMinimumHeight(38)
        btn_print_quote.clicked.connect(self._preview_tall_quote)

        btn_xl_client = QPushButton("Excel khách")
        btn_xl_client.setProperty("variant", "success")
        btn_xl_client.setMinimumHeight(38)
        btn_xl_client.clicked.connect(lambda: self._export_excel(internal_mode=False))

        btn_xl_internal = QPushButton("Excel nội bộ")
        btn_xl_internal.setMinimumHeight(38)
        btn_xl_internal.clicked.connect(lambda: self._export_excel(internal_mode=True))

        btn_to_pos = QPushButton("Chuyển sang bán")
        btn_to_pos.setProperty("variant", "warning")
        btn_to_pos.setMinimumHeight(38)
        btn_to_pos.clicked.connect(self._push_to_pos_checkout)

        act_row.addWidget(btn_save)
        act_row.addWidget(btn_print_quote)
        act_row.addWidget(btn_xl_client)
        act_row.addWidget(btn_xl_internal)
        act_row.addWidget(btn_to_pos)
        r_lay.addLayout(act_row)

        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)

    def refresh_data(self) -> None:
        cur_b = self.cmb_bank.currentData()
        self.cmb_bank.clear()
        self.cmb_bank.addItem("-- Không in QR --", None)
        banks = list_bank_accounts(active_only=True)
        sel_i = 1 if banks else 0
        for idx, b in enumerate(banks, 1):
            self.cmb_bank.addItem(f"{b['bank_code']} • {b['account_number']}", b["id"])
            if b["id"] == cur_b:
                sel_i = idx
        self.cmb_bank.setCurrentIndex(sel_i)
        self._load_saved_list()
        self._recalc_cards()

    def _load_saved_list(self) -> None:
        d1, d2 = self.date_filter.date_range()
        rows = list_projects(search=self.inp_search.text(), date_from=d1, date_to=d2)
        self.tbl_saved.setRowCount(len(rows))
        for i, p in enumerate(rows):
            self.tbl_saved.setItem(i, 0, QTableWidgetItem(str(p["id"])))
            self.tbl_saved.setItem(i, 1, QTableWidgetItem(p["project_name"]))
            self.tbl_saved.setItem(i, 2, QTableWidgetItem(format_vnd(p["total_quote_price"])))

    def _reset_builder(self) -> None:
        self.current_id = None
        self.part_rows.clear()
        self.inp_title.clear()
        self.inp_cust_name.clear()
        self.inp_cust_phone.clear()
        self.inp_note.clear()
        self.spn_design_sell.setValue(0)
        self.spn_design_cost.setValue(0)
        self.spn_discount.setValue(0)
        self._render_parts_table()

    def _delete_current(self) -> None:
        if not self.current_id:
            show_info(self, "Chọn báo giá", "Hãy chọn báo giá cần xoá trong danh sách.")
            return
        if not ask_confirm(self, "Xoá báo giá", f"Xoá báo giá '{self.inp_title.text()}'?"):
            return
        try:
            delete_project(self.current_id)
        except Exception as exc:
            show_error(self, "Không thể xoá", str(exc))
            return
        self._reset_builder()
        self._load_saved_list()

    def _on_saved_selected(self) -> None:
        row = self.tbl_saved.currentRow()
        if row < 0:
            return
        pid = int(self.tbl_saved.item(row, 0).text())
        proj = get_project_detail(pid)
        self.current_id = pid
        self.inp_title.setText(proj["project_name"])
        self.inp_cust_name.setText(proj["customer_name"])
        self.inp_cust_phone.setText(proj["customer_phone"])
        self.inp_note.setText(proj["scope_description"] or proj["notes"])
        self.spn_discount.setValue(float(proj["discount_amount"]))

        parts: List[Dict[str, Any]] = []
        design_sell = 0.0
        design_cost = float(proj.get("other_expense", 0) or 0)

        for it in proj["items"]:
            if it["row_type"] in ("DESIGN", "LABOR", "OTHER"):
                design_sell += float(it["total_price"])
                design_cost += float(it["total_cost"])
            else:
                parts.append(
                    {
                        "row_type": it["row_type"],
                        "product_id": it.get("product_id"),
                        "imei_id": it.get("imei_id"),
                        "item_name": it["item_name"],
                        "spec_note": it.get("spec_note", ""),
                        "unit": it.get("unit", "Chiếc"),
                        "quantity": float(it["quantity"]),
                        "unit_cost": float(it["unit_cost"]),
                        "unit_price": float(it["unit_price"]),
                        "warranty_months": int(6 if it.get("warranty_months") is None else it["warranty_months"]),
                    }
                )
        self.part_rows = parts
        self.spn_design_sell.setValue(design_sell)
        self.spn_design_cost.setValue(design_cost)
        self._render_parts_table()

    def _pick_from_stock(self) -> None:
        prods = [p for p in list_products() if p["tracking_type"] != "SERVICE"]
        if not prods:
            show_info(self, "Kho trống", "Chưa có sản phẩm trong kho.")
            return
        opts = [
            f"{p['name']}  |  Vốn: {format_vnd(p['cost_price'])}  |  Giá lẻ: {format_vnd(p['retail_price'])}"
            for p in prods
        ]
        picked, ok = QInputDialog.getItem(self, "Chọn Thiết bị / Linh kiện từ Kho", "Sản phẩm:", opts, 0, False)
        if not ok:
            return
        p = prods[opts.index(picked)]
        imei_id = None
        spec = ""
        ucost = float(p["cost_price"])
        uprice = float(p["retail_price"])

        if p["tracking_type"] == "IMEI":
            ims = list_imeis(product_id=p["id"], status="IN_STOCK")
            if ims:
                sel = ims[0]
                imei_id = sel["id"]
                spec = sel["imei_1"]
                ucost = float(sel["cost_price"])
                uprice = float(sel["sell_price_suggest"] or uprice)

        self.part_rows.append(
            {
                "row_type": "MATERIAL",
                "product_id": p["id"],
                "imei_id": imei_id,
                "item_name": p["name"],
                "spec_note": spec,
                "unit": p["unit"],
                "quantity": 1.0,
                "unit_cost": ucost,
                "unit_price": uprice,
                "warranty_months": int(6 if p["warranty_months"] is None else p["warranty_months"]),
            }
        )
        self._render_parts_table()

    def _add_manual_part(self) -> None:
        self.part_rows.append(
            {
                "row_type": "EXTERNAL",
                "product_id": None,
                "imei_id": None,
                "item_name": "Linh kiện / Vật tư mới (Nhấp để sửa tên)",
                "spec_note": "",
                "unit": "Bộ",
                "quantity": 1.0,
                "unit_cost": 0.0,
                "unit_price": 0.0,
                "warranty_months": 6,
            }
        )
        self._render_parts_table()

    def _render_parts_table(self) -> None:
        self._updating_tbl = True
        self.tbl_parts.setRowCount(len(self.part_rows))
        for idx, r in enumerate(self.part_rows):
            c_name = QTableWidgetItem(r["item_name"])
            c_qty = QTableWidgetItem(f"{r['quantity']:g}")
            c_cost = QTableWidgetItem(format_vnd(r["unit_cost"], ""))
            c_price = QTableWidgetItem(format_vnd(r["unit_price"], ""))

            tot = r["quantity"] * r["unit_price"]
            c_tot = QTableWidgetItem(format_vnd(tot))
            c_tot.setFlags(c_tot.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.tbl_parts.setItem(idx, 0, c_name)
            self.tbl_parts.setItem(idx, 1, c_qty)
            self.tbl_parts.setItem(idx, 2, c_cost)
            self.tbl_parts.setItem(idx, 3, c_price)
            self.tbl_parts.setItem(idx, 4, c_tot)

            btn_rm = QPushButton("Xoá")
            btn_rm.setProperty("variant", "danger")
            btn_rm.clicked.connect(lambda _, row_i=idx: self._remove_part(row_i))
            self.tbl_parts.setCellWidget(idx, 5, btn_rm)

        self._updating_tbl = False
        self._recalc_cards()

    def _on_part_cell_edited(self, item: QTableWidgetItem) -> None:
        if self._updating_tbl:
            return
        r, c = item.row(), item.column()
        if not (0 <= r < len(self.part_rows)):
            return
        d = self.part_rows[r]
        if c == 0:
            d["item_name"] = item.text().strip() or d["item_name"]
        elif c == 1:
            d["quantity"] = max(1.0, parse_money(item.text()) or 1.0)
        elif c == 2:
            d["unit_cost"] = max(0.0, parse_money(item.text()))
        elif c == 3:
            d["unit_price"] = max(0.0, parse_money(item.text()))
        self._render_parts_table()

    def _remove_part(self, idx: int) -> None:
        if 0 <= idx < len(self.part_rows):
            self.part_rows.pop(idx)
            self._render_parts_table()

    def _calc_numbers(self) -> Dict[str, float]:
        parts_cost = sum(x["quantity"] * x["unit_cost"] for x in self.part_rows)
        parts_sell = sum(x["quantity"] * x["unit_price"] for x in self.part_rows)
        design_sell = self.spn_design_sell.value()
        extra_cost = self.spn_design_cost.value()
        disc = self.spn_discount.value()

        total_cost = parts_cost + extra_cost
        total_sell = max(0.0, parts_sell + design_sell - disc)
        profit = total_sell - total_cost
        margin = (profit / total_sell * 100.0) if total_sell > 0 else 0.0
        return {
            "parts_cost": parts_cost,
            "parts_sell": parts_sell,
            "design_sell": design_sell,
            "extra_cost": extra_cost,
            "discount": disc,
            "total_cost": total_cost,
            "total_sell": total_sell,
            "profit": profit,
            "margin": margin,
        }

    def _recalc_cards(self) -> None:
        n = self._calc_numbers()
        self.card_design_fee.set_values(format_vnd(n["design_sell"]), "Công thiết kế & lắp đặt")
        self.card_sell_total.set_values(
            format_vnd(n["total_sell"]),
            f"Linh kiện: {format_vnd(n['parts_sell'])} | Giảm: {format_vnd(n['discount'])}",
        )
        self.card_input_cost.set_values(
            format_vnd(n["total_cost"]),
            f"Vốn LK: {format_vnd(n['parts_cost'])} + Phụ phí: {format_vnd(n['extra_cost'])}",
        )
        self.card_profit.set_values(
            format_vnd(n["profit"]),
            f"Tỷ suất lợi nhuận: {n['margin']:.1f}%",
        )

    def _build_full_items_payload(self) -> List[Dict[str, Any]]:
        full = list(self.part_rows)
        if self.spn_design_sell.value() > 0 or self.spn_design_cost.value() > 0:
            full.append(
                {
                    "row_type": "DESIGN",
                    "product_id": None,
                    "imei_id": None,
                    "item_name": "Chi phí Thiết kế & Lắp đặt hoàn thiện",
                    "spec_note": "",
                    "unit": "Gói",
                    "quantity": 1.0,
                    "unit_cost": self.spn_design_cost.value(),
                    "unit_price": self.spn_design_sell.value(),
                    "warranty_months": 6,
                }
            )
        return full

    def _save_builder(self) -> Optional[Dict[str, Any]]:
        title_txt = self.inp_title.text().strip() or f"Gói báo giá ngày {datetime.now().strftime('%d/%m')}"
        self.inp_title.setText(title_txt)
        try:
            proj = save_project(
                {
                    "id": self.current_id,
                    "project_name": title_txt,
                    "customer_name": self.inp_cust_name.text().strip() or "Khách hàng",
                    "customer_phone": self.inp_cust_phone.text().strip(),
                    "status": "QUOTED",
                    "other_expense": 0.0,
                    "discount_amount": self.spn_discount.value(),
                    "bank_account_id": self.cmb_bank.currentData(),
                    "scope_description": self.inp_note.text().strip(),
                    "items": self._build_full_items_payload(),
                }
            )
            self.current_id = proj["id"]
            self._load_saved_list()
            return proj
        except Exception as exc:
            show_error(self, "Không thể lưu Bảng tính", str(exc))
            return None

    def _preview_tall_quote(self) -> None:
        proj = self._save_builder()
        if not proj:
            return
        shop = get_shop_settings()
        bank = get_bank_account(self.cmb_bank.currentData())
        n = self._calc_numbers()
        quote_doc = {
            "invoice_code": proj["project_code"],
            "invoice_date": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "customer_name": proj["customer_name"],
            "customer_phone": proj["customer_phone"],
            "goods_subtotal": n["parts_sell"],
            "design_service_total": n["design_sell"],
            "discount_amount": n["discount"],
            "final_total": n["total_sell"],
            "amount_to_collect": n["total_sell"],
            "paid_total": n["total_sell"],
            "debt_amount": 0.0,
            "qr_transfer_note": f"TLM {proj['project_code']}",
            "notes": f"{proj['project_name']} {proj['scope_description']}".strip(),
        }
        receipt_items = [
            {
                "item_name": r["item_name"],
                "imei_display": r.get("spec_note", ""),
                "unit": r.get("unit", "Bộ"),
                "quantity": r["quantity"],
                "unit_price": r["unit_price"],
                "line_total": r["quantity"] * r["unit_price"],
                "warranty_months": r.get("warranty_months", 6),
            }
            for r in self.part_rows
        ]
        open_tall_receipt_preview(
            self,
            quote_doc,
            receipt_items,
            shop,
            bank,
            paper_size=shop.get("default_paper_size") or "K80",
            doc_title="PHIẾU BÁO GIÁ & THIẾT KẾ",
        )

    def _export_excel(self, internal_mode: bool = False) -> None:
        proj = self._save_builder()
        if not proj:
            return
        shop = get_shop_settings()
        out = export_project_excel(proj, proj["items"], shop, proj.get("bank_account"), internal_mode=internal_mode)
        show_info(self, "Đã xuất Excel", f"Bảng tính đã được xuất ra file Excel tại:\n{out}")
        open_path_in_os(out.parent)

    def _push_to_pos_checkout(self) -> None:
        if not self.part_rows and self.spn_design_sell.value() <= 0:
            show_info(self, "Chưa có dữ liệu", "Hãy thêm linh kiện hoặc tiền thiết kế trước khi chuyển sang Bán hàng.")
            return
        self._save_builder()
        pos_items: List[Dict[str, Any]] = []
        for r in self.part_rows:
            pos_items.append(
                {
                    "item_type": "PRODUCT" if r.get("product_id") else "DESIGN_SERVICE",
                    "product_id": r.get("product_id"),
                    "imei_id": r.get("imei_id"),
                    "imei_display": r.get("spec_note", ""),
                    "item_name": r["item_name"],
                    "unit": r.get("unit", "Bộ"),
                    "quantity": float(r["quantity"]),
                    "unit_cost": float(r["unit_cost"]),
                    "unit_price": float(r["unit_price"]),
                    "warranty_months": int(r.get("warranty_months", 6)),
                }
            )
        if self.on_push_to_pos:
            self.on_push_to_pos(
                pos_items,
                self.inp_cust_name.text().strip(),
                self.inp_cust_phone.text().strip(),
                self.spn_design_sell.value(),
                self.inp_title.text().strip(),
            )

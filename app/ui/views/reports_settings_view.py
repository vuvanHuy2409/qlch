"""Màn hình Báo cáo Kinh doanh, Cài đặt Cửa hàng Thành Lương Mobile (SĐT, Máy in) & Cài đặt Thư mục Lưu trữ (.EXE)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.config import PathManager
from app.database.schema import init_db
from app.services.finance_service import get_business_report, list_cashbook_transactions
from app.services.sales_service import list_sales_invoices
from app.services.settings_service import (
    backup_database_now,
    get_shop_settings,
    list_backups,
    restore_database,
    update_shop_settings,
)
from app.ui.theme import ask_confirm, open_path_in_os, show_error, show_info
from app.utils.constants import PAPER_SIZES
from app.utils.excel_engine import export_business_report_excel
from app.utils.vn_money import format_vnd


class ReportsSettingsView(QWidget):
    def __init__(
        self,
        on_settings_saved: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.on_settings_saved = on_settings_saved
        self._build_ui()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_settings_shop_tab(), "Cài đặt Cửa hàng (Thành Lương Mobile), SĐT & Máy in")
        self.tabs.addTab(self._build_storage_exe_tab(), "Cài đặt Thư mục Lưu trữ (.EXE) & Sao lưu SQLite")
        self.tabs.addTab(self._build_report_tab(), "Báo cáo Kết quả Kinh doanh & Lãi Lỗ")
        root.addWidget(self.tabs)

    # ==================== TAB 1: CÀI ĐẶT CỬA HÀNG & MÁY IN ====================
    def _build_settings_shop_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp_shop = QGroupBox("Thông tin Cửa hàng Thành Lương Mobile (In lên Hoá đơn & Báo giá)")
        f1 = QFormLayout(grp_shop)
        self.inp_shop_name = QLineEdit()
        self.inp_slogan = QLineEdit()
        self.inp_phone_1 = QLineEdit()
        self.inp_phone_1.setPlaceholderText("VD: 0988.xxx.xxx (Hotline bán hàng)")
        self.inp_phone_2 = QLineEdit()
        self.inp_phone_2.setPlaceholderText("VD: 0912.xxx.xxx (Kỹ thuật / Bảo hành / Zalo)")
        self.inp_address = QLineEdit()
        self.inp_email = QLineEdit()
        self.inp_tax = QLineEdit()
        self.inp_footer = QLineEdit()
        self.txt_warranty = QPlainTextEdit()
        self.txt_warranty.setMaximumHeight(95)

        f1.addRow("Tên cửa hàng (*):", self.inp_shop_name)
        f1.addRow("Khẩu hiệu / Chuyên doanh:", self.inp_slogan)
        f1.addRow("Số điện thoại chính (Hotline):", self.inp_phone_1)
        f1.addRow("SĐT phụ / Kỹ thuật / Zalo:", self.inp_phone_2)
        f1.addRow("Địa chỉ cửa hàng:", self.inp_address)
        f1.addRow("Email / Fanpage:", self.inp_email)
        f1.addRow("Mã số thuế Hộ KD:", self.inp_tax)
        f1.addRow("Lời cảm ơn cuối Bill:", self.inp_footer)
        f1.addRow("Điều khoản Bảo hành:", self.txt_warranty)

        grp_print = QGroupBox("Cấu hình Máy in Hoá đơn & Cảnh báo Dự án")
        grp_print.setMaximumWidth(420)
        f2 = QFormLayout(grp_print)

        self.cmb_printer = QComboBox()
        btn_reload_printers = QPushButton("Quét lại danh sách Máy in")
        btn_reload_printers.clicked.connect(self._scan_printers)

        self.cmb_paper_default = QComboBox()
        for ps in PAPER_SIZES:
            self.cmb_paper_default.addItem(f"Khổ giấy: {ps}", ps)

        self.chk_show_qr = QCheckBox("Tự động in Mã QR Chuyển khoản lên Hoá đơn")
        self.chk_auto_backup = QCheckBox("Tự động sao lưu SQLite mỗi khi đóng ứng dụng")
        self.spn_max_bk = QSpinBox()
        self.spn_max_bk.setRange(5, 365)
        self.spn_margin_warn = QSpinBox()
        self.spn_margin_warn.setRange(1, 90)
        self.spn_margin_warn.setSuffix(" %")

        btn_save_cfg = QPushButton("Lưu Cài đặt Cửa hàng & Máy in")
        btn_save_cfg.setProperty("variant", "primary")
        btn_save_cfg.clicked.connect(self._save_shop_settings)

        f2.addRow("Máy in mặc định:", self.cmb_printer)
        f2.addRow("", btn_reload_printers)
        f2.addRow("Khổ giấy in mặc định:", self.cmb_paper_default)
        f2.addRow("", self.chk_show_qr)
        f2.addRow("Cảnh báo biên lãi Dự án dưới:", self.spn_margin_warn)
        f2.addRow("", self.chk_auto_backup)
        f2.addRow("Số bản Backup giữ lại:", self.spn_max_bk)
        f2.addRow("", btn_save_cfg)

        lay.addWidget(grp_shop, 3)
        lay.addWidget(grp_print, 2)
        return w

    # ==================== TAB 2: CÀI ĐẶT THƯ MỤC LƯU TRỮ (.EXE) & BACKUP ====================
    def _build_storage_exe_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        grp_dirs = QGroupBox("Cấu hình Đường dẫn Thư mục Lưu trữ (Tối ưu khi đóng gói .EXE chạy trên mọi ổ đĩa)")
        form = QFormLayout(grp_dirs)

        self.inp_data_dir = QLineEdit()
        self.inp_export_dir = QLineEdit()
        self.inp_backup_dir = QLineEdit()
        self.chk_portable = QCheckBox("Chế độ Portable (Lưu dữ liệu ngay cạnh file .EXE để chép sang USB/Ổ cứng di động)")
        self.chk_migrate = QCheckBox("Tự động sao chép cơ sở dữ liệu hiện tại sang thư mục mới khi thay đổi đường dẫn")
        self.chk_migrate.setChecked(True)

        form.addRow("1. Thư mục CSDL SQLite (.db):", self._dir_picker_row(self.inp_data_dir))
        form.addRow("2. Thư mục Xuất Hoá đơn Excel / PDF:", self._dir_picker_row(self.inp_export_dir))
        form.addRow("3. Thư mục Sao lưu Tự động:", self._dir_picker_row(self.inp_backup_dir))
        form.addRow("", self.chk_portable)
        form.addRow("", self.chk_migrate)

        dir_btns = QHBoxLayout()
        btn_apply_dirs = QPushButton("Áp dụng & Lưu Cấu hình Thư mục")
        btn_apply_dirs.setProperty("variant", "primary")
        btn_apply_dirs.clicked.connect(self._apply_directory_settings)

        btn_portable_quick = QPushButton("Đặt nhanh cạnh file .EXE (Portable 1-Click)")
        btn_portable_quick.setProperty("variant", "warning")
        btn_portable_quick.clicked.connect(self._set_portable_quick)

        dir_btns.addWidget(btn_apply_dirs)
        dir_btns.addWidget(btn_portable_quick)
        dir_btns.addStretch()
        form.addRow("", dir_btns)
        lay.addWidget(grp_dirs)

        grp_bk = QGroupBox("Quản lý Bản Sao lưu An toàn (SQLite Online Backup)")
        bk_lay = QVBoxLayout(grp_bk)

        bk_bar = QHBoxLayout()
        btn_bk_now = QPushButton("+ Sao lưu Dữ liệu Ngay lập tức")
        btn_bk_now.setProperty("variant", "success")
        btn_bk_now.clicked.connect(self._backup_now)

        btn_restore_sel = QPushButton("Khôi phục từ Bản đang chọn")
        btn_restore_sel.setProperty("variant", "danger")
        btn_restore_sel.clicked.connect(self._restore_selected)

        btn_restore_file = QPushButton("Chọn file .db bất kỳ để Khôi phục...")
        btn_restore_file.clicked.connect(self._restore_external_file)

        btn_seed_mock = QPushButton("Nạp Dữ liệu Mẫu (Mock)")
        btn_seed_mock.setProperty("variant", "warning")
        btn_seed_mock.clicked.connect(self._seed_mock_clicked)

        bk_bar.addWidget(btn_bk_now)
        bk_bar.addWidget(btn_restore_sel)
        bk_bar.addWidget(btn_restore_file)
        bk_bar.addWidget(btn_seed_mock)
        bk_bar.addStretch()
        bk_lay.addLayout(bk_bar)

        self.tbl_backups = QTableWidget(0, 4)
        self.tbl_backups.setHorizontalHeaderLabels(["Tên file sao lưu", "Thời điểm tạo", "Dung lượng (KB)", "Đường dẫn đầy đủ"])
        self.tbl_backups.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tbl_backups.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_backups.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        bk_lay.addWidget(self.tbl_backups, 1)
        lay.addWidget(grp_bk, 1)
        return w

    def _dir_picker_row(self, line_edit: QLineEdit) -> QWidget:
        row_w = QWidget()
        h = QHBoxLayout(row_w)
        h.setContentsMargins(0, 0, 0, 0)
        btn_browse = QPushButton("Chọn thư mục...")
        btn_browse.clicked.connect(lambda: self._browse_into(line_edit))
        btn_open = QPushButton("Mở thư mục")
        btn_open.clicked.connect(lambda: open_path_in_os(Path(line_edit.text().strip() or ".")))
        h.addWidget(line_edit, 1)
        h.addWidget(btn_browse)
        h.addWidget(btn_open)
        return row_w

    # ==================== TAB 3: BÁO CÁO LÃI LỖ ====================
    def _build_report_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        bar = QHBoxLayout()
        self.inp_from = QLineEdit(datetime.now().strftime("%Y-%m-01"))
        self.inp_to = QLineEdit(datetime.now().strftime("%Y-%m-%d"))
        btn_calc = QPushButton("Xem Báo cáo")
        btn_calc.setProperty("variant", "primary")
        btn_calc.clicked.connect(self._load_report)

        btn_exp_rep = QPushButton("Xuất Sổ Doanh thu & Báo cáo Lãi lỗ ra Excel (.xlsx)")
        btn_exp_rep.setProperty("variant", "success")
        btn_exp_rep.clicked.connect(self._export_report_excel)

        bar.addWidget(QLabel("Từ ngày (YYYY-MM-DD):"))
        bar.addWidget(self.inp_from)
        bar.addWidget(QLabel("Đến ngày:"))
        bar.addWidget(self.inp_to)
        bar.addWidget(btn_calc)
        bar.addWidget(btn_exp_rep)
        bar.addStretch()
        lay.addLayout(bar)

        self.tbl_report = QTableWidget(0, 2)
        self.tbl_report.setHorizontalHeaderLabels(["Chỉ tiêu Tài chính & Hoạt động Kinh doanh", "Giá trị (VNĐ)"])
        self.tbl_report.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_report.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_report.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.tbl_report, 1)
        return w

    # ==================== XỬ LÝ NGHIỆP VỤ ====================
    def _scan_printers(self) -> None:
        cur = self.cmb_printer.currentData() or ""
        self.cmb_printer.clear()
        self.cmb_printer.addItem("-- Hỏi chọn máy in khi in (Mặc định hệ điều hành) --", "")
        for p_info in QPrinterInfo.availablePrinters():
            pname = p_info.printerName()
            self.cmb_printer.addItem(pname, pname)
            if pname == cur:
                self.cmb_printer.setCurrentIndex(self.cmb_printer.count() - 1)

    def refresh_data(self) -> None:
        self._scan_printers()
        shop = get_shop_settings()
        self.inp_shop_name.setText(shop.get("shop_name", "Thành Lương Mobile"))
        self.inp_slogan.setText(shop.get("slogan", ""))
        self.inp_phone_1.setText(shop.get("phone_primary", ""))
        self.inp_phone_2.setText(shop.get("phone_secondary", ""))
        self.inp_address.setText(shop.get("address", ""))
        self.inp_email.setText(shop.get("email", ""))
        self.inp_tax.setText(shop.get("tax_code", ""))
        self.inp_footer.setText(shop.get("invoice_footer", ""))
        self.txt_warranty.setPlainText(shop.get("warranty_policy", ""))
        self.chk_show_qr.setChecked(bool(shop.get("show_qr_on_invoice", 1)))
        self.chk_auto_backup.setChecked(bool(shop.get("auto_backup_on_exit", 1)))
        self.spn_max_bk.setValue(int(shop.get("max_backup_files", 30) or 30))
        self.spn_margin_warn.setValue(int(float(shop.get("min_margin_warn_pct", 10) or 10)))

        for i in range(self.cmb_paper_default.count()):
            if self.cmb_paper_default.itemData(i) == shop.get("default_paper_size", "A5"):
                self.cmb_paper_default.setCurrentIndex(i)
                break
        for i in range(self.cmb_printer.count()):
            if self.cmb_printer.itemData(i) == shop.get("default_printer_name", ""):
                self.cmb_printer.setCurrentIndex(i)
                break

        cfg = PathManager.load()
        self.inp_data_dir.setText(cfg.data_dir)
        self.inp_export_dir.setText(cfg.export_dir)
        self.inp_backup_dir.setText(cfg.backup_dir)
        self.chk_portable.setChecked(cfg.portable_mode)

        self._load_backups_list()
        self._load_report()

    def _save_shop_settings(self) -> None:
        try:
            update_shop_settings(
                {
                    "shop_name": self.inp_shop_name.text(),
                    "slogan": self.inp_slogan.text(),
                    "phone_primary": self.inp_phone_1.text(),
                    "phone_secondary": self.inp_phone_2.text(),
                    "address": self.inp_address.text(),
                    "email": self.inp_email.text(),
                    "tax_code": self.inp_tax.text(),
                    "invoice_footer": self.inp_footer.text(),
                    "warranty_policy": self.txt_warranty.toPlainText(),
                    "default_paper_size": self.cmb_paper_default.currentData(),
                    "default_printer_name": self.cmb_printer.currentData() or "",
                    "show_qr_on_invoice": self.chk_show_qr.isChecked(),
                    "min_margin_warn_pct": self.spn_margin_warn.value(),
                    "auto_backup_on_exit": self.chk_auto_backup.isChecked(),
                    "max_backup_files": self.spn_max_bk.value(),
                }
            )
            if self.on_settings_saved:
                self.on_settings_saved()
            show_info(self, "Đã lưu Cài đặt", "Đã cập nhật thông tin cửa hàng, số điện thoại và máy in!")
        except Exception as exc:
            show_error(self, "Lỗi lưu cài đặt", str(exc))

    def _browse_into(self, target_input: QLineEdit) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu trữ", target_input.text().strip())
        if chosen:
            target_input.setText(chosen)

    def _apply_directory_settings(self) -> None:
        try:
            new_cfg = PathManager.update_paths(
                new_data_dir=self.inp_data_dir.text(),
                new_export_dir=self.inp_export_dir.text(),
                new_backup_dir=self.inp_backup_dir.text(),
                portable_mode=self.chk_portable.isChecked(),
                migrate_existing_data=self.chk_migrate.isChecked(),
            )
            init_db(new_cfg.db_file_path)
            self.refresh_data()
            if self.on_settings_saved:
                self.on_settings_saved()
            show_info(
                self,
                "Đã cập nhật Thư mục Lưu trữ",
                f"Hệ thống đã trỏ tới:\n- CSDL: {new_cfg.db_file_path}\n- Xuất file: {new_cfg.export_path}\n- Sao lưu: {new_cfg.backup_path}",
            )
        except Exception as exc:
            show_error(self, "Lỗi đổi thư mục", str(exc))

    def _set_portable_quick(self) -> None:
        try:
            new_cfg = PathManager.set_portable_near_exe(migrate_existing_data=True)
            init_db(new_cfg.db_file_path)
            self.refresh_data()
            if self.on_settings_saved:
                self.on_settings_saved()
            show_info(self, "Đã bật Chế độ Portable", f"Dữ liệu được đặt ngay cạnh ứng dụng tại:\n{new_cfg.data_path.parent}")
        except Exception as exc:
            show_error(self, "Lỗi", str(exc))

    def _load_backups_list(self) -> None:
        bks = list_backups()
        self.tbl_backups.setRowCount(len(bks))
        for i, b in enumerate(bks):
            self.tbl_backups.setItem(i, 0, QTableWidgetItem(b["filename"]))
            self.tbl_backups.setItem(i, 1, QTableWidgetItem(b["created_at"]))
            self.tbl_backups.setItem(i, 2, QTableWidgetItem(f"{b['size_kb']} KB"))
            self.tbl_backups.setItem(i, 3, QTableWidgetItem(b["path"]))

    def _backup_now(self) -> None:
        try:
            out = backup_database_now()
            self._load_backups_list()
            show_info(self, "Sao lưu thành công", f"Đã tạo bản sao lưu an toàn tại:\n{out}")
        except Exception as exc:
            show_error(self, "Lỗi sao lưu", str(exc))

    def _restore_selected(self) -> None:
        row = self.tbl_backups.currentRow()
        if row < 0:
            show_info(self, "Chọn bản sao lưu", "Vui lòng chọn 1 dòng bản sao lưu trên bảng.")
            return
        fp = Path(self.tbl_backups.item(row, 3).text())
        self._confirm_and_restore(fp)

    def _restore_external_file(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Chọn tệp sao lưu SQLite (.db)", "", "SQLite Database (*.db)")
        if fp:
            self._confirm_and_restore(Path(fp))

    def _seed_mock_clicked(self) -> None:
        from app.database.mock_data import seed_mock_data

        res = seed_mock_data(force=False)
        self.refresh_data()
        if self.on_settings_saved:
            self.on_settings_saved()
        if res.get("skipped"):
            show_info(self, "Đã có dữ liệu", "Kho hiện đã có sẵn sản phẩm nên bỏ qua nạp trùng để bảo vệ dữ liệu của bạn.")
        else:
            show_info(self, "Đã nạp Dữ liệu Mẫu", "Đã nạp đầy đủ sản phẩm, IMEI, ngân hàng VietQR, hoá đơn nhập/xuất, dự án thiết kế & phiếu sửa chữa mẫu!")

    def _confirm_and_restore(self, file_path: Path) -> None:
        if ask_confirm(
            self,
            "Xác nhận Khôi phục Dữ liệu",
            f"Hệ thống sẽ tự sao lưu dữ liệu hiện tại trước rồi khôi phục từ:\n{file_path}\nBạn chắc chắn tiếp tục?",
        ):
            try:
                restore_database(file_path)
                self.refresh_data()
                if self.on_settings_saved:
                    self.on_settings_saved()
                show_info(self, "Khôi phục thành công", "Dữ liệu đã được khôi phục nguyên vẹn!")
            except Exception as exc:
                show_error(self, "Lỗi khôi phục", str(exc))

    def _load_report(self) -> None:
        rep = get_business_report(self.inp_from.text().strip(), self.inp_to.text().strip())
        rows = [
            ("Số lượng Hoá đơn Xuất hoàn tất", f"{rep['invoice_count']} đơn"),
            ("1. Doanh thu Bán hàng hoá (Điện thoại, Linh kiện, Đồ điện tử)", format_vnd(rep["goods_revenue"])),
            ("2. Doanh thu Tiền Thiết kế, Lắp đặt & Sửa chữa", format_vnd(rep["design_service_revenue"])),
            ("3. Chiết khấu / Giảm giá cho khách", f"-{format_vnd(rep['total_discount'])}"),
            ("4. TỔNG DOANH THU THUẦN", format_vnd(rep["net_revenue"])),
            ("5. Tổng Giá vốn đầu vào hàng đã xuất", format_vnd(rep["cogs"])),
            ("6. LỢI NHUẬN GỘP (4 - 5)", format_vnd(rep["gross_profit"])),
            ("7. Thu nhập khác ngoài bán hàng", format_vnd(rep["other_income"])),
            ("8. Chi phí vận hành cửa hàng (Mặt bằng, Điện nước, Ship...)", format_vnd(rep["operating_expense"])),
            ("9. LỢI NHUẬN RÒNG BỎ TÚI (6 + 7 - 8)", format_vnd(rep["net_profit"])),
            ("Tổng Giá trị Vốn Tồn kho hiện tại", format_vnd(rep["inventory_value"])),
            ("Tổng Công nợ Khách còn nợ quán (Phải thu)", format_vnd(rep["customer_receivable"])),
            ("Tổng Công nợ Quán còn nợ NCC (Phải trả)", format_vnd(rep["supplier_payable"])),
        ]
        self.tbl_report.setRowCount(len(rows))
        for i, (k, v) in enumerate(rows):
            self.tbl_report.setItem(i, 0, QTableWidgetItem(k))
            self.tbl_report.setItem(i, 1, QTableWidgetItem(v))

    def _export_report_excel(self) -> None:
        d1, d2 = self.inp_from.text().strip(), self.inp_to.text().strip()
        try:
            summary = get_business_report(d1, d2)
            sales = list_sales_invoices(date_from=d1, date_to=d2, include_cancelled=False)
            cash = list_cashbook_transactions(date_from=d1, date_to=d2)
            shop = get_shop_settings()
            out = export_business_report_excel(summary, sales, cash, shop, d1, d2)
            show_info(self, "Đã xuất Báo cáo Excel", f"Báo cáo Lãi lỗ & Sổ Doanh thu đã lưu tại:\n{out}")
            open_path_in_os(out.parent)
        except Exception as exc:
            show_error(self, "Lỗi xuất báo cáo", str(exc))

"""Màn hình Báo cáo Kinh doanh, Cài đặt Cửa hàng Thành Lương Mobile (SĐT, Máy in) & Cài đặt Thư mục Lưu trữ (.EXE)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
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

from app.ui.widgets.number_inputs import install_phone_format
from app.services.printer_service import describe_printer, print_test_page, probe_printer
from app.services.schedule_service import backup_to_destination, get_schedule, save_schedule
from app.ui.widgets.backup_schedule import BackupScheduleForm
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
from app.ui.widgets.date_filter import DateFilter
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
        self.tabs.addTab(self._build_settings_shop_tab(), "Cửa hàng và máy in")
        self.tabs.addTab(self._build_storage_exe_tab(), "Lưu trữ và sao lưu")
        self.tabs.addTab(self._build_report_tab(), "Báo cáo lãi lỗ")
        root.addWidget(self.tabs)

    # ==================== TAB 1: CÀI ĐẶT CỬA HÀNG & MÁY IN ====================
    def _build_settings_shop_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)

        grp_shop = QGroupBox("Thông tin cửa hàng")
        f1 = QFormLayout(grp_shop)
        self.inp_shop_name = QLineEdit()
        self.inp_slogan = QLineEdit()
        self.inp_phone_1 = QLineEdit()
        install_phone_format(self.inp_phone_1)
        self.inp_phone_1.setPlaceholderText("")
        self.inp_phone_2 = QLineEdit()
        install_phone_format(self.inp_phone_2)
        self.inp_phone_2.setPlaceholderText("")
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

        grp_print = QGroupBox("Máy in và cảnh báo")
        grp_print.setMaximumWidth(420)
        f2 = QFormLayout(grp_print)

        self.cmb_printer = QComboBox()
        btn_reload_printers = QPushButton("Quét máy in")
        btn_reload_printers.clicked.connect(self._scan_printers)

        self.cmb_paper_default = QComboBox()
        for ps in PAPER_SIZES:
            self.cmb_paper_default.addItem(f"Khổ giấy: {ps}", ps)

        self.chk_show_qr = QCheckBox("In mã QR lên hoá đơn")
        self.chk_auto_backup = QCheckBox("Tự sao lưu khi đóng")
        self.spn_max_bk = QSpinBox()
        self.spn_max_bk.setRange(5, 365)
        self.spn_margin_warn = QSpinBox()
        self.spn_margin_warn.setRange(1, 90)
        self.spn_margin_warn.setSuffix(" %")

        btn_save_cfg = QPushButton("Lưu cài đặt")
        btn_save_cfg.setProperty("variant", "primary")
        btn_save_cfg.clicked.connect(self._save_shop_settings)

        f2.addRow("Máy in mặc định:", self.cmb_printer)
        btn_check_printer = QPushButton("Kiểm tra")
        btn_check_printer.setProperty("variant", "primary")
        btn_check_printer.clicked.connect(self._check_printer)
        btn_test_print = QPushButton("In thử")
        btn_test_print.clicked.connect(self._test_print)
        printer_buttons = QHBoxLayout()
        printer_buttons.addWidget(btn_reload_printers)
        printer_buttons.addWidget(btn_check_printer)
        printer_buttons.addWidget(btn_test_print)
        self.lbl_printer_info = QLabel("")
        self.lbl_printer_info.setWordWrap(True)
        self.lbl_printer_info.setVisible(False)
        f2.addRow("", printer_buttons)
        f2.addRow(self.lbl_printer_info)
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

        grp_dirs = QGroupBox("Thư mục lưu trữ")
        form = QFormLayout(grp_dirs)

        self.inp_data_dir = QLineEdit()
        self.inp_export_dir = QLineEdit()
        self.inp_backup_dir = QLineEdit()
        self.chk_portable = QCheckBox("Lưu cạnh ứng dụng (Portable)")
        self.chk_migrate = QCheckBox("Chép dữ liệu sang thư mục mới")
        self.chk_migrate.setChecked(True)

        form.addRow("Dữ liệu:", self._dir_picker_row(self.inp_data_dir))
        form.addRow("Xuất file:", self._dir_picker_row(self.inp_export_dir))
        form.addRow("Sao lưu:", self._dir_picker_row(self.inp_backup_dir))
        form.addRow("", self.chk_portable)
        form.addRow("", self.chk_migrate)

        dir_btns = QHBoxLayout()
        btn_apply_dirs = QPushButton("Lưu thư mục")
        btn_apply_dirs.setProperty("variant", "primary")
        btn_apply_dirs.clicked.connect(self._apply_directory_settings)

        btn_portable_quick = QPushButton("Bật Portable")
        btn_portable_quick.setProperty("variant", "warning")
        btn_portable_quick.clicked.connect(self._set_portable_quick)

        dir_btns.addWidget(btn_apply_dirs)
        dir_btns.addWidget(btn_portable_quick)
        dir_btns.addStretch()
        form.addRow("", dir_btns)
        lay.addWidget(grp_dirs)

        grp_plan = QGroupBox("Hẹn lịch sao lưu")
        plan_lay = QVBoxLayout(grp_plan)
        self.schedule_form = BackupScheduleForm()
        plan_lay.addWidget(self.schedule_form)
        plan_bar = QHBoxLayout()
        btn_plan_save = QPushButton("Lưu lịch")
        btn_plan_save.setProperty("variant", "primary")
        btn_plan_save.clicked.connect(self._save_schedule)
        btn_plan_test = QPushButton("Sao lưu thử")
        btn_plan_test.clicked.connect(self._test_schedule_backup)
        self.lbl_plan_status = QLabel("")
        self.lbl_plan_status.setWordWrap(True)
        plan_bar.addWidget(btn_plan_save)
        plan_bar.addWidget(btn_plan_test)
        plan_bar.addWidget(self.lbl_plan_status, 1)
        plan_lay.addLayout(plan_bar)
        lay.addWidget(grp_plan)

        grp_bk = QGroupBox("Bản sao lưu")
        bk_lay = QVBoxLayout(grp_bk)

        bk_bar = QHBoxLayout()
        btn_bk_now = QPushButton("Sao lưu ngay")
        btn_bk_now.setProperty("variant", "success")
        btn_bk_now.clicked.connect(self._backup_now)

        btn_restore_sel = QPushButton("Khôi phục bản chọn")
        btn_restore_sel.setProperty("variant", "danger")
        btn_restore_sel.clicked.connect(self._restore_selected)

        btn_restore_file = QPushButton("Khôi phục từ file")
        btn_restore_file.clicked.connect(self._restore_external_file)

        bk_bar.addWidget(btn_bk_now)
        bk_bar.addWidget(btn_restore_sel)
        bk_bar.addWidget(btn_restore_file)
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

    def _show_schedule_status(self) -> None:
        plan = get_schedule()
        text = f"Gần nhất — tuần: {plan['weekly_last'] or 'chưa'} | tháng: {plan['monthly_last'] or 'chưa'}"
        if plan["backup_error"]:
            text += f"\nLỗi: {plan['backup_error']}"
        self.lbl_plan_status.setText(text)

    def _save_schedule(self) -> None:
        try:
            save_schedule(self.schedule_form.values())
        except Exception as exc:
            show_error(self, "Chưa lưu được lịch", str(exc))
            return
        self.schedule_form.load()
        self._show_schedule_status()
        show_info(self, "Đã lưu lịch", "Hệ thống sẽ tự sao lưu theo lịch khi ứng dụng đang mở.")

    def _test_schedule_backup(self) -> None:
        try:
            save_schedule(self.schedule_form.values())
            out = backup_to_destination("weekly")
        except Exception as exc:
            show_error(self, "Sao lưu thử thất bại", str(exc))
            return
        show_info(self, "Sao lưu thử thành công", f"Đã lưu tại:\n{out}")

    def _dir_picker_row(self, line_edit: QLineEdit) -> QWidget:
        row_w = QWidget()
        h = QHBoxLayout(row_w)
        h.setContentsMargins(0, 0, 0, 0)
        btn_browse = QPushButton("Chọn")
        btn_browse.clicked.connect(lambda: self._browse_into(line_edit))
        btn_open = QPushButton("Mở")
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
        self.date_filter = DateFilter(default="MONTH", allow_all=False)
        self.date_filter.changed.connect(self._load_report)
        btn_calc = QPushButton("Xem")
        btn_calc.setProperty("variant", "primary")
        btn_calc.clicked.connect(self._load_report)

        btn_exp_rep = QPushButton("Xuất Excel")
        btn_exp_rep.setProperty("variant", "success")
        btn_exp_rep.clicked.connect(self._export_report_excel)

        bar.addWidget(self.date_filter)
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

    def _show_printer_info(self, text: str, ok: bool) -> None:
        background, color = ("#ecfdf5", "#065f46") if ok else ("#fef2f2", "#991b1b")
        self.lbl_printer_info.setStyleSheet(f"background:{background}; color:{color}; padding:8px; border-radius:6px;")
        self.lbl_printer_info.setText(text)
        self.lbl_printer_info.setVisible(True)

    def _check_printer(self) -> Optional[Dict[str, Any]]:
        """Đọc thông tin máy in đang chọn rồi lưu luôn máy in và khổ giấy tương ứng."""
        info = probe_printer(self.cmb_printer.currentData() or "")
        if not info:
            self._show_printer_info(
                "Không tìm thấy máy in. Hãy bật máy, cắm dây, cài driver và thêm máy in trong hệ điều hành, "
                "sau đó bấm 'Quét máy in'.",
                False,
            )
            return None
        index = self.cmb_paper_default.findData(info["paper"])
        if index >= 0:
            self.cmb_paper_default.setCurrentIndex(index)
        update_shop_settings({
            **get_shop_settings(),
            "default_printer_name": self.cmb_printer.currentData() or "",
            "default_paper_size": info["paper"],
        })
        self._show_printer_info(describe_printer(info) + "\nĐã lưu máy in và khổ giấy này.", info["ready"])
        return info

    def _test_print(self) -> None:
        info = self._check_printer()
        if not info:
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(info["name"])
        if print_test_page(printer, info["paper"], get_shop_settings().get("shop_name", "")):
            show_info(
                self,
                "Đã gửi lệnh in thử",
                "Nếu máy in ra đủ chữ và hai vạch sát mép thì kết nối thành công. "
                "Không ra giấy: kiểm tra dây, nguồn và hàng đợi in.",
            )
        else:
            show_error(self, "In thử thất bại", "Không gửi được lệnh in tới máy in.")

    def refresh_data(self) -> None:
        self.schedule_form.load()
        self._show_schedule_status()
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
        rep = get_business_report(*self.date_filter.date_range())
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
        d1, d2 = self.date_filter.date_range()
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

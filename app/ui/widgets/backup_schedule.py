"""Khung nhập lịch sao lưu, dùng chung cho màn thiết lập lần đầu và màn Cài đặt."""

from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTimeEdit,
    QWidget,
)

from app.services.schedule_service import WEEKDAYS, get_schedule, is_same_disk


class BackupScheduleForm(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)

        self.inp_dest = QLineEdit()
        self.inp_dest.textChanged.connect(self._update_warning)
        btn_browse = QPushButton("Chọn")
        btn_browse.setAutoDefault(False)
        btn_browse.clicked.connect(self._browse)
        dest_row = QHBoxLayout()
        dest_row.addWidget(self.inp_dest, 1)
        dest_row.addWidget(btn_browse)

        self.lbl_warning = QLabel("Thư mục này cùng ổ với dữ liệu: hỏng ổ sẽ mất cả hai.")
        self.lbl_warning.setStyleSheet("color:#b45309;")
        self.lbl_warning.setWordWrap(True)

        self.chk_weekly = QCheckBox("Hàng tuần")
        self.cmb_weekday = QComboBox()
        for index, name in enumerate(WEEKDAYS):
            self.cmb_weekday.addItem(name, index)
        self.time_weekly = QTimeEdit()
        self.chk_monthly = QCheckBox("Hàng tháng")
        self.spn_monthday = QSpinBox()
        self.spn_monthday.setRange(1, 28)
        self.spn_monthday.setPrefix("Ngày ")
        self.time_monthly = QTimeEdit()
        for edit in (self.time_weekly, self.time_monthly):
            edit.setDisplayFormat("HH:mm")

        weekly_row = QHBoxLayout()
        weekly_row.addWidget(self.cmb_weekday, 1)
        weekly_row.addWidget(self.time_weekly)
        monthly_row = QHBoxLayout()
        monthly_row.addWidget(self.spn_monthday, 1)
        monthly_row.addWidget(self.time_monthly)

        form.addRow("Thư mục sao lưu (*):", dest_row)
        form.addRow("", self.lbl_warning)
        form.addRow(self.chk_weekly, weekly_row)
        form.addRow(self.chk_monthly, monthly_row)
        self.load()

    def load(self) -> None:
        plan = get_schedule()
        self.inp_dest.setText(plan["backup_dest"])
        self.chk_weekly.setChecked(plan["weekly_enabled"] == "1")
        self.cmb_weekday.setCurrentIndex(int(plan["weekly_day"]))
        self.time_weekly.setTime(QTime.fromString(plan["weekly_time"], "HH:mm"))
        self.chk_monthly.setChecked(plan["monthly_enabled"] == "1")
        self.spn_monthday.setValue(int(plan["monthly_day"]))
        self.time_monthly.setTime(QTime.fromString(plan["monthly_time"], "HH:mm"))
        self._update_warning()

    def values(self) -> Dict[str, str]:
        return {
            "backup_dest": self.inp_dest.text().strip(),
            "weekly_enabled": "1" if self.chk_weekly.isChecked() else "0",
            "weekly_day": str(self.cmb_weekday.currentData()),
            "weekly_time": self.time_weekly.time().toString("HH:mm"),
            "monthly_enabled": "1" if self.chk_monthly.isChecked() else "0",
            "monthly_day": str(self.spn_monthday.value()),
            "monthly_time": self.time_monthly.time().toString("HH:mm"),
        }

    def _update_warning(self) -> None:
        folder = self.inp_dest.text().strip()
        self.lbl_warning.setVisible(bool(folder) and is_same_disk(folder))

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục sao lưu", self.inp_dest.text().strip())
        if folder:
            self.inp_dest.setText(folder)

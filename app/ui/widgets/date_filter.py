"""Bộ lọc thời gian dùng chung: tất cả, hôm nay, theo ngày, tháng, năm hoặc khoảng ngày."""

from __future__ import annotations

from typing import Optional, Tuple

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import QBoxLayout, QComboBox, QDateEdit, QHBoxLayout, QLabel, QVBoxLayout, QWidget

_FORMATS = {"DAY": "dd/MM/yyyy", "MONTH": "MM/yyyy", "YEAR": "yyyy", "RANGE": "dd/MM/yyyy"}


class DateFilter(QWidget):
    changed = Signal()

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        default: str = "ALL",
        allow_all: bool = True,
        vertical: bool = False,
    ) -> None:
        super().__init__(parent)
        lay: QBoxLayout = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.cmb_mode = QComboBox()
        modes = [
            ("Tất cả thời gian", "ALL"),
            ("Hôm nay", "TODAY"),
            ("Theo ngày", "DAY"),
            ("Theo tháng", "MONTH"),
            ("Theo năm", "YEAR"),
            ("Khoảng ngày", "RANGE"),
        ]
        for label, key in modes:
            if allow_all or key != "ALL":
                self.cmb_mode.addItem(label, key)

        self.dt_from = QDateEdit(QDate.currentDate())
        self.lbl_to = QLabel("đến")
        self.dt_to = QDateEdit(QDate.currentDate())
        for edit in (self.dt_from, self.dt_to):
            edit.setCalendarPopup(True)
            edit.setMinimumWidth(125)

        for widget in (self.cmb_mode, self.dt_from, self.lbl_to, self.dt_to):
            lay.addWidget(widget)

        self.cmb_mode.setCurrentIndex(max(0, self.cmb_mode.findData(default)))
        self._apply_mode()
        self.cmb_mode.currentIndexChanged.connect(self._on_mode_changed)
        self.dt_from.dateChanged.connect(self.changed)
        self.dt_to.dateChanged.connect(self.changed)

    def _apply_mode(self) -> None:
        mode = self.cmb_mode.currentData()
        self.dt_from.setVisible(mode in _FORMATS)
        self.lbl_to.setVisible(mode == "RANGE")
        self.dt_to.setVisible(mode == "RANGE")
        if mode in _FORMATS:
            self.dt_from.setDisplayFormat(_FORMATS[mode])
        self.dt_to.setDisplayFormat(_FORMATS["RANGE"])

    def _on_mode_changed(self) -> None:
        self._apply_mode()
        self.changed.emit()

    def describe(self) -> str:
        """Mô tả khoảng thời gian đang lọc (ghi vào file xuất)."""
        start, end = self.date_range()
        if not start:
            return "Tất cả thời gian"
        show = lambda iso: QDate.fromString(iso, "yyyy-MM-dd").toString("dd/MM/yyyy")
        return f"Ngày {show(start)}" if start == end else f"Từ {show(start)} đến {show(end)}"

    def date_range(self) -> Tuple[str, str]:
        """Trả về (từ ngày, đến ngày) dạng YYYY-MM-DD; chuỗi rỗng nghĩa là không giới hạn."""
        mode = self.cmb_mode.currentData()
        if mode == "ALL":
            return "", ""
        d = self.dt_from.date()
        if mode == "TODAY":
            start = end = QDate.currentDate()
        elif mode == "MONTH":
            start = QDate(d.year(), d.month(), 1)
            end = QDate(d.year(), d.month(), d.daysInMonth())
        elif mode == "YEAR":
            start, end = QDate(d.year(), 1, 1), QDate(d.year(), 12, 31)
        elif mode == "RANGE":
            start, end = d, self.dt_to.date()
            if start > end:
                start, end = end, start
        else:
            start = end = d
        return start.toString("yyyy-MM-dd"), end.toString("yyyy-MM-dd")

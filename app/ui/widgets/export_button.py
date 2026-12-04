"""Nút 'Xuất Excel' dùng chung: xuất đúng những gì bảng đang hiển thị (theo tìm kiếm và bộ lọc)."""

from __future__ import annotations

from typing import Any, Callable, List, Optional, Tuple

from PySide6.QtWidgets import QPushButton, QTableWidget

from app.services.settings_service import get_shop_settings
from app.ui.theme import open_path_in_os, show_error, show_info
from app.utils.excel_engine import export_table_excel

Sheet = Tuple[str, List[str], List[List[Any]]]
_ACTION_COLUMNS = {"Chọn", "Xoá"}


def table_sheet(table: QTableWidget, name: str = "Danh sách") -> Sheet:
    """Đọc bảng, bỏ cột ẩn (ID, giá vốn đang ẩn) và cột nút bấm."""
    columns, headers = [], []
    for col in range(table.columnCount()):
        header = table.horizontalHeaderItem(col)
        label = header.text() if header else ""
        if table.isColumnHidden(col) or label in _ACTION_COLUMNS:
            continue
        columns.append(col)
        headers.append(label)
    rows = []
    for row in range(table.rowCount()):
        items = [table.item(row, col) for col in columns]
        rows.append([item.text() if item else "" for item in items])
    return name, headers, rows


class ExportButton(QPushButton):
    def __init__(
        self,
        table: QTableWidget,
        title: str,
        text: str = "Xuất Excel",
        note: Optional[Callable[[], str]] = None,
        extra: Optional[Callable[[], Sheet]] = None,
    ) -> None:
        super().__init__(text)
        self.table = table
        self.title = title
        self.note = note
        self.extra = extra
        self.setAutoDefault(False)
        self.clicked.connect(self._export)

    def _export(self) -> None:
        if self.table.rowCount() == 0:
            show_info(self.window(), "Chưa có dữ liệu", "Danh sách đang trống, không có gì để xuất.")
            return
        try:
            sheets = [table_sheet(self.table)]
            if self.extra:
                sheets.append(self.extra())
            shop = get_shop_settings()
            out = export_table_excel(
                self.title, sheets, shop.get("shop_name") or "Thành Lương Mobile", self.note() if self.note else ""
            )
        except Exception as exc:
            show_error(self.window(), "Lỗi xuất Excel", str(exc))
            return
        show_info(self.window(), "Đã xuất Excel", f"Đã lưu tại:\n{out}")
        open_path_in_os(out.parent)

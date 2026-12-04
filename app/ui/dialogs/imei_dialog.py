"""Sửa thông tin một máy đang trong kho theo IMEI / Serial."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget

from app.ui.widgets.suggest import attach_suggestions
from app.services.product_service import update_imei
from app.ui.theme import make_money_spinbox, show_error


class ImeiDialog(QDialog):
    def __init__(self, imei: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.imei = imei
        self.setWindowTitle(f"Sửa máy: {imei['product_name']}")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)

        self.inp_imei = QLineEdit(imei["imei_1"])
        self.inp_color = QLineEdit(imei["color"])
        attach_suggestions(self.inp_color, "imei_color")
        self.inp_storage = QLineEdit(imei["storage"])
        attach_suggestions(self.inp_storage, "imei_storage")
        self.inp_condition = QLineEdit(imei["condition_grade"])
        attach_suggestions(self.inp_condition, "imei_condition")
        self.spn_battery = QSpinBox()
        self.spn_battery.setRange(0, 100)
        self.spn_battery.setSuffix(" %")
        self.spn_battery.setValue(int(imei["battery_health"]))
        self.spn_price = make_money_spinbox()
        self.spn_price.setValue(float(imei["sell_price_suggest"] or 0))
        self.spn_warranty = QSpinBox()
        self.spn_warranty.setRange(0, 120)
        self.spn_warranty.setSuffix(" tháng")
        self.spn_warranty.setValue(int(imei["warranty_months"]))
        self.inp_notes = QLineEdit(imei["notes"])
        attach_suggestions(self.inp_notes, "imei_note")
        for label, widget in (
            ("IMEI / Serial (*):", self.inp_imei),
            ("Màu:", self.inp_color),
            ("Dung lượng:", self.inp_storage),
            ("Tình trạng:", self.inp_condition),
            ("Pin:", self.spn_battery),
            ("Giá bán gợi ý:", self.spn_price),
            ("Bảo hành:", self.spn_warranty),
            ("Ghi chú:", self.inp_notes),
        ):
            form.addRow(label, widget)

        buttons = QHBoxLayout()
        btn_cancel = QPushButton("Huỷ")
        btn_cancel.setAutoDefault(False)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Lưu")
        btn_save.setProperty("variant", "primary")
        btn_save.setDefault(True)
        btn_save.clicked.connect(self._save)
        buttons.addStretch()
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_save)
        lay.addLayout(buttons)

    def _save(self) -> None:
        try:
            update_imei(
                self.imei["id"],
                {
                    "imei_1": self.inp_imei.text(),
                    "color": self.inp_color.text(),
                    "storage": self.inp_storage.text(),
                    "condition_grade": self.inp_condition.text(),
                    "battery_health": self.spn_battery.value(),
                    "sell_price_suggest": self.spn_price.value(),
                    "warranty_months": self.spn_warranty.value(),
                    "notes": self.inp_notes.text(),
                },
            )
        except Exception as exc:
            show_error(self, "Không lưu được", str(exc))
            return
        self.accept()

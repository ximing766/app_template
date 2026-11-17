#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pressure calculator dialog for FSR sensor arrays.

Converts a weight (g) applied over a contact area (cm²) into pressure (kPa):

    kPa = (m[g] * 1e-3 * 9.80665) / (A[cm²] * 1e-4) / 1000

Used by ``pages/pressure_page.py`` from the header ``KPa`` button, but it can
also be run standalone:  python pages/pressure_calc_window.py
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QDialog, QDoubleSpinBox, QFrame,
    QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget,
)

GRAVITY = 9.80665


def calc_kpa(weight_g: float, area_cm2: float) -> float:
    """Return pressure in kPa for ``weight_g`` spread over ``area_cm2``."""
    return (weight_g * 1e-3 * GRAVITY) / (area_cm2 * 1e-4) / 1000.0


_THEMES = {
    False: {
        "card":         "#2b323b",
        "border":       "rgba(255,255,255,0.14)",
        "text":         "#e8ecf0",
        "muted":        "#9aa3b0",
        "field":        "#22272f",
        "field_border": "rgba(255,255,255,0.12)",
        "accent":       "#5aa9ff",
        "result_bg":    "rgba(90,169,255,0.12)",
        "hover":        "rgba(255,255,255,0.10)",
        "shadow":       QColor(0, 0, 0, 140),
    },
    True: {
        "card":         "#ffffff",
        "border":       "rgba(0,0,0,0.10)",
        "text":         "#2c3e50",
        "muted":        "#6b7280",
        "field":        "#f4f6f9",
        "field_border": "rgba(0,0,0,0.12)",
        "accent":       "#2f6fd0",
        "result_bg":    "rgba(47,111,208,0.08)",
        "hover":        "rgba(0,0,0,0.06)",
        "shadow":       QColor(0, 0, 0, 60),
    },
}

_SHADOW_MARGIN = 14


class PressureCalcDialog(QDialog):
    """Frameless, theme-aware popup that converts weight/area into kPa."""

    def __init__(self, parent: "QWidget | None" = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pressure Calculator")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(False)
        self.setFixedWidth(356)

        self._is_light = False
        self._drag_offset: "QPoint | None" = None

        self._build_ui()
        self.apply_theme(False)

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            _SHADOW_MARGIN, _SHADOW_MARGIN, _SHADOW_MARGIN, _SHADOW_MARGIN
        )

        self._card = QFrame(self)
        self._card.setObjectName("pc_card")
        outer.addWidget(self._card)

        self._shadow = QGraphicsDropShadowEffect(self._card)
        self._shadow.setBlurRadius(30)
        self._shadow.setOffset(0, 6)
        self._card.setGraphicsEffect(self._shadow)

        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(18, 12, 18, 16)
        layout.setSpacing(10)

        # Title row
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        self._title_lbl = QLabel("Pressure Calculator", self._card)
        self._title_lbl.setObjectName("pc_title")
        title_row.addWidget(self._title_lbl)
        title_row.addStretch(1)
        self._close_btn = QPushButton("\u2715", self._card)
        self._close_btn.setObjectName("pc_close")
        self._close_btn.setFixedSize(24, 24)
        self._close_btn.setCursor(Qt.PointingHandCursor)
        self._close_btn.setToolTip("Close")
        self._close_btn.clicked.connect(self.close)
        title_row.addWidget(self._close_btn)
        layout.addLayout(title_row)

        self._hint_lbl = QLabel("Weight and contact area \u2192 pressure", self._card)
        self._hint_lbl.setObjectName("pc_hint")
        layout.addWidget(self._hint_lbl)

        # Inputs
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)

        self._weight_lbl = QLabel("Weight", self._card)
        self._weight_lbl.setObjectName("pc_field_label")
        self._spin_weight = self._make_spin(" g", 0.0, 100000.0, 1000.0, 10.0)
        grid.addWidget(self._weight_lbl, 0, 0)
        grid.addWidget(self._spin_weight, 0, 1)

        self._area_lbl = QLabel("Contact area", self._card)
        self._area_lbl.setObjectName("pc_field_label")
        self._spin_area = self._make_spin(" cm\u00b2", 0.1, 10000.0, 46.5, 1.0)
        grid.addWidget(self._area_lbl, 1, 0)
        grid.addWidget(self._spin_area, 1, 1)
        layout.addLayout(grid)

        # Divider
        divider = QFrame(self._card)
        divider.setObjectName("pc_divider")
        divider.setFixedHeight(1)
        divider.setFrameShape(QFrame.NoFrame)
        layout.addWidget(divider)

        # Result block
        self._result_frame = QFrame(self._card)
        self._result_frame.setObjectName("pc_result")
        rl = QVBoxLayout(self._result_frame)
        rl.setContentsMargins(14, 10, 14, 12)
        rl.setSpacing(2)
        self._caption_lbl = QLabel("PRESSURE", self._result_frame)
        self._caption_lbl.setObjectName("pc_caption")
        rl.addWidget(self._caption_lbl)
        self._value_lbl = QLabel(self._result_frame)
        self._value_lbl.setObjectName("pc_value")
        self._value_lbl.setTextFormat(Qt.RichText)
        rl.addWidget(self._value_lbl)
        layout.addWidget(self._result_frame)

        self._formula_lbl = QLabel("kPa = m \u00d7 9.80665 / A", self._card)
        self._formula_lbl.setObjectName("pc_hint")
        self._formula_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self._formula_lbl)

        self._spin_weight.valueChanged.connect(self._update)
        self._spin_area.valueChanged.connect(self._update)

    def _make_spin(
        self, suffix: str, minimum: float, maximum: float,
        value: float, step: float,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox(self._card)
        spin.setObjectName("pc_spin")
        spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        spin.setSuffix(suffix)
        spin.setRange(minimum, maximum)
        spin.setDecimals(1)
        spin.setSingleStep(step)
        spin.setValue(value)
        spin.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        spin.setMinimumHeight(32)
        spin.setToolTip("Type a value, scroll the wheel or use arrow keys")
        return spin

    # ── behaviour ────────────────────────────────────────────────────────────

    def _update(self) -> None:
        kpa = calc_kpa(self._spin_weight.value(), self._spin_area.value())
        t = _THEMES[self._is_light]
        val = f"{kpa:,.4f}" if kpa >= 1000 else f"{kpa:.4f}"
        self._value_lbl.setText(
            f'<span style="font-size:26px;font-weight:700;color:{t["accent"]};">'
            f'{val}</span>'
            f'<span style="font-size:12px;color:{t["muted"]};">&nbsp;&nbsp;kPa</span>'
        )

    def apply_theme(self, is_light: bool) -> None:
        """Restyle for the current page theme."""
        self._is_light = bool(is_light)
        t = _THEMES[self._is_light]
        self._shadow.setColor(t["shadow"])
        self.setStyleSheet(f"""
            QDialog {{ background: transparent; }}
            #pc_card {{
                background-color: {t['card']};
                border: 1px solid {t['border']};
                border-radius: 12px;
            }}
            QLabel#pc_title {{
                color: {t['text']}; font-size: 14px; font-weight: 600;
                background: transparent;
            }}
            QLabel#pc_hint {{
                color: {t['muted']}; font-size: 11px; background: transparent;
            }}
            QLabel#pc_field_label {{
                color: {t['muted']}; font-size: 12px; background: transparent;
            }}
            QLabel#pc_caption {{
                color: {t['muted']}; font-size: 10px; font-weight: 600;
                background: transparent;
            }}
            QLabel#pc_value {{ background: transparent; }}
            QDoubleSpinBox#pc_spin {{
                background-color: {t['field']};
                border: 1px solid {t['field_border']};
                border-radius: 6px; padding: 4px 8px;
                color: {t['text']}; font-size: 13px;
                selection-background-color: {t['accent']};
            }}
            QDoubleSpinBox#pc_spin:hover {{ border: 1px solid {t['accent']}; }}
            QDoubleSpinBox#pc_spin:focus {{ border: 1px solid {t['accent']}; }}
            QFrame#pc_divider {{ background-color: {t['border']}; border: none; }}
            QFrame#pc_result {{
                background-color: {t['result_bg']};
                border: 1px solid {t['border']};
                border-radius: 10px;
            }}
            QPushButton#pc_close {{
                background: transparent; border: none; border-radius: 6px;
                color: {t['muted']}; font-size: 13px;
            }}
            QPushButton#pc_close:hover {{
                background-color: {t['hover']}; color: {t['text']};
            }}
        """)
        if hasattr(self, "_value_lbl"):
            self._update()

    def show_centered(self, parent: "QWidget | None" = None) -> None:
        """Show (or raise) the dialog centred over the main window."""
        if self.isVisible():
            self.raise_()
            self.activateWindow()
            return

        anchor_widget = parent or self.parentWidget()
        window = anchor_widget.window() if anchor_widget is not None else None

        self.adjustSize()
        if window is not None:
            c = window.frameGeometry().center()
            pos = QPoint(c.x() - self.width() // 2, c.y() - self.height() // 2)
        else:
            pos = QPoint(200, 200)

        screen = window.screen() if window is not None else self.screen()
        if screen is not None:
            ag = screen.availableGeometry()
            pos.setX(max(ag.left(), min(pos.x(), ag.right()  - self.width())))
            pos.setY(max(ag.top(),  min(pos.y(), ag.bottom() - self.height())))

        self.move(pos)
        self.show()
        self.apply_theme(self._is_light)   # re-apply after first polish
        self.raise_()
        self.activateWindow()

    # ── events ───────────────────────────────────────────────────────────────

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    dialog = PressureCalcDialog()
    dialog.show_centered()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

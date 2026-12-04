# -*- coding: utf-8 -*-
"""CalVerifyWindow — validate the fitted curve on a new dataset.

Supports both calibration models:
  Power-law : P = A · R^B
  Rational  : P = (a + b·R) / (1 + c·R + d·R²)
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QMouseEvent, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractSpinBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)


# ── single data row ───────────────────────────────────────────────────────────

class _DataRow(QWidget):
    """One (R, P) input row with computed output cells."""

    HEIGHT = 36

    def __init__(self, idx: int, parent=None):
        super().__init__(parent)
        self._is_light = False
        self._idx = idx
        self.setFixedHeight(self.HEIGHT)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(6)

        # Index label
        self._idx_lbl = QLabel(str(idx + 1))
        self._idx_lbl.setFixedWidth(24)
        self._idx_lbl.setAlignment(Qt.AlignCenter)
        self._idx_lbl.setObjectName("vfy_idx")
        lay.addWidget(self._idx_lbl)

        # R input (KΩ)
        self._r_spin = QDoubleSpinBox()
        self._r_spin.setObjectName("vfy_spin")
        self._r_spin.setRange(0.0, 99999.0)
        self._r_spin.setDecimals(2)
        self._r_spin.setSingleStep(0.1)
        self._r_spin.setSuffix(" KΩ")
        self._r_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self._r_spin.setFixedWidth(110)
        self._r_spin.setAlignment(Qt.AlignCenter)
        self._r_spin.setSpecialValueText("—")
        lay.addWidget(self._r_spin)

        # P input (kPa)
        self._p_spin = QDoubleSpinBox()
        self._p_spin.setObjectName("vfy_spin")
        self._p_spin.setRange(0.0, 99999.0)
        self._p_spin.setDecimals(3)
        self._p_spin.setSingleStep(1.0)
        self._p_spin.setSuffix(" kPa")
        self._p_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self._p_spin.setFixedWidth(120)
        self._p_spin.setAlignment(Qt.AlignCenter)
        self._p_spin.setSpecialValueText("—")
        lay.addWidget(self._p_spin)

        # Output labels
        self._pm_lbl  = QLabel("—")   # P_model
        self._res_lbl = QLabel("—")   # residual
        self._err_lbl = QLabel("—")   # error %
        for lbl, w in [(self._pm_lbl, 110), (self._res_lbl, 100), (self._err_lbl, 80)]:
            lbl.setFixedWidth(w)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setObjectName("vfy_out")
            lay.addWidget(lbl)

        lay.addStretch()

    # --- accessors -----------------------------------------------------------

    def r_val(self) -> float:
        return self._r_spin.value()

    def p_val(self) -> float:
        return self._p_spin.value()

    def valid(self) -> bool:
        return self._r_spin.value() > 0 and self._p_spin.value() > 0

    def set_result(self, p_model: float, residual: float, err_pct: float):
        self._pm_lbl.setText(f"{p_model:.3f}")
        self._res_lbl.setText(f"{residual:+.3f}")
        self._err_lbl.setText(f"{err_pct:+.2f}%")
        # p_model uses theme text colour (not affected by bad/good)
        text = "#1e2a3a" if self._is_light else "#c8d0de"
        self._pm_lbl.setStyleSheet(f"color: {text}; background: transparent;")
        # residual / error: green when |err| ≤ 15 %, red otherwise
        bad = abs(err_pct) > 15
        col = "#e05c5c" if bad else "#7ec88a"
        self._res_lbl.setStyleSheet(f"color: {col}; background: transparent;")
        self._err_lbl.setStyleSheet(f"color: {col}; background: transparent;")

    def clear_result(self):
        for lbl in (self._pm_lbl, self._res_lbl, self._err_lbl):
            lbl.setText("—")
            lbl.setStyleSheet("")

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        text   = "#1e2a3a" if is_light else "#c8d0de"
        muted  = "#6b7280" if is_light else "#7a8694"
        bg     = "rgba(0,0,0,0.04)" if is_light else "rgba(255,255,255,0.05)"
        border = "#c3ccdf" if is_light else "#313d4b"
        self._idx_lbl.setStyleSheet(f"color: {muted}; background: transparent; font-size: 11px;")
        for sp in (self._r_spin, self._p_spin):
            sp.setStyleSheet(
                f"QDoubleSpinBox#vfy_spin {{"
                f"  background: {bg}; color: {text};"
                f"  border: 1px solid {border}; border-radius: 4px;"
                f"  padding: 2px 4px; font-size: 12px;"
                f"}}"
            )
        for lbl in (self._pm_lbl, self._res_lbl, self._err_lbl):
            if not lbl.styleSheet():  # keep coloured overrides
                lbl.setStyleSheet(f"color: {text}; background: transparent; font-size: 12px;")


# ── main window ───────────────────────────────────────────────────────────────

_DEFAULT_ROWS = 8


class CalVerifyWindow(QWidget):
    """Frameless validation window: enter (R, P) pairs → compute R²."""

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Curve Validation")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(760, 540)
        self.setMinimumSize(640, 400)

        self._light    = is_light
        self._rows:    "list[_DataRow]" = []
        self._drag_pos: "QPoint | None" = None

        # calibration model storage
        self._model:     str              = "power"   # "power" | "rational"
        self._amp:       "float | None"   = None      # power-law A
        self._expo:      "float | None"   = None      # power-law B
        self._rat_params: "tuple | None"  = None      # (a, b, c, d) for rational
        self._cal_r2:    "float | None"   = None

        self._build_ui()
        for _ in range(_DEFAULT_ROWS):
            self._add_row()
        self.apply_theme(is_light)

    # ── drag (title bar) ─────────────────────────────────────────────────────

    def mousePressEvent(self, ev: QMouseEvent):
        if ev.button() == Qt.LeftButton and ev.position().y() < 42:
            self._drag_pos = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, ev: QMouseEvent):
        if self._drag_pos and ev.buttons() & Qt.LeftButton:
            self.move(ev.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, ev: QMouseEvent):
        self._drag_pos = None

    # ── set calibration parameters ───────────────────────────────────────────

    def set_cal_params(self, amp, expo, cal_r2=None,
                       model: str = "power", rat_params=None):
        """Inject calibration model from PressurePage.

        Power-law  : set amp, expo (rat_params ignored)
        Rational   : set model="rational", rat_params=(a,b,c,d) (amp/expo ignored)
        cal_r2     : R² from calibration run, shown for reference
        """
        self._model      = model
        self._amp        = amp
        self._expo       = expo
        self._rat_params = rat_params
        self._cal_r2     = cal_r2
        self._update_header()

    # ── UI build ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._frame = QFrame()
        self._frame.setObjectName("vfy_frame")
        frame_lay = QVBoxLayout(self._frame)
        frame_lay.setContentsMargins(0, 0, 0, 0)
        frame_lay.setSpacing(0)
        outer.addWidget(self._frame)

        # ── title bar ────────────────────────────────────────────────────────
        tb = QWidget()
        tb.setObjectName("vfy_titlebar")
        tb.setFixedHeight(42)
        tb_lay = QHBoxLayout(tb)
        tb_lay.setContentsMargins(14, 0, 8, 0)
        tb_lay.setSpacing(8)
        self._title_lbl = QLabel("Curve Validation")
        self._title_lbl.setObjectName("vfy_title")
        tb_lay.addWidget(self._title_lbl)
        tb_lay.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setObjectName("vfy_close")
        close_btn.setFixedSize(32, 32)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        tb_lay.addWidget(close_btn)
        frame_lay.addWidget(tb)

        # ── formula bar ──────────────────────────────────────────────────────
        self._formula_bar = QWidget()
        self._formula_bar.setObjectName("vfy_formula_bar")
        self._formula_bar.setFixedHeight(36)
        fb_lay = QHBoxLayout(self._formula_bar)
        fb_lay.setContentsMargins(14, 0, 14, 0)
        fb_lay.setSpacing(20)
        self._formula_lbl = QLabel("No calibration loaded")
        self._formula_lbl.setObjectName("vfy_formula")
        fb_lay.addWidget(self._formula_lbl)
        fb_lay.addStretch()
        self._cal_r2_lbl = QLabel("")
        self._cal_r2_lbl.setObjectName("vfy_cal_r2")
        fb_lay.addWidget(self._cal_r2_lbl)
        frame_lay.addWidget(self._formula_bar)

        # ── body ─────────────────────────────────────────────────────────────
        body = QWidget()
        body.setObjectName("vfy_body")
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(12, 8, 12, 10)
        body_lay.setSpacing(6)

        # Column header
        col_bar = QWidget()
        col_bar.setObjectName("vfy_col_bar")
        col_bar.setFixedHeight(24)
        cb_lay = QHBoxLayout(col_bar)
        cb_lay.setContentsMargins(4, 0, 4, 0)
        cb_lay.setSpacing(6)
        col_bar_lbl = QLabel("#")
        col_bar_lbl.setFixedWidth(24)
        col_bar_lbl.setAlignment(Qt.AlignCenter)
        col_bar_lbl.setObjectName("vfy_col_hdr")
        cb_lay.addWidget(col_bar_lbl)
        for txt, w in [("R (KΩ)", 110), ("P measured (kPa)", 120),
                       ("P model (kPa)", 110), ("Residual (kPa)", 100), ("Error (%)", 80)]:
            lbl = QLabel(txt)
            lbl.setFixedWidth(w)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setObjectName("vfy_col_hdr")
            cb_lay.addWidget(lbl)
        cb_lay.addStretch()
        body_lay.addWidget(col_bar)

        # Scroll area for rows
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setObjectName("vfy_scroll")
        self._rows_widget = QWidget()
        self._rows_widget.setObjectName("vfy_rows_widget")
        self._rows_lay = QVBoxLayout(self._rows_widget)
        self._rows_lay.setContentsMargins(0, 0, 0, 0)
        self._rows_lay.setSpacing(3)
        self._rows_lay.addStretch()
        self._scroll.setWidget(self._rows_widget)
        body_lay.addWidget(self._scroll, 1)

        # Row controls bar
        ctrl_bar = QHBoxLayout()
        ctrl_bar.setSpacing(8)
        add_btn = QPushButton("+ Add Row")
        add_btn.setObjectName("vfy_btn")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.setFixedHeight(28)
        add_btn.clicked.connect(self._add_row)
        ctrl_bar.addWidget(add_btn)

        clr_btn = QPushButton("Clear All")
        clr_btn.setObjectName("vfy_btn")
        clr_btn.setCursor(Qt.PointingHandCursor)
        clr_btn.setFixedHeight(28)
        clr_btn.clicked.connect(self._clear_results)
        ctrl_bar.addWidget(clr_btn)
        ctrl_bar.addStretch()

        self._calc_btn = QPushButton("Calculate R²")
        self._calc_btn.setObjectName("vfy_calc_btn")
        self._calc_btn.setCursor(Qt.PointingHandCursor)
        self._calc_btn.setFixedHeight(28)
        self._calc_btn.clicked.connect(self._calculate)
        ctrl_bar.addWidget(self._calc_btn)
        body_lay.addLayout(ctrl_bar)

        # Result bar
        self._result_bar = QWidget()
        self._result_bar.setObjectName("vfy_result_bar")
        self._result_bar.setFixedHeight(44)
        rb_lay = QHBoxLayout(self._result_bar)
        rb_lay.setContentsMargins(14, 0, 14, 0)
        rb_lay.setSpacing(24)

        rb_lay.addStretch()

        self._n_lbl = QLabel("")
        self._n_lbl.setObjectName("vfy_stat")
        rb_lay.addWidget(self._n_lbl)

        sep1 = QLabel("|")
        sep1.setObjectName("vfy_sep")
        rb_lay.addWidget(sep1)

        cal_r2_title = QLabel("Cal R²:")
        cal_r2_title.setObjectName("vfy_stat_label")
        rb_lay.addWidget(cal_r2_title)
        self._cal_r2_result_lbl = QLabel("—")
        self._cal_r2_result_lbl.setObjectName("vfy_r2_cal")
        rb_lay.addWidget(self._cal_r2_result_lbl)

        sep2 = QLabel("|")
        sep2.setObjectName("vfy_sep")
        rb_lay.addWidget(sep2)

        val_r2_title = QLabel("Val R²:")
        val_r2_title.setObjectName("vfy_stat_label")
        rb_lay.addWidget(val_r2_title)
        self._val_r2_lbl = QLabel("—")
        self._val_r2_lbl.setObjectName("vfy_r2_val")
        rb_lay.addWidget(self._val_r2_lbl)

        body_lay.addWidget(self._result_bar)
        frame_lay.addWidget(body, 1)

    # ── row management ───────────────────────────────────────────────────────

    def _add_row(self):
        row = _DataRow(len(self._rows), self._rows_widget)
        row.apply_theme(self._light)
        # Insert before the trailing stretch
        self._rows_lay.insertWidget(self._rows_lay.count() - 1, row)
        self._rows.append(row)

    def _clear_results(self):
        for row in self._rows:
            row.clear_result()
        self._val_r2_lbl.setText("—")
        self._val_r2_lbl.setStyleSheet("")
        self._n_lbl.setText("")

    # ── header update ────────────────────────────────────────────────────────

    def _update_header(self):
        if self._model == "rational" and self._rat_params is not None:
            a, b, c, d = self._rat_params
            self._formula_lbl.setText(
                f"P = (a+b·R)/(1+c·R+d·R²)   "
                f"a={a:.4g} b={b:.4g} c={c:.4g} d={d:.4g}"
            )
        elif self._amp is not None and self._expo is not None:
            self._formula_lbl.setText(
                f"P = {self._amp:.6g} · R^({self._expo:.6g})"
            )
        else:
            self._formula_lbl.setText("No calibration loaded")
        cal_txt = f"{self._cal_r2:.6f}" if self._cal_r2 is not None else "—"
        self._cal_r2_lbl.setText(f"Cal R² = {cal_txt}")
        if self._cal_r2 is not None:
            self._cal_r2_result_lbl.setText(f"{self._cal_r2:.6f}")
            self._cal_r2_result_lbl.setStyleSheet(
                f"color: {'#7ec88a' if self._cal_r2 >= 0.95 else '#e0a85c'};"
                " background: transparent; font-weight: bold;"
            )

    # ── calculate ────────────────────────────────────────────────────────────

    def _calculate(self):
        # Guard: need a valid model loaded
        has_power    = self._model == "power" and self._amp is not None and self._expo is not None
        has_rational = self._model == "rational" and self._rat_params is not None
        if not has_power and not has_rational:
            self._val_r2_lbl.setText("No model")
            return

        valid_rows = [r for r in self._rows if r.valid()]
        if not valid_rows:
            self._val_r2_lbl.setText("No data")
            return

        p_meas, p_pred = [], []

        for row in valid_rows:
            r_v = row.r_val()
            p_v = row.p_val()
            try:
                if has_rational:
                    a, b, c, d = self._rat_params
                    pm = (a + b * r_v) / (1.0 + c * r_v + d * r_v ** 2)
                else:
                    pm = self._amp * (r_v ** self._expo)
            except Exception:
                pm = 0.0
            resid   = p_v - pm
            err_pct = (resid / p_v * 100.0) if p_v != 0 else 0.0
            row.set_result(pm, resid, err_pct)
            p_meas.append(p_v)
            p_pred.append(pm)

        for row in self._rows:
            if not row.valid():
                row.clear_result()

        import numpy as np
        ym = np.array(p_meas, float)
        yp = np.array(p_pred, float)
        ss_res = float(np.sum((ym - yp) ** 2))
        ss_tot = float(np.sum((ym - np.mean(ym)) ** 2))
        r2 = (1.0 - ss_res / ss_tot) if ss_tot > 0 else (1.0 if ss_res == 0 else 0.0)

        self._n_lbl.setText(f"N = {len(valid_rows)}")
        self._val_r2_lbl.setText(f"{r2:.6f}")
        good = r2 >= 0.95
        self._val_r2_lbl.setStyleSheet(
            f"color: {'#7ec88a' if good else '#e05c5c'};"
            " background: transparent; font-weight: bold; font-size: 15px;"
        )

    # ── theme ────────────────────────────────────────────────────────────────

    def apply_theme(self, is_light: bool):
        self._light = is_light
        t = {
            "win_bg":      "rgba(240,243,248,0.97)" if is_light else "rgba(22,25,34,0.95)",
            "tb_bg":       "#e4e8f0" if is_light else "#13151a",
            "title":       "#1e2a3a" if is_light else "#c8d0de",
            "close_bg":    "#d0d5df" if is_light else "#2a2e38",
            "close_hover": "#c0392b",
            "formula_bg":  "rgba(0,0,0,0.04)" if is_light else "rgba(255,255,255,0.05)",
            "formula_fg":  "#2c5282" if is_light else "#7eb8e8",
            "muted":       "#6b7280" if is_light else "#7a8694",
            "text":        "#1e2a3a" if is_light else "#c8d0de",
            "col_hdr_bg":  "#d6e4f0" if is_light else "#1e2a38",
            "col_hdr_fg":  "#2c5282" if is_light else "#7eb8e8",
            "panel_bg":    "rgba(255,255,255,0.80)" if is_light else "rgba(30,34,43,0.90)",
            "border":      "#c3ccdf" if is_light else "rgba(255,255,255,0.09)",
            "btn_bg":      "#e2e8f0" if is_light else "#2a3040",
            "btn_hover":   "#c8d4e4" if is_light else "#3a4255",
            "calc_bg":     "#2f6fd0" if is_light else "#1e3a5f",
            "calc_hover":  "#1f5cb8" if is_light else "#2a5080",
            "result_bg":   "rgba(0,0,0,0.04)" if is_light else "rgba(255,255,255,0.04)",
            "scrollbar":   "#c0c8d4" if is_light else "#3a4255",
        }

        self._frame.setStyleSheet(f"QFrame#vfy_frame {{ background: {t['win_bg']}; border-radius: 12px; }}")
        self.setStyleSheet(f"""
            QWidget#vfy_titlebar {{
                background: {t['tb_bg']};
                border-top-left-radius: 12px; border-top-right-radius: 12px;
            }}
            QLabel#vfy_title {{
                font-size: 13px; font-weight: 600;
                color: {t['title']}; background: transparent;
            }}
            QPushButton#vfy_close {{
                background: {t['close_bg']}; color: {t['muted']};
                border: none; border-radius: 6px; font-size: 13px;
            }}
            QPushButton#vfy_close:hover {{ background: {t['close_hover']}; color: white; }}

            QWidget#vfy_formula_bar {{ background: {t['formula_bg']}; }}
            QLabel#vfy_formula {{
                font-size: 12px; font-family: Consolas, monospace;
                color: {t['formula_fg']}; background: transparent;
            }}
            QLabel#vfy_cal_r2 {{
                font-size: 11px; color: {t['muted']}; background: transparent;
            }}

            QWidget#vfy_body {{ background: transparent; }}
            QWidget#vfy_col_bar {{ background: {t['col_hdr_bg']}; border-radius: 4px; }}
            QLabel#vfy_col_hdr {{
                font-size: 11px; font-weight: 600;
                color: {t['col_hdr_fg']}; background: transparent;
            }}

            QScrollArea#vfy_scroll {{ background: transparent; border: none; }}
            QWidget#vfy_rows_widget {{ background: transparent; }}
            QScrollBar:vertical {{
                background: transparent; width: 6px; margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: {t['scrollbar']}; border-radius: 3px; min-height: 20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}

            QPushButton#vfy_btn {{
                background: {t['btn_bg']}; color: {t['text']};
                border: none; border-radius: 5px; font-size: 11px; padding: 2px 10px;
            }}
            QPushButton#vfy_btn:hover {{ background: {t['btn_hover']}; }}

            QPushButton#vfy_calc_btn {{
                background: {t['calc_bg']}; color: #ffffff;
                border: none; border-radius: 5px;
                font-size: 12px; font-weight: 600; padding: 2px 14px;
            }}
            QPushButton#vfy_calc_btn:hover {{ background: {t['calc_hover']}; }}

            QWidget#vfy_result_bar {{ background: {t['result_bg']}; border-radius: 6px; }}
            QLabel#vfy_stat {{ font-size: 12px; color: {t['muted']}; background: transparent; }}
            QLabel#vfy_stat_label {{ font-size: 12px; color: {t['muted']}; background: transparent; }}
            QLabel#vfy_sep {{ color: {t['muted']}; background: transparent; }}
            QLabel#vfy_r2_cal {{
                font-size: 15px; font-weight: bold; background: transparent;
            }}
            QLabel#vfy_r2_val {{
                font-size: 15px; font-weight: bold; background: transparent;
                color: {t['muted']};
            }}
        """)

        for row in self._rows:
            row.apply_theme(is_light)
        self._update_header()

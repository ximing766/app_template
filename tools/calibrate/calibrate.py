"""Calibrate — interactive curve fitting window (power-law or rational model).

Receives live R/kPa data from PressurePage each frame.
All rows track the same channel (selected globally at the top).
Click Confirm to freeze a sample as a calibration knot. Frozen knots drive a
least-squares fit whose curve is drawn in real time.

Models
------
Power-law : P = A · R^B            (default; 2 params; needs ≥2 points)
Rational  : P = (a+b·R)/(1+c·R+d·R²)  (4 params; needs ≥4 points; better fit
            for strongly non-linear FSR sensors)

Chart backend: pyqtgraph (no matplotlib dependency).
PlotWidget is created lazily on first showEvent so QApplication exists first.
All pyqtgraph colour helpers receive plain (r,g,b) tuples — QColor objects are
NOT passed to pg.mkPen / pg.mkBrush / pg.mkColor because pyqtgraph 0.14 on
PySide6 rejects them in certain call paths.
"""
import os
import sys

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal, Slot, QPoint
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QSizePolicy,
    QVBoxLayout, QWidget, QPushButton, QComboBox, QScrollArea, QFrame,
    QDoubleSpinBox,
)

if __package__:
    from . import fitting as fit_module
else:  # standalone run: python tools/calibrate/calibrate.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fitting as fit_module

_DEFAULT_ROWS = 12

# Repository output directory — the single calibration report and the model
# comparison figure both live here and are overwritten on every export.
_REPORT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "output",
)

# ── theme tokens ──────────────────────────────────────────────────────────────
# All colour values used by pyqtgraph are (r, g, b) tuples.
# CSS colour strings are only used for Qt widget stylesheets.
_T = {
    False: {
        # --- Qt stylesheet strings ---
        "win_bg":        "rgba(22, 25, 34, 0.92)",
        "titlebar_bg":   "#13151a",
        "title_text":    "#c8d0de",
        "close_bg":      "#2a2e38",
        "close_hover":   "#c0392b",
        "panel_bg":      "rgba(30, 34, 43, 0.90)",
        "panel_border":  "rgba(255,255,255,0.09)",
        "muted":         "#7a8494",
        "text":          "#c8d0de",
        "subtext":       "#9aa3b0",
        "accent_css":    "#4f8ef7",
        "row_bg":        "rgba(34, 38, 47, 0.85)",
        "row_locked":    "rgba(31, 45, 74, 0.90)",
        "row_border":    "rgba(255,255,255,0.06)",
        "locked_border": "rgba(79,142,247,0.50)",
        "btn_confirm":   "#2d4a7a",
        "btn_confirm_h": "#3d64a8",
        "btn_locked":    "#4f8ef7",
        "btn_locked_h":  "#6ba3ff",
        "btn_del":       "#3a2020",
        "btn_del_h":     "#c0392b",
        "col_hdr":       "rgba(44,52,68,0.85)",
        "eq_bg":         "rgba(13,15,22,0.88)",
        "scrollbar":     "rgba(60,70,90,0.6)",
        # --- pyqtgraph RGB tuples ---
        "plot_bg":       (22, 26, 35),
        "grid":          (45, 51, 64),
        "accent_rgb":    (79, 142, 247),
        "muted_rgb":     (122, 132, 148),
        "locked_pt":     (79, 142, 247),
    },
    True: {
        "win_bg":        "rgba(240, 242, 246, 0.94)",
        "titlebar_bg":   "#e4e8f0",
        "title_text":    "#2c3e50",
        "close_bg":      "#dce0ea",
        "close_hover":   "#e74c3c",
        "panel_bg":      "rgba(255,255,255,0.90)",
        "panel_border":  "rgba(0,0,0,0.08)",
        "muted":         "#6b7280",
        "text":          "#1e2a3a",
        "subtext":       "#6b7280",
        "accent_css":    "#2f6fd0",
        "row_bg":        "rgba(247,249,252,0.90)",
        "row_locked":    "rgba(232,240,251,0.92)",
        "row_border":    "rgba(0,0,0,0.07)",
        "locked_border": "rgba(47,111,208,0.45)",
        "btn_confirm":   "#dce8fb",
        "btn_confirm_h": "#c0d8f8",
        "btn_locked":    "#2f6fd0",
        "btn_locked_h":  "#1f5cb8",
        "btn_del":       "#fce8e8",
        "btn_del_h":     "#e74c3c",
        "col_hdr":       "rgba(232,236,244,0.90)",
        "eq_bg":         "rgba(228,232,240,0.90)",
        "scrollbar":     "rgba(180,190,210,0.7)",
        "plot_bg":       (255, 255, 255),
        "grid":          (221, 225, 234),
        "accent_rgb":    (47, 111, 208),
        "muted_rgb":     (107, 114, 128),
        "locked_pt":     (47, 111, 208),
    },
}


# ── calibration point row ─────────────────────────────────────────────────────

class _PointRow(QWidget):
    confirmed = Signal(int)
    removed   = Signal(int)

    def __init__(self, index: int, is_light: bool, parent=None):
        super().__init__(parent)
        self._idx      = index
        self._light    = is_light
        self._live_r   = 0.0
        self._lock_r   = None
        self._lock_kpa = None
        self._locked   = False
        self._build()
        self._restyle()

    def _build(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(8)
        self.setFixedHeight(34)

        # Resistance — read-only, mirrors the live sensor reading
        self._r_lbl = QLabel("—")
        self._r_lbl.setFixedWidth(90)
        self._r_lbl.setAlignment(Qt.AlignCenter)
        self._r_lbl.setObjectName("row_r")
        lay.addWidget(self._r_lbl)

        # Pressure — user-entered: the actual applied pressure for this point,
        # NOT derived from the resistance via any formula. This is what makes
        # the calibration meaningful: an independent (R, P) pair per knot.
        self._kpa_spin = QDoubleSpinBox()
        self._kpa_spin.setFixedWidth(100)
        self._kpa_spin.setAlignment(Qt.AlignCenter)
        self._kpa_spin.setObjectName("row_kpa_spin")
        self._kpa_spin.setRange(0.0, 99999.999)
        self._kpa_spin.setDecimals(3)
        self._kpa_spin.setSingleStep(0.01)
        self._kpa_spin.setSuffix(" kPa")
        self._kpa_spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self._kpa_spin.setSpecialValueText("—")  # 0.0 (the floor) reads as "—"
        self._kpa_spin.setValue(0.0)
        lay.addWidget(self._kpa_spin)

        lay.addStretch()

        self._ok_btn = QPushButton("Confirm")
        self._ok_btn.setFixedSize(60, 24)
        self._ok_btn.setCursor(Qt.PointingHandCursor)
        self._ok_btn.clicked.connect(self._toggle_lock)
        lay.addWidget(self._ok_btn)

        self._del_btn = QPushButton("✕")
        self._del_btn.setFixedSize(24, 24)
        self._del_btn.setCursor(Qt.PointingHandCursor)
        self._del_btn.clicked.connect(lambda: self.removed.emit(self._idx))
        lay.addWidget(self._del_btn)

    def feed(self, r: float, _kpa_ignored=None):
        """Update the live resistance reading. Pressure is user-entered and
        is never overwritten here — *_kpa_ignored* exists only so callers can
        keep passing the sensor-derived value without it taking effect."""
        if self._locked:
            return
        self._live_r = r
        self._update_r_label()

    def _update_r_label(self):
        r = self._lock_r if self._locked else self._live_r
        self._r_lbl.setText(f"{r:.2f} KΩ" if r else "—")

    def _toggle_lock(self):
        if not self._locked:
            kpa = self._kpa_spin.value()
            if kpa <= 0.0:
                return  # require a real pressure entry before locking
            self._lock_r   = self._live_r
            self._lock_kpa = kpa
            self._locked   = True
            self._kpa_spin.setEnabled(False)
            self._ok_btn.setText("Unlock")
        else:
            self._locked   = False
            self._lock_r   = None
            self._lock_kpa = None
            self._kpa_spin.setEnabled(True)
            self._ok_btn.setText("Confirm")
        self._update_r_label()
        self._restyle()
        self.confirmed.emit(self._idx)

    @property
    def is_locked(self) -> bool:
        return self._locked

    def locked_pt(self) -> "tuple[float, float] | None":
        if self._locked and self._lock_r and self._lock_kpa is not None:
            return (self._lock_r, self._lock_kpa)
        return None

    def apply_theme(self, is_light: bool):
        self._light = is_light
        self._restyle()

    def _restyle(self):
        t = _T[self._light]
        bg     = t["row_locked"] if self._locked else t["row_bg"]
        border = t["locked_border"] if self._locked else t["row_border"]
        tc     = t["accent_css"] if self._locked else t["text"]
        ok_bg  = t["btn_locked"]   if self._locked else t["btn_confirm"]
        ok_hov = t["btn_locked_h"] if self._locked else t["btn_confirm_h"]
        ok_col = "#ffffff" if self._locked else t["accent_css"]
        self.setStyleSheet(f"""
            QWidget {{
                background: {bg};
                border: 1px solid {border};
                border-radius: 5px;
            }}
            QLabel#row_r {{
                color: {tc}; font-size: 12px; background: transparent;
                border: none; font-family: Consolas, monospace;
            }}
        """)
        self._kpa_spin.setStyleSheet(f"""
            QDoubleSpinBox#row_kpa_spin {{
                color: {tc}; font-size: 12px; font-family: Consolas, monospace;
                background: {t["col_hdr"]}; border: 1px solid {border};
                border-radius: 4px; padding: 0 4px;
            }}
            QDoubleSpinBox#row_kpa_spin:disabled {{
                color: {tc}; background: transparent; border: none;
            }}
        """)
        self._ok_btn.setStyleSheet(f"""
            QPushButton {{
                background: {ok_bg}; color: {ok_col};
                border: none; border-radius: 4px; font-size: 11px;
            }}
            QPushButton:hover {{ background: {ok_hov}; }}
        """)
        self._del_btn.setStyleSheet(f"""
            QPushButton {{
                background: {t["btn_del"]}; color: {t["muted"]};
                border: none; border-radius: 4px; font-size: 11px;
            }}
            QPushButton:hover {{ background: {t["btn_del_h"]}; color: white; }}
        """)


# ── main calibration window ───────────────────────────────────────────────────

class CalibrateWindow(QWidget):
    """Frameless, semi-transparent calibration window (pyqtgraph chart)."""

    # Emitted when the user clicks Apply.
    # Carries (model, params_dict) where:
    #   model == "power"    -> params = {"amp": float, "expo": float}
    #   model == "rational" -> params = {"a":float,"b":float,"c":float,"d":float}
    apply_coeffs = Signal(str, object)

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Power-Law Calibration")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(1020, 600)
        self.setMinimumSize(760, 440)

        self._light      = is_light
        self._model      = "rational"
        self._rows:  "list[_PointRow]" = []
        self._live_r     = [0.0] * 4
        self._drag_pos:  "QPoint | None" = None
        self._plot_ready = False

        self._plot:         "pg.PlotWidget | None" = None
        self._curve_item:   "pg.PlotDataItem | None" = None
        self._scatter_item: "pg.ScatterPlotItem | None" = None
        self._last_fit:     "tuple | None" = None   # ("rational", (a,b,c,d), r2, locked_pts)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._refresh)

        self._build_ui()
        for _ in range(_DEFAULT_ROWS):
            self._add_row(refresh=False)
        self.apply_theme(is_light)

    # ── lazy plot init ────────────────────────────────────────────────────────

    def _ensure_plot(self):
        """Create PlotWidget only after QApplication exists."""
        if self._plot_ready:
            return
        t = _T[self._light]
        ar, ag, ab = t["accent_rgb"]
        lr, lg, lb = t["locked_pt"]

        self._plot = pg.PlotWidget()
        self._plot.setObjectName("cal_plot")
        self._plot.setLabel("left",   "R (KΩ)")
        self._plot.setLabel("bottom", "P (kPa)")
        self._plot.showGrid(x=True, y=True, alpha=0.3)

        # Curve: RGB tuple, not QColor
        self._curve_item = self._plot.plot(
            [], [],
            pen=pg.mkPen((ar, ag, ab), width=2),
        )
        # Scatter: RGB tuples
        self._scatter_item = pg.ScatterPlotItem(
            size=10,
            pen=pg.mkPen((255, 255, 255, 160), width=1),
            brush=pg.mkBrush((lr, lg, lb)),
        )
        self._plot.addItem(self._scatter_item)

        self._plot_container_lay.addWidget(self._plot)
        self._plot_ready = True
        self._apply_plot_theme()

    def showEvent(self, event):
        super().showEvent(event)
        self._ensure_plot()
        self._refresh()

    # ── channel helper ────────────────────────────────────────────────────────

    def _current_ch(self) -> int:
        return self._ch_combo.currentData()

    # ── external data feed ───────────────────────────────────────────────────

    def feed_live(self, res: "list[float]", kpa: "list[float | None]" = None):
        """Update the live resistance reading for every unlocked row.

        *kpa* is accepted for call-site compatibility with PressurePage but
        intentionally ignored: pressure is a value the operator enters by
        hand (the actual applied pressure), not one derived from resistance
        through the fixed calibration formula. Feeding that derived value
        back into the fit would make R² trivially equal to 1 and defeat the
        purpose of calibrating in the first place.
        """
        self._live_r = list(res)
        ch = self._current_ch()
        for row in self._rows:
            row.feed(self._live_r[ch])
        self._timer.start(80)

    # ── drag ─────────────────────────────────────────────────────────────────

    def mousePressEvent(self, ev: QMouseEvent):
        if ev.button() == Qt.LeftButton and ev.position().y() < 42:
            self._drag_pos = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, ev: QMouseEvent):
        if self._drag_pos and ev.buttons() & Qt.LeftButton:
            self.move(ev.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, ev: QMouseEvent):
        self._drag_pos = None

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._frame = QFrame()
        self._frame.setObjectName("cal_frame")
        frame_lay = QVBoxLayout(self._frame)
        frame_lay.setContentsMargins(0, 0, 0, 0)
        frame_lay.setSpacing(0)
        outer.addWidget(self._frame)

        # title bar
        self._titlebar = QWidget()
        self._titlebar.setObjectName("cal_titlebar")
        self._titlebar.setFixedHeight(42)
        tb_lay = QHBoxLayout(self._titlebar)
        tb_lay.setContentsMargins(14, 0, 8, 0)
        tb_lay.setSpacing(0)
        self._title_lbl = QLabel("Calibration")
        self._title_lbl.setObjectName("cal_title")
        tb_lay.addWidget(self._title_lbl)
        tb_lay.addStretch()

        self._close_btn = QPushButton("✕")
        self._close_btn.setObjectName("cal_close")
        self._close_btn.setFixedSize(32, 32)
        self._close_btn.setCursor(Qt.PointingHandCursor)
        self._close_btn.clicked.connect(self.close)
        tb_lay.addWidget(self._close_btn)
        frame_lay.addWidget(self._titlebar)

        # body
        body = QWidget()
        body.setObjectName("cal_body")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(12, 10, 12, 12)
        body_lay.setSpacing(12)

        # left panel
        self._left_panel = QFrame()
        self._left_panel.setObjectName("cal_left_panel")
        self._left_panel.setFixedWidth(320)
        left_lay = QVBoxLayout(self._left_panel)
        left_lay.setContentsMargins(10, 10, 10, 10)
        left_lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._pts_lbl = QLabel("Calibration Points")
        self._pts_lbl.setObjectName("cal_sec_hdr")
        hdr.addWidget(self._pts_lbl, 1)

        ch_lbl = QLabel("CH:")
        ch_lbl.setObjectName("cal_ch_lbl")
        hdr.addWidget(ch_lbl)

        self._ch_combo = QComboBox()
        self._ch_combo.setObjectName("cal_ch_combo")
        self._ch_combo.setFixedSize(54, 26)
        for i in range(1, 5):
            self._ch_combo.addItem(f"CH{i}", i - 1)
        self._ch_combo.currentIndexChanged.connect(self._on_ch_changed)
        hdr.addWidget(self._ch_combo)

        self._add_btn = QPushButton("+ Add")
        self._add_btn.setFixedHeight(26)
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.clicked.connect(lambda: self._add_row(refresh=True))
        hdr.addWidget(self._add_btn)

        self._clr_btn = QPushButton("Clear")
        self._clr_btn.setFixedHeight(26)
        self._clr_btn.setCursor(Qt.PointingHandCursor)
        self._clr_btn.clicked.connect(self._clear_all)
        hdr.addWidget(self._clr_btn)
        left_lay.addLayout(hdr)

        col_bar = QWidget()
        col_bar.setObjectName("cal_col_bar")
        col_bar.setFixedHeight(22)
        cb_lay = QHBoxLayout(col_bar)
        cb_lay.setContentsMargins(8, 0, 8, 0)
        cb_lay.setSpacing(8)
        for txt, w in [("Resistance (KΩ)", 90), ("Pressure (kPa) ✎", 80)]:
            lbl = QLabel(txt)
            lbl.setFixedWidth(w)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setObjectName("cal_col_hdr")
            cb_lay.addWidget(lbl)
        cb_lay.addStretch()
        left_lay.addWidget(col_bar)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setObjectName("cal_scroll")
        self._rows_widget = QWidget()
        self._rows_widget.setObjectName("cal_rows_widget")
        self._rows_lay = QVBoxLayout(self._rows_widget)
        self._rows_lay.setContentsMargins(0, 0, 0, 0)
        self._rows_lay.setSpacing(3)
        self._rows_lay.addStretch()
        self._scroll.setWidget(self._rows_widget)
        left_lay.addWidget(self._scroll, 1)

        body_lay.addWidget(self._left_panel)

        # right panel
        self._right_panel = QFrame()
        self._right_panel.setObjectName("cal_right_panel")
        right_lay = QVBoxLayout(self._right_panel)
        right_lay.setContentsMargins(10, 10, 10, 6)
        right_lay.setSpacing(6)

        # Placeholder — PlotWidget inserted here on first showEvent
        self._plot_container = QWidget()
        self._plot_container.setObjectName("cal_plot_container")
        self._plot_container_lay = QVBoxLayout(self._plot_container)
        self._plot_container_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.addWidget(self._plot_container, 1)

        # equation bar — formula label + Excel export button
        self._eq_bar = QWidget()
        self._eq_bar.setObjectName("cal_eq_bar")
        self._eq_bar.setFixedHeight(32)
        eq_lay = QHBoxLayout(self._eq_bar)
        eq_lay.setContentsMargins(10, 0, 6, 0)
        eq_lay.setSpacing(8)
        self._eq_lbl = QLabel("")
        self._eq_lbl.setObjectName("cal_eq")
        self._eq_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._eq_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        eq_lay.addWidget(self._eq_lbl, 1)

        self._excel_btn = QPushButton("EXCEL")
        self._excel_btn.setObjectName("cal_excel_btn")
        self._excel_btn.setFixedSize(68, 24)
        self._excel_btn.setCursor(Qt.PointingHandCursor)
        self._excel_btn.setToolTip("Export calibration report to Excel")
        self._excel_btn.clicked.connect(self._export_excel)
        self._excel_btn.setEnabled(False)
        eq_lay.addWidget(self._excel_btn)

        self._apply_btn = QPushButton("Apply")
        self._apply_btn.setObjectName("cal_apply_btn")
        self._apply_btn.setFixedSize(68, 24)
        self._apply_btn.setCursor(Qt.PointingHandCursor)
        self._apply_btn.setToolTip(
            "Write fitted A, B to config and update pressure display")
        self._apply_btn.clicked.connect(self._apply_cal)
        self._apply_btn.setEnabled(False)
        eq_lay.addWidget(self._apply_btn)

        right_lay.addWidget(self._eq_bar)

        body_lay.addWidget(self._right_panel, 1)
        frame_lay.addWidget(body, 1)

    # ── channel change ────────────────────────────────────────────────────────

    @Slot()
    def _on_ch_changed(self):
        ch = self._current_ch()
        for row in self._rows:
            row.feed(self._live_r[ch])
        self._refresh()

    # ── model (set from PressurePage) ────────────────────────────────────────

    def set_model(self, model: str):
        """Called by PressurePage when opening the window to sync the model.

        Only the rational model is supported now; kept for call-site
        compatibility (PressurePage always passes "rational").
        """
        if model == self._model:
            return
        self._model = model
        self._pts_lbl.setText("Calibration Points  (need ≥4 locked)")
        self._last_fit = None
        self._apply_btn.setText("Apply")
        self._apply_btn.setEnabled(False)
        self._excel_btn.setEnabled(False)
        self._refresh()

    # ── row management ────────────────────────────────────────────────────────

    def _add_row(self, refresh: bool = True):
        idx = len(self._rows)
        row = _PointRow(idx, self._light, self._rows_widget)
        row.confirmed.connect(self._on_points_changed)
        row.removed.connect(self._remove_row)
        self._rows_lay.insertWidget(self._rows_lay.count() - 1, row)
        self._rows.append(row)
        ch = self._current_ch()
        row.feed(self._live_r[ch])
        if refresh:
            self._on_points_changed()

    @Slot(int)
    def _remove_row(self, _idx: int):
        sender = self.sender()
        if sender not in self._rows:
            return
        pos = self._rows.index(sender)
        self._rows_lay.removeWidget(sender)
        sender.setParent(None)
        sender.deleteLater()
        self._rows.pop(pos)
        for i, r in enumerate(self._rows):
            r._idx = i
        self._on_points_changed()

    def _clear_all(self):
        for row in list(self._rows):
            self._rows_lay.removeWidget(row)
            row.setParent(None)
            row.deleteLater()
        self._rows.clear()
        if self._plot_ready:
            self._curve_item.setData([], [])
            self._scatter_item.setData([])
        self._last_fit = None
        self._eq_lbl.setText("")
        self._excel_btn.setEnabled(False)
        self._apply_btn.setText("Apply")
        self._apply_btn.setEnabled(False)

    # ── scatter refresh (no fitting here — fit runs on Apply) ─────────────────

    def _refresh(self, *_):
        """Redraw the locked-point scatter and update the status hint.

        This runs on a debounced timer during live feeds, so it must stay
        cheap: it only redraws the scatter, never runs a curve fit. The fit
        happens once, on Apply.
        """
        if not self._plot_ready:
            return

        t = _T[self._light]
        lr, lg, lb = t["locked_pt"]
        locked = [r.locked_pt() for r in self._rows if r.locked_pt()]

        if not locked:
            self._scatter_item.setData([])
            self._eq_lbl.setText("Confirm calibration points, then click Apply to fit.")
            self._apply_btn.setEnabled(False)
            return

        p_pts = [pt[1] for pt in locked]
        r_pts = [pt[0] for pt in locked]

        # Scatter — X=P (kPa), Y=R (KΩ)
        spots = [
            {"pos": (p, r), "brush": pg.mkBrush((lr, lg, lb)),
             "pen": pg.mkPen((255, 255, 255, 160), width=1), "size": 10}
            for p, r in zip(p_pts, r_pts)
        ]
        self._scatter_item.setData(spots)

        min_pts = 4
        if len(locked) >= min_pts:
            self._eq_lbl.setText(
                f"{len(locked)} points locked — click Apply to fit the curve.")
            self._apply_btn.setEnabled(True)
        else:
            self._eq_lbl.setText(
                f"Need ≥ {min_pts} locked points  ({len(locked)} so far)")
            self._apply_btn.setEnabled(False)

    def _on_points_changed(self, *_):
        """The calibration point set changed → previous fit is stale.

        Drops the fitted curve and disables Excel until the user applies again.
        """
        self._last_fit = None
        if self._plot_ready:
            self._curve_item.setData([], [])
        self._excel_btn.setEnabled(False)
        self._apply_btn.setText("Apply")
        self._refresh()

    # ── apply calibration ─────────────────────────────────────────────────────

    def _apply_cal(self):
        """Fit the rational model, draw the curve, persist and notify.

        This is the single point where the (LHS multistart) fit runs — not on
        every live refresh, so adding calibration points stays lightweight.
        """
        locked = [r.locked_pt() for r in self._rows if r.locked_pt()]
        if len(locked) < 4:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "Not enough points",
                "Lock at least 4 calibration points before applying.")
            return

        r_pts = [pt[0] for pt in locked]
        p_pts = [pt[1] for pt in locked]
        xs = np.array(r_pts, dtype=float)
        ys = np.array(p_pts, dtype=float)

        result = fit_module.rational_fit_multistart(xs, ys, n_trials=20, seed=0)
        if result is None:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "Fit failed",
                "Could not fit a valid rational curve to these points.")
            return
        a, b, c, d = result

        # Draw the fitted curve — X=P (kPa), Y=R (KΩ)
        r_lo = max(1e-4, float(np.min(xs)) * 0.8)
        r_hi = float(np.max(xs)) * 1.2
        r_eval = np.linspace(r_lo, r_hi, 500)
        p_eval = fit_module.rational_eval(r_eval, a, b, c, d)
        ok = np.isfinite(p_eval) & (p_eval > 0)
        self._curve_item.setData(
            p_eval[ok].tolist() if ok.any() else [],
            r_eval[ok].tolist() if ok.any() else [],
        )

        p_pred = fit_module.rational_eval(xs, a, b, c, d)
        r2 = fit_module.r_squared(ys, p_pred)
        rmse = float(np.sqrt(np.mean((ys - p_pred) ** 2)))
        with np.errstate(divide="ignore", invalid="ignore"):
            err_pct = np.where(ys != 0, np.abs((ys - p_pred) / ys) * 100, 0.0)
        max_err_pct = float(np.max(err_pct))
        self._eq_lbl.setText(
            f"P=(a+b·R)/(1+c·R+d·R²)   "
            f"a={a:.4g} b={b:.4g} c={c:.4g} d={d:.4g}   "
            f"R²={r2:.6f}  RMSE={rmse:.2f} kPa  max|err|={max_err_pct:.2f}%   ({len(locked)} locked)"
        )
        self._plot.setXRange(0, float(np.max(ys)) * 1.25, padding=0)
        self._plot.setYRange(0, float(np.max(xs)) * 1.25, padding=0)
        self._last_fit = ("rational", (a, b, c, d), r2, rmse, max_err_pct, locked)

        # Persist to config
        try:
            from config.config_manager import ConfigManager
            ConfigManager().set_section("pressure", {
                "cal_model": "rational",
                "rat_a": a, "rat_b": b, "rat_c": c, "rat_d": d,
                "rat_r2": r2,
            })
        except Exception as exc:
            import traceback
            traceback.print_exc()
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Apply failed",
                                f"Could not save to config: {exc}")
            return

        self.apply_coeffs.emit("rational", {"a": a, "b": b, "c": c, "d": d})

        self._excel_btn.setEnabled(True)
        self._apply_btn.setText("✓ Applied")
        self._apply_btn.setEnabled(False)
        QTimer.singleShot(2000, lambda: (
            self._apply_btn.setText("Apply"),
            self._apply_btn.setEnabled(self._last_fit is not None),
        ))

    # ── Excel export ──────────────────────────────────────────────────────────

    def _export_excel(self):
        """Export calibration report to an Excel file via openpyxl."""
        if self._last_fit is None:
            return
        model, params, r2, rmse, max_err_pct, locked = self._last_fit

        try:
            import openpyxl
            from openpyxl.styles import (
                Font, PatternFill, Alignment, Border, Side,
            )
            from openpyxl.utils import get_column_letter
        except ImportError:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Missing dependency",
                                "openpyxl is required for Excel export.\n"
                                "Install it with:  pip install openpyxl")
            return

        from PySide6.QtWidgets import QFileDialog
        # Fixed name — the report is always the latest calibration, no history.
        default_name = os.path.join(_REPORT_DIR, "calibration_report.xlsx")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Calibration Report", default_name,
            "Excel Files (*.xlsx)")
        if not path:
            return

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Calibration Report"

        # ── colour palette ────────────────────────────────────────────────────
        C_HDR_BG   = "1F3864"   # dark navy
        C_HDR_FG   = "FFFFFF"
        C_SUB_BG   = "2E75B6"   # medium blue
        C_SUB_FG   = "FFFFFF"
        C_EVEN_BG  = "DCE6F1"
        C_ODD_BG   = "FFFFFF"
        C_ACCENT   = "1F4E79"
        C_RES_FG   = "1F4E79"   # blue for resistance
        C_KPA_FG   = "833C00"   # brown for pressure

        thin = Side(border_style="thin", color="BFBFBF")
        med  = Side(border_style="medium", color="4472C4")
        border_thin = Border(left=thin, right=thin, top=thin, bottom=thin)
        border_med  = Border(left=med,  right=med,  top=med,  bottom=med)

        def hdr_cell(ws, row, col, value, wide=False):
            c = ws.cell(row=row, column=col, value=value)
            c.font      = Font(bold=True, color=C_HDR_FG, size=11)
            c.fill      = PatternFill("solid", fgColor=C_HDR_BG)
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border    = border_med
            return c

        def sub_cell(ws, row, col, value):
            c = ws.cell(row=row, column=col, value=value)
            c.font      = Font(bold=True, color=C_SUB_FG, size=10)
            c.fill      = PatternFill("solid", fgColor=C_SUB_BG)
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border    = border_thin
            return c

        def val_cell(ws, row, col, value, num_fmt=None, color=None, bold=False):
            c = ws.cell(row=row, column=col, value=value)
            c.font      = Font(color=color or "000000", bold=bold, size=10)
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border    = border_thin
            bg = C_EVEN_BG if (row % 2 == 0) else C_ODD_BG
            c.fill = PatternFill("solid", fgColor=bg)
            if num_fmt:
                c.number_format = num_fmt
            return c

        # ── ROW 1-2: fit parameters block ─────────────────────────────────────
        ws.merge_cells("A1:B1")
        hdr_cell(ws, 1, 1, "Model")
        ws.merge_cells("C1:D1")
        hdr_cell(ws, 1, 3, "Formula")
        ws.merge_cells("E1:G1")
        hdr_cell(ws, 1, 5, "Fit Quality")
        ws.row_dimensions[1].height = 20

        ws.merge_cells("A2:B2")
        cm_a2 = ws["A2"]
        ws.merge_cells("C2:D2")
        cm_c2 = ws["C2"]
        if model == "rational":
            ra, rb, rc, rd = params
            cm_a2.value = "P = (a+b\u00b7R)/(1+c\u00b7R+d\u00b7R\u00b2)"
            cm_c2.value = f"a={ra:.6g}  b={rb:.6g}  c={rc:.6g}  d={rd:.6g}"
        else:
            amp, expo = params
            cm_a2.value = "P = A \u00b7 R^B"
            cm_c2.value = f"P = {amp:.7g} \u00b7 R^({expo:.7g})"
        for cell in (cm_a2, cm_c2):
            cell.font      = Font(bold=True, size=11 if cell is cm_a2 else 10,
                                  color=C_ACCENT if cell is cm_a2 else "833C00")
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border    = border_thin
        # E2: R²,  F2: RMSE,  G2: max|err|%
        cm_e2 = ws.cell(row=2, column=5, value=r2)
        cm_e2.number_format = "0.000000"
        cm_e2.font          = Font(bold=True, size=10,
                                   color="375623" if r2 >= 0.99 else "9C0006")
        cm_e2.alignment     = Alignment(horizontal="center", vertical="center")
        cm_e2.border        = border_thin

        cm_f2 = ws.cell(row=2, column=6, value=rmse)
        cm_f2.number_format = "0.00"
        cm_f2.font          = Font(bold=True, size=10, color="1F4E79")
        cm_f2.alignment     = Alignment(horizontal="center", vertical="center")
        cm_f2.border        = border_thin

        cm_g2 = ws.cell(row=2, column=7, value=max_err_pct / 100)
        cm_g2.number_format = "0.00%"
        cm_g2.font          = Font(bold=True, size=10,
                                   color="375623" if max_err_pct <= 5 else
                                   ("FF8C00" if max_err_pct <= 15 else "9C0006"))
        cm_g2.alignment     = Alignment(horizontal="center", vertical="center")
        cm_g2.border        = border_thin
        ws.row_dimensions[2].height = 22

        # ── ROW 3: parameter detail sub-headers ───────────────────────────────
        r_pts = [pt[0] for pt in locked]
        p_pts = [pt[1] for pt in locked]
        if model == "rational":
            param_hdrs = ["a", "b", "c", "d",
                          "R\u00b2 (det. coeff.)", "RMSE (kPa)", "Max |err| %"]
            ra, rb, rc, rd = params
            param_vals = [
                (ra, "0.000000"), (rb, "0.000000"),
                (rc, "0.000000"), (rd, "0.000000"),
                (r2, "0.000000"), (rmse, "0.00"), (max_err_pct / 100, "0.00%"),
            ]
        else:
            amp, expo = params
            param_hdrs = ["A (amplitude)", "B (exponent)",
                          "R\u00b2 (det. coeff.)", "N points",
                          "R range (K\u03a9)", "P range (kPa)"]
            param_vals = [
                (amp,  "0.000000"), (expo, "0.000000"),
                (r2,   "0.000000"), (len(locked), "0"),
                (f"{min(r_pts):.0f} \u2013 {max(r_pts):.0f}", None),
                (f"{min(p_pts):.4f} \u2013 {max(p_pts):.4f}", None),
            ]
        for ci, lbl in enumerate(param_hdrs, start=1):
            sub_cell(ws, 3, ci, lbl)
        ws.row_dimensions[3].height = 20
        for ci, (v, fmt) in enumerate(param_vals, start=1):
            cell = val_cell(ws, 4, ci, v, fmt)
            cell.font = Font(bold=False, size=10)
        ws.row_dimensions[4].height = 18

        # ── ROW 6: data table header ──────────────────────────────────────────
        for ci, lbl in enumerate(["#", "Resistance (K\u03a9)",
                                   "Pressure (kPa)", "P_model (kPa)",
                                   "Residual (kPa)", "Error (%)"], start=1):
            hdr_cell(ws, 6, ci, lbl)
        ws.row_dimensions[6].height = 20

        # ── ROW 7+: data rows ─────────────────────────────────────────────────
        for i, (r_v, p_v) in enumerate(zip(r_pts, p_pts), start=1):
            row = 6 + i
            if model == "rational":
                ra, rb, rc, rd = params
                p_model = float(fit_module.rational_eval(
                    np.array([r_v]), ra, rb, rc, rd)[0])
            else:
                amp, expo = params
                p_model = amp * (r_v ** expo)
            resid   = p_v - p_model
            err_pct = (resid / p_v * 100) if p_v != 0 else 0.0

            val_cell(ws, row, 1, i)
            cell = val_cell(ws, row, 2, r_v, "0.0")
            cell.font = Font(color=C_RES_FG, size=10)
            cell = val_cell(ws, row, 3, p_v, "0.0000")
            cell.font = Font(color=C_KPA_FG, size=10)
            val_cell(ws, row, 4, p_model, "0.0000")
            cell = val_cell(ws, row, 5, resid, "0.0000")
            if abs(resid) > 0.05 * p_v:
                cell.font = Font(color="9C0006", bold=True, size=10)
            val_cell(ws, row, 6, err_pct / 100, "0.00%")
            ws.row_dimensions[row].height = 16

        # ── auto column widths ────────────────────────────────────────────────
        # Walk every populated cell and measure the rendered text length.
        col_min_w = {i: 8 for i in range(1, 8)}   # sane floor per column
        for row_cells in ws.iter_rows():
            for cell in row_cells:
                if cell.value is None or cell.column > 7:
                    continue
                # Approximate character width; number_format adds ~2 chars
                raw = str(cell.value)
                nf  = cell.number_format or ""
                extra = 2 if nf and nf not in ("General", "@") else 0
                length = max(len(raw) + extra, 10)
                col_min_w[cell.column] = max(col_min_w.get(cell.column, 8), length)

        for col_idx, width in col_min_w.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = min(width + 2, 36)

        # Freeze rows above data table
        ws.freeze_panes = "A7"

        try:
            wb.save(path)
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            # Report written — redraw the comparison figure from the file
            self._trigger_model_plot(path)
        except Exception as exc:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Export failed", str(exc))

    # ── auto model-comparison plot ─────────────────────────────────────────────

    def _trigger_model_plot(self, xlsx_path: str):
        """Redraw the model comparison figure from the saved Excel report.

        Called once the report has been written, so the PNG is derived from
        exactly the data in ``calibration_report.xlsx``. Apply does NOT
        trigger this — it only writes the coefficients into the app.
        """

        def _worker():
            try:
                from tools.calibrate.plot_model_comparison import run_comparison_from_xlsx
                from tools.calibrate.verify import run_full_analysis_from_xlsx
                run_comparison_from_xlsx(xlsx_path)
                run_full_analysis_from_xlsx(xlsx_path)
                print("[calibrate] all figures saved")
            except Exception as exc:
                import traceback
                traceback.print_exc()
                print("[calibrate] figure generation failed:", exc)

        from PySide6.QtCore import QRunnable, QThreadPool

        class _PlotRunner(QRunnable):
            def run(self):
                _worker()

        QThreadPool.globalInstance().start(_PlotRunner())

    # ── theme ─────────────────────────────────────────────────────────────────

    def _apply_plot_theme(self):
        if not self._plot_ready:
            return
        t = _T[self._light]
        br, bg_, bb = t["plot_bg"]
        gr, gg, gb  = t["grid"]
        mr, mg, mb  = t["muted_rgb"]
        ar, ag, ab  = t["accent_rgb"]
        lr, lg, lb  = t["locked_pt"]

        self._plot.setBackground(pg.mkColor(br, bg_, bb))
        for ax_name in ("left", "bottom"):
            ax = self._plot.getAxis(ax_name)
            ax.setTextPen(pg.mkPen((mr, mg, mb)))
            ax.setPen(pg.mkPen((gr, gg, gb)))
        self._curve_item.setPen(pg.mkPen((ar, ag, ab), width=2))
        self._scatter_item.setBrush(pg.mkBrush((lr, lg, lb)))

    def apply_theme(self, is_light: bool):
        self._light = is_light
        t = _T[is_light]

        self._frame.setStyleSheet(f"""
            QFrame#cal_frame {{
                background: {t["win_bg"]};
                border-radius: 12px;
            }}
        """)
        self.setStyleSheet(f"""
            QWidget#cal_titlebar {{
                background: {t["titlebar_bg"]};
                border-top-left-radius: 12px;
                border-top-right-radius: 12px;
            }}
            QLabel#cal_title {{
                font-size: 13px; font-weight: 600;
                color: {t["title_text"]}; background: transparent;
            }}
            QPushButton#cal_close {{
                background: {t["close_bg"]}; color: {t["muted"]};
                border: none; border-radius: 6px; font-size: 13px;
            }}
            QPushButton#cal_close:hover {{
                background: {t["close_hover"]}; color: white;
            }}
            QWidget#cal_body {{ background: transparent; }}
            QWidget#cal_plot_container {{ background: transparent; border: none; }}
            QFrame#cal_left_panel {{
                background: {t["panel_bg"]};
                border: 1px solid {t["panel_border"]};
                border-radius: 8px;
            }}
            QFrame#cal_right_panel {{
                background: {t["panel_bg"]};
                border: 1px solid {t["panel_border"]};
                border-radius: 8px;
            }}
            QLabel#cal_sec_hdr {{
                font-size: 12px; font-weight: 600;
                color: {t["text"]}; background: transparent;
            }}
            QLabel#cal_ch_lbl {{
                color: {t["muted"]}; background: transparent; font-size: 11px;
            }}
            QComboBox#cal_ch_combo {{
                background: {t["col_hdr"]}; color: {t["text"]};
                border: none; border-radius: 4px;
                padding: 1px 4px; font-size: 11px;
            }}
            QComboBox#cal_ch_combo::drop-down {{ border: none; width: 12px; }}
            QWidget#cal_col_bar {{
                background: {t["col_hdr"]}; border-radius: 4px;
            }}
            QLabel#cal_col_hdr {{
                font-size: 10px; color: {t["muted"]}; background: transparent;
            }}
            QScrollArea#cal_scroll, QWidget#cal_rows_widget {{
                background: transparent; border: none;
            }}
            QScrollBar:vertical {{
                background: transparent; width: 6px; margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: {t["scrollbar"]}; border-radius: 3px; min-height: 20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
            QWidget#cal_eq_bar {{
                background: {t["eq_bg"]}; border-radius: 6px;
            }}
            QLabel#cal_eq {{
                font-size: 11px; color: {t["subtext"]};
                background: transparent; font-family: Consolas, monospace;
            }}
            QPushButton#cal_excel_btn {{
                background: {"#1e3a5f" if not is_light else "#2f6fd0"};
                color: #ffffff; border: none; border-radius: 4px;
                font-size: 11px; font-weight: 600; padding: 2px 6px;
            }}
            QPushButton#cal_excel_btn:hover {{
                background: {"#2a5080" if not is_light else "#1f5cb8"};
            }}
            QPushButton#cal_excel_btn:disabled {{
                background: {"rgba(255,255,255,0.08)" if not is_light else "rgba(0,0,0,0.08)"};
                color: {t["muted"]};
            }}
            QPushButton#cal_apply_btn {{
                background: {"#1a4d2e" if not is_light else "#2e7d32"};
                color: #ffffff; border: none; border-radius: 4px;
                font-size: 11px; font-weight: 600; padding: 2px 6px;
            }}
            QPushButton#cal_apply_btn:hover {{
                background: {"#256040" if not is_light else "#1b5e20"};
            }}
            QPushButton#cal_apply_btn:disabled {{
                background: {"rgba(255,255,255,0.08)" if not is_light else "rgba(0,0,0,0.08)"};
                color: {t["muted"]};
            }}
            QPushButton {{
                background: {t["col_hdr"]}; color: {t["text"]};
                border: none; border-radius: 5px;
                padding: 3px 10px; font-size: 11px;
            }}
            QPushButton:hover {{ background: {t["panel_border"]}; }}
        """)

        self._apply_plot_theme()
        for row in self._rows:
            row.apply_theme(is_light)
        self._refresh()


def main():
    app = QApplication(sys.argv)
    win = CalibrateWindow(is_light=False)
    win.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()

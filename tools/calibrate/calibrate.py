"""Calibrate — interactive power-law (P = A·R^B) fitting window.

Receives live R/kPa data from PressurePage each frame.
All rows track the same channel (selected globally at the top).
Click Confirm to freeze a sample as a calibration knot. Frozen knots drive a
least-squares log-log fit whose curve is drawn in real time. The window
maintains its own (A, B) pair and never writes back to the pressure_curve module.

Chart backend: pyqtgraph (no matplotlib dependency).
PlotWidget is created lazily on first showEvent so QApplication exists first.
All pyqtgraph colour helpers receive plain (r,g,b) tuples — QColor objects are
NOT passed to pg.mkPen / pg.mkBrush / pg.mkColor because pyqtgraph 0.14 on
PySide6 rejects them in certain call paths.
"""
import sys
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal, Slot, QPoint
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QSizePolicy,
    QVBoxLayout, QWidget, QPushButton, QComboBox, QScrollArea, QFrame,
)

sys.path.insert(0, str(Path(__file__).parent))
import fitting as fit_module

_DEFAULT_ROWS = 12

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
        self._live_kpa = None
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

        self._r_lbl = QLabel("—")
        self._r_lbl.setFixedWidth(90)
        self._r_lbl.setAlignment(Qt.AlignCenter)
        self._r_lbl.setObjectName("row_r")
        lay.addWidget(self._r_lbl)

        self._kpa_lbl = QLabel("—")
        self._kpa_lbl.setFixedWidth(80)
        self._kpa_lbl.setAlignment(Qt.AlignCenter)
        self._kpa_lbl.setObjectName("row_kpa")
        lay.addWidget(self._kpa_lbl)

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

    def feed(self, r: float, kpa: "float | None"):
        if self._locked:
            return
        self._live_r   = r
        self._live_kpa = kpa
        self._update_labels()

    def _update_labels(self):
        r   = self._lock_r   if self._locked else self._live_r
        kpa = self._lock_kpa if self._locked else self._live_kpa
        self._r_lbl.setText(f"{r:.0f} KΩ"      if r   else "—")
        self._kpa_lbl.setText(f"{kpa:.3f} kPa" if kpa is not None else "—")

    def _toggle_lock(self):
        if not self._locked:
            self._lock_r   = self._live_r
            self._lock_kpa = self._live_kpa
            self._locked   = True
            self._ok_btn.setText("Unlock")
        else:
            self._locked   = False
            self._lock_r   = None
            self._lock_kpa = None
            self._ok_btn.setText("Confirm")
        self._update_labels()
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
            QLabel#row_r, QLabel#row_kpa {{
                color: {tc}; font-size: 12px; background: transparent;
                border: none; font-family: Consolas, monospace;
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

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Power-Law Calibration")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(1020, 600)
        self.setMinimumSize(760, 440)

        self._light      = is_light
        self._rows:  "list[_PointRow]" = []
        self._live_r     = [0.0] * 4
        self._live_kpa   = [None] * 4
        self._drag_pos:  "QPoint | None" = None
        self._plot_ready = False

        self._plot:         "pg.PlotWidget | None" = None
        self._curve_item:   "pg.PlotDataItem | None" = None
        self._scatter_item: "pg.ScatterPlotItem | None" = None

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

    def feed_live(self, res: "list[float]", kpa: "list[float | None]"):
        self._live_r   = list(res)
        self._live_kpa = list(kpa)
        ch = self._current_ch()
        for row in self._rows:
            row.feed(self._live_r[ch], self._live_kpa[ch])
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
        self._title_lbl = QLabel("Power-Law Calibration")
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
        for txt, w in [("Resistance (KΩ)", 90), ("Pressure (kPa)", 80)]:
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

        # equation bar
        self._eq_bar = QWidget()
        self._eq_bar.setObjectName("cal_eq_bar")
        self._eq_bar.setFixedHeight(32)
        eq_lay = QHBoxLayout(self._eq_bar)
        eq_lay.setContentsMargins(10, 0, 10, 0)
        self._eq_lbl = QLabel("")
        self._eq_lbl.setObjectName("cal_eq")
        self._eq_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._eq_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        eq_lay.addWidget(self._eq_lbl)
        right_lay.addWidget(self._eq_bar)

        body_lay.addWidget(self._right_panel, 1)
        frame_lay.addWidget(body, 1)

    # ── channel change ────────────────────────────────────────────────────────

    @Slot()
    def _on_ch_changed(self):
        ch = self._current_ch()
        for row in self._rows:
            row.feed(self._live_r[ch], self._live_kpa[ch])
        self._refresh()

    # ── row management ────────────────────────────────────────────────────────

    def _add_row(self, refresh: bool = True):
        idx = len(self._rows)
        row = _PointRow(idx, self._light, self._rows_widget)
        row.confirmed.connect(self._refresh)
        row.removed.connect(self._remove_row)
        self._rows_lay.insertWidget(self._rows_lay.count() - 1, row)
        self._rows.append(row)
        ch = self._current_ch()
        row.feed(self._live_r[ch], self._live_kpa[ch])
        if refresh:
            self._refresh()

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
        self._refresh()

    def _clear_all(self):
        for row in list(self._rows):
            self._rows_lay.removeWidget(row)
            row.setParent(None)
            row.deleteLater()
        self._rows.clear()
        if self._plot_ready:
            self._curve_item.setData([], [])
            self._scatter_item.setData([])
        self._eq_lbl.setText("")

    # ── fit & draw ────────────────────────────────────────────────────────────

    def _refresh(self, *_):
        if not self._plot_ready:
            return

        t = _T[self._light]
        lr, lg, lb = t["locked_pt"]
        locked = [r.locked_pt() for r in self._rows if r.locked_pt()]

        if not locked:
            self._curve_item.setData([], [])
            self._scatter_item.setData([])
            self._eq_lbl.setText("Confirm calibration points to fit the curve.")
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

        # Fit — P = A·R^B  →  R = (P/A)^(1/B)
        xs = np.array(r_pts, dtype=float)
        ys = np.array(p_pts, dtype=float)
        result = fit_module.power_law_fit(xs, ys) if len(locked) >= 2 else None

        if result is not None:
            amp, expo = result
            p_lo   = max(1e-4, float(np.min(ys)))
            p_hi   = float(np.max(ys))
            p_eval = np.linspace(p_lo, p_hi, 500)
            with np.errstate(invalid='ignore', divide='ignore'):
                r_eval = (p_eval / amp) ** (1.0 / expo)
            ok = np.isfinite(r_eval) & np.isfinite(p_eval) & (r_eval > 0)
            self._curve_item.setData(
                p_eval[ok].tolist() if ok.any() else [],
                r_eval[ok].tolist() if ok.any() else [],
            )

            used = (xs > 0) & (ys > 0)
            r2 = fit_module.r_squared(ys[used], amp * xs[used] ** expo)
            self._eq_lbl.setText(
                f"P = {amp:.5g} · R^({expo:.5g})    "
                f"R² = {r2:.4f}    ({len(locked)} locked pts)"
            )

            # Clamp axes to locked-point range; prevents R→∞ asymptote
            self._plot.setXRange(0, max(p_pts) * 1.25, padding=0)
            self._plot.setYRange(0, max(r_pts) * 1.25, padding=0)
        else:
            self._curve_item.setData([], [])
            self._eq_lbl.setText(f"Need ≥ 2 locked points  ({len(locked)} so far)")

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

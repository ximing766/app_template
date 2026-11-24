"""Calibrate — interactive power-law (P = A·R^B) fitting window.

Receives live R/kPa data from PressurePage each frame.
Each row tracks one live channel; click Confirm to freeze that sample as a
calibration knot. Frozen knots drive a least-squares log-log fit whose curve
is drawn in real time. The window maintains its own (A, B) pair and never
writes back to the pressure_curve module.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use('QtAgg')
matplotlib.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Segoe UI', 'DejaVu Sans']
matplotlib.rcParams['axes.unicode_minus'] = False

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal, Slot, QPoint
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QSizePolicy,
    QVBoxLayout, QWidget, QPushButton, QComboBox, QScrollArea, QFrame,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

sys.path.insert(0, str(Path(__file__).parent))
import fitting as fit_module

# ── theme tokens ──────────────────────────────────────────────────────────────
_T = {
    False: {
        "win_bg":       "#1a1d24",
        "titlebar_bg":  "#13151a",
        "title_text":   "#c8d0de",
        "close_bg":     "#2a2e38",
        "close_hover":  "#c0392b",
        "panel_bg":     "#1e222b",
        "panel_border": "rgba(255,255,255,0.07)",
        "plot_bg":      "#1e222b",
        "plot_fg":      "#1a1d24",
        "grid":         "#2d3340",
        "accent":       "#4f8ef7",
        "muted":        "#7a8494",
        "text":         "#c8d0de",
        "subtext":      "#9aa3b0",
        "row_bg":       "#22262f",
        "row_locked":   "#1f2d4a",
        "row_border":   "rgba(255,255,255,0.05)",
        "locked_border":"rgba(79,142,247,0.45)",
        "btn_confirm":  "#2d4a7a",
        "btn_confirm_h":"#3d64a8",
        "btn_locked":   "#4f8ef7",
        "btn_locked_h": "#6ba3ff",
        "btn_del":      "#3a2020",
        "btn_del_h":    "#c0392b",
        "pending_pt":   "#e8a020",
        "locked_pt":    "#4f8ef7",
        "col_hdr":      "#3c4455",
        "eq_bg":        "#13151a",
    },
    True: {
        "win_bg":       "#f0f2f6",
        "titlebar_bg":  "#e4e8f0",
        "title_text":   "#2c3e50",
        "close_bg":     "#dce0ea",
        "close_hover":  "#e74c3c",
        "panel_bg":     "#ffffff",
        "panel_border": "rgba(0,0,0,0.07)",
        "plot_bg":      "#ffffff",
        "plot_fg":      "#f0f2f6",
        "grid":         "#dde1ea",
        "accent":       "#2f6fd0",
        "muted":        "#6b7280",
        "text":         "#1e2a3a",
        "subtext":      "#6b7280",
        "row_bg":       "#f7f9fc",
        "row_locked":   "#e8f0fb",
        "row_border":   "rgba(0,0,0,0.06)",
        "locked_border":"rgba(47,111,208,0.4)",
        "btn_confirm":  "#dce8fb",
        "btn_confirm_h":"#c0d8f8",
        "btn_locked":   "#2f6fd0",
        "btn_locked_h": "#1f5cb8",
        "btn_del":      "#fce8e8",
        "btn_del_h":    "#e74c3c",
        "pending_pt":   "#d97706",
        "locked_pt":    "#2f6fd0",
        "col_hdr":      "#e8ecf4",
        "eq_bg":        "#e4e8f0",
    },
}


# ── matplotlib canvas ─────────────────────────────────────────────────────────

class _Canvas(FigureCanvas):
    def __init__(self, is_light: bool, parent=None):
        self._is_light = is_light
        t = _T[is_light]
        self.fig = Figure(facecolor=t["plot_fg"], constrained_layout=True)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setParent(parent)
        self._style()

    def _style(self):
        t = _T[self._is_light]
        ax = self.ax
        ax.clear()
        ax.set_facecolor(t["plot_bg"])
        ax.grid(True, alpha=0.5, linestyle='--', linewidth=0.7, color=t["grid"])
        ax.tick_params(colors=t["muted"], labelsize=8)
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)
        for side in ('left', 'bottom'):
            ax.spines[side].set_color(t["grid"])
            ax.spines[side].set_linewidth(0.8)
        self.fig.patch.set_facecolor(t["plot_fg"])

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        self._style()
        self.draw_idle()

    def reset(self):
        self._style()


# ── calibration point row ─────────────────────────────────────────────────────

class _PointRow(QWidget):
    confirmed = Signal(int)   # row index — fired on confirm and on unlock
    removed   = Signal(int)

    def __init__(self, index: int, is_light: bool, parent=None):
        super().__init__(parent)
        self._idx       = index
        self._light     = is_light
        self._live_r    = 0.0
        self._live_kpa  = None
        self._lock_r    = None
        self._lock_kpa  = None
        self._locked    = False
        self._build()
        self._restyle()

    # ── build ─────────────────────────────────────────────────────────────────

    def _build(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(8)

        self._ch = QComboBox()
        self._ch.setFixedSize(50, 26)
        for i in range(1, 5):
            self._ch.addItem(f"CH{i}", i - 1)
        lay.addWidget(self._ch)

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
        self._ok_btn.setFixedSize(60, 26)
        self._ok_btn.setCursor(Qt.PointingHandCursor)
        self._ok_btn.clicked.connect(self._toggle_lock)
        lay.addWidget(self._ok_btn)

        self._del_btn = QPushButton("✕")
        self._del_btn.setFixedSize(26, 26)
        self._del_btn.setCursor(Qt.PointingHandCursor)
        self._del_btn.clicked.connect(lambda: self.removed.emit(self._idx))
        lay.addWidget(self._del_btn)

    # ── live data ─────────────────────────────────────────────────────────────

    def feed(self, res: "list[float]", kpa: "list[float|None]"):
        if self._locked:
            return
        ch = self._ch.currentData()
        self._live_r   = res[ch] if res else 0.0
        self._live_kpa = kpa[ch] if kpa else None
        self._update_labels()

    def _update_labels(self):
        r   = self._lock_r   if self._locked else self._live_r
        kpa = self._lock_kpa if self._locked else self._live_kpa
        self._r_lbl.setText(f"{r:.0f} KΩ"   if r   else "—")
        self._kpa_lbl.setText(f"{kpa:.3f} kPa" if kpa is not None else "—")

    # ── lock / unlock ─────────────────────────────────────────────────────────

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

    # ── data export ───────────────────────────────────────────────────────────

    @property
    def is_locked(self) -> bool:
        return self._locked

    def locked_pt(self) -> "tuple[float,float]|None":
        if self._locked and self._lock_r and self._lock_kpa is not None:
            return (self._lock_r, self._lock_kpa)
        return None

    def live_pt(self) -> "tuple[float,float]|None":
        if self._live_r and self._live_kpa is not None:
            return (self._live_r, self._live_kpa)
        return None

    # ── theme ─────────────────────────────────────────────────────────────────

    def apply_theme(self, is_light: bool):
        self._light = is_light
        self._restyle()

    def _restyle(self):
        t = _T[self._light]
        bg     = t["row_locked"] if self._locked else t["row_bg"]
        border = t["locked_border"] if self._locked else t["row_border"]
        tc     = t["accent"]  if self._locked else t["text"]
        ok_bg  = t["btn_locked"]   if self._locked else t["btn_confirm"]
        ok_hov = t["btn_locked_h"] if self._locked else t["btn_confirm_h"]
        ok_col = "#ffffff" if self._locked else t["accent"]
        self.setStyleSheet(f"""
            _PointRow, QWidget {{
                background: {bg};
                border: 1px solid {border};
                border-radius: 6px;
            }}
            QLabel#row_r, QLabel#row_kpa {{
                color: {tc}; font-size: 12px; background: transparent;
                font-family: Consolas, monospace;
            }}
            QComboBox {{
                background: {t["col_hdr"]}; color: {t["text"]};
                border: none; border-radius: 4px;
                padding: 1px 4px; font-size: 11px;
            }}
            QComboBox::drop-down {{ border: none; width: 12px; }}
            QPushButton#ok {{ border: none; }}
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
    """Frameless calibration window — owns its own (A, B) fit parameters."""

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Power-Law Calibration")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.resize(1020, 600)
        self.setMinimumSize(760, 440)

        self._light      = is_light
        self._rows:  "list[_PointRow]" = []
        self._live_r     = [0.0] * 4
        self._live_kpa   = [None] * 4
        self._drag_pos:  "QPoint|None" = None

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._refresh)

        self._build_ui()
        self._add_row()
        self.apply_theme(is_light)
        self._refresh()

    # ── external data feed ───────────────────────────────────────────────────

    def feed_live(self, res: "list[float]", kpa: "list[float|None]"):
        self._live_r   = list(res)
        self._live_kpa = list(kpa)
        for row in self._rows:
            row.feed(self._live_r, self._live_kpa)
        self._timer.start(80)

    # ── drag (frameless window move) ─────────────────────────────────────────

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

        # ── custom title bar ──────────────────────────────────────────────────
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
        outer.addWidget(self._titlebar)

        # ── body ──────────────────────────────────────────────────────────────
        body = QWidget()
        body.setObjectName("cal_body")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(12, 10, 12, 12)
        body_lay.setSpacing(12)

        # ── left panel ────────────────────────────────────────────────────────
        left = QWidget()
        left.setObjectName("cal_left")
        left.setFixedWidth(320)
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(6)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._pts_lbl = QLabel("Calibration Points")
        self._pts_lbl.setObjectName("cal_sec_hdr")
        hdr.addWidget(self._pts_lbl, 1)
        self._add_btn = QPushButton("+ Add")
        self._add_btn.setFixedHeight(26)
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.clicked.connect(self._add_row)
        hdr.addWidget(self._add_btn)
        self._clr_btn = QPushButton("Clear")
        self._clr_btn.setFixedHeight(26)
        self._clr_btn.setCursor(Qt.PointingHandCursor)
        self._clr_btn.clicked.connect(self._clear_all)
        hdr.addWidget(self._clr_btn)
        left_lay.addLayout(hdr)

        # Column header bar
        col_bar = QWidget()
        col_bar.setObjectName("cal_col_bar")
        col_bar.setFixedHeight(24)
        cb_lay = QHBoxLayout(col_bar)
        cb_lay.setContentsMargins(8, 0, 8, 0)
        cb_lay.setSpacing(8)
        for txt, w in [("CH", 50), ("Resistance", 90), ("Pressure", 80)]:
            lbl = QLabel(txt)
            lbl.setFixedWidth(w)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setObjectName("cal_col_hdr")
            cb_lay.addWidget(lbl)
        cb_lay.addStretch()
        left_lay.addWidget(col_bar)

        # Scrollable rows area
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

        body_lay.addWidget(left)

        # ── right panel (chart + equation) ───────────────────────────────────
        right = QWidget()
        right.setObjectName("cal_right")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(6)

        self._canvas = _Canvas(self._light, self)
        right_lay.addWidget(self._canvas, 1)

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

        body_lay.addWidget(right, 1)
        outer.addWidget(body, 1)

    # ── row management ────────────────────────────────────────────────────────

    def _add_row(self):
        idx = len(self._rows)
        row = _PointRow(idx, self._light, self._rows_widget)
        row.confirmed.connect(self._refresh)
        row.removed.connect(self._remove_row)
        self._rows_lay.insertWidget(self._rows_lay.count() - 1, row)
        self._rows.append(row)
        row.feed(self._live_r, self._live_kpa)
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
        self._canvas.reset()
        self._eq_lbl.setText("")
        self._canvas.draw_idle()

    # ── fit & draw ────────────────────────────────────────────────────────────

    def _refresh(self, *_):
        t = _T[self._light]
        self._canvas.reset()
        ax = self._canvas.ax

        locked = [r.locked_pt() for r in self._rows if r.locked_pt()]
        # Only show first unlocked row's live point to reduce clutter
        pending = next((r.live_pt() for r in self._rows
                        if not r.is_locked and r.live_pt()), None)
        all_pts = locked + ([pending] if pending else [])

        if not all_pts:
            self._eq_lbl.setText("Add and confirm calibration points to fit the curve.")
            self._canvas.draw_idle()
            return

        if pending:
            ax.scatter([pending[0]], [pending[1]], s=48,
                       color=t["pending_pt"], zorder=5,
                       edgecolors='white', linewidths=0.6, alpha=0.9,
                       marker='D', label='Live (not confirmed)')

        if locked:
            ax.scatter([p[0] for p in locked], [p[1] for p in locked],
                       s=56, color=t["locked_pt"], zorder=4,
                       edgecolors='white', linewidths=0.8, label='Confirmed')

        # Fit uses locked points when >= 2, else all points
        fit_pts = locked if len(locked) >= 2 else all_pts
        xs = np.array([p[0] for p in fit_pts])
        ys = np.array([p[1] for p in fit_pts])
        result = fit_module.power_law_fit(xs, ys)

        if result is not None:
            amp, expo = result
            x_lo, x_hi = xs.min(), xs.max()
            # Extend curve slightly beyond the data range for readability
            margin = (x_hi - x_lo) * 0.08
            x_eval = np.linspace(max(1.0, x_lo - margin), x_hi + margin, 500)
            y_eval = fit_module.power_law_eval(x_eval, amp, expo)
            ok = np.isfinite(y_eval)
            if ok.any():
                ax.plot(x_eval[ok], y_eval[ok],
                        color=t["accent"], lw=2.0, zorder=3, alpha=0.92)

            used = (xs > 0) & (ys > 0)
            r2   = fit_module.r_squared(ys[used], amp * xs[used] ** expo)
            self._eq_lbl.setText(
                f"P = {amp:.5g} · R^({expo:.5g})    "
                f"R² = {r2:.4f}    "
                f"({len(locked)} locked pts)"
            )
        else:
            self._eq_lbl.setText(
                f"Need ≥ 2 valid locked points  ({len(locked)} so far)"
            )

        ax.set_xlabel("R (KΩ)", color=t["muted"], fontsize=8)
        ax.set_ylabel("P (kPa)", color=t["muted"], fontsize=8)
        if all_pts:
            leg = ax.legend(fontsize=8, framealpha=0.25,
                            labelcolor=t["subtext"],
                            facecolor=t["plot_bg"],
                            edgecolor=t["grid"])
            leg.get_frame().set_linewidth(0.5)
        self._canvas.draw_idle()

    # ── theme ─────────────────────────────────────────────────────────────────

    def apply_theme(self, is_light: bool):
        self._light = is_light
        t = _T[is_light]

        self.setStyleSheet(f"""
            QWidget {{ background: {t["win_bg"]}; color: {t["text"]}; }}

            QWidget#cal_titlebar {{
                background: {t["titlebar_bg"]};
                border-bottom: 1px solid {t["panel_border"]};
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

            QWidget#cal_body {{ background: {t["win_bg"]}; }}
            QWidget#cal_left  {{ background: transparent; }}
            QWidget#cal_right {{ background: transparent; }}

            QLabel#cal_sec_hdr {{
                font-size: 12px; font-weight: 600;
                color: {t["text"]}; background: transparent;
            }}
            QWidget#cal_col_bar {{
                background: {t["col_hdr"]}; border-radius: 5px;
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
                background: {t["col_hdr"]}; border-radius: 3px; min-height: 20px;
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

        self._canvas.apply_theme(is_light)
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

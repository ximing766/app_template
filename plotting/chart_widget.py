# -*- coding: utf-8 -*-
"""ScrollingChartWidget — a self-contained matplotlib rolling-window chart.

Usage::

    chart = ScrollingChartWidget(
        keys=["ch1", "ch2"],
        labels=["Temp (°C)", "Voltage (V)"],
        colors=["#568af2", "#4ec9b0"],
        window=250,
        parent=self,
    )
    chart.apply_theme(is_light=False)
    chart.append("ch1", value=25.3)   # call from a QTimer
"""

import math
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure


# App-palette-matched theme tables (mirrors base_page.py values)
_THEME = {
    False: {  # dark
        "fig_bg":   (24/255, 29/255, 37/255, 0.0),
        "ax_bg":    (24/255, 29/255, 37/255, 0.95),
        "fg":       "#e8eef7",
        "fg_muted": "#98a3b5",
        "leg_fc":   (38/255, 44/255, 54/255, 0.92),
    },
    True: {   # light
        "fig_bg":   (0.95, 0.96, 0.98, 0.92),
        "ax_bg":    (1.0,  1.0,  1.0,  0.88),
        "fg":       "#1f2733",
        "fg_muted": "#6b7686",
        "leg_fc":   (1.0, 1.0, 1.0, 0.85),
    },
}


class ScrollingChartWidget(QWidget):
    """Rolling-window line chart backed by matplotlib.

    Fully self-contained: owns Figure, Axes, and data buffers.
    Call :meth:`append` with new samples; call :meth:`apply_theme` on theme
    changes. The widget expands to fill whatever space its parent gives it.
    """

    def __init__(
        self,
        keys: List[str],
        labels: Optional[List[str]] = None,
        colors: Optional[List[str]] = None,
        window: int = 250,
        x_label: str = "Sample",
        y_label: str = "Value",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)

        self._keys   = keys
        self._labels = labels or keys
        self._colors = colors or ["#568af2", "#4ec9b0", "#f9826c",
                                   "#e5c07b", "#c678dd"]
        self._window = window
        self._x_label = x_label
        self._y_label = y_label

        self._data: Dict[str, Tuple[List[float], List[float]]] = {}
        self._lines: Dict[str, object] = {}   # key -> Line2D
        self._x_counter = 0

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        # Without a minimum the canvas' sizeHint collapses the chart to a sliver
        # inside a QScrollArea; Expanding still lets it grow into spare space.
        self.setMinimumHeight(280)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._fig = Figure()
        self._fig.patch.set_alpha(0)

        self._ax = self._fig.add_axes([0.07, 0.12, 0.88, 0.80])  # tight manual margins

        self._canvas = FigureCanvasQTAgg(self._fig)
        self._canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._canvas.setMinimumHeight(260)
        self._canvas.setStyleSheet("background: transparent;")
        layout.addWidget(self._canvas)

        for key, label, color in zip(
            self._keys, self._labels,
            (self._colors * math.ceil(len(self._keys) / max(len(self._colors), 1)))[:len(self._keys)]
        ):
            line, = self._ax.plot([], [], color=color, linewidth=1.8,
                                  label=label, solid_capstyle="round",
                                  solid_joinstyle="round", zorder=3)
            self._lines[key] = line
            self._data[key]  = ([], [])

        self._ax.set_xlim(0, self._window - 1)
        self._ax.set_xlabel(x_label, fontsize=8)
        self._ax.set_ylabel(y_label, fontsize=8)
        self._ax.tick_params(labelsize=7)
        self._ax.legend(loc="upper right", fontsize=7,
                        framealpha=0.88, edgecolor="none")
        self._ax.grid(False)
        self._ax.set_axisbelow(True)

        self.apply_theme(is_light=False)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def append(self, key: str, value: float, x: Optional[float] = None) -> None:
        """Append one sample. x auto-increments when omitted."""
        if x is None:
            x = float(self._x_counter)
            self._x_counter += 1

        xs, ys = self._data[key]
        xs.append(x)
        ys.append(value)
        if len(xs) > self._window:
            del xs[0]
            del ys[0]
        self._lines[key].set_data(xs, ys)

    def push(self) -> None:
        """Update x/y ranges and redraw. Call once per tick after all appends."""
        last_x = self._x_counter - 1
        if last_x >= self._window - 1:
            self._ax.set_xlim(last_x - self._window + 1, last_x)
        else:
            self._ax.set_xlim(0, self._window - 1)

        all_y = [v for xs, ys in self._data.values() for v in ys]
        if all_y:
            lo, hi = min(all_y), max(all_y)
            margin = max((hi - lo) * 0.08, abs(hi) * 0.03, 1.0)
            self._ax.set_ylim(lo - margin, hi + margin)

        self._canvas.draw_idle()

    def clear(self) -> None:
        """Reset all data buffers and return to x=0."""
        self._x_counter = 0
        for key in self._data:
            self._data[key] = ([], [])
            self._lines[key].set_data([], [])
        self._ax.set_xlim(0, self._window - 1)
        self._canvas.draw_idle()

    def apply_theme(self, is_light: bool) -> None:
        """Repaint axes, legend, and background for the given theme."""
        t = _THEME[is_light]
        ax = self._ax

        self._fig.patch.set_facecolor(t["fig_bg"])
        ax.set_facecolor(t["ax_bg"])

        for spine in ax.spines.values():
            spine.set_edgecolor(t["fg_muted"])
            spine.set_linewidth(0.8)

        ax.tick_params(colors=t["fg_muted"], labelsize=7, length=3, width=0.8)
        ax.xaxis.label.set_color(t["fg_muted"])
        ax.yaxis.label.set_color(t["fg_muted"])

        leg = ax.get_legend()
        if leg:
            leg.get_frame().set_facecolor(t["leg_fc"])
            leg.get_frame().set_edgecolor("none")
            for text in leg.get_texts():
                text.set_color(t["fg"])

        self._canvas.draw_idle()

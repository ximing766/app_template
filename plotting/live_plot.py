# -*- coding: utf-8 -*-
"""Theme-aware live parameter plotting.

The chart is rendered with matplotlib's QtAgg backend, which keeps a single,
permissively licensed plotting stack that follows the application theme.

Usage::

    plot = LivePlotWidget(title="Voltage", y_label="V")
    plot.add_curve("ch1", name="Channel 1", color="#568af2")
    plot.append("ch1", value=3.31)
    plot.clear()
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

try:  # optional dependency
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
    from matplotlib.figure import Figure
except Exception:  # pragma: no cover - missing optional dependency
    FigureCanvas = None
    Figure = None

MAX_POINTS = 5000

PLOT_COLORS = {
    False: {  # dark
        "background": "transparent",
        "axis": "#9aa3b0",
        "grid": "#3c4652",
        "text": "#c3ccdf",
    },
    True: {   # light
        "background": "transparent",
        "axis": "#6b7280",
        "grid": "#d7dde5",
        "text": "#2c3e50",
    },
}


@dataclass
class PlotCurveSpec:
    """Description of a single plotted series."""

    key: str
    name: str = ""
    color: str = "#568af2"
    width: float = 1.4
    auto_x: bool = True
    x: List[float] = field(default_factory=list)
    y: List[float] = field(default_factory=list)

    def trim(self, max_points: int = MAX_POINTS):
        if len(self.y) > max_points:
            extra = len(self.y) - max_points
            del self.y[:extra]
            if self.x:
                del self.x[:extra]


class LivePlotWidget(QWidget):
    """A small, theme-aware wrapper around a matplotlib FigureCanvas."""

    def __init__(self, title: str = "", x_label: str = "Sample",
                 y_label: str = "", parent=None):
        super().__init__(parent)
        self._curves: Dict[str, PlotCurveSpec] = {}
        self._lines: Dict[str, object] = {}
        self._glows: Dict[str, object] = {}
        self._sample_index = 0
        self._is_light = False
        self._title = title
        self._x_label = x_label
        self._y_label = y_label
        self._fixed_x = (None, None)
        self._fixed_y = (None, None)
        self._dirty = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        if FigureCanvas is None or Figure is None:
            self._canvas = None
            hint = QLabel(
                "matplotlib is not installed.\n"
                "Install it with: pip install matplotlib"
            )
            layout.addWidget(hint)
            self._placeholder = hint
            return

        self._placeholder = None
        self._fig = Figure(figsize=(4, 3), dpi=100)
        self._fig.patch.set_alpha(0.0)
        self._canvas = FigureCanvas(self._fig)
        self._canvas.setStyleSheet("background: transparent;")
        self._ax = self._fig.add_subplot(111)
        self._ax.set_facecolor((0, 0, 0, 0))
        self._fig.subplots_adjust(left=0.14, right=0.97, top=0.88, bottom=0.18)
        layout.addWidget(self._canvas, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._redraw)
        self._timer.start()
        self.apply_theme(False)

    # ------------------------------------------------------------------
    # Curves
    # ------------------------------------------------------------------

    def add_curve(self, key: str, name: str = "", color: str = "#568af2",
                  width: float = 1.4) -> PlotCurveSpec:
        spec = PlotCurveSpec(key=key, name=name or key, color=color, width=width)
        self._curves[key] = spec
        self._dirty = True
        if self._canvas is not None:
            glow, = self._ax.plot(
                [], [], color=color, linewidth=max(4.0, width * 3.5),
                alpha=0.14, solid_capstyle="round", zorder=2,
            )
            line, = self._ax.plot(
                [], [], color=color, linewidth=width,
                solid_capstyle="round", zorder=3,
            )
            self._glows[key] = glow
            self._lines[key] = line
        return spec

    def remove_curve(self, key: str):
        spec = self._curves.pop(key, None)
        line = self._lines.pop(key, None)
        glow = self._glows.pop(key, None)
        self._dirty = True
        if self._canvas is not None:
            for item in (glow, line):
                if item is not None:
                    item.remove()
        return spec

    def append(self, key: str, value: float, x: Optional[float] = None):
        spec = self._curves.get(key)
        if spec is None:
            spec = self.add_curve(key)
        if x is None:
            self._sample_index += 1
            x = float(self._sample_index)
        spec.x.append(float(x))
        spec.y.append(float(value))
        spec.trim()
        self._dirty = True

    def clear(self):
        for spec in self._curves.values():
            spec.x.clear()
            spec.y.clear()
        self._sample_index = 0
        self._dirty = True

    def clear_curves(self):
        for key in list(self._curves.keys()):
            self.remove_curve(key)
        self._sample_index = 0
        self._dirty = True

    # ------------------------------------------------------------------
    # Appearance
    # ------------------------------------------------------------------

    def _redraw(self):
        if self._canvas is None or not self._dirty:
            return
        self._dirty = False
        for key, spec in self._curves.items():
            line = self._lines.get(key)
            glow = self._glows.get(key)
            if line is None or glow is None:
                continue
            line.set_data(spec.x, spec.y)
            glow.set_data(spec.x, spec.y)

        colors = PLOT_COLORS[self._is_light]
        self._ax.set_title(self._title, color=colors["text"], fontsize=11,
                           fontweight="bold", pad=9)
        self._ax.set_xlabel(self._x_label, color=colors["axis"], fontsize=8)
        self._ax.set_ylabel(self._y_label, color=colors["axis"], fontsize=8)
        self._ax.tick_params(axis="both", colors=colors["axis"], labelsize=8)
        for side in self._ax.spines.values():
            side.set_color(colors["axis"])
            side.set_linewidth(0.8)
        self._ax.grid(True, color=colors["grid"], linewidth=0.6, alpha=0.9)

        if self._fixed_x[0] is not None and self._fixed_x[1] is not None:
            self._ax.set_xlim(self._fixed_x[0], self._fixed_x[1])
        else:
            self._ax.relim()
            self._ax.autoscale_view(scalex=True, scaley=False)
        if self._fixed_y[0] is not None and self._fixed_y[1] is not None:
            self._ax.set_ylim(self._fixed_y[0], self._fixed_y[1])
        else:
            self._ax.relim()
            self._ax.autoscale_view(scalex=False, scaley=True)
        self._canvas.draw_idle()

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        if self._canvas is None:
            if self._placeholder is not None:
                colors = PLOT_COLORS[is_light]
                self._placeholder.setStyleSheet(
                    f"color: {colors['text']}; background: transparent;"
                )
            return
        self._dirty = True
        self._redraw()

    def set_y_range(self, lower: Optional[float], upper: Optional[float]):
        self._fixed_y = (lower, upper)
        self._dirty = True

    def set_x_range(self, lower: Optional[float], upper: Optional[float]):
        self._fixed_x = (lower, upper)
        self._dirty = True

    def reset_view(self):
        self._fixed_x = (None, None)
        self._fixed_y = (None, None)
        self._dirty = True

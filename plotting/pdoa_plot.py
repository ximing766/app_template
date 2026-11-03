# -*- coding: utf-8 -*-
"""Real-time PDoA (Phase Difference of Arrival) plot.

The chart is rendered with matplotlib's QtAgg backend. Colours follow the
application theme and the canvas is transparent, which lets the page card
background show through.
"""

import re
from collections import deque

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

try:  # optional dependency, but required for the PDoA view
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
    from matplotlib.figure import Figure
except Exception:  # pragma: no cover - missing optional dependency
    FigureCanvas = None
    Figure = None


class PDoAPlotWidget(QWidget):
    """Scrolling time-series plot of PDoA values."""

    _PDOA_RE = re.compile(r"PDoA:\s*(-?\d+(?:\.\d+)?)")
    MAX_POINTS = 500

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._pdoa_data = deque(maxlen=self.MAX_POINTS)
        self._sample_data = deque(maxlen=self.MAX_POINTS)
        self._sample_count = 0
        self._prev_line_is_antenna_debug = False
        self._pending_update = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        if FigureCanvas is None or Figure is None:
            label = QLabel(
                "matplotlib is not installed.\n"
                "Install it with: pip install matplotlib"
            )
            label.setAlignment(Qt.AlignCenter)
            layout.addWidget(label)
            self._canvas = None
            self._ax = None
            self._line = None
            self._glow = None
            self._placeholder = None
            self._update_timer = None
            return

        self._fig = Figure(figsize=(4, 3), dpi=100)
        self._fig.patch.set_alpha(0.0)
        self._canvas = FigureCanvas(self._fig)
        self._canvas.setStyleSheet("background: transparent;")
        self._ax = self._fig.add_subplot(111)
        self._ax.set_facecolor((0, 0, 0, 0))
        self._fig.subplots_adjust(left=0.14, right=0.97, top=0.88, bottom=0.18)

        self._glow, = self._ax.plot(
            [], [], linewidth=6.0, alpha=0.14, solid_capstyle="round"
        )
        self._line, = self._ax.plot(
            [], [], linewidth=2.0, solid_capstyle="round"
        )
        self._placeholder = self._ax.text(
            0.5, 0.5, "Waiting for PDoA data",
            transform=self._ax.transAxes, ha="center", va="center",
            fontsize=10,
        )
        layout.addWidget(self._canvas, 1)

        self._update_timer = QTimer(self)
        self._update_timer.setInterval(33)   # ~30 FPS
        self._update_timer.timeout.connect(self._do_update)
        self._update_timer.start()
        self.apply_theme(is_light)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    def feed(self, text: str):
        """Extract the first PDoA value following an 'Antenna ID Debug' line."""
        for line in text.splitlines():
            if "Antenna ID Debug:" in line:
                self._prev_line_is_antenna_debug = True
                continue

            if self._prev_line_is_antenna_debug and "PDoA:" in line:
                match = self._PDOA_RE.search(line)
                if match:
                    try:
                        value = float(match.group(1))
                    except ValueError:
                        pass
                    else:
                        self._pdoa_data.append(value)
                        self._sample_data.append(self._sample_count)
                        self._sample_count += 1
                        self._pending_update = True
                self._prev_line_is_antenna_debug = False
                continue

            if self._prev_line_is_antenna_debug and "PDoA:" not in line:
                self._prev_line_is_antenna_debug = False

    def _do_update(self):
        if not self._pending_update or self._canvas is None:
            return
        values = list(self._pdoa_data)
        samples = list(self._sample_data)
        self._pending_update = False

        if values:
            self._glow.set_data(samples, values)
            self._line.set_data(samples, values)
            self._placeholder.set_visible(False)
            span = max(10, samples[-1] - samples[0] + 1)
            self._ax.set_xlim(samples[-1] - span + 1, samples[-1] + 1)
            low, high = min(values), max(values)
            pad = max(1.0, (high - low) * 0.18)
            self._ax.set_ylim(low - pad, high + pad)
        else:
            self._glow.set_data([], [])
            self._line.set_data([], [])
            self._placeholder.set_visible(True)
            self._ax.set_xlim(0, 10)
            self._ax.set_ylim(-5, 5)
        self._canvas.draw_idle()

    def clear(self):
        """Clear all samples and return to the waiting state."""
        self._pdoa_data.clear()
        self._sample_data.clear()
        self._sample_count = 0
        self._prev_line_is_antenna_debug = False
        self._pending_update = False
        if self._line is not None:
            self._line.set_data([], [])
            self._glow.set_data([], [])
            self._placeholder.set_visible(True)
            self._ax.set_xlim(0, 10)
            self._ax.set_ylim(-5, 5)
            self._canvas.draw_idle()

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------

    def apply_theme(self, is_light: bool):
        """Match the light/dark application theme."""
        self._is_light = is_light
        if self._canvas is None:
            return

        if is_light:
            text, grid, spine = "#2c3e50", "#d7dde5", "#a9b3bf"
            line, glow = "#2f6fd0", "#2f6fd0"
        else:
            text, grid, spine = "#becbd0", "#3c4652", "#59646f"
            line, glow = "#55a2ff", "#55a2ff"

        self._line.set_color(line)
        self._glow.set_color(glow)
        self._placeholder.set_color(text)
        self._ax.set_title(
            "PDoA - Azimuth (first PDoA)", color=text,
            fontsize=11, fontweight="bold", pad=9,
        )
        self._ax.set_xlabel("Sample", color=text, fontsize=8)
        self._ax.set_ylabel("PDoA (deg)", color=text, fontsize=8)
        self._ax.tick_params(axis="both", colors=text, labelsize=8)
        for side in self._ax.spines.values():
            side.set_color(spine)
            side.set_linewidth(0.8)
        self._ax.grid(True, color=grid, linewidth=0.6, alpha=0.9)
        self._canvas.draw_idle()


class PDoAPlotPanel(QWidget):
    """Container for the PDoA plot widget."""

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)
        self.plot = PDoAPlotWidget(is_light, self)
        layout.addWidget(self.plot, 1)
        self.apply_theme(is_light)

    def feed(self, text: str):
        self.plot.feed(text)

    def clear(self):
        self.plot.clear()

    def apply_theme(self, is_light: bool):
        self.plot.apply_theme(is_light)

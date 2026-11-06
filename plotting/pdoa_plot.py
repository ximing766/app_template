# -*- coding: utf-8 -*-
"""Real-time PDoA plot with the bearing derived from it.

The chart is rendered with matplotlib's QtAgg backend. Colours follow the
application theme and the canvas is transparent, which lets the page card
background show through.

Two series are drawn against the sample index:

* PDoA in degrees (left axis) - the raw phase difference of RX pair 1.
* Bearing in degrees (right axis) - computed from the PDoA on the host, see
  :mod:`plotting.aoa_from_pdoa`. The device ``Azimuth`` field is not used: it
  is a fixed sentinel because the module ships without a PDoA->angle table.
"""

from collections import deque

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from plotting.aoa_from_pdoa import PdoaAngleFilter, UwbAoAFrameParser

try:  # optional dependency, but required for the PDoA view
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
    from matplotlib.figure import Figure
except Exception:  # pragma: no cover - missing optional dependency
    FigureCanvas = None
    Figure = None


class PDoAPlotWidget(QWidget):
    """Scrolling time-series plot of PDoA and the bearing derived from it."""

    MAX_POINTS = 500

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._parser = UwbAoAFrameParser()
        self._angle_filter = PdoaAngleFilter()
        self._pdoa_data = deque(maxlen=self.MAX_POINTS)
        self._angle_data = deque(maxlen=self.MAX_POINTS)
        self._sample_data = deque(maxlen=self.MAX_POINTS)
        self._sample_count = 0
        self._pending_update = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)

        if FigureCanvas is None or Figure is None:
            label = QLabel(
                "matplotlib is not installed.\n"
                "Install it with: pip install matplotlib"
            )
            label.setAlignment(Qt.AlignCenter)
            layout.addWidget(label)
            self._canvas = None
            self._ax = None
            self._ax2 = None
            self._line = None
            self._glow = None
            self._angle_line = None
            self._placeholder = None
            self._update_timer = None
            return

        self._fig = Figure(figsize=(4, 3), dpi=100)
        self._fig.patch.set_alpha(0.0)
        self._canvas = FigureCanvas(self._fig)
        self._canvas.setStyleSheet("background: transparent;")
        self._ax = self._fig.add_subplot(111)
        self._ax.set_facecolor((0, 0, 0, 0))
        # Keep the plotting rectangle as large as possible: the twin axis only
        # needs room for its tick labels, everything else is wasted space.
        self._fig.subplots_adjust(left=0.085, right=0.895, top=0.94, bottom=0.12)

        self._glow, = self._ax.plot(
            [], [], linewidth=6.0, alpha=0.14, solid_capstyle="round"
        )
        self._line, = self._ax.plot(
            [], [], linewidth=2.0, solid_capstyle="round"
        )
        self._ax2 = self._ax.twinx()
        self._ax2.set_facecolor((0, 0, 0, 0))
        self._angle_line, = self._ax2.plot(
            [], [], linewidth=1.6, linestyle="--", solid_capstyle="round"
        )
        self._ax2.set_ylim(-90, 90)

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
        """Track the PDoA of RX pair 1 and the bearing derived from it."""
        changed = False
        for _distance, is_nlos, pdoa in self._parser.feed(text):
            angle = self._angle_filter.update(pdoa, is_nlos)
            if angle is None:
                continue
            self._pdoa_data.append(pdoa)
            self._angle_data.append(angle)
            self._sample_data.append(self._sample_count)
            self._sample_count += 1
            changed = True
        if changed:
            self._pending_update = True

    def _do_update(self):
        if not self._pending_update or self._canvas is None:
            return
        values = list(self._pdoa_data)
        samples = list(self._sample_data)
        angles = list(self._angle_data)
        self._pending_update = False

        if values:
            self._glow.set_data(samples, values)
            self._line.set_data(samples, values)
            self._angle_line.set_data(samples, angles)
            self._placeholder.set_visible(False)
            span = max(10, samples[-1] - samples[0] + 1)
            self._ax.set_xlim(samples[-1] - span + 1, samples[-1] + 1)
            low, high = min(values), max(values)
            pad = max(1.0, (high - low) * 0.18)
            self._ax.set_ylim(low - pad, high + pad)
            self._ax.set_title(
                "PDoA {:.1f} deg   ->   bearing {:+.1f} deg".format(
                    values[-1], angles[-1]),
                color=getattr(self, "_text_color", "#becbd0"),
                fontsize=11, fontweight="bold", pad=9,
            )
        else:
            self._glow.set_data([], [])
            self._line.set_data([], [])
            self._angle_line.set_data([], [])
            self._placeholder.set_visible(True)
            self._ax.set_xlim(0, 10)
            self._ax.set_ylim(-5, 5)
        self._canvas.draw_idle()

    def clear(self):
        """Clear all samples and return to the waiting state."""
        self._parser.reset()
        self._angle_filter.reset()
        self._pdoa_data.clear()
        self._angle_data.clear()
        self._sample_data.clear()
        self._sample_count = 0
        self._pending_update = False
        if self._line is not None:
            self._line.set_data([], [])
            self._glow.set_data([], [])
            self._angle_line.set_data([], [])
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
        if is_light:
            self._text_color, grid, spine = "#2c3e50", "#d7dde5", "#a9b3bf"
            line, glow, angle_color = "#2f6fd0", "#2f6fd0", "#d9822b"
        else:
            self._text_color, grid, spine = "#becbd0", "#3c4652", "#59646f"
            line, glow, angle_color = "#55a2ff", "#55a2ff", "#ffb454"

        if self._canvas is None:
            return

        text = self._text_color
        self._line.set_color(line)
        self._glow.set_color(glow)
        self._angle_line.set_color(angle_color)
        self._placeholder.set_color(text)
        self._ax.set_title(
            "PDoA - Angle (RX pair 1)", color=text,
            fontsize=11, fontweight="bold", pad=6,
        )
        self._ax.set_xlabel("Sample", color=text, fontsize=8, labelpad=2)
        self._ax.set_ylabel("PDoA (deg)", color=text, fontsize=8, labelpad=2)
        self._ax.tick_params(axis="both", colors=text, labelsize=8)
        self._ax2.set_ylabel("Bearing (deg)", color=angle_color, fontsize=8, labelpad=2)
        self._ax2.tick_params(axis="y", colors=angle_color, labelsize=8)
        for side in self._ax.spines.values():
            side.set_color(spine)
            side.set_linewidth(0.8)
        for side in self._ax2.spines.values():
            side.set_color(spine)
            side.set_linewidth(0.8)
        self._ax.grid(True, color=grid, linewidth=0.6, alpha=0.9)
        self._canvas.draw_idle()



class PDoAPlotPanel(QWidget):
    """Container for the PDoA plot widget."""

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.plot = PDoAPlotWidget(is_light, self)
        layout.addWidget(self.plot, 1)
        self.apply_theme(is_light)

    def feed(self, text: str):
        self.plot.feed(text)

    def clear(self):
        self.plot.clear()

    def apply_theme(self, is_light: bool):
        self.plot.apply_theme(is_light)

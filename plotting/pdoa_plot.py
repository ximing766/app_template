# -*- coding: utf-8 -*-
"""Real-time PDoA (Phase Difference of Arrival) plot using pyqtgraph.

Displays a scrolling time-series plot of PDoA values extracted from viki-decoded
UWB ranging logs. The first PDoA value corresponds to the azimuth angle.
"""

import re
from collections import deque

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

try:
    import pyqtgraph as pg
except ImportError:
    pg = None


class PDoAPlotWidget(QWidget):
    """Scrolling time-series plot of PDoA values."""

    _PDOA_RE = re.compile(r"PDoA:\s*(-?\d+(?:\.\d+)?)")
    MAX_POINTS = 500  # Number of points to display

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._pdoa_data = deque(maxlen=self.MAX_POINTS)
        self._time_data = deque(maxlen=self.MAX_POINTS)
        self._sample_count = 0
        self._prev_line_is_antenna_debug = False  # Track previous line
        self._pending_update = False  # Flag for pending updates
        self._last_update_time = 0  # Track last update time

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        if pg is None:
            from PySide6.QtWidgets import QLabel
            label = QLabel("pyqtgraph not available")
            label.setAlignment(Qt.AlignCenter)
            layout.addWidget(label)
            self._plot_widget = None
            self._curve = None
            self._update_timer = None
            return

        # Configure pyqtgraph for better performance
        pg.setConfigOptions(antialias=True, useOpenGL=False, background='k')

        self._plot_widget = pg.PlotWidget()
        # Set transparent background initially (will be updated by apply_theme)
        if not is_light:
            self._plot_widget.setBackground((0,0,0,0))
        else:
            self._plot_widget.setBackground('w')
        self._plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self._plot_widget.setLabel('left', 'PDoA', units='degrees')
        self._plot_widget.setLabel('bottom', 'Sample')

        # Set initial title color based on theme
        title_color = '#368cff' if is_light else '#55a2ff'
        self._plot_widget.setTitle('PDoA - Azimuth (First PDoA)', color=title_color, size='14pt')

        # Set initial axis colors based on theme
        axis_color = '#2c3e50' if is_light else '#becbd0'
        for axis in ['left', 'bottom']:
            axis_item = self._plot_widget.getAxis(axis)
            axis_item.setTextPen(axis_color)
            axis_item.setPen(axis_color)

        # Create the curve with optimizations
        pen = pg.mkPen(color='#55a2ff', width=2)
        self._curve = self._plot_widget.plot(pen=pen)
        self._curve.setDownsampling(auto=True, method='peak')
        self._curve.setClipToView(True)

        # Timer to throttle updates to 30 FPS max
        from PySide6.QtCore import QTimer
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(33)  # ~30 FPS
        self._update_timer.timeout.connect(self._do_update)
        self._update_timer.start()

        layout.addWidget(self._plot_widget)
        self.apply_theme(is_light)

    def feed(self, text: str):
        """Extract first PDoA value after 'Antenna ID Debug' line."""
        if pg is None or self._curve is None:
            return

        lines = text.splitlines()
        for line in lines:
            # Check if current line contains "Antenna ID Debug"
            if "Antenna ID Debug:" in line:
                self._prev_line_is_antenna_debug = True
                continue

            # If previous line was antenna debug and current line has PDoA, extract it
            if self._prev_line_is_antenna_debug and "PDoA:" in line:
                match = self._PDOA_RE.search(line)
                if match:
                    try:
                        pdoa_value = float(match.group(1))
                        self._pdoa_data.append(pdoa_value)
                        self._time_data.append(self._sample_count)
                        self._sample_count += 1
                        self._pending_update = True  # Mark that we have new data
                    except (ValueError, IndexError):
                        pass
                # Reset flag - we've processed the first PDoA after antenna debug
                self._prev_line_is_antenna_debug = False
                continue

            # Reset flag if we encounter any other line
            if self._prev_line_is_antenna_debug and "PDoA:" not in line:
                self._prev_line_is_antenna_debug = False

    def _do_update(self):
        """Throttled update method called by timer."""
        if self._pending_update and self._curve is not None:
            self._curve.setData(list(self._time_data), list(self._pdoa_data))
            self._pending_update = False

    def clear(self):
        """Clear all data and reset the plot."""
        self._pdoa_data.clear()
        self._time_data.clear()
        self._sample_count = 0
        self._prev_line_is_antenna_debug = False
        self._pending_update = False
        if self._curve is not None:
            self._curve.setData([], [])

    def apply_theme(self, is_light: bool):
        """Apply light or dark theme to the plot."""
        self._is_light = is_light
        if pg is None or self._plot_widget is None:
            return

        if is_light:
            text_color = '#2c3e50'
            bg_color = 'w'
        else:
            text_color = '#becbd0'
            bg_color = None  # Transparent background for dark theme

        # Update plot background
        self._plot_widget.setBackground(bg_color)

        # Update axis colors
        for axis in ['left', 'bottom']:
            axis_item = self._plot_widget.getAxis(axis)
            axis_item.setTextPen(text_color)
            axis_item.setPen(text_color)

        # Update title color
        if is_light:
            self._plot_widget.setTitle('PDoA - Azimuth (First PDoA)', color='#368cff', size='14pt')
        else:
            self._plot_widget.setTitle('PDoA - Azimuth (First PDoA)', color='#55a2ff', size='14pt')

        # Update grid
        self._plot_widget.showGrid(x=True, y=True, alpha=0.3)


class PDoAPlotPanel(QWidget):
    """Container for PDoA plot widget."""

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


# -*- coding: utf-8 -*-
"""Theme-aware live plotting widget built on pyqtgraph."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

try:
    import pyqtgraph as pg
except Exception:
    pg = None

MAX_POINTS    = 5000
_X_TICK_COUNT = 6
_Y_TICK_COUNT = 5
_CURVE_WIDTH  = 2.5
_DOT_SIZE     = 10
_LABEL_PX_MIN = 18

PLOT_COLORS = {
    False: {
        "background":    (32, 37, 46, 135),
        "axis":          "#9aa3b0",
        "text":          "#c3ccdf",
        "legend_bg":     (38, 44, 54, 135),
        "legend_border": "#3a4254",
    },
    True: {
        "background":    (255, 255, 255, 135),
        "axis":          "#6b7280",
        "text":          "#2c3e50",
        "legend_bg":     (255, 255, 255, 135),
        "legend_border": "#c8cdd8",
    },
}


@dataclass
class PlotCurveSpec:
    key: str
    name: str = ""
    color: str = "#568af2"
    width: float = _CURVE_WIDTH
    x: List[float] = field(default_factory=list)
    y: List[float] = field(default_factory=list)

    def trim(self, max_points: int = MAX_POINTS):
        if len(self.y) > max_points:
            extra = len(self.y) - max_points
            del self.y[:extra]
            del self.x[:extra]


class PyqtgraphChart(QWidget):

    def __init__(self, title: str = "", y_label: str = "",
                 window: int = 250, parent=None):
        super().__init__(parent)
        self._curves:     Dict[str, PlotCurveSpec] = {}
        self._plot_items: Dict[str, object]        = {}
        self._dot_items:  Dict[str, object]        = {}
        self._lbl_items:  Dict[str, object]        = {}
        self._sample_index = 0
        self._is_light = False
        self._window = window

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        if pg is None:
            self._plot = None
            hint = QLabel("pyqtgraph is not installed.\npip install pyqtgraph")
            hint.setAlignment(Qt.AlignCenter)
            layout.addWidget(hint)
            self._placeholder = hint
            return

        self._placeholder = None
        pg.setConfigOptions(antialias=True, useOpenGL=False)

        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtGui import QColor

        _bg = QColor(*PLOT_COLORS[False]["background"])
        self._plot = pg.PlotWidget(background=_bg)
        self._plot.setAttribute(_Qt.WA_TranslucentBackground, True)
        self._plot.setStyleSheet("background: transparent;")
        self._plot.scene().setBackgroundBrush(_Qt.transparent)
        vp = self._plot.viewport()
        vp.setAttribute(_Qt.WA_TranslucentBackground, True)
        vp.setAutoFillBackground(False)

        pi = self._plot.getPlotItem()

        x_axis = pi.getAxis("bottom")
        x_axis.setLabel("")
        x_axis.showLabel(False)
        x_axis.setStyle(tickLength=-5, autoExpandTextSpace=False)

        y_axis = pi.getAxis("left")
        y_axis.setStyle(tickLength=-5, autoExpandTextSpace=False)
        if y_label:
            self._plot.setLabel("left", y_label)

        if title:
            self._plot.setTitle(title, color=PLOT_COLORS[False]["text"])

        pi.setDownsampling(auto=True, mode="peak")
        pi.setClipToView(True)
        self._plot.showGrid(x=False, y=False)

        legend = pi.addLegend(offset=(-12, 12),
                              labelTextColor=PLOT_COLORS[False]["text"])
        legend.setBrush(pg.mkBrush(*PLOT_COLORS[False]["legend_bg"]))
        legend.setPen(pg.mkPen(PLOT_COLORS[False]["legend_border"], width=1))

        self._plot.setXRange(0, self._window - 1, padding=0)
        self.setMinimumHeight(300)
        layout.addWidget(self._plot)

        self.apply_theme(False)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _nice_step(self, span: float, target_count: int) -> float:
        if span <= 0:
            return 1.0
        raw = span / target_count
        exp = 10 ** (len(str(int(max(raw, 1)))) - 1)
        return max(round(raw / exp) * exp, 1.0)

    def _update_x_ticks(self, x_min: float, x_max: float):
        if self._plot is None:
            return
        step = self._nice_step(x_max - x_min, _X_TICK_COUNT)
        self._plot.getPlotItem().getAxis("bottom").setTickSpacing(
            major=step, minor=step / 2)

    def _update_y_ticks(self):
        if self._plot is None:
            return
        vb = self._plot.getPlotItem().getViewBox()
        y_min, y_max = vb.viewRange()[1]
        step = self._nice_step(y_max - y_min, _Y_TICK_COUNT)
        self._plot.getPlotItem().getAxis("left").setTickSpacing(
            major=step, minor=step / 2)

    def _update_tips(self):
        if self._plot is None or not self._curves:
            return

        tips = []
        for key, spec in self._curves.items():
            if spec.x and spec.y:
                tips.append((spec.x[-1], spec.y[-1], key))
        if not tips:
            return

        vb     = self._plot.getPlotItem().getViewBox()
        vrange = vb.viewRange()[1]
        px_h   = vb.height()
        if px_h > 0 and vrange[1] != vrange[0]:
            data_min_gap = (vrange[1] - vrange[0]) / px_h * _LABEL_PX_MIN
        else:
            data_min_gap = 0.0

        tips.sort(key=lambda t: t[1], reverse=True)

        adjusted_y = [tips[0][1]]
        for i in range(1, len(tips)):
            prev_y = adjusted_y[-1]
            raw_y  = tips[i][1]
            adjusted_y.append(prev_y - data_min_gap if prev_y - raw_y < data_min_gap else raw_y)

        for i, (x, raw_y, key) in enumerate(tips):
            dot = self._dot_items.get(key)
            if dot is not None:
                dot.setData([x], [raw_y])
            lbl = self._lbl_items.get(key)
            if lbl is not None:
                lbl.setText(f"{raw_y:.1f}")
                lbl.setPos(x, adjusted_y[i])
                # Anchor right: label grows leftward from the dot so it
                # never overflows the right edge of the ViewBox.
                lbl.setAnchor((1.05, 1.2))

    # ------------------------------------------------------------------
    # Curves
    # ------------------------------------------------------------------

    def add_curve(self, key: str, name: str = "", color: str = "#568af2",
                  width: float = _CURVE_WIDTH) -> PlotCurveSpec:
        spec = PlotCurveSpec(key=key, name=name or key, color=color, width=width)
        self._curves[key] = spec

        if self._plot is not None:
            pen  = pg.mkPen(color=color, width=width, cosmetic=True)
            item = self._plot.plot([], [], pen=pen, name=spec.name)
            self._plot_items[key] = item

            dot = pg.ScatterPlotItem(
                size=_DOT_SIZE, pen=pg.mkPen(None),
                brush=pg.mkBrush(color), symbol="o", pxMode=True)
            self._plot.addItem(dot)
            self._dot_items[key] = dot

            lbl = pg.TextItem(text="", color=color, anchor=(1.05, 1.2))
            lbl.setZValue(10)
            self._plot.addItem(lbl)
            self._lbl_items[key] = lbl

        return spec

    def remove_curve(self, key: str):
        spec = self._curves.pop(key, None)
        for store in (self._plot_items, self._dot_items, self._lbl_items):
            item = store.pop(key, None)
            if self._plot is not None and item is not None:
                self._plot.removeItem(item)
        return spec

    def append(self, key: str, value: float, x: Optional[float] = None):
        spec = self._curves.get(key)
        if spec is None:
            spec = self.add_curve(key)

        if x is None:
            self._sample_index += 1
            x = float(self._sample_index)
        else:
            x = float(x)
            self._sample_index = max(self._sample_index, int(x) + 1)

        spec.x.append(x)
        spec.y.append(float(value))
        spec.trim(self._window)

        item = self._plot_items.get(key)
        if item is not None:
            item.setData(spec.x, spec.y)

        if self._plot is not None:
            last_x = spec.x[-1]
            if last_x >= self._window - 1:
                x_min, x_max = last_x - self._window + 1, last_x
            else:
                x_min, x_max = 0.0, float(self._window - 1)
            self._plot.setXRange(x_min, x_max, padding=0)
            self._update_x_ticks(x_min, x_max)
            self._update_y_ticks()
            self._update_tips()

    def clear(self):
        for key, spec in self._curves.items():
            spec.x.clear()
            spec.y.clear()
            item = self._plot_items.get(key)
            if item is not None:
                item.setData([], [])
            dot = self._dot_items.get(key)
            if dot is not None:
                dot.setData([], [])
            lbl = self._lbl_items.get(key)
            if lbl is not None:
                lbl.setText("")
        self._sample_index = 0
        if self._plot is not None:
            self._plot.setXRange(0, self._window - 1, padding=0)
            self._update_x_ticks(0, self._window - 1)

    def clear_curves(self):
        for key in list(self._curves.keys()):
            self.remove_curve(key)
        self._sample_index = 0

    # ------------------------------------------------------------------
    # Appearance
    # ------------------------------------------------------------------

    def _set_plot_bg(self, rgba: tuple):
        if self._plot is None:
            return
        from PySide6.QtGui import QColor
        vb = self._plot.getPlotItem().getViewBox()
        vb.setBackgroundColor(QColor(*rgba))

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        colors = PLOT_COLORS[is_light]
        if self._plot is None:
            if self._placeholder is not None:
                self._placeholder.setStyleSheet(
                    f"color: {colors['text']}; background: transparent;")
            return

        self._set_plot_bg(colors["background"])
        from PySide6.QtCore import Qt as _Qt
        self._plot.viewport().setAttribute(_Qt.WA_TranslucentBackground, True)
        self._plot.viewport().setAutoFillBackground(False)
        self._plot.scene().setBackgroundBrush(_Qt.transparent)

        axis_pen = pg.mkPen(colors["axis"], width=1)
        text_pen = pg.mkPen(colors["text"])
        pi = self._plot.getPlotItem()

        for axis_name in ("left", "bottom"):
            axis = pi.getAxis(axis_name)
            axis.setPen(axis_pen)
            axis.setTextPen(text_pen)
            axis.setStyle(tickFont=None)

        title_label = pi.titleLabel
        if title_label is not None and title_label.text:
            title_label.setText(title_label.text, color=colors["text"])

        legend = pi.legend
        if legend is not None:
            legend.setBrush(pg.mkBrush(*colors["legend_bg"]))
            legend.setPen(pg.mkPen(colors["legend_border"], width=1))
            for _sample, label in legend.items:
                label.setAttr("color", colors["text"])
                label.update()

    def set_y_range(self, lower: Optional[float], upper: Optional[float]):
        if self._plot is None:
            return
        pi = self._plot.getPlotItem()
        if lower is None or upper is None:
            pi.getViewBox().enableAutoRange(axis=pg.ViewBox.YAxis, enable=True)
        else:
            pi.setYRange(lower, upper, padding=0)

    def set_x_range(self, lower: Optional[float], upper: Optional[float]):
        if self._plot is None:
            return
        pi = self._plot.getPlotItem()
        if lower is None or upper is None:
            pi.getViewBox().enableAutoRange(axis=pg.ViewBox.XAxis, enable=True)
        else:
            pi.setXRange(lower, upper, padding=0)
            self._update_x_ticks(lower, upper)

    def reset_view(self):
        if self._plot is not None:
            self._plot.getPlotItem().enableAutoRange()
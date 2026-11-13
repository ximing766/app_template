# -*- coding: utf-8 -*-
"""Plotting widgets for the app template.

- :class:`MatplotChart`    — rolling-window chart backed by matplotlib
- :class:`PyqtgraphChart`  — live streaming chart backed by pyqtgraph
"""

from .matplot_chart import MatplotChart
from .pyqtgraph_chart import PyqtgraphChart, PlotCurveSpec

__all__ = ["MatplotChart", "PyqtgraphChart", "PlotCurveSpec"]


"""curve_plot — power-law (y = A·x^B) fitting tool."""
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use('QtAgg')
matplotlib.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Segoe UI', 'DejaVu Sans']
matplotlib.rcParams['axes.unicode_minus'] = False

import numpy as np
from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QHBoxLayout, QHeaderView, QLabel,
    QMainWindow, QSizePolicy, QTableWidgetItem, QVBoxLayout, QWidget,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from qfluentwidgets import (
    LineEdit, PushButton, TableWidget, Theme, setTheme,
)

sys.path.insert(0, str(Path(__file__).parent))
import fitting as fit_module

ACCENT = '#2563EB'
PT_COLOR = '#374151'
BG = '#FAFAFA'
MUTED = '#6B7280'
INITIAL_ROWS = 8


class MplCanvas(FigureCanvas):
    def __init__(self, parent=None):
        self.fig = Figure(facecolor=BG, constrained_layout=True)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setParent(parent)
        self.reset()

    def reset(self):
        ax = self.ax
        ax.clear()
        ax.set_facecolor('#FFFFFF')
        ax.grid(True, alpha=0.25, linestyle='--', color='#D1D5DB')
        ax.tick_params(colors=MUTED, labelsize=9)
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)
        for side in ('left', 'bottom'):
            ax.spines[side].set_color('#D1D5DB')


class CurveFitWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('幂律拟合')
        self.resize(1000, 620)
        self.setMinimumSize(780, 500)
        self._block = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._refresh)
        self._build_ui()
        self.table.setFocus()
        self._refresh()

    # ── UI construction ──────────────────────────────────────
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        hbox = QHBoxLayout(root)
        hbox.setContentsMargins(12, 12, 12, 12)
        hbox.setSpacing(10)

        left = QWidget()
        left.setFixedWidth(240)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(6)

        self.lbl_x = LineEdit()
        self.lbl_x.setText('X')
        self.lbl_x.setFixedHeight(32)
        self.lbl_y = LineEdit()
        self.lbl_y.setText('Y')
        self.lbl_y.setFixedHeight(32)
        self.lbl_x.textChanged.connect(self._schedule)
        self.lbl_y.textChanged.connect(self._schedule)

        arow = QHBoxLayout()
        arow.setSpacing(4)
        arow.addWidget(self.lbl_x)
        arow.addWidget(self.lbl_y)
        lv.addLayout(arow)

        self.table = TableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels(['X', 'Y'])
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked |
            QAbstractItemView.EditTrigger.SelectedClicked |
            QAbstractItemView.EditTrigger.EditKeyPressed |
            QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.installEventFilter(self)
        self._fill_blank_rows(INITIAL_ROWS)
        lv.addWidget(self.table, 1)

        btn_add = PushButton('+')
        btn_del = PushButton('−')
        btn_clear = PushButton('清空')
        for btn in (btn_add, btn_del, btn_clear):
            btn.setFixedHeight(30)
        btn_add.clicked.connect(self._add_row)
        btn_del.clicked.connect(self._remove_row)
        btn_clear.clicked.connect(self._clear_table)

        brow = QHBoxLayout()
        brow.setSpacing(4)
        brow.addWidget(btn_add)
        brow.addWidget(btn_del)
        brow.addWidget(btn_clear)
        lv.addLayout(brow)

        hbox.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(2)
        self.canvas = MplCanvas(self)
        rv.addWidget(self.canvas, 1)

        self.eq_label = QLabel('')
        self.eq_label.setStyleSheet(f'color: {MUTED}; font-size: 12px;')
        self.eq_label.setWordWrap(False)
        self.eq_label.setMinimumWidth(0)
        self.eq_label.setSizePolicy(QSizePolicy.Policy.Ignored,
                                    QSizePolicy.Policy.Fixed)
        self.eq_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        rv.addWidget(self.eq_label)

        hbox.addWidget(right, 1)

    # ── table helpers ────────────────────────────────────────
    def _fill_blank_rows(self, count):
        self._block = True
        for _ in range(count):
            self.table.insertRow(self.table.rowCount())
        self._block = False

    @staticmethod
    def _number(text):
        if text is None:
            return None
        text = text.strip()
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
        return value if np.isfinite(value) else None

    def _cell(self, row, col):
        item = self.table.item(row, col)
        return self._number(item.text()) if item else None

    def _row_is_full(self, row):
        return self._cell(row, 0) is not None and self._cell(row, 1) is not None

    def _add_row(self):
        self._block = True
        self.table.insertRow(self.table.rowCount())
        self._block = False
        self.table.scrollToBottom()

    def _remove_row(self):
        rows = {index.row() for index in self.table.selectedIndexes()}
        if not rows:
            rows = {self.table.rowCount() - 1}
        self._block = True
        for row in sorted(rows, reverse=True):
            if self.table.rowCount() > 1:
                self.table.removeRow(row)
        self._block = False
        self._schedule()

    def _clear_table(self):
        self._block = True
        self.table.setRowCount(0)
        self._block = False
        self._fill_blank_rows(INITIAL_ROWS)
        self._schedule()

    def _on_item_changed(self, _item):
        if self._block:
            return
        last = self.table.rowCount() - 1
        if last >= 0 and self._row_is_full(last):
            self._block = True
            self.table.insertRow(self.table.rowCount())
            self._block = False
        self._schedule()

    def eventFilter(self, obj, event):
        if (obj is self.table and event.type() == QEvent.Type.KeyPress
                and event.matches(QKeySequence.StandardKey.Paste)):
            self._paste_points()
            return True
        return super().eventFilter(obj, event)

    def _paste_points(self):
        """Fill X/Y pairs from clipboard text (whitespace, comma or tab separated)."""
        text = QApplication.clipboard().text().strip()
        if not text:
            return
        pairs = []
        for line in text.splitlines():
            parts = [p for p in re.split(r'[\s,;]+', line.strip()) if p]
            if len(parts) < 2:
                continue
            if self._number(parts[0]) is not None and self._number(parts[1]) is not None:
                pairs.append((parts[0], parts[1]))
        if not pairs:
            return

        row = max(self.table.currentRow(), 0)
        self._block = True
        while self.table.rowCount() < row + len(pairs) + 1:
            self.table.insertRow(self.table.rowCount())
        for offset, (x_text, y_text) in enumerate(pairs):
            self.table.setItem(row + offset, 0, QTableWidgetItem(x_text))
            self.table.setItem(row + offset, 1, QTableWidgetItem(y_text))
        self._block = False
        self.table.scrollToBottom()
        self._schedule()

    # ── data & plotting ──────────────────────────────────────
    def _schedule(self, *_):
        self._timer.start(120)

    def _collect_points(self):
        points = []
        for row in range(self.table.rowCount()):
            x, y = self._cell(row, 0), self._cell(row, 1)
            if x is None or y is None:
                continue
            points.append((x, y))
        points.sort()
        xs, ys = [], []
        for x, y in points:
            if xs and abs(x - xs[-1]) <= 1e-12 * max(1.0, abs(x)):
                ys[-1] = y
            else:
                xs.append(x)
                ys.append(y)
        if len(xs) < 2:
            return None
        return np.asarray(xs, float), np.asarray(ys, float)

    def _refresh(self):
        self.canvas.reset()
        ax = self.canvas.ax
        ax.set_xlabel(self.lbl_x.text().strip() or 'X', color=MUTED, fontsize=10)
        ax.set_ylabel(self.lbl_y.text().strip() or 'Y', color=MUTED, fontsize=10)

        data = self._collect_points()
        if data is None:
            self.eq_label.setText('')
            self.canvas.draw_idle()
            return

        xs, ys = data
        ax.scatter(xs, ys, s=22, color=PT_COLOR, zorder=3,
                   edgecolors='white', linewidths=0.8)

        result = fit_module.power_law_fit(xs, ys)
        if result is None:
            self.eq_label.setText('')
            self.canvas.draw_idle()
            return

        amp, expo = result
        x_eval = np.linspace(xs[0], xs[-1], 400)
        y_eval = fit_module.power_law_eval(x_eval, amp, expo)
        valid = np.isfinite(y_eval)
        if valid.any():
            ax.plot(x_eval[valid], y_eval[valid], color=ACCENT, lw=1.8, zorder=2)

        used = (xs > 0) & (ys > 0)
        r2 = fit_module.r_squared(ys[used], amp * xs[used] ** expo)
        self.eq_label.setText(
            f'y = {amp:.6g} · x^({expo:.6g})        R² = {r2:.5f}')
        self.canvas.draw_idle()


def main():
    app = QApplication(sys.argv)
    setTheme(Theme.LIGHT)
    window = CurveFitWindow()
    window.show()
    code = app.exec()
    window.deleteLater()
    app.processEvents()
    return code


if __name__ == '__main__':
    sys.exit(main())

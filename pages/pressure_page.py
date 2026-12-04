# -*- coding: utf-8 -*-
"""Battery pressure monitoring page.

Receives 4-channel ADC data from a pressure sensor MCU over a serial port.
Expected line format (20 ms cadence, up to 50 Hz):
    CH1=<u32> CH2=<u32> CH3=<u32> CH4=<u32>

Layout
------
Header  : title, port selector, baud selector, Open/Close, collapse button,
          Log / View radio buttons.
Config  : collapsible port card (single board).
Bottom  :
  Log view  — plain-text console.
  View view — QSplitter(pressure heatmap | data table + live curve).
"""

import re
import os
import time
from collections import deque

import serial

from PySide6.QtCore import (
    Qt, QThread, Signal, Slot, QTimer, QPointF, QRectF, QSizeF, QUrl,
)
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QFontMetrics, QIntValidator, QLinearGradient,
    QPainter, QPainterPath, QPen, QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame,
    QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QRadioButton,
    QAbstractSpinBox, QDoubleSpinBox, QSizePolicy, QSpinBox,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from pages.base_page import BasePage
from pages.pressure_calc_window import PressureCalcDialog
from tools.calibrate.calibrate import CalibrateWindow
from tools.calibrate.verify_window import CalVerifyWindow
from serial_comm.port_scanner import PortScanner
from serial_comm.serial_config import COMMON_BAUDRATES
from tools.pressure_curve import res_to_pressure

# ── constants ────────────────────────────────────────────────────────────────

REFRESH_INTERVAL_MS = 2000
MAX_LOG_BLOCKS = 5000
DEFAULT_BAUDRATE = 115200
MAX_HISTORY = 300           # samples kept in the ring buffer (~6 s at 50 Hz)

# ADC full-scale (12-bit MCU typical; adjust if sensor maps differently)
ADC_MAX = 4095

# ── display mirror constants ──────────────────────────────────────────────────
ADC_FULL          = ADC_MAX

# Resistance is shown as-is (high at rest, falls under pressure).
# When the raw resistance is above RES_OL_THRESHOLD the sensor is idle; show "0.L".
# Measured idle ADC with R_div=4.7 KΩ:
#   CH1/CH2 ≈ 4092–4093  → R ≈ 6000–10000 KΩ  (open-circuit / no sensor)
#   CH3/CH4 ≈ 3932–3945  → R ≈ 114–123 KΩ      (resting, no load)
# Threshold set to 130 KΩ so all idle readings trigger "0.L".
RES_OL_THRESHOLD  = 130     # KΩ — raw values ≥ this are shown as "0.L"

# Default voltage-divider resistance used in R = R_div * ADC / (4095 - ADC).
# Changed to 4.7 KΩ for mPa-range FSR (was 510 KΩ for kPa-range FSR).
DEFAULT_R_DIV_KOHM = 4.7    # KΩ

CH_COLORS = ("#4fc3f7", "#81c784", "#ffb74d", "#f06292")   # ch1-ch4
CH_NAMES  = ("CH1", "CH2", "CH3", "CH4")

# ── tunable layout ratios ─────────────────────────────────────────────────────
# Horizontal split: left heatmap width vs right panel width.
HEATMAP_CHART_RATIO = (1, 2)
# Vertical split inside the right panel: data table height vs curve height.
TABLE_CHART_RATIO = (1, 3)
# Data table repaint cadence (kept slower than the real-time chart).
TABLE_REFRESH_INTERVAL_MS = 300

# ── binary protocol constants ─────────────────────────────────────────────────
# Frame layout (20 bytes total):
#   [0]     0xAA          start byte
#   [1]     0x01          function code
#   [2:8]   MAC (6 bytes)
#   [8:10]  data length   = 0x0008 (big-endian)
#   [10:12] CH1 ADC       big-endian uint16, range 0-4095
#   [12:14] CH2 ADC
#   [14:16] CH3 ADC
#   [16:18] CH4 ADC
#   [18:20] CRC-16/MODBUS (high byte first), computed over bytes 0-17
FRAME_LEN      = 20
FRAME_START    = 0xAA
FRAME_FUNC     = 0x01
FRAME_DATA_LEN = 8          # value stored in bytes 8-9

# Hex log batching: emit accumulated log lines at most this often (seconds).
# Keeps the GUI thread free for painting instead of one append per frame.
LOG_FLUSH_INTERVAL_S = 0.10

# Theme colour tokens (mirrors serial_page.py pattern)
CARD_COLORS = {
    False: {
        "bg":       "rgba(40, 44, 52, 0.55)",
        "border":   "rgba(255, 255, 255, 0.08)",
        "muted":    "#9aa3b0",
        "text":     "#e8ecf0",
        "log_text": "#c3ccdf",
    },
    True: {
        "bg":       "rgba(255, 255, 255, 0.65)",
        "border":   "rgba(0, 0, 0, 0.08)",
        "muted":    "#6b7280",
        "text":     "#2c3e50",
        "log_text": "#2c3e50",
    },
}

_CHEVRON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "images", "svg_icons", "icon_chevron_down.svg",
).replace("\\", "/")


# ── data model ───────────────────────────────────────────────────────────────

class PressureFrame:
    """One decoded binary sensor frame (ADC values only)."""
    __slots__ = ("ch",)

    def __init__(self, ch1: int, ch2: int, ch3: int, ch4: int):
        self.ch = (ch1, ch2, ch3, ch4)


def _crc16_modbus(data: bytes) -> int:
    """CRC-16/MODBUS over *data*."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def display_adc(raw_adc: int) -> int:
    """Mirror a raw ADC reading for display: 0 at rest, rising with pressure.

    This is the single source of truth for the mirrored ADC value — the data
    table, the curve endpoint labels and the plot geometry all use it, so the
    numbers and the drawn curves can never disagree.
    """
    return max(0, ADC_MAX - raw_adc)


def adc_fraction(raw_adc: int) -> float:
    """Normalised display value: 0.0 at rest … 1.0 at full scale."""
    return max(0.0, min(1.0, display_adc(raw_adc) / ADC_FULL))


def adc_to_resistance(adc: int, r_div_kohm: float) -> float:
    """Convert a raw ADC value to resistance (KΩ) using the voltage-divider formula.

    R = R_div × ADC / (4095 − ADC)

    Returns 0.0 when ADC == 4095 (division by zero / open circuit).
    """
    denom = ADC_MAX - adc
    if denom <= 0:
        return 0.0
    return r_div_kohm * adc / denom


def parse_binary_frame(data: bytes) -> "PressureFrame | None":
    """Try to parse one complete 20-byte binary frame from *data*.

    Returns a PressureFrame on success, None on length/header/CRC mismatch.
    """
    if len(data) < FRAME_LEN:
        return None
    if data[0] != FRAME_START or data[1] != FRAME_FUNC:
        return None
    # CRC check: computed over bytes 0-17, stored big-endian in bytes 18-19
    crc_calc = _crc16_modbus(data[:18])
    crc_recv = (data[18] << 8) | data[19]
    if crc_calc != crc_recv:
        return None
    ch1 = (data[10] << 8) | data[11]
    ch2 = (data[12] << 8) | data[13]
    ch3 = (data[14] << 8) | data[15]
    ch4 = (data[16] << 8) | data[17]
    return PressureFrame(ch1, ch2, ch3, ch4)


def alert_level(value: int) -> int:
    return 0


# ── serial reader thread ──────────────────────────────────────────────────────

class PressureReader(QThread):
    """Binary-frame serial reader.

    Scans the byte stream for FRAME_START (0xAA) and tries to parse a
    FRAME_LEN-byte frame at every candidate position.  Valid frames are
    emitted via *frame_received*; every complete frame is also emitted as a
    hex log line via *hex_line_received*.
    """

    hex_line_received = Signal(str)    # one formatted hex line per frame
    frame_received    = Signal(object) # PressureFrame
    error_occurred    = Signal(str)

    def __init__(self, port: str, baud: int,
                 r_div_kohm: float = DEFAULT_R_DIV_KOHM, parent=None):
        super().__init__(parent)
        self._port      = port
        self._baud      = baud
        self._r_div     = r_div_kohm
        self._running   = False

    def set_r_div(self, r_div_kohm: float):
        """Update the divider resistance used for display (thread-safe write)."""
        self._r_div = r_div_kohm

    def _scan_frames(self, buf: bytearray, pending_hex: "list[str]") -> int:
        """Scan *buf* for valid frames, emitting each one.

        Returns the number of leading bytes that were fully processed; the
        caller keeps any remaining tail for the next read.
        """
        i = 0
        while i < len(buf):
            if buf[i] != FRAME_START:
                i += 1
                continue
            if len(buf) - i < FRAME_LEN:
                break  # wait for more data
            candidate = bytes(buf[i:i + FRAME_LEN])
            frame = parse_binary_frame(candidate)
            if frame is not None:
                pending_hex.append(" ".join(f"{b:02X}" for b in candidate))
                self.frame_received.emit(frame)
                i += FRAME_LEN
            else:
                # Not a valid frame at this position; skip one byte
                i += 1
        return i

    def run(self):
        self._running = True
        try:
            # Short timeout: read() returns as soon as any byte arrives, so
            # frames are forwarded with minimal latency instead of arriving in
            # 100 ms bursts (which made the heatmap/chart look sluggish).
            ser = serial.Serial(self._port, self._baud, timeout=0.02)
        except Exception as exc:
            self.error_occurred.emit(str(exc))
            return

        buf = bytearray()
        pending_hex: "list[str]" = []
        last_flush = time.monotonic()
        try:
            while self._running:
                try:
                    waiting = ser.in_waiting
                    chunk = ser.read(waiting if waiting else 1)
                except Exception as exc:
                    self.error_occurred.emit(str(exc))
                    break

                if chunk:
                    buf.extend(chunk)
                    consumed = self._scan_frames(buf, pending_hex)
                    del buf[:consumed]

                # Flush hex log in batches (~10 Hz) so the GUI thread is not
                # flooded with one appendPlainText call per frame.
                now = time.monotonic()
                if pending_hex and now - last_flush >= LOG_FLUSH_INTERVAL_S:
                    self.hex_line_received.emit("\n".join(pending_hex))
                    pending_hex.clear()
                    last_flush = now

        finally:
            if pending_hex:
                self.hex_line_received.emit("\n".join(pending_hex))
            try:
                ser.close()
            except Exception:
                pass

    def stop(self):
        self._running = False
        self.wait(2000)


# ── shared heat-colour helper ─────────────────────────────────────────────────

_HEAT_STOPS = [
    (0.00, QColor(30,  144, 255)),   # cool blue
    (0.35, QColor(0,   210, 180)),   # teal
    (0.55, QColor(100, 210,  60)),   # green
    (0.72, QColor(255, 200,  20)),   # yellow
    (0.88, QColor(255, 100,  10)),   # orange
    (1.00, QColor(220,  20,  20)),   # red
]

_LEVEL_META = [
    # level, label,  dot_hex  — reserved for future use
    (0, "NORMAL", "#4CAF50"),
    (1, "WARN",   "#FFC107"),
    (2, "HIGH",   "#FF9800"),
    (3, "ALERT",  "#F44336"),
]


def _heat_color(value: int) -> QColor:
    t = adc_fraction(value)
    for i in range(len(_HEAT_STOPS) - 1):
        t0, c0 = _HEAT_STOPS[i]
        t1, c1 = _HEAT_STOPS[i + 1]
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            return QColor(
                int(c0.red()   + f * (c1.red()   - c0.red())),
                int(c0.green() + f * (c1.green() - c0.green())),
                int(c0.blue()  + f * (c1.blue()  - c0.blue())),
            )
    return _HEAT_STOPS[-1][1]


# ── pressure zone panel (vertical 4-row layout) ───────────────────────────────

class PressureHeatmap(QWidget):
    """Vertical 4-row zone panel: each row = channel label + gradient pressure bar.

    Layout per row (height ROW_H px):
        [CH#]  [▓▓▓░░░░░░░]
    The bar uses the same heat gradient as the cursor colour.
    A thin colour legend strip sits at the bottom of the whole widget.
    """

    ROW_H   = 52
    BAR_R   = 6      # bar corner radius
    PAD_X   = 12
    PAD_Y   = 8
    ROW_GAP = 6

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        # ADC_MAX = no pressure, so an idle sensor reads 0%
        self._values = [ADC_MAX] * 4
        self._is_light = is_light
        self.setMinimumSize(180, 4 * self.ROW_H + 3 * self.ROW_GAP + 2 * self.PAD_Y + 20)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def update_values(self, values: "list[int]"):
        self._values = list(values)
        self.update()

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w, h      = self.width(), self.height()
        is_light  = self._is_light

        text_muted    = QColor("#9aa3b0" if not is_light else "#6b7280")
        row_bg        = QColor(40, 44, 52, 90) if not is_light else QColor(255, 255, 255, 90)
        row_border    = QColor(255, 255, 255, 18) if not is_light else QColor(0, 0, 0, 12)
        track_bg      = QColor(255, 255, 255, 18) if not is_light else QColor(0, 0, 0, 10)

        px = self.PAD_X
        legend_h = 20
        rows_total_h = h - 2 * self.PAD_Y - legend_h - 4
        row_h = max(40, (rows_total_h - 3 * self.ROW_GAP) / 4)

        # ── layout constants ──────────────────────────────────────────────────
        info_w  = 46     # channel label width
        gap     = 8      # gap between info block and bar
        bar_pad = 8      # right margin
        bar_x   = px + info_w + gap
        bar_w   = w - bar_x - px - bar_pad

        font_fam = p.font().family()

        for idx in range(4):
            val = self._values[idx]
            pct = adc_fraction(val)

            ry = self.PAD_Y + idx * (row_h + self.ROW_GAP)

            # Row background card
            row_rect = QRectF(px, ry, w - 2 * px, row_h)
            row_path = QPainterPath()
            row_path.addRoundedRect(row_rect, 8, 8)
            p.fillPath(row_path, row_bg)
            p.setPen(QPen(row_border, 0.8))
            p.setBrush(Qt.NoBrush)
            p.drawPath(row_path)

            ix = px + 8
            ch_col = QColor(CH_COLORS[idx])

            # Channel name — 11pt bold, channel colour, vertically centred
            font_ch = QFont(font_fam, 11, QFont.Bold)
            p.setFont(font_ch)
            p.setPen(ch_col)
            p.drawText(QRectF(ix, ry, info_w, row_h),
                       Qt.AlignVCenter | Qt.AlignLeft, CH_NAMES[idx])

            # Pressure bar — taller, vertically centred
            bar_h = max(22, row_h * 0.66)
            cy    = ry + row_h / 2
            bar_y = cy - bar_h / 2

            if bar_w > 4:
                # Track
                track_rect = QRectF(bar_x, bar_y, bar_w, bar_h)
                track_path = QPainterPath()
                track_path.addRoundedRect(track_rect, self.BAR_R, self.BAR_R)
                p.fillPath(track_path, track_bg)

                # Fill
                fill_w = max(2 * self.BAR_R, pct * bar_w)
                fill_rect = QRectF(bar_x, bar_y, fill_w, bar_h)
                fill_path = QPainterPath()
                fill_path.addRoundedRect(fill_rect, self.BAR_R, self.BAR_R)
                heat = _heat_color(val)
                grad = QLinearGradient(QPointF(bar_x, 0), QPointF(bar_x + bar_w, 0))
                grad.setColorAt(0.0, QColor(30, 144, 255, 200))
                grad.setColorAt(max(0.01, pct), heat)
                p.fillPath(fill_path, grad)

                # Percentage label — inside fill if wide enough, else right of fill
                font_pct = QFont(font_fam, 10, QFont.Bold)
                p.setFont(font_pct)
                pct_txt = f"{int(pct * 100)}%"
                fm = p.fontMetrics()
                txt_w = fm.horizontalAdvance(pct_txt)

                inside_threshold = txt_w + 14
                if fill_w >= inside_threshold:
                    # Draw inside the fill, right-aligned
                    txt_rect = QRectF(bar_x + 4, bar_y, fill_w - 8, bar_h)
                    p.setPen(QColor(255, 255, 255, 220))
                    p.drawText(txt_rect, Qt.AlignVCenter | Qt.AlignRight, pct_txt)
                else:
                    # Draw to the right of the fill
                    label_x = bar_x + fill_w + 4
                    if label_x + txt_w < bar_x + bar_w - 2:
                        p.setPen(text_muted)
                        p.drawText(QRectF(label_x, bar_y, txt_w + 4, bar_h),
                                   Qt.AlignVCenter | Qt.AlignLeft, pct_txt)
                    else:
                        # Fallback: inside the track, left-aligned
                        p.setPen(text_muted)
                        p.drawText(QRectF(bar_x + 6, bar_y, bar_w - 12, bar_h),
                                   Qt.AlignVCenter | Qt.AlignLeft, pct_txt)

        # ── colour legend strip ───────────────────────────────────────────────
        legend_y  = h - self.PAD_Y - legend_h + 2
        legend_x  = px
        legend_w  = w - 2 * px
        if legend_w > 20:
            grad_leg = QLinearGradient(QPointF(legend_x, 0), QPointF(legend_x + legend_w, 0))
            for t, c in _HEAT_STOPS:
                grad_leg.setColorAt(t, c)
            leg_rect  = QRectF(legend_x, legend_y, legend_w, 8)
            leg_path  = QPainterPath()
            leg_path.addRoundedRect(leg_rect, 4, 4)
            p.fillPath(leg_path, grad_leg)

            # Tick labels: 0 → 100%
            font_tick = QFont(font_fam, 6)
            p.setFont(font_tick)
            p.setPen(text_muted)
            tick_y = legend_y + 10
            tick_h = 12
            tick_w = 32
            for frac, lbl in ((0.0, "0"), (0.25, "25%"), (0.5, "50%"),
                               (0.75, "75%"), (1.0, "100%")):
                tx = legend_x + frac * legend_w
                if frac == 0.0:
                    p.drawText(QRectF(tx, tick_y, tick_w, tick_h),
                               Qt.AlignLeft | Qt.AlignVCenter, lbl)
                elif frac == 1.0:
                    p.drawText(QRectF(tx - tick_w, tick_y, tick_w, tick_h),
                               Qt.AlignRight | Qt.AlignVCenter, lbl)
                else:
                    p.drawText(QRectF(tx - tick_w / 2, tick_y, tick_w, tick_h),
                               Qt.AlignHCenter | Qt.AlignVCenter, lbl)

        p.end()


# ── channel data table (matches README format) ────────────────────────────────

def _format_pressure(kpa: "float | None") -> str:
    """Render a pressure for the table: ``—`` when unavailable, else 2 dp."""
    return "\u2014" if kpa is None else f"{kpa:.2f}"


class PressureDataTable(QWidget):
    """4-channel data table above the curve, mirroring the README layout::

          |       | CH1 | CH2 | CH3 | CH4 |
          | Adc   | ... | ... | ... | ... |
          | Res   | ... | ... | ... | ... |
          | Press | ... | ... | ... | ... |   (kPa, from the calibration curve)

    Refresh is throttled to TABLE_REFRESH_INTERVAL_MS so the numbers stay
    readable while the chart updates in real time.
    """

    ROW_NAMES   = ("ADC", "R(KΩ)", "kPa")
    COL_LABEL_W = 60     # leading label column width (px)
    HEADER_H    = 30     # header row height (px)

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._adc   = [0] * 4
        self._res   = [0] * 4
        self._press = ["\u2014"] * 4   # kPa, computed from _res via the calibration curve
        self.setMinimumHeight(self.HEADER_H + len(self.ROW_NAMES) * 26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._timer = QTimer(self)
        self._timer.setInterval(TABLE_REFRESH_INTERVAL_MS)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    def update_values(self, adc: "list[int]",
                      res: "tuple[int, int, int, int]" = (0, 0, 0, 0),
                      pressure_fn=None):
        self._adc = list(adc)
        self._res = list(res)
        fn = pressure_fn if pressure_fn is not None else res_to_pressure
        self._press = [_format_pressure(fn(r)) for r in self._res]

    def clear(self):
        self._adc = [0] * 4
        self._res = [0] * 4
        self._press = ["\u2014"] * 4
        self.update()

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        is_light = self._is_light

        card_bg       = QColor(40, 44, 52, 90) if not is_light else QColor(255, 255, 255, 90)
        head_bg       = QColor(48, 52, 60, 140) if not is_light else QColor(240, 243, 247, 160)
        line_color    = QColor(255, 255, 255, 26) if not is_light else QColor(0, 0, 0, 16)
        text_value    = QColor(255, 255, 255, 230) if not is_light else QColor(30, 30, 30, 220)
        row_label_col = QColor("#4f98f7" if not is_light else "#4fc3f7")

        # Rounded card background
        card_path = QPainterPath()
        card_path.addRoundedRect(QRectF(0, 0, w, h), 8, 8)
        p.fillPath(card_path, card_bg)

        # ── geometry ──
        n_data   = len(self.ROW_NAMES)
        header_h = min(self.HEADER_H, h - n_data)
        data_h   = max(1.0, (h - header_h) / n_data)

        label_w = self.COL_LABEL_W
        col_w   = (w - label_w) / 4

        font_head  = QFont(p.font().family(), 11, QFont.Bold)
        font_label = QFont(p.font().family(), 11, QFont.Bold)
        font_val   = QFont(p.font().family(), 11, QFont.Bold)
        font_val.setStyleHint(QFont.Monospace)

        # ── header row ──
        p.fillRect(QRectF(0, 0, w, header_h), head_bg)
        p.setFont(font_head)
        for ci in range(4):
            p.setPen(QColor(CH_COLORS[ci]))
            p.drawText(QRectF(label_w + ci * col_w, 0, col_w, header_h),
                       Qt.AlignCenter, CH_NAMES[ci])

        # ── data rows ──
        for ri in range(n_data):
            ry = header_h + ri * data_h
            rh = data_h

            # Row label — bold, accent colour
            p.setFont(font_label)
            p.setPen(row_label_col)
            p.drawText(QRectF(6, ry, label_w - 6, rh),
                       Qt.AlignVCenter | Qt.AlignLeft, self.ROW_NAMES[ri])

            # Values
            p.setFont(font_val)
            p.setPen(text_value)
            for ci in range(4):
                if ri == 0:      # Adc — mirrored + bias removed: 0 at rest
                    text = str(display_adc(self._adc[ci]))
                elif ri == 1:    # Res — raw value, high→low; "0.L" when idle
                    rv = self._res[ci]
                    if rv == 0:
                        text = "\u2014"
                    else:
                        text = "0.L" if rv >= RES_OL_THRESHOLD else f"{rv:.2f}"
                else:            # Press (kPa)
                    text = self._press[ci]
                p.drawText(QRectF(label_w + ci * col_w, ry, col_w, rh),
                           Qt.AlignCenter, text)

        # ── grid lines ──
        p.setPen(QPen(line_color, 0.8))
        # Horizontal separators between rows
        for ri in range(1, n_data + 1):
            gy = header_h + ri * data_h
            if gy < h:
                p.drawLine(QPointF(0, gy), QPointF(w, gy))
        # Vertical separators (label column + between data columns)
        p.drawLine(QPointF(label_w, 0), QPointF(label_w, h))
        for ci in range(1, 4):
            gx = label_w + ci * col_w
            p.drawLine(QPointF(gx, 0), QPointF(gx, h))

        p.end()


# ── live curve (pure QPainter, no matplotlib dependency) ─────────────────────

class PressureCurve(QWidget):
    """Ring-buffered 4-channel pressure curve drawn with QPainter.

    Chosen over LivePlotWidget to avoid the matplotlib import and to
    give tighter control over the transparent background + theming.
    """

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._history: "list[deque[int]]" = [
            deque(maxlen=MAX_HISTORY) for _ in range(4)
        ]
        self._total_samples = 0   # monotonic counter for X-axis labels
        self._timer = QTimer(self)
        self._timer.setInterval(40)    # ~25 fps
        self._timer.timeout.connect(self.update)
        self._timer.start()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(240, 200)

    def push(self, values: "list[int]"):
        for i, v in enumerate(values):
            self._history[i].append(v)
        self._total_samples += 1

    def clear(self):
        for d in self._history:
            d.clear()
        self._total_samples = 0
        self.update()

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        is_light = self._is_light

        # Colours
        grid_color  = QColor("#3c4652" if not is_light else "#d7dde5")
        axis_color  = QColor("#9aa3b0" if not is_light else "#6b7280")
        bg_color    = QColor(40, 44, 52, 90) if not is_light else QColor(255, 255, 255, 90)

        # Margins — mb enlarged to fit X-axis labels
        ml, mr, mt, mb = 44, 14, 10, 36

        # Background
        bg_path = QPainterPath()
        bg_path.addRoundedRect(QRectF(0, 0, w, h), 8, 8)
        p.fillPath(bg_path, bg_color)

        plot_w = w - ml - mr
        plot_h = h - mt - mb

        if plot_w <= 0 or plot_h <= 0:
            p.end()
            return

        # Horizontal grid lines
        p.setPen(QPen(grid_color, 0.7, Qt.DashLine))
        grid_steps = 4
        for i in range(grid_steps + 1):
            y = mt + i * plot_h / grid_steps
            p.drawLine(QPointF(ml, y), QPointF(ml + plot_w, y))

        # Y axis labels
        font_ax = QFont(p.font().family(), 9)
        p.setFont(font_ax)
        p.setPen(axis_color)
        for i in range(grid_steps + 1):
            # Scale matches the mirrored display value (0 at rest, ADC_FULL at max)
            axis_val = int(ADC_FULL * (1 - i / grid_steps))
            y = mt + i * plot_h / grid_steps
            p.drawText(QRectF(0, y - 8, ml - 4, 16),
                       Qt.AlignRight | Qt.AlignVCenter, str(axis_val))

        # Axes
        p.setPen(QPen(axis_color, 0.8))
        p.drawLine(QPointF(ml, mt + plot_h), QPointF(ml + plot_w, mt + plot_h))
        p.drawLine(QPointF(ml, mt), QPointF(ml, mt + plot_h))

        # X axis ticks & labels
        font_x = QFont(p.font().family(), 9)
        p.setFont(font_x)
        p.setPen(axis_color)
        x_ticks = 6
        end_sample   = self._total_samples
        window_size  = min(self._total_samples, MAX_HISTORY)
        start_sample = max(0, end_sample - window_size)
        for ti in range(x_ticks + 1):
            frac = ti / x_ticks
            tx   = ml + frac * plot_w
            p.setPen(QPen(axis_color, 0.8))
            p.drawLine(QPointF(tx, mt + plot_h), QPointF(tx, mt + plot_h + 4))
            sample_idx = int(start_sample + frac * window_size)
            label = str(max(0, sample_idx))
            p.setPen(axis_color)
            if ti == x_ticks:
                p.drawText(QRectF(tx - 38, mt + plot_h + 5, 38, 14),
                           Qt.AlignRight | Qt.AlignVCenter, label)
            elif ti == 0:
                p.drawText(QRectF(tx, mt + plot_h + 5, 38, 14),
                           Qt.AlignLeft | Qt.AlignVCenter, label)
            else:
                p.drawText(QRectF(tx - 20, mt + plot_h + 5, 40, 14),
                           Qt.AlignCenter, label)

        # Curves
        n_pts = max(len(d) for d in self._history) if self._history else 0
        if n_pts < 2:
            p.end()
            return

        font_adc = QFont(p.font().family(), 9)
        font_adc.setStyleHint(QFont.Monospace)

        for ch_idx, hist in enumerate(self._history):
            if len(hist) < 2:
                continue
            pts   = list(hist)
            color = QColor(CH_COLORS[ch_idx])

            def _px(j: int) -> float:
                return ml + j / (MAX_HISTORY - 1) * plot_w

            path = QPainterPath()
            for j, v in enumerate(pts):
                px_ = _px(j)
                py_ = mt + (1 - adc_fraction(v)) * plot_h
                if j == 0:
                    path.moveTo(px_, py_)
                else:
                    path.lineTo(px_, py_)

            main_pen = QPen(color, 1.8)
            main_pen.setCapStyle(Qt.RoundCap)
            main_pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(main_pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

            # Endpoint dot
            last_v = pts[-1]
            ey = mt + (1 - adc_fraction(last_v)) * plot_h
            dot_x = ml + plot_w
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(dot_x, ey), 3, 3)

            # ADC value label next to endpoint dot (same mirrored value as table)
            adc_txt = str(display_adc(last_v))
            p.setFont(font_adc)
            fm_adc = p.fontMetrics()
            txt_w  = fm_adc.horizontalAdvance(adc_txt)
            lbl_x  = dot_x - txt_w - 7   # draw to the left of the dot
            lbl_y  = ey - 18              # sit above the dot, away from the curve
            # Clamp vertically so it stays inside the plot area
            lbl_y  = max(mt + 1, min(lbl_y, mt + plot_h - 13))
            adc_col = color.lighter(130) if not is_light else color.darker(130)
            p.setPen(adc_col)
            p.drawText(QRectF(lbl_x, lbl_y, txt_w + 2, 13),
                       Qt.AlignLeft | Qt.AlignVCenter, adc_txt)

        # Legend (top-right of chart area)
        legend_x = ml + plot_w - 130
        legend_y = mt + 4
        font_leg = QFont(p.font().family(), 9)
        p.setFont(font_leg)
        for i, (name, col) in enumerate(zip(CH_NAMES, CH_COLORS)):
            lx = legend_x + (i % 2) * 66
            ly = legend_y + (i // 2) * 18
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(lx + 5, ly + 8), 5, 5)
            p.setPen(QColor(col))
            p.drawText(QRectF(lx + 14, ly, 50, 16), Qt.AlignLeft | Qt.AlignVCenter, name)

        p.end()


# ── port card ─────────────────────────────────────────────────────────────────

class PressurePortCard(QFrame):
    """Single-row serial port configuration for the pressure sensor."""

    open_requested  = Signal(str, int)   # port, baud
    close_requested = Signal()

    def __init__(self, is_light: bool = False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._open = False
        self.setObjectName("pressure_port_card")
        self.setFrameShape(QFrame.NoFrame)
        self._build()
        self.apply_theme(is_light)

    def _build(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(14)

        self._dot = QLabel("\u25cf")
        self._dot.setFixedWidth(14)
        self._dot.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._dot)

        self._title = QLabel("Pressure Sensor")
        self._title.setStyleSheet("font-size: 14px; font-weight: 600; background: transparent;")
        layout.addWidget(self._title, 1)

        self._port_combo = QComboBox()
        self._port_combo.setFixedWidth(150)
        self._port_combo.setMinimumHeight(32)
        self._port_combo.currentIndexChanged.connect(self._update_btn)
        layout.addWidget(self._port_combo, 0, Qt.AlignVCenter)

        self._baud_combo = QComboBox()
        self._baud_combo.setEditable(True)
        self._baud_combo.setFixedWidth(112)
        self._baud_combo.setMinimumHeight(32)
        self._baud_combo.setValidator(QIntValidator(50, 4000000, self._baud_combo))
        self._baud_combo.lineEdit().setAlignment(Qt.AlignCenter)
        self._baud_combo.lineEdit().setStyleSheet(
            "background: transparent; border: none; selection-background-color: transparent;"
        )
        self._baud_combo.setStyleSheet(
            "QComboBox { padding-left: 4px; padding-right: 4px; }"
            "QComboBox::drop-down { border: none; width: 20px; }"
            f"QComboBox::down-arrow {{ image: url('{_CHEVRON_PATH}'); "
            "width: 10px; height: 6px; margin-right: 4px; }"
        )
        for baud in COMMON_BAUDRATES:
            self._baud_combo.addItem(str(baud), baud)
        self._baud_combo.setEditText(str(DEFAULT_BAUDRATE))
        layout.addWidget(self._baud_combo, 0, Qt.AlignVCenter)

        self._open_btn = QPushButton("Open")
        self._open_btn.setFixedWidth(84)
        self._open_btn.setMinimumHeight(32)
        self._open_btn.setCursor(Qt.PointingHandCursor)
        self._open_btn.setEnabled(False)
        self._open_btn.clicked.connect(self._on_toggle)
        layout.addWidget(self._open_btn)

    # ── ports ────────────────────────────────────────────────────────────────

    def set_ports(self, ports: list):
        current = self._port_combo.currentData()
        devices = [d for d, _ in ports]
        desc_map = dict(ports)
        self._port_combo.blockSignals(True)
        self._port_combo.clear()
        self._port_combo.addItem("Select port", "")
        for dev in sorted(devices, key=lambda s: [
                int(x) if x.isdigit() else x.lower()
                for x in re.split(r"(\d+)", s)]):
            self._port_combo.addItem(dev, dev)
            idx = self._port_combo.count() - 1
            self._port_combo.setItemData(idx, desc_map.get(dev, ""), Qt.ToolTipRole)
        if current and current in devices:
            pos = self._port_combo.findData(current)
            if pos >= 0:
                self._port_combo.setCurrentIndex(pos)
        self._port_combo.blockSignals(False)
        self._update_btn()

    def current_port(self) -> str:
        return self._port_combo.currentData() or ""

    def set_selected_port(self, device: str):
        pos = self._port_combo.findData(device)
        if pos >= 0:
            self._port_combo.setCurrentIndex(pos)

    def current_baud(self) -> int:
        try:
            v = int(self._baud_combo.currentText().strip())
            if 50 <= v <= 4000000:
                return v
        except (TypeError, ValueError):
            pass
        return DEFAULT_BAUDRATE

    # ── state ────────────────────────────────────────────────────────────────

    def set_open(self, is_open: bool):
        self._open = is_open
        self._port_combo.setEnabled(not is_open)
        self._baud_combo.setEnabled(not is_open)
        self._open_btn.setText("Close" if is_open else "Open")
        self._refresh_dot()

    def _update_btn(self):
        self._open_btn.setEnabled(bool(self.current_port()) or self._open)

    def _on_toggle(self):
        if self._open:
            self.close_requested.emit()
        else:
            port = self.current_port()
            if port:
                self.open_requested.emit(port, self.current_baud())

    def _refresh_dot(self):
        color = "#4CAF50" if self._open else ("#9aa3b0" if not self._is_light else "#7f8794")
        self._dot.setStyleSheet(f"color: {color}; background: transparent;")

    # ── theme ────────────────────────────────────────────────────────────────

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        colors = CARD_COLORS[is_light]
        self.setStyleSheet(
            "#pressure_port_card { "
            f"background-color: {colors['bg']}; "
            f"border: 1px solid {colors['border']}; "
            "border-radius: 10px; }"
        )
        self._title.setStyleSheet(
            f"font-size: 14px; font-weight: 600; color: {colors['text']}; "
            "background: transparent;"
        )
        self._refresh_dot()


# ── page ─────────────────────────────────────────────────────────────────────

class PressurePage(BasePage):
    """Battery pressure monitoring page."""

    def __init__(self, parent=None):
        self._reader: "PressureReader | None" = None
        self._last_values = [ADC_MAX] * 4
        self._port_signature = None
        self._view_mode = "log"
        self._config_collapsed = False
        self._calc_dialog: "PressureCalcDialog | None" = None
        self._cal_window:  "CalibrateWindow | None"  = None
        self._vfy_window:  "CalVerifyWindow | None"  = None

        # Load R_div from config; fall back to the compile-time default
        saved_rdiv = self._load_rdiv_from_config()
        self._r_div = float(saved_rdiv if saved_rdiv is not None else DEFAULT_R_DIV_KOHM)

        # Calibration model and coefficients, loaded from config at startup.
        # None means "not calibrated yet" → fall back to pressure_curve default.
        cal = self._load_cal_from_config()
        self._cal_model: str              = cal[0] if cal else "rational"
        self._cal_amp:   "float | None"   = cal[1] if cal else None
        self._cal_expo:  "float | None"   = cal[2] if cal else None
        self._rat_params: "tuple | None"  = cal[3] if cal else None  # (a,b,c,d)

        super().__init__("pressure", parent)

        self._scanner = PortScanner(REFRESH_INTERVAL_MS, self)
        self._scanner.ports_found.connect(self._on_ports_found)
        self._scanner.scan_failed.connect(self._on_scan_failed)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._stop_reader)

    @staticmethod
    def _load_rdiv_from_config() -> "float | None":
        """Return the saved R_div from config.json, or None if not set."""
        try:
            from config.config_manager import ConfigManager
            cm = ConfigManager()
            return cm.get_section("pressure").get("r_div_kohm")
        except Exception:
            return None

    def _save_rdiv_to_config(self, value: float):
        """Persist R_div into config.json under pressure.r_div_kohm."""
        try:
            from config.config_manager import ConfigManager
            cm = ConfigManager()
            cm.set_section("pressure", {"r_div_kohm": value})
        except Exception:
            pass

    @staticmethod
    def _load_cal_from_config() -> "tuple | None":
        """Return (model, amp, expo, rat_params) from config, or None if uncalibrated.

        rat_params is (a, b, c, d) for the rational model, or None for power-law.
        """
        try:
            from config.config_manager import ConfigManager
            sec = ConfigManager().get_section("pressure")
            model = sec.get("cal_model", "power")
            if model == "rational":
                a = sec.get("rat_a")
                b = sec.get("rat_b")
                c = sec.get("rat_c")
                d = sec.get("rat_d")
                if None not in (a, b, c, d) and any(v != 0 for v in (a, b, c, d)):
                    return "rational", None, None, (float(a), float(b), float(c), float(d))
            else:
                amp  = sec.get("cal_amp")
                expo = sec.get("cal_expo")
                if amp is not None and expo is not None:
                    return "power", float(amp), float(expo), None
        except Exception:
            pass
        return None

    def _save_cal_to_config(self, amp: float, expo: float):
        """Persist calibration coefficients into config.json."""
        try:
            from config.config_manager import ConfigManager
            ConfigManager().set_section("pressure", {"cal_amp": amp, "cal_expo": expo})
        except Exception:
            pass

    def _on_model_changed(self):
        """User toggled the Power/Rational selector on PressurePage."""
        for btn in self._model_group.buttons():
            if btn.isChecked():
                self._cal_model = btn.property("modelKey")
                break
        # Persist the selection so it survives restart
        try:
            from config.config_manager import ConfigManager
            ConfigManager().set_section("pressure", {"cal_model": self._cal_model})
        except Exception:
            pass

    def apply_cal_coeffs(self, model: str, params: dict):
        """Called by CalibrateWindow when the user clicks Apply.

        Updates the runtime pressure formula and persists to config.json.
        """
        print(f"[PressurePage.apply_cal_coeffs] model={model}, params={params}")
        self._cal_model = model
        if model == "rational":
            self._rat_params = (params["a"], params["b"], params["c"], params["d"])
            self._cal_amp    = None
            self._cal_expo   = None
        else:
            self._cal_amp    = params["amp"]
            self._cal_expo   = params["expo"]
            self._rat_params = None
        # sync the selector radio button if it exists
        if hasattr(self, "_model_btns"):
            btn = self._model_btns.get(model)
            if btn and not btn.isChecked():
                btn.setChecked(True)

    def _res_to_pressure(self, r: "float | None") -> "float | None":
        """Convert resistance (KΩ) to pressure (kPa).

        Uses the calibrated model when available, otherwise falls back to the
        built-in pressure_curve formula.
        """
        if r is None or r <= 0:
            return None
        if self._cal_model == "rational" and self._rat_params is not None:
            try:
                a, b, c, d = self._rat_params
                val = (a + b * r) / (1.0 + c * r + d * r ** 2)
                return float(val) if val > 0 else None
            except Exception:
                return None
        if self._cal_amp is not None and self._cal_expo is not None:
            try:
                return float(self._cal_amp * (r ** self._cal_expo))
            except Exception:
                return None
        return res_to_pressure(r)

    # ── UI build ─────────────────────────────────────────────────────────────

    def init_content(self):
        root = QVBoxLayout()
        root.setContentsMargins(4, 12, 4, 12)
        root.setSpacing(10)

        root.addWidget(self._build_header())

        self._config_panel = self._build_config_panel()
        root.addWidget(self._config_panel)

        self._bottom = self._build_bottom()
        root.addWidget(self._bottom, 1)

        self.layout.addLayout(root)

    # -- header ---------------------------------------------------------------

    def _build_header(self) -> QWidget:
        is_light = self._get_current_theme().lower() == "light"
        colors   = CARD_COLORS[is_light]

        header = QWidget()
        header.setObjectName("ph_header")
        header.setStyleSheet("#ph_header { background: transparent; }")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._title_lbl = QLabel("Pressure Monitor Page")
        self._title_lbl.setStyleSheet(
            f"font-size: 18px; font-weight: 600; "
            f"color: {colors['text']}; background: transparent;"
        )
        layout.addWidget(self._title_lbl)
        layout.addStretch()

        # Voltage-divider resistance (QDoubleSpinBox — values like 4.7 KΩ)
        self._rdiv_spin = QDoubleSpinBox()
        self._rdiv_spin.setObjectName("ph_rdiv_spin")
        self._rdiv_spin.setRange(0.1, 9999.0)
        self._rdiv_spin.setDecimals(1)
        self._rdiv_spin.setSingleStep(0.1)
        self._rdiv_spin.setValue(round(self._r_div, 1))   # use persisted value
        self._rdiv_spin.setFixedWidth(72)
        self._rdiv_spin.setMinimumHeight(32)
        self._rdiv_spin.setAlignment(Qt.AlignCenter)
        self._rdiv_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self._rdiv_spin.setToolTip("Voltage-divider resistance\nR = R_div × ADC / (4095 − ADC)")
        self._rdiv_spin.valueChanged.connect(self._on_rdiv_changed)
        layout.addWidget(self._rdiv_spin)

        _rdiv_lbl = QLabel("KΩ")
        _rdiv_lbl.setObjectName("ph_rdiv_lbl")
        _rdiv_lbl.setStyleSheet(f"color: {colors['muted']}; background: transparent; font-size: 12px;")
        layout.addWidget(_rdiv_lbl)

        # ── model selector (Power / Rational) ─────────────────────────────
        self._model_group = QButtonGroup(self)
        self._model_group.setExclusive(True)
        self._model_btns: "dict[str, QRadioButton]" = {}
        model_box    = QWidget()
        model_box.setObjectName("ph_model_box")
        model_layout = QHBoxLayout(model_box)
        model_layout.setContentsMargins(0, 0, 0, 0)
        model_layout.setSpacing(0)
        for key, label in (("power", "Power"), ("rational", "Rational")):
            btn = QRadioButton(label)
            btn.setObjectName("ph_model_radio")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(32)
            btn.setProperty("modelKey", key)
            if key == self._cal_model:
                btn.setChecked(True)
            self._model_group.addButton(btn)
            model_layout.addWidget(btn)
            self._model_btns[key] = btn
        self._model_group.buttonClicked.connect(self._on_model_changed)
        layout.addWidget(model_box)
        # ──────────────────────────────────────────────────────────────────

        self._kpa_btn = QPushButton("KPa")
        self._kpa_btn.setObjectName("ph_kpa_btn")
        self._kpa_btn.setMinimumHeight(32)
        self._kpa_btn.setCursor(Qt.PointingHandCursor)
        self._kpa_btn.setToolTip("Open the pressure calculator (weight \u2192 kPa)")
        self._kpa_btn.clicked.connect(self._show_calc_dialog)
        layout.addWidget(self._kpa_btn)

        self._fit_btn = QPushButton("Calibrate")
        self._fit_btn.setObjectName("ph_fit_btn")
        self._fit_btn.setMinimumHeight(32)
        self._fit_btn.setCursor(Qt.PointingHandCursor)
        self._fit_btn.setToolTip("Open power-law calibration window")
        self._fit_btn.clicked.connect(self._show_cal_window)
        layout.addWidget(self._fit_btn)

        self._vfy_btn = QPushButton("Verify")
        self._vfy_btn.setObjectName("ph_vfy_btn")
        self._vfy_btn.setMinimumHeight(32)
        self._vfy_btn.setCursor(Qt.PointingHandCursor)
        self._vfy_btn.setToolTip("Validate fitted curve on new test data")
        self._vfy_btn.clicked.connect(self._show_vfy_window)
        layout.addWidget(self._vfy_btn)

        self._help_btn = QPushButton("Help")
        self._help_btn.setObjectName("ph_help_btn")
        self._help_btn.setMinimumHeight(32)
        self._help_btn.setCursor(Qt.PointingHandCursor)
        self._help_btn.setToolTip("Open usage guide")
        self._help_btn.clicked.connect(self._show_help)
        layout.addWidget(self._help_btn)

        self._collapse_btn = QPushButton("\u25b2")
        self._collapse_btn.setFixedWidth(40)
        self._collapse_btn.setMinimumHeight(32)
        self._collapse_btn.setCursor(Qt.PointingHandCursor)
        self._collapse_btn.setToolTip("Collapse / expand port configuration")
        self._collapse_btn.clicked.connect(self._toggle_config)
        layout.addWidget(self._collapse_btn)

        # View selector: Log / View
        self._view_group = QButtonGroup(self)
        self._view_group.setExclusive(True)
        self._view_btns: "dict[str, QRadioButton]" = {}
        view_box    = QWidget()
        view_layout = QHBoxLayout(view_box)
        view_layout.setContentsMargins(0, 0, 0, 0)
        view_layout.setSpacing(2)
        for key, label in (("log", "Log"), ("view", "View")):
            btn = QRadioButton(label)
            btn.setObjectName("ph_view_radio")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(32)
            btn.setProperty("viewKey", key)
            self._view_group.addButton(btn)
            view_layout.addWidget(btn)
            self._view_btns[key] = btn
        self._view_btns["log"].setChecked(True)
        self._view_group.buttonClicked.connect(self._on_view_changed)
        layout.addWidget(view_box)

        return header

    @Slot()
    def _show_help(self):
        """Open the usage guide HTML in the system default browser.

        Search order:
          1. exe directory (deployed: help.html sits next to the exe)
          2. _MEIPASS/docs/ (PyInstaller onefile bundle)
          3. repo docs/ (development)
        """
        import sys
        candidates = []
        candidates.append(os.path.join(os.path.dirname(sys.executable), "help.html"))
        if hasattr(sys, "_MEIPASS"):
            candidates.append(os.path.join(sys._MEIPASS, "docs", "help.html"))
        candidates.append(os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "docs", "help.html",
        ))
        html_path = next((p for p in candidates if os.path.isfile(p)), candidates[-1])
        QDesktopServices.openUrl(QUrl.fromLocalFile(html_path))

    @Slot()
    def _show_calc_dialog(self):
        """Open (or re-focus) the weight → kPa calculator popup."""
        is_light = self._get_current_theme().lower() == "light"
        if self._calc_dialog is None:
            self._calc_dialog = PressureCalcDialog(self.window())
        self._calc_dialog.apply_theme(is_light)
        self._calc_dialog.show_centered(self)

    @Slot()
    def _show_cal_window(self):
        is_light = self._get_current_theme().lower() == "light"
        if self._cal_window is None:
            self._cal_window = CalibrateWindow(is_light=is_light)
            self._cal_window.apply_coeffs.connect(self.apply_cal_coeffs)
        # Sync model from PressurePage each time the window opens
        self._cal_window.set_model(self._cal_model)
        self._cal_window.apply_theme(is_light)
        self._cal_window.show()
        self._cal_window.raise_()
        self._cal_window.activateWindow()

    @Slot()
    def _show_vfy_window(self):
        is_light = self._get_current_theme().lower() == "light"
        if self._vfy_window is None:
            self._vfy_window = CalVerifyWindow(is_light=is_light)
        try:
            from config.config_manager import ConfigManager
            sec = ConfigManager().get_section("pressure")
        except Exception:
            sec = {}
        if self._cal_model == "rational" and self._rat_params is not None:
            cal_r2 = sec.get("rat_r2")
            self._vfy_window.set_cal_params(
                None, None, cal_r2=cal_r2,
                model="rational", rat_params=self._rat_params,
            )
        else:
            amp   = self._cal_amp
            expo  = self._cal_expo
            cal_r2 = sec.get("cal_r2")
            self._vfy_window.set_cal_params(
                amp, expo, cal_r2=cal_r2,
                model="power",
            )
        self._vfy_window.apply_theme(is_light)
        self._vfy_window.show()
        self._vfy_window.raise_()
        self._vfy_window.activateWindow()

    def on_deactivate(self):
        if self._calc_dialog is not None:
            self._calc_dialog.close()

    # -- config panel ---------------------------------------------------------

    def _build_config_panel(self) -> QWidget:
        is_light = self._get_current_theme().lower() == "light"
        panel = QFrame()
        panel.setObjectName("ph_config_panel")
        panel.setStyleSheet("#ph_config_panel { background: transparent; }")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._port_card = PressurePortCard(is_light, panel)
        self._port_card.open_requested.connect(self._open_port)
        self._port_card.close_requested.connect(self._stop_reader)
        layout.addWidget(self._port_card)

        return panel

    # -- bottom area ----------------------------------------------------------

    def _build_bottom(self) -> QStackedWidget:
        stack = QStackedWidget()
        stack.setObjectName("ph_bottom")

        # ---- Log view ----
        log_frame = QFrame()
        log_frame.setObjectName("ph_log_frame")
        log_layout = QVBoxLayout(log_frame)
        log_layout.setContentsMargins(10, 8, 10, 8)
        log_layout.setSpacing(6)

        log_toolbar = QHBoxLayout()
        log_toolbar.setContentsMargins(0, 0, 0, 0)
        log_toolbar.setSpacing(8)
        self._log_title = QLabel("Log")
        self._log_title.setStyleSheet("font-size: 12px; font-weight: 600; background: transparent;")
        log_toolbar.addWidget(self._log_title)
        log_toolbar.addStretch()
        self._auto_scroll = QCheckBox("Auto")
        self._auto_scroll.setChecked(True)
        self._auto_scroll.setCursor(Qt.PointingHandCursor)
        log_toolbar.addWidget(self._auto_scroll)
        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setFixedWidth(70)
        self._clear_btn.setMinimumHeight(28)
        self._clear_btn.setCursor(Qt.PointingHandCursor)
        self._clear_btn.clicked.connect(self._clear_view)
        log_toolbar.addWidget(self._clear_btn)
        log_layout.addLayout(log_toolbar)

        self._console = QPlainTextEdit()
        self._console.setObjectName("ph_console")
        self._console.setReadOnly(True)
        self._console.setMaximumBlockCount(MAX_LOG_BLOCKS)
        self._console.setFrameShape(QFrame.NoFrame)
        log_layout.addWidget(self._console, 1)
        stack.addWidget(log_frame)

        # ---- View (split) ----
        view_frame = QFrame()
        view_frame.setObjectName("ph_view_frame")
        view_layout = QVBoxLayout(view_frame)
        view_layout.setContentsMargins(0, 0, 0, 0)
        view_layout.setSpacing(0)

        is_light = self._get_current_theme().lower() == "light"
        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setHandleWidth(3)
        self._splitter.setObjectName("ph_splitter")

        # Left: zone panel (vertical 4-row)
        left_wrap = QFrame()
        left_wrap.setObjectName("ph_left_wrap")
        left_layout = QVBoxLayout(left_wrap)
        left_layout.setContentsMargins(8, 8, 4, 8)
        left_layout.setSpacing(0)

        self._heatmap = PressureHeatmap(is_light, left_wrap)
        left_layout.addWidget(self._heatmap, 1)
        self._splitter.addWidget(left_wrap)

        # Right: data table + live curve (vertical)
        right_wrap = QFrame()
        right_wrap.setObjectName("ph_right_wrap")
        right_layout = QVBoxLayout(right_wrap)
        right_layout.setContentsMargins(4, 8, 8, 8)
        right_layout.setSpacing(6)

        self._table = PressureDataTable(is_light, right_wrap)
        self._curve = PressureCurve(is_light, right_wrap)
        right_layout.addWidget(self._table, TABLE_CHART_RATIO[0])
        right_layout.addWidget(self._curve, TABLE_CHART_RATIO[1])

        self._splitter.addWidget(right_wrap)
        self._splitter.setStretchFactor(0, HEATMAP_CHART_RATIO[0])
        self._splitter.setStretchFactor(1, HEATMAP_CHART_RATIO[1])

        view_layout.addWidget(self._splitter, 1)
        stack.addWidget(view_frame)

        self._bottom_stack = stack
        return stack

    # ── theme ─────────────────────────────────────────────────────────────────

    def apply_base_style(self, theme_name="dark"):
        super().apply_base_style(theme_name)
        is_light = theme_name.lower() == "light"
        colors   = CARD_COLORS[is_light]

        if hasattr(self, "_title_lbl"):
            self._title_lbl.setStyleSheet(
                f"font-size: 18px; font-weight: 600; color: {colors['text']}; "
                "background: transparent;"
            )
        if hasattr(self, "_log_title"):
            self._log_title.setStyleSheet(
                f"font-size: 12px; font-weight: 600; color: {colors['muted']}; "
                "background: transparent;"
            )

        # Card backgrounds
        for oid in ("ph_log_frame", "ph_left_wrap", "ph_right_wrap"):
            w = self.findChild(QFrame, oid)
            if w:
                w.setStyleSheet(
                    f"#{oid} {{ background-color: {colors['bg']}; "
                    f"border: 1px solid {colors['border']}; border-radius: 10px; }}"
                )

        if hasattr(self, "_console"):
            self._console.setStyleSheet(
                f"QPlainTextEdit {{ background-color: {colors['bg']}; "
                f"border: 1px solid {colors['border']}; border-radius: 8px; "
                f"color: {colors['log_text']}; padding: 8px; "
                "selection-background-color: #568af2; }"
            )

        # Buttons
        self.setStyleSheet(self.styleSheet() + f"""
            QPushButton {{
                background-color: {'#48515e' if not is_light else '#ffffff'};
                color: {colors['text']};
                border: none;
                border-radius: 5px;
                padding: 5px 11px;
            }}
            QPushButton:hover {{
                background-color: {'#5a6675' if not is_light else '#f5f6f9'};
            }}
            QPushButton:pressed {{
                background-color: {'#343c47' if not is_light else '#e2e9f7'};
            }}
            QPushButton:disabled {{
                color: {'#87919d' if not is_light else '#9aa3ad'};
                background-color: {'#303740' if not is_light else '#eceff2'};
            }}
            QRadioButton#ph_view_radio,
            QRadioButton#ph_model_radio {{
                background: transparent; border: none;
                color: {colors['muted']}; padding: 2px 8px; font-size: 12px;
            }}
            QRadioButton#ph_view_radio:hover,
            QRadioButton#ph_model_radio:hover {{ color: {colors['text']}; }}
            QRadioButton#ph_view_radio:checked,
            QRadioButton#ph_model_radio:checked {{
                color: {colors['text']}; font-weight: 600;
            }}
            QRadioButton#ph_view_radio::indicator,
            QRadioButton#ph_model_radio::indicator {{
                width: 12px; height: 12px; border-radius: 7px;
                border: 2px solid {'#9aa3b0' if not is_light else '#b6bfc8'};
                background: transparent;
            }}
            QRadioButton#ph_view_radio::indicator:checked,
            QRadioButton#ph_model_radio::indicator:checked {{
                border: 2px solid {'#3f7fd6' if not is_light else '#368cff'};
                background: {'#3f7fd6' if not is_light else '#368cff'};
            }}
            QSplitter#ph_splitter::handle {{
                background: {'#4a5563' if not is_light else '#b8c1cc'};
                margin: 0 1px;
                border-radius: 1px;
            }}
            QSplitter#ph_splitter::handle:hover {{
                background: {'#568af2' if not is_light else '#368cff'};
            }}
            QSplitter#ph_splitter::handle:pressed {{
                background: {'#6ea3ff' if not is_light else '#1f7bff'};
            }}
        """)

        if getattr(self, "_cal_window", None) is not None:
            self._cal_window.apply_theme(is_light)
        if hasattr(self, "_port_card"):
            self._port_card.apply_theme(is_light)
        if hasattr(self, "_heatmap"):
            self._heatmap.apply_theme(is_light)
        if hasattr(self, "_table"):
            self._table.apply_theme(is_light)
        if hasattr(self, "_curve"):
            self._curve.apply_theme(is_light)
        if getattr(self, "_calc_dialog", None) is not None:
            self._calc_dialog.apply_theme(is_light)

    # ── view switching ────────────────────────────────────────────────────────

    @Slot()
    def _on_view_changed(self, _btn):
        for key, btn in self._view_btns.items():
            if btn.isChecked():
                self._view_mode = key
                break
        self._bottom_stack.setCurrentIndex(1 if self._view_mode == "view" else 0)

    @Slot()
    def _toggle_config(self):
        self._config_collapsed = not self._config_collapsed
        self._config_panel.setVisible(not self._config_collapsed)
        self._collapse_btn.setText("\u25bc" if self._config_collapsed else "\u25b2")
        self._collapse_btn.setToolTip(
            "Expand port configuration" if self._config_collapsed
            else "Collapse port configuration"
        )

    def _clear_view(self):
        if self._view_mode == "view":
            self._curve.clear()
            self._table.clear()
        else:
            self._console.clear()

    # ── serial ────────────────────────────────────────────────────────────────

    @Slot(str, int)
    def _open_port(self, port: str, baud: int):
        if self._reader is not None:
            return
        reader = PressureReader(port, baud, self._r_div, self)
        reader.hex_line_received.connect(self._on_hex_line)
        reader.frame_received.connect(self._on_frame)
        reader.error_occurred.connect(self._on_reader_error)
        reader.finished.connect(self._on_reader_finished)
        reader.start()
        self._reader = reader
        self._port_card.set_open(True)
        self._append_log(f"=== opened {port} @ {baud} ===")

    @Slot()
    def _stop_reader(self):
        r = self._reader
        if r is None:
            return
        self._reader = None
        r.stop()
        self._port_card.set_open(False)
        self._reset_pressure()
        self._append_log("=== port closed ===")

    @Slot()
    def _on_reader_finished(self):
        # Thread ended on its own (e.g. device disconnected)
        if self._reader is not None:
            self._reader = None
            self._port_card.set_open(False)
            self._reset_pressure()
            self._append_log("=== connection lost ===")

    @Slot(str)
    def _on_reader_error(self, msg: str):
        self._reader = None
        self._port_card.set_open(False)
        self._reset_pressure()
        self._append_log(f"(!) {msg}")
        self.show_error("Serial", msg)

    def _reset_pressure(self):
        """Stop live display; curve and table keep their last-received state."""
        self._last_values = [ADC_MAX] * 4
        self._heatmap.update_values(self._last_values)

    @Slot()
    def _on_rdiv_changed(self):
        """Apply the new divider resistance and persist it to config."""
        val = float(self._rdiv_spin.value())
        if val > 0:
            self._r_div = val
            self._save_rdiv_to_config(val)
            if self._reader is not None:
                self._reader.set_r_div(val)

    @Slot(str)
    def _on_hex_line(self, hex_text: str):
        self._append_log(hex_text)

    @Slot(object)
    def _on_frame(self, frame: PressureFrame):
        self._last_values = list(frame.ch)
        self._heatmap.update_values(self._last_values)
        self._curve.push(self._last_values)
        res = tuple(
            round(adc_to_resistance(adc, self._r_div), 2)
            for adc in frame.ch
        )
        self._table.update_values(self._last_values, res,
                                  pressure_fn=self._res_to_pressure)
        # Feed calibration window if open (kPa no longer derived — the
        # calibration window only consumes resistance; pressure is hand-entered)
        if self._cal_window is not None and self._cal_window.isVisible():
            res_f = [float(r) for r in res]
            self._cal_window.feed_live(res_f)

    def _append_log(self, text: str):
        sb = self._console.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        self._console.appendPlainText(text)
        if self._auto_scroll.isChecked() or at_bottom:
            sb.setValue(sb.maximum())

    # ── port scanning ─────────────────────────────────────────────────────────

    @Slot(list)
    def _on_ports_found(self, ports):
        sig = tuple(sorted(ports))
        if sig == self._port_signature:
            return
        self._port_signature = sig
        self._port_card.set_ports(list(ports))
        # Auto-select first available port when idle and nothing is chosen yet
        if self._reader is None and not self._port_card.current_port() and ports:
            first_device = sorted([d for d, _ in ports], key=lambda s: [
                int(x) if x.isdigit() else x.lower()
                for x in re.split(r"(\d+)", s)
            ])[0]
            self._port_card.set_selected_port(first_device)

    @Slot(str)
    def _on_scan_failed(self, msg: str):
        self.show_warning("Serial Port", f"Port scan failed: {msg}")

    # ── lifecycle ─────────────────────────────────────────────────────────────

    def showEvent(self, event):
        super().showEvent(event)
        if not self._scanner.isRunning():
            self._scanner.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._scanner.stop()

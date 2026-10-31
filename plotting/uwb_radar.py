# -*- coding: utf-8 -*-
"""Low-latency UWB lower-half radar view.

The widget intentionally uses Qt's own QPainter rather than pyqtgraph: the view
is a single polar scene with a small amount of animation, so immediate-mode
painting keeps the dependency and update path small.
"""

import math
import re
import time
from collections import deque

from PySide6.QtCore import QPointF, QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QVBoxLayout, QWidget


class UwbRadarWidget(QWidget):
    """Draw a smoothed target in a -90°..90° lower-half polar display."""

    _SAMPLE_RE = re.compile(
        r"Dist:\s*(-?\d+(?:\.\d+)?).*?Azimuth:\s*(-?\d+(?:\.\d+)?)"
    )
    MAX_RANGE_CM = 1000.0
    MAX_JUMP_CM = 250.0
    MAX_ANGLE_JUMP = 100.0
    SMOOTHING = 0.32
    TRAIL_SIZE = 32

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._trail = deque(maxlen=self.TRAIL_SIZE)
        self._target = None
        self._last_sample_time = None
        self._distance_cm = None
        self._azimuth_deg = None
        self._animation_phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._advance_animation)
        self._timer.start()
        self.setMinimumSize(280, 220)
        self.apply_theme(is_light)

    def _advance_animation(self):
        self._animation_phase = (self._animation_phase + 0.018) % 1.0
        self.update()

    def feed(self, text: str):
        now = time.monotonic()
        changed = False
        for line in text.splitlines():
            core = line.split("Avg ")[0]
            core = re.split(r"Destination|Dest ", core)[0]
            match = self._SAMPLE_RE.search(core)
            if not match:
                continue
            distance = float(match.group(1))
            azimuth = float(match.group(2))
            if not math.isfinite(distance) or not math.isfinite(azimuth):
                continue
            if not (0.0 < distance <= self.MAX_RANGE_CM and -90.0 <= azimuth <= 90.0):
                continue

            angle = math.radians(azimuth)
            raw = (distance * math.sin(angle), distance * math.cos(angle))
            if self._target is not None:
                jump = math.hypot(raw[0] - self._target[0], raw[1] - self._target[1])
                angle_delta = abs(azimuth - self._azimuth_deg)
                if jump > self.MAX_JUMP_CM or angle_delta > self.MAX_ANGLE_JUMP:
                    continue
                factor = self.SMOOTHING
                self._target = (
                    self._target[0] + factor * (raw[0] - self._target[0]),
                    self._target[1] + factor * (raw[1] - self._target[1]),
                )
                self._distance_cm += factor * (distance - self._distance_cm)
                self._azimuth_deg += factor * (azimuth - self._azimuth_deg)
            else:
                self._target = raw
                self._distance_cm = distance
                self._azimuth_deg = azimuth
            self._last_sample_time = now
            self._trail.append(self._target)
            changed = True

        if changed:
            self.update()

    def clear(self):
        self._trail.clear()
        self._target = None
        self._last_sample_time = None
        self._distance_cm = None
        self._azimuth_deg = None
        self.update()

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        self.update()

    @staticmethod
    def _polar_path(center, radius, start_deg=-90.0, end_deg=90.0, steps=96):
        path = QPainterPath()
        for index in range(steps + 1):
            angle = math.radians(start_deg + (end_deg - start_deg) * index / steps)
            point = QPointF(
                center.x() + radius * math.sin(angle),
                center.y() + radius * math.cos(angle),
            )
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        return path

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._is_light:
            grid = QColor("#91a4ad")
            text = QColor("#56616b")
            line = QColor("#3a9d91")
            blue = QColor("#368cff")
            gold = QColor("#e1a52e")
            origin_color = QColor("#3d626a")
        else:
            grid = QColor("#6d8490")
            text = QColor("#becbd0")
            line = QColor("#4db9aa")
            blue = QColor("#55a2ff")
            gold = QColor("#f2bd52")
            origin_color = QColor("#9eb7bd")

        side = max(80.0, min(self.width() - 52.0, self.height() * 1.75))
        radius = side / 2.0
        center = QPointF(self.width() / 2.0, 24.0)
        if center.y() + radius > self.height() - 12:
            radius = max(40.0, self.height() - center.y() - 12.0)
        pixels_per_cm = radius / self.MAX_RANGE_CM

        # Animated ambient ripple rings, clipped by the lower-half radar path.
        painter.save()
        clip = self._polar_path(center, radius, -90, 90)
        clip.lineTo(center)
        clip.closeSubpath()
        painter.setClipPath(clip)
        for ring_index in range(4):
            fraction = (self._animation_phase + ring_index / 4.0) % 1.0
            ring_radius = radius * fraction
            alpha = int(76 * (1.0 - fraction) ** 1.6)
            painter.setPen(QPen(QColor(line.red(), line.green(), line.blue(), alpha), 1.4))
            painter.drawEllipse(center, ring_radius, ring_radius)
        painter.restore()

        painter.setPen(QPen(grid, 1, Qt.DashLine))
        for fraction in (0.25, 0.5, 0.75, 1.0):
            painter.drawPath(self._polar_path(center, radius * fraction))
        painter.setPen(QPen(grid, 1))
        painter.drawLine(QPointF(center.x() - radius, center.y()),
                         QPointF(center.x() + radius, center.y()))
        painter.drawLine(center, QPointF(center.x(), center.y() + radius))

        painter.setPen(QPen(text, 1))
        painter.drawText(QPointF(center.x() - radius - 28, center.y() + 18), "-90°")
        painter.drawText(QPointF(center.x() - 12, center.y() - 7), "0°")
        painter.drawText(QPointF(center.x() + radius + 6, center.y() + 18), "90°")
        for fraction in (0.25, 0.5, 0.75, 1.0):
            painter.drawText(QPointF(center.x() + 7, center.y() + radius * fraction),
                             f"{self.MAX_RANGE_CM * fraction:.0f} cm")

        to_point = lambda p: QPointF(
            center.x() + p[0] * pixels_per_cm,
            center.y() + p[1] * pixels_per_cm,
        )
        if len(self._trail) > 1:
            points = list(self._trail)
            for index, (first, second) in enumerate(zip(points, points[1:])):
                alpha = int(25 + 135 * (index + 1) / len(points))
                painter.setPen(QPen(QColor(line.red(), line.green(), line.blue(), alpha), 2))
                painter.drawLine(to_point(first), to_point(second))

        painter.setPen(QPen(origin_color, 2))
        painter.setBrush(origin_color)
        painter.drawEllipse(center, 5, 5)
        painter.drawText(QPointF(center.x() + 9, center.y() - 8), "Origin")

        if self._target is not None:
            target = to_point(self._target)
            painter.setPen(QPen(line, 2))
            painter.drawLine(center, target)

            # Golden animated halo around the blue target point.
            pulse = 10.0 + 7.0 * (0.5 + 0.5 * math.sin(self._animation_phase * math.tau))
            alpha = int(55 + 85 * (0.5 + 0.5 * math.sin(self._animation_phase * math.tau)))
            painter.setPen(QPen(QColor(gold.red(), gold.green(), gold.blue(), alpha), 2.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(target, pulse, pulse)
            painter.setPen(QPen(QColor(gold.red(), gold.green(), gold.blue(), 190), 1))
            painter.drawEllipse(target, pulse + 5, pulse + 5)
            painter.setPen(QPen(blue, 2))
            painter.setBrush(blue)
            painter.drawEllipse(target, 5, 5)

        painter.setPen(QPen(text, 1))
        if self._target is None:
            label = "Waiting for valid range and azimuth data"
        else:
            age = max(0.0, time.monotonic() - self._last_sample_time)
            state = "Live" if age < 2.0 else "Stale"
            label = f"{state}   {self._distance_cm:.0f} cm   {self._azimuth_deg:.1f}°"
        painter.drawText(12, self.height() - 12, label)
        painter.end()


class UwbRadarPanel(QWidget):
    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)
        self.radar = UwbRadarWidget(is_light, self)
        layout.addWidget(self.radar, 1)
        self.apply_theme(is_light)

    def feed(self, text: str):
        self.radar.feed(text)

    def clear(self):
        self.radar.clear()

    def apply_theme(self, is_light: bool):
        self.radar.apply_theme(is_light)

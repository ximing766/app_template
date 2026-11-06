# -*- coding: utf-8 -*-
"""Low-latency UWB lower-half radar view.

The widget intentionally uses Qt's own QPainter rather than a chart library: the
view is a single polar scene with a small amount of animation, so immediate-mode
painting keeps the dependency and update path small.
"""

import math
import time
from collections import deque

from PySide6.QtCore import QPointF, QTimer, Qt
from PySide6.QtGui import (
    QBrush, QColor, QPainter, QPainterPath, QPen, QRadialGradient,
)
from PySide6.QtWidgets import QVBoxLayout, QWidget

from plotting.aoa_from_pdoa import PdoaAngleFilter, UwbAoAFrameParser


class UwbRadarWidget(QWidget):
    """Draw a smoothed target in a -90deg..90deg lower-half polar display.

    The bearing comes from the host-side PDoA conversion (see
    :mod:`plotting.aoa_from_pdoa`), not from the device ``Azimuth`` field:
    that field is a fixed sentinel because the module has no PDoA->angle table.
    """

    MAX_RANGE_CM = 500.0      # Maximum display range (clipped at 300 in radar)
    RADAR_RANGE_CM = 300.0    # Range shown in radar display
    MAX_JUMP_CM = 250.0
    TRAIL_SIZE = 32
    CM_PER_FRAME = 8.0
    MAX_INTERP_FRAMES = 30
    MIN_RANGE_CM = 5.0
    PULSE_TICK_MS = 50
    PULSE_PHASE_STEP = 0.010     # 50 ms tick -> one ring every ~5 s
    PULSE_RINGS = 3              # overlapping waves for a continuous look

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._parser = UwbAoAFrameParser()
        self._angle_filter = PdoaAngleFilter()
        self._is_nlos = False
        self._origin = (0.0, 0.0)
        self._trail = deque([self._origin], maxlen=self.TRAIL_SIZE)
        self._target = self._origin
        self._goal_target = self._origin
        self._last_raw_target = None
        self._has_measurement = False
        self._last_sample_time = None
        self._distance_cm = 0.0
        self._azimuth_deg = 0.0
        self._start_distance_cm = 0.0
        self._start_azimuth_deg = 0.0
        self._goal_distance_cm = 0.0
        self._goal_azimuth_deg = 0.0
        self._animation_step = 0
        self._animation_total = 0
        self._start_target = self._origin
        self._pulse_phase = 0.0
        self._ring_phase = 0.0       # expanding wavefront, decorative only
        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._advance_animation)
        # The halo keeps breathing even while the target is standing still.
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(self.PULSE_TICK_MS)
        self._pulse_timer.timeout.connect(self._advance_pulse)
        self._pulse_timer.start()
        self.setMinimumSize(280, 220)
        self.apply_theme(is_light)

    def _advance_pulse(self):
        self._pulse_phase = (self._pulse_phase + 0.09) % 1.0
        # The wavefront keeps expanding whether or not a target is present, so
        # the view reads as "radar running" even before the first sample.
        self._ring_phase = (self._ring_phase + self.PULSE_PHASE_STEP) % 1.0
        if self.isVisible():
            self.update()

    def _advance_animation(self):
        if self._animation_step < self._animation_total:
            self._animation_step += 1
            progress = self._animation_step / self._animation_total
            # Smoothstep keeps the beginning and end of a move calm while the
            # number of frames is still determined by the physical distance.
            eased = progress * progress * (3.0 - 2.0 * progress)
            self._target = (
                self._start_target[0] +
                (self._goal_target[0] - self._start_target[0]) * eased,
                self._start_target[1] +
                (self._goal_target[1] - self._start_target[1]) * eased,
            )
            self._distance_cm = (
                self._start_distance_cm +
                (self._goal_distance_cm - self._start_distance_cm) * eased
            )
            self._azimuth_deg = (
                self._start_azimuth_deg +
                (self._goal_azimuth_deg - self._start_azimuth_deg) * eased
            )
            if self._animation_step == self._animation_total:
                self._target = self._goal_target
                self._distance_cm = self._goal_distance_cm
                self._azimuth_deg = self._goal_azimuth_deg
            self._trail.append(self._target)
            self.update()
            if self._animation_step == self._animation_total:
                self._timer.stop()

    def _queue_target(self, raw, distance, azimuth, raw_measurement=None):
        start = self._target
        jump = math.hypot(raw[0] - start[0], raw[1] - start[1])
        if raw_measurement is None:
            raw_measurement = raw
        if self._has_measurement and self._last_raw_target is not None:
            raw_jump = math.hypot(
                raw_measurement[0] - self._last_raw_target[0],
                raw_measurement[1] - self._last_raw_target[1],
            )
            if raw_jump > self.MAX_JUMP_CM:
                return False

        self._start_target = start
        self._goal_target = raw
        self._last_raw_target = raw_measurement
        self._start_distance_cm = self._distance_cm
        self._start_azimuth_deg = self._azimuth_deg
        self._goal_distance_cm = distance
        self._goal_azimuth_deg = azimuth
        self._animation_step = 0
        self._animation_total = max(
            1, min(self.MAX_INTERP_FRAMES, int(math.ceil(jump / self.CM_PER_FRAME)))
        )
        if not self._trail or self._trail[-1] != start:
            self._trail.append(start)
        self._has_measurement = True
        self._last_sample_time = time.monotonic()
        self._timer.start()
        if jump == 0.0:
            self._target = raw
            self._distance_cm = distance
            self._azimuth_deg = azimuth
            self._trail.append(raw)
        return True

    def feed(self, text: str):
        changed = False
        for distance, is_nlos, pdoa in self._parser.feed(text):
            angle_deg = self._angle_filter.update(pdoa, is_nlos)
            if angle_deg is None:
                continue
            if not (self.MIN_RANGE_CM < distance <= self.MAX_RANGE_CM):
                continue
            self._is_nlos = is_nlos
            angle = math.radians(angle_deg)
            raw = (distance * math.sin(angle), distance * math.cos(angle))
            display_distance = min(distance, self.RADAR_RANGE_CM)
            scale = display_distance / distance
            display_target = (raw[0] * scale, raw[1] * scale)
            if self._queue_target(display_target, distance, angle_deg, raw):
                changed = True
        if changed:
            self.update()

    def clear(self):
        self._parser.reset()
        self._angle_filter.reset()
        self._is_nlos = False
        self._trail.clear()
        self._trail.append(self._origin)
        self._target = self._origin
        self._goal_target = self._origin
        self._start_target = self._origin
        self._last_raw_target = None
        self._has_measurement = False
        self._last_sample_time = None
        self._distance_cm = 0.0
        self._azimuth_deg = 0.0
        self._start_distance_cm = 0.0
        self._start_azimuth_deg = 0.0
        self._goal_distance_cm = 0.0
        self._goal_azimuth_deg = 0.0
        self._animation_step = 0
        self._animation_total = 0
        self._timer.stop()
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

    def _draw_pulse_rings(self, painter, center, radius):
        """Concentric waves expanding outward from the origin.

        Decorative only. There is deliberately no rotating line: a sweep line
        reads like a bearing indicator and would confuse the target plot, so
        the "running" impression comes from the expanding wavefronts instead.
        """
        if radius < 4.0:
            return
        base = QColor("#2f8d82") if self._is_light else QColor("#4db9aa")
        peak = 96 if self._is_light else 130
        painter.setBrush(Qt.NoBrush)
        for index in range(self.PULSE_RINGS):
            phase = (self._ring_phase + index / self.PULSE_RINGS) % 1.0
            ring_radius = radius * phase
            if ring_radius < 3.0:
                continue
            # Fade in over the first 20 % of the travel, then fade out towards
            # the rim so a new wave can take over without a visible jump.
            strength = min(1.0, phase * 5.0) * (1.0 - phase) ** 1.5
            if strength <= 0.02:
                continue
            halo = QColor(base)
            halo.setAlpha(int(peak * strength * 0.35))
            painter.setPen(QPen(halo, 4.0))
            painter.drawEllipse(center, ring_radius, ring_radius)
            core = QColor(base)
            core.setAlpha(int(peak * strength))
            painter.setPen(QPen(core, 1.5))
            painter.drawEllipse(center, ring_radius, ring_radius)

    def _draw_mask(self, painter, center, radius, clip):
        """Semi-transparent radial vignette.

        Only a soft darkening towards the rim: no lines of any kind, so it can
        never be mistaken for a scan line or a bearing indicator. The alpha is
        kept low so trail, grid and target stay readable underneath.
        """
        if self._is_light:
            edge = QColor(70, 96, 112, 26)
        else:
            edge = QColor(0, 6, 10, 84)

        clear = QColor(edge)
        clear.setAlpha(0)
        gradient = QRadialGradient(center, max(radius, 1.0) * 1.12)
        gradient.setColorAt(0.0, clear)
        gradient.setColorAt(0.55, clear)
        gradient.setColorAt(1.0, edge)

        painter.save()
        painter.setClipPath(clip)
        painter.setPen(Qt.NoPen)
        painter.fillPath(clip, QBrush(gradient))
        painter.restore()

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

        center = QPointF(self.width() / 2.0, 36.0)
        available_width = max(0.0, self.width() - 52.0)
        available_height = max(0.0, self.height() - center.y() - 12.0)
        side = min(available_width, self.height() * 1.75)
        radius = max(0.0, min(side / 2.0, available_height))
        pixels_per_cm = radius / self.RADAR_RANGE_CM if radius else 0.0

        clip = self._polar_path(center, radius, -90, 90)
        clip.lineTo(center)
        clip.closeSubpath()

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
                             f"{self.RADAR_RANGE_CM * fraction:.0f} cm")

        painter.save()
        painter.setClipPath(clip)
        self._draw_pulse_rings(painter, center, radius)
        to_point = lambda p: QPointF(
            center.x() + p[0] * pixels_per_cm,
            center.y() + p[1] * pixels_per_cm,
        )
        target = to_point(self._target)
        target_radius = math.hypot(*self._target)
        if len(self._trail) > 1:
            points = list(self._trail)
            for index, (first, second) in enumerate(zip(points, points[1:])):
                # Never paint a history segment that reaches past the live dot.
                if (math.hypot(*first) > target_radius + 0.5 or
                        math.hypot(*second) > target_radius + 0.5):
                    continue
                alpha = int(25 + 135 * (index + 1) / len(points))
                painter.setPen(QPen(QColor(line.red(), line.green(), line.blue(), alpha), 2))
                painter.drawLine(to_point(first), to_point(second))

        # Origin marker stays visible underneath the initial target.
        painter.setPen(QPen(origin_color, 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center, 8, 8)

        # Radial line and dot share the exact same end point.
        painter.setPen(QPen(line, 2))
        painter.drawLine(center, target)

        # Overlay last so the sweep and grid fade into depth while the target
        # dot and its halo (painted after) stay crisp.
        painter.restore()
        self._draw_mask(painter, center, radius, clip)

        # The halo is painted outside the polar clip so it stays a full ring,
        # including when the target is sitting on the origin.
        pulse = 9.0 + 4.0 * (0.5 + 0.5 * math.sin(self._pulse_phase * math.tau))
        halo = QColor(gold)
        halo.setAlpha(190)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(halo, 2.0))
        painter.drawEllipse(target, pulse, pulse)
        halo.setAlpha(110)
        painter.setPen(QPen(halo, 1.5))
        painter.drawEllipse(target, pulse + 5, pulse + 5)

        painter.setPen(QPen(blue, 1.2))
        painter.setBrush(blue)
        painter.drawEllipse(target, 6, 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(target, 2, 2)

        # Draw distance and azimuth at the top center in large bold blue text
        if self._target is not None:
            painter.setPen(QPen(blue, 1))
            font = painter.font()
            font.setPointSize(16)
            font.setBold(True)
            painter.setFont(font)

            data_text = f"{self._distance_cm:.0f} cm   {self._azimuth_deg:.1f}°"
            if self._is_nlos:
                data_text += "   NLoS"
            metrics = painter.fontMetrics()
            text_width = metrics.horizontalAdvance(data_text)
            x = (self.width() - text_width) / 2.0
            y = 15
            painter.drawText(int(x), int(y), data_text)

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

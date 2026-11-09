# -*- coding: utf-8 -*-
"""Low-latency UWB lower-half radar view.

The widget intentionally uses Qt's own QPainter rather than a chart library: the
view is a single polar scene with a small amount of animation, so immediate-mode
painting keeps the dependency and update path small.
"""

import math

from PySide6.QtCore import QPointF, QTimer, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QVBoxLayout, QWidget

from plotting.aoa_from_pdoa import (
    PdoaAngleFilter, UwbAoAFrameParser, pdoa_to_angle,
)

# Worst-case header line. The real values are formatted to the same character
# count so the block can be centred once and never shifts horizontally.
_HEADER_TEMPLATE = "{} cm {}°  {}".format(
    "0" * 5, " " * 6, " " * 4,
)


def _fixed(value, width, decimals, sign=False):
    """Format ``value`` into a fixed-width string.

    Overflow is signalled with ``*`` characters so the column width - and
    therefore the header layout - never changes.
    """
    fmt = "{:>+{w}.{d}f}" if sign else "{:>{w}.{d}f}"
    text = fmt.format(value, w=width, d=decimals)
    return "*" * width if len(text) > width else text


class UwbRadarWidget(QWidget):


    MAX_RANGE_CM = 500.0      # Samples beyond this only update the header text
    RADAR_RANGE_CM = 300.0    # Range shown in the radar display
    MIN_RANGE_CM = 5.0

    FRAME_INTERVAL_MS = 25

    # Exponential-approach constants.
    # The gain blends from APPROACH_K_MIN (noise / tiny jitter) up to
    # APPROACH_K_MAX (real physical movement) as the distance to the goal
    # grows.  No snap threshold: every move, however small, gets a smooth
    # slide rather than an instant teleport.
    APPROACH_K_MIN = 0.15
    APPROACH_K_MAX = 0.55
    APPROACH_DIST_CM = 20.0    # distance at which gain saturates
    SETTLE_THRESHOLD_CM = 0.2  # stop the frame timer once this close

    FILTER_BEARING = True

    def __init__(self, is_light=False, parent=None):
        super().__init__(parent)
        self._is_light = is_light
        self._parser = UwbAoAFrameParser()
        self._angle_filter = PdoaAngleFilter()
        self._is_nlos = False
        self._origin = (0.0, 0.0)
        self._target = self._origin
        self._goal_target = self._origin
        # Raw sample values - what the on-screen numbers show.
        self._distance_cm = 0.0
        self._azimuth_deg = 0.0
        self._pdoa_deg = 0.0
        # Cached background (grid, labels, vignette) so a repaint only draws
        # the moving parts.
        self._static_pixmap = None
        self._static_key = None
        self._static_geometry = None
        # Cached header font/width: building a QFont and measuring the template
        # four times on every repaint was pure waste.
        self._header_font = None
        self._header_font_key = None
        self._header_width = 0
        # Runs only while the dot is interpolating, never permanently.
        self._frame_timer = QTimer(self)
        self._frame_timer.setInterval(self.FRAME_INTERVAL_MS)
        self._frame_timer.setSingleShot(False)
        self._frame_timer.timeout.connect(self._on_frame)
        self.setMinimumSize(280, 220)
        self.apply_theme(is_light)

    def _on_frame(self):
        """Advance the dot toward the goal and repaint.

        The timer is started in :meth:`_apply_sample` and stopped inside
        :meth:`_step_animation` once the dot has settled.
        """
        self._step_animation()
        if self.isVisible():
            self.update()

    def hideEvent(self, event):
        # Stop the timer while hidden; snap to the current goal so the dot is
        # already in position when the view comes back.
        self._frame_timer.stop()
        self._target = self._goal_target
        super().hideEvent(event)

    def _step_animation(self):
        """Slide the dot toward the goal using an exponential approach.

        Unlike a fixed-duration tween, this never restarts a new motion from a
        fresh start point: each frame simply advances a fraction of the
        remaining distance. The fraction grows with the distance so a real
        movement (large displacement) snaps into place within a few frames
        while tiny noise/jitter is smoothed. The frame timer keeps running
        until the dot is within ``SETTLE_THRESHOLD_CM`` of the goal.
        """
        dx = self._goal_target[0] - self._target[0]
        dy = self._goal_target[1] - self._target[1]
        dist = math.hypot(dx, dy)
        if dist <= self.SETTLE_THRESHOLD_CM:
            self._target = self._goal_target
            self._frame_timer.stop()
            return
        # Ramp the gain with distance: small errors move gently (kills jitter),
        # large errors move fast (keeps up with a walking tag).
        k = self.APPROACH_K_MIN + (self.APPROACH_K_MAX - self.APPROACH_K_MIN) * \
            min(1.0, dist / self.APPROACH_DIST_CM)
        self._target = (
            self._target[0] + k * dx,
            self._target[1] + k * dy,
        )

    def _apply_sample(self, display_target):
        """Slide the dot smoothly toward one sample's display position.

        The header numbers are updated separately in :meth:`feed` from the raw
        sample, so this method only drives the dot motion.
        """
        self._goal_target = display_target

        if not self.isVisible():
            # Nothing to animate while the view is hidden; just track the value
            # so the first paint after showing it is already correct.
            self._target = display_target
            return

        # Kick off the frame timer if it isn't already running; _step_animation
        # stops it once the dot settles.
        if not self._frame_timer.isActive():
            self._frame_timer.start()

    def feed(self, text: str):
        changed = False
        for distance, is_nlos, pdoa in self._parser.feed(text):
            self._is_nlos = is_nlos

            self._distance_cm = distance
            self._pdoa_deg = pdoa
            raw_angle = pdoa_to_angle(pdoa)
            if raw_angle is not None:
                self._azimuth_deg = raw_angle
            changed = True

            # Only position the dot when the sample is inside the display range
            # and the bearing is usable; otherwise just the header refreshes.
            if not (self.MIN_RANGE_CM < distance <= self.MAX_RANGE_CM):
                continue
            if raw_angle is None:
                continue

            if self.FILTER_BEARING:
                angle_deg = self._angle_filter.update(pdoa, is_nlos)
            else:
                angle_deg = raw_angle
            if angle_deg is None:
                continue

            angle = math.radians(angle_deg)
            raw = (distance * math.sin(angle), distance * math.cos(angle))
            display_distance = min(distance, self.RADAR_RANGE_CM)
            scale = display_distance / distance
            display_target = (raw[0] * scale, raw[1] * scale)
            self._apply_sample(display_target)
        if changed:
            self.update()

    def clear(self):
        self._parser.reset()
        self._angle_filter.reset()
        self._is_nlos = False
        self._target = self._origin
        self._goal_target = self._origin
        self._distance_cm = 0.0
        self._azimuth_deg = 0.0
        self._pdoa_deg = 0.0
        self._frame_timer.stop()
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
    def _geometry(self):
        center = QPointF(self.width() / 2.0, 36.0)
        available_width = max(0.0, self.width() - 52.0)
        available_height = max(0.0, self.height() - center.y() - 12.0)
        side = min(available_width, self.height() * 1.75)
        radius = max(0.0, min(side / 2.0, available_height))
        pixels_per_cm = radius / self.RADAR_RANGE_CM if radius else 0.0

        clip = self._polar_path(center, radius, -90, 90)
        clip.lineTo(center)
        clip.closeSubpath()
        return center, radius, pixels_per_cm, clip

    def _static_layer(self):
        """Grid, axis labels and vignette, rendered once per size/theme.

        Rebuilding five polar paths plus two gradients on every frame cost
        ~8 ms and made the whole app sluggish while the radar was visible.
        """
        key = (self.width(), self.height(),
               round(self.devicePixelRatioF(), 2), self._is_light)
        if self._static_key == key and self._static_pixmap is not None:
            return self._static_pixmap, self._static_geometry

        center, radius, pixels_per_cm, clip = self._geometry()

        if self._is_light:
            grid = QColor("#91a4ad")
            text = QColor("#56616b")
        else:
            grid = QColor("#6d8490")
            text = QColor("#becbd0")

        dpr = self.devicePixelRatioF()
        pixmap = QPixmap(max(1, int(self.width() * dpr)),
                         max(1, int(self.height() * dpr)))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)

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

        # A uniform tint across the whole polar disc so every range ring sits
        # on the same background. Previously only the outer ring overlapped the
        # vignette; the inner rings showed the page through, so they read as a
        # different colour. The tint is opaque enough to read as a distinct
        # radar surface against the page without turning into a solid slab.
        if self._is_light:
            disc = QColor(70, 96, 112, 60)
        else:
            disc = QColor(0, 8, 14, 130)
        painter.setPen(Qt.NoPen)
        painter.setBrush(disc)
        painter.drawPath(clip)

        painter.end()

        self._static_pixmap = pixmap
        self._static_key = key
        self._static_geometry = (center, radius, pixels_per_cm, clip)
        return pixmap, self._static_geometry

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._is_light:
            line = QColor("#3a9d91")
            blue = QColor("#368cff")
            gold = QColor("#e1a52e")
            origin_color = QColor("#3d626a")
        else:
            line = QColor("#4db9aa")
            blue = QColor("#55a2ff")
            gold = QColor("#f2bd52")
            origin_color = QColor("#9eb7bd")

        static, (center, _radius, pixels_per_cm, clip) = self._static_layer()
        painter.drawPixmap(0, 0, static)

        painter.save()
        painter.setClipPath(clip)
        to_point = lambda p: QPointF(
            center.x() + p[0] * pixels_per_cm,
            center.y() + p[1] * pixels_per_cm,
        )
        target = to_point(self._target)

        # Origin marker stays visible underneath the initial target.
        painter.setPen(QPen(origin_color, 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center, 8, 8)

        # Radial line and dot share the exact same end point.
        painter.setPen(QPen(line, 2))
        painter.drawLine(center, target)
        painter.restore()

        # The halo is painted outside the polar clip so it stays a full ring,
        # including when the target is sitting on the origin. It is static: a
        # breathing halo would need a permanent repaint loop again.
        halo = QColor(gold)
        halo.setAlpha(190)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(halo, 2.0))
        painter.drawEllipse(target, 9, 9)
        halo.setAlpha(110)
        painter.setPen(QPen(halo, 1.5))
        painter.drawEllipse(target, 14, 14)

        painter.setPen(QPen(blue, 1.2))
        painter.setBrush(blue)
        painter.drawEllipse(target, 6, 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(target, 2, 2)


        painter.setPen(QPen(blue, 1))
        data_text = "{} cm {}°  {}".format(
            _fixed(self._distance_cm, 5, 0),
            _fixed(self._azimuth_deg, 6, 1, sign=True),
            "NLoS" if self._is_nlos else "LoS ",
        )
        header_font, text_width = self._header_font_metrics()
        painter.setFont(header_font)
        painter.drawText(int(max(0, (self.width() - text_width) / 2.0)), 15,
                         data_text)

        painter.end()

    def _header_font_metrics(self):
        """Monospace header font and the advance of the template, cached.

        The font only depends on the widget width and the inherited font, so
        measuring it again on every repaint is wasted work.
        """
        key = (self.width(), self.font().toString())
        if key == self._header_font_key and self._header_font is not None:
            return self._header_font, self._header_width

        font = QFont(self.font())
        font.setFamilies(["Consolas", "DejaVu Sans Mono", "Courier New",
                          "monospace"])
        font.setStyleHint(QFont.Monospace)
        font.setBold(True)
        width = 0
        # Shrink only when the widget is genuinely too narrow for the full line.
        for point_size in (15, 13, 11, 9):
            font.setPointSize(point_size)
            width = QFontMetrics(font).horizontalAdvance(_HEADER_TEMPLATE)
            if width <= self.width() - 8:
                break

        self._header_font = font
        self._header_width = width
        self._header_font_key = key
        return font, width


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

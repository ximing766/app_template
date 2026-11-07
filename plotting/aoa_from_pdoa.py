# -*- coding: utf-8 -*-
"""Angle of arrival reconstructed from PDoA on the host side.

The module reports an empty PDoA->angle calibration table
(AOA_ANTENNAS_PDOA_CALIB reads back as 242 zero bytes), so its own ``Azimuth``
field is a fixed ``-60.0 deg`` sentinel with ``FOM 0%``. The phase difference
is still measured correctly, so the bearing is computed here instead:

    PDoA[deg] = 360 * (d / lambda) * sin(theta)
    theta     = asin(PDoA / K)        with  K = 360 * d / lambda

``d`` is the RX antenna spacing and ``lambda`` the channel 9 wavelength:

* ``AOA_PHASEFLIP_ANTSPACING`` reads back as ``0x28`` = 40, which the device
  decoder halves, so ``d = 20 mm``.
* channel 9 centre frequency is 7987.2 MHz, ``lambda = 37.53 mm``.

That gives ``K = 191.8 deg``, so ``|PDoA| = 160 deg`` corresponds to a bearing
of +/-56.5 deg. A measured PDoA beyond +/-160 deg is rejected: the phase wraps
there and ``asin()`` would fold it back to a plausible but wrong bearing.

See ``AOA_FROM_PDOA.md`` next to this file for the full derivation and the
calibration dead-end that made the host-side conversion necessary.
"""

import math
import re
from collections import deque

CH9_CENTER_HZ = 7987.2e6
SPEED_OF_LIGHT_M_S = 299792458.0

ANTENNA_SPACING_MM = 20.0
WAVELENGTH_MM = SPEED_OF_LIGHT_M_S / CH9_CENTER_HZ * 1000.0
PDOA_FULL_SCALE_DEG = 360.0 * (ANTENNA_SPACING_MM / WAVELENGTH_MM)

# Outside this window the phase has wrapped and the value is unusable.
PDOA_LIMIT_DEG = 160.0
ANGLE_LIMIT_DEG = 90.0

MAX_DISTANCE_CM = 10000.0

_DIST_RE = re.compile(r"Dist:\s*(-?\d+(?:\.\d+)?)")
_PDOA_RE = re.compile(r"PDoA:\s*(-?\d+(?:\.\d+)?)")


def pdoa_to_angle(pdoa_deg):
    """Return the bearing in degrees, or ``None`` when the PDoA is unusable."""
    if not math.isfinite(pdoa_deg) or abs(pdoa_deg) > PDOA_LIMIT_DEG:
        return None
    ratio = pdoa_deg / PDOA_FULL_SCALE_DEG
    angle = math.degrees(math.asin(max(-1.0, min(1.0, ratio))))
    if not math.isfinite(angle) or abs(angle) > ANGLE_LIMIT_DEG:
        return None
    return angle


class PdoaAngleFilter:
    """Median + adaptive-EMA smoothing with jump rejection.

    Raw PDoA is noisy (a few degrees of spread is normal) and occasionally
    flips to a wrapped value. A short median window removes single-frame
    spikes, the EMA keeps the display calm, and a jump larger than what a real
    hand movement can produce is dropped instead of being followed.

    Two things keep the latency low:

    * The EMA gain is error driven. Small errors (noise) use the gentle base
      gain, a large error (the tag really moved) ramps up to ``ALPHA_FAST`` so
      the display catches up within one or two samples instead of drifting
      behind for seconds.
    * A rejected jump is only a *suspicion*. If the same out-of-limit value
      keeps arriving it is obviously not a spike, so the filter re-syncs to it
      instead of freezing until the data happens to wander back.

    Non line of sight measurements are trusted less: tighter jump limit and
    slower tracking, because reflection paths bias the phase difference.
    """

    WINDOW = 2
    MAX_STEP_LOS_DEG = 70.0
    MAX_STEP_NLOS_DEG = 60.0
    ALPHA_LOS = 0.95
    ALPHA_NLOS = 0.85
    ALPHA_FAST = 0.99
    FAST_ERR_DEG = 2.0        # error at which the gain has fully ramped up
    MAX_REJECT_RUN = 2        # sustained jump -> accept it instead of freezing
    MAX_INVALID_RUN = 12

    def __init__(self):
        self._window = deque(maxlen=self.WINDOW)
        self._value = None
        self._invalid_run = 0
        self._reject_run = 0
        self._last_pdoa = None

    @property
    def value(self):
        return self._value

    def reset(self):
        self._window.clear()
        self._value = None
        self._invalid_run = 0
        self._reject_run = 0
        self._last_pdoa = None

    def update(self, pdoa_deg, is_nlos=False):
        """Feed one PDoA sample, return the filtered bearing (or ``None``)."""
        angle = pdoa_to_angle(pdoa_deg)
        if angle is None:
            self._invalid_run += 1
            if self._invalid_run >= self.MAX_INVALID_RUN:
                self.reset()
            return None

        self._invalid_run = 0
        self._last_pdoa = pdoa_deg

        if self._value is not None:
            limit = self.MAX_STEP_NLOS_DEG if is_nlos else self.MAX_STEP_LOS_DEG
            if abs(angle - self._value) > limit:
                self._reject_run += 1
                if self._reject_run < self.MAX_REJECT_RUN:
                    # Looks like a single-frame spike: ignore it.
                    return None
                # The value stays out of limits sample after sample, so it is a
                # real movement, not a spike. Re-sync instead of freezing.
                self._reject_run = 0
                self._window.clear()
                self._window.append(angle)
                self._value = angle
                return self._value

        self._reject_run = 0
        self._window.append(angle)
        values = sorted(self._window)
        midpoint = len(values) // 2
        if len(values) % 2:
            median = values[midpoint]
        else:
            # Even window: average the two middle samples. With WINDOW=2 this is
            # a two-point moving average - unbiased and low-latency, unlike the
            # old upper-middle pick which was a de-facto max() and skewed the
            # bearing towards the larger of the last two samples.
            median = (values[midpoint - 1] + values[midpoint]) / 2.0
        if self._value is None:
            self._value = median
        else:
            alpha = self.ALPHA_NLOS if is_nlos else self.ALPHA_LOS
            error = abs(median - self._value)
            if error >= self.FAST_ERR_DEG:
                alpha = self.ALPHA_FAST
            elif error > 0.0:
                # Ramp the gain with the error: noise stays smoothed, real
                # movement is followed within a sample or two.
                ratio = error / self.FAST_ERR_DEG
                alpha += (self.ALPHA_FAST - alpha) * ratio
            self._value += alpha * (median - self._value)
        return self._value


class UwbAoAFrameParser:
    """Turn the decoded log stream into ``(distance_cm, is_nlos, pdoa)`` items.

    One ranging measurement spans several lines:

        Addr:0x0001   NLos   Dist: 171cm   Azimuth: -60.0deg (FOM:0%) ...
        ...
        Antenna ID Debug: 2   Antenna ID Debug: 3
        AoA: -60   PDoA: -6.859375   PDoA idx (CIR): 832
        AoA: -60   PDoA: -123.453125   PDoA idx (CIR): 833

    The first ``PDoA`` after the ``Dist`` line belongs to RX pair 1, which is
    the horizontal pair (ANT2 + ANT3) and therefore carries the azimuth. Only
    that value is used; the second one is the vertical pair.

    The device ``Azimuth`` field is deliberately ignored - it is the sentinel
    described in the module docstring.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self._distance = None
        self._is_nlos = False
        self._awaiting_pdoa = False

    def feed(self, text):
        frames = []
        for line in text.splitlines():
            if "Addr:" in line and "Dist:" in line:
                match = _DIST_RE.search(line)
                if not match:
                    continue
                try:
                    distance = float(match.group(1))
                except ValueError:
                    continue
                if not (0.0 < distance <= MAX_DISTANCE_CM):
                    self._awaiting_pdoa = False
                    continue
                self._distance = distance
                self._is_nlos = "NLos" in line
                self._awaiting_pdoa = True
                continue

            if self._awaiting_pdoa and "PDoA:" in line:
                match = _PDOA_RE.search(line)
                self._awaiting_pdoa = False
                if not match:
                    continue
                try:
                    pdoa = float(match.group(1))
                except ValueError:
                    continue
                frames.append((self._distance, self._is_nlos, pdoa))
        return frames

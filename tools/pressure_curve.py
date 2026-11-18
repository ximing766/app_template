# -*- coding: utf-8 -*-
"""Resistance → pressure calibration curve.

Converts a channel's resistance reading (the ``R1..R4`` fields of the pressure
sensor frame) into a pressure in kPa, using the calibration measured in
``docs/data.md``::

    K欧 (kΩ)    KPa
    6000       0.06
    5800       0.10
    3600       0.22
    2500       0.42
    2000       0.62
    1450       1.02
    1000       1.62
     800       2.02
     600       2.62
     480       4.022
     400       5.62
     250       8.025
     180       12.02

The sensor resistance unit is kΩ (``R1=5724`` → 5724 kΩ).
``65535`` (0xFFFF) is the open-circuit / no-sensor sentinel → 0.0 kPa.

Mapping strategy
----------------
The FSR characteristic follows a power law  ``P = a · R^b``  in log-log space
(the calibration data is nearly linear when both axes are logarithmic).  The
calibrated data only spans a measurement window, not the sensor's full range.

Inside the calibration window (180–6000 kΩ):
  Piecewise-linear interpolation reproduces every knot exactly.

Outside the calibration window (R < 180 or R > 6000):
  The power-law model ``P = _PL_A · R^_PL_B`` extrapolates continuously,
  following the sensor's physical behaviour rather than clamping at the edge.

Special cases:
  R ≤ 0   → None   (invalid / no reading)
  R ≥ 65535 (open-circuit sentinel) → 0.0 kPa

Run ``python tools/pressure_curve.py`` to print the fit and sanity-check the
mapping.
"""

from __future__ import annotations
import math

# ---------------------------------------------------------------------------
# Calibration knots — strictly decreasing resistance, strictly increasing kPa
# ---------------------------------------------------------------------------
_CAL = (
    (6000.0,  0.06),
    (5800.0,  0.10),
    (3600.0,  0.22),
    (2500.0,  0.42),
    (2000.0,  0.62),
    (1450.0,  1.02),
    (1000.0,  1.62),
    ( 800.0,  2.02),
    ( 600.0,  2.62),
    ( 480.0,  4.022),
    ( 400.0,  5.62),
    ( 250.0,  8.025),
    ( 180.0, 12.02),
)

_R_LOW  = _CAL[-1][0]   # 180  — lowest calibrated resistance
_R_HIGH = _CAL[0][0]    # 6000 — highest calibrated resistance

# ---------------------------------------------------------------------------
# Power-law fit  P = A · R^B  (log-log least squares over all knots).
# Used only for extrapolation outside the calibrated window.
# ---------------------------------------------------------------------------
def _fit_power_law_coeffs() -> "tuple[float, float]":
    """Return (A, B) for  P = A · R^B  fitted in log-log space."""
    n   = len(_CAL)
    xs  = [math.log(r) for r, _ in _CAL]
    ys  = [math.log(p) for _, p in _CAL]
    mx  = sum(xs) / n
    my  = sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    B   = sxy / sxx
    A   = math.exp(my - B * mx)
    return A, B


_PL_A, _PL_B = _fit_power_law_coeffs()   # pre-computed at import time
# → A ≈ 27568, B ≈ -1.438

_OPEN_CIRCUIT = 65535   # 0xFFFF sentinel transmitted when sensor is absent


def res_to_pressure(resistance: "float | None") -> "float | None":
    """Convert a resistance (kΩ) to pressure (kPa).

    - ``None`` / ``resistance <= 0`` → ``None``  (no valid reading)
    - ``resistance >= 65535`` (open-circuit) → ``0.0`` kPa
    - Inside calibration window [180, 6000]: piecewise-linear interpolation
    - Outside the window (R < 180 or R > 6000): power-law extrapolation
    """
    if resistance is None or resistance <= 0:
        return None

    # Open-circuit sentinel
    if resistance >= _OPEN_CIRCUIT:
        return 0.0

    # --- extrapolate above the calibration window (very light / no load) ---
    if resistance > _R_HIGH:
        return _PL_A * (resistance ** _PL_B)

    # --- extrapolate below the calibration window (heavy load) ---
    if resistance < _R_LOW:
        return _PL_A * (resistance ** _PL_B)

    # --- interpolate inside the calibration window ---
    for i in range(1, len(_CAL)):
        r_hi, p_hi = _CAL[i - 1]
        r_lo, p_lo = _CAL[i]
        if r_lo <= resistance <= r_hi:
            t = (resistance - r_lo) / (r_hi - r_lo)
            return p_lo + t * (p_hi - p_lo)

    # Unreachable for valid input in [_R_LOW, _R_HIGH]
    return _PL_A * (resistance ** _PL_B)


if __name__ == "__main__":
    A, B = _PL_A, _PL_B
    print(f"Power-law fit (extrapolation model):  P = {A:.4f} · R^{B:.4f}")
    print(f"Calibration window: {_R_LOW:.0f} – {_R_HIGH:.0f} kΩ  "
          f"({_CAL[-1][1]} – {_CAL[0][1]} kPa)")
    print()

    # Show fit quality inside the window
    print(f"{'R (kΩ)':>10} {'Measured':>10} {'PowerLaw':>10} {'Error':>8}")
    for r, p in _CAL:
        fit = A * r ** B
        print(f"{r:>10.0f} {p:>10.3f} {fit:>10.3f} {p - fit:>+8.3f}")
    print()

    # Sanity checks including out-of-range extrapolation
    print("res_to_pressure sanity checks:")
    test_rs = [0, 10, 34, 50, 100, 180, 300, 500, 1000, 3000, 5724,
               6000, 7000, 10000, 20000, 60000, 65535, 70000, None]
    for r in test_rs:
        v = res_to_pressure(r)
        tag = ""
        if r is not None and r > 0:
            if r >= 65535:
                tag = "  (open-circuit)"
            elif r > _R_HIGH:
                tag = "  (extrapolated, low-load)"
            elif r < _R_LOW:
                tag = "  (extrapolated, high-load)"
            else:
                tag = "  (interpolated)"
        print(f"  res_to_pressure({str(r):>6}) = "
              f"{(f'{v:.4f}' if v is not None else 'None'):>10} kPa{tag}")

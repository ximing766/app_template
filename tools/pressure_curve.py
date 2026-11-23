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

Mapping model
-------------
The FSR characteristic follows a single power law over its whole range::

    P = A · R^B

The coefficients are fitted once at import time by least squares in log-log
space (``ln P = ln A + B · ln R``) over every calibration knot.  The same
expression is used everywhere — inside and outside the calibrated window — so
the mapping is continuous, with no segment boundaries or junction steps.

Special cases::

    R ≤ 0      → None   (invalid / no reading)
    R ≥ 65535  → 0.0    (open-circuit sentinel, overrides the model)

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

# Calibrated span — informational only; the model is not segmented by it.
_R_LOW  = _CAL[-1][0]   # 180  — lowest calibrated resistance
_R_HIGH = _CAL[0][0]    # 6000 — highest calibrated resistance


# ---------------------------------------------------------------------------
# Power-law fit  P = A · R^B  (log-log least squares over all knots).
# ---------------------------------------------------------------------------
def _fit_power_law_coeffs() -> "tuple[float, float]":
    """Return (A, B) for  P = A · R^B  fitted in log-log space."""
    knots = [(r, p) for r, p in _CAL if r > 0 and p > 0]
    xs = [math.log(r) for r, _ in knots]
    ys = [math.log(p) for _, p in knots]
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sxy / sxx
    a = math.exp(my - b * mx)
    return a, b


_PL_A, _PL_B = _fit_power_law_coeffs()   # pre-computed at import time
# → A ≈ 27568, B ≈ -1.438

_OPEN_CIRCUIT = 65535   # 0xFFFF sentinel transmitted when sensor is absent


def res_to_pressure(resistance: "float | None") -> "float | None":
    """Convert a resistance (kΩ) to pressure (kPa) via ``P = A · R^B``.

    - ``None`` / ``resistance <= 0`` → ``None``  (no valid reading)
    - ``resistance >= 65535`` (open-circuit) → ``0.0`` kPa
    - otherwise → ``_PL_A · resistance ** _PL_B``
    """
    if resistance is None or resistance <= 0:
        return None

    # Open-circuit sentinel
    if resistance >= _OPEN_CIRCUIT:
        return 0.0

    return _PL_A * (resistance ** _PL_B)


if __name__ == "__main__":
    A, B = _PL_A, _PL_B
    print(f"Power-law fit:  P = {A:.4f} · R^{B:.4f}")
    print(f"Calibrated span: {_R_LOW:.0f} – {_R_HIGH:.0f} kΩ  "
          f"({_CAL[-1][1]} – {_CAL[0][1]} kPa)")
    print()

    # Fit quality at the calibration knots
    print(f"{'R (kΩ)':>10} {'Measured':>10} {'Model':>10} {'Error':>8} {'Err %':>8}")
    for r, p in _CAL:
        fit = A * r ** B
        print(f"{r:>10.0f} {p:>10.3f} {fit:>10.3f} {fit - p:>+8.3f} "
              f"{(fit - p) / p * 100:>+7.2f}%")
    print()

    # Sanity checks across and beyond the calibrated range
    print("res_to_pressure sanity checks:")
    test_rs = [0, 10, 34, 50, 100, 180, 300, 500, 1000, 3000, 5724,
               6000, 7000, 10000, 20000, 60000, 65535, 70000, None]
    for r in test_rs:
        v = res_to_pressure(r)
        tag = ""
        if r is not None and r > 0:
            tag = "  (open-circuit)" if r >= 65535 else "  (power law)"
        print(f"  res_to_pressure({str(r):>6}) = "
              f"{(f'{v:.4f}' if v is not None else 'None'):>10} kPa{tag}")

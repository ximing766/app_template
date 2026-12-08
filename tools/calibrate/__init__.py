# -*- coding: utf-8 -*-
"""tools.calibrate — pressure calibration utilities.

Exports
-------
res_to_pressure : Convert a resistance reading (kΩ) to pressure (kPa)
                  using the rational model P=(a+b·R)/(1+c·R+d·R²).
                  Returns None when no calibration has been applied yet
                  (i.e. the caller should inform the user to calibrate first).
CalibrateWindow : interactive calibration dialog
CalVerifyWindow : calibration verify dialog
fitting         : curve-fitting helpers (rational_fit / rational_eval / …)
"""
from __future__ import annotations

_OPEN_CIRCUIT = 65535   # 0xFFFF — no-sensor sentinel


def res_to_pressure(
    resistance: "float | None",
    rat_params: "tuple[float, float, float, float] | None" = None,
) -> "float | None":
    """Convert a resistance (kΩ) to pressure (kPa) via the rational model.

    Parameters
    ----------
    resistance  : sensor resistance in kΩ; None or ≤0 → None (no reading)
    rat_params  : (a, b, c, d) for P=(a+b·R)/(1+c·R+d·R²); None → None
                  (not yet calibrated — caller should prompt the user)

    Special cases
    -------------
    resistance >= 65535 (open-circuit sentinel) → 0.0 kPa
    rat_params is None                          → None (uncalibrated)
    result ≤ 0                                  → None (physically invalid)
    """
    if resistance is None or resistance <= 0:
        return None
    if resistance >= _OPEN_CIRCUIT:
        return 0.0
    if rat_params is None:
        return None
    try:
        a, b, c, d = rat_params
        val = (a + b * resistance) / (1.0 + c * resistance + d * resistance ** 2)
        return float(val) if val > 0 else None
    except Exception:
        return None


__all__ = ["res_to_pressure"]

"""
Curve fitting helpers for pressure calibration.

Models
------
Power-law  : P = A · R^B            (log-log linear regression)
Rational   : P = (a + b·R) / (1 + c·R + d·R²)   (scipy curve_fit)
"""
import numpy as np


def power_law_fit(xs, ys):
    """Return (A, B) for y = A·x^B, or None when fewer than two valid samples."""
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    mask = (xs > 0) & (ys > 0) & np.isfinite(xs) & np.isfinite(ys)
    if mask.sum() < 2:
        return None
    B, ln_a = np.polyfit(np.log(xs[mask]), np.log(ys[mask]), 1)
    return float(np.exp(ln_a)), float(B)


def power_law_eval(x_eval, amp, expo):
    """Evaluate A·x^B, leaving non-positive x as NaN so it is never plotted."""
    x_eval = np.asarray(x_eval, float)
    with np.errstate(divide='ignore', invalid='ignore'):
        y = amp * x_eval**expo
    y[x_eval <= 0] = np.nan
    return y


def r_squared(ys, y_pred):
    """Coefficient of determination. 1.0 for a perfect fit."""
    ys = np.asarray(ys, float)
    y_pred = np.asarray(y_pred, float)
    ss_res = float(np.sum((ys - y_pred) ** 2))
    ss_tot = float(np.sum((ys - np.mean(ys)) ** 2))
    if ss_tot <= 0:
        return 1.0 if ss_res <= 0 else 0.0
    return 1.0 - ss_res / ss_tot


# ── Rational model ────────────────────────────────────────────────────────────

def _rational_fn(R, a, b, c, d):
    """P = (a + b·R) / (1 + c·R + d·R²)"""
    return (a + b * R) / (1.0 + c * R + d * R ** 2)


def rational_fit(xs, ys):
    """Return (a, b, c, d) for the rational model, or None on failure.

    Requires at least 4 valid (positive) samples and scipy.
    """
    try:
        from scipy.optimize import curve_fit
    except ImportError:
        return None
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    mask = (xs > 0) & (ys > 0) & np.isfinite(xs) & np.isfinite(ys)
    if mask.sum() < 4:
        return None
    try:
        popt, _ = curve_fit(
            _rational_fn, xs[mask], ys[mask],
            p0=[1e6, -5e4, 0.1, 0.001],
            maxfev=20000,
        )
        return tuple(float(v) for v in popt)   # (a, b, c, d)
    except RuntimeError:
        return None


def rational_eval(x_eval, a, b, c, d):
    """Evaluate (a + b·R) / (1 + c·R + d·R²), NaN for non-positive x."""
    x_eval = np.asarray(x_eval, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        y = _rational_fn(x_eval, a, b, c, d)
    y[x_eval <= 0] = np.nan
    return y

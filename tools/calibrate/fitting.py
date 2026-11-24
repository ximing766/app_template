"""
Power-law (y = A·x^B) fitting on log-log least squares.

Only strictly positive x and y samples take part in the regression, because the
model is linearised as ln y = ln A + B ln x.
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

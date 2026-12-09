"""
Curve fitting helpers for pressure calibration.

Model
-----
Rational : P = (a + b·R) / (1 + c·R + d·R²)   (scipy curve_fit)

Power-law and other comparison models live in
``tools/calibrate/plot_model_comparison.py`` and are not part of the
production calibration path.
"""
import numpy as np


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


def rational_eval(x_eval, a, b, c, d):
    """Evaluate (a + b·R) / (1 + c·R + d·R²), NaN for non-positive x."""
    x_eval = np.asarray(x_eval, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        y = _rational_fn(x_eval, a, b, c, d)
    y[x_eval <= 0] = np.nan
    return y


# ── parameter bounds ──────────────────────────────────────────────────────────

def _auto_bounds(xs, ys):
    """Return (lower, upper) tuples for (a, b, c, d) derived from the data.

    Physical structure of  P = (a + b·R) / (1 + c·R + d·R²) :

    - c < 0  places the denominator minimum (the near-pole) at  R* = -c/(2d),
      so the steep low-resistance rise lives just below the calibration span.
    - d > 0  makes the denominator open upward, giving a bounded minimum.
    - The denominator stays O(1) across the span, so  |c|·R ≲ 1  and  d·R² ≲ 1
      at the upper end give the natural parameter scales.
    """
    R_max = float(np.max(xs))
    P_max = float(np.max(np.abs(ys)))

    c_scale = 1.0 / R_max          # |c|·R_max ~ 1
    d_scale = 1.0 / (R_max * R_max)  # d·R_max² ~ 1

    a_hi = max(10.0, P_max * R_max * R_max)   # numerator ~ P·(d·R²)
    b_hi = max(10.0, P_max * R_max)           # numerator ~ P·(c·R)

    lower = (-a_hi, -b_hi, -10.0 * c_scale, 1e-8)
    upper = ( a_hi,  b_hi,       -1e-8,     10.0 * d_scale)
    return lower, upper


# ── physical-validity filter ──────────────────────────────────────────────────

def _is_physically_valid(a, b, c, d, R_min, R_max):
    """Reject solutions that are mathematically fitted but physically wrong.

    Over the calibration span the model must be:
      - free of poles            (denominator > 0 everywhere)
      - strictly positive        (P > 0)
      - strictly decreasing      (FSR: lower resistance → higher pressure)
    """
    R = np.linspace(R_min, R_max, 200)
    with np.errstate(divide="ignore", invalid="ignore"):
        D = 1.0 + c * R + d * R * R
        P = (a + b * R) / D
    if np.any(~np.isfinite(D)) or np.any(D <= 0.0):
        return False
    if np.any(~np.isfinite(P)) or np.any(P <= 0.0):
        return False
    if np.any(np.diff(P) >= 0.0):
        return False
    return True


# ── single-shot fit ───────────────────────────────────────────────────────────

def _rational_fit_single(xs, ys):
    """One curve_fit run from the fixed default start (backward compatible)."""
    try:
        from scipy.optimize import curve_fit
    except ImportError:
        return None
    try:
        popt, _ = curve_fit(
            _rational_fn, xs, ys,
            p0=[1e6, -5e4, 0.1, 0.001],
            maxfev=20000,
        )
        return tuple(float(v) for v in popt)
    except RuntimeError:
        return None


def rational_fit(xs, ys):
    """Return (a, b, c, d) for the rational model, or None on failure.

    Single-shot legacy entry point; use :func:`rational_fit_multistart` for the
    global-search behaviour.
    """
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    mask = (xs > 0) & (ys > 0) & np.isfinite(xs) & np.isfinite(ys)
    if mask.sum() < 4:
        return None
    return _rational_fit_single(xs[mask], ys[mask])


# ── multistart fit (LHS) ──────────────────────────────────────────────────────

def rational_fit_multistart(xs, ys, n_trials=20, seed=0):
    """Global-ish rational fit via Latin-Hypercube multi-start.

    Generates ``n_trials`` uniformly-stratified starting points in the
    data-derived bounds, runs one bounded least-squares fit per start, filters
    out physically invalid solutions, and returns the lowest-RMSE valid fit.

    Falls back to the single-shot fit when LHS / a valid solution is unavailable.
    """
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    mask = (xs > 0) & (ys > 0) & np.isfinite(xs) & np.isfinite(ys)
    xs, ys = xs[mask], ys[mask]
    if len(xs) < 4:
        return None

    try:
        from scipy.optimize import curve_fit
        from scipy.stats import qmc
        has_qmc = True
    except ImportError:
        return _rational_fit_single(xs, ys)

    lower, upper = _auto_bounds(xs, ys)
    lb = np.array(lower, float)
    ub = np.array(upper, float)

    # Latin-Hypercube: each parameter axis is split into n_trials strata,
    # one sample per stratum → far better coverage than pure random.
    try:
        sampler = qmc.LatinHypercube(d=4, seed=seed)
        p0_batch = qmc.scale(sampler.random(n=n_trials), lb, ub)
    except Exception:
        rng = np.random.default_rng(seed)
        p0_batch = rng.uniform(lb, ub, size=(n_trials, 4))

    R_min, R_max = float(xs.min()), float(xs.max())
    best = None
    best_rmse = float("inf")

    for p0 in p0_batch:
        try:
            popt, _ = curve_fit(
                _rational_fn, xs, ys,
                p0=p0,
                bounds=(lb, ub),
                method="trf",
                maxfev=20000,
            )
        except (RuntimeError, ValueError):
            continue
        a, b, c, d = (float(v) for v in popt)
        if not _is_physically_valid(a, b, c, d, R_min, R_max):
            continue
        pred = _rational_fn(xs, a, b, c, d)
        rmse = float(np.sqrt(np.mean((ys - pred) ** 2)))
        if rmse < best_rmse:
            best_rmse = rmse
            best = (a, b, c, d)

    if best is None:
        return _rational_fit_single(xs, ys)
    return best

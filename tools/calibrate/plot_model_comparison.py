# -*- coding: utf-8 -*-
"""
Pressure calibration model comparison.

Layout: 1×2 figure
  (a) All-model fit curves against calibration knots
      Models: power-law, rational, exponential, Steinhart-Hart
      Calibration span highlighted as the valid prediction interval
  (b) Best model (rational) residual error chart

Usage
-----
Stand-alone (plots ``output/calibration_report.xlsx``)::

    python tools/calibrate/plot_model_comparison.py [report.xlsx]

Programmatic (called after the Excel report is written)::

    from tools.calibrate.plot_model_comparison import run_comparison_from_xlsx
    run_comparison_from_xlsx("output/calibration_report.xlsx")

The output PNG is written to ``output/model_comparison.png`` by default.
"""
from __future__ import annotations
import os
import sys
import numpy as np

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_comparison(
    r_pts: "list[float]",
    p_pts: "list[float]",
    rat_params: "tuple[float, float, float, float]",
    output_path: str = "",
) -> str:
    """Fit all models, draw the 1×2 figure, save PNG, return saved path."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    rs = np.asarray(r_pts, float)
    ps = np.asarray(p_pts, float)

    def r2_of(pred):
        ss_res = float(np.sum((ps - pred) ** 2))
        ss_tot = float(np.sum((ps - ps.mean()) ** 2))
        return 1.0 - ss_res / ss_tot if ss_tot > 0 else (1.0 if ss_res == 0 else 0.0)

    # ── 1. power-law  P = A·R^B ──────────────────────────────────────────────
    B_pw, lnA_pw = np.polyfit(np.log(rs), np.log(ps), 1)
    A_pw = np.exp(lnA_pw)
    pw_pred = A_pw * rs ** B_pw
    r2_pw = r2_of(pw_pred)

    # ── 2. rational  P=(a+b·R)/(1+c·R+d·R²) — pre-fitted ────────────────────
    ra, rb, rc, rd = rat_params

    def _rational(R, a, b, c, d):
        return (a + b * R) / (1.0 + c * R + d * R ** 2)

    rat_pred = _rational(rs, ra, rb, rc, rd)
    r2_rat = r2_of(rat_pred)

    # ── 3. modified power-law  P = A / (R - R₀)^B  (hyperbolic power-law) ─────
    # R₀ is the extrapolated zero-pressure open-circuit resistance.
    # Physically meaningful: R→R₀ from above → P→∞ (sensor fully loaded).
    # 3 parameters; much safer to extrapolate than the rational model.
    _mpl_ok = False
    _mA, _mB, _mR0 = 0.0, 0.0, 0.0
    r2_mpl = float("nan")
    mpl_pred = ps * np.nan
    try:
        from scipy.optimize import curve_fit as _cf
        from scipy.stats import qmc as _qmc

        def _mpl(R, A, B, R0):
            with np.errstate(invalid="ignore", divide="ignore"):
                dR = R - R0
                return np.where(dR > 0, A / dR ** B, np.nan)

        R_lo_data = float(rs.min())
        P_max     = float(ps.max())

        # R0 must be < R_lo_data; B > 0; A > 0
        lb_m = np.array([1e-3,  0.1,  -R_lo_data * 2.0])
        ub_m = np.array([P_max * R_lo_data ** 3, 5.0, R_lo_data * 0.95])

        n_trials = 30
        try:
            sampler = _qmc.LatinHypercube(d=3, seed=0)
            p0_batch = _qmc.scale(sampler.random(n=n_trials), lb_m, ub_m)
        except Exception:
            rng = np.random.default_rng(0)
            p0_batch = rng.uniform(lb_m, ub_m, (n_trials, 3))

        best_m, best_r2_m = None, -np.inf
        for p0_m in p0_batch:
            try:
                popt_m, _ = _cf(
                    _mpl, rs, ps, p0=p0_m,
                    bounds=(lb_m, ub_m),
                    maxfev=20000,
                    method="trf",
                )
                pred_m = _mpl(rs, *popt_m)
                if not np.all(np.isfinite(pred_m)):
                    continue
                r2_m = r2_of(pred_m)
                if r2_m > best_r2_m:
                    best_r2_m, best_m = r2_m, popt_m
            except Exception:
                continue

        if best_m is not None:
            _mA, _mB, _mR0 = (float(v) for v in best_m)
            mpl_pred = _mpl(rs, _mA, _mB, _mR0)
            r2_mpl = best_r2_m
            _mpl_ok = True
    except Exception:
        pass

    # ── 4. Steinhart-Hart  1/P = C0 + C1·ln(R) + C3·(ln R)³ ─────────────────
    # Build the design matrix and solve in least-squares sense
    lnR = np.log(rs)
    X_sh = np.column_stack([np.ones_like(lnR), lnR, lnR ** 3])
    inv_ps = 1.0 / ps
    coeffs_sh, _, _, _ = np.linalg.lstsq(X_sh, inv_ps, rcond=None)
    C0, C1, C3 = coeffs_sh
    sh_pred_inv = C0 + C1 * lnR + C3 * lnR ** 3
    with np.errstate(divide="ignore", invalid="ignore"):
        sh_pred = np.where(sh_pred_inv > 0, 1.0 / sh_pred_inv, np.nan)
    r2_sh = r2_of(sh_pred)

    print("R2: power=%.4f  rational=%.4f  mod-power=%.4f  Steinhart-Hart=%.4f"
          % (r2_pw, r2_rat, r2_mpl, r2_sh))
    print("rational a=%.4f b=%.4f c=%.6f d=%.8f" % (ra, rb, rc, rd))
    if _mpl_ok:
        print("mod-power A=%.4g B=%.4g R0=%.4g" % (_mA, _mB, _mR0))
    print("Steinhart-Hart C0=%.6g C1=%.6g C3=%.6g" % (C0, C1, C3))

    # ── curve grids ───────────────────────────────────────────────────────────
    # All models share the same fixed window [10, 30] kΩ.
    # rational is clipped to its calibration span to prevent pole blowup;
    # the others are drawn across the full window so divergence is visible.
    r_lo, r_hi = float(rs.min()), float(rs.max())
    p_lo, p_hi = 0.0, float(ps.max()) * 1.15

    R_PLOT_LO, R_PLOT_HI = 10.0, 30.0
    Rg = np.linspace(R_PLOT_LO, R_PLOT_HI, 800)

    def _clip(y):
        y = np.asarray(y, float)
        with np.errstate(invalid="ignore"):
            return np.where(np.isfinite(y) & (y >= p_lo) & (y <= p_hi), y, np.nan)

    lnRg = np.log(np.maximum(Rg, 1e-9))

    pw_curve  = _clip(A_pw * Rg ** B_pw)
    rat_curve = _clip(_rational(Rg, ra, rb, rc, rd))  # same grid, clipped by value window

    if _mpl_ok:
        with np.errstate(invalid="ignore", divide="ignore"):
            dR = Rg - _mR0
            mpl_curve = _clip(np.where(dR > 0, _mA / dR ** _mB, np.nan))
    else:
        mpl_curve = np.full_like(Rg, np.nan)

    sh_inv = C0 + C1 * lnRg + C3 * lnRg ** 3
    with np.errstate(divide="ignore", invalid="ignore"):
        sh_curve = _clip(np.where(sh_inv > 0, 1.0 / sh_inv, np.nan))

    # ═════════════════════════════════════════════════════════════════════════
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(14, 6))
    plt.subplots_adjust(left=0.07, right=0.97, top=0.90, bottom=0.11, wspace=0.28)

    # ── (a) model fit curves ──────────────────────────────────────────────────
    axL.scatter(rs, ps, s=90, c="#D32F2F", zorder=5, edgecolors="white",
                linewidths=1.4, label="cal points (%d)" % len(rs))
    axL.plot(Rg, pw_curve,  "-",  lw=2.0, color="#1565C0",
             label="power-law        R²=%.4f" % r2_pw)
    axL.plot(Rg, rat_curve, "-",  lw=2.5, color="#6A1B9A",
             label="rational (best)  R²=%.4f" % r2_rat)
    axL.plot(Rg, mpl_curve, "--", lw=1.8, color="#2E7D32",
             label=(("mod-power-law    R²=%.4f" % r2_mpl) if _mpl_ok else "mod-power (failed)"))
    axL.plot(Rg, sh_curve,  "-.", lw=1.8, color="#E65100",
             label="Steinhart-Hart   R²=%.4f" % r2_sh)

    # Calibration boundary markers (thin vertical lines only, no labels)
    for xv in (r_lo, r_hi):
        axL.axvline(xv, color="#78909C", lw=0.9, ls=":", zorder=4)

    axL.set_xlabel("R_sensor (KΩ)", fontsize=11)
    axL.set_ylabel("P (kPa)", fontsize=11)
    axL.set_title("(a) Model fit comparison", fontsize=12, fontweight="bold")
    axL.grid(True, alpha=0.3)
    axL.legend(fontsize=8.5, loc="upper right")
    axL.set_xlim(R_PLOT_LO, R_PLOT_HI)
    axL.set_ylim(p_lo, p_hi)

    # ── (b) rational residual error ───────────────────────────────────────────
    order = np.argsort(ps)
    resid_rat = (ps - rat_pred) / ps * 100

    axR.axhline(0, color="#555", lw=1)
    axR.axhspan(-5, 5, color="#E1BEE7", alpha=0.55, zorder=0, label="±5%")
    axR.plot(ps[order], resid_rat[order], "-o", color="#6A1B9A", lw=1.8,
             ms=9, mfc="#D32F2F", mec="white", mew=1.3)
    for p_v, e in zip(ps[order], resid_rat[order]):
        axR.annotate("%+.1f%%" % e, (p_v, e),
                     textcoords="offset points", xytext=(0, 10),
                     ha="center", fontsize=9)
    axR.set_xlabel("P (kPa)", fontsize=11)
    axR.set_ylabel("Residual (%)", fontsize=11)
    axR.set_title("(b) Rational residual  R²=%.4f" % r2_rat,
                  fontsize=12, fontweight="bold")
    axR.grid(True, alpha=0.3)
    axR.legend(fontsize=10)

    fig.suptitle("Pressure calibration — model comparison  [rational best]",
                 fontsize=13, fontweight="bold")

    if not output_path:
        repo_root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        output_path = os.path.join(repo_root, "output", "model_comparison.png")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print("saved %s" % output_path)
    return output_path


# ---------------------------------------------------------------------------
# Excel report reader
# ---------------------------------------------------------------------------

_DATA_HEADER_ROW = 6
_PARAM_ROW        = 4


def load_report(xlsx_path: str) -> "tuple[list[float], list[float], tuple]":
    """Read a calibration report and return (r_pts, p_pts, (a, b, c, d))."""
    import openpyxl

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    ws = wb.active

    def _num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    params = tuple(_num(ws.cell(row=_PARAM_ROW, column=c).value)
                   for c in range(1, 5))
    rat_params = params if all(p is not None for p in params) else None

    r_pts, p_pts = [], []
    for row in range(_DATA_HEADER_ROW + 1, ws.max_row + 1):
        r_v = _num(ws.cell(row=row, column=2).value)
        p_v = _num(ws.cell(row=row, column=3).value)
        if r_v is None or p_v is None:
            continue
        r_pts.append(r_v)
        p_pts.append(p_v)

    if not r_pts:
        raise ValueError("No calibration points found in %s" % xlsx_path)

    if rat_params is None:
        try:
            from tools.calibrate.fitting import rational_fit
        except ImportError:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from fitting import rational_fit
        rat_params = rational_fit(np.asarray(r_pts, float),
                                  np.asarray(p_pts, float))

    return r_pts, p_pts, rat_params


def run_comparison_from_xlsx(xlsx_path: str, output_path: str = "") -> str:
    """Draw the comparison figure from an Excel calibration report."""
    r_pts, p_pts, rat_params = load_report(xlsx_path)
    print("[plot] %d calibration points from %s" % (len(r_pts), os.path.basename(xlsx_path)))
    return run_comparison(r_pts, p_pts, rat_params, output_path)


def _default_report_path() -> str:
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    return os.path.join(repo_root, "output", "calibration_report.xlsx")


# ---------------------------------------------------------------------------
# Stand-alone entry-point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    report = sys.argv[1] if len(sys.argv) > 1 else _default_report_path()
    run_comparison_from_xlsx(report)

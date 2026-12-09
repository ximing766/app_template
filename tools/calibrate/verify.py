# -*- coding: utf-8 -*-
"""LOO (Leave-One-Out) cross-validation for the rational calibration model.

Core logic lives here; no Qt dependency.

Usage
-----
Stand-alone (reads ``output/calibration_report.xlsx``)::

    python tools/calibrate/verify.py [report.xlsx]

Programmatic (called after model comparison figure)::

    from tools.calibrate.verify import run_loo_from_xlsx
    run_loo_from_xlsx("output/calibration_report.xlsx")

Output: ``output/loo_validation.png``
"""
from __future__ import annotations
import os
import sys
import numpy as np


# ---------------------------------------------------------------------------
# Rational model helpers
# ---------------------------------------------------------------------------

def _rat(R: "np.ndarray", a: float, b: float, c: float, d: float) -> "np.ndarray":
    return (a + b * R) / (1.0 + c * R + d * R ** 2)


def _fit_rational(
    r_pts: "np.ndarray", p_pts: "np.ndarray"
) -> "tuple[float, float, float, float] | None":
    """Fit P=(a+b·R)/(1+c·R+d·R²) with scipy; return (a,b,c,d) or None."""
    try:
        from scipy.optimize import curve_fit
    except ImportError:
        return None
    mask = (r_pts > 0) & (p_pts > 0) & np.isfinite(r_pts) & np.isfinite(p_pts)
    if mask.sum() < 4:
        return None
    try:
        popt, _ = curve_fit(
            lambda R, a, b, c, d: _rat(R, a, b, c, d),
            r_pts[mask], p_pts[mask],
            p0=[1e6, -5e4, 0.1, 0.001],
            maxfev=40000,
        )
        return tuple(float(v) for v in popt)
    except RuntimeError:
        return None


# ---------------------------------------------------------------------------
# LOO cross-validation
# ---------------------------------------------------------------------------

def loo_cross_validate(
    r_pts: "list[float]",
    p_pts: "list[float]",
    rat_params_full: "tuple[float, float, float, float]",
) -> dict:
    """Leave-one-out cross-validation.

    Returns a dict with per-point results and summary statistics.
    Keys
    ----
    r_pts, p_pts          : inputs (arrays)
    p_pred_full           : model predictions from the full fit
    p_pred_loo            : LOO predictions (each from an n-1 fit)
    err_full_pct          : residual error % using the full model
    err_loo_pct           : residual error % using LOO
    r2_full               : R² of the full model
    r2_loo                : pseudo-R² computed from LOO predictions
    rmse_full, rmse_loo   : RMSE kPa
    max_err_full, max_err_loo : max |error %|
    loo_refits_failed     : indices where LOO re-fit failed (fell back to full)
    """
    rs = np.asarray(r_pts, float)
    ps = np.asarray(p_pts, float)
    n = len(rs)

    a, b, c, d = rat_params_full
    p_full = _rat(rs, a, b, c, d)
    res_full = ps - p_full
    ss_tot = float(np.sum((ps - ps.mean()) ** 2))
    r2_full = 1.0 - float(np.sum(res_full ** 2)) / ss_tot if ss_tot > 0 else 1.0
    err_full = np.where(ps != 0, res_full / ps * 100, 0.0)

    p_loo = np.empty(n)
    failed_indices: list[int] = []
    for i in range(n):
        mask = np.ones(n, bool)
        mask[i] = False
        params_i = _fit_rational(rs[mask], ps[mask])
        if params_i is None:
            # fall back to full model — flag it
            p_loo[i] = p_full[i]
            failed_indices.append(i)
        else:
            ai, bi, ci, di = params_i
            p_loo[i] = float(_rat(np.array([rs[i]]), ai, bi, ci, di)[0])

    res_loo = ps - p_loo
    r2_loo = 1.0 - float(np.sum(res_loo ** 2)) / ss_tot if ss_tot > 0 else 1.0
    err_loo = np.where(ps != 0, res_loo / ps * 100, 0.0)

    return {
        "r_pts":            rs,
        "p_pts":            ps,
        "p_pred_full":      p_full,
        "p_pred_loo":       p_loo,
        "err_full_pct":     err_full,
        "err_loo_pct":      err_loo,
        "r2_full":          r2_full,
        "r2_loo":           r2_loo,
        "rmse_full":        float(np.sqrt(np.mean(res_full ** 2))),
        "rmse_loo":         float(np.sqrt(np.mean(res_loo ** 2))),
        "max_err_full":     float(np.max(np.abs(err_full))),
        "max_err_loo":      float(np.max(np.abs(err_loo))),
        "loo_refits_failed": failed_indices,
    }


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------

def plot_loo(
    result: dict,
    output_path: str = "",
) -> str:
    """Draw the LOO validation figure and save as PNG.

    Layout (1×2):
      (a) Measured vs. predicted — full model and LOO side by side
      (b) Per-point error %, full model (blue) vs. LOO (orange)
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    ps          = result["p_pts"]
    p_full      = result["p_pred_full"]
    p_loo       = result["p_pred_loo"]
    err_full    = result["err_full_pct"]
    err_loo     = result["err_loo_pct"]
    r2_full     = result["r2_full"]
    r2_loo      = result["r2_loo"]
    rmse_full   = result["rmse_full"]
    rmse_loo    = result["rmse_loo"]
    n           = len(ps)
    order       = np.argsort(ps)
    xs          = np.arange(1, n + 1)

    fig, (axL, axR) = plt.subplots(1, 2, figsize=(14, 6))
    plt.subplots_adjust(left=0.07, right=0.97, top=0.88, bottom=0.11, wspace=0.28)

    # ── (a) measured vs predicted ─────────────────────────────────────────────
    p_diag = np.linspace(ps.min() * 0.9, ps.max() * 1.08, 300)
    axL.plot(p_diag, p_diag, ":", lw=1.4, color="#888", label="ideal (y=x)")
    axL.scatter(ps, p_full, s=70, marker="o", color="#1565C0", zorder=5,
                edgecolors="white", linewidths=1.2,
                label="full model  R²=%.4f  RMSE=%.1f" % (r2_full, rmse_full))
    axL.scatter(ps, p_loo,  s=70, marker="^", color="#E65100", zorder=5,
                edgecolors="white", linewidths=1.2,
                label="LOO        R²=%.4f  RMSE=%.1f" % (r2_loo,  rmse_loo))

    # connect corresponding points with thin grey lines for easy comparison
    for pv, pf, pl in zip(ps, p_full, p_loo):
        axL.plot([pv, pv], [pf, pl], color="#aaa", lw=0.8, zorder=1)

    # label points with their index (sorted by P)
    for i, (pv, pl) in enumerate(zip(ps[order], p_loo[order]), 1):
        axL.annotate(str(i), (pv, pl),
                     textcoords="offset points", xytext=(5, 3),
                     fontsize=8, color="#E65100")

    axL.set_xlabel("P measured (kPa)", fontsize=11)
    axL.set_ylabel("P predicted (kPa)", fontsize=11)
    axL.set_title("(a) Measured vs Predicted", fontsize=12, fontweight="bold")
    axL.grid(True, alpha=0.3)
    axL.legend(fontsize=9)

    # ── (b) per-point error % ────────────────────────────────────────────────
    axR.axhline(0, color="#555", lw=1)
    axR.axhspan(-5,  5, color="#C8E6C9", alpha=0.40, zorder=0, label="±5%")
    axR.axhspan(-15, 15, color="#FFF9C4", alpha=0.35, zorder=0, label="±15%")

    axR.plot(xs, err_full[order], "-o", color="#1565C0", lw=1.6,
             ms=8, mfc="#D32F2F", mec="white", mew=1.2, label="full model")
    axR.plot(xs, err_loo[order],  "-^", color="#E65100", lw=1.6,
             ms=8, mfc="#FF8F00", mec="white", mew=1.2, label="LOO")

    for xi, ef, el, pv in zip(xs, err_full[order], err_loo[order], ps[order]):
        offset = 10 if abs(el) >= abs(ef) else -14
        axR.annotate("%+.1f%%" % el, (xi, el),
                     textcoords="offset points", xytext=(0, offset),
                     ha="center", fontsize=8, color="#E65100")

    axR.set_xticks(xs)
    axR.set_xticklabels(["%.0f" % p for p in ps[order]], fontsize=8, rotation=30)
    axR.set_xlabel("P measured (kPa, sorted)", fontsize=11)
    axR.set_ylabel("Error (%)", fontsize=11)
    axR.set_title("(b) Per-point error — full vs LOO", fontsize=12, fontweight="bold")
    axR.grid(True, alpha=0.3)
    axR.legend(fontsize=9.5)

    # Overall summary in the suptitle
    gap = abs(r2_full - r2_loo)
    verdict = "low overfit risk" if gap < 0.01 else ("moderate" if gap < 0.05 else "HIGH overfit risk")
    fig.suptitle(
        f"LOO cross-validation   full R²={r2_full:.4f}  LOO R²={r2_loo:.4f}"
        f"   gap={gap:.4f}  → {verdict}",
        fontsize=12, fontweight="bold",
    )

    if not output_path:
        repo_root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        output_path = os.path.join(repo_root, "output", "loo_validation.png")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"[verify] LOO figure saved: {output_path}")
    return output_path


# ---------------------------------------------------------------------------
# Excel report reader (re-uses logic from plot_model_comparison)
# ---------------------------------------------------------------------------

def _load_report(xlsx_path: str):
    """Return (r_pts, p_pts, rat_params) from a calibration report."""
    try:
        from tools.calibrate.plot_model_comparison import load_report
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from plot_model_comparison import load_report
    return load_report(xlsx_path)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_loo_from_xlsx(xlsx_path: str, output_path: str = "") -> str:
    """Full pipeline: read report → LOO → save figure. Returns saved path."""
    r_pts, p_pts, rat_params = _load_report(xlsx_path)
    if rat_params is None:
        raise ValueError("Could not obtain rational parameters from %s" % xlsx_path)
    print("[verify] %d calibration points, running LOO..." % len(r_pts))
    result = loo_cross_validate(r_pts, p_pts, rat_params)
    _print_summary(result)
    return plot_loo(result, output_path)


def _print_summary(result: dict):
    print("  full model  R²=%.4f  RMSE=%.2f kPa  max|err|=%.2f%%" % (
        result["r2_full"], result["rmse_full"], result["max_err_full"]))
    print("  LOO         R²=%.4f  RMSE=%.2f kPa  max|err|=%.2f%%" % (
        result["r2_loo"],  result["rmse_loo"],  result["max_err_loo"]))
    if result["loo_refits_failed"]:
        print("  WARNING: LOO re-fit failed for indices:", result["loo_refits_failed"],
              "(fell back to full model)")


# ---------------------------------------------------------------------------
# Stand-alone entry-point
# ---------------------------------------------------------------------------

def _default_report_path() -> str:
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    return os.path.join(repo_root, "output", "calibration_report.xlsx")


if __name__ == "__main__":
    report = sys.argv[1] if len(sys.argv) > 1 else _default_report_path()
    run_loo_from_xlsx(report)

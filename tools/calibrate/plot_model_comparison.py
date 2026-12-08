# -*- coding: utf-8 -*-
"""
Pressure calibration model comparison.

Layout: 1×2 figure
  (a) All-model fit curves against calibration knots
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
    """Fit all models, draw the 1×2 figure, save PNG, return saved path.

    Parameters
    ----------
    r_pts        : resistance calibration knots (kΩ)
    p_pts        : pressure calibration knots (kPa)
    rat_params   : pre-fitted rational (a,b,c,d); drawn directly, not re-fitted
    output_path  : where to write the PNG; defaults to ``output/model_comparison.png``
                   relative to the repository root
    """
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

    # ── fit other models for comparison ──────────────────────────────────────
    # 1. power-law  P = A·R^B
    B_pw, lnA_pw = np.polyfit(np.log(rs), np.log(ps), 1)
    A_pw = np.exp(lnA_pw)
    pw_pred = A_pw * rs ** B_pw
    r2_pw = r2_of(pw_pred)

    # 2. rational  P=(a+b·R)/(1+c·R+d·R²) — use pre-fitted params
    ra, rb, rc, rd = rat_params

    def _rational(R, a, b, c, d):
        return (a + b * R) / (1.0 + c * R + d * R ** 2)

    rat_pred = _rational(rs, ra, rb, rc, rd)
    r2_rat = r2_of(rat_pred)

    # 3. linear  P = aR + b
    c_lin = np.polyfit(rs, ps, 1)
    lin_pred = np.polyval(c_lin, rs)
    r2_lin = r2_of(lin_pred)

    # 4. exponential  P = a·e^(bR)
    b_ex, lnA_ex = np.polyfit(rs, np.log(ps), 1)
    ex_pred = np.exp(lnA_ex) * np.exp(b_ex * rs)
    r2_ex = r2_of(ex_pred)

    print("R2: power=%.4f  rational=%.4f  linear=%.4f  exp=%.4f"
          % (r2_pw, r2_rat, r2_lin, r2_ex))
    print("rational a=%.4f b=%.4f c=%.6f d=%.8f" % (ra, rb, rc, rd))

    # ── smooth curves — all models share the SAME span and value window ───────
    # Every curve is evaluated over the calibration span only and clipped to
    # the calibration value window, so a diverging model (the rational pole)
    # cannot stretch the axes and flatten the others.
    r_lo, r_hi = float(rs.min()), float(rs.max())
    p_lo, p_hi = 0.0, float(ps.max()) * 1.15
    Rg = np.linspace(r_lo, r_hi, 500)

    def _clip(y):
        """Mask values outside the shared window so they are not drawn."""
        y = np.asarray(y, float)
        with np.errstate(invalid="ignore"):
            return np.where(np.isfinite(y) & (y >= p_lo) & (y <= p_hi), y, np.nan)

    pw_curve  = _clip(A_pw * Rg ** B_pw)
    lin_curve = _clip(np.polyval(c_lin, Rg))
    ex_curve  = _clip(np.exp(lnA_ex) * np.exp(b_ex * Rg))
    rat_curve = _clip(_rational(Rg, ra, rb, rc, rd))

    # ═════════════════════════════════════════════════════════════════════════
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(14, 6))
    plt.subplots_adjust(left=0.07, right=0.97, top=0.90, bottom=0.11, wspace=0.28)

    # ── (a) all-model fit curves ──────────────────────────────────────────────
    axL.scatter(rs, ps, s=90, c="#D32F2F", zorder=5, edgecolors="white",
                linewidths=1.4, label=f"cal points ({len(rs)})")
    axL.plot(Rg, pw_curve,  "-",  lw=2.0, color="#1565C0",
             label="power-law  R²=%.4f" % r2_pw)
    axL.plot(Rg, rat_curve, "-",  lw=2.5, color="#6A1B9A",
             label="rational   R²=%.4f" % r2_rat)
    axL.plot(Rg, ex_curve,  "--", lw=1.6, color="#2E7D32",
             label="exponential R²=%.4f" % r2_ex)
    axL.plot(Rg, lin_curve, ":",  lw=1.8, color="#EF6C00",
             label="linear     R²=%.4f" % r2_lin)

    axL.set_xlabel("R_sensor (KΩ)", fontsize=11)
    axL.set_ylabel("P (kPa)", fontsize=11)
    axL.set_title("(a) Model fit comparison", fontsize=12, fontweight="bold")
    axL.grid(True, alpha=0.3)
    axL.legend(fontsize=9.5)
    # Fixed shared window — identical span for every model
    axL.set_xlim(r_lo, r_hi)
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

    fig.suptitle("Pressure calibration — model comparison (rational best)",
                 fontsize=13, fontweight="bold")

    if not output_path:
        # Resolve relative to the repository root (two levels up from this file)
        repo_root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        output_path = os.path.join(repo_root, "output", "model_comparison.png")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"saved {output_path}")
    return output_path


# ---------------------------------------------------------------------------
# Excel report reader
# ---------------------------------------------------------------------------

# Report layout produced by CalibrateWindow._export_excel:
#   row 4  : a | b | c | d | R² | N points      (rational parameters)
#   row 6  : column headers
#   row 7+ : # | R (KΩ) | P (kPa) | P_model | Residual | Error
_DATA_HEADER_ROW = 6
_PARAM_ROW        = 4


def load_report(xlsx_path: str) -> "tuple[list[float], list[float], tuple]":
    """Read a calibration report and return (r_pts, p_pts, (a, b, c, d)).

    The knots come from the data table; the rational coefficients are taken
    from the parameter row and re-fitted only when that row is unusable.
    """
    import openpyxl

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    ws = wb.active

    def _num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    # parameters
    params = tuple(_num(ws.cell(row=_PARAM_ROW, column=c).value)
                   for c in range(1, 5))
    rat_params = params if all(p is not None for p in params) else None

    # knots
    r_pts, p_pts = [], []
    for row in range(_DATA_HEADER_ROW + 1, ws.max_row + 1):
        r_v = _num(ws.cell(row=row, column=2).value)
        p_v = _num(ws.cell(row=row, column=3).value)
        if r_v is None or p_v is None:
            continue
        r_pts.append(r_v)
        p_pts.append(p_v)

    if not r_pts:
        raise ValueError(f"No calibration points found in {xlsx_path}")

    if rat_params is None:
        try:
            from tools.calibrate.fitting import rational_fit
        except ImportError:            # standalone: python tools/calibrate/xxx.py
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from fitting import rational_fit
        rat_params = rational_fit(np.asarray(r_pts, float),
                                  np.asarray(p_pts, float))

    return r_pts, p_pts, rat_params


def run_comparison_from_xlsx(xlsx_path: str, output_path: str = "") -> str:
    """Draw the comparison figure from an Excel calibration report."""
    r_pts, p_pts, rat_params = load_report(xlsx_path)
    print(f"[plot] {len(r_pts)} calibration points from {os.path.basename(xlsx_path)}")
    return run_comparison(r_pts, p_pts, rat_params, output_path)


def _default_report_path() -> str:
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    return os.path.join(repo_root, "output", "calibration_report.xlsx")


# ---------------------------------------------------------------------------
# Stand-alone entry-point — plots output/calibration_report.xlsx
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    report = sys.argv[1] if len(sys.argv) > 1 else _default_report_path()
    run_comparison_from_xlsx(report)


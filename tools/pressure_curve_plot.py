# -*- coding: utf-8 -*-
"""Plot the pressure → resistance curve using pyecharts.

The calibration model is a single power law evaluated by
``tools.pressure_curve.res_to_pressure`` as ``P = A · R^B``.  The chart shows
the same relation read the other way round — pressure on X, resistance on Y —
i.e. the inverted form ``R = C · P^k`` with ``C = A^(-1/B)`` and ``k = 1/B``.

Run from the project root:
    python tools/pressure_curve_plot.py
Output: tools/pressure_curve_plot.html

Requires: pyecharts
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.pressure_curve import _CAL, _PL_A, _PL_B

from pyecharts import options as opts
from pyecharts.charts import Line, Scatter

X_MAX = 14          # pressure axis upper bound (kPa)
Y_MAX = 12000       # resistance axis upper bound (kΩ) — also the curve start
SAMPLES = 600

# Inverse coefficients:  R = _INV_C · P ** _INV_K
_INV_C = _PL_A ** (-1.0 / _PL_B)
_INV_K = 1.0 / _PL_B


def _r2(v):
    return round(v, 2) if v is not None else None


def p_to_r(p: float) -> float:
    """Resistance (kΩ) for a given pressure (kPa) — inverse of the model."""
    return _INV_C * p ** _INV_K


def _r_squared() -> float:
    """Linear-space R² of the model against the calibration knots."""
    ss_res = sum((_PL_A * r ** _PL_B - p) ** 2 for r, p in _CAL)
    mean = sum(p for _, p in _CAL) / len(_CAL)
    ss_tot = sum((p - mean) ** 2 for _, p in _CAL)
    return 1.0 - ss_res / ss_tot


def main() -> None:
    # ---- sampling: pressure ascending, resistance follows ----
    # Start where the model reaches Y_MAX so the curve is not clipped.
    p_start = _PL_A * Y_MAX ** _PL_B
    span = X_MAX - p_start
    p_vals = [round(p_start + span * i / SAMPLES, 4) for i in range(SAMPLES + 1)]
    r_vals = [_r2(p_to_r(p)) for p in p_vals]

    # ---- calibration knots, same orientation (P on X, R on Y) ----
    knots = sorted((p, r) for r, p in _CAL)

    r2 = _r_squared()

    line = (
        Line(init_opts=opts.InitOpts(
            width="1100px",
            height="650px",
            bg_color="#1e1e2e",
        ))
        .add_xaxis(p_vals)
        .add_yaxis(
            series_name=f"R = {_INV_C:.0f} · P^{_INV_K:.3f}",
            y_axis=r_vals,
            color="#74c7ec",
            linestyle_opts=opts.LineStyleOpts(width=2.5),
            symbol="none",
            is_connect_nones=True,
            is_smooth=False,
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="Pressure → Resistance Curve",
                subtitle=(
                    f"P = {_PL_A:.0f} · R^{_PL_B:.3f}   R² = {r2:.5f}  |  "
                    "R ≥ 65535 (0xFFFF) → 0.0 kPa (open-circuit)"
                ),
                title_textstyle_opts=opts.TextStyleOpts(color="#cdd6f4", font_size=14),
                subtitle_textstyle_opts=opts.TextStyleOpts(color="#6c7086", font_size=10),
            ),
            xaxis_opts=opts.AxisOpts(
                type_="value",
                name="Pressure (kPa)",
                name_location="center",
                name_gap=35,
                min_=0,
                max_=X_MAX,
                split_number=7,
                axislabel_opts=opts.LabelOpts(color="#cdd6f4"),
                name_textstyle_opts=opts.TextStyleOpts(color="#cdd6f4"),
                axisline_opts=opts.AxisLineOpts(
                    linestyle_opts=opts.LineStyleOpts(color="#6c7086")
                ),
                splitline_opts=opts.SplitLineOpts(
                    is_show=True,
                    linestyle_opts=opts.LineStyleOpts(color="#313244", width=0.8),
                ),
            ),
            yaxis_opts=opts.AxisOpts(
                type_="value",
                name="Resistance (kΩ)",
                name_location="center",
                name_gap=50,
                min_=0,
                max_=Y_MAX,
                split_number=6,
                axislabel_opts=opts.LabelOpts(color="#cdd6f4"),
                name_textstyle_opts=opts.TextStyleOpts(color="#cdd6f4"),
                axisline_opts=opts.AxisLineOpts(
                    linestyle_opts=opts.LineStyleOpts(color="#6c7086")
                ),
                splitline_opts=opts.SplitLineOpts(
                    is_show=True,
                    linestyle_opts=opts.LineStyleOpts(color="#313244", width=0.8),
                ),
            ),
            legend_opts=opts.LegendOpts(
                pos_bottom="0%",
                pos_left="center",
                textstyle_opts=opts.TextStyleOpts(color="#cdd6f4", font_size=11),
            ),
            tooltip_opts=opts.TooltipOpts(
                trigger="axis",
                axis_pointer_type="cross",
                background_color="#313244",
                border_color="#6c7086",
                textstyle_opts=opts.TextStyleOpts(color="#cdd6f4"),
            ),
        )
    )

    # ---- Calibration knots ----
    scatter = (
        Scatter()
        .add_xaxis([p for p, _ in knots])
        .add_yaxis(
            series_name="Calibration knots",
            y_axis=[r for _, r in knots],
            color="#a6e3a1",
            symbol_size=10,
            label_opts=opts.LabelOpts(is_show=False),
        )
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(type_="value", min_=0, max_=X_MAX),
            yaxis_opts=opts.AxisOpts(type_="value", min_=0, max_=Y_MAX),
        )
    )

    line.overlap(scatter)

    out = os.path.join(os.path.dirname(__file__), "pressure_curve_plot.html")
    line.render(out)
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()

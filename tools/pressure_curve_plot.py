# -*- coding: utf-8 -*-
"""Plot the resistance → pressure calibration curve using pyecharts.

Run from the project root:
    python tools/pressure_curve_plot.py
Output: tools/pressure_curve_plot.html

Requires: pyecharts
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.pressure_curve import (
    res_to_pressure, _CAL, _PL_A, _PL_B, _R_LOW, _R_HIGH,
)

from pyecharts import options as opts
from pyecharts.charts import Line, Scatter


def _r4(v):
    return round(v, 4) if v is not None else None


def main() -> None:
    # ---- sampling: 1 to 10000 kΩ, step 10 → 1000 points ----
    r_vals = list(range(1, 10001, 10))

    # Three colour-coded segments; None keeps segments visually disconnected
    p_lo  = [_r4(res_to_pressure(r)) if r < _R_LOW                  else None for r in r_vals]
    p_mid = [_r4(res_to_pressure(r)) if _R_LOW <= r <= _R_HIGH       else None for r in r_vals]
    p_hi  = [_r4(res_to_pressure(r)) if _R_HIGH < r                  else None for r in r_vals]

    # Power-law reference over full range (clipped to y-max for tooltip sanity)
    p_pl  = [_r4(min(_PL_A * r ** _PL_B, 30)) for r in r_vals]

    # Calibration knots
    cal_x = [r for r, _ in _CAL]
    cal_y = [p for _, p in _CAL]

    # ---- Line chart ----
    line = (
        Line(init_opts=opts.InitOpts(
            width="1100px",
            height="650px",
            bg_color="#1e1e2e",
        ))
        .add_xaxis(r_vals)
        .add_yaxis(
            series_name="Extrapolation  R < 180 kΩ  (heavy load)",
            y_axis=p_lo,
            color="#f38ba8",
            linestyle_opts=opts.LineStyleOpts(width=2.5),
            symbol="none",
            is_connect_nones=False,
            is_smooth=False,
        )
        .add_yaxis(
            series_name="Piecewise-linear  180 – 6000 kΩ",
            y_axis=p_mid,
            color="#74c7ec",
            linestyle_opts=opts.LineStyleOpts(width=2.5),
            symbol="none",
            is_connect_nones=False,
            is_smooth=False,
        )
        .add_yaxis(
            series_name="Extrapolation  R > 6000 kΩ  (light load)",
            y_axis=p_hi,
            color="#fab387",
            linestyle_opts=opts.LineStyleOpts(width=2.5),
            symbol="none",
            is_connect_nones=False,
            is_smooth=False,
        )
        .add_yaxis(
            series_name=f"Power-law  P={_PL_A:.0f}·R^{_PL_B:.3f}",
            y_axis=p_pl,
            color="#cba6f7",
            linestyle_opts=opts.LineStyleOpts(width=1.5, type_="dashed", opacity=0.55),
            symbol="none",
            is_connect_nones=True,
            is_smooth=False,
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="Resistance → Pressure Calibration Curve",
                subtitle=(
                    f"Power-law P = {_PL_A:.0f} · R^{_PL_B:.3f}  (extrapolation only)  |  "
                    "R ≥ 65535 (0xFFFF) → 0.0 kPa (open-circuit)"
                ),
                title_textstyle_opts=opts.TextStyleOpts(color="#cdd6f4", font_size=14),
                subtitle_textstyle_opts=opts.TextStyleOpts(color="#6c7086", font_size=10),
            ),
            xaxis_opts=opts.AxisOpts(
                type_="value",
                name="Resistance (kΩ)",
                name_location="center",
                name_gap=35,
                min_=0,
                max_=10000,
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
                name="Pressure (kPa)",
                name_location="center",
                name_gap=50,
                min_=0,
                max_=30,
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
            # mark calibration window boundaries
            visualmap_opts=None,
        )
    )

    # Mark the two boundary lines via markLine on the piecewise series
    line.set_series_opts(
        markline_opts=opts.MarkLineOpts(
            data=[
                opts.MarkLineItem(x=_R_LOW,  name="180 kΩ"),
                opts.MarkLineItem(x=_R_HIGH, name="6000 kΩ"),
            ],
            linestyle_opts=opts.LineStyleOpts(color="#6c7086", type_="dotted", width=1),
            label_opts=opts.LabelOpts(color="#6c7086", position="end", font_size=9),
        ),
    )

    # ---- Scatter overlay for calibration knots ----
    scatter = (
        Scatter()
        .add_xaxis(cal_x)
        .add_yaxis(
            series_name="Calibration knots",
            y_axis=cal_y,
            color="#a6e3a1",
            symbol_size=10,
            label_opts=opts.LabelOpts(is_show=False),
        )
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(type_="value", min_=0, max_=10000),
            yaxis_opts=opts.AxisOpts(type_="value", min_=0, max_=30),
        )
    )

    line.overlap(scatter)

    out = os.path.join(os.path.dirname(__file__), "pressure_curve_plot.html")
    line.render(out)
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()

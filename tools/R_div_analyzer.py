"""
ADC → R_sensor 曲线交互式查看器（带有效工作区间标注）
运行：python main.py

公式：R_sensor = R_div × ADC / (4095 − ADC)
工作区间由实际压力测量范围决定，对应的电阻范围在 R_LO ~ R_HI
"""
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
from matplotlib.widgets import Slider

# ═══════════════════════════════════════════════════════════════════════════════
# 可调参数（统一放这里）
# ═══════════════════════════════════════════════════════════════════════════════
ADC_MAX = 4095              # ADC 满量程

# 工作电阻区间（KΩ）：由实际压力对应的传感器电阻决定
R_LO = 10.07                # 高压端电阻（2.0 MPa）
R_HI = 24.33                # 低压端电阻（0.1 MPa）

# R_div 范围和初始值（单位：Ω）
R_DIV_MIN     = 1_000       # 最小 1 KΩ
R_DIV_MAX     = 60_000      # 最大 60 KΩ
R_DIV_DEFAULT = 4_700       # 默认 4.7 KΩ

# Y 轴最大值（ADC 读数）
Y_MAX = 4095

# 其它参数
WORK_ZONE_COLOR = "#FFF9C4"  # 工作区间背景色（淡黄）
WORK_ZONE_ALPHA = 0.75
# ═══════════════════════════════════════════════════════════════════════════════

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

# X 轴：R_sensor（KΩ），范围适当留白
X_MAX = 60                  # R_sensor X 轴最大值（KΩ）
X_TICK = 5                  # X 轴主刻度间距（KΩ）

r_x = np.linspace(0.01, X_MAX, 4000)   # R_sensor 采样点（KΩ）


def adc_of_r(r_div_kohm, r_sensor_kohm):
    """R_sensor(KΩ) → ADC 读数"""
    return ADC_MAX * r_sensor_kohm / (r_sensor_kohm + r_div_kohm)


def adc_span(r_div_kohm):
    """工作区间 ADC 跨度（计数）"""
    return abs(adc_of_r(r_div_kohm, R_HI) - adc_of_r(r_div_kohm, R_LO))


# ── 初始化图表 ─────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(11, 6.5))
plt.subplots_adjust(left=0.11, right=0.96, top=0.88, bottom=0.18)

# 画初始曲线（X=R_sensor，Y=ADC）
r_div_init_kohm = R_DIV_DEFAULT / 1000
adc_data = adc_of_r(r_div_init_kohm, r_x)
(line,) = ax.plot(r_x, adc_data, lw=2.2, color="#2196F3", label="ADC(R_sensor)")

# 工作区间遮罩：水平带（R_LO ~ R_HI 之间的 X 区间）
work_vspan = ax.axvspan(R_LO, R_HI,
                        color=WORK_ZONE_COLOR, alpha=WORK_ZONE_ALPHA, zorder=0)

# 工作区间文本标注（动态更新）
span_init = adc_span(r_div_init_kohm)
adc_lo_init = adc_of_r(r_div_init_kohm, R_LO)
adc_hi_init = adc_of_r(r_div_init_kohm, R_HI)
work_text = ax.text(
    (R_LO + R_HI) / 2, Y_MAX * 0.92,
    f"工作区间\nR: {R_LO:.2f} ~ {R_HI:.2f} KΩ\nADC 跨度: {span_init:.0f} 计数",
    ha="center", va="top", fontsize=10,
    color="#795548", fontweight="bold",
    bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#795548", alpha=0.85)
)

# 坐标轴
ax.set_xlabel("R_sensor (KΩ)", fontsize=11)
ax.set_ylabel("ADC 读数 (0 – 4095)", fontsize=11)
ax.set_xlim(0, X_MAX)
ax.set_ylim(0, Y_MAX)
ax.set_title(
    f"ADC = {ADC_MAX} × R_sensor / (R_sensor + R_div)　|　"
    f"工作电阻 {R_LO}–{R_HI} KΩ",
    fontsize=12
)
ax.xaxis.set_major_locator(ticker.MultipleLocator(X_TICK))
ax.yaxis.set_major_locator(ticker.MultipleLocator(500))
ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v:.0f}"))
ax.grid(True, alpha=0.3)
ax.legend(loc="upper left", fontsize=10)

# ── 滑动条（只保留 R_div） ──────────────────────────────────────────────────────
ax_rdiv = plt.axes([0.11, 0.08, 0.83, 0.04])
sl_rdiv = Slider(
    ax_rdiv, "R_div (KΩ)",
    R_DIV_MIN / 1000, R_DIV_MAX / 1000,
    valinit=R_DIV_DEFAULT / 1000,
    valfmt="%.1f KΩ",
    color="#90CAF9"
)


# ── 更新函数 ───────────────────────────────────────────────────────────────────
def on_rdiv_change(_):
    r_div_kohm = sl_rdiv.val

    # 更新曲线
    adc_data = adc_of_r(r_div_kohm, r_x)
    line.set_ydata(adc_data)

    # 工作区间 X 固定（R_LO ~ R_HI 不变），只更新文本里的 ADC 跨度
    span = adc_span(r_div_kohm)
    work_text.set_text(
        f"工作区间\nR: {R_LO:.2f} ~ {R_HI:.2f} KΩ\nADC 跨度: {span:.0f} 计数"
    )

    fig.canvas.draw_idle()


sl_rdiv.on_changed(on_rdiv_change)

plt.show()

# 参数绘图模块（matplotlib）

产测参数绘图的框架占位，后续页面可直接复用，无需重复搭建 matplotlib 基础。

## 目录结构

```
plotting/
├── __init__.py       # 导出 LivePlotWidget / PlotCurveSpec
├── live_plot.py      # 主题感知的实时曲线控件
├── aoa_from_pdoa.py  # PDoA → 角度换算、滤波与日志帧解析（雷达 / PDoA 视图共用）
├── AOA_FROM_PDOA.md  # 换算原理、量程、滤波与标定说明
├── pdoa_plot.py      # PDoA 与换算角度的时序曲线（PDoA 视图）
└── uwb_radar.py      # UWB 极坐标雷达（QPainter，原始值直显）
```

PDoA → 角度的完整说明见 [AOA_FROM_PDOA.md](./AOA_FROM_PDOA.md)。要点：

模组的 `AOA_ANTENNAS_PDOA_CALIB` 表为空（回读 242 字节全 0），因此设备上报的
`Azimuth` 恒为 `-60.0°` 且 `FOM 0%`，不能直接使用。`aoa_from_pdoa.py` 在主机侧换算：

$$\text{PDoA} = 360\cdot\frac{d}{\lambda}\sin\theta \quad\Longrightarrow\quad \theta=\arcsin\!\left(\frac{\text{PDoA}}{K}\right),\qquad K=360\cdot\frac{d}{\lambda}$$

`d = 20 mm`（`AOA_PHASEFLIP_ANTSPACING` 回读 `0x28`）、`lambda = 37.53 mm`（CH9），
故 `K ≈ 191.8°`；`|PDoA| ≤ 160°` 对应 `±56.5°`，超出视为相位回绕并丢弃。

## 雷达视图的绘制策略

`uwb_radar.py` 只在**收到新采样**时重绘，圆点插值最多再加 1 帧（25 ms）；
位移小于 10 cm 时直接落位，只重绘一次。
波纹、扫描线、历史轨迹这类常驻动画已全部移除：它们会强制约 30 fps 的持续重绘，
而子控件每重绘一次都会连带重绘窗口背景，真正的新数据只能排在绘制之后 ——
表现就是数值滞后。视图隐藏时插值定时器立即停止，后台页面不占用 GUI 线程。

## 快速使用

```python
from plotting import LivePlotWidget

plot = LivePlotWidget(title="Voltage", x_label="Sample", y_label="V")
layout.addWidget(plot)

plot.add_curve("ch1", name="Channel 1", color="#568af2")
plot.add_curve("ch2", name="Channel 2", color="#4CAF50")

plot.append("ch1", 3.31)            # x 自增
plot.append("ch1", 3.29, x=12.5)    # 指定 x
plot.clear()                        # 清采样但保留曲线定义
plot.clear_curves()                 # 移除所有曲线
```

## 特性

- **环形缓冲**：每条曲线默认保留最近 5000 点，超出自动丢弃最旧数据（`PlotCurveSpec.trim`）
- **按需重绘**：只有数据或主题发生变化时才重绘，空闲时不占用绘制周期
- **主题跟随**：调用 `plot.apply_theme(is_light)` 同步坐标轴、网格与文字颜色，画布透明以透出应用背景
- **范围控制**：`set_x_range` / `set_y_range`（传 `None` 恢复自动范围）、`reset_view`

## 接入页面时的建议

1. 在页面 `init_content()` 中创建 `LivePlotWidget`，并加入布局
2. 在 `apply_base_style(theme_name)` 中调用 `plot.apply_theme(theme_name == "light")`
3. 数据源可以是串口线程信号（`SerialManager.data_received`）解析后的数值
4. 高频数据先缓存，由控件内部的 30 FPS 定时器统一刷新

## 依赖

- `matplotlib >= 3.7`（已在 requirements.txt）
- 缺少该依赖时控件会显示安装提示，不影响应用其它页面启动

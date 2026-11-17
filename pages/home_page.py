# -*- coding: utf-8 -*-
# Copyright (C) 2025  Qilang² <ximing766@gmail.com>

import math

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame, QPushButton,
    QLineEdit, QTextEdit, QComboBox, QCheckBox, QRadioButton, QSlider,
    QSpinBox, QDoubleSpinBox, QProgressBar, QTableWidget, QTableWidgetItem,
    QListWidget, QGroupBox, QScrollArea, QWidget, QButtonGroup, QDateEdit,
    QTimeEdit, QDateTimeEdit, QDial
)
from PySide6.QtGui import QIcon

from .base_page import BasePage, MyDialog
from core.constants import APP_NAME, APP_VERSION
from plotting.matplot_chart import MatplotChart
from plotting.pyqtgraph_chart import PyqtgraphChart


class HomePage(BasePage):
    """组件展示页面 - 展示所有常用 PySide6 控件"""

    # curve colours — same accent palette as the rest of the app
    _CHART_COLORS = ["#568af2", "#4ec9b0", "#f9826c"]
    _CHART_LABELS = ["Temperature (°C)", "Voltage (V)", "Current (mA)"]
    _CHART_KEYS   = ["ch1", "ch2", "ch3"]
    _CHART_WINDOW = 250

    def __init__(self, parent=None):
        self._scroll = None
        self._container = None
        self._chart_timer = None
        self._chart_x = 0
        self._chart_widget: MatplotChart | None = None
        self._live_plot: PyqtgraphChart | None = None
        self._chart_running = True
        super().__init__("home", parent)

    def init_content(self):
        # 本页不做任何样式设置，全部样式来自 BasePage.apply_base_style()
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self._container = QWidget()
        main_layout = QVBoxLayout(self._container)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(16)

        main_layout.addWidget(QLabel(f"{APP_NAME} v{APP_VERSION} - 组件展示"))

        # 分类展示各组件
        main_layout.addWidget(self._create_button_group())
        main_layout.addWidget(self._create_input_group())
        main_layout.addWidget(self._create_selection_group())
        main_layout.addWidget(self._create_slider_group())
        main_layout.addWidget(self._create_display_group())
        main_layout.addWidget(self._create_table_group())
        main_layout.addWidget(self._create_chart_group(), 1)   # stretch=1 → fills remaining space
        
        # no addStretch here — chart group takes the slack
        
        self._scroll.setWidget(self._container)
        self.layout.addWidget(self._scroll)
    
    def _create_button_group(self):
        """按钮类组件"""
        group = QGroupBox("按钮类 (Buttons)")
        layout = QHBoxLayout()
        layout.setSpacing(10)
        
        # 普通按钮
        btn1 = QPushButton("普通按钮")
        btn1.clicked.connect(lambda: self._show_message("普通按钮被点击"))
        layout.addWidget(btn1)
        
        # 带图标按钮（如果有图标的话）
        btn2 = QPushButton("禁用按钮")
        btn2.setEnabled(False)
        layout.addWidget(btn2)
        
        # 扁平按钮
        btn3 = QPushButton("扁平按钮")
        btn3.setFlat(True)
        btn3.clicked.connect(lambda: self._show_message("扁平按钮被点击"))
        layout.addWidget(btn3)
        
        # 可切换按钮
        btn4 = QPushButton("可切换按钮")
        btn4.setCheckable(True)
        btn4.toggled.connect(lambda checked: self._show_message(f"切换按钮: {'选中' if checked else '未选中'}"))
        layout.addWidget(btn4)

        # MyDialog 弹窗按钮
        btn_dlg = QPushButton("打开 MyDialog")
        btn_dlg.clicked.connect(self._open_demo_dialog)
        layout.addWidget(btn_dlg)
        
        layout.addStretch()
        group.setLayout(layout)
        return group
    
    def _create_input_group(self):
        """输入类组件"""
        group = QGroupBox("输入类 (Input)")
        layout = QGridLayout()
        layout.setSpacing(10)
        layout.setColumnStretch(1, 1)
        
        row = 0
        
        # 单行文本输入
        layout.addWidget(QLabel("单行文本:"), row, 0)
        line_edit = QLineEdit()
        line_edit.setPlaceholderText("请输入文本...")
        line_edit.textChanged.connect(lambda text: self._show_message(f"输入: {text}"))
        layout.addWidget(line_edit, row, 1)
        row += 1
        
        # 密码输入
        layout.addWidget(QLabel("密码输入:"), row, 0)
        password_edit = QLineEdit()
        password_edit.setEchoMode(QLineEdit.Password)
        password_edit.setPlaceholderText("请输入密码...")
        layout.addWidget(password_edit, row, 1)
        row += 1
        
        # 多行文本输入
        layout.addWidget(QLabel("多行文本:"), row, 0, Qt.AlignTop)
        text_edit = QTextEdit()
        text_edit.setPlaceholderText("请输入多行文本...")
        text_edit.setMaximumHeight(80)
        layout.addWidget(text_edit, row, 1)
        row += 1
        
        # 整数输入
        layout.addWidget(QLabel("整数输入:"), row, 0)
        spin_box = QSpinBox()
        spin_box.setRange(0, 100)
        spin_box.setValue(50)
        spin_box.setSuffix(" 单位")
        spin_box.valueChanged.connect(lambda val: self._show_message(f"整数值: {val}"))
        layout.addWidget(spin_box, row, 1)
        row += 1
        
        # 浮点数输入
        layout.addWidget(QLabel("浮点数输入:"), row, 0)
        double_spin = QDoubleSpinBox()
        double_spin.setRange(0.0, 100.0)
        double_spin.setValue(25.5)
        double_spin.setDecimals(2)
        double_spin.setSuffix(" °C")
        double_spin.valueChanged.connect(lambda val: self._show_message(f"浮点值: {val:.2f}"))
        layout.addWidget(double_spin, row, 1)
        row += 1
        
        # 日期选择
        layout.addWidget(QLabel("日期选择:"), row, 0)
        date_edit = QDateEdit()
        date_edit.setCalendarPopup(True)
        date_edit.setDisplayFormat("yyyy-MM-dd")
        layout.addWidget(date_edit, row, 1)
        row += 1
        
        # 时间选择
        layout.addWidget(QLabel("时间选择:"), row, 0)
        time_edit = QTimeEdit()
        time_edit.setDisplayFormat("HH:mm:ss")
        layout.addWidget(time_edit, row, 1)
        
        group.setLayout(layout)
        return group
    
    def _create_selection_group(self):
        """选择类组件"""
        group = QGroupBox("选择类 (Selection)")
        layout = QGridLayout()
        layout.setSpacing(10)
        layout.setColumnStretch(1, 1)
        
        row = 0
        
        # 下拉列表
        layout.addWidget(QLabel("下拉列表:"), row, 0)
        combo = QComboBox()
        combo.addItems(["选项 1", "选项 2", "选项 3", "选项 4", "选项 5"])
        combo.currentTextChanged.connect(lambda text: self._show_message(f"选中: {text}"))
        layout.addWidget(combo, row, 1)
        row += 1
        
        # 可编辑下拉列表
        layout.addWidget(QLabel("可编辑下拉:"), row, 0)
        editable_combo = QComboBox()
        editable_combo.setEditable(True)
        editable_combo.addItems(["预设 A", "预设 B", "预设 C"])
        layout.addWidget(editable_combo, row, 1)
        row += 1
        
        # 复选框
        layout.addWidget(QLabel("复选框:"), row, 0)
        checkbox_layout = QHBoxLayout()
        cb1 = QCheckBox("选项 A")
        cb1.stateChanged.connect(lambda state: self._show_message(f"选项A: {state == Qt.Checked}"))
        cb2 = QCheckBox("选项 B")
        cb2.setChecked(True)
        cb3 = QCheckBox("选项 C (禁用)")
        cb3.setEnabled(False)
        checkbox_layout.addWidget(cb1)
        checkbox_layout.addWidget(cb2)
        checkbox_layout.addWidget(cb3)
        checkbox_layout.addStretch()
        layout.addLayout(checkbox_layout, row, 1)
        row += 1
        
        # 单选按钮
        layout.addWidget(QLabel("单选按钮:"), row, 0)
        radio_layout = QHBoxLayout()
        radio_group = QButtonGroup()
        rb1 = QRadioButton("选项 1")
        rb1.setChecked(True)
        rb2 = QRadioButton("选项 2")
        rb3 = QRadioButton("选项 3")
        radio_group.addButton(rb1)
        radio_group.addButton(rb2)
        radio_group.addButton(rb3)
        radio_group.buttonClicked.connect(lambda btn: self._show_message(f"选中: {btn.text()}"))
        radio_layout.addWidget(rb1)
        radio_layout.addWidget(rb2)
        radio_layout.addWidget(rb3)
        radio_layout.addStretch()
        layout.addLayout(radio_layout, row, 1)
        
        group.setLayout(layout)
        return group
    
    def _create_slider_group(self):
        """滑动条类组件"""
        group = QGroupBox("滑动条类 (Sliders)")
        layout = QGridLayout()
        layout.setSpacing(10)
        layout.setColumnStretch(1, 1)
        
        row = 0
        
        # 水平滑动条
        layout.addWidget(QLabel("水平滑动条:"), row, 0)
        h_slider_layout = QHBoxLayout()
        h_slider = QSlider(Qt.Horizontal)
        h_slider.setRange(0, 100)
        h_slider.setValue(50)
        h_slider.setTickPosition(QSlider.TicksBelow)
        h_slider.setTickInterval(10)
        h_slider_label = QLabel("50")
        h_slider.valueChanged.connect(lambda val: h_slider_label.setText(str(val)))
        h_slider_layout.addWidget(h_slider, 1)
        h_slider_layout.addWidget(h_slider_label)
        layout.addLayout(h_slider_layout, row, 1)
        row += 1
        
        # 垂直滑动条和旋钮
        layout.addWidget(QLabel("垂直滑动条:"), row, 0, Qt.AlignTop)
        slider_row_layout = QHBoxLayout()
        
        v_slider = QSlider(Qt.Vertical)
        v_slider.setRange(0, 100)
        v_slider.setValue(30)
        v_slider.setTickPosition(QSlider.TicksLeft)
        v_slider.setTickInterval(10)
        v_slider.setMaximumHeight(100)
        v_slider_label = QLabel("30")
        v_slider.valueChanged.connect(lambda val: v_slider_label.setText(str(val)))
        
        v_container = QVBoxLayout()
        v_container.addWidget(v_slider)
        v_container.addWidget(v_slider_label, 0, Qt.AlignCenter)
        
        # 旋钮
        dial = QDial()
        dial.setRange(0, 100)
        dial.setValue(70)
        dial.setNotchesVisible(True)
        dial.setMaximumSize(100, 100)
        dial_label = QLabel("70")
        dial.valueChanged.connect(lambda val: dial_label.setText(str(val)))
        
        dial_container = QVBoxLayout()
        dial_container.addWidget(dial)
        dial_container.addWidget(dial_label, 0, Qt.AlignCenter)
        
        slider_row_layout.addLayout(v_container)
        slider_row_layout.addSpacing(20)
        slider_row_layout.addLayout(dial_container)
        slider_row_layout.addStretch()
        
        layout.addLayout(slider_row_layout, row, 1)
        
        group.setLayout(layout)
        return group
    
    def _create_display_group(self):
        """显示类组件"""
        group = QGroupBox("显示类 (Display)")
        layout = QGridLayout()
        layout.setSpacing(10)
        layout.setColumnStretch(1, 1)
        
        row = 0
        
        # 进度条
        layout.addWidget(QLabel("进度条:"), row, 0)
        progress_layout = QVBoxLayout()
        
        progress1 = QProgressBar()
        progress1.setRange(0, 100)
        progress1.setValue(65)
        progress1.setFormat("%p%")
        progress1.setFixedHeight(8)
        progress_layout.addWidget(progress1)
        
        progress2 = QProgressBar()
        progress2.setRange(0, 0)  # 忙碌模式
        progress2.setTextVisible(False)
        progress2.setFixedHeight(8)
        progress_layout.addWidget(progress2)
        
        layout.addLayout(progress_layout, row, 1)
        row += 1
        
        # 列表控件
        layout.addWidget(QLabel("列表控件:"), row, 0, Qt.AlignTop)
        list_widget = QListWidget()
        list_widget.addItems([f"列表项 {i+1}" for i in range(8)])
        list_widget.setMinimumHeight(150)
        list_widget.itemClicked.connect(lambda item: self._show_message(f"点击: {item.text()}"))
        layout.addWidget(list_widget, row, 1)
        
        group.setLayout(layout)
        return group
    
    def _create_table_group(self):
        """表格组件"""
        group = QGroupBox("表格 (Table)")
        layout = QVBoxLayout()
        
        table = QTableWidget(5, 4)
        table.setHorizontalHeaderLabels(["序号", "名称", "数值", "状态"])
        table.setMinimumHeight(200)
        
        # 填充示例数据
        for row in range(5):
            table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
            table.setItem(row, 1, QTableWidgetItem(f"项目 {row + 1}"))
            table.setItem(row, 2, QTableWidgetItem(f"{(row + 1) * 10.5:.2f}"))
            table.setItem(row, 3, QTableWidgetItem("正常" if row % 2 == 0 else "异常"))
        
        table.resizeColumnsToContents()
        table.cellClicked.connect(lambda r, c: self._show_message(f"点击单元格: ({r}, {c})"))
        
        layout.addWidget(table)
        group.setLayout(layout)
        return group
    
    def _show_message(self, message: str):
        """显示状态消息（在控制台输出，避免过多弹窗）"""
        pass

    def _open_demo_dialog(self):
        """演示 MyDialog 弹窗效果。"""
        is_light = self._get_current_theme().lower() == "light"
        if not hasattr(self, "_demo_dialog") or self._demo_dialog is None:
            dlg = MyDialog("演示弹窗 / MyDialog Demo", self.window(), width=400)

            from PySide6.QtWidgets import QLabel as _L, QHBoxLayout as _H, QWidget as _W
            dlg.body_layout.addWidget(_L("这是一个继承自 MyDialog 的弹窗。"))
            dlg.body_layout.addWidget(_L("无边框 · 阴影 · 主题适配 · 可拖动标题栏"))

            sep = __import__("PySide6.QtWidgets", fromlist=["QFrame"]).QFrame()
            sep.setFrameShape(__import__("PySide6.QtWidgets", fromlist=["QFrame"]).QFrame.HLine)
            sep.setObjectName("MyDialog_sep")
            dlg.body_layout.addWidget(sep)

            info = _L("子类只需往 body_layout 里塞控件即可。")
            info.setWordWrap(True)
            dlg.body_layout.addWidget(info)

            self._demo_dialog = dlg

        self._demo_dialog.apply_theme(is_light)
        self._demo_dialog.show_centered(self)

    # ------------------------------------------------------------------
    # Chart group — ScrollingChartWidget + LivePlotWidget side by side
    # ------------------------------------------------------------------

    def _create_chart_group(self) -> QWidget:
        from PySide6.QtWidgets import QSizePolicy

        group = QGroupBox("实时曲线图对比 (MatplotChart  vs  PyqtgraphChart)")
        group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        outer = QVBoxLayout(group)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(4)

        is_light = self._get_current_theme().lower() == "light"

        # Header labels row
        label_row = QHBoxLayout()
        label_row.setSpacing(10)
        lbl_left = QLabel("MatplotChart (matplotlib)")
        lbl_right = QLabel("PyqtgraphChart (pyqtgraph)")
        for lbl in (lbl_left, lbl_right):
            lbl.setAlignment(Qt.AlignCenter)
        label_row.addWidget(lbl_left, 1)
        label_row.addWidget(lbl_right, 1)
        outer.addLayout(label_row)

        # Charts row — no nested GroupBoxes
        charts_row = QHBoxLayout()
        charts_row.setSpacing(10)

        self._chart_widget = MatplotChart(
            keys=self._CHART_KEYS,
            labels=self._CHART_LABELS,
            colors=self._CHART_COLORS,
            window=self._CHART_WINDOW,
            parent=self,
        )
        self._chart_widget.apply_theme(is_light)
        charts_row.addWidget(self._chart_widget, 1)

        self._live_plot = PyqtgraphChart(
            title="",
            y_label="Value",
            window=self._CHART_WINDOW,
            parent=self,
        )
        self._live_plot.add_curve("ch1", name="Temperature (°C)", color=self._CHART_COLORS[0])
        self._live_plot.add_curve("ch2", name="Voltage (V)",       color=self._CHART_COLORS[1])
        self._live_plot.add_curve("ch3", name="Current (mA)",      color=self._CHART_COLORS[2])
        self._live_plot.apply_theme(is_light)
        charts_row.addWidget(self._live_plot, 1)

        outer.addLayout(charts_row, 1)

        self._chart_timer = QTimer(self)
        self._chart_timer.setInterval(50)
        self._chart_timer.timeout.connect(self._tick_chart)
        self._chart_timer.start()

        return group

    def _tick_chart(self):
        t = self._chart_x * 0.05
        v1 = 25.0  + 4.0  * math.sin(t * 0.4) + 0.5 * math.sin(t * 2.1)
        v2 =  3.3  + 0.15 * math.sin(t * 0.9 + 1.0)
        v3 = 120.0 + 30.0 * math.sin(t * 0.6 + 0.5) + 5.0 * math.cos(t * 3.0)

        # One shared x per tick so every curve stays aligned on the same sample
        x = float(self._chart_x)

        self._chart_widget.append("ch1", v1, x=x)
        self._chart_widget.append("ch2", v2, x=x)
        self._chart_widget.append("ch3", v3, x=x)
        self._chart_widget.push()

        if self._live_plot is not None:
            self._live_plot.append("ch1", v1, x=x)
            self._live_plot.append("ch2", v2, x=x)
            self._live_plot.append("ch3", v3, x=x)

        self._chart_x += 1

    def apply_base_style(self, theme_name: str = "dark"):
        super().apply_base_style(theme_name)
        is_light = theme_name.lower() == "light"
        if self._chart_widget is not None:
            self._chart_widget.apply_theme(is_light=is_light)
        if self._live_plot is not None:
            self._live_plot.apply_theme(is_light=is_light)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._chart_timer is not None:
            self._chart_timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        if self._chart_timer is not None and self._chart_running:
            self._chart_timer.start()

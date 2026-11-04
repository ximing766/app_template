# -*- coding: utf-8 -*-
# Copyright (C) 2025  Qilang² <ximing766@gmail.com>

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame, QPushButton,
    QLineEdit, QTextEdit, QComboBox, QCheckBox, QRadioButton, QSlider,
    QSpinBox, QDoubleSpinBox, QProgressBar, QTableWidget, QTableWidgetItem,
    QListWidget, QGroupBox, QScrollArea, QWidget, QButtonGroup, QDateEdit,
    QTimeEdit, QDateTimeEdit, QDial
)
from PySide6.QtGui import QIcon

from .base_page import BasePage
from core.constants import APP_NAME, APP_VERSION


class HomePage(BasePage):
    """组件展示页面 - 展示所有常用 PySide6 控件"""

    def __init__(self, parent=None):
        # 在调用父类 __init__ 之前初始化实例变量
        # 因为父类会立即调用 init_ui() -> init_content()
        self._scroll = None
        self._container = None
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
        
        main_layout.addStretch()
        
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
        progress_layout.addWidget(progress1)
        
        progress2 = QProgressBar()
        progress2.setRange(0, 0)  # 忙碌模式
        progress2.setTextVisible(False)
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
        # 使用 UTF-8 编码输出，避免 Windows 控制台乱码
        # try:
        #     print(f"[HomePage] {message}", flush=True)
        # except UnicodeEncodeError:
        #     # 如果控制台不支持 UTF-8，使用 ASCII 安全输出
        #     print(f"[HomePage] {message.encode('ascii', 'ignore').decode('ascii')}", flush=True)

# -*- coding: utf-8 -*-
# Copyright (C) 2025  Qilang² <ximing766@gmail.com>
import sys
import os
from PySide6.QtCore import Qt, Signal, QProcess
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QWidget, QSlider, QLabel,
                               QScrollArea, QFrame, QPushButton, QComboBox, QApplication)
from .base_page import BasePage
from core.constants import APP_VERSION


class PushSettingCard(QFrame):
    clicked = Signal()

    def __init__(self, button_text, title="", description="", parent=None):
        super().__init__(parent)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 5, 0, 5)
        self.button = QPushButton(button_text)
        self.button.setMinimumHeight(40)
        self.button.clicked.connect(self.clicked.emit)
        self.main_layout.addWidget(self.button)

    def setContent(self, text):
        self.button.setText(text)


class ComboSettingCard(QFrame):
    def __init__(self, items=None, parent=None):
        super().__init__(parent)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 5, 0, 5)

        self.combo = QComboBox()
        self.combo.setMinimumHeight(40)
        self.combo.setEditable(True)
        self.combo.lineEdit().setReadOnly(True)
        self.combo.lineEdit().setAlignment(Qt.AlignCenter)
        self.combo.lineEdit().setStyleSheet("background: transparent; border: none; selection-background-color: transparent;")
        # Use the shared chevron asset instead of a CSS triangle hack.
        arrow_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets", "images", "svg_icons", "icon_chevron_down.svg",
        ).replace("\\", "/")
        self.combo.setStyleSheet(
            "QComboBox::drop-down { border: none; width: 20px; }"
            f"QComboBox::down-arrow {{ image: url('{arrow_path}'); width: 10px; height: 6px; "
            "margin-right: 6px; }"
        )

        
        if items:
            self.combo.addItems(items)
        self.main_layout.addWidget(self.combo)


class SettingsPage(BasePage):
    background_changed = Signal(str)

    def __init__(self, config_manager=None, parent=None):
        self.config_manager = config_manager
        self.user_manager = None
        super().__init__("settings", parent)

    def init_content(self):
        scroll_widget = QScrollArea(self)
        scroll_widget.setWidgetResizable(True)
        scroll_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_widget.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_widget.setStyleSheet("QScrollArea { border: none; background-color: transparent; } QWidget#scroll_content { background-color: transparent; }")
        
        scroll_content = QWidget()
        scroll_content.setObjectName("scroll_content")
        content_layout = QVBoxLayout(scroll_content)
        content_layout.setSpacing(10)
        content_layout.setContentsMargins(0, 10, 0, 10)
        current_theme_display = "Dark"
        current_theme_name = "dark"

        if self.config_manager:
            current_theme_name = self.config_manager.get_theme()
            current_theme_display = "Light" if current_theme_name == "light" else "Dark"

        self.theme_card = PushSettingCard(current_theme_display)
        self.theme_card.clicked.connect(self.on_theme_clicked)
        self.background_card = PushSettingCard("BACKGROUND")
        self.background_card.clicked.connect(self.cycle_background_image)

        fonts = ["Consolas", "Courier New", "Lucida Console", "JetBrains Mono", "Cascadia Code"]
        self.font_card = ComboSettingCard(fonts)
        self.font_combo = self.font_card.combo
        current_font_family = "JetBrains Mono"
        if self.config_manager:
            current_font_family = self.config_manager.get_font_family()
        index = self.font_combo.findText(current_font_family)
        if index >= 0:
            self.font_combo.setCurrentIndex(index)
        self.font_combo.currentTextChanged.connect(self.on_font_changed)

        opacity_container = QFrame()
        opacity_container.setStyleSheet("background-color: transparent; border: none;")
        opacity_layout = QHBoxLayout(opacity_container)
        opacity_layout.setContentsMargins(0, 10, 0, 10)

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        current_opacity = 100
        if self.config_manager:
            current_opacity = int(self.config_manager.get_background_opacity() * 100)
        self.opacity_slider.setValue(current_opacity)

        self.opacity_value_label = QLabel(f"{current_opacity}%")
        opacity_layout.addWidget(self.opacity_slider)
        opacity_layout.addWidget(self.opacity_value_label)
        self.opacity_slider.valueChanged.connect(self.on_opacity_changed)

        font_size_container = QFrame()
        font_size_container.setStyleSheet("background-color: transparent; border: none;")
        font_size_layout = QHBoxLayout(font_size_container)
        font_size_layout.setContentsMargins(0, 10, 0, 10)

        self.font_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_size_slider.setRange(6, 32)
        current_font_size = 10
        if self.config_manager:
            current_font_size = self.config_manager.get_font_size()
        self.font_size_slider.setValue(current_font_size)

        self.font_size_value_label = QLabel(f"{current_font_size}pt")
        font_size_layout.addWidget(self.font_size_slider)
        font_size_layout.addWidget(self.font_size_value_label)
        self.font_size_slider.valueChanged.connect(self.on_font_size_changed)

        self.help_card = PushSettingCard("About")
        self.help_card.clicked.connect(self.show_about_dialog)

        self.restart_card = PushSettingCard("Restart App")
        self.restart_card.clicked.connect(self.restart_application)

        content_layout.addWidget(self.theme_card)
        content_layout.addWidget(self.background_card)
        content_layout.addWidget(opacity_container)
        content_layout.addWidget(self.font_card)
        content_layout.addWidget(font_size_container)

        content_layout.addSpacing(20)
        content_layout.addWidget(self.help_card)
        content_layout.addWidget(self.restart_card)

        content_layout.addStretch()

        scroll_content.setLayout(content_layout)
        scroll_widget.setWidget(scroll_content)
        self.layout.addWidget(scroll_widget)

    def on_theme_clicked(self):
        current_text = self.theme_card.button.text()
        next_display = "Dark" if current_text == "Light" else "Light"
        self.theme_card.button.setText(next_display)
        if self.config_manager:
            self.config_manager.set_theme(next_display.lower())
        try:
            if self.window() and hasattr(self.window(), "theme_changed"):
                self.window().theme_changed()
        except Exception as e:
            self.show_error("Error", f"Failed to change theme: {str(e)}")

    def cycle_background_image(self):
        if not self.config_manager:
            return
        available_images = self.config_manager.get_available_backgrounds()
        if not available_images:
            return
        current_index = self.config_manager.get_background_config().get("current_index", 0)
        next_index = (current_index + 1) % len(available_images)
        next_image = available_images[next_index]
        self.config_manager.set_current_background(next_image)
        self.config_manager.set_background_enabled(True)
        self.background_changed.emit(next_image)

    def on_opacity_changed(self, value: int):
        if self.config_manager:
            self.config_manager.set_background_opacity(value / 100.0)
        self.opacity_value_label.setText(f"{value}%")
        if self.window():
            self.window().update()

    def on_font_changed(self, new_family: str):
        if not new_family or not self.config_manager:
            return
        self.config_manager.set_font_family(new_family)
        if self.window() and hasattr(self.window(), "apply_global_font"):
            self.window().apply_global_font()

    def on_font_size_changed(self, value: int):
        self.font_size_value_label.setText(f"{value}pt")
        if self.config_manager:
            self.config_manager.set_font_size(value)
            if self.window() and hasattr(self.window(), "apply_global_font"):
                self.window().apply_global_font()

    def restart_application(self):
        """Restart the application by launching a new process and exiting."""
        QProcess.startDetached(sys.executable, sys.argv)
        QApplication.quit()

    def show_about_dialog(self):
        self.show_confirmation_dialog(
            "About",
            f"Demo app\n"
            f"Version {APP_VERSION}\n"
            f"Copyright © 2026 Ofilm\n"
            f"License under MIT License\n"
        )

    def __str__(self):
        return f"SettingsPage(id='{self.page_id}')"

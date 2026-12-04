# -*- coding: utf-8 -*-

# Copyright (C) 2025  Qilang² <ximing766@gmail.com>

import os

from PySide6.QtCore import (
    Qt, Signal, QTimer, QSize, QEvent, QEasingCurve, QPropertyAnimation,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QMessageBox, QSplitter, QLabel,
    QPushButton, QFrame, QGraphicsOpacityEffect,
)
from PySide6.QtGui import QFont, QColor, QIcon, QPainter, QPixmap

# Tick glyph for checked checkboxes. QSS only paints it when the file exists,
# so a stripped-down deployment still falls back to a plain filled indicator.
_CHECK_ICON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "images", "svg_icons", "icon_check.svg",
).replace("\\", "/")
_CHECK_ICON_QSS = (
    f"image: url('{_CHECK_ICON_PATH}');"
    if os.path.isfile(_CHECK_ICON_PATH) else ""
)
_CHEVRON_ICON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "images", "svg_icons", "icon_chevron_down.svg",
).replace("\\", "/")
_CHEVRON_ICON_QSS = (
    f"image: url('{_CHEVRON_ICON_PATH}');"
    if os.path.isfile(_CHEVRON_ICON_PATH) else ""
)
_SPIN_UP_ICON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "images", "svg_icons", "icon_spin_up.svg",
).replace("\\", "/")
_SPIN_UP_ICON_QSS = (
    f"image: url('{_SPIN_UP_ICON_PATH}');"
    if os.path.isfile(_SPIN_UP_ICON_PATH) else ""
)
_SPIN_DOWN_ICON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "images", "svg_icons", "icon_spin_down.svg",
).replace("\\", "/")
_SPIN_DOWN_ICON_QSS = (
    f"image: url('{_SPIN_DOWN_ICON_PATH}');"
    if os.path.isfile(_SPIN_DOWN_ICON_PATH) else ""
)


class SimpleIconButton(QPushButton):
    """
    A lightweight, theme-aware button that renders SVG icons.
    Designed specifically for page content, avoiding dependency on the OneDark framework.
    """
    def __init__(self, icon_path: str, size: int = 30, tooltip: str = "", parent=None):
        super().__init__(parent)
        self.setFixedSize(QSize(size, size))
        self.setCursor(Qt.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)
            
        self._icon_path = icon_path
        self._icon_size = size - 10 # Leave some padding
        
        # Default colors (will be updated by apply_theme)
        self._bg_color   = "transparent"
        self._bg_hover   = "rgba(255, 255, 255, 0.15)"
        self._bg_pressed = "rgba(255, 255, 255, 0.25)"
        self._icon_color = "#FFFFFF"
        self._current_bg = self._bg_color
        
    def apply_theme(self, is_light: bool):
        """Update colors based on the current theme"""
        if is_light:
            self._icon_color = "#FFFFFF"
            self._bg_hover   = "rgba(255, 255, 255, 0.15)"
            self._bg_pressed = "rgba(255, 255, 255, 0.25)"
        else:
            self._icon_color = "#FFFFFF"
            self._bg_hover   = "rgba(255, 255, 255, 0.15)"
            self._bg_pressed = "rgba(255, 255, 255, 0.25)"
        self.update()
        
    def enterEvent(self, event):
        self._current_bg = self._bg_hover
        self.update()
        super().enterEvent(event)
        
    def leaveEvent(self, event):
        self._current_bg = self._bg_color
        self.update()
        super().leaveEvent(event)
        
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._current_bg = self._bg_pressed
            self.update()
        super().mousePressEvent(event)
        
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._current_bg = self._bg_hover if self.underMouse() else self._bg_color
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Draw background
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._current_bg))
        painter.drawRoundedRect(self.rect(), 4, 4)
        
        # Draw SVG Icon
        if self._icon_path:
            pixmap = QPixmap(self._icon_path)
            if not pixmap.isNull():
                # Colorize the SVG
                icon_painter = QPainter(pixmap)
                icon_painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
                icon_painter.fillRect(pixmap.rect(), QColor(self._icon_color))
                icon_painter.end()
                
                # Scale and center
                scaled_pixmap = pixmap.scaled(
                    self._icon_size, self._icon_size, 
                    Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
                x = (self.width() - scaled_pixmap.width()) // 2
                y = (self.height() - scaled_pixmap.height()) // 2
                painter.drawPixmap(x, y, scaled_pixmap)

class SimpleIconCheckBox(SimpleIconButton):
    """
    A lightweight, theme-aware checkbox that renders SVG icons.
    Acts like a toggle button.
    """
    toggled_signal = Signal(bool)

    def __init__(self, icon_path: str, size: int = 30, tooltip: str = "", parent=None):
        super().__init__(icon_path, size, tooltip, parent)
        self.setCheckable(True)
        self._is_checked = False
        self.clicked.connect(self._handle_click)

    def _handle_click(self):
        self._is_checked = not self._is_checked
        self.setChecked(self._is_checked)
        self.toggled_signal.emit(self._is_checked)
        self._update_style()

    def set_checked(self, checked: bool):
        self._is_checked = checked
        self.setChecked(checked)
        self._update_style()

    def apply_theme(self, is_light: bool):
        super().apply_theme(is_light)
        self._is_light = is_light
        self._update_style()

    def _update_style(self):
        # Update colors based on check state
        if self._is_checked:
            self._icon_color = "#568af2" # Accent color when checked
            self._bg_color = "rgba(86, 138, 242, 0.15)"
        else:
            # Revert to base theme colors
            if hasattr(self, '_is_light') and self._is_light:
                self._icon_color = "#FFFFFF"
            else:
                self._icon_color = "#FFFFFF"
            self._bg_color = "transparent"
        
        self._current_bg = self._bg_color
        self.update()

    def leaveEvent(self, event):
        self._current_bg = self._bg_color
        self.update()
        super(SimpleIconButton, self).leaveEvent(event) # Skip SimpleIconButton's leaveEvent

class BasePage(QWidget):
    page_activated = Signal(str)  # Emitted when page becomes active
    page_deactivated = Signal(str)  # Emitted when page becomes inactive
    data_changed = Signal(str, object)  # Emitted when page data changes
    
    def __init__(self, page_id: str, parent=None):
        super().__init__(parent)
        
        self.page_id = page_id
        self._is_active = False
        self._is_initialized = False
        
        # Set object name for identification
        self.setObjectName(page_id)
        
        self.init_ui()
    
    def _get_current_theme(self):
        """Get current theme from config manager"""
        try:
            window = self.window()
            if hasattr(window, 'config_manager'):
                return window.config_manager.get_theme()
        except:
            pass
        return "dark"
    
    def init_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        self.init_content()

        self._is_initialized = True
        
        # Apply base style with current theme
        current_theme = self._get_current_theme()
        self.apply_base_style(current_theme)
        
        # Apply global font
        self.apply_global_font()
        
        # Apply theme to all SimpleIconButtons
        for btn in self.findChildren(SimpleIconButton):
            btn.apply_theme(current_theme.lower() == "light")
        
        # Apply theme to all SimpleIconCheckBoxes
        for chk in self.findChildren(SimpleIconCheckBox):
            chk.apply_theme(current_theme.lower() == "light")
    
    def apply_global_font(self):
        """Apply global font to this page and all its children"""
        font_family = "Courier New"
        font_size = 10
        try:
            window = self.window()
            if hasattr(window, 'config_manager'):
                font_family = window.config_manager.get_font_family() or font_family
                font_size = window.config_manager.get_font_size()
        except Exception:
            pass

        # Qt rejects point sizes <= 0 and would warn on every page creation.
        try:
            font_size = max(6, min(32, int(font_size or 10)))
        except (TypeError, ValueError):
            font_size = 10

        font = QFont(font_family, font_size)
        self.setFont(font)
        
        # Apply font to all children
        for child in self.findChildren(QWidget):
            child.setFont(font)
    
    def init_content(self):
        """Initialize page content - override in subclasses"""
        pass

    def apply_base_style(self, theme_name="dark"):
        """Apply base styles for common widgets based on theme"""
        # Determine if we should use light or dark theme
        is_light = theme_name.lower() == "light"
        
        # Color definitions based on theme
        colors = {
            "text": "#060E22" if is_light else "#F2F8F8",
            "bg_input": "rgba(231, 250, 247, 0.2)" if is_light else "rgba(36, 42, 56, 0.2)",
            "border_input": "#c3ccdf" if is_light else "#313d4b",
            "border_input_focus": "#568af2" if is_light else "#477faa",
            "bg_input_focus": "rgba(242, 238, 245, 0.99)" if is_light else "rgba(27, 32, 44, 0.99)",
            "bg_checkbox": "#ffffff" if is_light else "#202831",
            "border_checkbox": "#617281" if is_light else "#91a3b4",
            "bg_checkbox_checked": "#4d82df" if is_light else "#4d82df",
            "border_checkbox_hover": "#8CB8FF" if is_light else "#65a7ff",
            "bg_btn": "#ffffff" if is_light else "#48515e",
            "bg_btn_hover": "#f5f6f9" if is_light else "#5a6675",
            "bg_btn_pressed": "#e2e9f7" if is_light else "#343c47",
            "border_btn": "#c3ccdf" if is_light else "#657383",
            "accent": "#568af2",
            "bg_scrollbar": "#e2e9f7" if is_light else "#1e2229",
            "bg_scrollbar_handle": "#b0b5c0" if is_light else "#568af2",
            "splitter": "#c3ccdf" if is_light else "#666c77",
            "slider_groove": "#e2e9f7" if is_light else "#2c313a"
        }
        
        # Keep a visible edge in both themes so controls do not disappear into cards.
        btn_border_css = f"border: 1px solid {colors['border_btn']};"
        
        base_qss = f"""
        QToolTip {{
            background-color: {colors['bg_input']};
            color: {colors['text']};
            border: 1px solid {colors['border_input']};
            border-radius: 4px;
            padding: 5px;
        }}
        QLabel {{ color: {colors['text']}; }}
        QComboBox, QLineEdit, QCheckBox {{ color: {colors['text']}; }}
        QLineEdit, QTextEdit {{ 
            background-color: {colors['bg_input']}; 
            border: 1px solid {colors['border_input']}; 
            border-radius: 4px; 
            padding: 4px; 
            color: {colors['text']};
            selection-background-color: {colors['accent']};
        }}
        QLineEdit:focus, QTextEdit:focus {{ border: 1.5px solid {colors['border_input_focus']}; background-color: {colors['bg_input_focus']}; }}

        QCheckBox {{ spacing: 5px; }}
        QCheckBox::indicator {{
            width: 18px;
            height: 18px;
            border-radius: 4px;
            border: 2px solid {colors['border_checkbox']};
            background-color: {colors['bg_checkbox']};
        }}
        QCheckBox::indicator:checked {{
            background-color: {colors['bg_checkbox_checked']};
            border-color: {colors['accent']};
            {_CHECK_ICON_QSS}
        }}
        QCheckBox::indicator:checked:pressed {{ background-color: {colors['bg_btn_pressed']}; }}
        QCheckBox::indicator:disabled {{
            background-color: {colors['bg_btn_pressed']};
            border-color: {colors['border_input']};
        }}


        QPushButton {{ 
            background-color: {colors['bg_btn']}; 
            color: {colors['text']}; 
            border-radius: 5px; 
            {btn_border_css}
            padding: 5px 15px;
        }}
        QPushButton:hover {{ background-color: {colors['bg_btn_hover']}; }}
        QPushButton:pressed {{ background-color: {colors['bg_btn_pressed']}; }}

        QComboBox {{
            background-color: {colors['bg_btn']};
            border-radius: 5px;
            border: none;
            padding-left: 12px;
            padding-right: 24px;
        }}
        QComboBox:hover {{ background-color: {colors['bg_btn_hover']}; }}
        QComboBox::drop-down {{
            border: none;
            width: 24px;
            subcontrol-origin: padding;
            subcontrol-position: center right;
        }}
        QComboBox::down-arrow {{ {_CHEVRON_ICON_QSS} width: 10px; height: 6px; }}
        QComboBox QAbstractItemView {{
            background-color: {colors['bg_btn']};
            color: {colors['text']};
            border: 1px solid {colors['border_input']};
            selection-background-color: {colors['accent']};
            selection-color: #ffffff;
            outline: none;
        }}

        QSpinBox, QDoubleSpinBox {{
            background-color: {colors['bg_input']};
            color: {colors['text']};
            border: 1px solid {colors['border_input']};
            border-radius: 5px;
            padding: 3px 6px;
            selection-background-color: {colors['accent']};
            selection-color: #ffffff;
        }}
        QSpinBox:hover, QDoubleSpinBox:hover {{
            background-color: {colors['bg_btn_hover']};
            border-color: {colors['border_input_focus']};
        }}
        QSpinBox:focus, QDoubleSpinBox:focus {{
            border: 1.5px solid {colors['border_input_focus']};
            background-color: {colors['bg_input_focus']};
        }}
        QSpinBox:disabled, QDoubleSpinBox:disabled {{
            background-color: {colors['bg_btn_pressed']};
            color: {colors['border_btn']};
            border-color: {colors['border_input']};
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 18px;
            border: none;
            border-left: 1px solid {colors['border_input']};
            border-bottom: 1px solid {colors['border_input']};
            border-top-right-radius: 5px;
            background-color: transparent;
        }}
        QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover {{
            background-color: {colors['bg_btn_hover']};
        }}
        QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed {{
            background-color: {colors['bg_btn_pressed']};
        }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 18px;
            border: none;
            border-left: 1px solid {colors['border_input']};
            border-top: 1px solid {colors['border_input']};
            border-bottom-right-radius: 5px;
            background-color: transparent;
        }}
        QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
            background-color: {colors['bg_btn_hover']};
        }}
        QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed {{
            background-color: {colors['bg_btn_pressed']};
        }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
            {_SPIN_UP_ICON_QSS}
            width: 8px;
            height: 5px;
        }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
            {_SPIN_DOWN_ICON_QSS}
            width: 8px;
            height: 5px;
        }}

        QSplitter::handle {{
            background-color: {colors['splitter']};
            margin: 1px;
            border-radius: 1px;
        }}
        QSplitter::handle:hover {{
            background-color: {colors['accent']};
        }}
        QSplitter::handle:pressed {{
            background-color: {colors['accent']};
        }}
        QSplitter::handle:horizontal {{
            width: 1px;
        }}
        QSplitter::handle:vertical {{
            height: 1px;
        }}

        /* QSlider - Minimalist Style */
        QSlider {{ background: transparent; }}
        QSlider::groove:horizontal {{ background: {colors['slider_groove']}; height: 4px; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background: {colors['accent']}; width: 4px; height: 12px; margin: -4px 0; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {colors['accent']}; border-radius: 2px; }}

        QSlider::groove:vertical {{ background: {colors['slider_groove']}; width: 4px; border-radius: 2px; }}
        QSlider::handle:vertical {{ background: {colors['accent']}; width: 12px; height: 4px; margin: 0 -4px; border-radius: 2px; }}
        QSlider::sub-page:vertical {{ background: {colors['accent']}; border-radius: 2px; }}

        
        /* QScrollBar - Minimalist Style */
        QScrollBar:vertical {{
            background: {colors['bg_scrollbar']};
            width: 8px;
            margin: 0px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical {{
            background: {colors['bg_scrollbar_handle']};
            min-height: 20px;
            border-radius: 4px;
            margin: 1px;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
            background: none;
        }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: none;
        }}
        QScrollBar:horizontal {{
            background: {colors['bg_scrollbar']};
            height: 8px;
            margin: 0px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: {colors['bg_scrollbar_handle']};
            min-width: 20px;
            border-radius: 4px;
            margin: 1px;
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            width: 0px;
            background: none;
        }}
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
            background: none;
        }}
        """
        self.setStyleSheet(base_qss)
        
        # Ensure child splitters inherit this style
        for splitter in self.findChildren(QSplitter):
            splitter.setStyleSheet(base_qss)

    def apply_table_styling(self, table_widget):
        """Apply table styling based on current theme."""
        is_light = self._get_current_theme().lower() == "light"
        if is_light:
            qss = """
            QTableWidget {
                background: transparent;
                gridline-color: rgba(195, 204, 223, 0.6);
                border: 1px solid #c3ccdf;
                border-radius: 5px;
                color: #2c3e50;
            }
            QTableWidget::item {
                background-color: rgba(255, 255, 255, 0.55);
                padding: 5px;
            }
            QTableWidget::item:selected {
                background: rgba(86, 138, 242, 0.15);
                color: #2c3e50;
            }
            QHeaderView::section {
                background: rgba(226, 233, 247, 0.9);
                color: #2c3e50;
                font-weight: bold;
                font-size: 14px;
                padding: 5px;
                border: none;
                border-bottom: 1px solid #c3ccdf;
                border-right: 1px solid #c3ccdf;
            }
            """
        else:
            qss = """
            QTableWidget {
                background: transparent;
                gridline-color: rgba(71, 85, 105, 0.5);
                border: 1px solid #3f444e;
                border-radius: 5px;
                color: #f8f8f2;
            }
            QTableWidget::item {
                background-color: rgba(30, 41, 59, 0.55);
                padding: 5px;
            }
            QTableWidget::item:selected {
                background: rgba(86, 138, 242, 0.3);
                color: #ffffff;
            }
            QHeaderView::section {
                background: rgba(35, 44, 71, 0.9);
                color: rgb(221, 230, 241);
                font-weight: bold;
                font-size: 14px;
                padding: 5px;
                border: none;
                border-bottom: 1px solid #3f444e;
                border-right: 1px solid #3f444e;
            }
            """
        table_widget.setStyleSheet(qss)
    
    def get_page_id(self) -> str:
        """Get page identifier"""
        return self.page_id
    
    def is_active(self) -> bool:
        """Check if page is currently active"""
        return self._is_active
    
    def is_initialized(self) -> bool:
        """Check if page is initialized"""
        return self._is_initialized
    
    def activate(self):
        """Activate the page - called when page becomes visible"""
        if not self._is_active:
            self._is_active = True
            self.on_activate()
            self.page_activated.emit(self.page_id)
    
    def deactivate(self):
        """Deactivate the page - called when page becomes hidden"""
        if self._is_active:
            self._is_active = False
            self.on_deactivate()
            self.page_deactivated.emit(self.page_id)
    
    def on_activate(self):
        """Called when page is activated - override in subclasses"""
        pass
    
    def on_deactivate(self):
        """Called when page is deactivated - override in subclasses"""
        pass
    
    def showEvent(self, event):
        """Handle show event"""
        super().showEvent(event)
        self.activate()
    
    def hideEvent(self, event):
        """Handle hide event"""
        super().hideEvent(event)
        self.deactivate()
    
    def __str__(self):
        return f"BasePage(id='{self.page_id}')"
    
    def __repr__(self):
        return self.__str__()

    # Information display methods
    _TOAST_STYLES = {
        "info":    {"dark": "#568af2", "light": "#3b82f6", "glyph": "i"},
        "success": {"dark": "#4CAF50", "light": "#2e7d32", "glyph": "✓"},
        "warning": {"dark": "#e5c07b", "light": "#b26a00", "glyph": "!"},
        "error":   {"dark": "#e06c75", "light": "#c62828", "glyph": "✕"},
    }

    def _show_notification(self, title: str, content: str, kind: str = "info",
                           duration: int = 2000):
        """Show a toast; used by show_info/show_success/show_warning/show_error."""
        if not hasattr(self, "_active_toasts"):
            self._active_toasts = []

        is_light = self._get_current_theme().lower() == "light"
        spec = self._TOAST_STYLES.get(kind, self._TOAST_STYLES["info"])
        accent = spec["dark"] if not is_light else spec["light"]
        bg = "#ffffff" if is_light else "#252a33"
        border = "rgba(0, 0, 0, 0.08)" if is_light else "rgba(255, 255, 255, 0.10)"
        text = "#2c3e50" if is_light else "#e8ecf0"
        muted = "#6b7280" if is_light else "#9aa3b0"

        toast = QWidget(self.window())
        toast.setWindowFlags(Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        toast.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        toast.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        outer = QVBoxLayout(toast)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("ToastCard")
        card.setMinimumWidth(300)
        card.setMaximumWidth(420)
        card.setStyleSheet(
            f"#ToastCard {{ background-color: {bg}; border: 1px solid {border}; "
            f"border-left: 3px solid {accent}; border-radius: 8px; }}"
        )
        outer.addWidget(card)

        row = QHBoxLayout(card)
        row.setContentsMargins(12, 10, 14, 10)
        row.setSpacing(10)

        badge = QLabel(spec["glyph"])
        badge.setFixedSize(20, 20)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"color: #ffffff; background-color: {accent}; border-radius: 10px; "
            "font-size: 12px; font-weight: 700;"
        )
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)

        if title:
            title_label = QLabel(title)
            title_label.setStyleSheet(
                f"color: {text}; background: transparent; border: none; "
                "font-size: 12px; font-weight: 600;"
            )
            text_layout.addWidget(title_label)

        if content:
            body = QLabel(content)
            body.setWordWrap(True)
            body.setMinimumWidth(230)
            body.setMaximumWidth(360)
            body.setStyleSheet(
                f"color: {muted if title else text}; background: transparent; "
                "border: none; font-size: 12px;"
            )
            text_layout.addWidget(body)

        row.addLayout(text_layout, 1)
        toast.adjustSize()

        effect = QGraphicsOpacityEffect(toast)
        toast.setGraphicsEffect(effect)
        fade_in = QPropertyAnimation(effect, b"opacity", toast)
        fade_in.setDuration(140)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._active_toasts.append(toast)
        toast.show()
        fade_in.start()
        self._reposition_toasts()

        def dismiss():
            if toast not in self._active_toasts:
                return
            fade_out = QPropertyAnimation(effect, b"opacity", toast)
            fade_out.setDuration(160)
            fade_out.setStartValue(effect.opacity())
            fade_out.setEndValue(0.0)
            fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
            fade_out.finished.connect(lambda: self._destroy_toast(toast))
            fade_out.start()
            toast._fade = fade_out

        QTimer.singleShot(duration, dismiss)
        return toast

    def _reposition_toasts(self):
        """Stack active toasts at the top-right of the window."""
        if not hasattr(self, "_active_toasts"):
            return
        main_window = self.window()
        if main_window is None:
            return
        rect = main_window.geometry()
        y = rect.top() + 48
        for toast in self._active_toasts:
            toast.adjustSize()
            toast.move(rect.right() - toast.width() - 24, y)
            y += toast.height() + 8

    def _destroy_toast(self, toast):
        if toast in getattr(self, "_active_toasts", []):
            self._active_toasts.remove(toast)
        toast.hide()
        toast.deleteLater()
        self._reposition_toasts()

    def show_info(self, title: str = "Info", content: str = "", duration: int = 2000):
        return self._show_notification(title, content, "info", duration)

    def show_success(self, title: str = "Success", content: str = "", duration: int = 2000):
        return self._show_notification(title, content, "success", duration)

    def show_warning(self, title: str = "Warning", content: str = "", duration: int = 3000):
        return self._show_notification(title, content, "warning", duration)

    def show_error(self, title: str = "Error", content: str = "", duration: int = 4000):
        return self._show_notification(title, content, "error", duration)
        
    def show_confirmation_dialog(self, title: str, content: str, is_warning: bool = False) -> bool:
        box = QMessageBox(self.window())
        box.setWindowTitle(title)
        box.setText(content)
        
        # Apply modern styling
        is_light = self._get_current_theme().lower() == "light"
        bg_color = "#f0f2f5" if is_light else "#282c34"
        text_color = "#2c3e50" if is_light else "#abb2bf"
        btn_bg = "#ffffff" if is_light else "#3f444e"
        btn_hover = "#e2e8f0" if is_light else "#4a505c"
        btn_border = "#cbd5e1" if is_light else "#1e2229"
        
        style = f"""
            QMessageBox {{
                background-color: {bg_color};
            }}
            QLabel {{
                color: {text_color};
                font-size: 14px;
                min-width: 300px;
            }}
            QPushButton {{
                background-color: {btn_bg};
                color: {text_color};
                border: 1px solid {btn_border};
                border-radius: 5px;
                padding: 6px 20px;
                min-width: 80px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {btn_hover};
            }}
        """
        box.setStyleSheet(style)
        
        # Disable standard icon
        box.setIcon(QMessageBox.Icon.NoIcon)
        
        # Customize buttons
        yes_btn = box.addButton("Yes", QMessageBox.ButtonRole.YesRole)
        no_btn = box.addButton("No", QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(yes_btn)
        
        # Add accent color to Yes button
        accent_bg = "#568af2" if not is_warning else "#e06c75"
        yes_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {accent_bg};
                color: white;
                border: none;
            }}
            QPushButton:hover {{
                background-color: {'#4d7ce6' if not is_warning else '#d95a63'};
            }}
        """)
        
        box.exec()
        return box.clickedButton() == yes_btn


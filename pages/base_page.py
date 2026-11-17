# -*- coding: utf-8 -*-

# Copyright (C) 2025  Qilang² <ximing766@gmail.com>

import tempfile
from pathlib import Path

from PySide6.QtCore import (
    Qt, Signal, QTimer, QSize, QEvent, QEasingCurve, QPropertyAnimation,
    QStandardPaths, QPoint,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QMessageBox, QSplitter, QLabel,
    QPushButton, QFrame, QGraphicsOpacityEffect, QComboBox,
    QDialog, QGraphicsDropShadowEffect, QScrollArea,
)
from PySide6.QtGui import (
    QFont, QColor, QIcon, QPainter, QPixmap, QPainterPath, QPen,
    QMouseEvent,
)

# QSS cannot draw a check mark or an arrow with plain border rules, so the
# glyphs are rendered once into the user cache directory and referenced by url().
_GLYPH_CACHE = {}


def _qss_glyph(kind: str, color: str) -> str:
    """Render a QSS glyph (check / dot / arrow_down / arrow_up) to a cached PNG."""
    key = (kind, color.lower())
    hit = _GLYPH_CACHE.get(key)
    if hit:
        return hit

    root = QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or tempfile.gettempdir()
    cache_dir = Path(root) / "app_template_qss"
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{kind}_{color.lstrip('#').lower()}.png"

    if not path.exists():
        if kind in ("arrow_down", "arrow_up"):
            pixmap = QPixmap(48, 30)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(color))
            shape = QPainterPath()
            if kind == "arrow_down":
                shape.moveTo(9, 10)
                shape.lineTo(39, 10)
                shape.lineTo(24, 23)
            else:
                shape.moveTo(9, 20)
                shape.lineTo(39, 20)
                shape.lineTo(24, 7)
            shape.closeSubpath()
            painter.drawPath(shape)
            painter.end()
        else:
            pixmap = QPixmap(64, 64)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            if kind == "dot":
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(color))
                painter.drawEllipse(22, 22, 20, 20)
            else:  # check
                painter.setPen(QPen(QColor(color), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.setBrush(Qt.NoBrush)
                shape = QPainterPath()
                shape.moveTo(15, 33)
                shape.lineTo(27, 45)
                shape.lineTo(49, 20)
                painter.drawPath(shape)
            painter.end()
        pixmap.save(str(path), "PNG")

    resolved = path.as_posix()
    _GLYPH_CACHE[key] = resolved
    return resolved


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
    
    def _font_settings(self):
        """Resolve (family, point size) from the window config, with safe defaults."""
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
        return str(font_family), font_size

    def apply_global_font(self):
        """Apply global font to this page and all its children"""
        font_family, font_size = self._font_settings()

        font = QFont(font_family, font_size)
        self.setFont(font)

        # Apply font to all children, including widgets created by custom pages.
        for child in self.findChildren(QWidget):
            child.setFont(font)

        # The style sheet carries the font too (item views, popups and delegates
        # are painted from QSS rules), so it has to be regenerated as well.
        self.apply_base_style(self._get_current_theme())
    
    def init_content(self):
        """Initialize page content - override in subclasses"""
        pass

    def apply_base_style(self, theme_name="dark"):
        """Apply base styles for common widgets based on theme"""
        # Determine if we should use light or dark theme
        is_light = theme_name.lower() == "light"
        font_family, font_size = self._font_settings()

        # Color definitions based on theme
        if is_light:
            colors = {
                "text": "#1f2733",
                "text_muted": "#6b7686",
                "text_disabled": "#a3adbd",
                "bg_input": "rgba(255, 255, 255, 0.92)",
                "border_input": "#b9c4d6",
                "border_input_focus": "#3f7ae8",
                "bg_input_focus": "#ffffff",
                "bg_checkbox": "#ffffff",
                "border_checkbox": "#9aa8c0",
                "bg_btn": "#d6e1f2",
                "bg_btn_hover": "#c4d4ec",
                "bg_btn_pressed": "#b2c6e4",
                "bg_btn_disabled": "#f0f2f6",
                "border_btn": "#91a4c2",
                "accent": "#3268c8",
                "accent_hover": "#2858ad",
                "accent_pressed": "#214b96",
                "accent2": "#8252bd",
                "accent2_hover": "#7142aa",
                "text_on_accent": "#ffffff",
                "bg_scrollbar": "#dfe5f0",
                "bg_scrollbar_handle": "#aab4c6",
                "splitter": "#c3ccdf",
                "slider_groove": "#d7dfec",
                "bg_group": "rgba(255, 255, 255, 0.62)",
                "bg_view": "rgba(255, 255, 255, 0.78)",
                "bg_view_alt": "rgba(226, 233, 247, 0.72)",
                "bg_header": "#e2e9f7",
                "grid": "#c8d2e2",
                "tooltip_bg": "#2b3242",
                "tooltip_text": "#f2f6ff",
            }
        else:
            colors = {
                "text": "#e8eef7",
                "text_muted": "#98a3b5",
                "text_disabled": "#5d6675",
                "bg_input": "rgba(30, 35, 44, 0.85)",
                "border_input": "#3d4757",
                "border_input_focus": "#5b8def",
                "bg_input_focus": "rgba(24, 29, 37, 0.95)",
                "bg_checkbox": "#242a34",
                "border_checkbox": "#7b879c",
                "bg_btn": "#46536a",
                "bg_btn_hover": "#586985",
                "bg_btn_pressed": "#39465c",
                "bg_btn_disabled": "#333a45",
                "border_btn": "#71819d",
                "accent": "#6d98f0",
                "accent_hover": "#83a9f5",
                "accent_pressed": "#5782df",
                "accent2": "#a579df",
                "accent2_hover": "#b68be9",
                "text_on_accent": "#ffffff",
                "bg_scrollbar": "#232830",
                "bg_scrollbar_handle": "#4a5568",
                "splitter": "#666c77",
                "slider_groove": "#333a46",
                "bg_group": "rgba(38, 44, 54, 0.62)",
                "bg_view": "rgba(32, 37, 46, 0.78)",
                "bg_view_alt": "rgba(45, 51, 62, 0.72)",
                "bg_header": "#2f3644",
                "grid": "#39424f",
                "tooltip_bg": "#11151c",
                "tooltip_text": "#e8eef7",
            }

        check_glyph = _qss_glyph("check", "#ffffff")
        dot_glyph = _qss_glyph("dot", "#ffffff")
        arrow_glyph = _qss_glyph("arrow_down", colors["text_muted"])
        arrow_up_glyph = _qss_glyph("arrow_up", colors["text_muted"])

        base_qss = f"""
        QWidget {{
            font-family: "{font_family}";
            font-size: {font_size}pt;
        }}
        QToolTip {{
            background-color: {colors['tooltip_bg']};
            color: {colors['tooltip_text']};
            border: 1px solid {colors['border_input']};
            border-radius: 4px;
            padding: 5px 8px;
        }}
        QLabel {{ color: {colors['text']}; background: transparent; }}
        QLabel:disabled {{ color: {colors['text_disabled']}; }}
        QComboBox, QLineEdit, QCheckBox, QPlainTextEdit {{ color: {colors['text']}; }}
        QLineEdit, QTextEdit, QPlainTextEdit {{ 
            background-color: {colors['bg_input']}; 
            border: 1px solid {colors['border_input']}; 
            border-radius: 4px; 
            padding: 4px 6px; 
            color: {colors['text']};
            selection-background-color: {colors['accent']};
            selection-color: {colors['text_on_accent']};
        }}
        QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
            border: 1px solid {colors['border_input_focus']};
            background-color: {colors['bg_input_focus']};
        }}
        QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled {{
            color: {colors['text_disabled']};
        }}

        /* Check boxes — the tick is a generated glyph, QSS cannot draw it. */
        QCheckBox {{ spacing: 7px; background: transparent; }}
        QCheckBox::indicator {{
            width: 16px;
            height: 16px;
            border-radius: 4px;
            border: 1px solid {colors['border_checkbox']};
            background-color: {colors['bg_checkbox']};
        }}
        QCheckBox::indicator:hover {{
            border: 1px solid {colors['accent']};
        }}
        QCheckBox::indicator:checked {{
            background-color: {colors['accent2']};
            border: 1px solid {colors['accent2']};
            image: url("{check_glyph}");
        }}
        QCheckBox::indicator:checked:hover {{
            background-color: {colors['accent2_hover']};
            border: 1px solid {colors['accent2_hover']};
        }}
        QCheckBox::indicator:disabled {{
            border: 1px solid {colors['border_input']};
            background-color: {colors['bg_btn_disabled']};
        }}
        QCheckBox:disabled {{ color: {colors['text_disabled']}; }}

        QPushButton {{ 
            background-color: {colors['bg_btn']}; 
            color: {colors['text']}; 
            border: 1px solid {colors['border_btn']};
            border-radius: 5px; 
            padding: 5px 15px;
            outline: none;
        }}
        QPushButton:focus {{ outline: none; }}
        QPushButton:hover {{ background-color: {colors['bg_btn_hover']}; border-color: {colors['accent']}; }}
        QPushButton:pressed {{ background-color: {colors['bg_btn_pressed']}; border-color: {colors['accent_pressed']}; }}
        QPushButton:checked {{ background-color: {colors['accent']}; color: {colors['text_on_accent']}; border-color: {colors['accent']}; }}
        QPushButton:checked:hover {{ background-color: {colors['accent_hover']}; }}
        QPushButton:disabled {{ background-color: {colors['bg_btn_disabled']}; color: {colors['text_disabled']}; border-color: {colors['border_input']}; }}
        QPushButton:flat {{ background: transparent; border: 1px solid {colors['border_btn']}; }}
        QPushButton:flat:hover {{ background-color: {colors['bg_btn_hover']}; }}
        QPushButton:default {{ border-color: {colors['accent']}; }}

        /* Combo boxes — keep a visible arrow and drop the old left indentation. */
        QComboBox {{
            background-color: {colors['bg_input_focus']};
            color: {colors['text']};
            border: 1px solid {colors['border_btn']};
            border-radius: 5px;
            padding: 4px 8px;
            padding-right: 24px;
            min-height: 18px;
        }}
        QComboBox:hover {{ border-color: {colors['accent']}; background-color: {colors['bg_btn_hover']}; }}
        QComboBox:focus {{ outline: none; }}
        QComboBox:on {{ background-color: {colors['bg_btn']}; border-color: {colors['accent']}; }}
        QComboBox:disabled {{ background-color: {colors['bg_btn_disabled']}; color: {colors['text_disabled']}; }}
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: center right;
            width: 20px;
            border: none;
            background: transparent;
        }}
        QComboBox::down-arrow {{
            image: url("{arrow_glyph}");
            width: 9px;
            height: 6px;
        }}
        QComboBox::down-arrow:disabled {{ image: none; }}
        QComboBox QLineEdit {{
            background: transparent;
            border: none;
            padding: 0 2px;
            margin: 0;
            font-family: "{font_family}";
            font-size: {font_size}pt;
        }}
        QComboBox QAbstractItemView {{
            background-color: {'#f5f7fb' if is_light else '#262c36'};
            color: {colors['text']};
            border: 1px solid {colors['border_input']};
            border-radius: 4px;
            padding: 2px;
            outline: 0;
            selection-background-color: {colors['accent']};
            selection-color: {colors['text_on_accent']};
        }}
        /* The popup is a separate top-level view: only ::item rules override the
           native Windows highlight, `selection-background-color` alone does not. */
        QComboBox QAbstractItemView::item {{
            min-height: 20px;
            padding: 3px 8px;
            border-radius: 3px;
            background: transparent;
            color: {colors['text']};
        }}
        QComboBox QAbstractItemView::item:hover {{
            background-color: {colors['bg_btn_hover']};
            color: {colors['text']};
        }}
        QComboBox QAbstractItemView::item:selected {{
            background-color: {colors['accent']};
            color: {colors['text_on_accent']};
        }}

        /* QGroupBox */
        QGroupBox {{
            background-color: {colors['bg_group']};
            border: 1px solid {colors['border_input']};
            border-radius: 6px;
            margin-top: 14px;
            padding: 12px 10px 8px 10px;
            color: {colors['text']};
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 10px;
            padding: 0 5px;
            color: {colors['text']};
            font-weight: bold;
        }}

        /* Spin boxes / date-time editors */
        QAbstractSpinBox, QSpinBox, QDoubleSpinBox,
        QDateEdit, QTimeEdit, QDateTimeEdit {{
            background-color: {colors['bg_input']};
            border: 1px solid {colors['border_input']};
            border-radius: 4px;
            padding: 3px 6px;
            color: {colors['text']};
            selection-background-color: {colors['accent']};
            selection-color: {colors['text_on_accent']};
        }}
        QAbstractSpinBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
        QDateEdit:focus, QTimeEdit:focus, QDateTimeEdit:focus {{
            border: 1.5px solid {colors['border_input_focus']};
            background-color: {colors['bg_input_focus']};
        }}
        QAbstractSpinBox::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 16px;
            background: transparent;
            border: none;
            border-left: 1px solid {colors['border_input']};
        }}
        QAbstractSpinBox::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 16px;
            background: transparent;
            border: none;
            border-left: 1px solid {colors['border_input']};
        }}
        QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{
            background-color: {colors['bg_btn_hover']};
        }}
        QAbstractSpinBox::up-arrow {{ image: url("{arrow_up_glyph}"); width: 8px; height: 5px; }}
        QAbstractSpinBox::down-arrow {{ image: url("{arrow_glyph}"); width: 8px; height: 5px; }}
        QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::down-arrow:disabled {{ image: none; }}

        /* Item views — transparent focus ring so a click leaves no outline. */
        QListWidget, QListView, QTreeWidget, QTreeView, QTableWidget, QTableView {{
            background-color: {colors['bg_view']};
            alternate-background-color: {colors['bg_view_alt']};
            border: 1px solid {colors['border_input']};
            border-radius: 5px;
            color: {colors['text']};
            font-family: "{font_family}";
            font-size: {font_size}pt;
            outline: 0;
            selection-background-color: {colors['accent']};
            selection-color: {colors['text_on_accent']};
        }}
        QListWidget::item, QListView::item, QTreeWidget::item, QTreeView::item {{
            color: {colors['text']};
            border: none;
            outline: 0;
            padding: 4px 6px;
        }}
        QListWidget::item:hover, QListView::item:hover,
        QTreeWidget::item:hover, QTreeView::item:hover {{
            background-color: {colors['bg_btn_hover']};
        }}
        QListWidget::item:selected, QListView::item:selected,
        QTreeWidget::item:selected, QTreeView::item:selected {{
            background-color: {colors['accent']};
            color: {colors['text_on_accent']};
        }}
        QListWidget::item:focus, QListView::item:focus,
        QTreeWidget::item:focus, QTreeView::item:focus,
        QTableWidget::item:focus, QTableView::item:focus {{ outline: none; border: none; }}
        QTableWidget {{ gridline-color: {colors['grid']}; alternate-background-color: {colors['bg_view_alt']}; }}
        QTableWidget::item, QTableView::item {{
            color: {colors['text']};
            border: none;
            outline: 0;
            padding: 4px 6px;
        }}
        QTableWidget::item:selected, QTableView::item:selected {{
            background-color: {colors['accent']};
            color: {colors['text_on_accent']};
        }}
        QHeaderView {{ background-color: transparent; font-family: "{font_family}"; font-size: {font_size}pt; }}
        QHeaderView::section {{
            background-color: {colors['bg_header']};
            color: {colors['text']};
            font-family: "{font_family}";
            font-size: {font_size}pt;
            font-weight: 600;
            padding: 4px 6px;
            border: none;
            border-right: 1px solid {colors['border_input']};
            border-bottom: 1px solid {colors['border_input']};
        }}
        QTableCornerButton::section {{
            background-color: {colors['bg_header']};
            border: none;
        }}

        /* Radio buttons */
        QRadioButton {{ color: {colors['text']}; spacing: 7px; background: transparent; }}
        QRadioButton::indicator {{
            width: 16px;
            height: 16px;
            border-radius: 9px;
            border: 1px solid {colors['border_checkbox']};
            background-color: {colors['bg_checkbox']};
        }}
        QRadioButton::indicator:hover {{
            border: 1px solid {colors['accent']};
        }}
        QRadioButton::indicator:checked {{
            background-color: {colors['accent2']};
            border: 1px solid {colors['accent2']};
            image: url("{dot_glyph}");
        }}
        QRadioButton::indicator:disabled {{
            border: 1px solid {colors['border_input']};
            background-color: {colors['bg_btn_disabled']};
        }}
        QRadioButton:disabled {{ color: {colors['text_disabled']}; }}

        /* Progress bars — slim purple track, text stays hidden on purpose */
        QProgressBar {{
            background-color: {colors['slider_groove']};
            border: none;
            border-radius: 3px;
            min-height: 6px;
            max-height: 6px;
            text-align: center;
            color: transparent;
        }}
        QProgressBar::chunk {{
            background-color: {colors['accent2']};
            border-radius: 3px;
        }}

        /* Scroll areas stay transparent so the window background reads through */
        QScrollArea {{ background: transparent; border: none; }}
        QScrollArea > QWidget > QWidget {{ background: transparent; }}
        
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
        QSlider::handle:horizontal {{ background: {colors['accent']}; width: 6px; height: 14px; margin: -5px 0; border-radius: 3px; }}
        QSlider::handle:horizontal:hover {{ background: {colors['accent_hover']}; }}
        QSlider::sub-page:horizontal {{ background: {colors['accent']}; border-radius: 2px; }}

        QSlider::groove:vertical {{ background: {colors['slider_groove']}; width: 4px; border-radius: 2px; }}
        QSlider::handle:vertical {{ background: {colors['accent']}; width: 14px; height: 6px; margin: 0 -5px; border-radius: 3px; }}
        QSlider::handle:vertical:hover {{ background: {colors['accent_hover']}; }}
        QSlider::sub-page:vertical {{ background: {colors['accent']}; border-radius: 2px; }}

        QDial {{ background: transparent; }}

        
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

        # The QComboBox popup is a separate top-level window; the page's
        # inherited stylesheet cannot reach it.  Stamp each combo's view()
        # directly so the dropdown colours match the rest of the page.
        popup_bg = '#f5f7fb' if is_light else '#262c36'
        combo_popup_qss = f"""
        QAbstractItemView {{
            background-color: {popup_bg};
            color: {colors['text']};
            border: 1px solid {colors['border_input']};
            border-radius: 4px;
            padding: 2px;
            outline: 0;
            selection-background-color: {colors['accent']};
            selection-color: {colors['text_on_accent']};
            font-family: "{font_family}";
            font-size: {font_size}pt;
        }}
        QAbstractItemView::item {{
            min-height: 22px;
            padding: 3px 8px;
            border-radius: 3px;
            background: transparent;
            color: {colors['text']};
        }}
        QAbstractItemView::item:hover {{
            background-color: {colors['bg_btn_hover']};
            color: {colors['text']};
        }}
        QAbstractItemView::item:selected {{
            background-color: {colors['accent']};
            color: {colors['text_on_accent']};
        }}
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
        """
        for combo in self.findChildren(QComboBox):
            combo.view().setStyleSheet(combo_popup_qss)

    def apply_table_styling(self, table_widget):
        """Apply the shared theme styling to a table without overriding app fonts."""
        table_widget.setAlternatingRowColors(True)
        table_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table_widget.setStyleSheet("")
    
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
        font_family, font_size = self._font_settings()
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
                font-family: "{font_family}";
                font-size: {font_size}pt;
                min-width: 300px;
            }}
            QPushButton {{
                background-color: {btn_bg};
                color: {text_color};
                font-family: "{font_family}";
                font-size: {font_size}pt;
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
                font-family: "{font_family}";
                font-size: {font_size}pt;
                border: none;
            }}
            QPushButton:hover {{
                background-color: {'#4d7ce6' if not is_warning else '#d95a63'};
            }}
        """)
        
        box.exec()
        return box.clickedButton() == yes_btn


# ── MyDialog ─────────────────────────────────────────────────────────────────

_DIALOG_THEMES = {
    False: {   # dark
        "card":          "#2b323b",
        "border":        "rgba(255,255,255,0.12)",
        "title_bg":      "#242b33",
        "title_border":  "rgba(255,255,255,0.08)",
        "text":          "#e8ecf0",
        "muted":         "#9aa3b0",
        "close_hover_bg":"rgba(255,255,255,0.10)",
        "close_hover_fg":"#e8ecf0",
        "shadow":        QColor(0, 0, 0, 160),
        "separator":     "rgba(255,255,255,0.08)",
    },
    True: {    # light
        "card":          "#ffffff",
        "border":        "rgba(0,0,0,0.10)",
        "title_bg":      "#f4f6f9",
        "title_border":  "rgba(0,0,0,0.07)",
        "text":          "#1f2733",
        "muted":         "#6b7686",
        "close_hover_bg":"rgba(0,0,0,0.07)",
        "close_hover_fg":"#1f2733",
        "shadow":        QColor(0, 0, 0, 60),
        "separator":     "rgba(0,0,0,0.07)",
    },
}

_DIALOG_SHADOW_MARGIN = 16


class MyDialog(QDialog):
    """Frameless, theme-aware base dialog.

    Sub-classes place their content in ``body_layout`` and call
    ``apply_theme(is_light)`` whenever the page theme changes.

    Example::

        class SettingsDialog(MyDialog):
            def __init__(self, parent=None):
                super().__init__("Settings", parent)
                self.body_layout.addWidget(QLabel("Hello"))

        # From inside a BasePage:
        dlg = SettingsDialog(self.window())
        dlg.apply_theme(self._get_current_theme() == "light")
        dlg.show_centered(self)
    """

    def __init__(self, title: str = "", parent=None, *,
                 width: int = 420, resizable: bool = False) -> None:
        super().__init__(parent)
        self._title_text  = title
        self._is_light    = False
        self._drag_offset: "QPoint | None" = None

        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(False)
        if resizable:
            self.setMinimumWidth(width)
        else:
            self.setFixedWidth(width)

        self._build_chrome()
        self.apply_theme(False)

    # ── chrome ────────────────────────────────────────────────────────────────

    def _build_chrome(self) -> None:
        """Build the outer shadow wrapper + card + title bar + body."""
        m = _DIALOG_SHADOW_MARGIN
        outer = QVBoxLayout(self)
        outer.setContentsMargins(m, m, m, m)
        outer.setSpacing(0)

        # Card frame (receives the drop-shadow effect)
        self._card = QFrame(self)
        self._card.setObjectName("MyDialog_card")
        outer.addWidget(self._card)

        self._shadow = QGraphicsDropShadowEffect(self._card)
        self._shadow.setBlurRadius(32)
        self._shadow.setOffset(0, 8)
        self._card.setGraphicsEffect(self._shadow)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # Title bar
        self._title_bar = QFrame(self._card)
        self._title_bar.setObjectName("MyDialog_title_bar")
        tb_layout = QHBoxLayout(self._title_bar)
        tb_layout.setContentsMargins(16, 0, 8, 0)
        tb_layout.setSpacing(8)

        self._title_lbl = QLabel(self._title_text, self._title_bar)
        self._title_lbl.setObjectName("MyDialog_title")
        tb_layout.addWidget(self._title_lbl)
        tb_layout.addStretch(1)

        self._close_btn = QPushButton("\u2715", self._title_bar)
        self._close_btn.setObjectName("MyDialog_close")
        self._close_btn.setFixedSize(28, 28)
        self._close_btn.setCursor(Qt.PointingHandCursor)
        self._close_btn.setToolTip("Close")
        self._close_btn.clicked.connect(self.close)
        tb_layout.addWidget(self._close_btn)

        card_layout.addWidget(self._title_bar)

        # Separator line between title bar and body
        sep = QFrame(self._card)
        sep.setObjectName("MyDialog_sep")
        sep.setFixedHeight(1)
        sep.setFrameShape(QFrame.NoFrame)
        card_layout.addWidget(sep)
        self._sep = sep

        # Body container — subclasses add widgets here
        body_wrapper = QWidget(self._card)
        body_wrapper.setObjectName("MyDialog_body")
        self._body_layout = QVBoxLayout(body_wrapper)
        self._body_layout.setContentsMargins(16, 14, 16, 16)
        self._body_layout.setSpacing(10)
        card_layout.addWidget(body_wrapper)

    @property
    def body_layout(self) -> QVBoxLayout:
        """The layout subclasses add content to."""
        return self._body_layout

    def set_title(self, text: str) -> None:
        self._title_text = text
        self._title_lbl.setText(text)

    # ── theme ─────────────────────────────────────────────────────────────────

    def apply_theme(self, is_light: bool) -> None:
        """Apply dark/light colour scheme.  Call again whenever the page theme changes."""
        self._is_light = bool(is_light)
        t = _DIALOG_THEMES[self._is_light]
        self._shadow.setColor(t["shadow"])

        self.setStyleSheet(f"""
            QDialog {{ background: transparent; }}

            #MyDialog_card {{
                background-color: {t['card']};
                border: 1px solid {t['border']};
                border-radius: 10px;
            }}
            #MyDialog_title_bar {{
                background-color: {t['title_bg']};
                border-top-left-radius: 10px;
                border-top-right-radius: 10px;
                border-bottom: 1px solid {t['title_border']};
                min-height: 42px;
                max-height: 42px;
            }}
            QLabel#MyDialog_title {{
                color: {t['text']};
                font-size: 14px;
                font-weight: 600;
                background: transparent;
            }}
            QPushButton#MyDialog_close {{
                background: transparent;
                border: none;
                border-radius: 6px;
                color: {t['muted']};
                font-size: 14px;
            }}
            QPushButton#MyDialog_close:hover {{
                background-color: {t['close_hover_bg']};
                color: {t['close_hover_fg']};
            }}
            #MyDialog_sep {{
                background-color: {t['separator']};
                border: none;
            }}
            #MyDialog_body {{
                background: transparent;
            }}
            #MyDialog_body QLabel {{
                color: {t['text']};
                background: transparent;
            }}
            #MyDialog_body QLabel:disabled {{
                color: {t['muted']};
            }}
        """)
        # Allow subclasses to react to theme changes
        self.on_theme_changed(self._is_light, t)

    def on_theme_changed(self, is_light: bool, colors: dict) -> None:
        """Override to apply additional theme-dependent styling to subclass widgets."""
        pass

    # ── positioning ───────────────────────────────────────────────────────────

    def show_centered(self, anchor: "QWidget | None" = None) -> None:
        """Show (or raise) the dialog centred over the main window."""
        if self.isVisible():
            self.raise_()
            self.activateWindow()
            return

        ref = anchor or self.parentWidget()
        window = ref.window() if ref is not None else None

        self.adjustSize()
        if window is not None:
            c = window.frameGeometry().center()
            pos = QPoint(c.x() - self.width() // 2,
                         c.y() - self.height() // 2)
        else:
            pos = QPoint(200, 200)

        screen = window.screen() if window is not None else self.screen()
        if screen is not None:
            ag = screen.availableGeometry()
            pos.setX(max(ag.left(), min(pos.x(), ag.right()  - self.width())))
            pos.setY(max(ag.top(),  min(pos.y(), ag.bottom() - self.height())))

        self.move(pos)
        self.show()
        # Re-apply theme after first polish so QSS takes effect immediately
        self.apply_theme(self._is_light)
        self.raise_()
        self.activateWindow()

    # ── drag to move ──────────────────────────────────────────────────────────

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            tb_rect = self._title_bar.geometry()
            if tb_rect.contains(event.position().toPoint()):
                self._drag_offset = (
                    event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                )
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    # ── Esc closes; Enter does not ────────────────────────────────────────────

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


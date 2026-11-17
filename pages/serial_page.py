# -*- coding: utf-8 -*-
"""UWB ranging console page.

Two boards share the same base firmware. This page configures each board with
its own COM port / baudrate and launches the matching NXP PnP script:

* board 1 -> ``DS-TWR_Unicast_Initiator.py``  (Initiator)
* board 2 -> ``DS-TWR_Unicast_Responser.py``  (Responder)

The raw UCI traffic can optionally be decoded through ``viki.pl`` (a per-board
"Viki" toggle) and is streamed into a live log. The bottom area can be switched
between the shared log and realtime radar target view.

Notes
-----
* ``PnP`` configures the board, starts ranging and exits after a few seconds.
  The firmware keeps ranging, so the serial port is free again immediately.
* ``Open`` only opens the port and prints what arrives; it never sends a UCI
  command, so it can watch a board that PnP already started.
* The scripts open the serial port themselves, so the page does not use
  :class:`SerialManager`; it drives :class:`UwbScriptRunner` child processes.
* The log shows the Initiator whenever it is busy, otherwise the Responder.
* Ports are enumerated off the GUI thread by :class:`PortScanner`.
"""

import os
import re

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QRadioButton, QStackedWidget, QTextBrowser, QVBoxLayout,
    QWidget,
)

from pages.base_page import BasePage
from plotting.uwb_radar import UwbRadarPanel
from serial_comm.port_scanner import PortScanner
from serial_comm.serial_config import COMMON_BAUDRATES
from serial_comm.uwb_script_runner import DEFAULT_BAUDRATE, UwbScriptRunner

REFRESH_INTERVAL_MS = 2000
MAX_LOG_BLOCKS = 5000

ROLE_ORDER = ("initiator", "responder")

# View selector order; the index is what QButtonGroup reports back.
VIEW_MODES = (("log", "Log"), ("radar", "Radar"), ("pdoa", "PDoA"))
ROLE_TITLE = {"initiator": "Initiator", "responder": "Responder"}
ROLE_DESC = {
    "initiator": "Initiator",
    "responder": "Responder",
}

# Theme tokens shared with the rest of the app.
CARD_COLORS = {
    False: {"bg": "rgba(40, 44, 52, 0.55)", "border": "rgba(255, 255, 255, 0.08)",
            "muted": "#9aa3b0", "log_text": "#c3ccdf", "text": "#e8ecf0"},
    True: {"bg": "rgba(255, 255, 255, 0.65)", "border": "rgba(0, 0, 0, 0.08)",
           "muted": "#6b7280", "log_text": "#2c3e50", "text": "#2c3e50"},
}
STATUS_COLORS = {
    False: {"on": "#4CAF50", "off": "#9aa3b0", "error": "#e06c75", "warn": "#e5c07b"},
    True: {"on": "#2e7d32", "off": "#7f8794", "error": "#c62828", "warn": "#b26a00"},
}

_CHEVRON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "images", "svg_icons", "icon_chevron_down.svg",
).replace("\\", "/")


def _port_sort_key(name: str):
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", name)]


# ----------------------------------------------------------------------
# Board configuration card
# ----------------------------------------------------------------------

class BoardCard(QFrame):
    """One board's configuration row (port, baud, viki and actions)."""

    range_toggle = Signal(str, str, int, bool)      # role, port, baud, viki
    range_stop = Signal(str)                        # role
    monitor_toggle = Signal(str, str, int, bool)
    monitor_stop = Signal(str)                      # role

    def __init__(self, role: str, is_light: bool = False, parent=None):
        super().__init__(parent)
        self.role = role
        self._is_light = is_light
        self._mode = None
        self._status = "Idle"

        self.setObjectName(f"board_card_{role}")
        self.setFrameShape(QFrame.NoFrame)
        self._build_ui()
        self.apply_theme(is_light)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(14)

        self.status_dot = QLabel("\u25cf")
        self.status_dot.setFixedWidth(14)
        self.status_dot.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_dot)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)

        self.title_label = QLabel(ROLE_TITLE[self.role])
        self.title_label.setStyleSheet(
            "font-size: 14px; font-weight: 600; background: transparent;"
        )
        text_layout.addWidget(self.title_label)

        self.desc_label = QLabel(ROLE_DESC[self.role])
        self.desc_label.setStyleSheet("font-size: 11px; background: transparent;")
        text_layout.addWidget(self.desc_label)

        layout.addLayout(text_layout, 1)

        # Keep connection controls on one baseline with the action buttons.
        self.port_combo = QComboBox()
        self.port_combo.setFixedWidth(150)
        self.port_combo.setMinimumHeight(32)
        self.port_combo.setToolTip("Serial port for this board")
        self.port_combo.currentIndexChanged.connect(self._update_action_state)
        layout.addWidget(self.port_combo, 0, Qt.AlignVCenter)

        # Baudrate selector (editable so an unusual rate can be typed in)
        self.baud_combo = QComboBox()
        self.baud_combo.setEditable(True)
        self.baud_combo.setFixedWidth(112)
        self.baud_combo.setMinimumHeight(32)
        self.baud_combo.setValidator(QIntValidator(50, 4000000, self.baud_combo))
        self.baud_combo.lineEdit().setAlignment(Qt.AlignCenter)
        self.baud_combo.lineEdit().setStyleSheet(
            "background: transparent; border: none; selection-background-color: transparent;"
        )
        self.baud_combo.setStyleSheet(
            "QComboBox { padding-left: 4px; padding-right: 4px; }"
            "QComboBox::drop-down { border: none; width: 20px; }"
            f"QComboBox::down-arrow {{ image: url('{_CHEVRON_PATH}'); width: 10px; height: 6px; "
            "margin-right: 4px; }"
        )
        for baud in COMMON_BAUDRATES:
            self.baud_combo.addItem(str(baud), baud)
        self.baud_combo.setEditText(str(DEFAULT_BAUDRATE))
        self.baud_combo.setToolTip("Baudrate (the PnP scripts default to 460800)")
        layout.addWidget(self.baud_combo, 0, Qt.AlignVCenter)

        # Viki decoder toggle
        self.viki_check = QCheckBox("Viki")
        self.viki_check.setCursor(Qt.PointingHandCursor)
        # Decoding is what the Radar and PDoA views consume, so it is on by
        # default; the raw hex log is still available by clearing the box.
        self.viki_check.setChecked(True)
        self.viki_check.setToolTip(
            "Decode the raw UCI traffic through viki.pl.\n"
            "Off keeps the plain raw log."
        )
        viki_box = QVBoxLayout()
        viki_box.setContentsMargins(0, 0, 0, 0)
        viki_box.setSpacing(2)
        viki_box.addStretch()
        viki_box.addWidget(self.viki_check)
        viki_box.addStretch()
        layout.addLayout(viki_box)

        # Open watches the port only; PnP configures the board and ranges.
        self.action_btn = QPushButton("Open")
        self.action_btn.setFixedWidth(84)
        self.action_btn.setMinimumHeight(32)
        self.action_btn.setCursor(Qt.PointingHandCursor)
        self.action_btn.setEnabled(False)
        self.action_btn.setToolTip(
            "Open the port and stream its log without sending any UCI command"
        )
        self.action_btn.clicked.connect(self._on_action_clicked)

        self.configure_btn = QPushButton("PnP")
        self.configure_btn.setFixedWidth(72)
        self.configure_btn.setMinimumHeight(32)
        self.configure_btn.setCursor(Qt.PointingHandCursor)
        self.configure_btn.setEnabled(False)
        self.configure_btn.setToolTip(
            "Configure the board and start ranging (click again to stop)"
        )
        self.configure_btn.clicked.connect(self._on_configure_clicked)

        action_box = QHBoxLayout()
        action_box.setContentsMargins(0, 0, 0, 0)
        action_box.setSpacing(6)
        action_box.addWidget(self.action_btn)
        action_box.addWidget(self.configure_btn)
        layout.addLayout(action_box)

    @staticmethod
    def _captioned(caption: str, widget: QWidget) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        label = QLabel(caption)
        label.setStyleSheet("font-size: 10px; background: transparent;")
        box.addWidget(label)
        box.addWidget(widget)
        return box

    # ------------------------------------------------------------------
    # Ports
    # ------------------------------------------------------------------

    def set_ports(self, ports):
        """Refresh the COM list, preserving the current selection."""
        current = self.port_combo.currentData()
        devices = [d for d, _ in ports]
        desc_map = dict(ports)

        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        self.port_combo.addItem("Select port", "")
        for device in sorted(devices, key=_port_sort_key):
            self.port_combo.addItem(device, device)
            idx = self.port_combo.count() - 1
            self.port_combo.setItemData(idx, desc_map.get(device, ""), Qt.ToolTipRole)

        if current and current in devices:
            pos = self.port_combo.findData(current)
            if pos >= 0:
                self.port_combo.setCurrentIndex(pos)
        self.port_combo.blockSignals(False)
        self._update_action_state()

    def set_selected_port(self, device: str):
        pos = self.port_combo.findData(device)
        if pos >= 0:
            self.port_combo.setCurrentIndex(pos)

    def current_port(self) -> str:
        return self.port_combo.currentData() or ""

    def current_baud(self) -> int:
        try:
            value = int(self.baud_combo.currentText().strip())
            if 50 <= value <= 4000000:
                return value
        except (TypeError, ValueError):
            pass
        return DEFAULT_BAUDRATE

    def viki_enabled(self) -> bool:
        return self.viki_check.isChecked()

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def set_mode(self, mode):
        """Reflect the running mode: ``None``, ``"range"`` or ``"monitor"``."""
        self._mode = mode
        self.port_combo.setEnabled(mode is None)
        self.baud_combo.setEnabled(mode is None)
        self.viki_check.setEnabled(mode is None)
        self.action_btn.setText("Close" if mode == "monitor" else "Open")
        self.configure_btn.setText("Stop" if mode == "range" else "PnP")
        self.action_btn.setToolTip(
            "Close the log stream" if mode == "monitor"
            else "Open the port and stream its log without sending any UCI command"
        )
        self.configure_btn.setToolTip(
            "Stop the ranging session" if mode == "range"
            else "Configure the board and start ranging (click again to stop)"
        )
        self._update_action_state()
        self._refresh_dot()

    def _update_action_state(self):
        has_port = bool(self.current_port())
        if self._mode == "monitor":
            self.action_btn.setEnabled(True)
            self.configure_btn.setEnabled(False)
        elif self._mode == "range":
            self.action_btn.setEnabled(False)
            self.configure_btn.setEnabled(True)
        else:
            self.action_btn.setEnabled(has_port)
            self.configure_btn.setEnabled(has_port)

    def set_other_configuring(self, is_configuring: bool):
        """Disable PnP button if the other board is configuring."""
        if self._mode is None:
            self.configure_btn.setEnabled(not is_configuring and bool(self.current_port()))
            if is_configuring:
                self.configure_btn.setToolTip(
                    "Wait for the other board to finish configuring"
                )
            else:
                self.configure_btn.setToolTip(
                    "Configure the board and start ranging (click again to stop)"
                )

    def set_status_text(self, text: str):
        """Set the dot's status caption (e.g. Running / Idle / Error)."""
        self._status = text
        self._refresh_dot()

    def _on_action_clicked(self):
        if self._mode == "monitor":
            self.monitor_stop.emit(self.role)
            return
        self.monitor_toggle.emit(
            self.role, self.current_port(), self.current_baud(), self.viki_enabled()
        )

    def _on_configure_clicked(self):
        if self._mode == "range":
            self.range_stop.emit(self.role)
            return
        self.range_toggle.emit(
            self.role, self.current_port(), self.current_baud(), self.viki_enabled()
        )

    def _refresh_dot(self):
        colors = STATUS_COLORS[self._is_light]
        if self._mode:
            color = colors["on"]
        elif self._status == "Error":
            color = colors["error"]
        else:
            color = colors["off"]
        if self._mode == "range":
            tooltip = "Ranging"
        elif self._mode == "monitor":
            tooltip = "Watching the log"
        else:
            tooltip = self._status
        self.status_dot.setStyleSheet(f"color: {color}; background: transparent;")
        self.status_dot.setToolTip(tooltip)

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------

    def apply_theme(self, is_light: bool):
        self._is_light = is_light
        colors = CARD_COLORS[is_light]
        self.setStyleSheet(
            f"#board_card_{self.role} {{ background-color: {colors['bg']}; "
            f"border: 1px solid {colors['border']}; border-radius: 10px; }}"
        )
        self.desc_label.setStyleSheet(
            f"font-size: 11px; color: {colors['muted']}; background: transparent;"
        )
        self.title_label.setStyleSheet(
            f"font-size: 14px; font-weight: 600; color: {colors['text']}; "
            "background: transparent;"
        )
        self._refresh_dot()


# ----------------------------------------------------------------------
# Radar view
# ----------------------------------------------------------------------

# ----------------------------------------------------------------------
# Page
# ----------------------------------------------------------------------

class SerialPage(BasePage):
    """Two-board UWB ranging control page."""

    def __init__(self, parent=None):
        # State needed while init_content() builds the widgets.
        self._cards = {}
        self._runners = {}      # PnP: configure + start ranging, then exit by itself
        self._monitors = {}     # Open: passive serial log only
        self._mode = {role: None for role in ROLE_ORDER}
        self._view_mode = "log"  # "log", "radar", or "pdoa"
        self._config_collapsed = False
        self._active_role = None
        self._help_dialog = None
        # One-click Config flow: remaining steps as (role, mode) pairs.
        self._config_seq = []
        self._config_running = False
        # Last port list seen by the scanner, so an unchanged list costs nothing.
        self._port_signature = None

        super().__init__("serial", parent)

        # Background port enumeration.
        self._scanner = PortScanner(REFRESH_INTERVAL_MS, self)
        self._scanner.ports_found.connect(self._on_ports_found)
        self._scanner.scan_failed.connect(self._on_scan_failed)

        self._init_runners()

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._shutdown_runners)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def init_content(self):
        container = QVBoxLayout()
        container.setContentsMargins(4, 12, 4, 12)
        container.setSpacing(10)

        container.addWidget(self._build_header())

        self._config_panel = self._build_config_panel()
        container.addWidget(self._config_panel)

        self._bottom = self._build_bottom()
        container.addWidget(self._bottom, 1)   # log / radar fills the remaining space

        self.layout.addLayout(container)

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("serial_header")
        header.setStyleSheet("#serial_header { background: transparent; }")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._title = QLabel("UWB Demo Page")
        self._title.setStyleSheet(
            "font-size: 18px; font-weight: 600; background: transparent;"
        )
        layout.addWidget(self._title)
        layout.addStretch()

        self.config_btn = QPushButton("Wired")
        self.config_btn.setFixedWidth(90)
        self.config_btn.setMinimumHeight(32)
        self.config_btn.setCursor(Qt.PointingHandCursor)
        self.config_btn.setToolTip(
            "One-click setup: Initiator PnP, then Responder PnP, then open the "
            "Initiator log and switch to the Radar view"
        )
        self.config_btn.clicked.connect(self._on_config_clicked)
        layout.addWidget(self.config_btn)

        self.wireless_btn = QPushButton("Wireless")
        self.wireless_btn.setFixedWidth(90)
        self.wireless_btn.setMinimumHeight(32)
        self.wireless_btn.setCursor(Qt.PointingHandCursor)
        self.wireless_btn.setToolTip(
            "One-click setup (wireless responder): Initiator PnP only, "
            "then open the Initiator log and switch to the Radar view"
        )
        self.wireless_btn.clicked.connect(self._on_wireless_clicked)
        layout.addWidget(self.wireless_btn)

        self.collapse_btn = QPushButton("\u25b2")
        self.collapse_btn.setFixedWidth(40)
        self.collapse_btn.setMinimumHeight(32)
        self.collapse_btn.setCursor(Qt.PointingHandCursor)
        self.collapse_btn.setToolTip("Collapse / expand board configuration")
        self.collapse_btn.clicked.connect(self._toggle_config)
        

        self.help_btn = QPushButton("Help")
        self.help_btn.setFixedWidth(70)
        self.help_btn.setMinimumHeight(32)
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.setToolTip("Open the UWB ranging quick guide")
        self.help_btn.clicked.connect(self._show_help)

        layout.addWidget(self.help_btn)
        layout.addWidget(self.collapse_btn)

        # View mode selector: three radio buttons acting as a segmented control
        self.view_group = QButtonGroup(self)
        self.view_group.setExclusive(True)
        self.view_buttons = {}
        view_box = QWidget()
        view_layout = QHBoxLayout(view_box)
        view_layout.setContentsMargins(0, 0, 0, 0)
        view_layout.setSpacing(2)
        for index, (key, label) in enumerate(VIEW_MODES):
            button = QRadioButton(label)
            button.setObjectName("view_radio")
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumHeight(32)
            button.setToolTip(f"Show the {label} view")
            button.setProperty("viewKey", key)
            self.view_group.addButton(button, index)
            view_layout.addWidget(button)
            self.view_buttons[key] = button
        self.view_buttons["log"].setChecked(True)
        self.view_group.idClicked.connect(self._on_view_changed)
        layout.addWidget(view_box)

        return header

    def _build_config_panel(self) -> QWidget:
        is_light = self._get_current_theme().lower() == "light"
        panel = QFrame()
        panel.setObjectName("config_panel")
        panel.setStyleSheet("#config_panel { background: transparent; }")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        for role in ROLE_ORDER:
            card = BoardCard(role, is_light, panel)
            card.range_toggle.connect(self._toggle_range)
            card.monitor_toggle.connect(self._toggle_monitor)
            card.range_stop.connect(self._stop_range)
            card.monitor_stop.connect(self._stop_monitor)
            self._cards[role] = card
            layout.addWidget(card)

        return panel

    def _build_bottom(self) -> QWidget:
        card = QFrame()
        card.setObjectName("output_card")
        self._output_card = card
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(8)

        self._output_title = QLabel("Log")
        self._source_label = QLabel("No board open")
        self._source_label.setObjectName("serial_source")
        self._source_label.setStyleSheet("font-size: 11px; background: transparent;")
        toolbar.addWidget(self._output_title)
        toolbar.addWidget(self._source_label)
        self._output_title.setStyleSheet(
            "font-size: 12px; font-weight: 600; background: transparent;"
        )
        toolbar.addStretch()

        self.autoscroll_check = QCheckBox("Auto")
        self.autoscroll_check.setChecked(True)
        self.autoscroll_check.setCursor(Qt.PointingHandCursor)
        self.autoscroll_check.setToolTip("Keep the log pinned to the newest line")
        toolbar.addWidget(self.autoscroll_check)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setFixedWidth(70)
        self.clear_btn.setMinimumHeight(28)
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.clicked.connect(self._clear_output)
        toolbar.addWidget(self.clear_btn)

        layout.addLayout(toolbar)

        self._stack = QStackedWidget()
        self._console = QPlainTextEdit()
        self._console.setObjectName("serial_console")
        self._console.setReadOnly(True)
        self._console.setMaximumBlockCount(MAX_LOG_BLOCKS)
        self._console.setFrameShape(QFrame.NoFrame)
        self._console.setPlaceholderText(
            "Open either board to stream its serial log here."
        )
        self._radar_panel = UwbRadarPanel(
            self._get_current_theme().lower() == "light", card
        )

        # Import PDoA plot
        from plotting.pdoa_plot import PDoAPlotPanel
        self._pdoa_panel = PDoAPlotPanel(
            self._get_current_theme().lower() == "light", card
        )

        self._stack.addWidget(self._console)
        self._stack.addWidget(self._radar_panel)
        self._stack.addWidget(self._pdoa_panel)
        self._stack.setCurrentWidget(self._console)
        layout.addWidget(self._stack, 1)

        return card

    # ------------------------------------------------------------------
    # Style
    # ------------------------------------------------------------------

    def apply_base_style(self, theme_name="dark"):
        super().apply_base_style(theme_name)
        is_light = theme_name.lower() == "light"
        colors = CARD_COLORS[is_light]

        if hasattr(self, "_title"):
            self._title.setStyleSheet(
                f"font-size: 18px; font-weight: 600; color: {colors['text']}; "
                "background: transparent;"
            )
        if hasattr(self, "_output_title"):
            self._output_title.setStyleSheet(
                f"font-size: 12px; font-weight: 600; color: {colors['muted']}; "
                "background: transparent;"
            )
        if hasattr(self, "_source_label"):
            self._source_label.setStyleSheet(
                f"font-size: 11px; color: {colors['muted']}; background: transparent;"
            )
        if hasattr(self, "_output_card"):
            self._output_card.setStyleSheet(
                f"#output_card {{ background-color: {colors['bg']}; "
                f"border: 1px solid {colors['border']}; border-radius: 10px; }}"
            )
        self.setStyleSheet(self.styleSheet() + f"""
            QPushButton {{
                background-color: {'#48515e' if not is_light else '#ffffff'};
                color: {colors['text']};
                border: none;
                border-radius: 5px;
                padding: 5px 11px;
            }}
            QPushButton:hover {{
                background-color: {'#5a6675' if not is_light else '#f5f6f9'};
            }}
            QPushButton:pressed {{
                background-color: {'#343c47' if not is_light else '#e2e9f7'};
            }}
            QPushButton:disabled {{
                color: {'#87919d' if not is_light else '#9aa3ad'};
                background-color: {'#303740' if not is_light else '#eceff2'};
            }}
            /* View selector: plain radio buttons, only the indicator is drawn -
               no button frame, the ring carries the state. */
            QRadioButton#view_radio {{
                background: transparent;
                border: none;
                color: {colors['muted']};
                padding: 2px 6px;
                font-size: 12px;
            }}
            QRadioButton#view_radio:hover {{
                color: {colors['text']};
            }}
            QRadioButton#view_radio:checked {{
                color: {colors['text']};
                font-weight: 600;
            }}
            QRadioButton#view_radio::indicator {{
                width: 12px;
                height: 12px;
                border-radius: 7px;
                border: 2px solid {'#9aa3b0' if not is_light else '#b6bfc8'};
                background: transparent;
            }}
            QRadioButton#view_radio::indicator:hover {{
                border: 2px solid {'#c2ccd6' if not is_light else '#8e99a4'};
            }}
            QRadioButton#view_radio::indicator:checked {{
                border: 2px solid {'#3f7fd6' if not is_light else '#368cff'};
                background: {'#3f7fd6' if not is_light else '#368cff'};
            }}
        """)
        if hasattr(self, "_console"):
            self._console.setStyleSheet(
                f"QPlainTextEdit {{ background-color: {colors['bg']}; "
                f"border: 1px solid {colors['border']}; border-radius: 8px; "
                f"color: {colors['log_text']}; padding: 8px; "
                "selection-background-color: #568af2; }"
            )
        for card in self._cards.values():
            card.apply_theme(is_light)
        if hasattr(self, "_radar_panel"):
            self._radar_panel.apply_theme(is_light)
        if hasattr(self, "_pdoa_panel"):
            self._pdoa_panel.apply_theme(is_light)
        if self._help_dialog is not None:
            self._style_help_dialog(is_light)

    def _style_help_dialog(self, is_light=None):
        if self._help_dialog is None:
            return
        if is_light is None:
            is_light = self._get_current_theme().lower() == "light"
        if is_light:
            bg, text, muted, border = "#f7f8fa", "#2c3e50", "#5f6b76", "#d5dbe2"
        else:
            bg, text, muted, border = "#282c34", "#e8ecf0", "#aeb8c2", "#454c56"
        self._help_dialog.setFont(self.font())
        self._help_dialog.setStyleSheet(
            f"QDialog {{ background-color: {bg}; color: {text}; }}"
            f"QTextBrowser {{ background-color: {bg}; color: {text}; "
            f"border: 1px solid {border}; border-radius: 5px; padding: 8px; }}"
            f"QDialogButtonBox QPushButton {{ color: {text}; border: 1px solid {border}; "
            "border-radius: 4px; padding: 5px 16px; }"
            f"QDialogButtonBox QPushButton:hover {{ background: {border}; }}"
            f"QLabel {{ color: {muted}; }}"
        )

    def _show_help(self):
        if self._help_dialog is not None:
            self._help_dialog.show()
            self._help_dialog.raise_()
            self._help_dialog.activateWindow()
            return

        dialog = QDialog(self.window())
        dialog.setWindowTitle("UWB Ranging Help")
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.setMinimumSize(460, 340)
        dialog.resize(520, 420)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(14, 14, 14, 10)
        layout.setSpacing(10)

        browser = QTextBrowser(dialog)
        browser.setOpenExternalLinks(False)
        browser.setHtml(
            "<h3>UWB Ranging Quick Guide</h3>"
            "<p><b>1. Select a port</b><br>Choose the board COM port and baud rate(460800). "
            "Keep the two boards on different ports.</p>"
            "<p><b>2. PnP</b><br>Configures the board and starts ranging. The console "
            "closes automatically after setup; the board keeps ranging.</p>"
            "<p><b>3. Open</b><br>Only listens to the selected port and displays incoming "
            "log data.</p>"
            "<p><b>4. View selector</b><br>Choose <b>Log</b>, <b>Radar</b> or <b>PDoA</b>.</p>"
            "<p><b>5. Quick start</b><br>"
            "<b>Wired</b> — PnP both Initiator and Responder, then open the Initiator log.<br>"
            "<b>Wireless</b> — PnP Initiator only (Responder is a wireless device).<br>"
            "<b>Clear</b> — resets the active view.<br>"
            "<b>Auto</b> — keeps the log pinned to the newest line.<br>"
            "<b>Viki</b> — decodes raw UCI traffic (required for Radar and PDoA views).<br>"
            "<b>▲ / ▼</b> — collapses or expands the board configuration panel.</p>"
        )
        layout.addWidget(browser, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close, parent=dialog)
        buttons.rejected.connect(dialog.close)
        layout.addWidget(buttons)
        self._help_dialog = dialog
        dialog.destroyed.connect(
            lambda _object=None: setattr(self, "_help_dialog", None)
        )
        self._style_help_dialog()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    # ------------------------------------------------------------------
    # Runners
    # ------------------------------------------------------------------

    def _init_runners(self):
        for role in ROLE_ORDER:
            for mode, store in (
                (UwbScriptRunner.MODE_RANGE, self._runners),
                (UwbScriptRunner.MODE_MONITOR, self._monitors),
            ):
                runner = UwbScriptRunner(role, self, mode=mode)
                runner.line_received.connect(self._on_runner_line)
                runner.started.connect(
                    lambda r, m=mode: self._on_session_started(m, r)
                )
                runner.stopped.connect(
                    lambda r, c, m=mode: self._on_session_stopped(m, r, c)
                )
                runner.failed.connect(
                    lambda r, msg, m=mode: self._on_session_failed(m, r, msg)
                )
                store[role] = runner

    # ------------------------------------------------------------------
    # Session control
    # ------------------------------------------------------------------

    @Slot(str, str, int, bool)
    def _toggle_range(self, role: str, port: str, baud: int, viki: bool):
        if self._mode[role] == "range":
            self._stop_session(role, "range")
            return
        self._start_session(role, "range", port, baud, viki)

    @Slot(str, str, int, bool)
    def _toggle_monitor(self, role: str, port: str, baud: int, viki: bool):
        if self._mode[role] == "monitor":
            self._stop_session(role, "monitor")
            return
        self._start_session(role, "monitor", port, baud, viki)

    @Slot(str)
    def _stop_range(self, role: str):
        self._stop_session(role, "range")

    @Slot(str)
    def _stop_monitor(self, role: str):
        self._stop_session(role, "monitor")

    def _runner_for(self, role: str, mode: str) -> UwbScriptRunner:
        return (self._runners if mode == "range" else self._monitors)[role]

    def _start_session(self, role: str, mode: str, port: str, baud: int, viki: bool):
        if not port:
            self.show_warning("Board", "Select a serial port first.")
            return
        if self._mode[role] is not None:
            return

        other = "responder" if role == "initiator" else "initiator"
        if self._mode[other] and self._cards[other].current_port() == port:
            self.show_error(
                "Board", f"{port} is already used by the {ROLE_TITLE[other]}."
            )
            return

        ok, error = self._runner_for(role, mode).start(port, baud, viki)
        if not ok:
            self.show_error("Board", error or "Failed to start the board session.")
            return

        self._mode[role] = mode
        self._cards[role].set_mode(mode)
        self._cards[role].set_status_text("Ranging" if mode == "range" else "Watching")

        # If starting PnP (range) mode, disable the other board's PnP button
        if mode == "range":
            other_card = self._cards[other]
            other_card.set_other_configuring(True)

        suffix = " via viki" if viki else " (raw)"
        action = "ranging started" if mode == "range" else "log opened"
        self._show_log_view()
        # Switch the log source first: that call clears the console, so the
        # header line has to be appended afterwards to survive.
        self._refresh_active_log()
        self._append(
            role,
            f"=== {ROLE_TITLE[role]} {action} on {port} @ {baud}{suffix} ===",
        )

    def _stop_session(self, role: str, mode: str):
        if self._mode[role] != mode:
            return
        label = "ranging" if mode == "range" else "log"
        self._append(role, f"=== stopping {ROLE_TITLE[role]} {label} ... ===")
        self._runner_for(role, mode).stop()

    @Slot(str, str)
    def _on_session_started(self, mode: str, role: str):
        self._mode[role] = mode
        self._cards[role].set_mode(mode)

    @Slot(str, str, int)
    def _on_session_stopped(self, mode: str, role: str, exit_code: int):
        label = "ranging" if mode == "range" else "log"
        # Append while the board is still the active source, then release it.
        self._append(
            role, f"=== {ROLE_TITLE[role]} {label} stopped (exit code {exit_code}) ==="
        )
        if mode == "range" and exit_code == 0 and not self._config_running:
            self._append(
                role,
                "=== board keeps ranging - click Open to watch its log ===",
            )
        self._mode[role] = None
        card = self._cards[role]
        card.set_mode(None)
        card.set_status_text("Idle" if exit_code == 0 else "Error")

        # If PnP (range) mode stopped, re-enable the other board's PnP button
        if mode == "range":
            other = "responder" if role == "initiator" else "initiator"
            other_card = self._cards[other]
            other_card.set_other_configuring(False)

        self._refresh_active_log()

        if self._config_running and mode == "range":
            if exit_code == 0:
                self._advance_config_seq()
            else:
                self._abort_config_seq()

    @Slot(str, str, str)
    def _on_session_failed(self, mode: str, role: str, message: str):
        self._append(role, f"(!) {message}")
        self._mode[role] = None
        card = self._cards[role]
        card.set_mode(None)
        card.set_status_text("Error")

        # If PnP (range) mode failed, re-enable the other board's PnP button
        if mode == "range":
            other = "responder" if role == "initiator" else "initiator"
            other_card = self._cards[other]
            other_card.set_other_configuring(False)

        self.show_error("Board", f"{ROLE_TITLE[role]}: {message}")
        self._refresh_active_log()

        if self._config_running and mode == "range":
            self._abort_config_seq()

    @Slot(str, str)
    def _on_runner_line(self, role: str, text: str):
        if role != self._primary_role():
            return
        self._append(role, text)
        self._radar_panel.feed(text)
        self._pdoa_panel.feed(text)

    def _primary_role(self):
        for role in ROLE_ORDER:
            if self._mode[role]:
                return role
        return None

    def _shutdown_runners(self):
        for runner in (*self._runners.values(), *self._monitors.values()):
            try:
                runner.dispose()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Log helpers
    # ------------------------------------------------------------------

    def _append(self, role: str, text: str):
        if not text or role != self._primary_role():
            return
        scrollbar = self._console.verticalScrollBar()
        at_bottom = scrollbar.value() >= scrollbar.maximum() - 4
        self._console.appendPlainText(text)
        if self.autoscroll_check.isChecked() or at_bottom:
            scrollbar.setValue(scrollbar.maximum())

    def _refresh_active_log(self):
        """Prefer Initiator, otherwise Responder, in the shared console.

        When nothing is open the finished log stays on screen: wiping it here
        would erase the PnP result lines the user needs to read.
        """
        role = self._primary_role()
        if role == self._active_role:
            return
        self._active_role = role
        if role is None:
            return
        self._console.clear()
        self._radar_panel.clear()
        self._pdoa_panel.clear()
        self._source_label.setText(
            f"{ROLE_TITLE[role]}  |  {self._cards[role].current_port()}"
        )
        self._console.appendPlainText(
            f"=== Showing {ROLE_TITLE[role]} log ==="
        )

    # ------------------------------------------------------------------
    # Header actions
    # ------------------------------------------------------------------

    @Slot()
    def _on_config_clicked(self):
        """One-click setup: PnP both boards, open the Initiator, show Radar."""
        if self._config_running:
            return
        if self._mode["initiator"] or self._mode["responder"]:
            self.show_warning(
                "Config", "A board session is already running - stop it first."
            )
            return

        ini = self._cards["initiator"]
        res = self._cards["responder"]
        ini_port = ini.current_port()
        res_port = res.current_port()
        if not ini_port or not res_port:
            self.show_warning(
                "Config", "Select a serial port for both boards first."
            )
            return
        if ini_port == res_port:
            self.show_error(
                "Config", "The two boards must use different serial ports."
            )
            return

        self._config_running = True
        self._config_seq = [
            ("initiator", "range"),
            ("responder", "range"),
            ("initiator", "monitor"),
        ]
        self.config_btn.setEnabled(False)
        self.wireless_btn.setEnabled(False)
        self._advance_config_seq()

    @Slot()
    def _on_wireless_clicked(self):
        """One-click setup (wireless responder): Initiator PnP only, then open log.

        The Responder is a wireless device (e.g. Android app) that is already
        ranging on its own; only the Initiator needs to be configured via PnP.
        """
        if self._config_running:
            return
        if self._mode["initiator"]:
            self.show_warning(
                "Config", "A board session is already running - stop it first."
            )
            return

        ini = self._cards["initiator"]
        ini_port = ini.current_port()
        if not ini_port:
            self.show_warning(
                "Config", "Select a serial port for the Initiator first."
            )
            return

        self._config_running = True
        self._config_seq = [
            ("initiator", "range"),
            ("initiator", "monitor"),
        ]
        self.config_btn.setEnabled(False)
        self.wireless_btn.setEnabled(False)
        self._advance_config_seq()

    def _advance_config_seq(self):
        """Run the next Config step; a PnP step waits for its exit signal."""
        while self._config_running and self._config_seq:
            role, mode = self._config_seq[0]
            card = self._cards[role]
            # Force viki on: the Radar view needs the decoded PDoA lines.
            self._start_session(
                role, mode, card.current_port(), card.current_baud(), True
            )
            if self._mode[role] != mode:
                # start() refused the session; the specific error is already shown.
                self._abort_config_seq()
                return
            self._config_seq.pop(0)
            if mode == "range":
                # Wait for the PnP process to exit before the next step.
                return
            # monitor persists, so fall straight through to the next step.
        self._finish_config_seq()

    def _finish_config_seq(self):
        self._config_running = False
        self._config_seq = []
        self.config_btn.setEnabled(True)
        self.wireless_btn.setEnabled(True)
        self._show_radar_view()

    def _abort_config_seq(self):
        self._config_running = False
        self._config_seq = []
        self.config_btn.setEnabled(True)
        self.wireless_btn.setEnabled(True)

    @Slot()
    def _toggle_config(self):
        self._config_collapsed = not self._config_collapsed
        self._config_panel.setVisible(not self._config_collapsed)
        if self._config_collapsed:
            self.collapse_btn.setText("\u25bc")
            self.collapse_btn.setToolTip("Expand board configuration")
        else:
            self.collapse_btn.setText("\u25b2")
            self.collapse_btn.setToolTip("Collapse board configuration")

    def _show_log_view(self):
        """Return to the log view when a board session starts."""
        if self._view_mode != "log":
            self.view_buttons["log"].setChecked(True)
            self._on_view_changed(0)
        else:
            self._stack.setCurrentWidget(self._console)
            self._output_title.setText("Log")

    def _show_radar_view(self):
        """Switch the bottom view to the live radar target."""
        self.view_buttons["radar"].setChecked(True)
        self._on_view_changed(1)

    @Slot(int)
    def _on_view_changed(self, index: int):
        """Handle view mode selection from the radio buttons."""
        if index < 0 or index >= len(VIEW_MODES):
            return
        key = VIEW_MODES[index][0]
        self._view_mode = key
        if key == "radar":
            self._stack.setCurrentWidget(self._radar_panel)
            self._output_title.setText("Radar")
        elif key == "pdoa":
            self._stack.setCurrentWidget(self._pdoa_panel)
            self._output_title.setText("PDoA Plot")
        else:
            self._stack.setCurrentWidget(self._console)
            self._output_title.setText("Log")

    def _clear_output(self):
        """Clear current view."""
        if self._view_mode == "radar":
            self._radar_panel.clear()
        elif self._view_mode == "pdoa":
            self._pdoa_panel.clear()
        else:
            self._console.clear()

    # ------------------------------------------------------------------
    # Port scanning
    # ------------------------------------------------------------------

    @Slot(list)
    def _on_ports_found(self, ports):
        ports = list(ports)
        # The scanner re-emits every REFRESH_INTERVAL_MS. Rebuilding every card's
        # combo box (clear + addItem + tooltips + action-state update) on each
        # pass was a periodic hitch on the GUI thread while data was streaming.
        signature = tuple(sorted(ports))
        if signature == self._port_signature:
            return
        self._port_signature = signature
        for card in self._cards.values():
            card.set_ports(ports)
        self._autoselect_ports([d for d, _ in ports])

    def _autoselect_ports(self, devices):
        if not devices:
            return
        ini = self._cards["initiator"]
        res = self._cards["responder"]

        if not self._mode["initiator"] and ini.current_port() not in devices:
            ini.set_selected_port(devices[0])

        used = ini.current_port()
        if not self._mode["responder"]:
            responder_port = res.current_port()
            if responder_port not in devices or responder_port == used:
                pick = next((d for d in devices if d != used), "")
                if pick:
                    res.set_selected_port(pick)

    @Slot(str)
    def _on_scan_failed(self, message: str):
        self.show_warning("Serial Port", f"Port scan failed: {message}")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        if not self._scanner.isRunning():
            self._scanner.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        # Stop polling only - running boards must survive navigation.
        self._scanner.stop()

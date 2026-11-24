# -*- coding: utf-8 -*-

# Copyright (C) 2025  Qilang² <ximing766@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

import json
import os
from pathlib import Path
from typing import Dict, Any, Optional

class ConfigManager:
    """Manages application configuration settings"""

    def __init__(self, config_dir: Optional[str] = None):
        """Initialize configuration manager

        Args:
            config_dir: Custom configuration directory path
        """
        if config_dir:
            self.config_dir = Path(config_dir)
        else:
            app_dir = Path(__file__).parent.parent
            self.config_dir = app_dir / "config"

        self.config_dir.mkdir(exist_ok=True)
        self.config_path = self.config_dir / "config.json"
        self._config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from single config.json file"""
        default_config = {
            "app": {
                "name": "Generic App",
                "version": "1.0.0",
                "window": {
                    "width": 1200,
                    "height": 800,
                    "min_width": 1000,
                    "min_height": 700
                },
                "features": {
                    "mouse_navigation": True,
                    "background_enabled": True,
                    "theme_switching": True
                },
                "settings": {
                    "language": "english"
                }
            },
            "background": {
                "enabled": True,
                "opacity": 1.0,
                "theme_images": {
                    "light": "assets/PIC/L_1.jpg",
                    "dark": "assets/PIC/D_1.jpg"
                }
            },
            "theme": {
                "current_theme": "dark",
                "themes": {
                    "light": {
                        "name": "Light",
                        "is_dark": False,
                        "primary_color": "#0078d4",
                        "background_color": "#ffffff"
                    },
                    "dark": {
                        "name": "Dark",
                        "is_dark": True,
                        "primary_color": "#0078d4",
                        "background_color": "#202020"
                    }
                }
            },
            "font": {
                "family": "Courier New",
                "size": 10
            },
            "mes": {
                "enabled": False,
                "base_url": "",
                "upload_path": "/api/v1/test-results",
                "api_key": "",
                "timeout": 10,
                "max_retries": 3,
                "verify_tls": True
            }
        }

        return self._load_json_config(self.config_path, default_config)

    def _load_json_config(self, config_path: Path, default_config: Dict[str, Any]) -> Dict[str, Any]:
        """Load JSON configuration with fallback to defaults"""
        try:
            if config_path.exists():
                with open(config_path, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                return self._merge_configs(default_config, user_config)
            else:
                self._save_json_config(config_path, default_config)
                return default_config
        except (json.JSONDecodeError, IOError) as e:
            print(f"Error loading config from {config_path}: {e}")
            return default_config

    def _save_json_config(self, config_path: Path, config_data: Dict[str, Any]):
        """Save configuration to JSON file"""
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=4, ensure_ascii=False)
        except IOError as e:
            print(f"Error saving config to {config_path}: {e}")

    def _merge_configs(self, default: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively merge user config with default config"""
        result = default.copy()

        for key, value in user.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._merge_configs(result[key], value)
            else:
                result[key] = value

        return result

    def get_main_config(self) -> Dict[str, Any]:
        """Get main configuration"""
        return self._config.get("app", {}).copy()

    def get_language(self) -> str:
        """Get current language setting"""
        return self._config.get("app", {}).get("settings", {}).get("language", "english")

    def set_language(self, language: str):
        """Set language setting"""
        if "app" not in self._config:
            self._config["app"] = {}
        if "settings" not in self._config["app"]:
            self._config["app"]["settings"] = {}
        self._config["app"]["settings"]["language"] = language
        self._save_json_config(self.config_path, self._config)

    def update_main_config(self, updates: Dict[str, Any]):
        """Update main configuration"""
        if "app" not in self._config:
            self._config["app"] = {}
        self._config["app"] = self._merge_configs(self._config["app"], updates)
        self._save_json_config(self.config_path, self._config)

    def get_theme(self) -> str:
        """Get current theme name"""
        return self._config.get("theme", {}).get("current_theme", "dark")

    def set_theme(self, theme_name: str):
        """Set current theme"""
        if "theme" not in self._config:
            self._config["theme"] = {}
        self._config["theme"]["current_theme"] = theme_name
        self._save_json_config(self.config_path, self._config)

    def get_font_family(self) -> str:
        """Get current font family"""
        return self._config.get("font", {}).get("family", "Courier New")

    def set_font_family(self, font_family: str):
        """Set font family"""
        if "font" not in self._config:
            self._config["font"] = {}
        self._config["font"]["family"] = font_family
        self._save_json_config(self.config_path, self._config)
        return True

    def get_font_size(self) -> int:
        """Get current font size (always a usable point size)"""
        raw = self._config.get("font", {}).get("size", 10)
        try:
            size = int(raw)
        except (TypeError, ValueError):
            return 10
        return max(6, min(32, size))

    def set_font_size(self, font_size: int):
        """Set font size"""
        if "font" not in self._config:
            self._config["font"] = {}
        self._config["font"]["size"] = max(6, min(32, font_size))
        self._save_json_config(self.config_path, self._config)

    def get_background_config(self) -> Dict[str, Any]:
        """Get background configuration with current_image resolved from the theme"""
        config = self._config.get("background", {}).copy()
        config["current_image"] = self.get_current_background()
        return config

    def get_background_enabled(self) -> bool:
        """Get background enabled status"""
        return self._config.get("background", {}).get("enabled", False)

    def set_background_enabled(self, enabled: bool):
        """Enable or disable background"""
        if "background" not in self._config:
            self._config["background"] = {}
        self._config["background"]["enabled"] = enabled
        self._save_json_config(self.config_path, self._config)

    def set_background_opacity(self, opacity: float):
        """Set background opacity (0.0 to 1.0)"""
        if "background" not in self._config:
            self._config["background"] = {}
        self._config["background"]["opacity"] = max(0.0, min(1.0, opacity))
        self._save_json_config(self.config_path, self._config)

    def get_background_opacity(self) -> float:
        """Get background opacity"""
        return self._config.get("background", {}).get("opacity", 1.0)

    def get_current_background(self) -> Optional[str]:
        """Background image bound to the active theme"""
        theme_images = self._config.get("background", {}).get("theme_images", {})
        theme = self.get_theme()
        return theme_images.get(theme) or theme_images.get("dark") or theme_images.get("light")

    def get_section(self, name: str) -> Dict[str, Any]:
        """Get a top-level configuration section (empty dict when missing)"""
        section = self._config.get(name, {})
        return section.copy() if isinstance(section, dict) else {}

    def set_section(self, name: str, values: Dict[str, Any]):
        """Merge values into a top-level configuration section and persist"""
        current = self._config.get(name)
        if not isinstance(current, dict):
            current = {}
        self._config[name] = self._merge_configs(current, values)
        self._save_json_config(self.config_path, self._config)

    def save_config(self):
        """Save all configurations to main config file"""
        self._save_json_config(self.config_path, self._config)

    def reload_config(self):
        """Reload all configurations from files"""
        self._config = self._load_config()

    def reset_to_defaults(self):
        """Reset all configurations to defaults"""
        if self.config_path.exists():
            self.config_path.unlink()
        self.reload_config()
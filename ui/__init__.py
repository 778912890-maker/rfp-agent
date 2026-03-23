# ui/__init__.py
"""
UI 模块

将 app_v2.py 拆分为多个模块，提高可维护性
"""

from .styles import apply_modern_styles
from .sidebar import render_sidebar
from .main_panel import render_main_panel
from .analysis_buttons import render_analysis_buttons
from .icons import icon, ICONS

__all__ = [
    "apply_modern_styles",
    "render_sidebar",
    "render_main_panel",
    "render_analysis_buttons",
    "icon",
    "ICONS",
]
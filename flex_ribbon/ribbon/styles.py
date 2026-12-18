# -*- coding: utf-8 -*-
# QGIS FlexRibbon (QGIS plugin)
#
# Copyright (c) 2026 Eithan Weiss Schonberg (original work, Ribbon Toolbar
# 0.5.0)
# Copyright (c) 2026 FrozenRay-2026 (QGIS FlexRibbon)
# Based on Ribbon Toolbar 0.5.0; Japanese/English UI, ribbon customization,
# templates
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License; see the LICENSE file.
"""Stylesheets and sizes of the ribbon."""

from qgis.PyQt.QtGui import QPalette

# Button heights are 6 : 3 : 2 (large : medium : small)
CONTENT_HEIGHT = 72
ROWS = {"L": 1, "M": 2, "S": 3}
BUTTON_HEIGHTS = {size: CONTENT_HEIGHT // rows for size, rows in ROWS.items()}
ICON_SIZES = {"L": 32, "M": 24, "S": 16}
LARGE_BUTTON_WIDTH = 56
TITLE_HEIGHT = 16
QUICK_ICON_SIZES = {"S": 16, "M": 24, "L": 32}

BUTTON_OBJECT_NAME = "ribbonButton"

# Opacity of the window text color used for the dividers between groups
DIVIDER_ALPHA = 0.2


def divider_color(palette):
    """The theme's text color faded over its window color: a subtle line in
    any theme (palette(mid) is far too dark in some)."""
    color = palette.color(QPalette.ColorRole.WindowText)
    color.setAlphaF(DIVIDER_ALPHA)
    return color


# Colors use palette() roles so the ribbon follows the active QGIS theme
# (e.g. Night Mapping) instead of hard-coded light colors. The tabs are left
# unstyled so they look like the other tabs of the theme.
RIBBON_STYLESHEET = """
QTabWidget::pane {
    border: none;
    background: palette(window);
    margin: 0px;
}
QTabWidget::tab-bar {
    alignment: left;
}
"""

GROUP_FRAME_STYLE = """
QFrame#ribbonGroup {
    border: none;
    background: transparent;
    margin: 0px;
    padding: 0px 2px;
}
"""

# No color: titles use the theme's label color, like the button labels.
# 10px (9px in the original) keeps Japanese titles legible
GROUP_TITLE_STYLE = "font-size: 10px; padding: 0px; margin-top: 1px;"


def _font_rules(setting):
    rules = []
    if setting["family"]:
        rules.append(f"font-family: '{setting['family']}';")
    if setting["size"]:
        rules.append(f"font-size: {setting['size']}px;")
    if setting["bold"]:
        rules.append("font-weight: bold;")
    if setting["color"]:
        rules.append(f"color: {setting['color']};")
    return " ".join(rules)


def ribbon_stylesheet(fonts):
    """The ribbon stylesheet with the tab and button fonts and colors.

    The colors have to be in a stylesheet: the QGIS theme styles widgets, and
    a palette or tab text color set from code is ignored under a stylesheet.
    """
    sheet = RIBBON_STYLESHEET
    tab = _font_rules(fonts["tab"])
    if tab:
        sheet += "QTabBar::tab { %s }\n" % tab
    button = _font_rules(fonts["button"])
    if button:
        sheet += "QToolButton#%s { %s }\n" % (BUTTON_OBJECT_NAME, button)
    return sheet

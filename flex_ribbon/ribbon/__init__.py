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
"""
The ribbon — a QTabWidget styled like a Microsoft Office ribbon, with a tab
per TAB of the tabs package:

widget.py   RibbonWidget, which builds the tabs
groups.py   ribbon groups (framed sections of buttons)
buttons.py  buttons for QGIS actions and their label/icon overrides
actions.py  looking up QGIS actions by entry name
qgis_ui.py  QGIS' own menus and toolbars
styles.py   stylesheets and sizes
"""

from .widget import RibbonWidget

__all__ = ["RibbonWidget"]

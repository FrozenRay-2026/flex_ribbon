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
"""GPS tab: the GPS toolbar."""

from .spec import ToolbarTab

TAB = ToolbarTab(title="GPS", toolbars=[("mGpsToolBar", None)])

TOOLBAR_GROUP_OPTIONS = {
    "mGpsToolBar": {
        "rows": 2,
        "icon_size": 24,
        "labels": False,
        "large": ["mConnectAction"],
    },
}

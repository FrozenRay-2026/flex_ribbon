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
"""Styling tab: layer styling, the Labels and Annotations toolbars, map
decorations and point symbol tools."""

from .spec import ToolbarTab

TAB = ToolbarTab(
    title="スタイル",
    leading_groups=[("レイヤスタイル", ["dock:LayerStyling"], [])],
    toolbars=[
        ("mLabelToolBar", "ラベル"),
        ("mAnnotationsToolBar", "注記"),
    ],
    toolbar_extra_entries={
        "mAnnotationsToolBar": ["mActionHtmlAnnotation"],
    },
    trailing_groups=[
        (
            "地図整飾",
            [],
            ["mViewMenu>Decorations/*"],
            {"rows": 2, "icon_size": 24, "labels": False},
        ),
        (
            "点シンボル",
            [],
            ["mActionRotatePointSymbols", "mActionOffsetPointSymbol"],
            {"rows": 2, "icon_size": 24},
        ),
    ],
)

TOOLBAR_GROUP_OPTIONS = {
    "mLabelToolBar": {"rows": 2, "icon_size": 24, "labels": False},
    "mAnnotationsToolBar": {"rows": 2, "icon_size": 24, "labels": False},
}

ICON_OVERRIDES = {
    # The icon of QGIS' own Layer Styling button
    "dock:LayerStyling": ":/images/themes/default/propertyicons/symbology.svg",
}

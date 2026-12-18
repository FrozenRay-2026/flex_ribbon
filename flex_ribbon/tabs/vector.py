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
"""Vector tab: the Edit menu and digitizing toolbars, followed by the
Vector menu and toolbar."""

from .home import SELECTION_GROUP
from .spec import MenuTab

TAB = MenuTab(
    menu="mVectorMenu",
    title="ベクタ",
    merged_menus=["mEditMenu"],
    leading_groups=[
        (
            "レイヤ",
            [],
            ["mNewLayerMenu", "mActionToggleEditing", "EnableSnappingAction"],
        )
    ],
    # The Edit and Vector menus are not shown as menu groups
    menu_groups={
        "mEditMenu": [SELECTION_GROUP],
        "mVectorMenu": [("プロセシング", ["toolboxAction"], [])],
    },
)

TOOLBAR_GROUP_OPTIONS = {
    "mAdvancedDigitizeToolBar": {"rows": 2, "icon_size": 24, "labels": False},
    "mShapeDigitizeToolBar": {"rows": 2, "icon_size": 24, "labels": False},
    "mDigitizeToolBar": {
        "rows": 2,
        "icon_size": 24,
        "labels": False,
        "large": ["mActionAddFeature", "ActionVertexTool"],
        # Shown in the tab's first group instead
        "exclude": ["mActionToggleEditing"],
    },
}

SHORT_LABELS = {
    "mActionToggleEditing": "編集モード切替",
    "EnableSnappingAction": "スナップを有効化",
    "ActionVertexTool": "頂点ツール",
    "mActionAddFeature": "地物を追加",
}

ICON_OVERRIDES = {
    # The "new" badge of QGIS' Add Point Feature icon
    "mNewLayerMenu": "new_layer.svg",
}

BUTTON_MENUS = {
    "mActionPasteFeatures": [
        ("mActionPasteAsNewVector", "新規ベクタレイヤとして貼り付け…"),
        ("mActionPasteAsNewMemoryVector", "新規一時スクラッチレイヤとして貼り付け…"),
    ],
    "EnableSnappingAction": [("mActionSnappingOptions", "スナップオプション…")],
}

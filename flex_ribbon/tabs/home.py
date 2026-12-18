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
"""Home tab: hand-arranged groups from the View and Layer menus (resolved
together with the View tab, which shares the View menu)."""

from .spec import ArrangedTab

# Shared by the Home and Vector tabs
SELECTION_GROUP = (
    "選択",
    ["mActionSelectFeatures"],
    [
        "mActionSelectByForm",
        "mActionSelectByExpression",
        "mActionInvertSelection",
        "mActionDeselectActiveLayer",
    ],
    {"rows": 2, "icon_size": 24},
)

GROUPS = [
    ("レイヤ", ["mActionDataSourceManager"], ["mLayerMenu/*"], {"labels": False}),
    (
        "地物情報",
        ["mActionIdentify"],
        ["mActionMapTips", "ActionFeatureAction", "mViewMenu>Measure"],
    ),
    (
        "パン",
        ["mActionPan"],
        ["mActionPanToSelected", "mActionNewBookmark", "mActionShowBookmarkManager"],
    ),
    (
        "ズーム",
        ["mActionZoomIn", "mActionZoomOut"],
        [
            "mActionZoomFullExtent",
            "mActionZoomToSelected",
            "mActionZoomToLayers",
            "mActionZoomLast",
            "mActionZoomNext",
            "mActionZoomActualSize",
        ],
        {"rows": 2, "icon_size": 24},
    ),
    SELECTION_GROUP,
    (
        "属性",
        ["ActionOpenTable"],
        ["mActionOpenFieldCalc", "mActionStatisticalSummary", "mMenuFilterTable"],
    ),
]

EXCLUDED = [
    # In the dropdown of the Select Features button (BUTTON_MENUS)
    "mActionSelectPolygon",
    "mActionSelectFreehand",
    "mActionSelectRadius",
    "mActionSelectAll",
    "mActionReselect",
    # In the dropdown of the Deselect button (BUTTON_MENUS)
    "mActionDeselectAll",
    # Duplicates the Measure submenu
    "ActionMeasure",
    # Layer menu actions left out of the Layer group
    # (mActionOpenTable duplicates the Attribute Table button)
    "mActionOpenTable",
    "mActionLayerSaveAs",
    "mActionSaveLayerDefinition",
    "mActionLayerProperties",
    "mActionSetLayerScaleVisibility",
    "mActionSetLayerCRS",
    "mActionSetProjectCRSFromLayer",
    "mActionLabeling",
    "mActionRemoveLayer",
    "mActionLayerSubsetString",
    "mActionDuplicateLayer",
    "mActionCopyLayer",
    "mActionPasteLayer",
    # On the Vector tab instead
    "mNewLayerMenu",
    # In the Add Layer button's dropdown
    "mActionEmbedLayers",
    "mActionAddLayerDefinition",
    # Shown on the Raster / Vector tab / Layers panel toolbar instead
    "mActionShowGeoreferencer",
    "mActionToggleEditing",
    "mActionSaveLayerEdits",
    "mActionAllEdits",
    "mActionCopyStyle",
    "mActionPasteStyle",
    "mAddLayerMenu",
]

TAB = ArrangedTab(
    menu="mViewMenu", title="ホーム", groups=GROUPS, excluded=EXCLUDED, default=True
)

SHORT_LABELS = {
    "mActionDataSourceManager": "レイヤを追加",
    "mActionIdentify": "地物情報表示",
    "mActionPan": "パン",
    "mActionPanToSelected": "選択部分にパン",
    "mActionNewBookmark": "新規ブックマーク",
    "mActionShowBookmarkManager": "ブックマーク管理",
    "ActionOpenTable": "属性テーブル",
    "mActionOpenFieldCalc": "フィールド計算機",
    "mActionStatisticalSummary": "統計",
}

ICON_OVERRIDES = {
    # The icon of QGIS' own Measure Line tool
    "mViewMenu>Measure": ":/images/themes/default/mActionMeasure.svg",
    # The icon of the attribute table's own filter button
    "mMenuFilterTable": ":/images/themes/default/mActionFilter2.svg",
}

ICON_ONLY = {
    "mActionZoomIn",
    "mActionZoomOut",
    "mActionZoomFullExtent",
    "mActionZoomToSelected",
    "mActionZoomToLayers",
    "mActionZoomLast",
    "mActionZoomNext",
    "mActionZoomActualSize",
    "mActionSelectByForm",
    "mActionSelectByExpression",
    "mActionInvertSelection",
    "mActionDeselectActiveLayer",
}

BUTTON_MENUS = {
    "mActionSelectFeatures": [
        "mActionSelectPolygon",
        "mActionSelectFreehand",
        "mActionSelectRadius",
        "mActionSelectAll",
        "mActionReselect",
    ],
    "mActionDeselectActiveLayer": [
        "mActionDeselectAll",
    ],
    "mActionDataSourceManager": [
        ("mActionEmbedLayers", "レイヤとグループを埋め込む…"),
        ("mActionAddLayerDefinition", "レイヤ定義ファイルから追加…"),
    ],
}

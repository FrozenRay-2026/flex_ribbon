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
"""Project tab: hand-arranged groups for the Project menu."""

from .spec import ArrangedTab

GROUPS = [
    ("新規", ["mActionNewProject"], []),
    ("開く", ["mActionOpenProject"], []),
    (
        "保存",
        ["mActionSaveProject"],
        ["mActionSaveProjectAs", "mActionRevertProject"],
    ),
    (
        "プロジェクト設定",
        ["mActionProjectProperties"],
        ["mActionSnappingOptions", "mActionStyleManager", "mProjectMenu>Models"],
    ),
    (
        "レイアウト",
        ["mActionNewPrintLayout"],
        ["mActionNewReport", "mActionShowLayoutManager"],
    ),
    (
        "インポート/エクスポート",
        [],
        [
            "mActionSaveMapAsImage",
            "mActionSaveMapAsPdf",
            ("DWG/DXF", ["mActionDxfExport", "mActionDwgImport"]),
            "menuImport_Export/*",
        ],
    ),
]

# mProjectFromTemplateMenu, mRecentProjectsMenu and mProjectToStorageMenu
# are the New, Open and Save buttons' dropdowns
EXCLUDED = [
    "mProjectFromTemplateMenu",
    "mActionCloseProject",
    "mActionExit",
    "mProjectFromStorageMenu",
    "mRecentProjectsMenu",
    "mProjectToStorageMenu",
    "mLayoutsMenu",
]

TAB = ArrangedTab(
    menu="mProjectMenu", title="プロジェクト", groups=GROUPS, excluded=EXCLUDED
)

ICON_OVERRIDES = {
    "mActionSnappingOptions": ":/images/themes/default/mIconSnapping.svg",
    "mProjectMenu>Models": ":/images/themes/default/processingModel.svg",
    "mActionRevertProject": ":/images/themes/default/mActionUndo.svg",
}

BUTTON_MENUS = {
    "mActionNewProject": "mProjectFromTemplateMenu",
    "mActionOpenProject": "mRecentProjectsMenu",
    "mActionSaveProject": "mProjectToStorageMenu",
}

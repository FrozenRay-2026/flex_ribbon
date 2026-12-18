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
"""View tab: hand-arranged groups from the View menu (resolved together
with the Home tab, which shares the View menu)."""

from .spec import ArrangedTab

GROUPS = [
    (
        "マップビュー",
        ["mActionNewMapCanvas"],
        ["mViewMenu>3D Map Views", "mActionDraw", "mViewMenu>Preview Mode"],
    ),
    (
        "表示",
        [],
        [
            "mActionTemporalController",
            "mActionElevationController",
            "mViewMenu>Elevation Profiles",
        ],
    ),
    (
        "全体図",
        ["dock:Overview"],
        [
            "mActionAddToOverview",
            "mActionAddAllToOverview",
            "mActionRemoveAllFromOverview",
        ],
    ),
    ("プロセシング", ["toolboxAction"], []),
]

EXCLUDED = [
    "mViewMenu>Panels",
    "mViewMenu>Toolbars",
    "mViewMenu>Layer Visibility",
    # Its actions are shown individually in the Display group
    "mViewMenu>Data Filtering",
    # Its actions are shown individually on the Styling tab
    "mViewMenu>Decorations",
    "mActionToggleFullScreen",
    "mActionTogglePanelsVisibility",
    "mActionToggleMapOnly",
    "mActionShowBookmarks",
]

TAB = ArrangedTab(menu="mViewMenu", title="ビュー", groups=GROUPS, excluded=EXCLUDED)

SHORT_LABELS = {
    "dock:Overview": "全体図を表示",
}

ICON_OVERRIDES = {
    "dock:Overview": "overview.svg",
    # The icon of QGIS' own New 3D Map View action
    "mViewMenu>3D Map Views": ":/images/themes/default/mActionNew3DMap.svg",
}

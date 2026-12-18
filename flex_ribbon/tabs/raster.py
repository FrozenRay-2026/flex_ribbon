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
"""Raster tab: the Raster menu and toolbar."""

from .spec import MenuTab

TAB = MenuTab(
    menu="mRasterMenu",
    title="ラスタ",
    leading_groups=[
        ("ジオリファレンサ", ["mActionShowGeoreferencer"], []),
        ("ラスタ計算機", ["mActionShowRasterCalculator"], []),
    ],
)

TOOLBAR_GROUP_OPTIONS = {
    # Two rows keep the local/full and increase/decrease pairs together
    "mRasterToolBar": {"rows": 2, "icon_size": 24, "labels": False},
}

LABELED_ACTIONS = {
    "mProcessingUserMenu_native:alignrasters",
}

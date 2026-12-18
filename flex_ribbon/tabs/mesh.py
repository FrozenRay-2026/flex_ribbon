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
"""Mesh tab: the Mesh menu and toolbar."""

from .spec import MenuTab

TAB = MenuTab(
    menu="mMeshMenu",
    title="メッシュ",
    leading_groups=[("メッシュ計算機", ["mActionShowMeshCalculator"], [])],
)

TOOLBAR_GROUP_OPTIONS = {
    "mMeshToolBar": {"rows": 2, "icon_size": 24},
}

ICON_OVERRIDES = {
    # QGIS ships this icon but does not set it on the action
    "mActionShowMeshCalculator": ":/images/themes/default/mActionShowMeshCalculator.svg",
}

LABELED_ACTIONS = {
    "mActionReindexMesh",
}

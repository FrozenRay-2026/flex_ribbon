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
"""Plugins tab: the Plugins toolbar and the toolbars of third-party
plugins."""

from .spec import MenuTab

TAB = MenuTab(
    menu="mPluginMenu",
    title="プラグイン",
    leading_groups=[("プラグインの管理", ["mActionManagePlugins"], [])],
    # No menu group; plugin menus are in the hamburger menu
    menu_groups={"mPluginMenu": []},
    plugin_toolbar_options={"rows": 2, "icon_size": 24},
)

TOOLBAR_GROUP_OPTIONS = {
    "mPluginToolBar": {"rows": 2, "icon_size": 24},
}

SHORT_LABELS = {
    "mActionManagePlugins": "プラグインマネージャ",
}

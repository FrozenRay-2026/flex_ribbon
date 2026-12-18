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
"""Reads the default ribbon (the tabs package and QGIS' menus and toolbars)
into the plain layout of config.py, plus the QGIS objects behind it."""

from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import QMenu, QToolBar, QToolButton, QWidgetAction
try:  # Qt6: QAction lives in QtGui
    from qgis.PyQt.QtGui import QAction
except ImportError:  # Qt5
    from qgis.PyQt.QtWidgets import QAction

from ..tabs import (
    ICON_ONLY, ICON_OVERRIDES, LABELED_ACTIONS, SHORT_LABELS, TAB_MODULES,
    TOOLBAR_GROUP_OPTIONS,
)
from ..tabs.spec import ArrangedTab, MenuTab
from .i18n import tr
from .actions import ActionResolver, action_key, clean_text
from .config import new_item
from .qgis_ui import (
    MENU_POPUP_ACTIONS, MENU_TOOLBAR_MAP, collect_menus, collect_toolbars,
    is_plugin_toolbar,
)


class Source:
    """What a button shows and runs."""

    def __init__(self, action=None, widget=None, name=""):
        self.action = action  # QAction (None for widget buttons)
        self.widget = widget  # QToolButton of a QWidgetAction
        self.name = name  # entry name (tabs/__init__.py)


def _ref_of(action, name):
    if action.objectName():
        return action.objectName()
    return name or "text:" + clean_text(action.text())


class ModelBuilder:
    def __init__(self, iface, parent):
        self.main_window = iface.mainWindow()
        self.resolver = ActionResolver(self.main_window, menu_parent=parent)
        self.sources = {}  # ref -> Source

    def build(self):
        self.toolbars = collect_toolbars(self.main_window)
        self.menus = collect_menus(self.main_window.menuBar())
        arranged = self._arranged_tabs()
        layout = []
        for module in TAB_MODULES:
            spec = module.TAB
            tid = module.__name__.rsplit(".", 1)[-1]
            # A tab that cannot be built stays as an empty one: it is shown
            # (and flagged in the settings) instead of silently disappearing
            if isinstance(spec, ArrangedTab):
                title, groups = arranged.get(spec, (spec.title, []))
            elif isinstance(spec, MenuTab):
                if spec.menu in self.menus:
                    title = spec.title or clean_text(self.menus[spec.menu].title())
                    groups = self._menu_tab(spec)
                else:
                    title, groups = spec.title, []
            else:
                title, groups = spec.title, self._toolbar_tab(spec)
            # Make ids unique within the whole layout
            used = {}
            for group in groups:
                gid = f"{tid}/{group['id']}"
                used[gid] = used.get(gid, 0) + 1
                group["id"] = gid if used[gid] == 1 else f"{gid}#{used[gid]}"
                keys = {}
                for item in group["items"]:
                    key = f"{group['id']}|{item['ref']}"
                    keys[key] = keys.get(key, 0) + 1
                    item["key"] = key if keys[key] == 1 else f"{key}#{keys[key]}"
            layout.append({"id": tid, "title": tr(title), "hidden": False,
                           "custom": False, "default_current": spec.default,
                           "groups": groups})
        return layout

    # Items and groups

    def _item(self, action, size, labeled, column_break=False):
        """A layout item for an action; None if it cannot be shown."""
        name = self.resolver.entry_name(action)
        if isinstance(action, QWidgetAction):
            widget = action.defaultWidget()
            if not isinstance(widget, QToolButton):
                return None
            default = widget.defaultAction()
            text = clean_text(default.text() if default else "") or clean_text(
                widget.toolTip())
            ref = (default.objectName() if default else "") or "widget:" + text
            source = Source(widget=widget, name=name)
        else:
            text = clean_text(action.text()).rstrip(".…")
            ref = _ref_of(action, name)
            source = Source(action=action, name=name)
        self.sources.setdefault(ref, source)
        item = new_item(ref, tr(SHORT_LABELS.get(name) or text), size)
        item.update(custom=False, column_break=column_break,
                    show_label=labeled and name not in ICON_ONLY)
        return item

    def _group(self, gid, title, items):
        return {"id": gid, "title": tr(title), "hidden": False, "show_title": True,
                "custom": False, "items": [i for i in items if i is not None]}

    def _split(self, gid, title, large, small, options=None):
        options = options or {}
        size = "M" if options.get("rows") == 2 else "S"
        labeled = options.get("labels", True)
        return self._group(gid, title, [self._item(a, "L", True) for a in large]
                           + [self._item(a, size, labeled) for a in small])

    def _arranged(self, groups, placed):
        result = []
        for title, large, small, *options in groups:
            group = self._split(
                "g:" + title, title, self.resolver.resolve(large, placed),
                self.resolver.resolve(small, placed), *options)
            result.append(group)
        return result

    def _toolbar_split(self, tb_name, title, actions, options):
        actions = [a for a in actions if not a.isSeparator()]
        if "only" in options:
            actions = [a for a in actions if a.objectName() in options["only"]]
        actions = [a for a in actions if a.objectName() not in options.get("exclude", [])]
        large = options.get("large", [])
        return self._split(
            "tb:" + tb_name, title,
            [a for a in actions if a.objectName() in large],
            [a for a in actions if a.objectName() not in large], options)

    def _plain(self, gid, title, actions, menu_name=None):
        items, column_break = [], False
        for action in actions:
            if action.isSeparator():
                column_break = True
                continue
            name = self.resolver.entry_name(action)
            popup = (menu_name, action.objectName()
                     or clean_text(action.text())) in MENU_POPUP_ACTIONS
            item = self._item(action, "S", popup or name in LABELED_ACTIONS,
                              column_break)
            if item:
                items.append(item)
                column_break = False
        return self._group(gid, title, items)

    # Tabs

    def _arranged_tabs(self):
        by_menu = {}
        for module in TAB_MODULES:
            if isinstance(module.TAB, ArrangedTab):
                by_menu.setdefault(module.TAB.menu, []).append(module.TAB)
        built = {}
        for menu_name, specs in by_menu.items():
            menu = self.menus.get(menu_name)
            if menu is None:
                continue
            placed = set()
            for spec in specs:
                self.resolver.resolve(spec.excluded, placed)
            # "name/*" groups last, so they do not claim named actions
            all_groups = [g for spec in specs for g in spec.groups]
            resolved = {}
            for group in sorted(all_groups, key=lambda g: any(
                    isinstance(n, str) and n.endswith("/*") for n in g[1] + g[2])):
                resolved[id(group)] = (self.resolver.resolve(group[1], placed),
                                       self.resolver.resolve(group[2], placed))
            for spec in specs:
                groups = []
                for group in spec.groups:
                    title, _, _, *options = group
                    built_group = self._split("g:" + title, title,
                                              *resolved[id(group)], *options)
                    groups.append(built_group)
                built[spec] = (spec.title or clean_text(menu.title()), groups)
            sources = list(menu.actions())
            for tb_name in MENU_TOOLBAR_MAP.get(menu_name, []):
                if tb_name in self.toolbars:
                    sources += self.toolbars[tb_name].actions()
            leftovers = []
            for action in sources:
                if not action.isSeparator() and action_key(action) not in placed:
                    placed.add(action_key(action))
                    leftovers.append(action)
            if leftovers:
                built[specs[0]][1].append(
                    self._split("more", "その他", [], leftovers))
        return built

    def _menu_tab(self, spec):
        seen, textless = set(), set()
        groups = self._arranged(spec.leading_groups, seen)
        names = [n for n in spec.merged_menus if n in self.menus] + [spec.menu]
        for menu_name in names:
            menu = self.menus[menu_name]
            for tb_name in MENU_TOOLBAR_MAP.get(menu_name, []):
                tb = self.toolbars.get(tb_name)
                if not tb or not tb.actions():
                    continue
                title = tb.windowTitle() or tb_name
                if tb_name in TOOLBAR_GROUP_OPTIONS:
                    groups.append(self._toolbar_split(
                        tb_name, title, tb.actions(), TOOLBAR_GROUP_OPTIONS[tb_name]))
                else:
                    groups.append(self._plain("tb:" + tb_name, title, tb.actions()))
                for a in tb.actions():
                    if not a.isSeparator():
                        seen.add(action_key(a))
                        if not clean_text(a.text()):
                            textless.add(action_key(a))
            if menu_name == spec.menu and spec.plugin_toolbar_options is not None:
                for tb in self.main_window.findChildren(QToolBar):
                    name = tb.objectName()
                    if name and is_plugin_toolbar(name) and tb.actions():
                        groups.append(self._toolbar_split(
                            name, tb.windowTitle() or name, tb.actions(),
                            spec.plugin_toolbar_options))
                        seen.update(action_key(a) for a in tb.actions())
            if menu_name in spec.menu_groups:
                groups += self._arranged(spec.menu_groups[menu_name], set())
                continue
            actions = [a for a in menu.actions() if not a.isSeparator()
                       and (action_key(a) not in seen or action_key(a) in textless)]
            if actions:
                groups.append(self._plain(
                    "menu:" + menu_name, clean_text(menu.title()) + tr("メニュー"),
                    actions, menu_name))
        return groups

    def _toolbar_tab(self, spec):
        groups = self._arranged(spec.leading_groups, set())
        for tb_name, title in spec.toolbars:
            tb = self.toolbars.get(tb_name)
            if not tb or not tb.actions():
                if title:  # a named group stays, empty
                    groups.append(self._group("tb:" + tb_name, title, []))
                continue
            extra = self.resolver.resolve(
                spec.toolbar_extra_entries.get(tb_name, []), set())
            groups.append(self._toolbar_split(
                tb_name, title or tb.windowTitle() or tb_name,
                tb.actions() + extra, TOOLBAR_GROUP_OPTIONS.get(tb_name, {})))
        return groups + self._arranged(spec.trailing_groups, set())

    # Everything that can be added to the ribbon

    def qgis_catalog(self):
        """[(ref, "menu > name", Source)] of QGIS' menu and toolbar actions."""
        found = {}

        def add(action, path):
            if action.isSeparator() or isinstance(action, QWidgetAction):
                return
            text = clean_text(action.text())
            if action.menu() is not None:
                for child in action.menu().actions():
                    add(child, f"{path} > {text}" if path else text)
                if not path:
                    return
            if not text:
                return
            ref = action.objectName() or f"path:{path}/{text}"
            found.setdefault(ref, (f"{path} > {text}" if path else text,
                                   Source(action=action, name=action.objectName())))

        for action in self.main_window.menuBar().actions():
            add(action, "")
        for tb in self.main_window.findChildren(QToolBar):
            if tb.objectName() != "RibbonToolbarMain":
                for action in tb.actions():
                    add(action, tb.windowTitle())
        for action in self.main_window.findChildren(QAction):
            if action.objectName() and clean_text(action.text()):
                add(action, tr("その他"))
        return [(ref, path, source) for ref, (path, source) in found.items()]


CORE = "QGIS本体"


def plugin_owners():
    """{id of a QAction: plugin name} for the actions that the loaded Python
    plugins keep in attributes of their plugin object."""
    try:
        from qgis import utils
        loaded = dict(utils.plugins)
    except (ImportError, AttributeError, TypeError):
        return {}
    owners = {}

    def collect(value, name, depth=0):
        if isinstance(value, QAction):
            owners.setdefault(id(value), name)
        elif depth < 2 and isinstance(value, (list, tuple, set)):
            for v in value:
                collect(v, name, depth + 1)
        elif depth < 2 and isinstance(value, dict):
            for v in value.values():
                collect(v, name, depth + 1)

    for package, instance in loaded.items():
        try:
            name = utils.pluginMetadata(package, "name") or package
        except (AttributeError, TypeError, KeyError):
            name = package
        if name in ("", "__error__"):
            name = package
        for value in list(getattr(instance, "__dict__", {}).values()):
            collect(value, name)
    return owners


def source_of(action, path, owners):
    """The plugin an action comes from, or CORE. A python plugin's own
    attributes first; else the "Plugins > name" menus."""
    if id(action) in owners:
        return owners[id(action)]
    parts = [p.strip() for p in path.split(" > ")]
    if len(parts) >= 2 and parts[0] in ("プラグイン", "Plugins", "&Plugins"):
        return parts[1] if len(parts) > 2 else clean_text(action.text())
    return CORE


def _hidden_from_toolbox(alg):
    """True for algorithms that are not shown in the Processing toolbox."""
    try:
        from qgis.core import Qgis
        flag = Qgis.ProcessingAlgorithmFlag.HideFromToolbox  # QGIS 3.36 and later (incl. 4)
    except AttributeError:
        flag = 2  # QGIS 3.22 to 3.34: the value of the old HideFromToolbox flag
    try:
        return bool(alg.flags() & flag)
    except (AttributeError, TypeError):
        return False


# Processing providers by kind, for the tree of the add-button window
PROVIDER_KINDS = (
    ("QGIS標準のツール", ("native", "qgis", "3d")),
    ("GDAL（ラスタ・ベクタ変換）", ("gdal",)),
    ("外部ツール（GRASS・SAGAなど）", ("grass", "saga", "saga_next_gen", "otb", "grass7")),
    ("モデル・スクリプト・プロジェクト", ("model", "script", "project")),
)


def provider_kind(provider_id):
    for title, ids in PROVIDER_KINDS:
        if provider_id in ids:
            return title
    return "プラグインが提供するツール"


def processing_catalog():
    """[(ref, "provider > group > name", name, provider, provider id)] of the
    Processing Toolbox."""
    result = []
    for alg in QgsApplication.processingRegistry().algorithms():
        if _hidden_from_toolbox(alg):
            continue
        path = " > ".join(p for p in (
            alg.provider().name(), alg.group(), alg.displayName()) if p)
        result.append(("alg:" + alg.id(), path, alg.displayName(), alg.provider().name(),
                       alg.provider().id()))
    return sorted(result, key=lambda r: r[1].lower())

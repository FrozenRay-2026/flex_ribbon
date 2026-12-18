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
"""User settings of the ribbon, stored as differences from the default
layout. This module is plain Python (no Qt).

Layout: [{id, title, hidden, custom, default_current, groups: [
         {id, title, hidden, show_title, custom, items: [
          {key, ref, label, default_label, size, show_label, icon,
           hidden, custom, column_break}]}]}]
"""

import copy
import uuid

SIZES = ("L", "M", "S")
# "color": background color ("#rrggbb" or ""); "icon" of a tab or group: its
# tile image (repeated as the background)
TAB_PROPS = ("title", "hidden", "color", "icon")
GROUP_PROPS = ("title", "hidden", "show_title", "color", "icon")
ITEM_PROPS = ("label", "size", "show_label", "show_icon", "icon", "tooltip",
              "hidden")


QUICK_DEFAULT = ("mActionOpenProject", "mActionSaveProject",
                 "mActionSelectFeatures", "mActionIdentify")
RIGHT_KEYS = ("settings", "menubar", "toggle", "menu")
MOVE_OPTIONS = ("move_tab", "move_group", "move_button")  # the ribbon box does not move
FONT_DEFAULT = {"family": "", "size": 0, "bold": False, "color": ""}


def empty_config():
    return {"version": 2, "tabs": {}, "groups": {}, "items": {},
            "deleted": {"tabs": [], "groups": [], "items": []}}


def new_quick(ref, label=""):
    return {"ref": ref, "default_label": label, "hidden": False,
            "show_icon": True, "icon": "", "tooltip": ""}


TOOLTIP_MODES = ("off", "qgis", "custom", "custom_qgis")


def _tooltip_mode(given):
    """How button tooltips are shown: off / qgis (QGIS's own) / custom (the
    ones set here; none if empty) / custom_qgis (the ones set here, QGIS's
    own if empty). Settings of older versions only had an on/off switch."""
    mode = given.get("tooltip_mode")
    if mode in TOOLTIP_MODES:
        return mode
    return "qgis" if given.get("tooltips", True) else "off"


def settings_of(config):
    """(quick access, right button settings, options), defaults filled in."""
    saved = config.get("quick")
    if saved is None:
        saved = [{"ref": ref} for ref in QUICK_DEFAULT]
    quick = [dict(new_quick(q["ref"]), **q) for q in saved]
    right = {k: dict({"icon": "", "tooltip": ""}, **config.get("right", {}).get(k, {}))
             for k in RIGHT_KEYS}
    given = config.get("options", {})
    options = {"quick_size": given.get("quick_size", "S"),
               "show_on_startup": given.get("show_on_startup", True),
               "tooltip_mode": _tooltip_mode(given),
               **{k: bool(given.get(k, True)) for k in MOVE_OPTIONS},
               "lock_color": bool(given.get("lock_color", False)),
               "fonts": {k: dict(FONT_DEFAULT, **given.get("fonts", {}).get(k, {}))
                         for k in ("tab", "group", "button")}}
    return quick, right, options


def new_id():
    return "user:" + uuid.uuid4().hex[:12]


def new_tab(title):
    return {"id": new_id(), "title": title, "hidden": False, "custom": True,
            "color": "", "icon": "", "default_current": False, "groups": []}


def new_group(title):
    return {"id": new_id(), "title": title, "hidden": False, "show_title": True,
            "color": "", "icon": "", "custom": True, "items": []}


def new_item(ref, default_label, size="M"):
    return {"key": new_id(), "ref": ref, "label": "",
            "default_label": default_label, "size": size, "show_label": True,
            "show_icon": True, "icon": "", "tooltip": "", "hidden": False, "custom": True,
            "column_break": False}


def merge_order(current, saved):
    """Saved order of ids; ids not in it (e.g. from a newly installed
    plugin) follow their predecessor in the current order."""
    present = set(current)
    result = [i for i in saved if i in present]
    previous = None
    for i in current:
        if i not in result:
            pos = result.index(previous) + 1 if previous in result else 0
            result.insert(pos, i)
        previous = i
    return result


def _index(layout):
    """(tabs, groups, items) by id, each value (node, parent id)."""
    for tab in layout:
        tab.setdefault("color", "")
        tab.setdefault("icon", "")
        for group in tab["groups"]:
            group.setdefault("color", "")
            group.setdefault("icon", "")
    tabs, groups, items = {}, {}, {}
    for tab in layout:
        tabs[tab["id"]] = (tab, None)
        for group in tab["groups"]:
            groups[group["id"]] = (group, tab["id"])
            for item in group["items"]:
                items[item["key"]] = (item, group["id"])
    return tabs, groups, items


def apply(default, config):
    """The layout to show: default with the user's settings applied."""
    tabs, groups, items = _index(copy.deepcopy(default))

    def overlay(nodes, saved, props, parent_key, factory):
        for key, data in saved.items():
            if key not in nodes:
                if not data.get("custom"):
                    continue  # e.g. of a plugin that is not installed now
                nodes[key] = (factory(key, data), data.get(parent_key))
            node, parent = nodes[key]
            new_parent = data.get(parent_key)
            if parents_of.get(parent_key) is not None \
                    and new_parent not in parents_of[parent_key]:
                new_parent = None  # e.g. moved into something that is gone
            node.update({p: data[p] for p in props if p in data})
            nodes[key] = (node, new_parent or parent)

    parents_of = {"tab": tabs, "group": groups}

    def make_tab(key, data):
        return dict(new_tab(""), id=key)

    def make_group(key, data):
        return dict(new_group(""), id=key)

    def make_item(key, data):
        return dict(new_item(data["ref"], data.get("default_label", "")), key=key)

    overlay(tabs, config.get("tabs", {}), TAB_PROPS, "parent", make_tab)
    overlay(groups, config.get("groups", {}), GROUP_PROPS, "tab", make_group)
    overlay(items, config.get("items", {}), ITEM_PROPS, "group", make_item)

    def arrange(nodes, parents, order_of, child_key):
        default_nodes = list(nodes)
        for pid, parent in parents.items():
            members = [k for k in default_nodes if nodes[k][1] == pid]
            order = merge_order(members, order_of(pid))
            parent[0][child_key] = [nodes[k][0] for k in order]

    arrange(items, groups,
            lambda g: config.get("groups", {}).get(g, {}).get("order", []), "items")
    arrange(groups, tabs,
            lambda t: config.get("tabs", {}).get(t, {}).get("order", []), "groups")
    order = merge_order(list(tabs), config.get("tab_order", []))
    result = [tabs[k][0] for k in order]
    # Deleted tabs, groups and buttons
    gone = config.get("deleted", {})
    result = [t for t in result if t["id"] not in gone.get("tabs", [])]
    for tab in result:
        tab["groups"] = [g for g in tab["groups"] if g["id"] not in gone.get("groups", [])]
        for group in tab["groups"]:
            group["items"] = [i for i in group["items"]
                              if i["key"] not in gone.get("items", [])]
    return result


def diff(default, edited, old=None):
    """The settings that turn default into edited. Entries of old for things
    missing right now (uninstalled plugins) are kept."""
    old = old or empty_config()
    d_tabs, d_groups, d_items = _index(default)
    e_tabs, e_groups, e_items = _index(edited)
    config = empty_config()
    for section, edited_nodes, default_nodes in (
            ("tabs", e_tabs, d_tabs), ("groups", e_groups, d_groups),
            ("items", e_items, d_items)):
        before = old.get("deleted", {}).get(section, [])
        config["deleted"][section] = [k for k in default_nodes if k not in edited_nodes] \
            + [k for k in before if k not in default_nodes and k not in edited_nodes]

    def compare(section, edited_nodes, default_nodes, props, parent_key,
                child_key, id_key):
        # Missing right now (e.g. an uninstalled plugin): keep what was saved
        for key, data in old.get(section, {}).items():
            if key in edited_nodes or key in default_nodes \
                    or key in config["deleted"][section]:
                continue
            parent = data.get(parent_key) or ""
            missing_parent = parent and not parent.startswith("user:") \
                and parent not in (d_tabs if parent_key == "tab" else d_groups)
            if not data.get("custom") or missing_parent:
                config[section][key] = data
        for key, (node, parent) in edited_nodes.items():
            data = {}
            if key in default_nodes:
                base, base_parent = default_nodes[key]
                data = {p: node[p] for p in props if node[p] != base[p]}
                if parent != base_parent:
                    data[parent_key] = parent
            else:
                base = None
                data = {p: node[p] for p in props}
                data["custom"] = True
                if parent is not None:
                    data[parent_key] = parent
                if "ref" in node:
                    data["ref"] = node["ref"]
                    data["default_label"] = node["default_label"]
            if child_key:
                order = [c[id_key] for c in node[child_key]]
                if base is None or order != [c[id_key] for c in base[child_key]]:
                    data["order"] = order
            if data:
                config[section][key] = data

    compare("tabs", e_tabs, d_tabs, TAB_PROPS, "parent", "groups", "id")
    compare("groups", e_groups, d_groups, GROUP_PROPS, "tab", "items", "key")
    compare("items", e_items, d_items, ITEM_PROPS, "group", None, None)
    order = [t["id"] for t in edited]
    if order != [t["id"] for t in default]:
        config["tab_order"] = order
    return config

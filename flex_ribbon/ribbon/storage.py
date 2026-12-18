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
"""Templates of ribbon settings. Plain Python (no Qt).

A template is a folder holding settings.json, history.json and icons/.
Local ones live in the QGIS profile (so plugin updates keep them), project
ones in ribbon_templates beside the project file. In memory icon paths are
absolute; in files they are "icons/<name>".
"""

import copy
import json
import os
import shutil
import tempfile
import uuid
import zipfile

from . import i18n
from .i18n import tr
from .config import empty_config

HISTORY_DEPTH = 2
ICON_TYPES = (".svg", ".png", ".jpg", ".jpeg", ".ico")
MAX_FILE = 5 * 1024 * 1024
DEFAULT_NAME = "Standard"
FIRST_NAME = "マイ設定"  # the local copy made on the first run
# The parts of a template that "reset" can replace
RESET_PARTS = {
    "layout": ("tabs", "groups", "items", "tab_order", "deleted"),
    "quick": ("quick", "right"),
    "options": ("options",),
}


class Changed(ValueError):
    """The settings file was changed by someone else since it was read."""
# Templates shipped in the plugin folder: Standard (the shared template) and
# Simple (the fewest functions)
BUNDLED_ROOT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")
BUNDLED_NAMES = ("Standard", "Simple")
SEARCH_HISTORY = 10


def bundled(name, language=None):
    """language: "ja" / "en" (default: the plugin's language)."""
    if name not in BUNDLED_NAMES:
        raise ValueError(tr('不明なテンプレートです。'))
    # English has its own Standard / Simple (text translated, ids the same)
    if (language or i18n.language()) == "en":
        english = os.path.join(BUNDLED_ROOT, "en", name)
        if os.path.isdir(english):
            return english
    return os.path.join(BUNDLED_ROOT, name)


def _read(path, fallback):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(fallback)) else fallback
    except (OSError, ValueError):
        return fallback


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def _icon_holders(config):
    # tabs and groups keep their tile image as "icon" as well
    yield from config.get("tabs", {}).values()
    yield from config.get("groups", {}).values()
    yield from config.get("items", {}).values()
    yield from config.get("quick") or []
    yield from config.get("right", {}).values()


def check_name(name):
    name = name.strip().rstrip(".")
    if not name or name.startswith(".") or any(c in name for c in '\\/:*?"<>|') \
            or len(name) > 60:
        raise ValueError(tr('使えないテンプレート名です。'))
    return name


class Store:
    def __init__(self, base, project_folder=lambda: None, legacy=None):
        """project_folder: returns the folder of the open project, or None.
        legacy: settings folder of version 0.6.0 (taken over once)."""
        self.base = base
        self.project_folder = project_folder
        self.legacy = legacy
        self.error = None
        self._seen = {}  # settings.json path -> modification time when read

    def _stamp(self, path):
        try:
            self._seen[path] = os.stat(path).st_mtime_ns
        except OSError:
            self._seen.pop(path, None)

    # Where

    def _pref(self):
        return _read(os.path.join(self.base, "plugin_settings.json"), {})

    def _set_pref(self, **values):
        _write(os.path.join(self.base, "plugin_settings.json"),
               dict(self._pref(), **values))

    def search_state(self):
        """The last search text of the Add Button dialog and its history."""
        pref = self._pref()
        return {"text": pref.get("search_text", ""),
                "history": list(pref.get("search_history", []))[:SEARCH_HISTORY]}

    def remember_search(self, text):
        text = text.strip()
        history = [t for t in self.search_state()["history"] if t != text]
        if text:
            history.insert(0, text)
        self._set_pref(search_text=text, search_history=history[:SEARCH_HISTORY])

    def language(self):
        return self._pref().get("language", "ja")

    def set_language(self, code):
        self._set_pref(language=code)

    def location(self):
        """"project" if this project's ribbon_templates/selected.json says so
        (and has templates), else "local". Each project decides for itself."""
        return self.location_at(self.project_folder())

    def location_at(self, folder):
        root = os.path.join(folder, "ribbon_templates") if folder else None
        marker = _read(os.path.join(root, "selected.json"), {}) if root else {}
        if marker.get("location", "project") == "project" and self._names_in(root):
            return "project"
        return "local"

    def copy_project_templates(self, source_folder, target_folder):
        """Copy the ribbon_templates of a project next to another project."""
        target = os.path.join(target_folder, "ribbon_templates")
        if os.path.exists(target):
            raise ValueError(tr('コピー先にribbon_templatesがあります。'))
        shutil.copytree(os.path.join(source_folder, "ribbon_templates"), target)

    def project_root(self):
        folder = self.project_folder()
        return os.path.join(folder, "ribbon_templates") if folder else None

    def _names_in(self, root):
        if not root or not os.path.isdir(root):
            return []
        return sorted(n for n in os.listdir(root)
                      if os.path.isfile(os.path.join(root, n, "settings.json")))

    def uses_project(self):
        return self.location() == "project"

    def _mark(self, **values):
        """Update the project's selected.json (template name and location)."""
        path = os.path.join(self.project_root(), "selected.json")
        _write(path, dict(_read(path, {}), **values))

    def root(self):
        return self.project_root() if self.uses_project() \
            else os.path.join(self.base, "templates")

    def names(self):
        if not self.uses_project():
            self._prepare()
        return self._names_in(self.root())

    def current(self):
        names = self.names()
        if self.uses_project():
            name = _read(os.path.join(self.root(), "selected.json"), {}).get("template")
        else:
            name = self._pref().get("template")
        return name if name in names else names[0]

    def select(self, name):
        if self.uses_project():
            self._mark(template=name)
        else:
            self._set_pref(template=name)

    def set_location(self, location):
        root = self.project_root()
        if location == "project":
            if not root:
                raise ValueError(tr('先にプロジェクトを保存してください。'))
            if not self._names_in(root):
                name, source = self.current(), self.folder()
                self._copy(source, os.path.join(root, name))
                self._mark(template=name, location="project")
            else:
                self._mark(location="project")
        elif root and os.path.isdir(root):
            # this project keeps its templates but uses the local ones
            self._mark(location="local")

    def folder(self, name=None):
        return os.path.join(self.root(), name or self.current())

    def _prepare(self):
        """Make sure there is a local template (first run)."""
        root = os.path.join(self.base, "templates")
        if self._names_in(root):
            return
        old = os.path.join(self.legacy or "", "ribbon_config.json")
        if self.legacy and os.path.isfile(old):
            self._migrate(old, os.path.join(root, tr('以前の設定')))
            self._set_pref(template=tr('以前の設定'))
        else:
            self._copy(bundled(DEFAULT_NAME), os.path.join(root, tr(FIRST_NAME)))
            self._set_pref(template=tr(FIRST_NAME))

    def _migrate(self, path, folder):
        data = _read(path, {})
        config = empty_config()
        for key in ("tabs", "groups", "items", "tab_order"):
            if key in data:
                config[key] = data[key]
        icons = data.get("quick_icons", {})
        refs = {"open": "mActionOpenProject", "save": "mActionSaveProject",
                "select": "mActionSelectFeatures", "identify": "mActionIdentify"}
        config["quick"] = [{"ref": ref, "icon": icons.get(k, "")}
                           for k, ref in refs.items()]
        config["right"] = {new: {"icon": icons[old]} for old, new in (
            ("settings", "settings"), ("menubar", "menubar"),
            ("toggle", "toggle"), ("hamburger", "menu")) if icons.get(old)}
        legacy_icons = os.path.join(os.path.dirname(path), "icons")
        os.makedirs(os.path.join(folder, "icons"), exist_ok=True)
        for node in _icon_holders(config):
            name = os.path.basename(node.get("icon") or "")
            if name and os.path.isfile(os.path.join(legacy_icons, name)):
                shutil.copyfile(os.path.join(legacy_icons, name),
                                os.path.join(folder, "icons", name))
                node["icon"] = "icons/" + name
            else:
                node["icon"] = ""
        _write(os.path.join(folder, "settings.json"), config)

    # Reading and writing

    def _to_memory(self, config, folder):
        config = copy.deepcopy(config)
        for node in _icon_holders(config):
            if node.get("icon"):
                # Only files of this template's own icon folder
                node["icon"] = os.path.join(folder, "icons", os.path.basename(node["icon"]))
        return config

    def _to_file(self, config, folder):
        config = copy.deepcopy(config)
        icons = os.path.join(folder, "icons")
        for node in _icon_holders(config):
            path = node.get("icon")
            if not path:
                continue
            if os.path.dirname(os.path.abspath(path)) != os.path.abspath(icons):
                if not os.path.isfile(path):
                    node["icon"] = ""
                    continue
                os.makedirs(icons, exist_ok=True)
                name = uuid.uuid4().hex + os.path.splitext(path)[1].lower()
                shutil.copyfile(path, os.path.join(icons, name))
                path = name
            node["icon"] = "icons/" + os.path.basename(path)
        return config

    def load(self):
        self.error = None
        folder = self.folder()
        path = os.path.join(folder, "settings.json")
        data = _read(path, {})
        if data.get("version") != 2:
            self.error = path
            if os.path.isfile(path):
                shutil.copyfile(path, path + ".bak")
            return empty_config()
        self._stamp(path)
        return self._to_memory(data, folder)

    def history(self):
        return _read(os.path.join(self.folder(), "history.json"), [])

    def redo_stack(self):
        return _read(os.path.join(self.folder(), "redo.json"), [])

    def save(self, config, force=False):
        """force: overwrite even if the file changed since it was read."""
        folder = self.folder()
        path = os.path.join(folder, "settings.json")
        if not force and path in self._seen:
            try:
                changed = os.stat(path).st_mtime_ns != self._seen[path]
            except OSError:
                changed = False
            if changed:
                raise Changed(tr('設定ファイルが、別のQGISなどで変更されています。'))
        previous = _read(os.path.join(folder, "settings.json"), {})
        new = self._to_file(config, folder)
        if previous and previous != new:
            _write(os.path.join(folder, "history.json"),
                   (self.history() + [previous])[-HISTORY_DEPTH:])
            # a new change ends what could be redone
            try:
                os.remove(os.path.join(folder, "redo.json"))
            except OSError:
                pass
        _write(path, new)
        self._stamp(path)
        self._clean_icons(folder)

    def _clean_icons(self, folder):
        """Delete images no longer used by the settings or their history."""
        icons = os.path.join(folder, "icons")
        if not os.path.isdir(icons):
            return
        text = ""
        for name in ("settings.json", "history.json", "redo.json"):
            try:
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    text += f.read()
            except OSError:
                pass
        for name in os.listdir(icons):
            if name not in text:
                try:
                    os.remove(os.path.join(icons, name))
                except OSError:
                    pass

    def undo(self):
        history = self.history()
        if history:
            folder = self.folder()
            path = os.path.join(folder, "settings.json")
            redo = (self.redo_stack() + [_read(path, {})])[-HISTORY_DEPTH:]
            _write(path, history.pop())
            self._stamp(path)
            _write(os.path.join(folder, "history.json"), history)
            _write(os.path.join(folder, "redo.json"), redo)
            self._clean_icons(folder)

    def redo(self):
        """Take back the last undo."""
        redo = self.redo_stack()
        if redo:
            folder = self.folder()
            path = os.path.join(folder, "settings.json")
            history = (self.history() + [_read(path, {})])[-HISTORY_DEPTH:]
            _write(path, redo.pop())
            self._stamp(path)
            _write(os.path.join(folder, "history.json"), history)
            _write(os.path.join(folder, "redo.json"), redo)
            self._clean_icons(folder)

    def reset(self, kind=DEFAULT_NAME, parts=tuple(RESET_PARTS)):
        """Replace parts of the current template ("layout", "quick",
        "options") with those of a bundled one (Standard or Simple); the
        current settings stay available through undo."""
        self._merge(bundled(kind), parts, tr('同梱のテンプレートが読み込めません。'))

    def _merge(self, source, parts, unreadable):
        data = _read(os.path.join(source, "settings.json"), {})
        if data.get("version") != 2:
            raise ValueError(unreadable)
        if not parts:
            raise ValueError(tr('置き換える項目を選んでください。'))
        new = self._to_memory(data, source)
        merged = self.load()
        for part in parts:
            for key in RESET_PARTS[part]:
                if key in new:
                    merged[key] = new[key]
                else:
                    merged.pop(key, None)
        self.save(merged)

    # Template operations

    def _copy(self, source, target):
        os.makedirs(target, exist_ok=True)
        if os.path.isdir(os.path.join(source, "icons")):
            shutil.copytree(os.path.join(source, "icons"),
                            os.path.join(target, "icons"), dirs_exist_ok=True)
        shutil.copyfile(os.path.join(source, "settings.json"),
                        os.path.join(target, "settings.json"))

    def _new_folder(self, name):
        name = check_name(name)
        self.names()
        target = os.path.join(self.root(), name)
        if os.path.exists(target):
            raise ValueError(tr('同じ名前のテンプレートがあります。'))
        return name, target

    def create(self, name, base=DEFAULT_NAME, language=None):
        """base: Standard, Simple, or "current" (a copy of the one in use).
        language: "ja" / "en" for Standard and Simple."""
        source = self.folder() if base == "current" else bundled(base, language)
        name, target = self._new_folder(name)
        self._copy(source, target)
        self.select(name)

    def rename(self, old, new):
        source = self.folder(old)
        new, target = self._new_folder(new)
        os.rename(source, target)
        self.select(new)

    def delete(self, name):
        if len(self.names()) <= 1:
            raise ValueError(tr('最後のテンプレートは削除できません。'))
        shutil.rmtree(self.folder(name))
        self.select(self._names_in(self.root())[0])

    def export_zip(self, path, name=None):
        """Write a template (the one in use by default) to a ZIP."""
        name = name or self.current()
        folder = self.folder(name)
        data = _read(os.path.join(folder, "settings.json"), {})
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(os.path.join(folder, "settings.json"), f"{name}/settings.json")
            for icon in sorted({n["icon"] for n in _icon_holders(data) if n.get("icon")}):
                source = os.path.join(folder, "icons", os.path.basename(icon))
                if os.path.isfile(source):
                    archive.write(source, f"{name}/icons/{os.path.basename(icon)}")

    def _read_zip(self, path, target=None, stem=None):
        """Check a template ZIP and return its name. With target, the
        template is also unpacked into that folder (only settings.json and
        image files directly in icons/ are taken from it)."""
        with zipfile.ZipFile(path) as archive:
            found = [n for n in archive.namelist()
                     if n.split("/")[-1] == "settings.json" and n.count("/") <= 1]
            if len(found) != 1:
                raise ValueError(tr('テンプレートのZIPではありません。'))
            prefix = found[0][: -len("settings.json")]
            files = {"settings.json": found[0]}
            for n in archive.namelist():
                rest = n[len(prefix):] if n.startswith(prefix) else ""
                base = rest[len("icons/"):]
                if rest.startswith("icons/") and base and "/" not in base \
                        and "\\" not in base and base.lower().endswith(ICON_TYPES):
                    files[rest] = n
            if len(files) > 500 or any(
                    archive.getinfo(n).file_size > MAX_FILE for n in files.values()):
                raise ValueError(tr('ZIPの中身が大きすぎます。'))
            data = json.loads(archive.read(found[0]).decode("utf-8"))
            if not isinstance(data, dict) or data.get("version") != 2:
                raise ValueError(tr('対応していない形式の設定です。'))
            name = check_name(prefix.strip("/") or os.path.splitext(os.path.basename(path))[0])
            if target:
                for relative, member in files.items():
                    out = os.path.join(target, *relative.split("/"))
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    with open(out, "wb") as f:
                        f.write(archive.read(member))
        return name

    def zip_name(self, path):
        """The template name in a ZIP (raises ValueError if it is not one)."""
        try:
            return self._read_zip(path)
        except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError(tr('テンプレートのZIPではありません。'))

    def apply_zip(self, path, parts):
        """Put parts ("layout", "quick", "options") of the template in a ZIP
        into the current template (undo brings the old settings back)."""
        temp = tempfile.mkdtemp(prefix="ribbon_zip_")
        try:
            self._read_zip(path, temp)
            self._merge(temp, parts, tr('対応していない形式の設定です。'))
        finally:
            shutil.rmtree(temp, ignore_errors=True)

    def import_zip(self, path, destination=None, name=None):
        """Add the template of a ZIP and select it. destination: a folder
        to put it in instead (then it is not selected). name: the name to
        give it (a number is added if it is taken)."""
        folder = destination or self.root()
        taken = self.names() if not destination else self._names_in(folder)
        found = self.zip_name(path)
        stem = check_name(name) if name else found
        name, number = stem, 2
        while name in taken:
            name, number = f"{stem}({number})", number + 1
        self._read_zip(path, os.path.join(folder, name))
        if not destination:
            self.select(name)
        return name

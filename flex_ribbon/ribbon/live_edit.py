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
"""Editing the ribbon on the ribbon itself: context menus, drag and drop of
buttons, groups and tabs. The layout operations at the top are plain Python
(no Qt); they change a layout as returned by config.apply()."""

from qgis.PyQt import sip
from qgis.PyQt.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, QRect, Qt, QTimer,
)
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QApplication, QColorDialog, QFileDialog, QGraphicsOpacityEffect, QInputDialog,
    QLabel, QMenu, QMessageBox,
)

from . import config as cfg
from .groups import fill_columns
from .i18n import tr



# Layout operations

def find_tab(layout, tab_id):
    return next((t for t in layout if t["id"] == tab_id), None)


def find_group(layout, group_id):
    for tab in layout:
        for group in tab["groups"]:
            if group["id"] == group_id:
                return group, tab
    return None, None


def find_item(layout, key):
    for tab in layout:
        for group in tab["groups"]:
            for item in group["items"]:
                if item["key"] == key:
                    return item, group, tab
    return None, None, None


def move_item(layout, key, group_id, before=None):
    """Move a button into a group, in front of the button `before` (or last)."""
    item, old, _ = find_item(layout, key)
    group = find_group(layout, group_id)[0]
    if item is None or group is None or key == before:
        return False
    old["items"].remove(item)
    index = next((i for i, x in enumerate(group["items"]) if x["key"] == before),
                 len(group["items"]))
    group["items"].insert(index, item)
    return True


def move_group(layout, group_id, tab_id, before=None):
    """Move a group to a tab, in front of the group `before` (or last)."""
    group, old = find_group(layout, group_id)
    tab = find_tab(layout, tab_id)
    if group is None or tab is None or group_id == before:
        return False
    old["groups"].remove(group)
    index = next((i for i, x in enumerate(tab["groups"]) if x["id"] == before),
                 len(tab["groups"]))
    tab["groups"].insert(index, group)
    return True


def reorder_tabs(layout, ids):
    """Show the tabs in the order of ids (the visible ones); hidden tabs keep
    their place next to their predecessor."""
    order = cfg.merge_order([t["id"] for t in layout], ids)
    layout.sort(key=lambda t: order.index(t["id"]))
    return True


# Qt part

def _ancestors(widget):
    out = []
    while widget is not None:
        out.append(widget)
        widget = widget.parentWidget()
    return out


def _hit(entries, pos):
    """The key of the entry nearest to pos, and whether pos is before it.
    entries: [(key, center)] in the coordinate system of pos."""
    best = None
    for key, center in entries:
        distance = (center - pos).manhattanLength()
        if best is None or distance < best[0]:
            best = (distance, key, center)
    if best is None:
        return None, True
    dx, dy = pos.x() - best[2].x(), pos.y() - best[2].y()
    before = dx < 0 if abs(dx) > abs(dy) else dy < 0
    return best[1], before


class LiveEditor(QObject):
    """Installed on the ribbon widget by build_ribbon()."""

    def __init__(self, ribbon):
        super().__init__(ribbon)
        self.ribbon = ribbon
        self._press = None
        self.groups = {}  # group id -> (frame, [(item key, button)])
        self.quick = []
        self._drag = None
        self._anims = []

    # Registration (called while the ribbon is built)

    def add_tab_bar(self, bar):
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(
            lambda pos, bar=bar: self.tab_menu(bar, pos))

    def add_page(self, page, container, tab_id):
        for widget in (container,):
            widget.setProperty("ribbonKind", "page")
            widget.setProperty("ribbonTabId", tab_id)

    def add_group(self, frame, tab_id, group_id, buttons):
        frame.setProperty("ribbonKind", "group")
        frame.setProperty("ribbonGroupId", group_id)
        frame.setProperty("ribbonTabId", tab_id)
        frame.installEventFilter(self)
        frame.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        frame.customContextMenuRequested.connect(
            lambda pos, f=frame: self._frame_menu(f, pos))
        self.groups[group_id] = (frame, buttons)
        for key, button in buttons:
            button.setProperty("ribbonKind", "item")
            button.setProperty("ribbonKey", key)
            button.setProperty("ribbonGroupId", group_id)
            button.setProperty("ribbonTabId", tab_id)
            button.installEventFilter(self)
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda pos, b=button: self.item_menu(b, b.mapToGlobal(pos)))

    def add_quick(self, bar, buttons):
        """The quick access bar: buttons [(index in the settings, button)]."""
        self.quick = buttons
        bar.setProperty("ribbonKind", "quickbar")
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(
            lambda pos, b=bar: self.quick_menu(b, pos))
        for index, button in buttons:
            button.setProperty("ribbonKind", "quick")
            button.setProperty("ribbonQuick", index)
            button.installEventFilter(self)

    # Options

    def _allowed(self, name):
        return self.ribbon.options.get(name, True)

    # Dragging: what is grabbed follows the pointer and the others slide
    # aside to make room, so the result is seen before the mouse is released

    @staticmethod
    def _global(event):
        return event.globalPosition().toPoint() if hasattr(event, "globalPosition") \
            else event.globalPos()

    @staticmethod
    def _local(event):
        return event.position().toPoint() if hasattr(event, "position") else event.pos()

    def eventFilter(self, obj, event):
        kind = obj.property("ribbonKind")
        if kind not in ("item", "group", "quick"):
            return False
        et = event.type()
        types = QEvent.Type
        if et == types.ContextMenu:
            # Handled here for every button, disabled ones included (a
            # disabled widget swallows the event and never emits the signal)
            gpos = event.globalPos()
            if kind == "item":
                self.item_menu(obj, gpos)
            elif kind == "quick":
                bar = obj.parentWidget()
                while bar is not None and bar.property("ribbonKind") != "quickbar":
                    bar = bar.parentWidget()
                if bar is None:
                    return False
                self.quick_menu(bar, bar.mapFromGlobal(gpos))
            else:
                self._frame_menu(obj, obj.mapFromGlobal(gpos))
            return True
        if et == types.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            if kind == "group":
                child = obj.childAt(self._local(event))
                while child is not None and child is not obj:
                    if child.property("ribbonKind") == "item":
                        return False  # (a disabled button): not the group's
                    child = child.parentWidget()
            self._press = (obj, self._global(event))
            # A group takes the press, so it gets the moves. Alt: also drag a
            # button that opens its menu on a click
            return kind == "group" or bool(
                event.modifiers() & Qt.KeyboardModifier.AltModifier)
        if et == types.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
            here = self._global(event)
            if self._drag is not None and self._drag["obj"] is obj:
                self._update(here)
                return True
            if self._press and self._press[0] is obj and \
                    (here - self._press[1]).manhattanLength() >= QApplication.startDragDistance():
                self._begin(obj, here)
                return self._drag is not None
            return False
        if et == types.MouseButtonRelease:
            self._press = None
            if self._drag is not None and self._drag["obj"] is obj:
                self._finish(self._global(event))
                return True
        return False

    def _allowed_kind(self, kind):
        return self._allowed("move_group" if kind == "group" else "move_button")

    def _begin(self, obj, here):
        kind = obj.property("ribbonKind")
        press = self._press[1] if self._press else here
        self._press = None
        if not self._allowed_kind(kind):
            return
        ghost = QLabel(self.ribbon)
        ghost.setPixmap(obj.grab())
        ghost.resize(obj.size())
        ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        shadow = QGraphicsOpacityEffect(ghost)
        shadow.setOpacity(0.8)
        ghost.setGraphicsEffect(shadow)
        mark = QGraphicsOpacityEffect(obj)  # the place it leaves
        mark.setOpacity(0.25)
        obj.setGraphicsEffect(mark)
        self._drag = {"obj": obj, "kind": kind, "ghost": ghost,
                      "offset": obj.mapFromGlobal(press), "start": self._place(obj)}
        ghost.show()
        ghost.raise_()
        self._update(here)

    def _place(self, obj):
        """Where the grabbed thing is now, to see whether it moved."""
        kind = obj.property("ribbonKind")
        if kind == "item":
            frame = self._frame_of(obj)
            keys = [b.property("ribbonKey") for b, _, _ in frame.buttons]
            index = keys.index(obj.property("ribbonKey"))
            return (frame.property("ribbonGroupId"),
                    keys[index + 1] if index + 1 < len(keys) else None)
        order = self._row_order(obj)
        index = order.index(obj)
        return (order[index + 1] if index + 1 < len(order) else None,)

    def _frame_of(self, button):
        gid = button.property("ribbonGroupId")
        return self.groups[gid][0]

    def _row_layout(self, obj):
        return obj.parentWidget().layout()

    def _row_order(self, obj):
        layout = self._row_layout(obj)
        return [layout.itemAt(i).widget() for i in range(layout.count())
                if layout.itemAt(i).widget() is not None
                and layout.itemAt(i).widget().property("ribbonKind") in ("group", "quick")]

    def _update(self, here):
        state = self._drag
        state["ghost"].move(self.ribbon.mapFromGlobal(here) - state["offset"])
        state["ghost"].raise_()
        if state["kind"] == "item":
            self._move_item_live(state["obj"], here)
        else:
            self._move_row_live(state["obj"], here)

    def _frames(self):
        page = self.ribbon.currentWidget()
        return [f for f, _ in self.groups.values()
                if f.isVisible() and page is not None and f.property(
                    "ribbonTabId") == page.property("ribbonTabId")]

    def _slide(self, widgets, change, grabbed):
        """Run change() (which rearranges the layouts) and slide the widgets
        from where they were to where they are now."""
        for animation in self._anims:
            if not sip.isdeleted(animation):  # its widget may be gone (a refresh)
                animation.stop()
        self._anims = []
        old = {w: w.mapToGlobal(QPoint(0, 0)) for w in widgets if w is not grabbed}
        change()
        # parent layouts first: they give the children their sizes
        parents = []
        for w in list(widgets) + [grabbed]:
            parent = w.parentWidget()
            if parent is not None and parent not in parents:
                parents.append(parent)
        for parent in sorted(parents, key=lambda w: len(_ancestors(w))):
            if parent.layout() is not None:
                parent.layout().activate()
        for frame in self._frames():
            frame.layout().activate()
            frame.holder.layout().activate()
        for w, point in old.items():
            start = w.parentWidget().mapFromGlobal(point)
            end = w.pos()
            if start == end:
                continue
            w.move(start)
            animation = QPropertyAnimation(w, b"pos", w)
            animation.setDuration(160)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.setStartValue(start)
            animation.setEndValue(end)
            animation.start()
            self._anims.append(animation)

    def _move_item_live(self, obj, here):
        target = None
        for frame in self._frames():
            if frame.rect().contains(frame.mapFromGlobal(here)):
                target = frame
                break
        if target is None:
            return
        local = target.mapFromGlobal(here)
        others = [e for e in target.buttons if e[0] is not obj]
        entries = [(i, e[0].mapTo(target, e[0].rect().center()))
                   for i, e in enumerate(others) if e[0].isVisible()]
        slot, before = _hit(entries, local)
        index = len(others) if slot is None else (slot if before else slot + 1)
        old = self._frame_of(obj)
        mine = next(e for e in old.buttons if e[0] is obj)
        if old is target and [e[0] for e in target.buttons].index(obj) == index:
            return
        frames = self._frames()
        widgets = list(frames) + [e[0] for f in frames for e in f.buttons]

        def change():
            if old is not target:
                fill_columns(old, [e for e in old.buttons if e[0] is not obj])
                obj.setParent(target.holder)
                obj.setProperty("ribbonGroupId", target.property("ribbonGroupId"))
            fill_columns(target, others[:index] + [mine] + others[index:])
            obj.show()

        self._slide(widgets, change, obj)

    def _move_row_live(self, obj, here):
        """Groups of a tab, or the quick access buttons: one row."""
        layout = self._row_layout(obj)
        local = obj.parentWidget().mapFromGlobal(here)
        order = self._row_order(obj)
        others = [w for w in order if w is not obj]
        index = sum(1 for w in others if w.geometry().center().x() < local.x())
        if order.index(obj) == index:
            return

        def change():
            layout.removeWidget(obj)
            layout.insertWidget(index, obj)

        self._slide(order, change, obj)

    def _finish(self, here):
        state, self._drag = self._drag, None
        obj, kind = state["obj"], state["kind"]
        state["ghost"].deleteLater()
        obj.setGraphicsEffect(None)
        if hasattr(obj, "setDown"):
            obj.setDown(False)
        if kind == "item":
            key = obj.property("ribbonKey")
            gid, before = self._place(obj)
            if (gid, before) != state["start"] and self.ribbon.apply_edit is not None:
                edit = self.ribbon.apply_edit
                QTimer.singleShot(0, lambda: edit(
                    lambda layout: move_item(layout, key, gid, before)))
            return
        if kind == "group":
            gid = obj.property("ribbonGroupId")
            bar = self.ribbon.tabBar()
            index = bar.tabAt(bar.mapFromGlobal(here))
            if index >= 0 and self.ribbon.widget(index) is not self.ribbon.currentWidget() \
                    and self.ribbon.apply_edit is not None:
                tab_id = self.ribbon.widget(index).property("ribbonTabId")
                self.ribbon.show_tab(tab_id)
                edit = self.ribbon.apply_edit
                QTimer.singleShot(0, lambda: edit(
                    lambda layout: move_group(layout, gid, tab_id)))
                return
            (after,) = self._place(obj)
            if (after,) != state["start"] and self.ribbon.apply_edit is not None:
                tab_id = obj.property("ribbonTabId")
                before = after.property("ribbonGroupId") if after is not None else None
                edit = self.ribbon.apply_edit
                QTimer.singleShot(0, lambda: edit(
                    lambda layout: move_group(layout, gid, tab_id, before)))
            return
        # quick access: the new order of the visible buttons
        if self._place(obj) == state["start"] or self.ribbon.apply_quick_edit is None:
            return
        order = [w.property("ribbonQuick") for w in self._row_order(obj)]

        def move(quick, _options):
            ids = cfg.merge_order(list(range(len(quick))), order)
            quick[:] = [quick[i] for i in ids]

        edit = self.ribbon.apply_quick_edit
        QTimer.singleShot(0, lambda: edit(move))

    def _settings_entry(self, menu):
        """Every right-click menu ends with the way to the settings."""
        menu.addSeparator()
        action = menu.addAction(tr('リボンの設定を開く…'))
        action.triggered.connect(lambda *_: self.ribbon.open_settings
                                 and self.ribbon.open_settings())

    def _edit(self, fn):
        if self.ribbon.apply_edit is not None:
            QTimer.singleShot(0, lambda: self.ribbon.apply_edit(fn))

    def _ask_name(self, title, current):
        text, ok = QInputDialog.getText(
            self.ribbon.main_window, tr('FlexRibbon'), title, text=current)
        return text.strip() if ok and text.strip() else None

    def _color_actions(self, menu, change):
        """Menu entries for the background color and tile image. change(fn)
        calls fn(node) on the node of the menu."""
        menu.addSeparator()
        locked = self.ribbon.options.get("lock_color", False)
        for text, slot in (
                (tr('背景色を変更…'), lambda *_: self._choose_color(change)),
                (tr('タイル画像を選ぶ…'), lambda *_: self._choose_tile(change)),
                (tr('背景の色・画像を解除'),
                 lambda *_: change(lambda node: node.update(color="", icon="")))):
            action = menu.addAction(text)
            action.triggered.connect(slot)
            action.setEnabled(not locked)

    def _choose_color(self, change):
        color = QColorDialog.getColor(QColor("#ffffff"), self.ribbon.main_window)
        if color.isValid():
            change(lambda node: node.update(color=color.name()))

    def _choose_tile(self, change):
        from .buttons import load_icon

        path = QFileDialog.getOpenFileName(
            self.ribbon.main_window, tr('タイル画像を選ぶ'), "",
            tr('画像 (*.png *.jpg *.jpeg *.svg *.bmp)'))[0]
        if not path:
            return
        if load_icon(path) is None:
            QMessageBox.warning(self.ribbon.main_window, tr('FlexRibbon'),
                                tr('この画像は読み込めません。'))
            return
        change(lambda node: node.update(icon=path))

    def _add_group_after(self, tab_id, group_id=None):
        def fn(layout):
            tab = find_tab(layout, tab_id)
            if tab is None:
                return
            index = next((i for i, g in enumerate(tab["groups"]) if g["id"] == group_id),
                         len(tab["groups"]) - 1) + 1
            tab["groups"].insert(index, cfg.new_group(tr('新しいグループ')))
        self._edit(fn)

    def tab_menu(self, bar, pos):
        index = bar.tabAt(pos)
        tab_id = self.ribbon.widget(index).property("ribbonTabId") if index >= 0 else None
        menu = QMenu(bar)

        def add_tab(*_):
            def fn(layout):
                position = next((i for i, t in enumerate(layout) if t["id"] == tab_id),
                                len(layout) - 1) + 1
                layout.insert(position, cfg.new_tab(tr('新しいタブ')))
            self._edit(fn)

        menu.addAction(tr('新しいタブを追加')).triggered.connect(add_tab)
        if tab_id is not None:
            def change(fn):
                self._edit(lambda layout: (lambda t: fn(t) if t else None)(find_tab(layout, tab_id)))

            def rename(*_):
                name = self._ask_name(tr('タブ名'), bar.tabText(index))
                if name:
                    change(lambda t: t.update(title=name))

            menu.addAction(tr('新しいグループを追加')).triggered.connect(
                lambda *_: self._add_group_after(tab_id, None))
            menu.addAction(tr('名前を変更…')).triggered.connect(rename)
            menu.addAction(tr('このタブを非表示')).triggered.connect(
                lambda *_: change(lambda t: t.update(hidden=True)))
            self._color_actions(menu, change)
        self._settings_entry(menu)
        menu.exec(bar.mapToGlobal(pos))

    def _frame_menu(self, frame, pos):
        """A click on a disabled button does not reach the button (Qt passes
        it to the group), so find the button under the pointer here."""
        for key, button in self.groups[frame.property("ribbonGroupId")][1]:
            if QRect(button.mapTo(frame, QPoint(0, 0)), button.size()).contains(pos) \
                    and button.isVisible():
                self.item_menu(button, frame.mapToGlobal(pos))
                return
        self.group_menu(frame, frame.mapToGlobal(pos))

    def group_menu(self, frame, global_pos):
        tab_id, gid = frame.property("ribbonTabId"), frame.property("ribbonGroupId")
        menu = QMenu(frame)

        def change(fn):
            self._edit(lambda layout: (lambda g: fn(g) if g else None)(find_group(layout, gid)[0]))

        def add_buttons(*_):
            self.add_buttons(gid, None)

        def rename(*_):
            group = find_group(self.ribbon.shown, gid)[0]
            name = self._ask_name(tr('グループ名'), group["title"] if group else "")
            if name:
                change(lambda g: g.update(title=name))

        menu.addAction(tr('ボタンを追加…')).triggered.connect(add_buttons)
        menu.addAction(tr('新しいグループを追加')).triggered.connect(
            lambda *_: self._add_group_after(tab_id, gid))
        menu.addAction(tr('名前を変更…')).triggered.connect(rename)
        group = find_group(self.ribbon.shown, gid)[0]
        shown = group["show_title"] if group else True
        menu.addAction(tr('グループ名を非表示') if shown else tr('グループ名を表示')).triggered.connect(
            lambda *_: change(lambda g: g.update(show_title=not shown)))
        menu.addAction(tr('このグループを非表示')).triggered.connect(
            lambda *_: change(lambda g: g.update(hidden=True)))
        self._color_actions(menu, change)
        self._settings_entry(menu)
        menu.exec(global_pos)

    def item_menu(self, button, global_pos):
        key, gid = button.property("ribbonKey"), button.property("ribbonGroupId")
        item = find_item(self.ribbon.shown, key)[0]
        if item is None:
            return
        menu = QMenu(button)

        def change(fn):
            self._edit(lambda layout: (lambda i: fn(i) if i else None)(find_item(layout, key)[0]))

        menu.addAction(tr('ボタンを追加…')).triggered.connect(
            lambda *_: self.add_buttons(gid, key))
        icon, label = item["show_icon"], item["show_label"]
        icon_action = menu.addAction(tr('アイコンを非表示') if icon else tr('アイコンを表示'))
        icon_action.triggered.connect(lambda *_: change(lambda i: i.update(show_icon=not icon)))
        label_action = menu.addAction(tr('ラベルを非表示') if label else tr('ラベルを表示'))
        label_action.triggered.connect(lambda *_: change(lambda i: i.update(show_label=not label)))
        # A button needs its icon or its label
        icon_action.setEnabled(not icon or label)
        label_action.setEnabled(not label or icon)
        sizes = menu.addMenu(tr('大きさ'))
        for size, text in (("L", tr('大')), ("M", tr('中')), ("S", tr('小'))):
            action = sizes.addAction(text)
            action.setCheckable(True)
            action.setChecked(item["size"] == size)
            action.triggered.connect(lambda *_, s=size: change(lambda i: i.update(size=s)))
        menu.addAction(tr('このボタンを非表示')).triggered.connect(
            lambda *_: change(lambda i: i.update(hidden=True)))
        self._settings_entry(menu)
        menu.exec(global_pos)

    def quick_menu(self, bar, pos):
        """Right click on the quick access bar. A click on a disabled button
        reaches the bar, so the button under the pointer is found here."""
        index = next((i for i, b in self.quick
                      if QRect(b.mapTo(bar, QPoint(0, 0)), b.size()).contains(pos)), None)
        edit = self.ribbon.apply_quick_edit
        if edit is None:
            return
        menu = QMenu(bar)

        def change(fn):
            QTimer.singleShot(0, lambda: edit(fn))

        menu.addAction(tr('ボタンを追加…')).triggered.connect(
            lambda *_: self.add_quick_buttons(index))
        if index is not None:
            entry = self.ribbon.quick[index]
            shown = entry.get("show_icon", True)
            menu.addAction(tr('アイコンを非表示') if shown else tr('アイコンを表示')).triggered.connect(
                lambda *_: change(lambda q, o: q[index].update(show_icon=not shown)))
            menu.addAction(tr('このボタンを非表示')).triggered.connect(
                lambda *_: change(lambda q, o: q[index].update(hidden=True)))
        sizes = menu.addMenu(tr('大きさ'))
        for size, text in (("L", tr('大')), ("M", tr('中')), ("S", tr('小'))):
            action = sizes.addAction(text)
            action.setCheckable(True)
            action.setChecked(self.ribbon.options["quick_size"] == size)
            action.triggered.connect(
                lambda *_, s=size: QTimer.singleShot(
                    0, lambda: edit(lambda q, o: o.update(quick_size=s), True)))
        self._settings_entry(menu)
        menu.exec(bar.mapToGlobal(pos))

    def add_quick_buttons(self, after_index):
        from .settings_dialog import AddButtonDialog

        ribbon = self.ribbon
        if ribbon.store is None or ribbon.apply_quick_edit is None:
            return
        dialog = AddButtonDialog(
            ribbon.builder.qgis_catalog(), ribbon.store, ribbon.main_window,
            target=tr('クイックアクセス'),
            existing=[e["default_label"] or e["ref"] for e in ribbon.quick if not e["hidden"]])
        if not dialog.exec():
            return
        chosen = dialog.selected()
        if not chosen:
            return

        def add(quick, _options):
            position = len(quick) if after_index is None else after_index + 1
            quick[position:position] = [cfg.new_quick(ref, name) for ref, name in chosen]

        QTimer.singleShot(0, lambda: ribbon.apply_quick_edit(add))

    def add_buttons(self, group_id, after_key):
        """The add-button dialog; new buttons go after after_key."""
        from .settings_dialog import AddButtonDialog

        ribbon = self.ribbon
        group, tab = find_group(ribbon.shown, group_id)
        if group is None or ribbon.store is None:
            return
        dialog = AddButtonDialog(
            ribbon.builder.qgis_catalog(), ribbon.store, ribbon.main_window,
            target=f"{tab['title']} > {group['title']}",
            existing=[i["label"] or i["default_label"] for i in group["items"]])
        if not dialog.exec():
            return
        chosen = dialog.selected()
        if not chosen:
            return

        def fn(layout):
            target = find_group(layout, group_id)[0]
            if target is None:
                return
            index = next((i for i, x in enumerate(target["items"]) if x["key"] == after_key),
                         len(target["items"]) - 1) + 1
            target["items"][index:index] = [cfg.new_item(ref, name) for ref, name in chosen]

        self._edit(fn)


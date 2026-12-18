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
"""The dialog editing the ribbon's tabs, groups and buttons."""

import copy
import os
import zipfile
from pathlib import Path

from qgis.PyQt.QtCore import QSize, Qt, QTimer, QUrl
from qgis.PyQt.QtGui import (
    QBrush, QColor, QDesktopServices, QFontDatabase, QIcon, QPalette,
)
from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QRadioButton, QSpinBox, QStyle,
    QStackedWidget, QStyledItemDelegate, QStyleOptionViewItem, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import i18n
from .i18n import tr
from . import config as cfg
from .actions import clean_text
from .buttons import load_icon
from .model import (
    CORE, PROVIDER_KINDS, plugin_owners, processing_catalog, provider_kind, source_of,
)
from .storage import BUNDLED_NAMES, Changed

ROOT = Path(__file__).parent.parent
HELP_FILES = {"ja": ROOT / "help" / "manual.html", "en": ROOT / "help" / "manual_en.html"}
SIZE_NAMES = {"L": "大（ラベルは下）", "M": "中（ラベルは右）", "S": "小（ラベルは右）"}
RIGHT_NAMES = {"settings": "リボンの設定", "menubar": "メニューバーの表示切替",
               "toggle": "リボンの表示切替", "menu": "≡ メニュー"}
QUICK_NAMES = {"mActionOpenProject": "プロジェクトを開く",
               "mActionSaveProject": "プロジェクトを保存",
               "mActionSelectFeatures": "地物を選択",
               "mActionIdentify": "地物情報表示"}
RIGHT_ICONS = {"settings": "settings.svg", "menubar": "menubar.svg",
               "toggle": "icon.svg", "menu": "hamburger.svg"}
COLORS = {"tab": "#d6e9ff", "group": "#daf2d8", "item": "#ffe4c4",
          "quick": "#ffe4c4", "right": "#ffe4c4"}
USER_ROLE = Qt.ItemDataRole.UserRole
SUFFIX_ROLE = Qt.ItemDataRole.UserRole + 1  # red note after a row's name
SUFFIX_COLOR = "#d00000"
SUFFIX_COLOR_SELECTED = "#ffc0c0"
LEVELS = {"tab": 0, "group": 1, "item": 2}


class _ResetDialog(QDialog):
    """What of the current template a bundled template replaces."""

    PARTS = (("layout", "リボンの並び（タブ・グループ・ボタン）"),
             ("quick", "クイックアクセス"),
             ("options", "フォント・アイコンの大きさなどの設定"))

    def __init__(self, kind, current, parent, title=None):
        super().__init__(parent)
        self.setWindowTitle(title or tr('{0}に戻す').format(kind))
        layout = QVBoxLayout(self)
        self.overwrite = QRadioButton(tr('使用中の「{0}」を置き換える').format(current))
        self.overwrite.setChecked(True)
        self.add = QRadioButton(tr('「{0}」を新しいテンプレートとして追加する').format(kind))
        layout.addWidget(self.overwrite)
        self.boxes = {}
        for key, text in self.PARTS:
            text = tr(text)
            box = QCheckBox(text)
            box.setChecked(True)
            box.setStyleSheet("margin-left: 24px;")
            self.boxes[key] = box
            layout.addWidget(box)
        note = QLabel(tr('\u3000（置き換えは「元に戻す」で取り消せます）'))
        layout.addWidget(note)
        layout.addWidget(self.add)
        self.name = QLineEdit(kind)
        self.name.setEnabled(False)
        row = QHBoxLayout()
        row.addSpacing(24)
        row.addWidget(QLabel(tr('名前')))
        row.addWidget(self.name)
        layout.addLayout(row)
        self.overwrite.toggled.connect(self._switch)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _switch(self, overwrite):
        for box in self.boxes.values():
            box.setEnabled(overwrite)
        self.name.setEnabled(not overwrite)

    def parts(self):
        return tuple(k for k, box in self.boxes.items() if box.isChecked())


class _ZipEdit(QLineEdit):
    """A field that takes a ZIP file dropped on it (like the plugin manager's
    "Install from ZIP")."""

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)

    @staticmethod
    def _zip_of(event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".zip"):
                return path
        return None

    def dragEnterEvent(self, event):
        if self._zip_of(event):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._zip_of(event):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        path = self._zip_of(event)
        if path:
            self.setText(path)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class _LocationDialog(QDialog):
    """Where the templates of the open project are kept."""

    def __init__(self, current, project_saved, parent):
        super().__init__(parent)
        self.setWindowTitle(tr('保存場所を変更'))
        layout = QVBoxLayout(self)
        self.local = QRadioButton(tr('このPCに保存'))
        self.project = QRadioButton(tr('このプロジェクトに保存'))
        for radio, note in (
                (self.local, tr('このPCのどのプロジェクトでも使えます。')),
                (self.project, tr('QGZと同じ場所の ribbon_templates に保存します。\nQGZと一緒に渡せば、相手にも同じリボンが表示されます。'))):
            layout.addWidget(radio)
            label = QLabel("　　" + note.replace("\n", "\n　　"))
            label.setEnabled(radio.isEnabled())
            layout.addWidget(label)
        if not project_saved:
            self.project.setEnabled(False)
            layout.addWidget(QLabel(tr('※ プロジェクトを保存すると選べます。')))
        (self.project if current == "project" else self.local).setChecked(True)
        layout.addWidget(QLabel(tr('この選択は、開いているプロジェクトごとに記録されます。')))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choice(self):
        return "project" if self.project.isChecked() else "local"


class _NameDelegate(QStyledItemDelegate):
    """Draws a row's name, then its note (SUFFIX_ROLE) in red."""

    def paint(self, painter, option, index):
        suffix = index.data(SUFFIX_ROLE)
        if not suffix:
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text, opt.text = opt.text, ""
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)
        rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, widget)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        painter.save()
        painter.setFont(opt.font)
        painter.setPen(opt.palette.color(role))
        metrics = painter.fontMetrics()
        flags = int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        painter.drawText(rect, flags, text)
        painter.setPen(QColor(SUFFIX_COLOR_SELECTED if selected else SUFFIX_COLOR))
        rect.setLeft(rect.left() + metrics.horizontalAdvance(text))
        painter.drawText(rect, flags, suffix)
        painter.restore()


class _Tree(QTreeWidget):
    """A tree reporting drag and drop instead of moving rows itself."""

    def __init__(self, move, columns=2):
        super().__init__()
        self.move = move
        self.setHeaderHidden(True)
        # column 1: the eye; column 2 (ribbon tree): "Tx" when a button's
        # text is hidden
        self.setColumnCount(columns)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(1, 36)
        if columns > 2:
            self.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
            self.setColumnWidth(2, 30)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setItemDelegateForColumn(0, _NameDelegate(self))
        self.dragged = []  # keys of all rows in the last drag

    def dropEvent(self, event):
        point = event.position().toPoint() if hasattr(event, "position") else event.pos()
        source, target = self.currentItem(), self.itemAt(point)
        self.dragged = [r.data(0, USER_ROLE) for r in self.selectedItems()]
        below = self.dropIndicatorPosition() == \
            QAbstractItemView.DropIndicatorPosition.BelowItem
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        if source is not None and target is not None and source is not target:
            a, b = source.data(0, USER_ROLE), target.data(0, USER_ROLE)
            QTimer.singleShot(0, lambda: self.move(a, b, below))


class AddButtonDialog(QDialog):
    """Add functions to a group, in the style of the Office "customize the
    quick access toolbar" window: the functions on the left, in the tree of
    their menus (or of the Processing groups), the buttons of the group on the
    right. 追加 >> moves the chosen functions (or everything in a chosen
    branch) to the right; the search text is remembered."""

    MANY = 30  # a branch with more functions than this asks first

    def __init__(self, qgis_entries, store, parent=None, target="", existing=()):
        super().__init__(parent)
        self.store = store
        self._last = ""
        self._queued = set()
        self.setWindowTitle(tr('ボタンを追加'))
        self.resize(940, 640)
        layout = QVBoxLayout(self)
        if target:
            layout.addWidget(QLabel(tr('追加先：{0}').format(target)))
        body = QHBoxLayout()
        layout.addLayout(body, 1)

        # left: what can be added
        left = QVBoxLayout()
        body.addLayout(left, 5)
        left.addWidget(QLabel(tr('コマンドの選択')))
        self.kind = QComboBox()
        left.addWidget(self.kind)
        state = store.search_state()
        self.search = QComboBox()
        self.search.setEditable(True)
        self.search.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.search.addItems(state["history"])
        self.search.setEditText(state["text"])
        edit = self.search.lineEdit()
        edit.setClearButtonEnabled(True)
        edit.setPlaceholderText(tr('検索（例：バッファ）\u3000スペースで区切ると、すべてを含むものを表示'))
        left.addWidget(self.search)

        owners = plugin_owners()
        menus = self._menu_titles()
        qgis_rows = []
        for r, p, src in sorted(qgis_entries, key=lambda e: e[1]):
            plugin = source_of(src.action, p, owners)
            qgis_rows.append((r, p, clean_text(src.action.text()),
                              self._place_qgis(p, plugin, menus), src.action.icon()))
        processing_rows = [
            (r, p, n, [provider_kind(pid)] + [x.strip() for x in p.split(" > ")][:-1], None)
            for r, p, n, _prov, pid in processing_catalog()]
        self.categories = self._categories(qgis_rows, processing_rows)
        for label, rows in self.categories:
            self.kind.addItem(tr('{0}（{1}件）').format(tr(label), len(rows)))
        self.stack = QStackedWidget()
        # a tree is made when its category is first chosen
        self.trees = [None] * len(self.categories)
        left.addWidget(self.stack, 1)
        self.hint = QLabel(tr('項目をダブルクリック、又は「追加 >>」で右に移します。メニュー（フォルダ）を選ぶと、中の機能をまとめて追加します。'))
        self.hint.setWordWrap(True)
        left.addWidget(self.hint)

        # middle
        middle = QVBoxLayout()
        body.addLayout(middle)
        middle.addStretch()
        middle.addWidget(_button(tr('追加 >>'), self._add))
        middle.addWidget(_button(tr('<< 削除'), self._remove))
        middle.addStretch()

        # right: the buttons of the group
        right = QVBoxLayout()
        body.addLayout(right, 4)
        right.addWidget(QLabel(tr('このグループのボタン')))
        self.queue = QListWidget()
        self.queue.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for name in existing:
            row = QListWidgetItem(name, self.queue)
            row.setFlags(Qt.ItemFlag.NoItemFlags)  # already there: shown only
        self._fixed = self.queue.count()
        self.queue.itemDoubleClicked.connect(lambda *_: self._remove())
        self.queue.itemSelectionChanged.connect(self._count)
        arrows = QHBoxLayout()
        arrows.addWidget(self.queue, 1)
        column = QVBoxLayout()
        column.addStretch()
        column.addWidget(_button("▲", lambda: self._move(-1)))
        column.addWidget(_button("▼", lambda: self._move(1)))
        column.addStretch()
        arrows.addLayout(column)
        right.addLayout(arrows, 1)
        self.count_label = QLabel()
        right.addWidget(self.count_label)

        box = QDialogButtonBox()
        box.addButton(tr('OK'), QDialogButtonBox.ButtonRole.AcceptRole)
        box.addButton(tr('キャンセル'), QDialogButtonBox.ButtonRole.RejectRole)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.search.editTextChanged.connect(lambda *_: self._filter())
        self._kind_changed()
        self._count()

    # Building

    def _tree(self, rows):
        tree = QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tree.setIconSize(QSize(18, 18))
        folder = QApplication.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
        branches, counts = {}, {}
        for _ref, path, _name, parts, _icon in rows:
            for i in range(len(parts)):
                counts[tuple(parts[:i + 1])] = counts.get(tuple(parts[:i + 1]), 0) + 1
        menu_buttons = []
        for ref, path, name, parts, icon in rows:
            parent, key = tree.invisibleRootItem(), ()
            for part in parts:
                key += (part,)
                node = branches.get(key)
                if node is None:
                    node = QTreeWidgetItem(parent, [f"{tr(part)}（{counts[key]}）"])
                    node.setIcon(0, folder)
                    branches[key] = node
                parent = node
            leaf = QTreeWidgetItem(parent, [name])
            leaf.setData(0, USER_ROLE, (ref, name))
            leaf.setData(0, USER_ROLE + 2, path)
            if icon is None and ref.startswith("alg:"):
                alg = QgsApplication.processingRegistry().algorithmById(ref[len("alg:"):])
                icon = alg.icon() if alg is not None else None
            if icon is not None and not icon.isNull():
                leaf.setIcon(0, icon)
            leaf.setToolTip(0, path)
            menu_buttons.append((leaf, tuple(parts) + (name,), path))
        for leaf, key, path in menu_buttons:
            if key in branches:  # the menu itself (a drop-down button), next to its contents
                leaf.setText(0, leaf.text(0) + " ▾")
                leaf.setToolTip(0, path + tr('（メニューをそのままボタンにします）'))
        tree.itemDoubleClicked.connect(self._double_clicked)
        tree.expandToDepth(0)
        return tree

    @staticmethod
    def _categories(qgis_rows, processing_rows):
        """[(title, rows)]: the choices of "コマンドの選択". Each is a tree
        of its own, so none of them is huge or tiny."""
        def of(rows, first, strip=True):
            return [(r, p, n, parts[1:] if strip else parts, i)
                    for r, p, n, parts, i in rows if parts[0] == first]

        order = {"メニュー": 0, "ツールバー・その他": 1, "プラグイン": 2}
        proc_order = {t: i for i, (t, _) in enumerate(PROVIDER_KINDS)}
        everything = sorted(qgis_rows, key=lambda r: order.get(r[3][0], 9))
        everything_proc = sorted(processing_rows, key=lambda r: proc_order.get(r[3][0], 9))
        result = [("QGISのすべての機能", everything),
                  ("メニュー", of(qgis_rows, "メニュー")),
                  ("ツールバー・その他", of(qgis_rows, "ツールバー・その他")),
                  ("プラグイン", of(qgis_rows, "プラグイン")),
                  ("プロセシング：すべて", everything_proc)]
        for title, _ids in PROVIDER_KINDS:
            result.append(("プロセシング：" + title, of(processing_rows, title)))
        result.append(("プロセシング：プラグインが提供するツール",
                       of(processing_rows, "プラグインが提供するツール")))
        return [(t, rows) for t, rows in result if rows]

    def _current_tree(self):
        index = self.kind.currentIndex()
        if self.trees[index] is None:
            self.trees[index] = self._tree(self.categories[index][1])
            self.stack.addWidget(self.trees[index])
        return self.trees[index]

    @staticmethod
    def _place_qgis(path, plugin, menus):
        """Where a function of QGIS is in the tree: three branches of similar
        size instead of one list per plugin: the menus, the toolbars and the
        plugins (one folder each)."""
        parts = [p.strip() for p in path.split(" > ")][:-1]
        if plugin != CORE:
            if len(parts) >= 2 and parts[0] in ("プラグイン", "Plugins", "&Plugins") \
                    and parts[1] == plugin:
                parts = parts[2:]
            elif parts and parts[0] == plugin:
                parts = parts[1:]
            return ["プラグイン", plugin] + parts
        if not menus or (parts and parts[0] in menus):
            return ["メニュー"] + parts
        return ["ツールバー・その他"] + parts

    def _menu_titles(self):
        """The titles of the menus of the QGIS window (the dialog's parents)."""
        widget = self.parent()
        while widget is not None and not hasattr(widget, "menuBar"):
            widget = widget.parent()
        if widget is None:
            return set()
        return {clean_text(a.text()) for a in widget.menuBar().actions()}

    def _kind_changed(self):
        self.stack.setCurrentWidget(self._current_tree())
        self._filter()

    # Searching: the tree shows only what matches, with its folders

    def _filter(self):
        words = self.search.currentText().lower().split()
        tree = self._current_tree()

        def visit(node):
            if node.childCount() == 0:
                if node.data(0, USER_ROLE) is None:
                    return False  # an empty folder
                path = node.data(0, USER_ROLE + 2).lower()
                shown = all(w in path for w in words)
                node.setHidden(not shown)
                return shown
            shown = False
            for i in range(node.childCount()):
                shown = visit(node.child(i)) or shown
            node.setHidden(not shown)
            if words:
                node.setExpanded(shown)
            return shown

        root = tree.invisibleRootItem()
        for i in range(root.childCount()):
            visit(root.child(i))
        if not words:
            tree.collapseAll()
            tree.expandToDepth(0)

    # Moving between the two sides

    def _leaves(self, node):
        if node.isHidden():
            return []
        if node.childCount() == 0:
            return [node] if node.data(0, USER_ROLE) is not None else []
        return [leaf for i in range(node.childCount()) for leaf in self._leaves(node.child(i))]

    def _double_clicked(self, node, _column):
        if node.childCount() == 0:
            self._add([node])

    def _add(self, nodes=None):
        tree = self._current_tree()
        chosen = tree.selectedItems() if nodes is None else nodes
        leaves = []
        for node in chosen:
            for leaf in self._leaves(node):
                if leaf not in leaves:
                    leaves.append(leaf)
        if len(leaves) > self.MANY and QMessageBox.question(
                self, self.windowTitle(),
                tr('{0}件の機能を追加します。よろしいですか？').format(len(leaves))
        ) != QMessageBox.StandardButton.Yes:
            return
        for leaf in leaves:
            ref, name = leaf.data(0, USER_ROLE)
            if ref in self._queued:
                continue
            self._queued.add(ref)
            row = QListWidgetItem(leaf.icon(0), name, self.queue)
            row.setData(USER_ROLE, (ref, name))
        self._count()
        if leaves:
            self.queue.scrollToBottom()
        self._remember()

    def _remove(self):
        for row in self.queue.selectedItems():
            if row.data(USER_ROLE) is not None:
                self._queued.discard(row.data(USER_ROLE)[0])
                self.queue.takeItem(self.queue.row(row))
        self._count()

    def _move(self, step):
        rows = sorted(self.queue.row(r) for r in self.queue.selectedItems()
                      if r.data(USER_ROLE) is not None)
        if not rows:
            return
        if step < 0:
            rows = [r for r in rows]
        else:
            rows = rows[::-1]
        for row in rows:
            target = row + step
            if target < self._fixed or target >= self.queue.count():
                break
            item = self.queue.takeItem(row)
            self.queue.insertItem(target, item)
            item.setSelected(True)

    def _count(self):
        self.count_label.setText(tr('追加するボタン：{0}件').format(len(self.selected())))

    def _remember(self):
        text = self.search.currentText().strip()
        if text and text != self._last:
            self._last = text
            try:
                self.store.remember_search(text)
            except OSError:
                pass  # not important enough to stop

    def selected(self):
        """[(ref, name)] in the order of the right-hand list."""
        return [self.queue.item(i).data(USER_ROLE) for i in range(self._fixed, self.queue.count())
                if self.queue.item(i).data(USER_ROLE) is not None]

    def done(self, result):
        self._remember()
        super().done(result)


def _button(text, slot, color=None):
    button = QPushButton(text)
    button.setAutoDefault(False)
    button.clicked.connect(lambda *_: slot())
    if color:
        button.setStyleSheet(
            f"QPushButton{{background:{color};color:#000;border:1px solid #888;"
            "border-radius:3px;padding:5px 8px;}"
            "QPushButton:pressed{padding:6px 7px 4px 9px;}")
    return button


def _row(parent_layout, *widgets):
    line = QHBoxLayout()
    for widget in widgets:
        line.addWidget(widget)
    parent_layout.addLayout(line)
    return line


def _families():
    try:
        return QFontDatabase.families()
    except TypeError:  # Qt5
        return QFontDatabase().families()


class _Properties(QWidget):
    """The right hand panel of the ribbon and quick access pages."""

    def __init__(self, dialog):
        super().__init__()
        self.form = QFormLayout(self)
        self.name_label, self.name = QLabel(tr('名前')), QLineEdit()
        self.visible = QCheckBox(tr('表示する'))
        self.show_title = QCheckBox(tr('グループ名を表示する'))
        self.size_label, self.size_box = QLabel(tr('大きさ')), QComboBox()
        for key, text in SIZE_NAMES.items():
            self.size_box.addItem(tr(text), key)
        self.show_icon = QCheckBox(tr('アイコンを表示する'))
        self.show_label = QCheckBox(tr('ラベルを表示する'))
        self.tip_label, self.tip = QLabel(tr('ツールチップ')), QLineEdit()
        self.tip.setPlaceholderText(tr('空欄なら標準の説明'))
        self.preview = QLabel()
        self.icon_row = QWidget()
        icons = QHBoxLayout(self.icon_row)
        icons.setContentsMargins(0, 0, 0, 0)
        for widget in (self.preview, _button(tr('画像を選ぶ…'), dialog._choose_icon),
                       _button(tr('元に戻す'), lambda: dialog._set_icon(""))):
            icons.addWidget(widget)
        self.bg_row = QWidget()
        bg = QHBoxLayout(self.bg_row)
        bg.setContentsMargins(0, 0, 0, 0)
        self.bg_color = _button(tr('背景色…'), dialog._choose_bg_color)
        self.bg_tile = _button(tr('タイル画像…'), dialog._choose_bg_tile)
        self.bg_preview = QLabel()
        for widget in (self.bg_color, self.bg_tile,
                       _button(tr('解除'), dialog._clear_bg), self.bg_preview):
            bg.addWidget(widget)
        bg.addStretch()
        self.form.addRow(self.name_label, self.name)
        self.form.addRow(self.visible)
        self.form.addRow(tr('背景'), self.bg_row)
        self.form.addRow(self.show_title)
        self.form.addRow(self.size_label, self.size_box)
        self.form.addRow(self.show_icon)
        self.form.addRow(self.show_label)
        self.form.addRow(self.tip_label, self.tip)
        self.form.addRow(self.icon_row)
        self.name.textEdited.connect(dialog._edited)
        self.tip.textEdited.connect(dialog._edited)
        self.visible.clicked.connect(dialog._edited)
        self.show_title.clicked.connect(dialog._edited)
        self.show_icon.clicked.connect(dialog._edited)
        self.show_label.clicked.connect(dialog._edited)
        self.size_box.activated.connect(dialog._edited)

    def show_only(self, *names):
        for label, widget, name in (
                (self.name_label, self.name, "name"), (None, self.visible, "visible"),
                (None, self.show_title, "title"), (self.size_label, self.size_box, "size"),
                (None, self.show_icon, "icon_on"), (None, self.show_label, "label"), (self.tip_label, self.tip, "tip"),
                (None, self.icon_row, "icon"), (None, self.bg_row, "bg")):
            widget.setVisible(name in names)
            if label:
                label.setVisible(name in names)

    def set_preview(self, icon):
        if icon is None or icon.isNull():
            self.preview.setText(tr('なし'))
        else:
            self.preview.setPixmap(icon.pixmap(32, 32))


class SettingsDialog(QDialog):
    def __init__(self, ribbon, store, on_applied, parent=None, current_tab=None):
        """ribbon: a RibbonWidget used to read the default layout.
        current_tab: id of the tab open in the ribbon (shown expanded)."""
        super().__init__(parent)
        self.setWindowTitle(tr('リボンの設定'))
        self.resize(880, 620)
        self.ribbon = ribbon
        self.store = store
        self.on_applied = on_applied
        self.default = ribbon.builder.build()
        self.qgis_entries = ribbon.builder.qgis_catalog()
        self.known = set(ribbon.builder.sources) | {r for r, _, _ in self.qgis_entries}
        self._loading = True

        outer = QVBoxLayout(self)
        self.language_changed = False
        top = QHBoxLayout()
        top.addStretch()
        # One button that shows the other language (as in GMQR), then Help
        other = "en" if i18n.language() == "ja" else "ja"
        self.language_button = _button(
            "English" if other == "en" else "日本語", lambda: self._set_language(other))
        self.language_button.setFixedWidth(70)
        top.addWidget(self.language_button)
        help_button = _button(tr('ヘルプ'), self._help)
        help_button.setFixedWidth(60)
        top.addWidget(help_button)
        outer.addLayout(top)
        self.pages = QTabWidget()
        outer.addWidget(self.pages)
        self.pages.addTab(self._ribbon_page(), tr('リボン'))
        self.pages.addTab(self._quick_page(), tr('クイックアクセス'))
        self.pages.addTab(self._options_page(), tr('その他の設定'))
        self.pages.addTab(self._template_page(), tr('テンプレート'))
        self.undo_button = _button(tr('元に戻す'), self._undo)
        self.redo_button = _button(tr('やり直す'), self._redo)
        bottom = _row(outer, self.undo_button, self.redo_button)
        bottom.addStretch()
        for text, slot in (("OK", self._ok), (tr('適用'), self.apply),
                           (tr('キャンセル'), self.reject)):
            bottom.addWidget(_button(text, slot))
        self._load()
        self._expand_tab(current_tab)

    def _expand_tab(self, tab_id):
        """Select a tab and open its groups, so all its buttons are visible."""
        for i in range(self.tree.topLevelItemCount()):
            row = self.tree.topLevelItem(i)
            if row.data(0, USER_ROLE) == ("tab", tab_id):
                row.setExpanded(True)
                for j in range(row.childCount()):
                    row.child(j).setExpanded(True)
                self.tree.setCurrentItem(row)
                self.tree.scrollToItem(row, QAbstractItemView.ScrollHint.PositionAtTop)
                return

    # Loading, saving

    def _load(self):
        self.saved = self.store.load()
        self.layout_data = cfg.apply(self.default, self.saved)
        self.quick, self.right, self.options = cfg.settings_of(self.saved)
        self.baseline = self.to_config()
        self._loading = True
        self._fill_options()
        self._fill()
        self._fill_quick()
        self._fill_templates()
        count = len(self.store.history())
        self.undo_button.setText(tr('元に戻す（{0}）').format(count))
        self.undo_button.setEnabled(count > 0)
        redo = len(self.store.redo_stack())
        self.redo_button.setText(tr('やり直す（{0}）').format(redo))
        self.redo_button.setEnabled(redo > 0)
        self._loading = False

    def to_config(self):
        config = cfg.diff(self.default, self.layout_data, self.saved)
        config["quick"] = [dict(q) for q in self.quick]
        config["right"] = {k: dict(v) for k, v in self.right.items()}
        config["options"] = dict(
            self.options,
            fonts={k: dict(v) for k, v in self.options["fonts"].items()})
        return config

    def _dirty(self):
        return self.to_config() != self.baseline

    def _warn(self, text):
        QMessageBox.warning(self, self.windowTitle(), str(text))

    def _ask(self, text):
        return QMessageBox.question(self, self.windowTitle(), text) \
            == QMessageBox.StandardButton.Yes

    def apply(self):
        try:
            if self._dirty():
                self.store.save(self.to_config())
                self._load()
                self.on_applied()
        except Changed:
            if self._ask(tr('設定ファイルが、別のQGISなどで変更されています。\nこのまま上書きしますか？（いいえ：保存しない）')):
                try:
                    self.store.save(self.to_config(), force=True)
                    self._load()
                    self.on_applied()
                except OSError as error:
                    self._warn(tr('保存できませんでした：{0}').format(error))
                    return False
                return True
            return False
        except OSError as error:
            self._warn(tr('保存できませんでした：{0}').format(error))
            return False
        return True

    def _ok(self):
        if self.apply():
            self.accept()

    def _undo(self):
        if self._dirty() and not self._ask(tr('適用していない変更は破棄されます。続けますか？')):
            return
        self._run(self.store.undo)

    def _redo(self):
        if self._dirty() and not self._ask(tr('適用していない変更は破棄されます。続けますか？')):
            return
        self._run(self.store.redo)

    def _reset(self, kind):
        dialog = _ResetDialog(kind, self.store.current(), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.overwrite.isChecked():
            self._run(self.store.reset, kind, dialog.parts())
        else:
            self._run(self.store.create, dialog.name.text(), kind)

    def _run(self, operation, *args):
        """A change of the stored templates, then reload."""
        try:
            operation(*args)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
            self._warn(error)
        self._load()
        self.on_applied()

    def _help(self):
        help_file = HELP_FILES[i18n.language()]
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(help_file))):
            QMessageBox.information(
                self, self.windowTitle(), tr('次のファイルを開いてください：\n{0}').format(help_file))

    def _set_language(self, code):
        """Switch between Japanese and English: the dialog is closed and the
        plugin shows it again (and the ribbon) in the new language."""
        if code == i18n.language():
            return
        if not self._settle():
            return
        i18n.set_language(code)
        try:
            self.store.set_language(code)
        except OSError:
            pass
        self.language_changed = True
        self.accept()

    # Rows of the trees

    def _add_row(self, parent, key, text, hidden=None, suffix=""):
        """hidden None: a row without an eye. suffix: a red note."""
        row = QTreeWidgetItem(parent, [text, ""] + ([""] if parent.treeWidget() is not None
                                                     and parent.treeWidget().columnCount() > 2 else []))
        row.setData(0, USER_ROLE, key)
        row.setData(0, SUFFIX_ROLE, suffix)
        if key[0] in COLORS:
            self._paint(row, key[0], hidden)
        return row

    def _paint(self, row, kind, hidden):
        for column in range(row.columnCount()):
            row.setBackground(column, QBrush(QColor(COLORS[kind])))
            row.setForeground(column, QBrush(QColor("#777777" if hidden else "#000000")))
        if hidden is not None:
            name = "eye_off.svg" if hidden else "eye.svg"
            row.setIcon(1, QIcon(str(ROOT / "icons" / name)))
            row.setToolTip(1, tr('非表示（クリックで表示）') if hidden else tr('表示（クリックで非表示）'))
        if kind == "item" and row.columnCount() > 2:
            node = self._find(row.data(0, USER_ROLE))[0]
            text_hidden = bool(node) and not node.get("show_label", True)
            row.setIcon(2, QIcon(str(ROOT / "icons" / "text_off.svg")) if text_hidden else QIcon())
            row.setToolTip(2, tr('文字を表示していません（クリックで表示）') if text_hidden else "")

    # Ribbon page

    def _ribbon_page(self):
        page = QWidget()
        middle = QHBoxLayout(page)
        left = QVBoxLayout()
        middle.addLayout(left, 3)
        self.tree = _Tree(self._drop, 3)
        # Ctrl / Shift select several buttons (changed together)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.currentItemChanged.connect(lambda *_: self._show())
        self.tree.itemSelectionChanged.connect(self._show)
        self.tree.itemClicked.connect(self._eye_clicked)
        left.addWidget(self.tree)
        _row(left, _button(tr('タブ追加'), self._add_tab, COLORS["tab"]),
             _button(tr('グループ追加'), self._add_group, COLORS["group"]),
             _button(tr('ボタン追加…'), self._add_buttons, COLORS["item"]))
        _row(left, _button(tr('複製'), self._duplicate), _button(tr('削除'), self._delete),
             _button(tr('↑ 上へ'), lambda: self._step(-1)),
             _button(tr('↓ 下へ'), lambda: self._step(1)))
        self.panel = _Properties(self)
        middle.addWidget(self.panel, 2)
        return page

    def _eye_clicked(self, row, column):
        key = row.data(0, USER_ROLE)
        if column == 2 and key[0] == "item":
            node = self._find(key)[0]
            if node and not node.get("show_label", True):
                # show the text again (the same as the "ラベルを表示する" box)
                node["show_label"] = True
                row.treeWidget().setCurrentItem(row)
                self._paint(row, "item", node["hidden"])
                self._show()
            return
        if column != 1 or key[0] not in LEVELS:
            return
        node = self._find(key)[0]
        node["hidden"] = not node["hidden"]
        row.treeWidget().setCurrentItem(row)
        self._paint(row, key[0], node["hidden"])
        self._show()

    def _find(self, key):
        """(node, list holding it, parent node) for a (kind, id) key."""
        kind, ident = key
        for tab in self.layout_data:
            if kind == "tab" and tab["id"] == ident:
                return tab, self.layout_data, None
            for group in tab["groups"]:
                if kind == "group" and group["id"] == ident:
                    return group, tab["groups"], tab
                for item in group["items"]:
                    if kind == "item" and item["key"] == ident:
                        return item, group["items"], group
        return None, None, None

    def _current(self):
        row = self.tree.currentItem()
        return row.data(0, USER_ROLE) if row else None

    def _multi(self):
        """Keys of the selected buttons when two or more buttons (and nothing
        else) are selected on the ribbon page, else None."""
        if self.pages.currentIndex() != 0:
            return None
        keys = [r.data(0, USER_ROLE) for r in self.tree.selectedItems()]
        if len(keys) > 1 and all(k[0] == "item" for k in keys):
            return self._in_order(keys)
        return None

    def _in_order(self, keys):
        """The keys in the order of the tree (top to bottom)."""
        order = {}
        for tab in self.layout_data:
            for group in tab["groups"]:
                for item in group["items"]:
                    order[("item", item["key"])] = len(order)
        return sorted(keys, key=lambda k: order.get(k, 0))

    def _title(self, kind, node):
        if kind != "item":
            return node["title"]
        return node["label"] or node["default_label"] or node["ref"]

    def _ref_status(self, ref):
        """Why a button cannot work: （未導入）plugin missing, （利用不可）no such
        QGIS function; "" if it can."""
        if ref.startswith("alg:"):
            alg = QgsApplication.processingRegistry().algorithmById(ref[len("alg:"):])
            return "" if alg is not None else tr('（未導入）')
        return "" if ref in self.known else tr('（利用不可）')

    def _status(self, kind, node):
        """The red note of a row (see the table in the manual)."""
        if kind == "item":
            return self._ref_status(node["ref"])
        if kind == "group":
            # a missing Processing function still has its button on the ribbon
            if not any(i["ref"].startswith("alg:") or not self._ref_status(i["ref"])
                       for i in node["items"]):
                return tr('（未登録）')
        elif kind == "tab" and not node["groups"]:
            return tr('（未登録）')
        return ""

    def _fill(self, select=None):
        select = select or self._current()
        wanted = select if isinstance(select, list) else [select]
        select = wanted[0]
        expanded = set()
        rows = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while rows:
            row = rows.pop()
            if row.isExpanded():
                expanded.add(row.data(0, USER_ROLE))
            rows += [row.child(i) for i in range(row.childCount())]
        self.tree.blockSignals(True)
        self.tree.clear()
        chosen = []

        def add(parent, kind, ident, node):
            key = (kind, ident)
            row = self._add_row(parent, key, self._title(kind, node), node["hidden"],
                                self._status(kind, node))
            if key in expanded:
                row.setExpanded(True)
            if key in wanted:
                chosen.append(row)
            return row

        for tab in self.layout_data:
            tab_row = add(self.tree.invisibleRootItem(), "tab", tab["id"], tab)
            for group in tab["groups"]:
                group_row = add(tab_row, "group", group["id"], group)
                for item in group["items"]:
                    add(group_row, "item", item["key"], item)
        if chosen:
            self.tree.setCurrentItem(chosen[0])
            for row in chosen:
                row.setSelected(True)
                parent = row.parent()
                while parent:
                    parent.setExpanded(True)
                    parent = parent.parent()
            self.tree.scrollToItem(chosen[0])
        self.tree.blockSignals(False)
        self._show()

    def _icon_of(self, entry):
        icon = load_icon(entry["icon"])
        if icon is None:
            source = self.ribbon._source(entry)
            if source is not None:
                icon = (source.widget or source.action).icon()
        return icon

    def _show(self):
        if getattr(self, "_loading", True) and not hasattr(self, "panel"):
            return
        key = self._current()
        kind = key[0] if key else None
        panel = self.panel
        many = self._multi()
        if many:
            self._show_many(many)
            return
        if kind not in LEVELS:
            panel.show_only()
            return
        node = self._find(key)[0]
        self._loading = True
        panel.visible.setText(tr('表示する'))
        item = kind == "item"
        panel.show_only("name", "visible", *{
            "tab": ("bg",), "group": ("title", "bg"),
            "item": ("size", "icon_on", "label", "tip", "icon")}[kind])
        panel.name_label.setText(tr('ラベル表示名') if item else tr('名前'))
        panel.name.setText(node["label"] if item else node["title"])
        panel.name.setPlaceholderText(node["default_label"] if item else "")
        panel.visible.setChecked(not node["hidden"])
        if kind == "group":
            panel.show_title.setChecked(node["show_title"])
        if kind in ("tab", "group"):
            self._show_bg(node)
        if item:
            panel.size_box.setCurrentIndex(cfg.SIZES.index(node["size"]))
            panel.show_icon.setChecked(node["show_icon"])
            panel.show_label.setChecked(node["show_label"])
            panel.tip.setText(node["tooltip"])
            panel.set_preview(self._icon_of(node))
        self._loading = False

    def _show_many(self, keys):
        """Several buttons: only what they share can be changed together."""
        nodes = [self._find(k)[0] for k in keys]
        panel = self.panel
        self._loading = True
        panel.show_only("visible", "size", "icon_on", "label")
        first = nodes[0]
        panel.visible.setText(tr('表示する（{0}個を選択中）').format(len(nodes)))
        panel.visible.setChecked(not first["hidden"])
        panel.size_box.setCurrentIndex(cfg.SIZES.index(first["size"]))
        panel.show_icon.setChecked(first["show_icon"])
        panel.show_label.setChecked(first["show_label"])
        self._loading = False

    def _edited_many(self, keys):
        """Apply the one setting just changed to all the selected buttons."""
        panel, changed = self.panel, self.sender()
        for node in (self._find(k)[0] for k in keys):
            if changed is panel.visible:
                node["hidden"] = not panel.visible.isChecked()
            elif changed is panel.size_box:
                node["size"] = panel.size_box.currentData()
            elif changed is panel.show_icon:
                node["show_icon"] = panel.show_icon.isChecked()
            elif changed is panel.show_label:
                node["show_label"] = panel.show_label.isChecked()
            if not node["show_icon"] and not node["show_label"]:
                # A button needs one of them: keep the one not just switched off
                if changed is panel.show_icon:
                    node["show_label"] = True
                else:
                    node["show_icon"] = True
        for row in self.tree.selectedItems():
            key = row.data(0, USER_ROLE)
            node = self._find(key)[0]
            self._paint(row, "item", node["hidden"])
        self._show_many(keys)

    def _edited(self, *_):
        if self._loading:
            return
        if self.pages.currentIndex() == 1:
            self._quick_edited()
            return
        many = self._multi()
        if many:
            self._edited_many(many)
            return
        key = self._current()
        if not key or key[0] not in LEVELS:
            return
        node, panel = self._find(key)[0], self.panel
        if key[0] == "item":
            before = (node["show_icon"], node["show_label"])
            node["label"] = panel.name.text()
            node["size"] = panel.size_box.currentData()
            node["show_icon"] = panel.show_icon.isChecked()
            node["show_label"] = panel.show_label.isChecked()
            node["tooltip"] = panel.tip.text()
            if not node["show_icon"] and not node["show_label"]:
                # A button needs one of them: keep the one not just switched off
                node["show_icon"], node["show_label"] = (before[0] is False, before[1] is False) \
                    if before != (True, True) else (False, True)
                panel.show_icon.setChecked(node["show_icon"])
                panel.show_label.setChecked(node["show_label"])
        else:
            node["title"] = panel.name.text()
        if key[0] == "group":
            node["show_title"] = panel.show_title.isChecked()
        node["hidden"] = not panel.visible.isChecked()
        row = self.tree.currentItem()
        row.setText(0, self._title(key[0], node))
        row.setData(0, SUFFIX_ROLE, self._status(key[0], node))
        self._paint(row, key[0], node["hidden"])

    def _reset_styles(self):
        """Clear the background color and tile image of every tab and group."""
        if not self._ask(tr('すべてのタブとグループの背景色とタイル画像を、なしに戻します。よろしいですか？')):
            return
        for tab in self.layout_data:
            tab["color"], tab["icon"] = "", ""
            for group in tab["groups"]:
                group["color"], group["icon"] = "", ""
        self._show()

    def _show_bg(self, node):
        panel = self.panel
        panel.bg_row.setEnabled(not self.options.get("lock_color", False))
        text = [node["color"]] if node["color"] else []
        if node["icon"]:
            text.append(os.path.basename(node["icon"]))
        panel.bg_preview.setText(" / ".join(text) or tr('なし'))
        panel.bg_preview.setStyleSheet(
            f"background:{node['color']};padding:2px;" if node["color"] else "")

    def _bg_node(self):
        key = self._current()
        if key and key[0] in ("tab", "group"):
            return self._find(key)[0]
        return None

    def _choose_bg_color(self):
        node = self._bg_node()
        if node is None:
            return
        color = QColorDialog.getColor(QColor(node["color"] or "#ffffff"), self)
        if color.isValid():
            node["color"] = color.name()
            self._show_bg(node)

    def _choose_bg_tile(self):
        node = self._bg_node()
        if node is None:
            return
        path = QFileDialog.getOpenFileName(
            self, tr('タイル画像を選ぶ'), "", tr('画像 (*.png *.jpg *.jpeg *.svg *.bmp)'))[0]
        if not path:
            return
        if load_icon(path) is None:
            self._warn(tr('この画像は読み込めません。'))
            return
        node["icon"] = path
        self._show_bg(node)

    def _clear_bg(self):
        node = self._bg_node()
        if node is not None:
            node["color"], node["icon"] = "", ""
            self._show_bg(node)

    def _set_icon(self, path):
        if self.pages.currentIndex() == 1:
            entry = self._quick_entry()
            if entry is not None:
                entry["icon"] = path
                self._show_quick()
            return
        key = self._current()
        if key and key[0] == "item":
            self._find(key)[0]["icon"] = path
            self._show()

    def _choose_icon(self):
        path = QFileDialog.getOpenFileName(
            self, tr('アイコン画像を選ぶ'), "", tr('画像 (*.svg *.png *.jpg *.jpeg *.ico)'))[0]
        if not path:
            return
        if load_icon(path) is None:
            self._warn(tr('この画像は読み込めません。'))
            return
        self._set_icon(path)

    def _tab_and_group(self):
        """The selected tab and group (either may be None)."""
        key = self._current()
        if not key or key[0] not in LEVELS:
            return None, None
        node, _, parent = self._find(key)
        if key[0] == "tab":
            return node, None
        if key[0] == "group":
            return parent, node
        return self._find(("group", parent["id"]))[2], parent

    def _add_tab(self):
        tab = cfg.new_tab(tr('新しいタブ'))
        self.layout_data.append(tab)
        self._fill(("tab", tab["id"]))

    def _add_group(self):
        tab = self._tab_and_group()[0]
        if tab is None:
            QMessageBox.information(self, self.windowTitle(), tr('先にタブを選んでください。'))
            return
        group = cfg.new_group(tr('新しいグループ'))
        tab["groups"].append(group)
        self._fill(("group", group["id"]))
        self.tree.currentItem().parent().setExpanded(True)

    def _add_buttons(self):
        group = self._tab_and_group()[1]
        if group is None:
            QMessageBox.information(
                self, self.windowTitle(), tr('先に追加先のグループを選んでください。'))
            return
        tab = self._tab_and_group()[0]
        dialog = AddButtonDialog(
            self.qgis_entries, self.store, self,
            target=f"{tab['title']} > {group['title']}" if tab else group['title'],
            existing=[i["label"] or i["default_label"] for i in group["items"]])
        if not dialog.exec():
            return
        items = [cfg.new_item(ref, name) for ref, name in dialog.selected()]
        group["items"] += items
        if items:
            self._fill(("item", items[-1]["key"]))
            row = self.tree.currentItem()
            row.parent().setExpanded(True)
            row.parent().parent().setExpanded(True)

    def _clone(self, kind, node):
        """A copy with new ids (so it is a new, user made item)."""
        new = copy.deepcopy(node)
        new["custom"] = True
        if kind == "item":
            new["key"] = cfg.new_id()
            return new
        new["id"] = cfg.new_id()
        new["title"] += tr('（複製）')
        if kind == "tab":
            new["default_current"] = False
            new["groups"] = [self._clone("group", g) for g in node["groups"]]
            for group, original in zip(new["groups"], node["groups"]):
                group["title"] = original["title"]
        else:
            new["items"] = [self._clone("item", i) for i in node["items"]]
        return new

    def _duplicate(self):
        """Copy the selected tab, group or button next to it."""
        many = self._multi()
        if many:
            copies = []
            for key in many:
                node, siblings, _ = self._find(key)
                new = self._clone("item", node)
                siblings.insert(next(i for i, n in enumerate(siblings) if n is node) + 1, new)
                copies.append(("item", new["key"]))
            self._fill(copies)
            return
        key = self._current()
        if not key or key[0] not in LEVELS:
            return
        node, siblings, _ = self._find(key)
        new = self._clone(key[0], node)
        at = next(i for i, n in enumerate(siblings) if n is node)
        siblings.insert(at + 1, new)
        self._fill((key[0], new["key"] if key[0] == "item" else new["id"]))
        row = self.tree.currentItem()
        parent = row.parent()
        while parent:
            parent.setExpanded(True)
            parent = parent.parent()
        row.setExpanded(True)
        for i in range(row.childCount()):
            row.child(i).setExpanded(True)

    def _delete(self):
        many = self._multi()
        if many:
            if self._ask(tr('選択中の{0}個のボタンを本当に削除しますか？').format(len(many))):
                for key in many:
                    node, siblings, _ = self._find(key)
                    del siblings[next(i for i, n in enumerate(siblings) if n is node)]
                self._fill()
            return
        key = self._current()
        if not key or key[0] not in LEVELS:
            return
        node, siblings, _ = self._find(key)
        extra = {"tab": tr('（中のグループとボタンも削除されます）'),
                 "group": tr('（中のボタンも削除されます）'), "item": ""}[key[0]]
        if not self._ask(tr('「{0}」を本当に削除しますか？\n{1}').format(self._title(key[0], node), extra)):
            return
        del siblings[next(i for i, n in enumerate(siblings) if n is node)]
        self._fill()

    def _containers(self, kind):
        """The nodes that can hold nodes of a kind, with their list."""
        if kind == "group":
            return [t["groups"] for t in self.layout_data]
        return [g["items"] for t in self.layout_data for g in t["groups"]]

    def _step(self, delta):
        many = self._multi()
        if many:
            # Move each one place within its group (the first/last stay put)
            blocked = set()
            for key in (many if delta < 0 else reversed(many)):
                node, siblings, _ = self._find(key)
                index = next(i for i, n in enumerate(siblings) if n is node)
                target = index + delta
                if 0 <= target < len(siblings) and id(siblings[target]) not in blocked:
                    siblings.insert(target, siblings.pop(index))
                else:
                    blocked.add(id(node))
            self._fill(many)
            return
        key = self._current()
        if not key or key[0] not in LEVELS:
            return
        node, siblings, _ = self._find(key)
        index = next(i for i, n in enumerate(siblings) if n is node)
        if 0 <= index + delta < len(siblings):
            siblings.insert(index + delta, siblings.pop(index))
        elif key[0] != "tab":
            # Past the edge: into the neighbouring group or tab
            containers = self._containers(key[0])
            at = next(i for i, c in enumerate(containers) if c is siblings) + delta
            if not 0 <= at < len(containers):
                return
            siblings.pop(index)
            containers[at].insert(len(containers[at]) if delta < 0 else 0, node)
        self._fill(key)
        parent = self.tree.currentItem().parent()
        while parent:
            parent.setExpanded(True)
            parent = parent.parent()

    def _drop(self, source, target, below):
        if source[0] not in LEVELS or target[0] not in LEVELS:
            return
        difference = LEVELS[source[0]] - LEVELS[target[0]]
        if difference not in (0, 1):
            return
        sources = [source]
        dragged = self.tree.dragged
        if source[0] == "item" and source in dragged and len(dragged) > 1 \
                and all(k[0] == "item" for k in dragged) and target not in dragged:
            sources = self._in_order(dragged)
        goal, goal_list, _ = self._find(target)
        nodes = []
        for key in sources:
            node, siblings, _ = self._find(key)
            siblings.pop(next(i for i, n in enumerate(siblings) if n is node))
            nodes.append(node)
        if difference == 1:
            goal["groups" if source[0] == "group" else "items"].extend(nodes)
        else:
            at = next(i for i, n in enumerate(goal_list) if n is goal)
            goal_list[at + int(below):at + int(below)] = nodes
        self._fill(sources if len(sources) > 1 else source)

    # Quick access page

    def _quick_page(self):
        page = QWidget()
        middle = QHBoxLayout(page)
        left = QVBoxLayout()
        middle.addLayout(left, 3)
        self.quick_tree = _Tree(self._quick_drop)
        self.quick_tree.currentItemChanged.connect(lambda *_: self._show_quick())
        self.quick_tree.itemClicked.connect(self._quick_eye)
        left.addWidget(self.quick_tree)
        _row(left, _button(tr('ボタン追加…'), self._quick_add, COLORS["item"]),
             _button(tr('複製'), self._quick_copy), _button(tr('削除'), self._quick_delete),
             _button(tr('↑ 上へ'), lambda: self._quick_step(-1)),
             _button(tr('↓ 下へ'), lambda: self._quick_step(1)))
        self.quick_panel = _Properties(self)
        middle.addWidget(self.quick_panel, 2)
        return page

    def _quick_name(self, entry):
        ref = entry["ref"]
        if ref in QUICK_NAMES:
            return tr(QUICK_NAMES[ref])
        if entry["default_label"]:
            return entry["default_label"]
        source = self.ribbon._source(entry)
        if source is not None and source.action is not None:
            return clean_text(source.action.text())
        return ref

    def _quick_status(self, entry):
        if entry["ref"].startswith("alg:"):
            return self._ref_status(entry["ref"])
        return "" if self.ribbon._source(entry) is not None else tr('（利用不可）')

    def _fill_quick(self, select=None):
        tree = self.quick_tree
        tree.blockSignals(True)
        tree.clear()
        left = self._add_row(tree.invisibleRootItem(), ("head", 0), tr('タブの左側'))
        for i, entry in enumerate(self.quick):
            row = self._add_row(left, ("quick", i), self._quick_name(entry),
                                entry["hidden"], self._quick_status(entry))
            if select == ("quick", i):
                tree.setCurrentItem(row)
        right = self._add_row(tree.invisibleRootItem(), ("head", 1), tr('右端（固定）'))
        for key in cfg.RIGHT_KEYS:
            row = self._add_row(right, ("right", key), tr(RIGHT_NAMES[key]))
            if select == ("right", key):
                tree.setCurrentItem(row)
        tree.expandAll()
        tree.blockSignals(False)
        self._show_quick()

    def _quick_key(self):
        row = self.quick_tree.currentItem()
        key = row.data(0, USER_ROLE) if row else None
        return key if key and key[0] in ("quick", "right") else None

    def _quick_entry(self):
        key = self._quick_key()
        if key is None:
            return None
        return self.quick[key[1]] if key[0] == "quick" else self.right[key[1]]

    def _show_quick(self):
        key, entry, panel = self._quick_key(), self._quick_entry(), self.quick_panel
        if key is None:
            panel.show_only()
            return
        self._loading = True
        if key[0] == "quick":
            panel.show_only("visible", "icon_on", "tip", "icon")
            panel.visible.setChecked(not entry["hidden"])
            panel.show_icon.setChecked(entry["show_icon"])
            panel.set_preview(self._icon_of(entry))
        else:
            panel.show_only("tip", "icon")
            panel.set_preview(load_icon(entry["icon"]) or load_icon(RIGHT_ICONS[key[1]]))
        panel.tip.setText(entry["tooltip"])
        self._loading = False

    def _quick_edited(self):
        key, entry = self._quick_key(), self._quick_entry()
        if key is None:
            return
        entry["tooltip"] = self.quick_panel.tip.text()
        if key[0] == "quick":
            entry["hidden"] = not self.quick_panel.visible.isChecked()
            entry["show_icon"] = self.quick_panel.show_icon.isChecked()
            self._paint(self.quick_tree.currentItem(), "quick", entry["hidden"])

    def _quick_eye(self, row, column):
        key = row.data(0, USER_ROLE)
        if column == 1 and key[0] == "quick":
            entry = self.quick[key[1]]
            entry["hidden"] = not entry["hidden"]
            self.quick_tree.setCurrentItem(row)
            self._paint(row, "quick", entry["hidden"])
            self._show_quick()

    def _quick_add(self):
        dialog = AddButtonDialog(self.qgis_entries, self.store, self)
        if dialog.exec():
            for ref, name in dialog.selected():
                self.quick.append(cfg.new_quick(ref, name))
            self._fill_quick(("quick", len(self.quick) - 1))

    def _quick_copy(self):
        key = self._quick_key()
        if key and key[0] == "quick":
            self.quick.insert(key[1] + 1, copy.deepcopy(self.quick[key[1]]))
            self._fill_quick(("quick", key[1] + 1))

    def _quick_delete(self):
        key = self._quick_key()
        if key and key[0] == "quick" and self._ask(
                tr('「{0}」を本当に削除しますか？').format(self._quick_name(self.quick[key[1]]))):
            del self.quick[key[1]]
            self._fill_quick()

    def _quick_move(self, old, new):
        if 0 <= new < len(self.quick):
            self.quick.insert(new, self.quick.pop(old))
            self._fill_quick(("quick", new))

    def _quick_step(self, delta):
        key = self._quick_key()
        if key and key[0] == "quick":
            self._quick_move(key[1], key[1] + delta)

    def _quick_drop(self, source, target, below):
        if source[0] == "quick" and target[0] == "quick":
            new = target[1] + int(below) - int(source[1] < target[1])
            self._quick_move(source[1], new)

    # Other settings

    def _options_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        layout.addLayout(form)
        self.quick_size = QComboBox()
        for key, text in (("S", tr('小')), ("M", tr('中')), ("L", tr('大'))):
            self.quick_size.addItem(text, key)
        self.startup = QCheckBox(tr('QGIS起動時にリボンを表示する'))
        self.tooltip_modes = {}
        tip_box = QGroupBox(tr('ボタンのツールチップ（マウスを置いたときの説明）'))
        tip_layout = QVBoxLayout(tip_box)
        for mode, text in (
                ("off", tr('表示しない')),
                ("qgis", tr('QGIS標準の説明を表示する')),
                ("custom", tr('設定した説明を表示する（未入力のボタンには表示しない）')),
                ("custom_qgis", tr('設定した説明を表示する（未入力のボタンにはQGIS標準の説明を表示する）'))):
            radio = QRadioButton(text)
            radio.clicked.connect(self._options_edited)
            self.tooltip_modes[mode] = radio
            tip_layout.addWidget(radio)
        tip_layout.addWidget(QLabel(tr('「設定した説明」は、「リボン」タブで各ボタンに入力した「ツールチップ」です。')))
        form.addRow(tr('クイックアクセスのアイコンの大きさ'), self.quick_size)
        form.addRow(self.startup)
        move_box = QGroupBox(tr('リボン上での移動（ドラッグ＆ドロップ）を許可する'))
        move_layout = QVBoxLayout(move_box)
        self.moves = {}
        for key, text in (
                ("move_tab", tr('タブ（並べ替え）')),
                ("move_group", tr('グループ（並べ替え、別のタブへ移動）')),
                ("move_button", tr('ボタン（並べ替え、別のグループへ移動）'))):
            check = QCheckBox(text)
            check.clicked.connect(self._options_edited)
            self.moves[key] = check
            move_layout.addWidget(check)
        move_layout.addWidget(QLabel(tr('メニューを開くボタンは、Altキーを押しながらドラッグします。変更は、リボンを作り直したときに反映されます。')))
        form.addRow(move_box)
        style_box = QGroupBox(tr('タブ・グループの色とタイル画像'))
        style_layout = QHBoxLayout(style_box)
        self.lock_color = QCheckBox(tr('色とタイル画像の変更を禁止する'))
        self.lock_color.clicked.connect(self._options_edited)
        style_layout.addWidget(self.lock_color)
        style_layout.addStretch()
        style_layout.addWidget(_button(tr('すべて初期化…'), self._reset_styles))
        form.addRow(style_box)
        form.addRow(tip_box)
        self.quick_size.activated.connect(self._options_edited)
        self.startup.clicked.connect(self._options_edited)
        self.fonts = {}
        families = _families()
        for key, title, largest in (("tab", tr('タブ名の文字'), 24),
                                    ("group", tr('グループ名の文字'), 13),
                                    ("button", tr('ボタンの文字'), 16)):
            box = QGroupBox(title)
            line = QHBoxLayout(box)
            family = QComboBox()
            family.addItem(tr('標準フォント'), "")
            for name in families:
                family.addItem(name, name)
            size = QSpinBox()
            size.setRange(7, largest)
            size.setSpecialValueText(tr('標準'))
            size.setSuffix(" px")
            bold = QCheckBox(tr('太字'))
            color = _button(tr('色…'), lambda key=key: self._choose_color(key))
            for widget in (family, size, bold, color,
                           _button(tr('標準の色'), lambda key=key: self._set_color(key, ""))):
                line.addWidget(widget)
            family.activated.connect(self._options_edited)
            size.valueChanged.connect(self._options_edited)
            bold.clicked.connect(self._options_edited)
            self.fonts[key] = (family, size, bold, color)
            layout.addWidget(box)
        layout.addStretch()
        return page

    def _fill_options(self):
        o = self.options
        self.quick_size.setCurrentIndex(max(0, self.quick_size.findData(o["quick_size"])))
        self.startup.setChecked(o["show_on_startup"])
        for key, check in self.moves.items():
            check.setChecked(o[key])
        self.lock_color.setChecked(o["lock_color"])
        self.tooltip_modes[o["tooltip_mode"]].setChecked(True)
        for key, (family, size, bold, color) in self.fonts.items():
            f = o["fonts"][key]
            if f["family"] and family.findData(f["family"]) < 0:
                # not installed on this PC: keep the name instead of resetting it
                family.addItem(f["family"] + tr('（未インストール）'), f["family"])
            family.setCurrentIndex(max(0, family.findData(f["family"])))
            size.setValue(f["size"] or 7)
            bold.setChecked(f["bold"])
            self._show_color(color, f["color"])

    def _show_color(self, button, color):
        button.setText(tr('色：{0}').format(color) if color else tr('色…'))

    def _options_edited(self, *_):
        if self._loading:
            return
        o = self.options
        o["quick_size"] = self.quick_size.currentData()
        o["show_on_startup"] = self.startup.isChecked()
        for key, check in self.moves.items():
            o[key] = check.isChecked()
        o["lock_color"] = self.lock_color.isChecked()
        self.panel.bg_row.setEnabled(not o["lock_color"])
        o["tooltip_mode"] = next(m for m, r in self.tooltip_modes.items() if r.isChecked())
        for key, (family, size, bold, _) in self.fonts.items():
            o["fonts"][key].update(
                family=family.currentData(),
                size=0 if size.value() == 7 else size.value(), bold=bold.isChecked())

    def _set_color(self, key, color):
        self.options["fonts"][key]["color"] = color
        self._show_color(self.fonts[key][3], color)

    def _choose_color(self, key):
        color = QColorDialog.getColor(
            QColor(self.options["fonts"][key]["color"] or "#000000"), self)
        if color.isValid():
            self._set_color(key, color.name())

    # Templates

    def _template_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        box = QGroupBox(tr('使用中の設定'))
        inner = QVBoxLayout(box)
        self.current_label = QLabel()
        font = self.current_label.font()
        font.setBold(True)
        font.setPointSize(font.pointSize() + 2)
        self.current_label.setFont(font)
        inner.addWidget(self.current_label)
        self.folder_label = QLabel()
        self.folder_label.setWordWrap(True)
        inner.addWidget(self.folder_label)
        line = _row(inner, _button(tr('場所を変更…'), self._choose_location),
                    _button(tr('フォルダを開く'), self._open_folder))
        line.addStretch()
        layout.addWidget(box)

        box = QGroupBox(tr('テンプレート一覧'))
        inner = QVBoxLayout(box)
        self.templates = QListWidget()
        self.templates.itemDoubleClicked.connect(lambda *_: self._template("use"))
        inner.addWidget(self.templates)
        line = _row(inner, *[_button(t, lambda k=k: self._template(k)) for k, t in (
            ("use", tr('このテンプレートを使う')), ("copy", tr('複製')), ("rename", tr('名前変更')), ("delete", tr('削除')))])
        line.addStretch()
        line = _row(inner, _button(tr('標準版を追加'), lambda: self._add_bundled("Standard")),
                    _button(tr('簡易版を追加'), lambda: self._add_bundled("Simple")))
        line.addStretch()
        layout.addWidget(box, 1)

        box = QGroupBox(tr('テンプレートのエクスポート'))
        inner = QVBoxLayout(box)
        form = QFormLayout()
        self.export_name = QComboBox()
        form.addRow(tr('出力するテンプレート'), self.export_name)
        inner.addLayout(form)
        line = _row(inner, _button(tr('ZIPファイルに保存…'), self._export))
        line.addStretch()
        layout.addWidget(box)

        box = QGroupBox(tr('テンプレートのインポート'))
        inner = QVBoxLayout(box)
        self.import_file = _ZipEdit()
        self.import_file.setPlaceholderText(tr('ZIPファイルをここにドロップ、または「…」で選択'))
        self.import_file.textChanged.connect(
            lambda text: self.import_button.setEnabled(bool(text.strip())))
        row = QHBoxLayout()
        row.addWidget(self.import_file, 1)
        row.addWidget(_button("…", self._browse_import_file))
        inner.addLayout(row)
        self.import_button = _button(tr('インポート…'), self._import)
        self.import_button.setEnabled(False)
        line = _row(inner, self.import_button)
        line.addStretch()
        layout.addWidget(box)
        return page

    def _browse_import_file(self):
        path = QFileDialog.getOpenFileName(self, tr('ZIPを読み込む'), "", "ZIP (*.zip)")[0]
        if path:
            self.import_file.setText(path)

    def _export(self):
        name = self.export_name.currentData()
        if not name or not self._settle():
            return
        path = QFileDialog.getSaveFileName(
            self, tr('ZIPに書き出す'), name + ".zip", "ZIP (*.zip)")[0]
        if not path:
            return
        try:
            self.store.export_zip(path, name)
        except (OSError, ValueError, KeyError) as error:
            self._warn(error)
            return
        QMessageBox.information(
            self, self.windowTitle(), tr('「{0}」を書き出しました：\n{1}').format(name, path))

    def _import(self):
        """Add the template of the ZIP, or put chosen parts of it into the
        template in use."""
        path = self.import_file.text().strip()
        if not os.path.isfile(path):
            self._warn(tr('インポートするZIPファイルを指定してください。'))
            return
        if not self._settle():
            return
        try:
            name = self.store.zip_name(path)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
            self._warn(error)
            return
        dialog = _ResetDialog(name, self.store.current(), self,
                              title=tr('「{0}」をインポート').format(name))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.overwrite.isChecked():
            self._run(self.store.apply_zip, path, dialog.parts())
        else:
            self._run(self.store.import_zip, path, None, dialog.name.text())
        self.import_file.clear()

    def _fill_templates(self):
        current = self.store.current()
        self.templates.clear()
        for name in self.store.names():
            row = QListWidgetItem(name + (tr('\u3000● 使用中') if name == current else ""),
                                  self.templates)
            row.setData(USER_ROLE, name)
            if name == current:
                self.templates.setCurrentItem(row)
        self.current_label.setText(current)
        self.export_name.clear()
        for name in self.store.names():
            self.export_name.addItem(name, name)
        self.export_name.setCurrentIndex(max(0, self.export_name.findData(current)))
        if self.store.location() == "project":
            where = tr('このプロジェクト（QGZと同じ場所の ribbon_templates）')
        else:
            where = tr('このPC（QGISのプロファイル内）')
        self.folder_label.setText(
            tr('保存場所：{0}\n{1}\n※ 保存場所は、開いているプロジェクトごとに記録されます。').format(where, self.store.root()))

    def _open_folder(self):
        folder = self.store.root()
        os.makedirs(folder, exist_ok=True)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(folder)):
            self._warn(tr('次のフォルダを開いてください：\n{0}').format(folder))

    def _choose_location(self):
        dialog = _LocationDialog(self.store.location(), self.store.project_root() is not None, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        wanted = dialog.choice()
        if wanted == self.store.location() or not self._settle():
            return
        self._run(self.store.set_location, wanted)

    def _add_bundled(self, kind):
        """Add Standard or Simple as a new template of your own."""
        if not self._settle():
            return
        # Which language the template is in: its names, descriptions and
        # tooltips are shipped in both
        choices = ["日本語", "English"]
        picked, ok = QInputDialog.getItem(
            self, tr('標準版を追加') if kind == "Standard" else tr('簡易版を追加'),
            tr('テンプレートの言語'), choices, 1 if i18n.language() == "en" else 0, False)
        if not ok:
            return
        language = "en" if picked == "English" else "ja"
        # The folders are Standard / Simple; the templates made from them are
        # called 標準版 / 簡易版 (Standard / Simple in English)
        base = {("Standard", "ja"): '標準版', ("Simple", "ja"): '簡易版',
                ("Standard", "en"): 'Standard', ("Simple", "en"): 'Simple'}[(kind, language)]
        title = tr('標準版を追加') if kind == "Standard" else tr('簡易版を追加')
        names, name, number = self.store.names(), base, 2
        while name in names:
            name, number = f"{base}({number})", number + 1
        name = self._name(title, name)
        if name:
            self._run(self.store.create, name, kind, language)

    def _settle(self):
        """Apply or discard pending changes before switching; False: cancel."""
        if not self._dirty():
            return True
        yes, no, cancel = (QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No,
                           QMessageBox.StandardButton.Cancel)
        answer = QMessageBox.question(
            self, self.windowTitle(), tr('適用していない変更があります。適用しますか？'),
            yes | no | cancel, yes)
        if answer == yes:
            return self.apply()
        return answer == no

    def _name(self, title, text=""):
        name, ok = QInputDialog.getText(
            self, title, tr('テンプレート名'), QLineEdit.EchoMode.Normal, text)
        return name if ok else None

    def _template(self, operation):
        row = self.templates.currentItem()
        selected = row.data(USER_ROLE) if row else None
        if operation == "export":
            if not self._settle():
                return
            path = QFileDialog.getSaveFileName(
                self, tr('ZIPに書き出す'), self.store.current() + ".zip", "ZIP (*.zip)")[0]
            if path:
                self._run(self.store.export_zip, path)
            return
        if selected is None or not self._settle():
            return
        if operation == "use":
            self._run(self.store.select, selected)
        elif operation == "copy":
            name = self._name(tr('複製'))
            if name:
                self.store.select(selected)
                self._run(self.store.create, name, "current")
        elif operation == "rename":
            name = self._name(tr('名前変更'), selected)
            if name and name != selected:
                self._run(self.store.rename, selected, name)
        elif operation == "delete":
            if self._ask(tr('テンプレート「{0}」を本当に削除しますか？\n元に戻せません。').format(selected)):
                self._run(self.store.delete, selected)

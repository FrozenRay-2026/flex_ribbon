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
"""The ribbon widget: renders the layout (default plus user settings)."""

from qgis.core import QgsApplication
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QSize, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QPainter
from qgis.PyQt.QtWidgets import (
    QAction, QFrame, QHBoxLayout, QMessageBox, QScrollArea, QSizePolicy,
    QTabBar, QTabWidget, QToolButton, QWidget,
)

from .i18n import tr
from . import config as cfg
from .actions import clean_text
from .buttons import ButtonFactory, load_icon, make_font
from .groups import GroupFactory, background_of, paint_background
from .live_edit import LiveEditor, reorder_tabs
from .model import ModelBuilder, Source
from .styles import (
    CONTENT_HEIGHT, QUICK_ICON_SIZES, TITLE_HEIGHT, ribbon_stylesheet,
)


class _TabBar(QTabBar):
    """Tabs at least as high as the quick access buttons. A tab can have a
    color (laid over the tab) and a tile image; dragging a tab to a new place
    is reported by orderChanged once the mouse is released."""

    min_height = 0
    orderChanged = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.shades = {}  # index -> (QColor or None, QPixmap or None)
        self._moved = False
        self.tabMoved.connect(self._on_moved)
        self.setChangeCurrentOnDrag(True)

    def _on_moved(self, *_):
        self._moved = True

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self._moved:
            self._moved = False
            self.orderChanged.emit()

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        return QSize(size.width(), max(size.height(), self.min_height))

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.shades:
            return
        painter = QPainter(self)
        for index in range(self.count()):
            color, tile = self.shades.get(index, (None, None))
            if color is None and tile is None:
                continue
            if color is not None:
                color = QColor(color)
                color.setAlpha(110)  # over the tab: its label stays readable
            rect = self.tabRect(index).adjusted(0, 0, 0, -1)
            paint_background(painter, rect, color, tile)
        painter.end()


class _Container(QWidget):
    """The content of a tab page, with the tab's background."""

    color = None
    tile = None

    def paintEvent(self, event):
        paint_background(QPainter(self), self.rect(), self.color, self.tile)
        super().paintEvent(event)


def _make_tab_page():
    """Create a horizontally scrolling tab page. Returns (page, layout,
    container)."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.horizontalScrollBar().setStyleSheet("QScrollBar:horizontal{height:9px;}")
    container = _Container()
    layout = QHBoxLayout(container)
    layout.setContentsMargins(4, 2, 4, 0)
    layout.setSpacing(2)
    scroll.setWidget(container)
    return scroll, layout, container


class RibbonWidget(QTabWidget):
    def __init__(self, iface, config, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.main_window = iface.mainWindow()
        self.config = config
        # Set by the plugin: apply_edit(fn) changes the saved layout (fn gets
        # the layout) and rebuilds the ribbon; open_settings() opens the
        # settings window; store is the template store
        self.apply_edit = None
        self.apply_quick_edit = None
        self.open_settings = None
        self.store = None
        self.default = None
        self.shown = []
        self.editor = LiveEditor(self)
        self.builder = ModelBuilder(iface, self)
        self._catalog = None
        self.quick, self.right, self.options = cfg.settings_of(config)
        self.buttons = ButtonFactory(self.main_window, self.options)
        bar = _TabBar()
        bar.setMovable(self.options["move_tab"])
        bar.orderChanged.connect(self._tab_order_changed)
        self.editor.add_tab_bar(bar)
        bar.min_height = QUICK_ICON_SIZES[self.options["quick_size"]] + 10
        self.setTabBar(bar)
        self.setStyleSheet(ribbon_stylesheet(self.options["fonts"]))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setUsesScrollButtons(True)
        self._tab_of = {}
        self._found = {}
        self.currentChanged.connect(self._fill_current)

    def _source(self, item):
        ref = item["ref"]
        source = self.builder.sources.get(ref)
        if source is None and not ref.startswith(("alg:", "path:")):
            if ref not in self._found:  # searching the whole window is slow
                self._found[ref] = self.main_window.findChild(QAction, ref)
            action = self._found[ref]
            if action is not None:
                source = Source(action=action, name=ref)
        if source is not None:
            return source
        if ref.startswith("alg:"):
            return self._algorithm_source(ref, item["default_label"])
        if self._catalog is None:
            self._catalog = {r: s for r, _, s in self.builder.qgis_catalog()}
        return self._catalog.get(ref)

    def _algorithm_source(self, ref, label):
        alg_id = ref[len("alg:"):]
        alg = QgsApplication.processingRegistry().algorithmById(alg_id)
        action = QAction(alg.displayName() if alg else label, self)
        if alg:
            action.setIcon(alg.icon())
        action.setToolTip(tr('{0}（{1}）').format(action.text(), alg_id))
        action.triggered.connect(lambda *_: self._run_algorithm(alg_id))
        return Source(action=action)

    def _run_algorithm(self, alg_id):
        if QgsApplication.processingRegistry().algorithmById(alg_id) is None:
            QMessageBox.warning(
                self.main_window, tr('FlexRibbon'),
                tr('プロセシングの機能が見つかりません：{0}\n提供元のプラグインが有効か確認してください。').format(alg_id))
            return
        import processing

        processing.execAlgorithmDialog(alg_id)

    def _tab_order_changed(self):
        ids = [self.widget(i).property("ribbonTabId") for i in range(self.count())]
        if self.apply_edit is not None:
            QTimer.singleShot(0, lambda: self.apply_edit(lambda layout: reorder_tabs(layout, ids)))

    def build_ribbon(self):
        """Build the ribbon from the QGIS main window (the slow part: it is
        done once; refresh() reuses its result)."""
        self.default = self.builder.build()
        self._populate()

    def refresh(self, config=None):
        """Show a changed layout without building the default layout again
        (that scans the whole QGIS window, which is what makes a full
        rebuild slow)."""
        if config is not None:
            self.config = config
        current = self.current_tab_id()
        self.blockSignals(True)
        self.setUpdatesEnabled(False)
        try:
            while self.count():
                page = self.widget(0)
                self.removeTab(0)
                page.deleteLater()
            self.tabBar().shades.clear()
            self.editor.groups.clear()
            self._populate()
        finally:
            self.blockSignals(False)
            self.setUpdatesEnabled(True)
        self.show_tab(current)
        self._fill_current()

    def _populate(self):
        fonts = self.options["fonts"]
        self._groups = GroupFactory(fonts["group"])
        self.tabBar().setFont(make_font(self.tabBar().font(), fonts["tab"]))
        current = None
        self.shown = cfg.apply(self.default, self.config)
        self._tab_of = {}
        for tab in self.shown:
            if tab["hidden"]:
                continue
            page, layout, container = _make_tab_page()
            container.color, container.tile = background_of(tab["color"], tab["icon"])
            self.editor.add_page(page, container, tab["id"])
            page.setProperty("ribbonTabId", tab["id"])
            # The buttons of a tab are made when it is first shown
            self._tab_of[tab["id"]] = (tab, layout)
            index = self.addTab(page, tab["title"])
            shade = background_of(tab["color"], tab["icon"])
            if shade != (None, None):
                self.tabBar().shades[index] = shade
            if tab["default_current"]:
                current = page
        if current is not None:
            self.setCurrentWidget(current)
        self._fill_current()
        # Tab bar, one large button, group title, margins and scrollbar
        self.setFixedHeight(self.tabBar().sizeHint().height()
                            + CONTENT_HEIGHT + TITLE_HEIGHT + 14)

    def _fill_current(self, *_):
        page = self.currentWidget()
        if page is not None:
            self.fill_tab(page.property("ribbonTabId"))

    def fill_tab(self, tab_id):
        """Make the groups and buttons of a tab, once."""
        entry = self._tab_of.pop(tab_id, None)
        if entry is None:
            return
        tab, layout = entry
        for group in tab["groups"]:
            if group["hidden"]:
                continue
            made, entries = [], []
            for item in group["items"]:
                if item["hidden"]:
                    continue
                source = self._source(item)
                if source is not None:
                    button = self.buttons.make(item, source)
                    made.append((button, item["size"], item["column_break"]))
                    entries.append((item["key"], button))
            # A group without any button stays as a name-only group
            frame = self._groups.group(
                group["title"], made, group["show_title"],
                group["color"], group["icon"])
            layout.addWidget(frame)
            self.editor.add_group(frame, tab["id"], group["id"], entries)
        layout.addStretch()

    def fill_all(self):
        for tab_id in list(self._tab_of):
            self.fill_tab(tab_id)

    def corner_button(self, parent, action, icon="", tooltip="", default_icon=None,
                      show_icon=True):
        """A quick access or right corner button; None action: a plain one."""
        button = QToolButton(parent)
        button.setAutoRaise(True)
        if action is not None:
            button.setDefaultAction(action)
        size = QUICK_ICON_SIZES[self.options["quick_size"]]
        button.setIconSize(QSize(size, size))
        override = load_icon(icon) or default_icon

        def apply(*_, button=button):
            if sip.isdeleted(button):
                return
            if override is not None:
                button.setIcon(override)
            if tooltip:
                button.setToolTip(tooltip)
            if not show_icon and action is not None:
                button.setText(clean_text(action.text()).rstrip(".…"))
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)

        apply()
        if action is not None:
            action.changed.connect(apply)
        self.buttons.finish(button)
        return button

    def quick_bar(self):
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(2, 0, 6, 0)
        layout.setSpacing(0)
        buttons = []
        for index, entry in enumerate(self.quick):
            source = None if entry["hidden"] else self._source(entry)
            if source is None or source.action is None:
                continue
            button = self.corner_button(
                bar, source.action, entry["icon"], entry["tooltip"],
                show_icon=entry.get("show_icon", True))
            layout.addWidget(button)
            buttons.append((index, button))
        self.editor.add_quick(bar, buttons)
        return bar

    def refresh_quick(self, config):
        """Show a changed quick access bar (not its size: that needs a
        new ribbon)."""
        self.config = config
        self.quick, self.right, self.options = cfg.settings_of(config)
        old = self.cornerWidget(Qt.Corner.TopLeftCorner)
        bar = self.quick_bar()
        self.setCornerWidget(bar, Qt.Corner.TopLeftCorner)
        bar.show()  # a widget put in after the window is shown starts hidden
        if old is not None:
            old.deleteLater()

    def current_tab_id(self):
        page = self.currentWidget()
        return page.property("ribbonTabId") if page else None

    def show_tab(self, tab_id):
        for i in range(self.count()):
            if self.widget(i).property("ribbonTabId") == tab_id:
                self.setCurrentIndex(i)

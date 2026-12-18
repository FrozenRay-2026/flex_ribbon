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
"""Ribbon buttons: one tool button per layout item, in three sizes."""

from pathlib import Path

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QObject, QSize, Qt, QTimer
from qgis.PyQt.QtGui import QColor, QFont, QIcon, QPalette
from qgis.PyQt.QtWidgets import QMenu, QToolButton, QWidgetAction
try:  # Qt6: QAction lives in QtGui
    from qgis.PyQt.QtGui import QAction
except ImportError:  # Qt5
    from qgis.PyQt.QtWidgets import QAction

from ..tabs import BUTTON_MENUS, ICON_OVERRIDES
from .actions import clean_text
from .i18n import tr
from .styles import BUTTON_HEIGHTS, BUTTON_OBJECT_NAME, ICON_SIZES, LARGE_BUTTON_WIDTH

ICONS_DIR = Path(__file__).parent.parent / "icons"


def load_icon(path):
    """An icon from an image file or Qt resource; None if unusable."""
    if not path:
        return None
    if not path.startswith(":") and not Path(path).is_absolute():
        path = str(ICONS_DIR / path)
    icon = QIcon(path)
    # A missing file still gives a non-null QIcon, so check the pixmap
    return None if icon.pixmap(16, 16).isNull() else icon


def _borrowing_menu(source_menu, parent):
    """A menu of the ribbon button showing source_menu's actions. Opening
    QGIS' own menu (a child of its hidden button) closed it again on mouse
    release when it held a settings widget. A QWidgetAction's widget can only
    be in one menu, so the actions move here while the menu is open and go
    back afterwards."""
    menu = QMenu(parent)
    original = []

    def borrow():
        if menu.actions():
            # Reopened before give_back ran: still has them
            return
        original[:] = source_menu.actions()
        for a in original:
            source_menu.removeAction(a)
        menu.addActions(original)

    def give_back():
        if sip.isdeleted(menu) or sip.isdeleted(source_menu):
            return
        for a in menu.actions():
            menu.removeAction(a)
        source_menu.addActions(original)

    menu.aboutToShow.connect(borrow)
    # Once the menu has finished hiding (and triggered a chosen action)
    menu.aboutToHide.connect(lambda: QTimer.singleShot(0, give_back))
    return menu


def _sync_menu_button(button, action, first_tool_icon=False):
    """Keep a popup-only menu button aligned with its source action.
    first_tool_icon: without an icon of its own, use the first tool's."""
    if sip.isdeleted(button):
        return
    button.setText(clean_text(action.text()))
    icon = action.icon()
    if first_tool_icon and icon.isNull() and action.menu() is not None:
        icons = [a.icon() for a in action.menu().actions() if not a.icon().isNull()]
        if icons:
            icon = icons[0]
    button.setIcon(icon)
    button.setToolTip(clean_text(action.toolTip()) or clean_text(action.text()))
    button.setStatusTip(action.statusTip())
    button.setEnabled(action.isEnabled())
    button.setVisible(action.isVisible())


def _sync_popup_menu(popup_menu, source_menu):
    """Mirror the current actions from a source menu into a detached popup."""
    popup_menu.clear()
    popup_menu.addActions(source_menu.actions())


def make_font(base, setting):
    """base font changed by a font setting of the options."""
    font = QFont(base)
    if setting["family"]:
        font.setFamily(setting["family"])
    if setting["size"]:
        font.setPixelSize(setting["size"])
    if setting["bold"]:
        font.setBold(True)
    return font


class _NoToolTips(QObject):
    def eventFilter(self, obj, event):
        return event.type() == QEvent.Type.ToolTip


class ButtonFactory:
    def __init__(self, main_window, options):
        self.main_window = main_window
        self.options = options
        self._blocker = _NoToolTips(main_window)

    def finish(self, btn):
        """Apply the options common to all ribbon buttons."""
        if self.options["tooltip_mode"] == "off":
            btn.installEventFilter(self._blocker)

    def _font(self, btn):
        setting = self.options["fonts"]["button"]
        btn.setFont(make_font(btn.font(), setting))
        # the color comes from the ribbon stylesheet (see styles.py)
        btn.setObjectName(BUTTON_OBJECT_NAME)

    def make(self, item, source):
        """The button of a layout item (see config.py)."""
        btn = QToolButton()
        btn.setAutoRaise(True)
        action = source.action
        if source.widget is not None:
            self._setup_clone(btn, source.widget)
        elif action.menu() is not None:
            _sync_menu_button(btn, action, True)
            popup = QMenu(btn)
            _sync_popup_menu(popup, action.menu())
            popup.aboutToShow.connect(
                lambda popup=popup, action=action: _sync_popup_menu(popup, action.menu()))
            btn.setMenu(popup)
            btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        else:
            btn.setDefaultAction(action)
            self._add_dropdown(btn, action)

        override = load_icon(item["icon"]) or load_icon(ICON_OVERRIDES.get(source.name))
        label = item["label"] or item["default_label"]
        size = item["size"]
        mode = self.options["tooltip_mode"]
        if mode == "custom" and not item["tooltip"]:
            btn.installEventFilter(self._blocker)  # no tip set: none shown
        self._font(btn)
        self.finish(btn)

        def apply(*_, btn=btn):
            if sip.isdeleted(btn):
                return
            btn.setText(label)
            if override is not None:
                btn.setIcon(override)
            elif source.widget is None and action.menu() is not None:
                _sync_menu_button(btn, action, True)
                btn.setText(label)
            if item["tooltip"] and mode in ("custom", "custom_qgis"):
                btn.setToolTip(item["tooltip"])
            self._style(btn, size, item["show_label"], item.get("show_icon", True))

        apply()
        # The button resets text and icon from its action on every change
        if action is not None:
            action.changed.connect(apply)
        return btn

    def _style(self, btn, size, show_label, show_icon=True):
        btn.setIconSize(QSize(ICON_SIZES[size], ICON_SIZES[size]))
        # Without an icon (hidden or missing) the label is always shown
        if btn.icon().isNull() or not show_icon:
            style = Qt.ToolButtonStyle.ToolButtonTextOnly
        elif not show_label:
            style = Qt.ToolButtonStyle.ToolButtonIconOnly
        elif size == "L":
            style = Qt.ToolButtonStyle.ToolButtonTextUnderIcon
        else:
            style = Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        btn.setToolButtonStyle(style)
        btn.setFixedHeight(BUTTON_HEIGHTS[size])
        btn.setMinimumWidth(0)
        width = LARGE_BUTTON_WIDTH if size == "L" else BUTTON_HEIGHTS[size]
        btn.setMinimumWidth(max(width, btn.sizeHint().width()))

    def _setup_clone(self, btn, widget):
        """Mirror a QGIS tool button (of a QWidgetAction)."""
        btn.setIcon(widget.icon())
        btn.setToolTip(widget.toolTip())
        menu = widget.menu()
        if menu is not None:
            if any(isinstance(a, QWidgetAction) for a in menu.actions()):
                btn.setMenu(_borrowing_menu(menu, btn))
            else:
                btn.setMenu(menu)
            btn.setPopupMode(widget.popupMode())
        btn.clicked.connect(widget.click)

    def _add_dropdown(self, btn, action):
        entries = BUTTON_MENUS.get(action.objectName())
        if isinstance(entries, str):
            menu = self.main_window.findChild(QMenu, entries)
        elif entries:
            menu = self._make_button_menu(entries, btn)
        else:
            menu = None
        if menu is not None:
            btn.setMenu(menu)
            btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

    def _make_button_menu(self, entries, parent):
        """Build a dropdown for BUTTON_MENUS entries: QGIS' own actions, or
        relabelled proxies for (objectName, label) entries."""
        menu = QMenu(parent)
        for entry in entries:
            name, label = entry if isinstance(entry, tuple) else (entry, None)
            source = self.main_window.findChild(QAction, name)
            if source is None:
                continue
            if label is None:
                # Shares its enabled and checked state with QGIS
                menu.addAction(source)
                continue
            proxy = menu.addAction(source.icon(), tr(label))
            proxy.triggered.connect(source.trigger)

            def sync(proxy=proxy, source=source):
                if not sip.isdeleted(proxy):
                    proxy.setEnabled(source.isEnabled())

            sync()
            source.changed.connect(sync)
        return menu

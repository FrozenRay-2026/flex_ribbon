# -*- coding: utf-8 -*-
# QGIS FlexRibbon (QGIS plugin)
#
# Copyright (c) 2026 Eithan Weiss Schonberg (original work, Ribbon Toolbar
# 0.5.0)
# Copyright (c) 2026 FrozenRay-2026 (QGIS FlexRibbon)
# Based on Ribbon Toolbar 0.5.0; Japanese/English UI, ribbon customization,
# templates
# 2026-12-13: added the ribbon settings dialog
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License; see the LICENSE file.
"""
Main plugin class for FlexRibbon.
Handles plugin lifecycle and toggling between ribbon and classic UI.
"""

from .ribbon import i18n
from .ribbon.i18n import tr
from pathlib import Path

from qgis.core import QgsApplication, QgsProject
from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (
    QAction,
    QDockWidget,
    QHBoxLayout,
    QMenu,
    QMessageBox,
    QToolBar,
    QToolButton,
    QWidget,
)

# Title of the plugin's entry in the Plugins menu
PLUGIN_MENU = "FlexRibbon(&R)"  # translated with tr() when used


class RibbonToolbarPlugin:
    """QGIS Plugin: Replaces menus/toolbars with a ribbon interface."""

    RIBBON_OBJECT_NAME = "RibbonToolbarMain"

    # Actions added to the Layers panel toolbar while the ribbon is active
    # (inserted after its first action, "Layer Styling")
    LAYER_PANEL_ACTIONS = ["mActionCopyStyle", "mActionPasteStyle"]

    # Toolbars shown when the ribbon is turned off if none was visible
    # before it was turned on
    DEFAULT_TOOLBARS = {
        "mFileToolBar",
        "mDigitizeToolBar",
        "mMapNavToolBar",
        "mAttributesToolBar",
        "mPluginToolBar",
        "mSnappingToolBar",
        "mDataSourceManagerToolBar",
        "mSelectionToolBar",
    }

    def __init__(self, iface):
        self.iface = iface
        self.main_window = iface.mainWindow()
        self.ribbon_active = False
        self.ribbon_toolbar = None
        self.ribbon_widget = None
        self.toggle_action = None
        self.menubar_action = None
        # Store original visibility states for toolbars
        self._original_toolbar_visibility = {}
        self._original_menubar_visible = True
        self._original_menubar_max_height = None
        self.icons_dir = Path(__file__).parent / "icons"
        # Actions added to the Layers panel toolbar (+ trailing separator)
        self._layer_panel_toolbar = None
        self._layer_panel_added_actions = []
        # Menubar corner widget
        self._corner_widget = None
        self._corner_layout = None
        self.settings_action = None
        self._store = None
        self._dialog_open = False
        self._dialog = None
        self._dialog_reader = None
        self._dialog_where = None
        self._rebuild_timer = None
        self._built_from = None
        self._last_folder = None  # folder of the project before a "Save As"

    def initGui(self):
        """Called when plugin is loaded."""
        self._load_language()
        self._menu_title = tr(PLUGIN_MENU)
        # Toggle action
        self.toggle_action = QAction(
            self._icon("icon.svg"), tr('FlexRibbon切替'), self.main_window
        )
        self.toggle_action.setCheckable(True)
        self.toggle_action.setChecked(True)
        self.toggle_action.triggered.connect(self._on_toggle)
        self.toggle_action.toggled.connect(self._update_toggle_text)
        self._update_toggle_text()
        self.iface.addToolBarIcon(self.toggle_action)
        self.iface.addPluginToMenu(self._menu_title, self.toggle_action)

        # Show/hide the (collapsed) menubar while the ribbon is active
        self.menubar_action = QAction(
            self._icon("menubar.svg"),
            tr('メニューバーの表示切替'),
            self.main_window,
        )
        self.menubar_action.setCheckable(True)
        self.menubar_action.toggled.connect(self._set_menubar_expanded)

        # Create the menubar corner widget as a proper child of the menubar so it
        # is still visible when the main window layout is finalized after startup.
        self._corner_widget = QWidget(self.main_window.menuBar())
        self._corner_widget.setObjectName("RibbonToggleCornerWidget")
        self._corner_widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._corner_layout = QHBoxLayout(self._corner_widget)
        self._corner_layout.setContentsMargins(0, 0, 10, 0)
        self._corner_layout.setSpacing(0)

        toggle_button = self._make_toggle_button(self._corner_widget)
        self._corner_layout.addWidget(toggle_button)
        self._corner_widget.setVisible(True)
        self.main_window.menuBar().setCornerWidget(
            self._corner_widget, Qt.Corner.TopRightCorner
        )

        self.settings_action = QAction(
            self._icon("settings.svg"), tr('リボンの設定…'), self.main_window
        )
        self.settings_action.triggered.connect(lambda *_: self._show_settings())
        self.iface.addPluginToMenu(self._menu_title, self.settings_action)

        from .ribbon.storage import Store

        profile = Path(QgsApplication.qgisSettingsDirPath())
        self._take_over_earlier_data(profile)
        self._store = Store(
            str(profile / "flex_ribbon_data"),
            self._project_folder,
        )
        # Rebuild when Processing tools appear later (other plugins)
        self._rebuild_timer = QTimer(self.main_window)
        self._rebuild_timer.setSingleShot(True)
        self._rebuild_timer.setInterval(500)
        self._rebuild_timer.timeout.connect(self._rebuild_ribbon)
        QgsApplication.processingRegistry().providerAdded.connect(
            self._on_provider_added
        )
        # Project templates change with the project
        for signal, slot in self._project_connections():
            signal.connect(slot)
        self._last_folder = self._project_folder()

        # Connect to initialization completed to render ribbon
        self.iface.initializationCompleted.connect(self._on_initialization_completed)

    def unload(self):
        """Called when plugin is unloaded."""
        self._close_settings()
        if self.ribbon_active:
            self._deactivate_ribbon()
        self.iface.removePluginMenu(self._menu_title, self.toggle_action)
        self.iface.removeToolBarIcon(self.toggle_action)
        self.iface.removePluginMenu(self._menu_title, self.settings_action)
        QgsApplication.processingRegistry().providerAdded.disconnect(
            self._on_provider_added
        )
        for signal, slot in self._project_connections():
            signal.disconnect(slot)
        self._rebuild_timer.stop()
        self.menubar_action.deleteLater()
        self.menubar_action = None

        # Disconnect initialization signal if still connected
        try:
            self.iface.initializationCompleted.disconnect(
                self._on_initialization_completed
            )
        except TypeError:
            pass

        # Remove the toggle button from the menubar corner
        if self._corner_widget is not None:
            self._corner_widget.hide()
            self._corner_widget.deleteLater()
            self._corner_widget = None
        menubar = self.main_window.menuBar()
        menubar.setCornerWidget(QWidget())

    def _icon(self, file_name):
        """Load an icon from the plugin's icons folder (a null icon if the
        file is missing)."""
        return QIcon(str(self.icons_dir / file_name))

    def _main_window_toolbars(self):
        """Toolbars docked to the main window (not toolbars inside panels),
        except the ribbon."""
        return [
            tb
            for tb in self.main_window.findChildren(QToolBar)
            if tb.parent() == self.main_window
            and tb.objectName() != self.RIBBON_OBJECT_NAME
        ]

    def _make_toggle_button(self, parent=None):
        """Create a tool button bound to the toggle action."""
        button = QToolButton(parent)
        button.setDefaultAction(self.toggle_action)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        return button

    def _on_provider_added(self, *_):
        if self.ribbon_active:
            self._rebuild_timer.start()

    @staticmethod
    def _project_folder():
        path = QgsProject.instance().absoluteFilePath()
        return str(Path(path).parent) if path and Path(path).parent.is_dir() else None

    def _project_connections(self):
        project = QgsProject.instance()
        return ((project.readProject, self._on_project_changed),
                (project.cleared, self._on_project_changed),
                (project.projectSaved, self._on_project_saved))

    def _on_project_saved(self, *_):
        """After "Save As": offer to take the ribbon settings along."""
        before, folder = self._last_folder, self._project_folder()
        # the old folder still has its ribbon_templates: ask it directly
        if before and folder and before != folder \
                and self._store.location_at(before) == "project" \
                and not (Path(folder) / "ribbon_templates").exists():
            answer = QMessageBox.question(
                self.main_window, tr('FlexRibbon'),
                tr('このプロジェクトは、プロジェクト専用のリボン設定を使っています。\n新しい保存先にも、リボンの設定をコピーしますか？'))
            if answer == QMessageBox.StandardButton.Yes:
                try:
                    self._store.copy_project_templates(before, folder)
                except (OSError, ValueError) as error:
                    QMessageBox.warning(
                        self.main_window, tr('FlexRibbon'),
                        tr('リボンの設定をコピーできませんでした：{0}').format(error))
        self._on_project_changed()

    def _on_project_changed(self, *_):
        self._last_folder = self._project_folder()
        if self._dialog is not None and self._where() != self._dialog_where:
            self._close_settings(tr('プロジェクトが切り替わったため、リボンの設定を閉じました。'))
        # Each project decides between its own templates and the local ones
        if self.ribbon_active and self._where() != self._built_from:
            self._rebuild_timer.start()

    @staticmethod
    def _take_over_earlier_data(profile):
        """Copy the settings of the earlier name of this plugin
        (ribbon_toolbar_ja_data) once, if there are no settings yet."""
        import shutil

        new, old = profile / "flex_ribbon_data", profile / "ribbon_toolbar_ja_data"
        if not new.exists() and old.is_dir():
            try:
                shutil.copytree(old, new)
            except OSError:
                pass

    def _load_language(self):
        """The language (Japanese / English) chosen last time."""
        import json

        path = (Path(QgsApplication.qgisSettingsDirPath())
                / "flex_ribbon_data" / "plugin_settings.json")
        try:
            i18n.set_language(json.loads(path.read_text(encoding="utf-8")).get("language"))
        except (OSError, ValueError, AttributeError):
            i18n.set_language("ja")

    def _update_toggle_text(self, *_):
        """The toggle says what it does: show the ribbon while it is hidden."""
        if self.toggle_action is not None:
            self.toggle_action.setText(
                tr('リボン非表示') if self.toggle_action.isChecked() else tr('リボン表示'))

    def _retranslate(self):
        """Texts of the menus and actions in the language now chosen."""
        self._update_toggle_text()
        self.menubar_action.setText(tr("メニューバーの表示切替"))
        self.settings_action.setText(tr("リボンの設定…"))
        for action in (self.toggle_action, self.settings_action):
            self.iface.removePluginMenu(self._menu_title, action)
        self._menu_title = tr(PLUGIN_MENU)
        self.iface.addPluginToMenu(self._menu_title, self.toggle_action)
        self.iface.addPluginToMenu(self._menu_title, self.settings_action)

    def _where(self):
        return (self._store.root(), self._store.current())

    def _show_settings(self):
        """Open the settings window. It does not block QGIS."""
        if self._dialog_open:
            if self._dialog is not None:
                self._dialog.show()
                self._dialog.raise_()
                self._dialog.activateWindow()
            return
        from .ribbon.settings_dialog import SettingsDialog
        from .ribbon.widget import RibbonWidget

        self._dialog_open = True
        # A hidden ribbon that only reads the default layout
        reader = RibbonWidget(self.iface, self._store.load(), self.main_window)
        reader.hide()
        try:
            current = (
                self.ribbon_widget.current_tab_id() if self.ribbon_active else None
            )
            dialog = SettingsDialog(
                reader, self._store, self._rebuild_ribbon, self.main_window, current
            )
        except Exception:
            reader.deleteLater()
            self._dialog_open = False
            raise
        self._dialog = dialog
        self._dialog_reader = reader
        self._dialog_where = self._where()
        dialog.setModal(False)
        dialog.finished.connect(self._on_dialog_finished)
        dialog.show()
        if self._store.error:
            QMessageBox.warning(
                dialog,
                tr('リボンの設定'),
                tr('設定ファイルが読めないため、プラグイン標準の配置を表示します。\n元のファイルは .bak として残しています。'),
            )

    def _on_dialog_finished(self, *_):
        dialog, reader = self._dialog, self._dialog_reader
        self._dialog = None
        self._dialog_reader = None
        language_changed = bool(dialog and dialog.language_changed)
        if dialog is not None:
            try:
                dialog.finished.disconnect(self._on_dialog_finished)
            except (TypeError, RuntimeError):
                pass
            dialog.deleteLater()
        if reader is not None:
            reader.deleteLater()
        self._dialog_open = False
        if language_changed:
            # the ribbon and the menus in the new language, then the window again
            self._retranslate()
            self._rebuild_ribbon()
            QTimer.singleShot(0, self._show_settings)

    def _close_settings(self, message=None):
        if self._dialog is not None:
            if message:
                self.iface.messageBar().pushInfo(tr('リボンの設定'), message)
            self._dialog.reject()

    def _live_edit(self, change):
        """An edit made on the ribbon itself (menus, drag and drop): change
        gets the layout; the result is saved and shown."""
        from .ribbon import config as cfg

        if self._dialog_open:
            self.iface.messageBar().pushWarning(
                tr('FlexRibbon'), tr('リボンの設定画面を閉じてから、リボン上で編集してください。'))
            return
        widget = self.ribbon_widget
        if widget is None or widget.default is None:
            return
        saved = self._store.load()
        layout = cfg.apply(widget.default, saved)
        change(layout)
        new = cfg.diff(widget.default, layout, saved)
        for key in ("quick", "right", "options"):
            if key in saved:
                new[key] = saved[key]
        try:
            self._store.save(new)
        except Exception as error:  # e.g. the file was changed elsewhere
            self.iface.messageBar().pushWarning(tr('FlexRibbon'), str(error))
            return
        # Only the ribbon's contents change: the toolbar, its position and
        # the default layout are kept
        widget.refresh(self._store.load())

    def _live_edit_quick(self, change, resize=False):
        """An edit of the quick access bar made on it: change(quick, options)
        gets the list of entries and the options."""
        from .ribbon import config as cfg

        if self._dialog_open:
            self.iface.messageBar().pushWarning(
                tr('FlexRibbon'), tr('リボンの設定画面を閉じてから、リボン上で編集してください。'))
            return
        widget = self.ribbon_widget
        if widget is None:
            return
        saved = self._store.load()
        quick, _right, options = cfg.settings_of(saved)
        change(quick, options)
        saved["quick"] = quick
        saved["options"] = options
        try:
            self._store.save(saved)
        except Exception as error:
            self.iface.messageBar().pushWarning(tr('FlexRibbon'), str(error))
            return
        if resize:
            self._rebuild_ribbon()
        else:
            widget.refresh_quick(self._store.load())

    def _rebuild_ribbon(self):
        """Show changed settings without restarting QGIS."""
        if not self.ribbon_active:
            return
        current = self.ribbon_widget.current_tab_id()
        area = self.main_window.toolBarArea(self.ribbon_toolbar) \
            if self.ribbon_toolbar else None
        self._remove_ribbon_toolbar()
        self._create_ribbon(area)
        self.ribbon_widget.show_tab(current)

    def _make_right_bar(self):
        """Settings, menubar toggle, ribbon toggle and the menu button."""
        ribbon = self.ribbon_widget
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(6, 0, 2, 0)
        layout.setSpacing(0)
        for key, action, file_name in (
            ("settings", self.settings_action, "settings.svg"),
            ("menubar", self.menubar_action, "menubar.svg"),
            ("toggle", self.toggle_action, "icon.svg"),
            ("menu", None, "hamburger.svg"),
        ):
            setting = ribbon.right[key]
            button = ribbon.corner_button(
                bar, action, setting["icon"], setting["tooltip"], self._icon(file_name)
            )
            if action is None:
                button.setToolTip(setting["tooltip"] or tr('メニュー'))
                button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                button.setStyleSheet("QToolButton::menu-indicator { image: none; }")
                menu = QMenu(button)
                # Rebuild on each show so menus added later appear
                menu.aboutToShow.connect(
                    lambda menu=menu: self._populate_hamburger_menu(menu)
                )
                button.setMenu(menu)
            layout.addWidget(button)
        return bar

    def _populate_hamburger_menu(self, menu):
        menu.clear()
        for action in self.main_window.menuBar().actions():
            if action.menu() is not None and action.isVisible():
                menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self.settings_action)
        menu.addAction(self.menubar_action)
        menu.addAction(self.toggle_action)

    def _set_menubar_expanded(self, expanded):
        """Expand or collapse the menubar while the ribbon is active."""
        if not self.ribbon_active:
            return
        menubar = self.main_window.menuBar()
        menubar.setMaximumHeight(
            self._original_menubar_max_height if expanded else 0
        )

    def _layers_panel_toolbar(self):
        """Return the toolbar of the Layers panel, if there is one."""
        for dock in self.main_window.findChildren(QDockWidget):
            if dock.objectName() == "Layers":
                toolbars = dock.findChildren(QToolBar)
                return toolbars[0] if toolbars else None
        return None

    def _add_layer_panel_actions(self):
        toolbar = self._layers_panel_toolbar()
        if toolbar is None:
            return
        actions = [
            a
            for a in (
                self.main_window.findChild(QAction, name)
                for name in self.LAYER_PANEL_ACTIONS
            )
            if a is not None and a not in toolbar.actions()
        ]
        if not actions:
            return
        existing = toolbar.actions()
        before = existing[1] if len(existing) > 1 else None
        separator = QAction(toolbar)
        separator.setSeparator(True)
        added = actions + [separator]
        toolbar.insertActions(before, added)
        self._layer_panel_toolbar = toolbar
        self._layer_panel_added_actions = added

    def _remove_layer_panel_actions(self):
        toolbar = self._layer_panel_toolbar
        if toolbar is not None and not sip.isdeleted(toolbar):
            for action in self._layer_panel_added_actions:
                toolbar.removeAction(action)
                if action.isSeparator():
                    action.deleteLater()
        self._layer_panel_toolbar = None
        self._layer_panel_added_actions = []

    def _on_initialization_completed(self):
        """Called after QGIS initialization is complete. Activate ribbon and render UI."""
        try:
            self.iface.initializationCompleted.disconnect(
                self._on_initialization_completed
            )
        except TypeError:
            pass

        from .ribbon.config import settings_of

        if settings_of(self._store.load())[2]["show_on_startup"]:
            self._on_toggle(True)
        else:
            self.toggle_action.setChecked(False)

    def _on_toggle(self, checked):
        if checked:
            self._activate_ribbon()
        else:
            self._deactivate_ribbon()

    def _activate_ribbon(self):
        """Hide menus/toolbars and show the ribbon."""
        if self.ribbon_active:
            return

        # Save current state
        self._original_menubar_visible = self.main_window.menuBar().isVisible()
        self._original_toolbar_visibility = {
            tb.objectName(): tb.isVisible() for tb in self._main_window_toolbars()
        }

        self._create_ribbon()

        # Hide toolbars docked to the main window only (not toolbars inside panels)
        for tb in self._main_window_toolbars():
            tb.setVisible(False)

        # Collapse the menubar instead of hiding it: Qt only triggers menu
        # action shortcuts while the menubar is visible
        menubar = self.main_window.menuBar()
        self._original_menubar_max_height = menubar.maximumHeight()
        menubar.setMaximumHeight(0)

        self._add_layer_panel_actions()

        self.ribbon_active = True
        self.toggle_action.setChecked(True)
        self.menubar_action.setChecked(False)

    def _create_ribbon(self, area=None):
        # Build the ribbon
        from .ribbon import RibbonWidget

        self._built_from = self._where()
        self._last_folder = self._project_folder()
        config = self._store.load()

        self.ribbon_widget = RibbonWidget(self.iface, config, self.main_window)
        self.ribbon_widget.apply_edit = self._live_edit
        self.ribbon_widget.apply_quick_edit = self._live_edit_quick
        self.ribbon_widget.open_settings = self._show_settings
        self.ribbon_widget.store = self._store

        # Create the hosting toolbar
        self.ribbon_toolbar = QToolBar(tr('リボン'), self.main_window)
        self.ribbon_toolbar.setObjectName(self.RIBBON_OBJECT_NAME)
        self.ribbon_toolbar.setMovable(False)
        self.ribbon_toolbar.setFloatable(False)
        self.ribbon_toolbar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)

        self.ribbon_widget.build_ribbon()
        # LibreOffice-style corners: quick access buttons left of the tabs,
        # hamburger menu (which also holds the ribbon toggle) on the right
        self.ribbon_widget.setCornerWidget(
            self.ribbon_widget.quick_bar(), Qt.Corner.TopLeftCorner
        )
        self.ribbon_widget.setCornerWidget(
            self._make_right_bar(), Qt.Corner.TopRightCorner
        )
        self.ribbon_toolbar.addWidget(self.ribbon_widget)
        self.main_window.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.ribbon_toolbar)

    def _remove_ribbon_toolbar(self):
        if self.ribbon_toolbar:
            self.main_window.removeToolBar(self.ribbon_toolbar)
            self.ribbon_toolbar.deleteLater()
            self.ribbon_toolbar = None
            self.ribbon_widget = None

    def _deactivate_ribbon(self):
        """Restore menus/toolbars and remove the ribbon."""
        if not self.ribbon_active:
            return

        self._remove_ribbon_toolbar()
        self._remove_layer_panel_actions()

        # Mark inactive before unchecking menubar_action, so its handler
        # does not change the menubar height
        self.ribbon_active = False
        # Restore menubar
        self.menubar_action.setChecked(False)
        menubar = self.main_window.menuBar()
        if self._original_menubar_max_height is not None:
            menubar.setMaximumHeight(self._original_menubar_max_height)
            self._original_menubar_max_height = None
        menubar.setVisible(True)

        # Check if all toolbars are false - if so, use defaults
        all_toolbars_false = all(
            not visible for visible in self._original_toolbar_visibility.values()
        )

        # Restore toolbars
        for tb in self._main_window_toolbars():
            if tb.isVisible():
                continue
            name = tb.objectName()
            if name in self._original_toolbar_visibility:
                if all_toolbars_false:
                    # Show default toolbars if all were hidden
                    tb.setVisible(name in self.DEFAULT_TOOLBARS)
                else:
                    # Otherwise restore original visibility
                    tb.setVisible(self._original_toolbar_visibility[name])

        self.toggle_action.setChecked(False)

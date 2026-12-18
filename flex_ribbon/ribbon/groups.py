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
"""Ribbon groups: framed columns of buttons with a title below."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QPainter, QPixmap
from qgis.PyQt.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from .styles import (
    CONTENT_HEIGHT, GROUP_FRAME_STYLE, GROUP_TITLE_STYLE, ROWS, TITLE_HEIGHT,
    divider_color,
)


def paint_background(painter, rect, color, tile):
    """A background color (QColor or None) and a tile image (QPixmap or
    None) repeated over rect."""
    if color is not None:
        painter.fillRect(rect, color)
    if tile is not None and not tile.isNull():
        painter.drawTiledPixmap(rect, tile)


def background_of(color, path):
    """(QColor or None, QPixmap or None) of the color and tile settings."""
    from .buttons import ICONS_DIR
    import os

    shade = QColor(color) if color else None
    if shade is not None and not shade.isValid():
        shade = None
    tile = None
    if path:
        full = path if os.path.isabs(path) else str(ICONS_DIR / path)
        tile = QPixmap(full)
        if tile.isNull():
            tile = None
    return shade, tile


class _GroupFrame(QFrame):
    """A group frame with a painted divider on its right edge. It can have
    a background color and a tile image, and carries what drag and drop and
    the context menu need (group id, tab id)."""

    color = None
    tile = None

    def paintEvent(self, event):
        paint_background(QPainter(self), self.rect(), self.color, self.tile)
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setPen(divider_color(self.palette()))
        x = self.width() - 1
        painter.drawLine(x, 0, x, self.height() - 1)
        painter.end()


def fill_columns(frame, buttons):
    """(Re)arrange the buttons of a group frame: [(button, size,
    column_break)]. Consecutive buttons of one size share a column (large 1,
    medium 2, small 3)."""
    row = frame.row
    while row.count():  # the old columns (the buttons stay)
        item = row.takeAt(0)
        column = item.layout()
        if column is not None:
            while column.count():
                column.takeAt(0)
            column.deleteLater()
    column, column_size = None, None
    for button, size, column_break in buttons:
        if column is None or size != column_size or column_break \
                or column.count() >= ROWS[size]:
            if column is not None:
                column.addStretch()
            column, column_size = QVBoxLayout(), size
            column.setSpacing(0)
            row.addLayout(column)
        column.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
    if column is not None:
        column.addStretch()
    frame.holder.setMinimumWidth(0 if buttons else 48)
    frame.buttons = list(buttons)


class GroupFactory:
    def __init__(self, font):
        self.font = font  # font setting of the group names

    def group(self, title, buttons, show_title=True, color="", tile=""):
        """buttons: [(button, size, column_break)] in order. Consecutive
        buttons of one size share a column (large 1, medium 2, small 3)."""
        frame = _GroupFrame()
        frame.color, frame.tile = background_of(color, tile)
        frame.setObjectName("ribbonGroup")
        frame.setStyleSheet(GROUP_FRAME_STYLE)
        main = QVBoxLayout(frame)
        main.setContentsMargins(4, 0, 4, 0)
        main.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(2)
        holder = QFrame()
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        holder.setFixedHeight(CONTENT_HEIGHT)
        frame.row, frame.holder, frame.buttons = row, holder, []
        fill_columns(frame, buttons)
        main.addWidget(holder)
        # A hidden name keeps its space, so buttons stay aligned
        label = QLabel(title if show_title else "")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        style = GROUP_TITLE_STYLE
        if self.font["family"]:
            style += f" font-family: '{self.font['family']}';"
        if self.font["size"]:
            style += f" font-size: {self.font['size']}px;"
        if self.font["bold"]:
            style += " font-weight: bold;"
        if self.font["color"]:
            style += f" color: {self.font['color']};"
        label.setStyleSheet(style)
        label.setFixedHeight(TITLE_HEIGHT)
        main.addWidget(label)
        return frame

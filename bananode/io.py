"""Project save/load and PNG/PDF/SVG export.

Exports use the light colors in either theme: they end up on paper and in
documents.
"""

from __future__ import annotations

import json

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgGenerator

from . import colors

EXPORT_MARGIN = 24


def save_project(scene, path: str):
    scene.finish_active_edit()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(scene.to_dict(), fh, ensure_ascii=False, indent=2)
    scene.set_clean()


def load_project(scene, path: str):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    scene.load_dict(data)


def _content_rect(scene) -> QRectF:
    rect = scene.itemsBoundingRect()
    if rect.isEmpty():
        return QRectF()
    return rect.adjusted(-EXPORT_MARGIN, -EXPORT_MARGIN, EXPORT_MARGIN, EXPORT_MARGIN)


def export_png(scene, path: str, scale: float = 2.0) -> bool:
    scene.finish_active_edit()
    scene.clearSelection()
    rect = _content_rect(scene)
    if rect.isEmpty():
        return False
    image = QImage(
        max(1, int(rect.width() * scale)),
        max(1, int(rect.height() * scale)),
        QImage.Format_ARGB32,
    )
    image.fill(QColor("#FFFFFF"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    with colors.using(colors.LIGHT):
        scene.render(painter, QRectF(image.rect()), rect)
    painter.end()
    return image.save(path)


def export_svg(scene, path: str) -> bool:
    scene.finish_active_edit()
    scene.clearSelection()
    rect = _content_rect(scene)
    if rect.isEmpty():
        return False
    generator = QSvgGenerator()
    generator.setFileName(path)
    generator.setSize(QSize(int(rect.width()), int(rect.height())))
    generator.setViewBox(QRectF(0, 0, rect.width(), rect.height()))
    generator.setTitle("Bananode flowchart")
    painter = QPainter(generator)
    if not painter.isActive():
        return False  # device could not be opened / written
    with colors.using(colors.LIGHT):
        scene.render(painter, QRectF(0, 0, rect.width(), rect.height()), rect)
    painter.end()
    return True


def export_pdf(scene, path: str) -> bool:
    scene.finish_active_edit()
    scene.clearSelection()
    rect = _content_rect(scene)
    if rect.isEmpty():
        return False
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setResolution(300)
    writer.setTitle("Bananode flowchart")
    painter = QPainter(writer)
    if not painter.isActive():
        return False  # device could not be opened / written
    page = QRectF(0, 0, writer.width(), writer.height())
    with colors.using(colors.LIGHT):
        scene.render(painter, page, rect, Qt.KeepAspectRatio)
    painter.end()
    return True

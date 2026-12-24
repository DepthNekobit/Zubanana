"""Project save/load and PNG/PDF/SVG export.

Exports use the light colors in either theme: they end up on paper and in
documents.
"""

from __future__ import annotations

import json

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgGenerator

from . import colors

EXPORT_MARGIN = 24


def save_project(scene, path: str):
    scene.finish_active_edit()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(scene.to_dict(), fh, ensure_ascii=False, indent=2)
    scene.set_clean()


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Zubanana のファイルではありません")
    return data


def project_kind(path: str) -> str:
    """Which type of document a file holds. Flowcharts do not say so."""
    return _read(path).get("kind", "flowchart")


def load_project(scene, path: str):
    """Load a file. If that fails, the scene stays as it was."""
    data = _read(path)
    before, dirty = scene.to_dict(), scene.is_dirty()
    try:
        scene.load_dict(data)
    except Exception:
        scene.load_dict(before)
        if dirty:
            scene.mark_changed()
        raise


def _content_rect(scene) -> QRectF:
    rect = scene.content_rect()
    if rect.isEmpty():
        return QRectF()
    return rect.adjusted(-EXPORT_MARGIN, -EXPORT_MARGIN, EXPORT_MARGIN, EXPORT_MARGIN)


def _resolution() -> int:
    """Dots per inch for PDF and SVG files.

    Font sizes are in points, and the shapes were laid out for the screen: any
    other resolution makes the text larger or smaller than its shapes.
    """
    return round(QGuiApplication.primaryScreen().logicalDotsPerInch())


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
    generator.setResolution(_resolution())
    generator.setSize(QSize(int(rect.width()), int(rect.height())))
    generator.setViewBox(QRectF(0, 0, rect.width(), rect.height()))
    generator.setTitle(f"Zubanana {scene.kind}")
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
    writer.setResolution(_resolution())
    writer.setTitle(f"Zubanana {scene.kind}")
    painter = QPainter(writer)
    if not painter.isActive():
        return False  # device could not be opened / written
    page = QRectF(0, 0, writer.width(), writer.height())
    with colors.using(colors.LIGHT):
        scene.render(painter, page, rect, Qt.KeepAspectRatio)
    painter.end()
    return True

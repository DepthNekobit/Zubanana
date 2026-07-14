"""The canvas view: pan, zoom and keyboard shortcuts."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QGraphicsView

ZOOM_STEP = 1.15
MIN_SCALE = 0.2
MAX_SCALE = 4.0


class FlowView(QGraphicsView):
    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setRenderHint(QPainter.TextAntialiasing, True)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setMouseTracking(True)
        self._panning = False
        self._pan_last = QPoint()
        self._scale = 1.0

    # -- zoom ---------------------------------------------------------------
    def wheelEvent(self, event):
        factor = ZOOM_STEP if event.angleDelta().y() > 0 else 1 / ZOOM_STEP
        new_scale = self._scale * factor
        if new_scale < MIN_SCALE or new_scale > MAX_SCALE:
            return
        self._scale = new_scale
        self.scale(factor, factor)

    def zoom_in(self):
        self._apply_zoom(ZOOM_STEP)

    def zoom_out(self):
        self._apply_zoom(1 / ZOOM_STEP)

    def _apply_zoom(self, factor):
        new_scale = self._scale * factor
        if new_scale < MIN_SCALE or new_scale > MAX_SCALE:
            return
        self._scale = new_scale
        self.scale(factor, factor)

    def reset_zoom(self):
        self.resetTransform()
        self._scale = 1.0

    # -- pan ----------------------------------------------------------------
    def mousePressEvent(self, event):
        scene = self.scene()
        clicked = self.itemAt(event.position().toPoint())
        # Commit an in-progress inline edit unless the click lands in its editor.
        editing = getattr(scene, "_editing_node", None) if scene else None
        if editing is not None and clicked is not editing._editor:
            editing.commit_edit()
        empty = clicked is None
        if event.button() == Qt.MiddleButton or (event.button() == Qt.LeftButton and empty):
            self._panning = True
            self._pan_last = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            if empty and event.button() == Qt.LeftButton:
                self.scene().clearSelection()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            pos = event.position().toPoint()
            delta = pos - self._pan_last
            self._pan_last = pos
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x()
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y()
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._panning:
            self._panning = False
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- keys ---------------------------------------------------------------
    def keyPressEvent(self, event):
        # While a label is being edited, let the text editor handle keys
        # (Delete/Backspace/Escape must edit text, not delete nodes).
        if getattr(self.scene(), "_editing_node", None) is not None:
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.scene().delete_selected()
            event.accept()
            return
        if event.key() == Qt.Key_Escape:
            self.scene().clearSelection()
            event.accept()
            return
        super().keyPressEvent(event)

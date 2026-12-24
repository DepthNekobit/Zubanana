"""The canvas view: pan, zoom, grid backdrop, dropped shapes and keyboard shortcuts."""

from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsView

from . import colors
from .constants import GRID_SIZE, NODE_TYPES

# What the palette puts on a drag: the name of a node type.
NODE_MIME = "application/x-bananode-node-type"

ZOOM_STEP = 1.15
MIN_SCALE = 0.2
MAX_SCALE = 4.0


class CanvasView(QGraphicsView):
    zoomChanged = Signal(float)

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setRenderHint(QPainter.TextAntialiasing, True)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setMouseTracking(True)
        self.setCacheMode(QGraphicsView.CacheBackground)
        self._panning = False
        self._pan_last = QPoint()
        self._scale = 1.0
        self._hint_visible = not scene.nodes()
        scene.changed.connect(self._sync_empty_hint)

    def show_scene(self, scene):
        """Switch to another document."""
        self.scene().changed.disconnect(self._sync_empty_hint)
        self.setScene(scene)
        self._hint_visible = not scene.nodes()
        scene.changed.connect(self._sync_empty_hint)
        self.refresh_colors()

    # -- canvas decor -------------------------------------------------------
    def drawBackground(self, painter: QPainter, rect: QRectF):
        super().drawBackground(painter, rect)
        # Dot grid that matches the snapping step; thins out when zoomed out.
        step = GRID_SIZE
        scale = self.transform().m11()
        if scale <= 0:
            return
        while step * scale < 13:
            step *= 2
        pen = QPen(QColor(colors.current().grid))
        pen.setCosmetic(True)
        pen.setWidth(2)
        painter.setPen(pen)
        x0 = math.floor(rect.left() / step) * step
        y0 = math.floor(rect.top() / step) * step
        points = []
        y = y0
        while y <= rect.bottom():
            x = x0
            while x <= rect.right():
                points.append(QPointF(x, y))
                x += step
            y += step
        if points:
            painter.drawPoints(QPolygonF(points))

    def _sync_empty_hint(self, _region=None):
        """Repaint fully when the empty-canvas hint appears or disappears.

        The view only repaints the area of changed items, which would leave
        the hint text behind after the first node is added.
        """
        visible = not self.scene().nodes()
        if visible != self._hint_visible:
            self._hint_visible = visible
            self.viewport().update()

    def drawForeground(self, painter: QPainter, rect: QRectF):
        super().drawForeground(painter, rect)
        scene = self.scene()
        if scene is None or scene.nodes():
            return
        # Empty canvas: show a gentle getting-started hint.
        painter.save()
        painter.resetTransform()
        vp = self.viewport().rect()
        cx, cy = vp.width() / 2, vp.height() / 2
        title_font = QFont()
        title_font.setPointSize(14)
        painter.setFont(title_font)
        painter.setPen(QColor(colors.current().hint_title))
        painter.drawText(
            QRectF(0, cy - 44, vp.width(), 30), Qt.AlignCenter,
            "左の図形をここへドラッグ、またはダブルクリックでノードを作成",
        )
        sub_font = QFont()
        sub_font.setPointSize(10)
        painter.setFont(sub_font)
        painter.setPen(QColor(colors.current().hint_text))
        painter.drawText(
            QRectF(0, cy - 6, vp.width(), 24), Qt.AlignCenter,
            "端の ○ をドラッグして接続 ／ ホイールでズーム ／ ダブルクリックでは選択中の図形を追加",
        )
        painter.restore()

    def refresh_colors(self):
        """Repaint everything after the theme changed."""
        self.resetCachedContent()  # the backdrop is cached
        self.viewport().update()

    # -- shapes dropped from the palette --------------------------------------
    def _dragged_type(self, event) -> str | None:
        data = event.mimeData()
        if not self.scene().accepts_shapes or not data.hasFormat(NODE_MIME):
            return None
        node_type = bytes(data.data(NODE_MIME).data()).decode("utf-8", "replace")
        return node_type if node_type in NODE_TYPES else None

    def dragEnterEvent(self, event):
        if self._dragged_type(event):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._dragged_type(event):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        node_type = self._dragged_type(event)
        if node_type is None:
            super().dropEvent(event)
            return
        scene = self.scene()
        scene.finish_active_edit()
        pos = self.mapToScene(event.position().toPoint())
        node = scene.add_node(node_type, pos, center=True)
        scene.commit_history()
        # Selected and focused: the label can be typed right away.
        scene.clearSelection()
        node.setSelected(True)
        self.setFocus()
        event.acceptProposedAction()

    # -- zoom ---------------------------------------------------------------
    def wheelEvent(self, event):
        factor = ZOOM_STEP if event.angleDelta().y() > 0 else 1 / ZOOM_STEP
        self._apply_zoom(factor)

    def zoom_in(self):
        self._apply_zoom(ZOOM_STEP)

    def zoom_out(self):
        self._apply_zoom(1 / ZOOM_STEP)

    def _apply_zoom(self, factor):
        # Clamp instead of rejecting so zooming never gets "stuck".
        new_scale = max(MIN_SCALE, min(MAX_SCALE, self._scale * factor))
        factor = new_scale / self._scale
        if abs(factor - 1.0) < 1e-9:
            return
        self._scale = new_scale
        self.scale(factor, factor)
        self.zoomChanged.emit(self._scale)

    def reset_zoom(self):
        self.resetTransform()
        self._scale = 1.0
        self.zoomChanged.emit(self._scale)

    def fit_all(self):
        """Fit the whole diagram in the viewport (全体を表示)."""
        scene = self.scene()
        if scene is None:
            return
        rect = scene.content_rect()
        if rect.isNull():
            return
        self.fitInView(rect.adjusted(-60, -60, 60, 60), Qt.KeepAspectRatio)
        m = self.transform().m11()
        target = max(MIN_SCALE, min(1.0, m))
        if abs(target - m) > 1e-9:
            self.scale(target / m, target / m)
        self._scale = self.transform().m11()
        self.zoomChanged.emit(self._scale)

    # -- pan ----------------------------------------------------------------
    def mousePressEvent(self, event):
        scene = self.scene()
        clicked = self.itemAt(event.position().toPoint())
        # Commit an in-progress inline edit unless the click lands in its editor.
        editing = scene._editing_node
        if editing is not None and clicked is not editing._editor:
            editing.commit_edit()
        empty = scene.is_background(clicked)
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
        # Coalesce a node drag into a single undo step (no-op if nothing moved).
        scene = self.scene()
        if scene is not None and event.button() == Qt.LeftButton:
            scene.commit_history()

    # -- keys ---------------------------------------------------------------
    def event(self, event):
        # Qt gives Tab to the text being edited, or else moves the focus with it.
        if (
            event.type() == QEvent.KeyPress
            and event.key() in (Qt.Key_Tab, Qt.Key_Backtab)
            and self.scene().uses_tab_key
        ):
            self.keyPressEvent(event)
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        scene = self.scene()
        # While a label is being edited, let the text editor handle keys
        # (Delete/Backspace/Ctrl+Z/etc. must edit text, not the scene).
        if scene._editing_node is not None:
            if scene._editing_node.editor_key(event):
                event.accept()
            else:
                super().keyPressEvent(event)
            return
        if scene.handle_key(event):
            event.accept()
            return
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.ControlModifier)
        if ctrl and key == Qt.Key_Z and (mods & Qt.ShiftModifier):
            scene.history.redo()
            event.accept()
            return
        if ctrl and key in (Qt.Key_Z, Qt.Key_Y):
            (scene.history.redo if key == Qt.Key_Y else scene.history.undo)()
            event.accept()
            return
        if ctrl and key == Qt.Key_C:
            scene.copy_selected()
            event.accept()
            return
        if ctrl and key == Qt.Key_V:
            scene.paste_clipboard()
            event.accept()
            return
        if ctrl and key == Qt.Key_D:
            scene.duplicate_selected()
            event.accept()
            return
        if key in (Qt.Key_Delete, Qt.Key_Backspace):
            scene.delete_selected()
            event.accept()
            return
        if key == Qt.Key_Escape:
            scene.clearSelection()
            event.accept()
            return
        # F2 or Enter edits the label of the single selected node.
        if key in (Qt.Key_F2, Qt.Key_Return, Qt.Key_Enter):
            node = scene.single_selected_node()
            if node is not None:
                node.edit_label()
                event.accept()
                return
        # Start typing on a selected node to replace its label immediately.
        text = event.text()
        if text and text.isprintable() and not mods & (
            Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier
        ):
            node = scene.single_selected_node()
            if node is not None:
                node.edit_label(initial=text)
                event.accept()
                return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.scene().sync_input_focus()

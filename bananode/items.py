"""Graphics items: nodes, connection handles and edges."""

from __future__ import annotations

import math
import uuid

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPolygonF,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsTextItem,
    QInputDialog,
    QMenu,
)

from .constants import (
    ARROW_SIZE,
    DEFAULT_EDGE_STYLE,
    EDGE_COLOR,
    EDGE_STYLES,
    EDGE_STYLE_ORDER,
    GRID_SIZE,
    NODE_TYPES,
    NODE_TYPE_ORDER,
    PORT_RADIUS,
    SELECTION_COLOR,
    TEXT_COLOR,
)


def _snap(value: float) -> float:
    return round(value / GRID_SIZE) * GRID_SIZE


class PortHandle(QGraphicsEllipseItem):
    """A small circle on a node edge; dragging from it starts a connection."""

    def __init__(self, node: "NodeItem"):
        super().__init__(-PORT_RADIUS, -PORT_RADIUS, 2 * PORT_RADIUS, 2 * PORT_RADIUS, node)
        self.node = node
        self.setBrush(QBrush(QColor("#FFFFFF")))
        self.setPen(QPen(QColor(SELECTION_COLOR), 1.5))
        self.setZValue(20)
        self.setVisible(False)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setCursor(Qt.CrossCursor)

    def mousePressEvent(self, event):
        self.scene().begin_connection(self.node, event.scenePos())
        event.accept()

    def mouseMoveEvent(self, event):
        self.scene().update_connection(event.scenePos())
        event.accept()

    def mouseReleaseEvent(self, event):
        self.scene().finish_connection(event.scenePos())
        event.accept()


class _LabelEditor(QGraphicsTextItem):
    """On-canvas text editor shown while a node's label is being edited."""

    def __init__(self, node: "NodeItem"):
        super().__init__(node)
        self.node = node
        self.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.setDefaultTextColor(QColor(TEXT_COLOR))
        font = QFont()
        font.setPointSize(10)
        self.setFont(font)
        self.setZValue(30)
        option = QTextOption(Qt.AlignCenter)
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.document().setDefaultTextOption(option)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not (
            event.modifiers() & Qt.ShiftModifier
        ):
            self.node.commit_edit()
            event.accept()
            return
        if event.key() == Qt.Key_Escape:
            self.node.cancel_edit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.node.commit_edit()


class NodeItem(QGraphicsItem):
    """A flowchart node. Shape depends on ``node_type``."""

    def __init__(self, node_type: str, node_id: str | None = None):
        super().__init__()
        if node_type not in NODE_TYPES:
            node_type = "process"
        self.node_type = node_type
        self.id = node_id or uuid.uuid4().hex[:8]
        meta = NODE_TYPES[node_type]
        self.width = float(meta["w"])
        self.height = float(meta["h"])
        self.text = meta["placeholder"]
        self.edges: list["EdgeItem"] = []
        self._editor: _LabelEditor | None = None
        self._editing = False

        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(1)

        # Connection handles at the four edge midpoints, inset so they stay
        # fully inside the node shape (keeps hover state stable).
        self._ports: list[PortHandle] = []
        for _ in range(4):
            self._ports.append(PortHandle(self))
        self._layout_ports()

    # -- geometry -----------------------------------------------------------
    def _layout_ports(self):
        w, h, r = self.width, self.height, PORT_RADIUS
        positions = [
            (w / 2, r),          # top
            (w - r, h / 2),      # right
            (w / 2, h - r),      # bottom
            (r, h / 2),          # left
        ]
        for port, (x, y) in zip(self._ports, positions):
            port.setPos(x, y)

    def set_size(self, w: float, h: float):
        self.prepareGeometryChange()
        self.width = float(w)
        self.height = float(h)
        self._layout_ports()
        for edge in self.edges:
            edge.adjust()
        self.update()

    def boundingRect(self) -> QRectF:
        pad = PORT_RADIUS + 2
        return QRectF(-pad, -pad, self.width + 2 * pad, self.height + 2 * pad)

    def _io_points(self) -> list[tuple[float, float]]:
        w, h = self.width, self.height
        skew = w * 0.18
        return [(skew, 0), (w, 0), (w - skew, h), (0, h)]

    def _shape_path(self) -> QPainterPath:
        w, h = self.width, self.height
        path = QPainterPath()
        if self.node_type == "terminal":
            path.addRoundedRect(0, 0, w, h, h / 2, h / 2)
        elif self.node_type == "decision":
            path.addPolygon(
                QPolygonF(
                    [
                        QPointF(w / 2, 0),
                        QPointF(w, h / 2),
                        QPointF(w / 2, h),
                        QPointF(0, h / 2),
                    ]
                )
            )
            path.closeSubpath()
        elif self.node_type == "io":
            path.addPolygon(QPolygonF([QPointF(x, y) for x, y in self._io_points()]))
            path.closeSubpath()
        else:  # process
            path.addRect(0, 0, w, h)
        return path

    def shape(self) -> QPainterPath:
        return self._shape_path()

    def paint(self, painter: QPainter, option, widget=None):
        meta = NODE_TYPES[self.node_type]
        painter.setRenderHint(QPainter.Antialiasing, True)
        path = self._shape_path()

        painter.setBrush(QBrush(QColor(meta["fill"])))
        if self.isSelected():
            painter.setPen(QPen(QColor(SELECTION_COLOR), 2.5))
        else:
            painter.setPen(QPen(QColor(meta["stroke"]), 2.0))
        painter.drawPath(path)

        if not self._editing:
            painter.setPen(QPen(QColor(TEXT_COLOR)))
            font = QFont()
            font.setPointSize(10)
            painter.setFont(font)
            text_rect = QRectF(6, 6, self.width - 12, self.height - 12)
            painter.drawText(
                text_rect,
                int(Qt.AlignCenter | Qt.TextWordWrap),
                self.text,
            )

    # -- interaction --------------------------------------------------------
    def hoverEnterEvent(self, event):
        self.set_ports_visible(True)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        scene = self.scene()
        if scene is None or not scene.is_connecting():
            self.set_ports_visible(False)
        super().hoverLeaveEvent(event)

    def set_ports_visible(self, visible: bool):
        for port in self._ports:
            port.setVisible(visible)

    def mouseDoubleClickEvent(self, event):
        self.edit_label()
        event.accept()

    def contextMenuEvent(self, event):
        menu = QMenu()
        type_menu = menu.addMenu("種類を変更")
        for t in NODE_TYPE_ORDER:
            act = type_menu.addAction(NODE_TYPES[t]["label"])
            act.setCheckable(True)
            act.setChecked(t == self.node_type)
            act.setData(t)
        edit_act = menu.addAction("ラベルを編集…")
        menu.addSeparator()
        delete_act = menu.addAction("削除")

        chosen = menu.exec(event.screenPos())
        if chosen is None:
            return
        if chosen is edit_act:
            self.edit_label()
        elif chosen is delete_act:
            scene = self.scene()
            if scene:
                scene.remove_node(self)
                scene.commit_history()
        elif chosen.data():
            self.change_type(chosen.data())

    def edit_label(self):
        """Start on-canvas (inline) editing of this node's label."""
        if self._editing:
            return
        self._editing = True
        self._editor = _LabelEditor(self)
        self._editor.setPlainText(self.text)
        self._editor.setTextWidth(self.width - 8)
        self._position_editor()
        if self.scene():
            self.scene()._editing_node = self
        self.update()
        cursor = self._editor.textCursor()
        cursor.select(QTextCursor.Document)
        self._editor.setTextCursor(cursor)
        self._editor.setFocus()

    def _position_editor(self):
        if self._editor is None:
            return
        rect = self._editor.boundingRect()
        self._editor.setPos(
            (self.width - rect.width()) / 2,
            (self.height - rect.height()) / 2,
        )

    def commit_edit(self):
        if not self._editing or self._editor is None:
            return
        text = self._editor.toPlainText().strip()
        self._teardown_editor()
        self.text = text
        self.update()
        if self.scene():
            self.scene().mark_changed()
            self.scene().commit_history()

    def cancel_edit(self):
        if not self._editing:
            return
        self._teardown_editor()
        self.update()

    def _teardown_editor(self):
        editor = self._editor
        self._editor = None
        self._editing = False
        if self.scene() and getattr(self.scene(), "_editing_node", None) is self:
            self.scene()._editing_node = None
        if editor is not None:
            editor.clearFocus()
            if editor.scene() is not None:
                editor.scene().removeItem(editor)
            editor.setParentItem(None)

    def change_type(self, node_type: str):
        if node_type not in NODE_TYPES or node_type == self.node_type:
            return
        self.node_type = node_type
        meta = NODE_TYPES[node_type]
        self.set_size(meta["w"], meta["h"])
        if self.scene():
            self.scene().mark_changed()
            self.scene().commit_history()

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange:
            # Snap the top-left position to the grid.
            return QPointF(_snap(value.x()), _snap(value.y()))
        if change == QGraphicsItem.ItemPositionHasChanged:
            for edge in self.edges:
                edge.adjust()
            if self.scene():
                self.scene().mark_changed()
        return super().itemChange(change, value)

    # -- helpers ------------------------------------------------------------
    def center_scene(self) -> QPointF:
        return self.mapToScene(QPointF(self.width / 2, self.height / 2))

    def side_anchor(self, side: str) -> QPointF:
        """Center point of one edge of the node (scene coords)."""
        c = self.center_scene()
        hw, hh = self.width / 2, self.height / 2
        if side == "top":
            return QPointF(c.x(), c.y() - hh)
        if side == "bottom":
            return QPointF(c.x(), c.y() + hh)
        if side == "left":
            return QPointF(c.x() - hw, c.y())
        return QPointF(c.x() + hw, c.y())  # right

    def _rect_ray_t(self, dx: float, dy: float) -> float:
        hw, hh = self.width / 2, self.height / 2
        tx = hw / abs(dx) if dx else math.inf
        ty = hh / abs(dy) if dy else math.inf
        return min(tx, ty)

    def _polygon_ray_t(self, points: list[tuple[float, float]], dx: float, dy: float) -> float:
        """Smallest t>0 where ray (center + t*(dx,dy)) crosses the polygon outline."""
        cx, cy = self.width / 2, self.height / 2
        best_t: float | None = None
        n = len(points)
        for i in range(n):
            ax, ay = points[i]
            bx, by = points[(i + 1) % n]
            ex, ey = bx - ax, by - ay
            det = ex * dy - dx * ey
            if abs(det) < 1e-9:
                continue  # ray parallel to this edge
            fx, fy = ax - cx, ay - cy
            t = (ex * fy - fx * ey) / det
            s = (dx * fy - dy * fx) / det
            if t > 0 and -1e-9 <= s <= 1 + 1e-9:
                if best_t is None or t < best_t:
                    best_t = t
        return best_t if best_t is not None else self._rect_ray_t(dx, dy)

    def boundary_point(self, toward_scene: QPointF) -> QPointF:
        """Point on the node outline along the ray to ``toward_scene``."""
        center = self.center_scene()
        dx = toward_scene.x() - center.x()
        dy = toward_scene.y() - center.y()
        if dx == 0 and dy == 0:
            return center
        if self.node_type == "decision":
            hw, hh = self.width / 2, self.height / 2
            t = 1.0 / (abs(dx) / hw + abs(dy) / hh)
        elif self.node_type == "io":
            t = self._polygon_ray_t(self._io_points(), dx, dy)
        else:
            t = self._rect_ray_t(dx, dy)
        return QPointF(center.x() + dx * t, center.y() + dy * t)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.node_type,
            "x": self.pos().x(),
            "y": self.pos().y(),
            "w": self.width,
            "h": self.height,
            "text": self.text,
        }


class EdgeItem(QGraphicsItem):
    """A directed arrow from ``source`` to ``dest`` node.

    ``style`` is one of "orthogonal" (カクカク / right-angle), "straight" or
    "curved".
    """

    def __init__(
        self,
        source: NodeItem,
        dest: NodeItem,
        label: str = "",
        style: str = DEFAULT_EDGE_STYLE,
    ):
        super().__init__()
        self.source = source
        self.dest = dest
        self.label = label
        self.style = style if style in EDGE_STYLES else DEFAULT_EDGE_STYLE
        self.setZValue(-1)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        source.edges.append(self)
        dest.edges.append(self)
        self._path = QPainterPath()
        self._tip = QPointF()
        self._tip_angle = 0.0
        self._mid = QPointF()
        self.adjust()

    def detach(self):
        for node in (self.source, self.dest):
            if self in node.edges:
                node.edges.remove(self)

    def _anchors(self):
        """(start, end, interior_points) for the current style."""
        cs = self.source.center_scene()
        cd = self.dest.center_scene()
        if self.style == "orthogonal":
            ddx, ddy = cd.x() - cs.x(), cd.y() - cs.y()
            align_tol = 10.0  # treat near-aligned nodes as a straight connector
            if abs(ddy) >= abs(ddx):
                if ddy >= 0:
                    p1 = self.source.side_anchor("bottom")
                    p2 = self.dest.side_anchor("top")
                else:
                    p1 = self.source.side_anchor("top")
                    p2 = self.dest.side_anchor("bottom")
                if abs(p1.x() - p2.x()) <= align_tol:
                    interior = []
                else:
                    mid_y = (p1.y() + p2.y()) / 2
                    interior = [QPointF(p1.x(), mid_y), QPointF(p2.x(), mid_y)]
            else:
                if ddx >= 0:
                    p1 = self.source.side_anchor("right")
                    p2 = self.dest.side_anchor("left")
                else:
                    p1 = self.source.side_anchor("left")
                    p2 = self.dest.side_anchor("right")
                if abs(p1.y() - p2.y()) <= align_tol:
                    interior = []
                else:
                    mid_x = (p1.x() + p2.x()) / 2
                    interior = [QPointF(mid_x, p1.y()), QPointF(mid_x, p2.y())]
            return p1, p2, interior
        # straight / curved anchor on the outline along the center line
        return self.source.boundary_point(cd), self.dest.boundary_point(cs), []

    def adjust(self):
        self.prepareGeometryChange()
        p1, p2, interior = self._anchors()
        path = QPainterPath(p1)
        if self.style == "curved":
            ddx, ddy = p2.x() - p1.x(), p2.y() - p1.y()
            if abs(ddy) >= abs(ddx):
                mid_y = (p1.y() + p2.y()) / 2
                c1, c2 = QPointF(p1.x(), mid_y), QPointF(p2.x(), mid_y)
            else:
                mid_x = (p1.x() + p2.x()) / 2
                c1, c2 = QPointF(mid_x, p1.y()), QPointF(mid_x, p2.y())
            path.cubicTo(c1, c2, p2)
            prev = c2
        else:
            for pt in interior:
                path.lineTo(pt)
            path.lineTo(p2)
            prev = interior[-1] if interior else p1
        self._path = path
        self._tip = p2
        self._tip_angle = math.atan2(-(p2.y() - prev.y()), p2.x() - prev.x())
        self._mid = path.pointAtPercent(0.5) if path.length() > 0 else p1

    def boundingRect(self) -> QRectF:
        extra = ARROW_SIZE + 4
        return self._path.boundingRect().adjusted(-extra, -extra, extra, extra)

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        return stroker.createStroke(self._path)

    def paint(self, painter: QPainter, option, widget=None):
        if self._path.length() == 0:
            return
        painter.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(SELECTION_COLOR) if self.isSelected() else QColor(EDGE_COLOR)
        painter.setPen(QPen(color, 2.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self._path)

        # Arrowhead at the destination end.
        angle, tip = self._tip_angle, self._tip
        a1 = tip - QPointF(
            math.cos(angle - math.pi / 7) * ARROW_SIZE,
            -math.sin(angle - math.pi / 7) * ARROW_SIZE,
        )
        a2 = tip - QPointF(
            math.cos(angle + math.pi / 7) * ARROW_SIZE,
            -math.sin(angle + math.pi / 7) * ARROW_SIZE,
        )
        painter.setBrush(QBrush(color))
        painter.drawPolygon(QPolygonF([tip, a1, a2]))

        if self.label:
            painter.setPen(QPen(QColor(TEXT_COLOR)))
            font = QFont()
            font.setPointSize(9)
            painter.setFont(font)
            painter.drawText(self._mid + QPointF(6, -4), self.label)

    def set_style(self, style: str):
        if style not in EDGE_STYLES or style == self.style:
            return
        self.style = style
        self.adjust()
        self.update()
        if self.scene():
            self.scene().mark_changed()
            self.scene().commit_history()

    def mouseDoubleClickEvent(self, event):
        self.edit_label()
        event.accept()

    def contextMenuEvent(self, event):
        menu = QMenu()
        style_menu = menu.addMenu("線のスタイル")
        for s in EDGE_STYLE_ORDER:
            act = style_menu.addAction(EDGE_STYLES[s])
            act.setCheckable(True)
            act.setChecked(s == self.style)
            act.setData(s)
        edit_act = menu.addAction("ラベルを編集…")
        menu.addSeparator()
        delete_act = menu.addAction("削除")

        chosen = menu.exec(event.screenPos())
        if chosen is None:
            return
        if chosen is edit_act:
            self.edit_label()
        elif chosen is delete_act:
            scene = self.scene()
            if scene:
                scene.remove_edge(self)
                scene.commit_history()
        elif chosen.data():
            self.set_style(chosen.data())

    def edit_label(self):
        views = self.scene().views() if self.scene() else []
        parent = views[0] if views else None
        text, ok = QInputDialog.getText(
            parent, "矢印ラベル", "ラベル (例: Yes / No):", text=self.label
        )
        if ok:
            self.label = text
            self.update()
            if self.scene():
                self.scene().mark_changed()
                self.scene().commit_history()

    def to_dict(self) -> dict:
        return {
            "from": self.source.id,
            "to": self.dest.id,
            "label": self.label,
            "style": self.style,
        }

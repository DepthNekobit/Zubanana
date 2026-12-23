"""Graphics items: nodes, edges and the handles to connect and adjust them."""

from __future__ import annotations

import math
import uuid

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QInputMethodEvent,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPolygonF,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsTextItem,
    QInputDialog,
    QMenu,
)

from . import colors
from .constants import (
    ARROW_SIZE,
    DEFAULT_EDGE_STYLE,
    EDGE_STYLES,
    EDGE_STYLE_ORDER,
    GRID_SIZE,
    NODE_TYPES,
    NODE_TYPE_ORDER,
    PORT_RADIUS,
)
from .routing import (
    ALIGNED,
    SIDES,
    Route,
    auto_sides,
    crossings,
    length,
    overlap,
    route,
)

# Menu names of the sides an arrow can be attached to.
SIDE_LABELS = {"top": "上", "right": "右", "bottom": "下", "left": "左"}


def _snap(value: float) -> float:
    return round(value / GRID_SIZE) * GRID_SIZE


def _rounded_polyline(points: list[QPointF], radius: float) -> QPainterPath:
    """A polyline path whose interior corners are rounded (filleted)."""
    path = QPainterPath(points[0])
    for i in range(1, len(points) - 1):
        prev, corner, nxt = points[i - 1], points[i], points[i + 1]
        v1x, v1y = corner.x() - prev.x(), corner.y() - prev.y()
        v2x, v2y = nxt.x() - corner.x(), nxt.y() - corner.y()
        l1 = math.hypot(v1x, v1y)
        l2 = math.hypot(v2x, v2y)
        r = min(radius, l1 / 2, l2 / 2)
        if l1 < 1e-6 or l2 < 1e-6 or r < 0.5:
            path.lineTo(corner)
            continue
        entry = QPointF(corner.x() - v1x / l1 * r, corner.y() - v1y / l1 * r)
        exit_ = QPointF(corner.x() + v2x / l2 * r, corner.y() + v2y / l2 * r)
        path.lineTo(entry)
        path.quadTo(corner, exit_)
    path.lineTo(points[-1])
    return path


class PortHandle(QGraphicsEllipseItem):
    """A small circle on a node edge; dragging from it starts a connection."""

    def __init__(self, node: "NodeItem"):
        super().__init__(-PORT_RADIUS, -PORT_RADIUS, 2 * PORT_RADIUS, 2 * PORT_RADIUS, node)
        self.node = node
        self.setZValue(20)
        self.setVisible(False)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setCursor(Qt.CrossCursor)

    def paint(self, painter: QPainter, option, widget=None):
        c = colors.current()
        painter.setBrush(QColor(c.port_fill))
        painter.setPen(QPen(QColor(c.selection), 1.8))
        painter.drawEllipse(self.rect())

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
        self.setDefaultTextColor(QColor(colors.current().node_text))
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

    def accept_preedit(self):
        """Keep text that is still being composed in an IME.

        It is not part of the document yet, and Windows only delivers it once
        the editor is already closed.
        """
        composing = self.textCursor().block().layout().preeditAreaText()
        if composing:
            event = QInputMethodEvent()
            event.setCommitString(composing)
            self.scene().sendEvent(self, event)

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
        # An IME composition was started on the node itself (see inputMethodEvent).
        self._composing = False
        self._preedit = ""
        self._closing = False
        self._hover = False
        self._drop_highlight = False  # set while a connection drag hovers here

        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        # Focusable + input methods: lets an IME start typing on the node.
        self.setFlag(QGraphicsItem.ItemIsFocusable, True)
        self.setFlag(QGraphicsItem.ItemAcceptsInputMethod, True)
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
        if self.scene():
            self.scene().reroute()
        self.update()

    def boundingRect(self) -> QRectF:
        pad = PORT_RADIUS + 2
        return QRectF(-pad, -pad, self.width + 2 * pad, self.height + 2 * pad)

    def _polygon_points(self) -> list[tuple[float, float]] | None:
        """Corners of the shapes that are plain polygons, None for the others."""
        w, h = self.width, self.height
        kind = self.node_type
        if kind == "decision":
            return [(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)]
        if kind == "io":
            skew = w * 0.18
            return [(skew, 0), (w, 0), (w - skew, h), (0, h)]
        if kind == "preparation":
            skew = w * 0.15
            return [
                (skew, 0),
                (w - skew, 0),
                (w, h / 2),
                (w - skew, h),
                (skew, h),
                (0, h / 2),
            ]
        if kind == "manual":
            return [(0, h * 0.28), (w, 0), (w, h), (0, h)]
        if kind == "manual_op":
            skew = w * 0.13
            return [(0, 0), (w, 0), (w - skew, h), (skew, h)]
        if kind == "offpage":
            return [(0, 0), (w, 0), (w, h * 0.62), (w / 2, h), (0, h * 0.62)]
        cut = min(16.0, h * 0.3)
        if kind == "loop_start":
            return [(cut, 0), (w - cut, 0), (w, cut), (w, h), (0, h), (0, cut)]
        if kind == "loop_end":
            return [(0, 0), (w, 0), (w, h - cut), (w - cut, h), (cut, h), (0, h - cut)]
        return None

    def _cyl_ry(self) -> float:
        return min(self.height * 0.16, self.width * 0.25)

    def _shape_path(self) -> QPainterPath:
        """The node's outline (used for hit-testing and the main stroke)."""
        w, h = self.width, self.height
        path = QPainterPath()
        points = self._polygon_points()
        if points:
            path.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
            path.closeSubpath()
        elif self.node_type == "terminal":
            path.addRoundedRect(0, 0, w, h, h / 2, h / 2)
        elif self.node_type == "connector":
            path.addEllipse(0, 0, w, h)
        elif self.node_type == "database":
            ry = self._cyl_ry()
            path.moveTo(0, ry)
            path.lineTo(0, h - ry)
            # front (bottom) curve of the cylinder
            path.cubicTo(0, h - ry + ry * 1.33, w, h - ry + ry * 1.33, w, h - ry)
            path.lineTo(w, ry)
            # back (top) curve
            path.cubicTo(w, -ry / 3, 0, -ry / 3, 0, ry)
            path.closeSubpath()
        elif self.node_type == "document":
            amp = h * 0.12
            path.moveTo(0, 0)
            path.lineTo(w, 0)
            path.lineTo(w, h - amp)
            # wavy bottom edge
            path.cubicTo(w * 0.75, h - amp * 3.0, w * 0.25, h + amp, 0, h - amp)
            path.closeSubpath()
        elif self.node_type == "display":
            tip, bulge = w * 0.16, w * 0.12
            path.moveTo(0, h / 2)
            path.quadTo(tip * 0.45, h * 0.08, tip, 0)
            path.lineTo(w - bulge, 0)
            path.cubicTo(w + bulge / 3, h * 0.12, w + bulge / 3, h * 0.88, w - bulge, h)
            path.lineTo(tip, h)
            path.quadTo(tip * 0.45, h * 0.92, 0, h / 2)
            path.closeSubpath()
        else:  # process / subprocess / comment
            path.addRect(0, 0, w, h)
        return path

    def _decoration_paths(self) -> list[QPainterPath]:
        """Extra strokes drawn on top of the outline (bars, top ellipse…)."""
        w, h = self.width, self.height
        decos: list[QPainterPath] = []
        if self.node_type == "subprocess":
            inset = min(12.0, w * 0.12)
            for x in (inset, w - inset):
                p = QPainterPath()
                p.moveTo(x, 0)
                p.lineTo(x, h)
                decos.append(p)
        elif self.node_type == "database":
            ry = self._cyl_ry()
            p = QPainterPath()
            p.addEllipse(0, 0, w, 2 * ry)  # top ellipse
            decos.append(p)
        elif self.node_type == "comment":
            p = QPainterPath()  # the open bracket that stands for the outline
            p.moveTo(14, 0)
            p.lineTo(0, 0)
            p.lineTo(0, h)
            p.lineTo(14, h)
            decos.append(p)
        return decos

    def _text_rect(self) -> QRectF:
        """Inner area available for the label (kept clear of decorations)."""
        w, h = self.width, self.height
        if self.node_type == "database":
            ry = self._cyl_ry()
            return QRectF(8, 2 * ry, w - 16, h - 2 * ry - 6)
        if self.node_type == "decision":
            return QRectF(w * 0.18, h * 0.22, w * 0.64, h * 0.56)
        if self.node_type == "subprocess":
            inset = min(12.0, w * 0.12)
            return QRectF(inset + 4, 6, w - 2 * (inset + 4), h - 12)
        if self.node_type == "manual":
            return QRectF(6, h * 0.32, w - 12, h * 0.62)
        if self.node_type == "manual_op":
            return QRectF(w * 0.13, 6, w * 0.74, h - 12)
        if self.node_type == "offpage":
            return QRectF(4, 4, w - 8, h * 0.66)
        if self.node_type == "display":
            return QRectF(w * 0.12, 6, w * 0.78, h - 12)
        return QRectF(6, 6, w - 12, h - 12)

    def shape(self) -> QPainterPath:
        return self._shape_path()

    def paint(self, painter: QPainter, option, widget=None):
        c = colors.current()
        fill, stroke = c.node(self.node_type)
        painter.setRenderHint(QPainter.Antialiasing, True)
        path = self._shape_path()

        # Soft two-layer drop shadow (cheap; no QGraphicsEffect involved).
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.translate(0, 1.4)
        painter.fillPath(path, QColor(*c.shadow, c.shadow_strength))
        painter.translate(0, 1.6)
        painter.fillPath(path, QColor(*c.shadow, c.shadow_strength * 5 // 9))
        painter.restore()

        # Selection / connection-target halo behind the outline.
        highlighted = self.isSelected() or self._drop_highlight
        if highlighted:
            glow = QColor(c.selection)
            glow.setAlpha(46)
            glow_pen = QPen(glow, 9)
            glow_pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(glow_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)

        painter.setBrush(QBrush(QColor(fill)))
        if highlighted:
            painter.setPen(QPen(QColor(c.selection), 2.2))
        elif self._hover:
            hover = QColor(stroke)
            painter.setPen(QPen(hover.lighter(115) if c.dark else hover.darker(115), 2.4))
        else:
            painter.setPen(QPen(QColor(stroke), 2.0))
        if self.node_type == "comment" and not highlighted:
            painter.setPen(Qt.NoPen)
        painter.drawPath(path)

        # Shape-specific decorations (subprocess bars, cylinder top, …).
        decorations = self._decoration_paths()
        if decorations:
            deco_color = c.selection if highlighted else stroke
            painter.setPen(QPen(QColor(deco_color), 1.6))
            painter.setBrush(Qt.NoBrush)
            for deco in decorations:
                painter.drawPath(deco)

        if not self._editing:
            painter.setPen(QPen(QColor(c.node_text)))
            font = QFont()
            font.setPointSize(10)
            painter.setFont(font)
            painter.drawText(
                self._text_rect(),
                int(Qt.AlignCenter | Qt.TextWordWrap),
                self.text,
            )

    # -- interaction --------------------------------------------------------
    def hoverEnterEvent(self, event):
        self._hover = True
        self.set_ports_visible(True)
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hover = False
        scene = self.scene()
        if scene is None or not scene.is_connecting():
            self.set_ports_visible(False)
        self.update()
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

    def edit_label(self, initial: str | None = None):
        """Start on-canvas (inline) editing of this node's label.

        If ``initial`` is given, editing starts with that text and the cursor
        placed at the end (used when the user just starts typing on a node).
        Otherwise the current label is shown fully selected.
        """
        if self._editing:
            return
        self._editing = True
        self._editor = _LabelEditor(self)
        self._editor.setPlainText(initial if initial is not None else self.text)
        self._editor.setTextWidth(self.width - 8)
        self._position_editor()
        if self.scene():
            self.scene()._editing_node = self
        self.update()
        cursor = self._editor.textCursor()
        if initial is not None:
            cursor.movePosition(QTextCursor.End)
        else:
            cursor.select(QTextCursor.Document)
        self._editor.setTextCursor(cursor)
        if not self._composing:
            self._editor.setFocus()

    def inputMethodEvent(self, event):
        """An IME is composing on the selected node: type into its label.

        The editor opens at once but only takes the focus when the composition
        is over. Moving focus earlier makes Qt commit the half-typed text,
        which would then show up twice.
        """
        if self._closing:
            return  # leftover of a composition that was already accepted
        if not self._composing:
            if not (event.preeditString() or event.commitString()) or (
                self.scene().single_selected_node() is not self
            ):
                event.ignore()
                return
            self._composing = True
            self.edit_label(initial="")
        self._preedit = event.preeditString()
        self.scene().sendEvent(self._editor, event)
        if not self._preedit:
            QTimer.singleShot(0, self._finish_composing)

    def _finish_composing(self):
        if self._composing and not self._preedit:
            self._composing = False
            self._editor.setFocus()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if self._composing:  # e.g. switched to another window mid-composition
            self.commit_edit()

    def inputMethodQuery(self, query):
        if self._composing:
            value = self._editor.inputMethodQuery(query)
            if query == Qt.ImCursorRectangle:
                value = self._editor.mapRectToParent(value)
            return value
        if query == Qt.ImCursorRectangle:
            # Where the IME opens its candidate window before the editor exists.
            center = self._text_rect().center()
            return QRectF(center.x(), center.y() - 8, 1, 16)
        return super().inputMethodQuery(query)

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
        self._editor.accept_preedit()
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
        composing = self._composing
        self._editor = None
        self._editing = False
        self._composing = False
        if self.scene() and getattr(self.scene(), "_editing_node", None) is self:
            self.scene()._editing_node = None
        if editor is not None:
            editor.clearFocus()
            if editor.scene() is not None:
                editor.scene().removeItem(editor)
            editor.setParentItem(None)
        if composing:  # end the composition in the IME as well
            self._closing = True
            self.clearFocus()
            self._closing = False
        if self.scene():
            self.scene().sync_input_focus()

    def change_type(self, node_type: str):
        if node_type not in NODE_TYPES or node_type == self.node_type:
            return
        self.node_type = node_type
        meta = NODE_TYPES[node_type]
        self.set_size(meta["w"], meta["h"])
        if self.scene():
            self.scene().refresh_routing()  # arrows of a branch are routed differently
            self.scene().mark_changed()
            self.scene().commit_history()

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange:
            # Snap the top-left position to the grid.
            return QPointF(_snap(value.x()), _snap(value.y()))
        if change == QGraphicsItem.ItemPositionHasChanged:
            for edge in self.edges:
                if not edge.avoids_nodes():  # those are rerouted together below
                    edge.adjust()
            if self.scene():
                self.scene().reroute()
                self.scene().mark_changed()
        return super().itemChange(change, value)

    # -- helpers ------------------------------------------------------------
    def box(self) -> tuple[float, float, float, float]:
        """(left, top, right, bottom) in scene coordinates."""
        x, y = self.pos().x(), self.pos().y()
        return x, y, x + self.width, y + self.height

    def center_scene(self) -> QPointF:
        return self.mapToScene(QPointF(self.width / 2, self.height / 2))

    def side_anchor(self, side: str) -> QPointF:
        """Where an arrow meets the outline in the middle of a side (scene coords)."""
        c = self.center_scene()
        if side == "bottom" and self.node_type == "document":
            return QPointF(c.x(), c.y() + self.height * 0.38)  # on the wavy edge
        dx, dy = SIDES[side]
        return self.boundary_point(QPointF(c.x() + dx, c.y() + dy))

    def nearest_side(self, scene_pos: QPointF) -> str:
        """The side a point belongs to, relative to the node's proportions."""
        c = self.center_scene()
        nx = (scene_pos.x() - c.x()) / self.width
        ny = (scene_pos.y() - c.y()) / self.height
        if abs(nx) > abs(ny):
            return "right" if nx > 0 else "left"
        return "bottom" if ny > 0 else "top"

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
        points = self._polygon_points()
        if points:
            t = self._polygon_ray_t(points, dx, dy)
        elif self.node_type == "connector":
            hw, hh = self.width / 2, self.height / 2
            t = 1.0 / math.hypot(dx / hw, dy / hh)
        else:  # flat in the middle of each side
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


class EdgeHandle(QGraphicsEllipseItem):
    """Grip on a selected arrow.

    The "source" and "dest" grips move that end to another side of its node,
    the "bend" grip shifts the piece of the line between the corners.
    """

    RADIUS = 5.5

    def __init__(self, edge: "EdgeItem", role: str):
        r = self.RADIUS
        super().__init__(-r, -r, 2 * r, 2 * r, edge)
        self.edge = edge
        self.role = role
        self._dragging = False
        self.setZValue(5)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip(
            "ドラッグして線の位置をずらす"
            if role == "bend"
            else "ドラッグしてつなぐ位置（上下左右）を変える"
        )

    def paint(self, painter: QPainter, option, widget=None):
        c = colors.current()
        painter.setBrush(QColor(c.selection))
        painter.setPen(QPen(QColor(c.port_fill), 1.6))
        if self.role == "bend":
            painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 2.5, 2.5)
        else:
            painter.drawEllipse(self.rect())

    def _node(self) -> NodeItem | None:
        return {"source": self.edge.source, "dest": self.edge.dest}.get(self.role)

    def mousePressEvent(self, event):
        self._dragging = False
        event.accept()

    def mouseMoveEvent(self, event):
        event.accept()
        node = self._node()
        if not self._dragging:
            moved = event.screenPos() - event.buttonDownScreenPos(Qt.LeftButton)
            if moved.manhattanLength() < QApplication.startDragDistance():
                return  # a click must not pin anything
            self._dragging = True
            if node is not None:
                node.set_ports_visible(True)  # the four places it can go to
        if node is None:
            self.edge.drag_bend(event.scenePos())
        elif self.role == "source":
            self.edge.set_sides(node.nearest_side(event.scenePos()), self.edge.to_side)
        else:
            self.edge.set_sides(self.edge.from_side, node.nearest_side(event.scenePos()))

    def mouseReleaseEvent(self, event):
        # The view records the undo step, as it does for moved nodes.
        if self._node() is not None:
            self._node().set_ports_visible(False)
        self._dragging = False
        event.accept()


class EdgeItem(QGraphicsItem):
    """A directed arrow from ``source`` to ``dest`` node.

    ``style`` is one of "orthogonal" (カクカク / right-angle), "straight" or
    "curved". ``from_side`` / ``to_side`` hold the sides chosen by hand (None =
    automatic) and ``bend`` how far the line was shifted by hand.
    """

    def __init__(
        self,
        source: NodeItem,
        dest: NodeItem,
        label: str = "",
        style: str = DEFAULT_EDGE_STYLE,
        from_side: str | None = None,
        to_side: str | None = None,
        bend: float = 0.0,
    ):
        super().__init__()
        self.source = source
        self.dest = dest
        self.label = label
        self.style = style if style in EDGE_STYLES else DEFAULT_EDGE_STYLE
        self.from_side = from_side if from_side in SIDES else None
        self.to_side = to_side if to_side in SIDES else None
        self.bend = float(bend)
        self._sides = ("bottom", "top")  # in use right now, see adjust()
        self._route = Route([])
        self._handles: list[EdgeHandle] = []  # created when first selected
        self.setZValue(-1)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setAcceptHoverEvents(True)
        source.edges.append(self)
        dest.edges.append(self)
        self._path = QPainterPath()
        self._tip = QPointF()
        self._tip_angle = 0.0
        self._mid = QPointF()
        self._hover = False
        self.in_loop = False  # maintained by the scene
        self._label_ext = 0.0
        self._update_label_ext()
        self.adjust()

    @staticmethod
    def _label_font() -> QFont:
        font = QFont()
        font.setPointSize(9)
        return font

    def _update_label_ext(self):
        """Half-width of the label pill; keeps boundingRect large enough."""
        if not self.label:
            self._label_ext = 0.0
            return
        fm = QFontMetricsF(self._label_font())
        self._label_ext = fm.horizontalAdvance(self.label) / 2 + 12

    def hoverEnterEvent(self, event):
        self._hover = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hover = False
        self.update()
        super().hoverLeaveEvent(event)

    def detach(self):
        for node in (self.source, self.dest):
            if self in node.edges:
                node.edges.remove(self)

    def is_comment(self) -> bool:
        """Ties a comment to a step: a dashed line, not part of the flow."""
        return "comment" in (self.source.node_type, self.dest.node_type)

    # -- routing ------------------------------------------------------------
    def loops_back(self) -> bool:
        """Leads back up, so it has to run beside the nodes in between.

        Taking the direct way would put it on top of the arrows leading down,
        or hide it behind other nodes.
        """
        return (
            self.in_loop
            and self.style != "straight"
            and self.scene() is not None
            and self.dest.box()[3] <= self.source.box()[1]
        )

    def _route_via(self, sides, others=(), shift=0.0) -> Route:
        start = self.source.side_anchor(sides[0])
        end = self.dest.side_anchor(sides[1])
        return route(
            self.source.box(),
            self.dest.box(),
            (start.x(), start.y()),
            sides[0],
            (end.x(), end.y()),
            sides[1],
            others,
            shift,
        )

    def avoids_nodes(self) -> bool:
        """Whether the path depends on other nodes, not just its own two."""
        return self.style != "straight" and (
            self.in_loop or self.source.node_type == "decision"
        )

    def _auto_sides(self) -> tuple[str, str]:
        return auto_sides(
            self.source.box(),
            self.dest.box(),
            self.source.node_type == "decision",
            self.is_comment(),
        )

    def _find_route(self, node_boxes=None) -> tuple[tuple[str, str], Route]:
        """The sides to use and the path between them. Sides set by hand win."""
        src, dst = self.source.box(), self.dest.box()
        back = self.loops_back()
        leave, enter = self._auto_sides()
        sides = self.from_side or leave, self.to_side or enter
        direct = self._route_via(sides, shift=self.bend)
        if not back and (self.scene() is None or not self.avoids_nodes()):
            return sides, direct

        if node_boxes is None:
            node_boxes = self.scene().node_boxes()
        # Only nodes level with the arrow can be in its way.
        ends = (src[1] + src[3]) / 2, (dst[1] + dst[3]) / 2
        high, low = min(ends), max(ends)
        others = [
            b for b in node_boxes if b[1] < low and b[3] > high and b != src and b != dst
        ]
        if not back:
            # No way round a node that lies on top of an end, like a fresh copy.
            others = [b for b in others if not overlap(b, src) and not overlap(b, dst)]
            if self.from_side or not crossings(direct.points, others):
                return sides, direct

        # Go round, off the sides where other arrows of a branch come out.
        taken = {
            e._sides[0] if back else e.from_side or e._auto_sides()[0]
            for e in self.source.edges
            if e.source is self.source and e is not self and not e.loops_back()
        }

        def cost(sides):
            points = self._route_via(sides, others).points
            return crossings(points, others), sides[0] in taken, round(length(points), 3)

        # Back up into the same side, on down into the top. Right first, so it
        # wins ties.
        choices = [
            (self.from_side or s, self.to_side or (s if back else enter))
            for s in ("right", "left")
        ]
        sides = min(choices, key=cost)
        return sides, self._route_via(sides, others, self.bend)

    def _straighten(self, p1: QPointF, p2: QPointF) -> QPointF:
        """New start for a line between ends that are almost, but not quite, in line.

        Moves it level with the target so the line is not slightly slanted, and
        back to where the outline of a pointed node is at that place.
        """
        dx, dy = SIDES[self._sides[0]]
        off = abs(p2.x() - p1.x()) if dy else abs(p2.y() - p1.y())
        if off > ALIGNED:
            return p1
        ratio = self.source.height / self.source.width
        inset = off * (ratio if dy else 1 / ratio)
        if dy:
            return QPointF(p2.x(), p1.y() - dy * inset)
        return QPointF(p1.x() - dx * inset, p2.y())

    def adjust(self, node_boxes=None):
        self.prepareGeometryChange()
        self._sides, self._route = self._find_route(node_boxes)
        pts = [QPointF(x, y) for x, y in self._route.points]
        if self.style == "straight":
            pts = [pts[0], pts[-1]]
        elif len(pts) == 2:
            pts[0] = self._straighten(*pts)
        p1, p2 = pts[0], pts[-1]
        prev = pts[-2]
        path = QPainterPath(p1)
        if len(pts) == 2:
            path.lineTo(p2)
        elif self.style == "curved" and not self._route.wraps and not self.bend:
            if len(pts) == 4:
                c1, c2 = pts[1], pts[2]
            else:  # around a single corner
                c1, c2 = p1 + (pts[1] - p1) * 0.6, p2 + (pts[1] - p2) * 0.6
            path.cubicTo(c1, c2, p2)
        else:
            # Rounded elbows keep the orthogonal look but read smoother.
            # Curved arrows that go around something use wide ones: a free
            # curve would cut back in behind the nodes it is meant to avoid.
            path = _rounded_polyline(pts, 40.0 if self.style == "curved" else 9.0)
        self._path = path
        self._tip = p2
        self._tip_angle = math.atan2(-(p2.y() - prev.y()), p2.x() - prev.x())
        if len(pts) == 3 and self.style == "orthogonal":
            # Keep the label off the corner: middle of the longer piece.
            corner = pts[1]
            far = max((p1, p2), key=lambda p: (p - corner).manhattanLength())
            self._mid = (corner + far) / 2
        else:
            self._mid = path.pointAtPercent(0.5) if path.length() > 0 else p1
        self._place_handles()

    # -- adjusting by hand --------------------------------------------------
    def set_sides(self, from_side: str | None, to_side: str | None):
        """Attach the ends to the given sides; None goes back to automatic."""
        if (from_side, to_side) == (self.from_side, self.to_side):
            return
        self.from_side, self.to_side = from_side, to_side
        self.bend = 0.0  # belonged to the previous path
        self._adjusted()

    def drag_bend(self, scene_pos: QPointF):
        """Shift the piece between the corners to ``scene_pos``."""
        if self._route.bend is None:
            return
        at = scene_pos.x() if self._bend_is_upright() else scene_pos.y()
        step = GRID_SIZE / 2
        shift = round(at / step) * step - self._route.base
        # Close to where it would be anyway: let it snap back.
        self.bend = 0.0 if abs(at - self._route.base) < step / 2 else shift
        self._adjusted()

    def is_adjusted(self) -> bool:
        return bool(self.from_side or self.to_side or self.bend)

    def reset_adjustment(self):
        if self.is_adjusted():
            self.from_side = self.to_side = None
            self.bend = 0.0
            self._adjusted()

    def _adjusted(self):
        self.adjust()
        self.update()
        if self.scene():
            self.scene().reroute()  # others keep off the sides in use
            self.scene().mark_changed()

    def _bend_is_upright(self) -> bool:
        a, b = self._route.points[self._route.bend : self._route.bend + 2]
        return abs(a[0] - b[0]) < 1e-6

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSelectedHasChanged:
            selected = self.isSelected()
            # In front of the nodes while selected, so the grips can be used.
            self.setZValue(2 if selected else -1)
            if selected and not self._handles:
                self._handles = [EdgeHandle(self, r) for r in ("source", "dest", "bend")]
            self._place_handles()
        return super().itemChange(change, value)

    def _place_handles(self):
        if not self._handles:
            return
        at_source, at_dest, at_bend = self._handles
        for handle in self._handles:
            handle.setVisible(self.isSelected())
        # Just off the outline: the node's own ○ handles are right inside it.
        # The one at the target leaves the arrowhead visible.
        total = max(self._path.length(), 1.0)
        at_source.setPos(self._path.pointAtPercent(min(11.0 / total, 0.4)))
        at_dest.setPos(self._path.pointAtPercent(max(1 - 19.0 / total, 0.6)))
        if self._route.bend is None or self.style == "straight":
            at_bend.setVisible(False)
            return
        a, b = self._route.points[self._route.bend : self._route.bend + 2]
        a, b = QPointF(*a), QPointF(*b)
        # In the middle of the piece, unless the label is there.
        label = self._label_rect().adjusted(-8, -8, 8, 8) if self.label else QRectF()
        spots = [a + (b - a) * t for t in (0.5, 0.25, 0.75)]
        at_bend.setPos(next((s for s in spots if not label.contains(s)), spots[0]))
        at_bend.setCursor(
            Qt.SizeHorCursor if self._bend_is_upright() else Qt.SizeVerCursor
        )

    def boundingRect(self) -> QRectF:
        extra = ARROW_SIZE + 4 + self._label_ext
        return self._path.boundingRect().adjusted(-extra, -extra, extra, extra)

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        return stroker.createStroke(self._path)

    def paint(self, painter: QPainter, option, widget=None):
        if self._path.length() == 0:
            return
        painter.setRenderHint(QPainter.Antialiasing, True)
        c = colors.current()
        if self.isSelected():
            color = QColor(c.selection)
        elif self._hover:
            color = QColor(c.edge_hover)
        else:
            color = QColor(c.edge)

        # Selection glow under the line itself.
        if self.isSelected():
            glow = QColor(c.selection)
            glow.setAlpha(40)
            glow_pen = QPen(glow, 7)
            glow_pen.setCapStyle(Qt.RoundCap)
            painter.setPen(glow_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(self._path)

        pen = QPen(color, 2.4 if (self.isSelected() or self._hover) else 2.0)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        if self.is_comment():
            pen.setDashPattern([3, 3])
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self._path)
        if not self.is_comment():
            self._paint_arrowhead(painter, color)
        if self.label:
            self._paint_label(painter)

    def _paint_arrowhead(self, painter: QPainter, color: QColor):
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
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(QPolygonF([tip, a1, a2]))

    def _paint_label(self, painter: QPainter):
        """A small pill, so the text stays readable on top of the line."""
        c = colors.current()
        bg = self._label_rect()
        fill = QColor(c.label_fill)
        fill.setAlpha(242)
        painter.setPen(QPen(QColor(c.label_border), 1.0))
        painter.setBrush(fill)
        painter.drawRoundedRect(bg, bg.height() / 2, bg.height() / 2)
        painter.setPen(QPen(QColor(c.label_text)))
        painter.setFont(self._label_font())
        painter.drawText(bg, Qt.AlignCenter, self.label)

    def _label_rect(self) -> QRectF:
        """The pill around the label, in the middle of the line."""
        fm = QFontMetricsF(self._label_font())
        w, h = fm.horizontalAdvance(self.label) + 14, fm.height() + 6
        return QRectF(self._mid.x() - w / 2, self._mid.y() - h / 2, w, h)

    def set_style(self, style: str):
        if style not in EDGE_STYLES or style == self.style:
            return
        self.style = style
        self.adjust()
        self.update()
        if self.scene():
            self.scene().refresh_routing()  # straight ones ignore other nodes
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
        side_acts = {}
        for title, end, pinned in (
            ("線が出る位置", 0, self.from_side),
            ("線が入る位置", 1, self.to_side),
        ):
            side_menu = menu.addMenu(title)
            for side in (None, *SIDES):
                act = side_menu.addAction(SIDE_LABELS.get(side, "自動"))
                act.setCheckable(True)
                act.setChecked(side == pinned)
                side_acts[act] = (end, side)
        reset_act = menu.addAction("線の位置を自動に戻す")
        reset_act.setEnabled(self.is_adjusted())
        menu.addSeparator()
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
        elif chosen is reset_act:
            self.reset_adjustment()
            self.scene().commit_history()
        elif chosen in side_acts:
            end, side = side_acts[chosen]
            sides = [self.from_side, self.to_side]
            sides[end] = side
            self.set_sides(*sides)
            self.scene().commit_history()
        elif chosen.data():
            self.set_style(chosen.data())

    def edit_label(self):
        views = self.scene().views() if self.scene() else []
        parent = views[0] if views else None
        text, ok = QInputDialog.getText(
            parent, "矢印ラベル", "ラベル (例: Yes / No):", text=self.label
        )
        if ok:
            self.prepareGeometryChange()
            self.label = text
            self._update_label_ext()
            self._place_handles()
            self.update()
            if self.scene():
                self.scene().mark_changed()
                self.scene().commit_history()

    def to_dict(self) -> dict:
        data = {
            "from": self.source.id,
            "to": self.dest.id,
            "label": self.label,
            "style": self.style,
        }
        # Only what was set by hand; without these the path is automatic.
        if self.from_side:
            data["from_side"] = self.from_side
        if self.to_side:
            data["to_side"] = self.to_side
        if self.bend:
            data["bend"] = self.bend
        return data

    @classmethod
    def from_dict(cls, data: dict, source: NodeItem, dest: NodeItem) -> "EdgeItem":
        return cls(
            source,
            dest,
            data.get("label", ""),
            data.get("style", DEFAULT_EDGE_STYLE),
            data.get("from_side"),
            data.get("to_side"),
            data.get("bend", 0.0),
        )

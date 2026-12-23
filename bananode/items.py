"""Graphics items: nodes, connection handles and edges."""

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


# Clearance (px) between a loop-back arrow and the nodes it runs around.
LOOP_GAP = 24.0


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
        self.setBrush(QBrush(QColor("#FFFFFF")))
        self.setPen(QPen(QColor(SELECTION_COLOR), 1.8))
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
            self.scene().reroute_loops()
        self.update()

    def boundingRect(self) -> QRectF:
        pad = PORT_RADIUS + 2
        return QRectF(-pad, -pad, self.width + 2 * pad, self.height + 2 * pad)

    def _io_points(self) -> list[tuple[float, float]]:
        w, h = self.width, self.height
        skew = w * 0.18
        return [(skew, 0), (w, 0), (w - skew, h), (0, h)]

    def _hexagon_points(self) -> list[tuple[float, float]]:
        w, h = self.width, self.height
        skew = w * 0.15
        return [
            (skew, 0),
            (w - skew, 0),
            (w, h / 2),
            (w - skew, h),
            (skew, h),
            (0, h / 2),
        ]

    def _manual_points(self) -> list[tuple[float, float]]:
        w, h = self.width, self.height
        return [(0, h * 0.28), (w, 0), (w, h), (0, h)]

    def _cyl_ry(self) -> float:
        return min(self.height * 0.16, self.width * 0.25)

    def _shape_path(self) -> QPainterPath:
        """The node's outline (used for hit-testing and the main stroke)."""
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
        elif self.node_type == "preparation":
            path.addPolygon(
                QPolygonF([QPointF(x, y) for x, y in self._hexagon_points()])
            )
            path.closeSubpath()
        elif self.node_type == "manual":
            path.addPolygon(
                QPolygonF([QPointF(x, y) for x, y in self._manual_points()])
            )
            path.closeSubpath()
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
        else:  # process / subprocess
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
        return QRectF(6, 6, w - 12, h - 12)

    def shape(self) -> QPainterPath:
        return self._shape_path()

    def paint(self, painter: QPainter, option, widget=None):
        meta = NODE_TYPES[self.node_type]
        painter.setRenderHint(QPainter.Antialiasing, True)
        path = self._shape_path()

        # Soft two-layer drop shadow (cheap; no QGraphicsEffect involved).
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.translate(0, 1.4)
        painter.fillPath(path, QColor(24, 39, 63, 18))
        painter.translate(0, 1.6)
        painter.fillPath(path, QColor(24, 39, 63, 10))
        painter.restore()

        # Selection / connection-target halo behind the outline.
        highlighted = self.isSelected() or self._drop_highlight
        if highlighted:
            glow = QColor(SELECTION_COLOR)
            glow.setAlpha(46)
            glow_pen = QPen(glow, 9)
            glow_pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(glow_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)

        painter.setBrush(QBrush(QColor(meta["fill"])))
        if highlighted:
            painter.setPen(QPen(QColor(SELECTION_COLOR), 2.2))
        elif self._hover:
            painter.setPen(QPen(QColor(meta["stroke"]).darker(115), 2.4))
        else:
            painter.setPen(QPen(QColor(meta["stroke"]), 2.0))
        painter.drawPath(path)

        # Shape-specific decorations (subprocess bars, cylinder top, …).
        decorations = self._decoration_paths()
        if decorations:
            deco_color = SELECTION_COLOR if highlighted else meta["stroke"]
            painter.setPen(QPen(QColor(deco_color), 1.6))
            painter.setBrush(Qt.NoBrush)
            for deco in decorations:
                painter.drawPath(deco)

        if not self._editing:
            painter.setPen(QPen(QColor(TEXT_COLOR)))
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
            self.scene().mark_changed()
            self.scene().commit_history()

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange:
            # Snap the top-left position to the grid.
            return QPointF(_snap(value.x()), _snap(value.y()))
        if change == QGraphicsItem.ItemPositionHasChanged:
            for edge in self.edges:
                if not edge.in_loop:  # those are rerouted together below
                    edge.adjust()
            if self.scene():
                self.scene().reroute_loops()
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
        elif self.node_type == "preparation":
            t = self._polygon_ray_t(self._hexagon_points(), dx, dy)
        elif self.node_type == "manual":
            t = self._polygon_ray_t(self._manual_points(), dx, dy)
        elif self.node_type == "connector":
            hw, hh = self.width / 2, self.height / 2
            t = 1.0 / math.hypot(dx / hw, dy / hh)
        else:  # process / subprocess / terminal / database / document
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

    def _loop_route(self, node_boxes=None):
        """Route for an arrow that loops back up: out one side and around.

        Taking the direct way would put it on top of the arrows leading down,
        or hide it behind the nodes in between. Returns None when the normal
        route applies.
        """
        if not self.in_loop or self.style == "straight" or self.scene() is None:
            return None
        src, dst = self.source.box(), self.dest.box()
        if dst[3] > src[1]:  # not entirely above the source
            return None
        if node_boxes is None:
            node_boxes = self.scene().node_boxes()
        y1, y2 = (src[1] + src[3]) / 2, (dst[1] + dst[3]) / 2
        # Only nodes level with the arrow can be in its way.
        between = [
            b for b in node_boxes if b[1] < y1 and b[3] > y2 and b != src and b != dst
        ]

        best = None
        for sign in (1, -1):  # right first, so it wins ties
            # (near, far) edges measured outward, so both sides share the code.
            def span(box):
                return (box[0], box[2]) if sign > 0 else (-box[2], -box[0])

            start = max(span(src)[1], span(dst)[1])
            lane = start + LOOP_GAP
            for near, far in sorted(span(b) for b in between):
                if near - LOOP_GAP / 2 < lane < far + LOOP_GAP:
                    lane = far + LOOP_GAP
            crossings = 0
            for box in between:
                near, far = span(box)
                for y, end in ((y1, src), (y2, dst)):
                    if box[1] < y < box[3] and near < lane and far > span(end)[1]:
                        crossings += 1
            cost = (crossings, lane - start)
            if best is None or cost < best[0]:
                best = (cost, sign, sign * lane)
        _, sign, x = best
        p1 = self.source.boundary_point(QPointF((src[0] + src[2]) / 2 + sign, y1))
        p2 = self.dest.boundary_point(QPointF((dst[0] + dst[2]) / 2 + sign, y2))
        return p1, p2, [QPointF(x, y1), QPointF(x, y2)]

    def _anchors(self, node_boxes=None):
        """(start, end, interior_points) for the current style."""
        loop = self._loop_route(node_boxes)
        if loop is not None:
            return loop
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

    def adjust(self, node_boxes=None):
        self.prepareGeometryChange()
        p1, p2, interior = self._anchors(node_boxes)
        path = QPainterPath(p1)
        if self.style == "curved" and not interior:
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
            pts = [p1, *interior, p2]
            if len(pts) > 2:
                # Rounded elbows keep the orthogonal look but read smoother.
                # Curved loop-back arrows use wide ones: a free curve would
                # cut back in behind the nodes it is meant to go around.
                path = _rounded_polyline(pts, 40.0 if self.style == "curved" else 9.0)
            else:
                path.lineTo(p2)
            prev = interior[-1] if interior else p1
        self._path = path
        self._tip = p2
        self._tip_angle = math.atan2(-(p2.y() - prev.y()), p2.x() - prev.x())
        self._mid = path.pointAtPercent(0.5) if path.length() > 0 else p1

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
        if self.isSelected():
            color = QColor(SELECTION_COLOR)
        elif self._hover:
            color = QColor("#4C7FE6")
        else:
            color = QColor(EDGE_COLOR)

        # Selection glow under the line itself.
        if self.isSelected():
            glow = QColor(SELECTION_COLOR)
            glow.setAlpha(40)
            glow_pen = QPen(glow, 7)
            glow_pen.setCapStyle(Qt.RoundCap)
            painter.setPen(glow_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(self._path)

        pen = QPen(color, 2.4 if (self.isSelected() or self._hover) else 2.0)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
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
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(QPolygonF([tip, a1, a2]))

        # Label in a small pill so it stays readable on top of the line.
        if self.label:
            font = self._label_font()
            fm = QFontMetricsF(font)
            tw = fm.horizontalAdvance(self.label)
            th = fm.height()
            text_rect = QRectF(
                self._mid.x() - tw / 2, self._mid.y() - th / 2, tw, th
            )
            bg = text_rect.adjusted(-7, -3, 7, 3)
            painter.setPen(QPen(QColor("#D5DCE6"), 1.0))
            painter.setBrush(QColor(255, 255, 255, 242))
            painter.drawRoundedRect(bg, bg.height() / 2, bg.height() / 2)
            painter.setPen(QPen(QColor("#3D4A5D")))
            painter.setFont(font)
            painter.drawText(text_rect, Qt.AlignCenter, self.label)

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
            self.prepareGeometryChange()
            self.label = text
            self._update_label_ext()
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

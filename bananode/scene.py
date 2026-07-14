"""The flowchart scene: node/edge management, connection drag, serialization."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, QLineF
from PySide6.QtGui import QColor, QPen, QTransform
from PySide6.QtWidgets import QGraphicsLineItem, QGraphicsScene

from .constants import DEFAULT_NODE_TYPE, PROJECT_VERSION, SELECTION_COLOR
from .items import EdgeItem, NodeItem


class FlowScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(-4000, -4000, 8000, 8000)
        self.setBackgroundBrush(QColor("#FAFBFC"))
        self._default_type = DEFAULT_NODE_TYPE
        self._connect_source: NodeItem | None = None
        self._temp_edge: QGraphicsLineItem | None = None
        self._editing_node: NodeItem | None = None
        self._dirty = False

    # -- state --------------------------------------------------------------
    def set_default_type(self, node_type: str):
        self._default_type = node_type

    def default_type(self) -> str:
        return self._default_type

    def is_connecting(self) -> bool:
        return self._connect_source is not None

    def finish_active_edit(self):
        """Commit any in-progress inline label edit (e.g. on click-away)."""
        if self._editing_node is not None:
            self._editing_node.commit_edit()

    def mark_changed(self):
        self._dirty = True

    def is_dirty(self) -> bool:
        return self._dirty

    def set_clean(self):
        self._dirty = False

    # -- element creation ---------------------------------------------------
    def add_node(
        self,
        node_type: str,
        scene_pos: QPointF,
        center: bool = False,
        node_id: str | None = None,
        text: str | None = None,
    ) -> NodeItem:
        node = NodeItem(node_type, node_id)
        if text is not None:
            node.text = text
        if center:
            pos = QPointF(scene_pos.x() - node.width / 2, scene_pos.y() - node.height / 2)
        else:
            pos = scene_pos
        node.setPos(pos)
        self.addItem(node)
        self.mark_changed()
        return node

    def add_edge(self, source: NodeItem, dest: NodeItem, label: str = "") -> EdgeItem | None:
        if source is dest:
            return None
        for edge in source.edges:
            if edge.source is source and edge.dest is dest:
                return edge  # avoid duplicate arrows
        edge = EdgeItem(source, dest, label)
        self.addItem(edge)
        self.mark_changed()
        return edge

    def remove_node(self, node: NodeItem):
        for edge in list(node.edges):
            self.remove_edge(edge)
        self.removeItem(node)
        self.mark_changed()

    def remove_edge(self, edge: EdgeItem):
        edge.detach()
        self.removeItem(edge)
        self.mark_changed()

    def delete_selected(self):
        for item in list(self.selectedItems()):
            if isinstance(item, NodeItem):
                self.remove_node(item)
            elif isinstance(item, EdgeItem):
                self.remove_edge(item)

    # -- connection drag ----------------------------------------------------
    def begin_connection(self, node: NodeItem, scene_pos: QPointF):
        self._connect_source = node
        pen = QPen(QColor(SELECTION_COLOR), 2.0, Qt.DashLine)
        self._temp_edge = QGraphicsLineItem()
        self._temp_edge.setPen(pen)
        self._temp_edge.setZValue(50)
        self.addItem(self._temp_edge)
        self._temp_edge.setLine(QLineF(node.center_scene(), scene_pos))

    def update_connection(self, scene_pos: QPointF):
        if self._temp_edge and self._connect_source:
            self._temp_edge.setLine(QLineF(self._connect_source.center_scene(), scene_pos))

    def finish_connection(self, scene_pos: QPointF):
        source = self._connect_source
        temp = self._temp_edge
        self._connect_source = None
        self._temp_edge = None
        if temp is not None:
            self.removeItem(temp)
        if source is None:
            return

        target = self._node_at(scene_pos, exclude=source)
        if target is None:
            # Drop on empty canvas: create a new node and connect to it.
            target = self.add_node(self._default_type, scene_pos, center=True)
        self.add_edge(source, target)
        source.set_ports_visible(False)

    def _node_at(self, scene_pos: QPointF, exclude: NodeItem | None = None) -> NodeItem | None:
        from .items import PortHandle

        for item in self.items(scene_pos):
            if isinstance(item, NodeItem) and item is not exclude:
                return item
            if isinstance(item, PortHandle) and item.node is not exclude:
                return item.node
        return None

    # -- mouse --------------------------------------------------------------
    def mouseDoubleClickEvent(self, event):
        item = self.itemAt(event.scenePos(), QTransform())
        if item is None:
            node = self.add_node(self._default_type, event.scenePos(), center=True)
            node.edit_label()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    # -- serialization ------------------------------------------------------
    def nodes(self) -> list[NodeItem]:
        return [it for it in self.items() if isinstance(it, NodeItem)]

    def edges(self) -> list[EdgeItem]:
        return [it for it in self.items() if isinstance(it, EdgeItem)]

    def to_dict(self) -> dict:
        return {
            "version": PROJECT_VERSION,
            "nodes": [n.to_dict() for n in self.nodes()],
            "edges": [e.to_dict() for e in self.edges()],
        }

    def clear_all(self):
        self.clear()
        self._connect_source = None
        self._temp_edge = None
        self._editing_node = None

    def load_dict(self, data: dict):
        self.clear_all()
        id_map: dict[str, NodeItem] = {}
        for nd in data.get("nodes", []):
            node = NodeItem(nd.get("type", "process"), nd.get("id"))
            node.text = nd.get("text", "")
            w = nd.get("w")
            h = nd.get("h")
            if w and h:
                node.set_size(w, h)
            node.setPos(QPointF(nd.get("x", 0), nd.get("y", 0)))
            self.addItem(node)
            id_map[node.id] = node
        for ed in data.get("edges", []):
            src = id_map.get(ed.get("from"))
            dst = id_map.get(ed.get("to"))
            if src and dst:
                edge = EdgeItem(src, dst, ed.get("label", ""))
                self.addItem(edge)
        self.set_clean()

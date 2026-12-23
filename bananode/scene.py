"""The flowchart scene: node/edge management, connection drag, serialization."""

from __future__ import annotations

from contextlib import contextmanager

from PySide6.QtCore import QPointF, Qt, QLineF
from PySide6.QtGui import QColor, QPen, QTransform
from PySide6.QtWidgets import QGraphicsLineItem, QGraphicsScene

from .constants import (
    CANVAS_BG,
    DEFAULT_EDGE_STYLE,
    DEFAULT_NODE_TYPE,
    GRID_SIZE,
    PROJECT_VERSION,
    SELECTION_COLOR,
)
from .graph import layers, loop_groups
from .history import History
from .items import EdgeItem, NodeItem


def _snap(value: float) -> float:
    return round(value / GRID_SIZE) * GRID_SIZE


class FlowScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(-4000, -4000, 8000, 8000)
        self.setBackgroundBrush(QColor(CANVAS_BG))
        self._default_type = DEFAULT_NODE_TYPE
        self._default_edge_style = DEFAULT_EDGE_STYLE
        self._connect_source: NodeItem | None = None
        self._temp_edge: QGraphicsLineItem | None = None
        self._drop_target: NodeItem | None = None
        self._editing_node: NodeItem | None = None
        self._clipboard: dict | None = None
        self._dirty = False
        self._loop_edges: list[EdgeItem] = []
        self._routing_paused = False
        self.history = History(self)
        self.selectionChanged.connect(self.sync_input_focus)

    # -- state --------------------------------------------------------------
    def set_default_type(self, node_type: str):
        self._default_type = node_type

    def default_type(self) -> str:
        return self._default_type

    def set_default_edge_style(self, style: str):
        self._default_edge_style = style

    def default_edge_style(self) -> str:
        return self._default_edge_style

    def commit_history(self):
        self.history.commit()

    def reset_history(self):
        self.history.reset()

    def is_connecting(self) -> bool:
        return self._connect_source is not None

    def finish_active_edit(self):
        """Commit any in-progress inline label edit (e.g. on click-away)."""
        if self._editing_node is not None:
            self._editing_node.commit_edit()

    def single_selected_node(self) -> NodeItem | None:
        nodes = [it for it in self.selectedItems() if isinstance(it, NodeItem)]
        return nodes[0] if len(nodes) == 1 else None

    def sync_input_focus(self):
        """Give keyboard focus to the single selected node.

        Qt only enables the IME while the focused item accepts input methods,
        so without this, typing on a selected node bypasses Japanese input.
        """
        if self._editing_node is not None or not self.hasFocus():
            return
        self.setFocusItem(self.single_selected_node())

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
        self.reroute_loops()
        self.mark_changed()
        return node

    def add_edge(
        self,
        source: NodeItem,
        dest: NodeItem,
        label: str = "",
        style: str | None = None,
    ) -> EdgeItem | None:
        if source is dest:
            return None
        for edge in source.edges:
            if edge.source is source and edge.dest is dest:
                return edge  # avoid duplicate arrows
        edge = EdgeItem(source, dest, label, style or self._default_edge_style)
        self.addItem(edge)
        self._refresh_loops()
        self.mark_changed()
        return edge

    def remove_node(self, node: NodeItem):
        for edge in list(node.edges):
            self.remove_edge(edge)
        self.removeItem(node)
        self.reroute_loops()
        self.mark_changed()

    def remove_edge(self, edge: EdgeItem):
        edge.detach()
        self.removeItem(edge)
        self._refresh_loops()
        self.mark_changed()

    def delete_selected(self):
        removed = False
        with self._batch_routing():
            for item in list(self.selectedItems()):
                if isinstance(item, NodeItem):
                    self.remove_node(item)
                    removed = True
                elif isinstance(item, EdgeItem):
                    self.remove_edge(item)
                    removed = True
        if removed:
            self.commit_history()

    # -- loops --------------------------------------------------------------
    def _refresh_loops(self):
        """Work out which arrows are part of a loop, after arrows changed."""
        if self._routing_paused:
            return
        edges = self.edges()
        links = [(e.source.id, e.dest.id) for e in edges]
        group = loop_groups(sorted(n.id for n in self.nodes()), links)
        previous = self._loop_edges
        self._loop_edges = []
        for edge in edges:
            edge.in_loop = group[edge.source.id] == group[edge.dest.id]
            if edge.in_loop:
                self._loop_edges.append(edge)
            elif edge in previous:
                edge.adjust()  # no longer a loop: back to the normal route
        self.reroute_loops()

    def reroute_loops(self):
        """Loop arrows run around other nodes, so any node moving affects them."""
        if self._loop_edges and not self._routing_paused:
            boxes = self.node_boxes()
            for edge in self._loop_edges:
                edge.adjust(boxes)

    def node_boxes(self) -> list[tuple[float, float, float, float]]:
        return [n.box() for n in self.nodes()]

    @contextmanager
    def _batch_routing(self):
        """Route loop arrows once at the end instead of after every change."""
        self._routing_paused = True
        try:
            yield
        finally:
            self._routing_paused = False
            self._refresh_loops()

    # -- connection drag ----------------------------------------------------
    def begin_connection(self, node: NodeItem, scene_pos: QPointF):
        self._connect_source = node
        pen = QPen(QColor(SELECTION_COLOR), 2.0, Qt.DashLine)
        pen.setCapStyle(Qt.RoundCap)
        self._temp_edge = QGraphicsLineItem()
        self._temp_edge.setPen(pen)
        self._temp_edge.setZValue(50)
        self.addItem(self._temp_edge)
        self._temp_edge.setLine(QLineF(node.center_scene(), scene_pos))

    def update_connection(self, scene_pos: QPointF):
        if self._temp_edge and self._connect_source:
            self._temp_edge.setLine(QLineF(self._connect_source.center_scene(), scene_pos))
            # Highlight the node the connection would attach to on release.
            target = self._node_at(scene_pos, exclude=self._connect_source)
            if target is not self._drop_target:
                self._set_drop_target(target)

    def _set_drop_target(self, target: NodeItem | None):
        if self._drop_target is not None:
            self._drop_target._drop_highlight = False
            self._drop_target.update()
        self._drop_target = target
        if target is not None:
            target._drop_highlight = True
            target.update()

    def finish_connection(self, scene_pos: QPointF):
        self._set_drop_target(None)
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
        self.commit_history()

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
            self.commit_history()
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
        # Deterministic ordering keeps snapshot comparison (undo/redo) stable.
        nodes = sorted(self.nodes(), key=lambda n: n.id)
        edges = sorted(
            self.edges(), key=lambda e: (e.source.id, e.dest.id, e.label, e.style)
        )
        return {
            "version": PROJECT_VERSION,
            "nodes": [n.to_dict() for n in nodes],
            "edges": [e.to_dict() for e in edges],
        }

    def clear_all(self):
        self._loop_edges = []
        self.clear()
        self._connect_source = None
        self._temp_edge = None
        self._editing_node = None
        self._drop_target = None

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
                edge = EdgeItem(
                    src, dst, ed.get("label", ""), ed.get("style", DEFAULT_EDGE_STYLE)
                )
                self.addItem(edge)
        self._refresh_loops()
        self.set_clean()

    # -- clipboard ----------------------------------------------------------
    def copy_selection(self) -> dict | None:
        nodes = [it for it in self.selectedItems() if isinstance(it, NodeItem)]
        if not nodes:
            return None
        ids = {n.id for n in nodes}
        edges = [
            e.to_dict()
            for e in self.edges()
            if e.source.id in ids and e.dest.id in ids
        ]
        return {"nodes": [n.to_dict() for n in nodes], "edges": edges}

    def copy_selected(self) -> dict | None:
        data = self.copy_selection()
        if data:
            self._clipboard = data
        return data

    def paste_clipboard(self) -> list[NodeItem]:
        if self._clipboard:
            return self.paste_data(self._clipboard)
        return []

    def duplicate_selected(self) -> list[NodeItem]:
        data = self.copy_selection()
        if data:
            return self.paste_data(data)
        return []

    def paste_data(self, data: dict, offset: float = GRID_SIZE) -> list[NodeItem]:
        if not data or not data.get("nodes"):
            return []
        import uuid

        id_map: dict[str, str] = {}
        new_nodes: list[NodeItem] = []
        self.clearSelection()
        for nd in data["nodes"]:
            new_id = uuid.uuid4().hex[:8]
            id_map[nd["id"]] = new_id
            node = NodeItem(nd.get("type", "process"), new_id)
            node.text = nd.get("text", "")
            if nd.get("w") and nd.get("h"):
                node.set_size(nd["w"], nd["h"])
            node.setPos(QPointF(nd.get("x", 0) + offset, nd.get("y", 0) + offset))
            self.addItem(node)
            node.setSelected(True)
            new_nodes.append(node)
        by_id = {n.id: n for n in new_nodes}
        for ed in data.get("edges", []):
            src = by_id.get(id_map.get(ed.get("from")))
            dst = by_id.get(id_map.get(ed.get("to")))
            if src and dst:
                self.addItem(
                    EdgeItem(src, dst, ed.get("label", ""), ed.get("style", DEFAULT_EDGE_STYLE))
                )
        if new_nodes:
            self._refresh_loops()
            self.mark_changed()
            self.commit_history()
        return new_nodes

    # -- auto layout --------------------------------------------------------
    def auto_layout(self):
        """Arrange nodes top-down in layers derived from edge direction."""
        nodes = self.nodes()
        if not nodes:
            return
        self.finish_active_edit()
        by_id = {n.id: n for n in nodes}
        ordered = sorted(nodes, key=lambda n: (n.pos().y(), n.pos().x(), n.id))
        links = [(e.source.id, e.dest.id) for e in self.edges()]
        layer = layers([n.id for n in ordered], links)

        rows: dict[int, list[str]] = {}
        for nid in by_id:
            rows.setdefault(layer[nid], []).append(nid)

        v_gap, h_gap = 60.0, 40.0
        y = 0.0
        with self._batch_routing():
            for li in sorted(rows):
                row = sorted(rows[li], key=lambda nid: by_id[nid].pos().x())
                total_w = sum(by_id[nid].width for nid in row) + h_gap * (len(row) - 1)
                row_h = max(by_id[nid].height for nid in row)
                x = -total_w / 2
                for nid in row:
                    node = by_id[nid]
                    node.setPos(QPointF(_snap(x), _snap(y)))
                    x += node.width + h_gap
                y += row_h + v_gap
        self.mark_changed()
        self.commit_history()

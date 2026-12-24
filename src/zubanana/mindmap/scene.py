"""Mind maps: a tree of topics around a central one that arranges itself.

Nobody positions topics by hand. Every change goes through the tree
(``subtopics``) and ends with :meth:`MindScene.relayout`.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QTransform,
)

from .. import colors
from ..canvas.history import History
from ..canvas.scene import CanvasScene
from ..constants import PROJECT_VERSION
from .topic import DropMark, Topic, TopicLink

CENTER_TEXT = "中心テーマ"
NEW_TEXT = "トピック"

CENTER_GAP = 72.0  # sideways, from the center to the main topics
LEVEL_GAP = 46.0  # sideways, between the other levels
MAIN_SPACING = 22.0  # up and down, between main topics
SPACING = 10.0  # up and down, between the others


class MindScene(CanvasScene):
    """A mind map document."""

    kind = "mindmap"
    uses_tab_key = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self.center: Topic
        self._moving: Topic | None = None
        self._move_from = QPointF()
        self._home: dict[str, QPointF] = {}  # positions before the move
        self._drop: tuple[Topic, int, str] | None = None
        self._start_over({"text": CENTER_TEXT})
        self.history = History(self)

    # -- content ------------------------------------------------------------
    def nodes(self) -> list[Topic]:
        return list(self.center.walk())

    def visible_topics(self) -> list[Topic]:
        return [t for t in self.center.walk() if t.isVisible()]

    def is_background(self, item) -> bool:
        return item is None or isinstance(item, TopicLink)

    def content_rect(self) -> QRectF:
        rect = QRectF()
        for topic in self.visible_topics():
            rect = rect.united(topic.box())
            if topic.collapsed:
                rect = rect.united(topic.button.sceneBoundingRect())
        return rect

    def to_dict(self) -> dict:
        return {
            "version": PROJECT_VERSION,
            "kind": self.kind,
            "root": self.center.to_dict(),
        }

    def load_dict(self, data: dict):
        root = data.get("root")
        if not isinstance(root, dict):
            raise ValueError("マインドマップのデータがありません")
        # Undo and redo come through here: stay at the same place in the map.
        trail, topic = [], self.current()
        while topic is not None:
            trail.append(topic.id)
            topic = topic.up
        self._start_over(root)
        by_id = {t.id: t for t in self.visible_topics()}
        here = next((by_id[i] for i in trail if i in by_id), self.center)
        here.setSelected(True)
        self.set_clean()

    def clear_all(self):
        self._start_over({"text": CENTER_TEXT})
        self.center.setSelected(True)  # ready for typing and for Tab

    def _start_over(self, root: dict):
        self._editing_node = None
        self._moving = None
        self._drop = None
        self.clear()
        self._mark = DropMark()
        self.addItem(self._mark)
        self.center = self._build(root, None)
        self.relayout()

    def _build(
        self, data: dict, up: Topic | None, at: int | None = None, fresh: bool = False
    ) -> Topic:
        """Create a topic with everything below it. ``fresh`` gives new ids."""
        topic = Topic(str(data.get("text", "")), None if fresh else data.get("id"))
        if up is not None:
            if up.up is None:
                side = data.get("side")
                topic.side = side if side in ("left", "right") else self._lighter_side(up)
                color = data.get("color")
                topic.color = color if isinstance(color, int) else self._next_color(up)
            topic.up = up
            up.subtopics.insert(len(up.subtopics) if at is None else at, topic)
            topic.link = TopicLink(topic)
            self.addItem(topic.link)
        self.addItem(topic)
        topic.fit()
        for sub in data.get("children", ()):
            self._build(sub, topic, fresh=fresh)
        topic.collapsed = bool(data.get("collapsed")) and bool(topic.subtopics) and up is not None
        return topic

    @staticmethod
    def _next_color(center: Topic) -> int:
        """The branch color used least so far."""
        used = [t.color for t in center.subtopics]
        count = len(colors.current().branches)
        return min(range(count), key=lambda i: (used.count(i), i))

    def _lighter_side(self, center: Topic) -> str:
        """The side with less on it, so the map grows evenly."""
        left = sum(self._span(t) for t in self._group(center, "left"))
        right = sum(self._span(t) for t in self._group(center, "right"))
        return "left" if left < right else "right"

    @staticmethod
    def _group(up: Topic, side: str) -> list[Topic]:
        """Subtopics that are stacked together: around the center, one side."""
        if up.up is not None:
            return up.subtopics
        return [t for t in up.subtopics if t.side == side]

    # -- arranging ----------------------------------------------------------
    def _span(self, topic: Topic) -> float:
        """Height that the topic needs together with its visible subtopics."""
        return max(topic.height, self._stack([] if topic.collapsed else topic.subtopics))

    def _stack(self, topics: list[Topic]) -> float:
        if not topics:
            return 0.0
        gap = MAIN_SPACING if topics[0].up.up is None else SPACING
        return sum(self._span(t) for t in topics) + gap * (len(topics) - 1)

    def relayout(self):
        """Put every topic in its place. Folded branches are hidden."""
        shown: set[str] = {self.center.id}
        self.center.setPos(-self.center.width / 2, -self.center.height / 2)

        def place(topics: list[Topic], x: float, middle: float, direction: int):
            if not topics:
                return
            main = topics[0].up.up is None
            y = middle - self._stack(topics) / 2
            for topic in topics:
                span = self._span(topic)
                left = x if direction > 0 else x - topic.width
                topic.setPos(left, y + (span - topic.height) / 2)
                shown.add(topic.id)
                if not topic.collapsed:
                    beyond = x + direction * (topic.width + LEVEL_GAP)
                    place(topic.subtopics, beyond, y + span / 2, direction)
                y += span + (MAIN_SPACING if main else SPACING)

        for side, direction in (("right", 1), ("left", -1)):
            start = direction * (self.center.width / 2 + CENTER_GAP)
            place(self._group(self.center, side), start, 0.0, direction)

        for topic in self.center.walk():
            visible = topic.id in shown
            topic.setVisible(visible)
            if topic.link is not None:
                topic.link.setVisible(visible)
                if visible:
                    topic.link.adjust()
            if visible:
                topic.button.refresh()
        # Room to scroll around, also for very large maps.
        room = self.content_rect().adjusted(-1500, -1500, 1500, 1500)
        self.setSceneRect(room.united(QRectF(-4000, -4000, 8000, 8000)))

    def auto_layout(self):
        """Share the main topics out evenly between both sides."""
        self.finish_active_edit()
        topics = self._group(self.center, "right") + self._group(self.center, "left")
        before = self.to_dict()
        half = sum(self._span(t) for t in topics) / 2
        used = 0.0
        for topic in topics:
            span = self._span(topic)
            topic.side = "right" if used + span / 2 <= half else "left"
            used += span
        self.center.subtopics = topics
        if self.to_dict() != before:
            self._changed()

    def _changed(self, select: Topic | None = None):
        self.relayout()
        if select is not None:
            self.select(select)
        self.mark_changed()
        self.commit_history()

    # -- selection ----------------------------------------------------------
    def current(self) -> Topic | None:
        """The selected topic (the first one, if there are several)."""
        selected = [t for t in self.selectedItems() if isinstance(t, Topic)]
        return selected[0] if selected else None

    def select(self, topic: Topic):
        self.clearSelection()
        topic.setSelected(True)
        for view in self.views():
            view.ensureVisible(topic, 40, 40)

    def _selected_branches(self) -> list[Topic]:
        """Selected topics, without those inside another selected branch."""
        chosen = {t.id for t in self.selectedItems() if isinstance(t, Topic)}

        def inside(topic: Topic) -> bool:
            up = topic.up
            while up is not None:
                if up.id in chosen:
                    return True
                up = up.up
            return False

        return [t for t in self.center.walk() if t.id in chosen and not inside(t)]

    # -- editing the tree ---------------------------------------------------
    def add_subtopic(self, up: Topic, side: str | None = None) -> Topic:
        self.finish_active_edit()
        up.collapsed = False
        return self._add_and_edit(self._build({"text": NEW_TEXT, "side": side}, up))

    def add_sibling(self, topic: Topic, before: bool = False) -> Topic:
        if topic.up is None:  # the center has none
            return self.add_subtopic(topic)
        self.finish_active_edit()
        at = topic.up.subtopics.index(topic) + (0 if before else 1)
        data = {"text": NEW_TEXT, "side": topic.side}
        return self._add_and_edit(self._build(data, topic.up, at))

    def _add_and_edit(self, topic: Topic) -> Topic:
        """Type into a new topic. Adding and typing are undone in one step."""
        self.relayout()
        self.select(topic)
        self.mark_changed()
        topic.edit_label()
        return topic

    def add_to_selected(self):
        self.add_subtopic(self.current() or self.center)

    def add_beside_selected(self):
        self.add_sibling(self.current() or self.center)

    def toggle(self, topic: Topic):
        """Fold or unfold the branch below a topic."""
        if topic.up is None or not topic.subtopics:
            return
        self.finish_active_edit()
        topic.collapsed = not topic.collapsed
        self._changed(topic)

    def toggle_selected(self):
        topic = self.current()
        if topic is not None:
            self.toggle(topic)

    def delete_selected(self):
        doomed = [t for t in self._selected_branches() if t.up is not None]
        if not doomed:
            return
        first = doomed[0]
        gone = {t.id for t in doomed}
        group = self._group(first.up, first.side)
        at = group.index(first)
        # Go on with the next one, else the previous one, else the one above.
        rest = [t for t in group[at:] + group[:at][::-1] if t.id not in gone]
        for topic in doomed:
            topic.up.subtopics.remove(topic)
            topic.up.collapsed = topic.up.collapsed and bool(topic.up.subtopics)
            for item in list(topic.walk()):
                self.removeItem(item.link)
                self.removeItem(item)
        self._changed(rest[0] if rest else first.up)

    def move(self, topic: Topic, up: Topic, at: int, side: str):
        """Attach a branch to ``up``, with ``at`` others of its group before it."""
        was_main = topic.up is self.center
        topic.up.subtopics.remove(topic)
        topic.up.collapsed = topic.up.collapsed and bool(topic.up.subtopics)
        group = self._group(up, side)
        if at < len(group):
            index = up.subtopics.index(group[at])
        elif group:
            index = up.subtopics.index(group[-1]) + 1
        else:
            index = len(up.subtopics)
        if up is self.center:
            topic.side = side
            if not was_main:
                topic.color = self._next_color(up)
        topic.up = up
        up.subtopics.insert(index, topic)
        up.collapsed = False
        for item in topic.walk():
            item.fit()  # the look depends on the level
        self._changed(topic)

    # -- clipboard ----------------------------------------------------------
    def copy_selected(self):
        branches = self._selected_branches()
        if branches:
            self._clipboard = [t.to_dict() for t in branches]

    def paste_clipboard(self):
        if not self._clipboard:
            return
        self.finish_active_edit()
        up = self.current() or self.center
        up.collapsed = False
        self._add_copies([(data, up, None) for data in self._clipboard])

    def duplicate_selected(self):
        self._add_copies(
            [
                (t.to_dict(), t.up, t.up.subtopics.index(t) + 1)
                for t in reversed(self._selected_branches())
                if t.up is not None
            ]
        )

    def _add_copies(self, copies):
        new = []
        for data, up, at in copies:
            data = {k: v for k, v in data.items() if k != "color"}
            if at is None:
                data.pop("side", None)
            new.append(self._build(data, up, at, fresh=True))
        if new:
            self._changed(new[0])
            for topic in new:
                topic.setSelected(True)

    # -- keys ---------------------------------------------------------------
    def handle_key(self, event) -> bool:
        key, mods = event.key(), event.modifiers()
        if self.is_moving():
            if key == Qt.Key_Escape:
                self.cancel_move()
            return True
        topic = self.current()
        if key == Qt.Key_Slash and mods & Qt.ControlModifier:
            self.toggle_selected()
            return True
        if key in (Qt.Key_Up, Qt.Key_Down) and mods & Qt.AltModifier:
            if topic is not None:
                self._shift(topic, -1 if key == Qt.Key_Up else 1)
            return True
        if mods & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
            return False
        arrows = (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down)
        enter = (Qt.Key_Return, Qt.Key_Enter)
        if key not in (*arrows, *enter, Qt.Key_Tab, Qt.Key_Insert):
            return False
        if topic is None:
            self.select(self.center)
        elif key in arrows:
            target = self._neighbour(topic, key)
            if target is not None:
                self.select(target)
        elif key in enter:
            self.add_sibling(topic, before=bool(mods & Qt.ShiftModifier))
        else:
            self.add_subtopic(topic)
        return True

    def _shift(self, topic: Topic, step: int):
        """Move a topic up or down among its neighbours."""
        if topic.up is None:
            return
        group = self._group(topic.up, topic.side)
        at = group.index(topic) + step
        if 0 <= at < len(group):
            self.move(topic, topic.up, at, topic.side)

    def _neighbour(self, topic: Topic, key) -> Topic | None:
        """The topic that an arrow key leads to."""
        middle = topic.box().center().y()

        def closest(topics) -> Topic | None:
            topics = list(topics)
            if not topics:
                return None
            return min(topics, key=lambda t: abs(t.box().center().y() - middle))

        if key in (Qt.Key_Left, Qt.Key_Right):
            direction = 1 if key == Qt.Key_Right else -1
            if topic.up is not None and direction != topic.direction():
                return topic.up
            side = "right" if direction > 0 else "left"
            return None if topic.collapsed else closest(self._group(topic, side))
        depth, direction = topic.depth(), topic.direction()
        down = key == Qt.Key_Down
        return closest(
            t
            for t in self.visible_topics()
            if t is not topic
            and t.depth() == depth
            and t.direction() == direction
            and (t.box().center().y() > middle) == down
        )

    # -- mouse --------------------------------------------------------------
    def mouseDoubleClickEvent(self, event):
        if self.is_background(self.itemAt(event.scenePos(), QTransform())):
            side = "left" if event.scenePos().x() < 0 else "right"
            self.add_subtopic(self.center, side)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    # -- dragging a branch somewhere else -----------------------------------
    def is_moving(self) -> bool:
        return self._moving is not None

    def begin_move(self, topic: Topic, scene_pos: QPointF):
        self._moving = topic
        self._move_from = scene_pos
        self._home = {t.id: t.pos() for t in topic.walk()}
        topic.link.setVisible(False)
        for item in topic.walk():
            for part in (item, item.link):
                part.setOpacity(0.5)
                part.setZValue(part.zValue() + 10)

    def update_move(self, scene_pos: QPointF):
        offset = scene_pos - self._move_from
        for item in self._moving.walk():
            item.setPos(self._home[item.id] + offset)
            item.link.setPos(offset)
        self._mark_drop(self._find_drop(scene_pos))

    def finish_move(self):
        topic, drop = self._moving, self._drop
        self._end_move()
        if drop is None:
            self.relayout()  # nothing there: back to where it was
            return
        up, at, side = drop
        group = self._group(up, side)
        same = topic.up is up and topic in group and group.index(topic) == at
        if same:
            self.relayout()
        else:
            self.move(topic, up, at, side)

    def cancel_move(self):
        self._end_move()
        self.relayout()

    def _end_move(self):
        for item in self._moving.walk():
            item.link.setPos(0, 0)
            for part in (item, item.link):
                part.setOpacity(1.0)
                part.setZValue(part.zValue() - 10)
        self._mark_drop(None)
        self._moving = None

    def _find_drop(self, pos: QPointF) -> tuple[Topic, int, str] | None:
        """(new topic above, how many go before it, side) for the mouse position."""
        carried = {t.id for t in self._moving.walk()}
        others = [t for t in self.visible_topics() if t.id not in carried]

        def group(up: Topic, side: str) -> list[Topic]:
            return [t for t in self._group(up, side) if t is not self._moving]

        for up in others:
            if up.box().contains(pos):
                side = "left" if pos.x() < 0 else "right"
                return up, len(group(up, side)), side

        best = None
        for up in others:
            directions = (1, -1) if up.up is None else (up.direction(),)
            for direction in directions:
                side = "right" if direction > 0 else "left"
                ahead = (pos.x() - up.outer_end(direction).x()) * direction
                if not 0 <= ahead <= 260:
                    continue
                shown = [] if up.collapsed else group(up, side)
                boxes = [t.box() for t in shown] or [up.box()]
                top = min(b.top() for b in boxes)
                bottom = max(b.bottom() for b in boxes)
                off = max(top - pos.y(), pos.y() - bottom, 0.0)
                cost = 3 * off + ahead
                if off <= 60 and (best is None or cost < best[0]):
                    best = (cost, up, side)
        if best is None:
            return None
        _, up, side = best
        if up.collapsed:
            return up, len(group(up, side)), side
        at = sum(1 for t in group(up, side) if t.box().center().y() < pos.y())
        return up, at, side

    def _mark_drop(self, drop: tuple[Topic, int, str] | None):
        if self._drop is not None:
            self._drop[0]._target = False
            self._drop[0].update()
        self._drop = drop
        if drop is None:
            self._mark.setVisible(False)
            return
        up, at, side = drop
        up._target = True
        up.update()
        direction = up.direction() if up.up is not None else (1 if side == "right" else -1)
        start = up.outer_end(direction)
        end = start + QPointF(direction * (LEVEL_GAP if up.up else CENTER_GAP), 0)
        group = [
            t for t in self._group(up, side) if t is not self._moving and t.isVisible()
        ]
        if group:
            above = group[at - 1].box().bottom() if at > 0 else None
            below = group[at].box().top() if at < len(group) else None
            if above is None:
                end.setY(below - 10)
            elif below is None:
                end.setY(above + 10)
            else:
                end.setY((above + below) / 2)
        self._mark.show_at(start, end, direction)

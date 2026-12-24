"""What a mind map is drawn with: topics, their buttons, links and the drop mark."""

from __future__ import annotations

import math
import uuid
from collections.abc import Iterator

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QApplication, QGraphicsItem, QMenu

from .. import colors
from ..canvas.label import LabelItem

MAX_TEXT_WIDTH = 260.0  # longer labels wrap
MIN_TEXT_WIDTH = 24.0
BUTTON_RADIUS = 8.0

# Per level (center, main topics, everything below): font size, bold,
# horizontal and vertical padding, corner radius.
_LEVELS = (
    (14, True, 24.0, 13.0, 14.0),
    (11, True, 14.0, 8.0, 10.0),
    (10, False, 6.0, 4.0, 5.0),
)


class Topic(LabelItem):
    """One topic. The box fits the text; the scene decides where it goes."""

    def __init__(self, text: str, topic_id: str | None = None):
        super().__init__()
        self.id = topic_id or uuid.uuid4().hex[:8]
        self.text = text
        self.up: Topic | None = None
        self.subtopics: list[Topic] = []
        self.collapsed = False
        # Only main topics use these two; their branch follows them.
        self.side = "right"
        self.color = 0
        self.link: TopicLink | None = None  # to the topic above
        self._target = False  # a dragged topic would be attached here
        self.button = TopicButton(self)
        self.setZValue(1)

    # -- place in the tree --------------------------------------------------
    def depth(self) -> int:
        count, topic = 0, self
        while topic.up is not None:
            count, topic = count + 1, topic.up
        return count

    def main_topic(self) -> Topic:
        """The main topic whose branch this belongs to (the center: itself)."""
        topic = self
        while topic.up is not None and topic.up.up is not None:
            topic = topic.up
        return topic

    def direction(self) -> int:
        """1 when the branch grows to the right, -1 to the left."""
        return -1 if self.main_topic().side == "left" else 1

    def walk(self) -> Iterator[Topic]:
        """This topic and everything below it."""
        yield self
        for topic in self.subtopics:
            yield from topic.walk()

    # -- look ---------------------------------------------------------------
    def _level(self):
        return _LEVELS[min(self.depth(), 2)]

    def branch_colors(self) -> tuple[str, str]:
        """(line, fill) of the branch."""
        branches = colors.current().branches
        return branches[self.main_topic().color % len(branches)]

    def label_font(self) -> QFont:
        size, bold, *_ = self._level()
        font = QFont()
        font.setPointSize(size)
        font.setWeight(QFont.DemiBold if bold else QFont.Normal)
        return font

    def label_color(self) -> QColor:
        c = colors.current()
        return QColor(c.node_text if self.up else c.center_text)

    def label_alignment(self) -> Qt.AlignmentFlag:
        return Qt.AlignLeft if self.depth() > 1 else Qt.AlignHCenter

    def _text_rect(self) -> QRectF:
        _, _, dx, dy, _ = self._level()
        return QRectF(dx, dy, self.width - 2 * dx, self.height - 2 * dy)

    def fit(self):
        """Size the box to the text, including what is being typed."""
        text = self.text
        if self._editing and self._editor is not None:
            text = self._editor.toPlainText() + self._editor.preedit()
        _, _, dx, dy, _ = self._level()
        fm = QFontMetricsF(self.label_font())
        needed = fm.boundingRect(
            QRectF(0, 0, MAX_TEXT_WIDTH, 1e6), int(Qt.TextWordWrap), text or " "
        )
        self.prepareGeometryChange()
        self.width = max(math.ceil(needed.width()) + 2, MIN_TEXT_WIDTH) + 2 * dx
        self.height = math.ceil(max(needed.height(), fm.height())) + 2 * dy

    def box(self) -> QRectF:
        """The topic's rectangle in scene coordinates."""
        return QRectF(self.pos().x(), self.pos().y(), self.width, self.height)

    def _line_y(self) -> float:
        """Height at which links attach: small topics sit on their line."""
        return self.height - 1.0 if self.depth() > 1 else self.height / 2

    def outer_end(self, direction: int) -> QPointF:
        """Where links to subtopics start (scene coordinates)."""
        x = self.width if direction > 0 else 0.0
        return self.pos() + QPointF(x, self._line_y())

    def inner_end(self) -> QPointF:
        """Where the link from the topic above arrives (scene coordinates)."""
        return self.outer_end(-self.direction())

    def boundingRect(self) -> QRectF:
        pad = 8.0 + 2 * BUTTON_RADIUS
        return QRectF(-pad, -pad, self.width + 2 * pad, self.height + 2 * pad)

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRect(0, 0, self.width, self.height)
        if self.button.isVisible():
            # Bridge the gap, so the button stays while the mouse moves to it.
            x, y = self.button.pos().x(), self.button.pos().y()
            edge = min(max(x, 0.0), self.width)
            path.addRect(
                QRectF(min(x, edge), y - BUTTON_RADIUS, abs(x - edge), 2 * BUTTON_RADIUS)
            )
        return path

    def paint(self, painter: QPainter, option, widget=None):
        c = colors.current()
        painter.setRenderHint(QPainter.Antialiasing, True)
        depth = self.depth()
        radius = self._level()[4]
        rect = QRectF(0, 0, self.width, self.height)
        line, fill = self.branch_colors()
        marked = self.isSelected() or self._target

        if marked:
            glow = QColor(c.selection)
            glow.setAlpha(46)
            painter.setPen(QPen(glow, 8))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect, radius, radius)

        outline = QPen(QColor(c.selection), 2.0) if marked else QPen(Qt.NoPen)
        if depth == 0:
            painter.setBrush(QColor(c.center_fill))
        elif depth == 1:
            painter.setBrush(QColor(fill))
            if not marked:
                outline = QPen(QColor(line), 2.4 if self._hover else 1.8)
        elif marked or self._hover:
            painter.setBrush(QColor(fill))
        else:
            painter.setBrush(Qt.NoBrush)
        painter.setPen(outline)
        painter.drawRoundedRect(rect, radius, radius)

        if depth > 1 and not marked:
            painter.setPen(QPen(QColor(line), 2.0, Qt.SolidLine, Qt.FlatCap))
            y = self._line_y()
            painter.drawLine(QPointF(0, y), QPointF(self.width, y))

        if not self._editing:
            painter.setPen(QPen(self.label_color()))
            painter.setFont(self.label_font())
            painter.drawText(
                self._text_rect(),
                int(self.label_alignment() | Qt.AlignVCenter | Qt.TextWordWrap),
                self.text,
            )

    # -- editing ------------------------------------------------------------
    def _position_editor(self):
        if self._editor is None:
            return
        margin = self._editor.document().documentMargin()
        rect = self._text_rect()
        self._editor.setTextWidth(rect.width() + 2 * margin)
        self._editor.setPos(rect.x() - margin, rect.y() - margin)

    def editor_changed(self):
        if self._editor is not None and self.scene() is not None:
            self.fit()
            self.scene().relayout()
            self._position_editor()

    def label_changed(self):
        self.fit()
        self.scene().relayout()
        self.update()
        # Also after cancelling: the topic may be new (see _add_and_edit).
        self.scene().commit_history()

    def editor_key(self, event) -> bool:
        if event.key() == Qt.Key_Backtab:
            return True  # does nothing, but should not end up in the text
        if event.key() != Qt.Key_Tab:
            return False
        scene = self.scene()  # Tab: done with this one, on to a subtopic
        self.commit_edit()
        scene.add_subtopic(self)
        return True

    # -- mouse --------------------------------------------------------------
    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSelectedHasChanged:
            self.button.refresh()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event):
        self._hover = True
        self.button.refresh()
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hover = False
        self.button.refresh()
        self.update()
        super().hoverLeaveEvent(event)

    def mouseMoveEvent(self, event):
        if self.up is None or not event.buttons() & Qt.LeftButton:
            return
        scene = self.scene()
        if not scene.is_moving():
            moved = event.screenPos() - event.buttonDownScreenPos(Qt.LeftButton)
            if moved.manhattanLength() < QApplication.startDragDistance():
                return
            scene.begin_move(self, event.buttonDownScenePos(Qt.LeftButton))
        scene.update_move(event.scenePos())

    def mouseReleaseEvent(self, event):
        if self.scene().is_moving():
            self.scene().finish_move()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        scene = self.scene()
        if not self.isSelected():
            scene.select(self)
        menu = QMenu()
        actions = {
            menu.addAction("子トピックを追加 (Tab)"): lambda: scene.add_subtopic(self),
            menu.addAction("兄弟トピックを追加 (Enter)"): lambda: scene.add_sibling(self),
            menu.addAction("ラベルを編集… (F2)"): self.edit_label,
        }
        if self.up is not None and self.subtopics:
            text = "枝を開く" if self.collapsed else "枝を折りたたむ"
            act = menu.addAction(f"{text} (Ctrl+/)")
            actions[act] = lambda: scene.toggle(self)
        if self.up is not None:
            menu.addSeparator()
            actions[menu.addAction("削除 (Delete)")] = scene.delete_selected
        chosen = menu.exec(event.screenPos())
        if chosen is not None:
            actions[chosen]()

    def to_dict(self) -> dict:
        data: dict = {"id": self.id, "text": self.text}
        if self.up is not None and self.up.up is None:
            data["side"] = self.side
            data["color"] = self.color
        if self.collapsed:
            data["collapsed"] = True
        if self.subtopics:
            data["children"] = [t.to_dict() for t in self.subtopics]
        return data


class TopicButton(QGraphicsItem):
    """Small round button at the end of a topic.

    Adds the first subtopic, or folds and unfolds the ones there are. While
    folded it stays visible and shows how many topics are hidden.
    """

    def __init__(self, topic: Topic):
        super().__init__(topic)
        self.topic = topic
        self._hover = False
        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setCursor(Qt.PointingHandCursor)
        self.setVisible(False)

    def refresh(self):
        """Update place, text and visibility after something changed."""
        topic = self.topic
        direction = topic.direction()
        x = topic.width if direction > 0 else 0.0
        self.setPos(x + direction * (BUTTON_RADIUS + 3), topic._line_y())
        active = (topic._hover or topic.isSelected()) and not topic._editing
        # Everything hangs off the center, so it cannot be folded.
        folds = bool(topic.subtopics) and topic.up is not None
        adds = not topic.subtopics
        topic.prepareGeometryChange()  # its shape includes the way to here
        self.setVisible(topic.collapsed or (active and (folds or adds)))
        if topic.collapsed:
            self.setToolTip("枝を開く")
        else:
            self.setToolTip("枝を折りたたむ" if folds else "子トピックを追加")
        self.update()

    def boundingRect(self) -> QRectF:
        r = BUTTON_RADIUS + 2
        return QRectF(-r, -r, 2 * r, 2 * r)

    def paint(self, painter: QPainter, option, widget=None):
        c = colors.current()
        line, _ = self.topic.branch_colors()
        if self.topic.up is None:
            line = c.center_fill
        painter.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(line)
        painter.setPen(QPen(color, 1.6))
        solid = self._hover or self.topic.collapsed
        painter.setBrush(color if solid else QColor(c.canvas))
        r = BUTTON_RADIUS
        painter.drawEllipse(QPointF(0, 0), r, r)
        ink = QColor(c.canvas) if solid else color
        if self.topic.collapsed:
            count = sum(1 for _ in self.topic.walk()) - 1
            font = QFont()
            font.setPixelSize(10 if count < 100 else 8)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(ink)
            painter.drawText(QRectF(-r, -r, 2 * r, 2 * r), Qt.AlignCenter, str(count))
            return
        painter.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(-3.5, 0), QPointF(3.5, 0))
        if not self.topic.subtopics:
            painter.drawLine(QPointF(0, -3.5), QPointF(0, 3.5))

    def hoverEnterEvent(self, event):
        self._hover = True
        self.update()

    def hoverLeaveEvent(self, event):
        self._hover = False
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def mouseDoubleClickEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()
        if not self.boundingRect().contains(event.pos()):
            return
        scene = self.scene()
        if self.topic.subtopics:
            scene.toggle(self.topic)
        else:
            scene.add_subtopic(self.topic)


class TopicLink(QGraphicsItem):
    """The curve from a topic up to the one it belongs to."""

    def __init__(self, topic: Topic):
        super().__init__()
        self.topic = topic
        self._path = QPainterPath()
        self.setZValue(0)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def adjust(self):
        self.prepareGeometryChange()
        self._path = _curve(
            self.topic.up.outer_end(self.topic.direction()), self.topic.inner_end()
        )

    def boundingRect(self) -> QRectF:
        return self._path.boundingRect().adjusted(-3, -3, 3, 3)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing, True)
        line, _ = self.topic.branch_colors()
        width = 3.0 if self.topic.depth() == 1 else 2.0
        painter.setPen(QPen(QColor(line), width, Qt.SolidLine, Qt.RoundCap))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self._path)


class DropMark(QGraphicsItem):
    """Shows where a dragged topic would be inserted."""

    def __init__(self):
        super().__init__()
        self._path = QPainterPath()
        self._slot = QRectF()
        self.setZValue(5)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setVisible(False)

    def show_at(self, start: QPointF, end: QPointF, direction: int):
        self.prepareGeometryChange()
        self._path = _curve(start, end)
        width, height = 48.0, 12.0
        left = end.x() if direction > 0 else end.x() - width
        self._slot = QRectF(left, end.y() - height / 2, width, height)
        self.setVisible(True)

    def boundingRect(self) -> QRectF:
        return self._path.boundingRect().united(self._slot).adjusted(-3, -3, 3, 3)

    def paint(self, painter: QPainter, option, widget=None):
        color = QColor(colors.current().selection)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(QPen(color, 2.0, Qt.DashLine, Qt.RoundCap))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self._path)
        color.setAlpha(110)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(self._slot, 6, 6)


def _curve(start: QPointF, end: QPointF) -> QPainterPath:
    middle = (start.x() + end.x()) / 2
    path = QPainterPath(start)
    path.cubicTo(QPointF(middle, start.y()), QPointF(middle, end.y()), end)
    return path

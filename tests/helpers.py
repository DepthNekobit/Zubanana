"""Input the way a user gives it, and short descriptions of a mind map."""

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QInputMethodEvent, QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def key(view, code, modifiers=Qt.NoModifier):
    QTest.keyClick(view, code, modifiers)
    QApplication.processEvents()


def type_text(view, text):
    """Key presses that carry text, for any script."""
    for char in text:
        QApplication.sendEvent(view, QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, char))
    QApplication.processEvents()


def compose(view, preedit="", commit=""):
    """One step of an IME: text being converted, or the text decided on."""
    event = QInputMethodEvent(preedit, [])
    event.setCommitString(commit)
    QApplication.sendEvent(view, event)
    QApplication.processEvents()


def click(view, scene_pos, modifiers=Qt.NoModifier):
    QTest.mouseClick(view.viewport(), Qt.LeftButton, modifiers, view.mapFromScene(scene_pos))
    QApplication.processEvents()


def double_click(view, scene_pos):
    pos = view.mapFromScene(scene_pos)
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, pos)
    QTest.mouseDClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, pos)
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, Qt.NoModifier, pos)
    QApplication.processEvents()


def drag(view, start, end, release=True):
    """Drag with the left button; ``start`` and ``end`` are scene positions."""
    port = view.viewport()
    a, b = view.mapFromScene(start), view.mapFromScene(end)
    QTest.mousePress(port, Qt.LeftButton, Qt.NoModifier, a)
    for pos in (a + QPoint(4, 4), a + QPoint(14, 10), a + (b - a) / 2, b):
        move = QMouseEvent(
            QEvent.MouseMove,
            QPointF(pos),
            QPointF(port.mapToGlobal(pos)),
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(port, move)
    if release:
        QTest.mouseRelease(port, Qt.LeftButton, Qt.NoModifier, b)
    QApplication.processEvents()


def outline(topic):
    """A branch as nested lists: ``["plan", "a", ["b", "b1"]]``."""
    if not topic.subtopics:
        return topic.text
    return [topic.text] + [outline(t) for t in topic.subtopics]


def topic(scene, text):
    return next(t for t in scene.nodes() if t.text == text)

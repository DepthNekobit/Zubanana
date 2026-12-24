"""Typing on the canvas: items with a label, also through a Japanese IME."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QInputMethodEvent, QTextCursor, QTextOption
from PySide6.QtWidgets import QGraphicsItem, QGraphicsTextItem

from .. import colors


class LabelEditor(QGraphicsTextItem):
    """On-canvas text editor shown while an item's label is being edited."""

    def __init__(self, node: LabelItem):
        super().__init__(node)
        self.node = node
        self.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.setDefaultTextColor(node.label_color())
        self.setFont(node.label_font())
        self.setZValue(30)
        option = QTextOption(node.label_alignment())
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.document().setDefaultTextOption(option)
        self.document().contentsChanged.connect(node.editor_changed)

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

    def inputMethodEvent(self, event):
        super().inputMethodEvent(event)
        self.node.editor_changed()  # composed text is not in the document yet

    def preedit(self) -> str:
        """Text that is still being composed in an IME."""
        layout = self.textCursor().block().layout()
        return layout.preeditAreaText() if layout is not None else ""

    def accept_preedit(self):
        """Keep text that is still being composed in an IME.

        It is not part of the document yet, and Windows only delivers it once
        the editor is already closed.
        """
        composing = self.preedit()
        if composing:
            event = QInputMethodEvent()
            event.setCommitString(composing)
            self.scene().sendEvent(self, event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.node.commit_edit()


class LabelItem(QGraphicsItem):
    """Something with a label that can be edited in place.

    Subclasses draw it and its label (while ``_editing`` is off).
    """

    def __init__(self):
        super().__init__()
        self.text = ""
        self.width = 0.0
        self.height = 0.0
        self._editor: LabelEditor | None = None
        self._editing = False
        # An IME composition was started on the item itself (see inputMethodEvent).
        self._composing = False
        self._preedit = ""
        self._closing = False
        self._hover = False

        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        # Focusable + input methods: lets an IME start typing on the item.
        self.setFlag(QGraphicsItem.ItemIsFocusable, True)
        self.setFlag(QGraphicsItem.ItemAcceptsInputMethod, True)
        self.setAcceptHoverEvents(True)

    # -- for subclasses -----------------------------------------------------
    def label_font(self) -> QFont:
        font = QFont()
        font.setPointSize(10)
        return font

    def label_color(self) -> QColor:
        return QColor(colors.current().node_text)

    def label_alignment(self) -> Qt.AlignmentFlag:
        return Qt.AlignCenter

    def _text_rect(self) -> QRectF:
        """Inner area available for the label."""
        return QRectF(0, 0, self.width, self.height)

    def label_changed(self):
        """The label has its final text again, after editing or cancelling."""
        self.update()

    def editor_changed(self):
        """Something was typed into the open editor."""

    def editor_key(self, event) -> bool:
        """Handle a key instead of the open editor; True if that was done."""
        return False

    # -- editing ------------------------------------------------------------
    def mouseDoubleClickEvent(self, event):
        self.edit_label()
        event.accept()

    def edit_label(self, initial: str | None = None):
        """Start on-canvas (inline) editing of this node's label.

        If ``initial`` is given, editing starts with that text and the cursor
        placed at the end (used when the user just starts typing on a node).
        Otherwise the current label is shown fully selected.
        """
        if self._editing:
            return
        self._editing = True
        self._editor = LabelEditor(self)
        self._editor.setPlainText(initial if initial is not None else self.text)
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
                self.scene().single_selected_item() is not self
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
        """Lay the editor over the label."""
        if self._editor is None:
            return
        self._editor.setTextWidth(self.width - 8)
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
        changed = text != self.text
        self.text = text
        self.label_changed()
        if self.scene():
            if changed:
                self.scene().mark_changed()
            self.scene().commit_history()

    def cancel_edit(self):
        if not self._editing:
            return
        self._teardown_editor()
        self.label_changed()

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

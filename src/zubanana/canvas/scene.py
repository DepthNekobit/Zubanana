"""What every kind of document on the canvas has in common."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGraphicsScene

from .. import colors
from .history import History
from .label import LabelItem


class CanvasScene(QGraphicsScene):
    """Base of the document scenes: unsaved changes, undo and label editing.

    Subclasses hold the content (``to_dict`` / ``load_dict`` / ``clear_all``)
    and create ``self.history`` once they are ready to be saved.
    """

    # Name of the document type in project files.
    kind = ""
    # Whether shapes from the palette can be dropped here.
    accepts_shapes = False
    # Whether the Tab key does something here instead of moving the focus.
    uses_tab_key = False

    history: History

    # There are unsaved changes now, or no longer.
    dirtyChanged = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(-4000, -4000, 8000, 8000)
        self._editing_node: LabelItem | None = None
        self._clipboard = None
        self._dirty = False
        self.selectionChanged.connect(self.sync_input_focus)

    def drawBackground(self, painter: QPainter, rect: QRectF):
        painter.fillRect(rect, QColor(colors.current().canvas))

    # -- for subclasses -----------------------------------------------------
    def nodes(self) -> list:
        raise NotImplementedError

    def is_background(self, item) -> bool:
        """Whether a click on ``item`` (or None) counts as one on the canvas."""
        return item is None

    def handle_key(self, event) -> bool:
        """Handle a key pressed on the canvas; True if that was done."""
        return False

    def content_rect(self) -> QRectF:
        """The area to export or to fit into the window."""
        return self.itemsBoundingRect()

    # -- state --------------------------------------------------------------
    def commit_history(self):
        self.history.commit()

    def reset_history(self):
        self.history.reset()

    def mark_changed(self):
        self._set_dirty(True)

    def is_dirty(self) -> bool:
        return self._dirty

    def set_clean(self):
        self._set_dirty(False)

    def _set_dirty(self, dirty: bool):
        if dirty != self._dirty:
            self._dirty = dirty
            self.dirtyChanged.emit(dirty)

    # -- labels -------------------------------------------------------------
    def finish_active_edit(self):
        """Commit any in-progress inline label edit (e.g. on click-away)."""
        if self._editing_node is not None:
            self._editing_node.commit_edit()

    def single_selected_item(self) -> LabelItem | None:
        """The item whose label is meant when the user just starts typing."""
        items = [it for it in self.selectedItems() if isinstance(it, LabelItem)]
        return items[0] if len(items) == 1 else None

    def sync_input_focus(self):
        """Give keyboard focus to the single selected item.

        Qt only enables the IME while the focused item accepts input methods,
        so without this, typing on a selected item bypasses Japanese input.
        """
        if self._editing_node is not None or not self.hasFocus():
            return
        self.setFocusItem(self.single_selected_item())

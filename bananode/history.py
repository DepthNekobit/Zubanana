"""Snapshot-based undo/redo.

Rather than modelling every operation as a command, the whole scene is
serialised (via ``scene.to_dict``) at each action boundary. Undo/redo simply
restore a previous snapshot with ``scene.load_dict``. This is simple, uniform
across all current and future operations, and plenty fast for hand-drawn
flowcharts.
"""

from __future__ import annotations

import copy


class History:
    def __init__(self, scene):
        self.scene = scene
        self._undo: list[dict] = []
        self._redo: list[dict] = []
        self._baseline = scene.to_dict()
        self._suspended = False

    def reset(self, snapshot: dict | None = None):
        """Forget history and adopt the current (or given) state as baseline."""
        self._undo.clear()
        self._redo.clear()
        self._baseline = copy.deepcopy(snapshot) if snapshot else self.scene.to_dict()

    def commit(self):
        """Record a new undo step if the scene changed since the last commit."""
        if self._suspended:
            return
        current = self.scene.to_dict()
        if current == self._baseline:
            return
        self._undo.append(self._baseline)
        self._baseline = current
        self._redo.clear()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self):
        if not self._undo:
            return
        self._redo.append(self._baseline)
        self._baseline = self._undo.pop()
        self._restore(self._baseline)

    def redo(self):
        if not self._redo:
            return
        self._undo.append(self._baseline)
        self._baseline = self._redo.pop()
        self._restore(self._baseline)

    def _restore(self, snapshot: dict):
        self._suspended = True
        try:
            self.scene.load_dict(copy.deepcopy(snapshot))
            # load_dict() marks the scene clean (it is also used to open files),
            # but an undone/redone state is not what is on disk.
            self.scene.mark_changed()
        finally:
            self._suspended = False

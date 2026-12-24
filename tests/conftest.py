"""Shared fixtures. Everything runs without a display (Qt's offscreen platform)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QSettings
from PySide6.QtWidgets import QApplication

from zubanana.ui import mainwindow
from zubanana.ui.theme import apply_theme


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_dialogs(monkeypatch):
    """A dialog nobody expects would wait for an answer forever: fail instead."""

    def unexpected(*args):
        raise AssertionError(f"unexpected dialog: {args[1:]}")

    for name in ("question", "critical", "information", "about"):
        monkeypatch.setattr(mainwindow.QMessageBox, name, unexpected)
    for name in ("getOpenFileName", "getSaveFileName"):
        monkeypatch.setattr(mainwindow.QFileDialog, name, unexpected)


@pytest.fixture
def window(app, tmp_path):
    """The main window with an empty flowchart and settings of its own."""
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "settings"))
    apply_theme(app, False)
    win = mainwindow.MainWindow()
    win.show()
    win.activateWindow()
    win.view.setFocus()
    app.processEvents()
    yield win
    win.scene.finish_active_edit()
    for scene in win._scenes.values():
        scene.set_clean()  # no question about unsaved changes
    win.close()
    win.deleteLater()
    QCoreApplication.sendPostedEvents(win, QEvent.DeferredDelete)


@pytest.fixture
def flow(window):
    """The flowchart scene, empty."""
    return window.scene


@pytest.fixture
def mind(window, app):
    """The mind map scene, with only the central topic."""
    window.new_project("mindmap")
    app.processEvents()
    return window.scene

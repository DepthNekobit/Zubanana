"""The main window: files, export, palette, dark mode and help."""

import json

import pytest
from helpers import key, topic, type_text
from PySide6.QtCore import QLibraryInfo, QMimeData, QPoint, QPointF, Qt, QTranslator
from PySide6.QtGui import QAction, QDropEvent, QFontMetricsF, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QGraphicsRectItem, QToolButton

from zubanana import __version__, colors, io
from zubanana.canvas.view import NODE_MIME
from zubanana.ui import mainwindow
from zubanana.ui.theme import app_icon, saved_dark_mode


@pytest.fixture
def chart(flow):
    a = flow.add_node("terminal", QPointF(0, 0), center=True, text="開始")
    b = flow.add_node("decision", QPointF(0, 160), center=True, text="正常?")
    flow.add_edge(a, b, "Yes")
    flow.commit_history()
    return flow


@pytest.fixture
def dialogs(monkeypatch):
    """Answers for the dialogs; ``errors`` collects the messages shown."""

    class Dialogs:
        path = ""
        errors: list[str] = []

    answers = Dialogs()
    answers.errors = []
    box, files = mainwindow.QMessageBox, mainwindow.QFileDialog
    monkeypatch.setattr(box, "question", lambda *a: box.Discard)
    monkeypatch.setattr(box, "critical", lambda *a: answers.errors.append(a[2]))
    monkeypatch.setattr(files, "getOpenFileName", lambda *a: (answers.path, ""))
    monkeypatch.setattr(files, "getSaveFileName", lambda *a: (answers.path, ""))
    return answers


# -- files --------------------------------------------------------------------
def test_flowchart_survives_save_and_open(window, chart, dialogs, tmp_path):
    saved, dialogs.path = chart.to_dict(), str(tmp_path / "chart")
    assert window.save_project()
    assert not chart.is_dirty()
    file = tmp_path / "chart.lbproj"
    assert "kind" not in json.loads(file.read_text(encoding="utf-8"))
    window.new_project()
    assert not window.scene.nodes()
    dialogs.path = str(file)
    window.open_project()
    assert window.scene.to_dict() == saved
    assert window.windowTitle().startswith("chart.lbproj")


def test_opening_a_file_switches_the_type_of_document(window, chart, dialogs, tmp_path):
    dialogs.path = str(tmp_path / "chart.lbproj")
    window.save_project()
    window.new_project("mindmap")
    type_text(window.view, "企画")
    key(window.view, Qt.Key_Return)
    mind_file = str(tmp_path / "mind.lbproj")
    io.save_project(window.scene, mind_file)
    assert io.project_kind(mind_file) == "mindmap"

    window.open_project()
    assert window.scene.kind == "flowchart" and len(window.scene.nodes()) == 2
    dialogs.path = mind_file
    window.open_project()
    assert window.scene.kind == "mindmap" and topic(window.scene, "企画")


@pytest.mark.parametrize(
    "content", ["not json", '{"kind": "mindmap"}', '{"kind": "from the future"}']
)
def test_a_file_that_cannot_be_read_changes_nothing(window, chart, dialogs, tmp_path, content):
    before = chart.to_dict()
    bad = tmp_path / "bad.lbproj"
    bad.write_text(content, encoding="utf-8")
    dialogs.path = str(bad)
    window.open_project()
    assert len(dialogs.errors) == 1
    assert window.scene is chart and chart.to_dict() == before
    assert window.current_path is None


# -- export -------------------------------------------------------------------
@pytest.mark.parametrize("name", ["png", "pdf", "svg"])
@pytest.mark.parametrize("kind", ["flowchart", "mindmap"])
def test_export(window, chart, tmp_path, kind, name):
    if kind == "mindmap":
        chart.set_clean()
        window.new_project(kind)
    export = getattr(io, f"export_{name}")
    file = tmp_path / f"out.{name}"
    assert export(window.scene, str(file)) and file.stat().st_size > 0
    assert not export(window.scene, str(tmp_path / "missing" / f"out.{name}"))


@pytest.mark.parametrize("name", ["png", "pdf", "svg"])
def test_exported_text_fits_its_shape_like_on_screen(chart, tmp_path, name):
    class Probe(QGraphicsRectItem):
        def paint(self, painter, option, widget=None):
            font = chart.nodes()[0].label_font()
            heights.append(QFontMetricsF(font, painter.device()).height())
            heights.append(QFontMetricsF(font).height())

    heights = []
    chart.addItem(Probe(0, 0, 10, 10))
    assert getattr(io, f"export_{name}")(chart, str(tmp_path / f"out.{name}"))
    exported, on_screen = heights
    assert exported == pytest.approx(on_screen, rel=0.05)


def test_export_includes_text_still_being_typed(chart, tmp_path):
    node = chart.nodes()[0]
    node.edit_label()
    node._editor.setPlainText("入力中")
    assert io.export_png(chart, str(tmp_path / "out.png"))
    assert node.text == "入力中" and not node._editing


# -- palette and theme --------------------------------------------------------
def test_shape_dropped_from_the_palette_lands_under_the_cursor(window, flow):
    data, spot = QMimeData(), QPoint(300, 200)
    data.setData(NODE_MIME, b"database")
    window.view.dropEvent(
        QDropEvent(QPointF(spot), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    )
    node = flow.single_selected_item()
    offset = node.center_scene() - window.view.mapToScene(spot)
    assert node.node_type == "database"
    assert max(abs(offset.x()), abs(offset.y())) <= 11  # half a grid step
    assert flow.default_type() == "process", "dragging does not pick the shape"


def test_palette_follows_the_type_of_document(app, window):
    def shown():
        app.processEvents()
        buttons = window.findChildren(QToolButton)
        return {b.defaultAction().data() for b in buttons if b.defaultAction() and b.isVisible()}

    assert "decision" in shown()
    window.new_project("mindmap")
    assert shown() == {"child", "sibling", "fold", "balance"}


def test_dark_mode_is_remembered_and_never_exported(window, chart, tmp_path):
    assert not colors.current().dark, "light by default"
    window._dark_action.setChecked(True)
    assert colors.current().dark and saved_dark_mode()
    png = str(tmp_path / "dark.png")
    assert io.export_png(chart, png)
    assert QImage(png).pixelColor(2, 2).lightness() > 230
    assert colors.current().dark
    window._dark_action.setChecked(False)
    assert not colors.current().dark and not saved_dark_mode()


# -- what comes with the program ----------------------------------------------
def test_icon_is_drawn(app):
    image = app_icon().pixmap(32, 32).toImage()
    assert image.pixelColor(16, 28).alpha() == 255


def test_about_names_the_licenses(window, monkeypatch):
    shown = []
    monkeypatch.setattr(mainwindow.QMessageBox, "about", lambda *a: shown.append(a[2]))
    window._show_about()
    for part in (__version__, "MIT License", "LGPL", "Qt", "THIRD_PARTY_NOTICES"):
        assert part in shown[0]


def test_japanese_texts_of_qt_are_available(app):
    path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    assert QTranslator().load("qtbase_ja", path)


# -- view ---------------------------------------------------------------------
def off_center(window):
    """How far the middle of the diagram is from the middle of the canvas."""
    view = window.view
    shown = view.mapFromScene(window.scene.content_rect()).boundingRect().center()
    return (shown - view.viewport().rect().center()).manhattanLength()


@pytest.mark.parametrize("corner", ["topLeft", "center", "bottomRight"])
def test_whole_diagram_is_centered_wherever_the_mouse_is(window, chart, corner):
    view = window.view
    QTest.mouseMove(view.viewport(), getattr(view.viewport().rect(), corner)())
    view.setAttribute(Qt.WA_UnderMouse)  # not set by itself without a display
    view.viewport().setAttribute(Qt.WA_UnderMouse)
    for zoom in (view.zoom_in, view.zoom_out):
        zoom()
        view.fit_all()
        assert off_center(window) <= 4
        assert view.transform().m11() == pytest.approx(1.0)


def test_automatic_layout_shows_the_result(window, chart):
    window.view.centerOn(3000, 3000)
    window._arrange_action.trigger()
    assert off_center(window) <= 4


def test_title_marks_unsaved_changes(window, chart, dialogs, tmp_path):
    assert window.isWindowModified()
    dialogs.path = str(tmp_path / "chart.lbproj")
    window.save_project()
    assert not window.isWindowModified() and "[*]" in window.windowTitle()
    node = chart.nodes()[0]
    node.edit_label()
    node.commit_edit()
    assert not window.isWindowModified(), "same text as before"
    chart.add_node("process", QPointF(300, 300))
    assert window.isWindowModified()
    window.new_project("mindmap")
    assert not window.isWindowModified()


def test_every_shortcut_is_a_key_combination(window):
    shortcuts = {a.text(): a.shortcut().toString() for a in window.findChildren(QAction)}
    assert shortcuts["終了"] == "Ctrl+Q"
    used = [s for s in shortcuts.values() if s]
    assert len(used) == len(set(used))

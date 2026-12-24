"""Headless smoke test: build charts, exercise interactions, export everything.

Run with:  QT_QPA_PLATFORM=offscreen python3 scripts/verify_headless.py
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QDropEvent, QImage, QInputMethodEvent, QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from bananode import colors, io  # noqa: E402
from bananode.constants import NODE_TYPES  # noqa: E402
from bananode.mainwindow import MainWindow  # noqa: E402
from bananode.routing import SIDES  # noqa: E402
from bananode.theme import saved_dark_mode  # noqa: E402
from bananode.view import NODE_MIME  # noqa: E402

OUT = os.environ.get("VERIFY_OUT", "/tmp/bananode_verify")
os.makedirs(OUT, exist_ok=True)
# Keep the user's own settings out of it.
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, OUT)


def main():
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    scene = win.scene

    # 1. Create a small flowchart programmatically.
    start = scene.add_node("terminal", QPointF(0, 0), center=True, text="開始")
    read = scene.add_node("process", QPointF(0, 120), center=True, text="データ読込")
    check = scene.add_node("decision", QPointF(0, 260), center=True, text="正常?")
    ok = scene.add_node("io", QPointF(-180, 420), center=True, text="結果出力")
    end = scene.add_node("terminal", QPointF(180, 420), center=True, text="終了")

    scene.add_edge(start, read)
    scene.add_edge(read, check)
    scene.add_edge(check, ok, "Yes")
    scene.add_edge(check, end, "No")
    scene.add_edge(ok, end)

    assert len(scene.nodes()) == 5, "node count"
    assert len(scene.edges()) == 5, "edge count"

    # 2. Exercise the "drag connect, drop on empty -> new node" path.
    scene.begin_connection(start, start.center_scene())
    scene.update_connection(QPointF(400, 400))
    scene.finish_connection(QPointF(400, 400))
    assert len(scene.nodes()) == 6, "drop-on-empty should create a node"
    assert len(scene.edges()) == 6, "drop-on-empty should create an edge"

    # 3. Duplicate-edge guard.
    before = len(scene.edges())
    scene.add_edge(start, read)
    assert len(scene.edges()) == before, "duplicate edge must be ignored"

    # 4. Boundary routing sanity: endpoints must lie on/inside node bounds.
    for edge in scene.edges():
        edge.adjust()
        assert edge._path.length() > 0, "edge path has length"

    # 5. Save / load roundtrip.
    proj = os.path.join(OUT, "sample.lbproj")
    io.save_project(scene, proj)
    io.load_project(scene, proj)
    assert len(scene.nodes()) == 6, "nodes after reload"
    assert len(scene.edges()) == 6, "edges after reload"
    texts = sorted(n.text for n in scene.nodes())
    assert "開始" in texts and "正常?" in texts, "labels preserved"

    # 6. Exports.
    png = os.path.join(OUT, "chart.png")
    pdf = os.path.join(OUT, "chart.pdf")
    svg = os.path.join(OUT, "chart.svg")
    assert io.export_png(scene, png, scale=2.0), "png export"
    assert io.export_pdf(scene, pdf), "pdf export"
    assert io.export_svg(scene, svg), "svg export"
    for path in (png, pdf, svg):
        assert os.path.getsize(path) > 0, f"non-empty {path}"

    # 6b. Failed exports (unwritable path) must report False, not succeed silently.
    bad = "/no/such/dir/should_not_exist/chart"
    assert io.export_svg(scene, bad + ".svg") is False, "svg export must report failure"
    assert io.export_pdf(scene, bad + ".pdf") is False, "pdf export must report failure"

    # 6c. IO edges must attach to the parallelogram outline, not the bounding box.
    io_node = scene.add_node("io", QPointF(600, 600), text="判定")
    io_node.setPos(QPointF(600, 600))
    center = io_node.center_scene()
    left_point = io_node.boundary_point(QPointF(center.x() - 1000, center.y()))
    inset = left_point.x() - io_node.pos().x()  # distance from node's left bbox edge
    expected = io_node.width * 0.09  # slanted outline at mid-height
    assert abs(inset - expected) < 1.5, f"io boundary inset {inset} != {expected}"
    scene.remove_node(io_node)

    # 7. Delete propagation: removing a node removes its edges.
    #    (fetch a fresh reference: reload above replaced the C++ objects)
    victim = next(n for n in scene.nodes() if n.text == "正常?")
    edges_before = len(scene.edges())
    scene.remove_node(victim)
    assert len(scene.edges()) < edges_before, "removing a node drops its edges"
    for edge in scene.edges():
        assert edge.source is not victim and edge.dest is not victim

    # 8. Inline label editing: begin -> type -> commit / cancel / click-away.
    n = scene.add_node("process", QPointF(-400, -400), center=True, text="旧")
    n.edit_label()
    assert n._editing and scene._editing_node is n, "edit mode active"
    n._editor.setPlainText("新ラベル")
    n.commit_edit()
    assert not n._editing and scene._editing_node is None, "edit mode cleared"
    assert n._editor is None and n.text == "新ラベル", "commit stored text"

    n.edit_label()
    n._editor.setPlainText("捨てる")
    n.cancel_edit()
    assert n.text == "新ラベル", "cancel discards edit"

    n.edit_label()
    n._editor.setPlainText("確定テキスト")
    scene.finish_active_edit()  # e.g. click-away / save
    assert n.text == "確定テキスト", "finish_active_edit commits"

    # rendering while editing must not crash
    n.edit_label()
    assert io.export_png(scene, os.path.join(OUT, "editing.png")), "render while editing"
    assert not n._editing, "export committed the pending edit"
    scene.remove_node(n)

    # 9. Edge labels persist through save/load.
    labeled = scene.add_node("decision", QPointF(-400, 0), center=True, text="?")
    tgt = scene.add_node("terminal", QPointF(-400, 160), center=True, text="END")
    edge = scene.add_edge(labeled, tgt, "Yes")
    assert edge.to_dict()["label"] == "Yes"
    proj2 = os.path.join(OUT, "labels.lbproj")
    io.save_project(scene, proj2)
    io.load_project(scene, proj2)
    assert any(e.label == "Yes" for e in scene.edges()), "edge label survives reload"

    # 10. Undo / redo over a fresh scene.
    scene.clear_all()
    scene.reset_history()
    a = scene.add_node("process", QPointF(0, 0), center=True, text="A")
    scene.commit_history()  # 1 node
    b = scene.add_node("process", QPointF(0, 150), center=True, text="B")
    scene.add_edge(a, b)
    scene.commit_history()  # 2 nodes + edge
    assert len(scene.nodes()) == 2 and len(scene.edges()) == 1
    scene.history.undo()  # back to 1 node
    assert len(scene.nodes()) == 1 and len(scene.edges()) == 0, "undo removed node+edge"
    scene.history.undo()  # back to empty
    assert len(scene.nodes()) == 0, "undo removed first node"
    scene.history.redo()  # 1 node again
    assert len(scene.nodes()) == 1, "redo restored node"
    scene.history.redo()  # 2 nodes + edge
    assert len(scene.nodes()) == 2 and len(scene.edges()) == 1, "redo restored all"

    # 10b. Undo / redo must keep the unsaved-changes flag, otherwise closing the
    #      window skips the save prompt and the work is lost.
    scene.set_clean()
    scene.history.undo()
    assert scene.is_dirty(), "undo leaves unsaved changes"
    scene.set_clean()
    scene.history.redo()
    assert scene.is_dirty(), "redo leaves unsaved changes"

    # 11. Copy / paste (with an internal edge) and duplicate.
    for n in scene.nodes():
        n.setSelected(True)
    before = len(scene.nodes())
    pasted = scene.paste_data(scene.copy_selection())
    assert len(scene.nodes()) == before + 2, "paste added 2 nodes"
    assert len(scene.edges()) == 2, "paste copied the internal edge"
    assert all(p.isSelected() for p in pasted), "pasted nodes are selected"
    # pasted node ids are fresh
    assert len({n.id for n in scene.nodes()}) == len(scene.nodes()), "unique ids"

    # 12. Edge line styles: orthogonal default, switchable, persisted.
    e = scene.edges()[0]
    assert e.style == "orthogonal", "default style is orthogonal (カクカク)"
    for style in ("straight", "curved", "orthogonal"):
        e.set_style(style)
        e.adjust()
        assert e.style == style and e._path.length() > 0, f"style {style} renders"
    e.set_style("curved")
    proj3 = os.path.join(OUT, "styles.lbproj")
    io.save_project(scene, proj3)
    io.load_project(scene, proj3)
    assert any(x.style == "curved" for x in scene.edges()), "edge style survives reload"

    # 13. Auto layout arranges connected nodes into top-down layers.
    scene.clear_all()
    scene.reset_history()
    s0 = scene.add_node("terminal", QPointF(300, 5), center=True, text="開始")
    s1 = scene.add_node("process", QPointF(-100, -50), center=True, text="処理")
    s2 = scene.add_node("decision", QPointF(500, 400), center=True, text="判定")
    scene.add_edge(s0, s1)
    scene.add_edge(s1, s2)
    scene.auto_layout()
    ys = [s0.pos().y(), s1.pos().y(), s2.pos().y()]
    assert ys[0] < ys[1] < ys[2], f"auto_layout should stack by depth, got {ys}"

    # 14. A loop must not pull later steps out of order, and the arrow leading
    #     back has to run beside the nodes instead of behind them.
    scene.clear_all()
    scene.reset_history()
    a, b, c, d = (
        scene.add_node("process", QPointF(0, i * 20), text=t) for i, t in enumerate("ABCD")
    )
    scene.add_edge(a, b)
    scene.add_edge(b, c)
    back = scene.add_edge(c, a, "retry")
    scene.add_edge(c, d)
    scene.commit_history()
    scene.auto_layout()
    ys = [n.pos().y() for n in (a, b, c, d)]
    assert ys == sorted(set(ys)), f"loop broke the layout order: {ys}"
    assert back.in_loop and not back.shape().intersects(b.sceneBoundingRect()), "loop hidden"
    b.setPos(QPointF(b.pos().x() + 60, b.pos().y()))
    assert not back.shape().intersects(b.sceneBoundingRect()), "loop follows moved nodes"
    scene.commit_history()
    scene.history.undo()  # restores through load_dict
    assert sum(e.in_loop for e in scene.edges()) == 3, "loops known after reload"
    first = next(n for n in scene.nodes() if n.text == "B")
    scene.remove_node(first)
    assert not any(e.in_loop for e in scene.edges()), "loop is gone with its node"

    # 15. An IME can start typing on a selected node (Japanese input).
    win.show()
    win.activateWindow()
    win.view.setFocus()
    app.processEvents()
    node = scene.add_node("process", QPointF(0, 0), text="旧")
    scene.clearSelection()
    node.setSelected(True)
    assert win.view.testAttribute(Qt.WA_InputMethodEnabled), "IME enabled on selection"
    for preedit, commit in (("か", ""), ("かんじ", ""), ("", "漢字")):
        event = QInputMethodEvent(preedit, [])
        event.setCommitString(commit)
        app.sendEvent(win.view, event)
    app.processEvents()
    assert node._editing and node._editor.hasFocus(), "editor takes over after composing"
    node.commit_edit()
    assert node.text == "漢字", f"IME text was {node.text!r}"
    assert scene.focusItem() is node, "ready to type again"

    # Closing the editor mid-composition keeps what was typed, both when the
    # composition began on the node and when it began in the open editor.
    for text, open_editor in (("途中", False), ("編集中", True)):
        if open_editor:
            node.edit_label()
        app.sendEvent(win.view, QInputMethodEvent(text, []))
        scene.finish_active_edit()
        app.processEvents()
        assert node.text == text and not node._editing, f"lost {text!r}: {node.text!r}"
    scene.clearSelection()
    assert not win.view.testAttribute(Qt.WA_InputMethodEnabled), "IME off without selection"

    # 16. Arrows run top to bottom: a branch comes out of the side of its node
    #     when the target is diagonally below, and enters the target at the top.
    scene.clear_all()
    scene.reset_history()
    cond = scene.add_node("decision", QPointF(0, 0), center=True, text="?")
    left = scene.add_node("process", QPointF(-200, 160), center=True, text="L")
    right = scene.add_node("process", QPointF(200, 160), center=True, text="R")
    end = scene.add_node("terminal", QPointF(0, 320), center=True, text="E")
    no = scene.add_edge(cond, left, "No")
    yes = scene.add_edge(cond, right, "Yes")
    merge = scene.add_edge(left, end)
    assert no._sides == ("left", "top"), f"lower left: {no._sides}"
    assert yes._sides == ("right", "top"), f"lower right: {yes._sides}"
    assert merge._sides == ("bottom", "top"), f"other nodes: {merge._sides}"
    assert no._tip == left.side_anchor("top"), "arrow ends at the top"
    copy = scene.add_node("process", left.pos() + QPointF(20, 20))
    assert no._sides == ("left", "top"), "a copy on top of the target changes nothing"
    scene.remove_node(copy)
    scene.remove_edge(yes)
    skip = scene.add_edge(cond, end)  # straight down, nothing in the way
    assert skip._sides == ("bottom", "top"), f"directly below: {skip._sides}"
    right.setPos(QPointF(-60, 140))  # now a node is
    assert skip._sides[0] in ("left", "right"), "goes round a node in the way"
    assert not skip.shape().intersects(right.sceneBoundingRect()), "arrow hidden"

    # 17. Sides and position set by hand win, survive reload and can be undone.
    scene.commit_history()
    before = scene.to_dict()
    no.set_sides("bottom", None)
    assert no._sides == ("bottom", "top"), "side set by hand"
    usual = no._route.base
    no.drag_bend(QPointF(0, usual + 20))
    assert abs(no.bend) >= 10, "line shifted by hand"
    scene.commit_history()
    after = scene.to_dict()
    scene.load_dict(after)
    assert scene.to_dict() == after, "adjustments survive reload"
    scene.history.undo()
    assert scene.to_dict() == before, "adjustments can be undone"
    scene.history.redo()
    no = next(e for e in scene.edges() if e.label == "No")
    no.setSelected(True)
    assert all(h.isVisible() for h in no._handles), "grips on the selected arrow"
    no.reset_adjustment()
    assert "from_side" not in no.to_dict() and no._sides[0] == "left", "back to automatic"

    # 18. Comments hang beside their step and are not part of the flow.
    scene.clear_all()
    scene.reset_history()
    cond = scene.add_node("decision", QPointF(0, 0), text="?")
    scene.add_edge(cond, scene.add_node("process", QPointF(0, 200)))
    note = scene.add_node("comment", QPointF(400, 0), text="memo")
    tie = scene.add_edge(cond, note)
    scene.auto_layout()
    assert tie._sides == ("right", "left"), f"comment side: {tie._sides}"
    assert note.pos().x() > cond.pos().x() + cond.width, "comment beside its step"
    assert abs(note.center_scene().y() - cond.center_scene().y()) <= 10, "level with it"
    scene.remove_node(note)
    # Every shape: a line ends on the outline on all four sides.
    for kind in NODE_TYPES:
        node = scene.add_node(kind, QPointF(1000, 1000))
        outline = node.mapToScene(node._shape_path())
        for side, (dx, dy) in SIDES.items():
            p, out = node.side_anchor(side), QPointF(dx, dy) * 4
            assert outline.contains(p - out) and not outline.contains(p + out), (
                f"{kind}: line does not meet the outline at the {side}"
            )
        scene.remove_node(node)

    # 19. A shape dragged from the palette lands where it is dropped.
    count = len(scene.nodes())
    data = QMimeData()
    data.setData(NODE_MIME, b"database")
    spot = QPoint(300, 200)
    win.view.dropEvent(
        QDropEvent(QPointF(spot), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    )
    assert len(scene.nodes()) == count + 1, "drop adds a node"
    dropped = scene.single_selected_node()
    offset = dropped.center_scene() - win.view.mapToScene(spot)
    assert dropped.node_type == "database", "drop keeps the shape"
    assert max(abs(offset.x()), abs(offset.y())) <= 11, f"dropped off by {offset}"
    assert scene.default_type() == "process", "dragging does not pick the shape"

    # 20. Dark mode: light by default, remembered, and exports stay light.
    assert not colors.current().dark, "light is the default"
    win._dark_action.setChecked(True)
    assert colors.current().dark and saved_dark_mode(), "dark mode on and remembered"
    dark_png = os.path.join(OUT, "dark.png")
    assert io.export_png(scene, dark_png), "export in dark mode"
    assert QImage(dark_png).pixelColor(2, 2).lightness() > 230, "exports stay light"
    assert colors.current().dark, "export leaves the theme alone"
    win._dark_action.setChecked(False)
    assert not colors.current().dark and not saved_dark_mode(), "back to light"

    # 21. Mind maps: a second type of document in the same window.
    def press(key, text="", modifiers=Qt.NoModifier):
        app.sendEvent(win.view, QKeyEvent(QEvent.KeyPress, key, modifiers, text))

    def outline(topic):
        return {topic.text: [outline(t) for t in topic.subtopics]}

    def topic(text):
        return next(t for t in mind.nodes() if t.text == text)

    scene.set_clean()
    win.new_project("mindmap")
    mind = win.scene
    assert mind.kind == "mindmap" and win.view.scene() is mind, "mind map shown"
    win.view.setFocus()
    for key, text in (
        (0, "plan"), (Qt.Key_Tab, "a"), (Qt.Key_Tab, "a1"), (Qt.Key_Return, ""),
        (Qt.Key_Return, "a2"), (Qt.Key_Return, ""), (Qt.Key_Left, "a!"),
        (Qt.Key_Return, ""), (Qt.Key_Return, "b"), (Qt.Key_Return, ""),
    ):
        if key:
            press(key)
        for char in text:
            press(0, char)
    grown = {"plan": [{"a!": [{"a1": []}, {"a2": []}]}, {"b": []}]}
    assert outline(mind.center) == grown, f"typed map: {outline(mind.center)}"
    a, b = topic("a!"), topic("b")
    assert a.color != b.color, "one color per branch"
    boxes = [t.box() for t in mind.nodes()]
    assert not any(
        p.intersects(q) for i, p in enumerate(boxes) for q in boxes[i + 1:]
    ), "topics do not overlap"
    mind.toggle(a)
    assert not topic("a1").isVisible() and a.button.isVisible(), "folded"
    mind_file = os.path.join(OUT, "mind.lbproj")
    io.save_project(mind, mind_file)
    saved = mind.to_dict()
    assert io.project_kind(mind_file) == "mindmap", "files say what they hold"
    assert io.project_kind(proj) == "flowchart", "older files are flowcharts"
    mind.toggle(a)
    mind.begin_move(topic("a2"), topic("a2").box().center())
    mind.update_move(b.box().center())
    mind.finish_move()
    moved = {"plan": [{"a!": [{"a1": []}]}, {"b": [{"a2": []}]}]}
    assert outline(mind.center) == moved, "branch attached elsewhere"
    mind.history.undo()
    assert outline(mind.center) == grown, "move undone"
    io.load_project(mind, mind_file)
    assert mind.to_dict() == saved, "mind map survives reload"
    try:
        io.load_project(mind, proj)
    except ValueError:
        pass
    assert mind.to_dict() == saved, "a failed load changes nothing"
    for name, export in (("png", io.export_png), ("pdf", io.export_pdf), ("svg", io.export_svg)):
        assert export(mind, os.path.join(OUT, f"mind.{name}")), f"mind map to {name}"
    win.new_project()
    assert win.scene is scene and not scene.nodes(), "back to an empty flowchart"
    win.hide()

    print("OK  nodes/edges/connect/save/load/export/delete/inline-edit/"
          "undo-redo/copy-paste/edge-styles/auto-layout/loops/ime/"
          "top-down-arrows/manual-arrows/palette-drop/dark-mode/mind-map "
          "all verified")
    print("PNG:", png, os.path.getsize(png), "bytes")
    print("PDF:", pdf, os.path.getsize(pdf), "bytes")
    print("SVG:", svg, os.path.getsize(svg), "bytes")


if __name__ == "__main__":
    main()

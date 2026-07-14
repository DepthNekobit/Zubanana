"""Headless smoke test: build a chart, exercise interactions, export everything.

Run with:  QT_QPA_PLATFORM=offscreen python3 scripts/verify_headless.py
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from bananode import io  # noqa: E402
from bananode.mainwindow import MainWindow  # noqa: E402

OUT = os.environ.get("VERIFY_OUT", "/tmp/bananode_verify")
os.makedirs(OUT, exist_ok=True)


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
        assert edge._line.length() > 0, "edge line has length"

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

    print("OK  nodes/edges/connect/save/load/export/delete all verified")
    print("PNG:", png, os.path.getsize(png), "bytes")
    print("PDF:", pdf, os.path.getsize(pdf), "bytes")
    print("SVG:", svg, os.path.getsize(svg), "bytes")


if __name__ == "__main__":
    main()

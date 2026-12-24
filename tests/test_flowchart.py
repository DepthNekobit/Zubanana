"""Flowcharts: nodes, connections, history, clipboard and layout."""

import pytest
from helpers import click, double_click, drag, key, type_text
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from zubanana.constants import GRID_SIZE, NODE_TYPES
from zubanana.flowchart.routing import SIDES


@pytest.fixture
def pair(flow):
    """A -> B, one undo step for each node."""
    a = flow.add_node("process", QPointF(0, 0), center=True, text="A")
    flow.commit_history()
    b = flow.add_node("process", QPointF(0, 150), center=True, text="B")
    flow.add_edge(a, b)
    flow.commit_history()
    return a, b


def test_double_click_creates_a_node_and_starts_typing(window, flow):
    double_click(window.view, QPointF(0, 0))
    assert [n.node_type for n in flow.nodes()] == ["process"]
    type_text(window.view, "読込")
    key(window.view, Qt.Key_Return)
    assert flow.nodes()[0].text == "読込"


def test_connection_dropped_on_empty_space_creates_a_node(flow):
    start = flow.add_node("terminal", QPointF(0, 0), center=True)
    flow.begin_connection(start, start.center_scene())
    flow.update_connection(QPointF(400, 400))
    flow.finish_connection(QPointF(400, 400))
    assert len(flow.nodes()) == 2
    assert len(flow.edges()) == 1


@pytest.mark.parametrize("side", range(4))
def test_clicking_a_connection_handle_only_selects_the_node(window, flow, pair, side):
    a, b = pair
    before = flow.to_dict()
    handle = a.mapToScene(a._ports[side].pos())
    a.set_ports_visible(True)
    b.setSelected(True)
    click(window.view, handle)
    assert flow.selectedItems() == [a]
    click(window.view, handle, Qt.ControlModifier)
    assert flow.selectedItems() == []
    double_click(window.view, handle)
    assert flow._editing_node is a
    assert flow.to_dict() == before and not flow.is_connecting()


def test_dragging_from_a_connection_handle(window, flow, pair):
    a, b = pair
    before = flow.to_dict()
    b.set_ports_visible(True)
    handle = b.mapToScene(b._ports[1].pos())
    drag(window.view, handle, b.center_scene())
    assert flow.to_dict() == before, "let go on the node itself"
    drag(window.view, handle, QPointF(a.center_scene().x() + 40, a.center_scene().y()))
    assert any(e.source is b and e.dest is a for e in flow.edges())
    a.set_ports_visible(True)
    drag(window.view, a.mapToScene(a._ports[1].pos()), QPointF(260, 0))
    assert len(flow.nodes()) == 3 and len(flow.edges()) == 3


def test_nodes_are_connected_only_once(flow, pair):
    flow.add_edge(*pair)
    assert len(flow.edges()) == 1


def test_removing_a_node_removes_its_arrows(flow, pair):
    flow.remove_node(pair[0])
    assert [n.text for n in flow.nodes()] == ["B"]
    assert not flow.edges()


def test_undo_and_redo(flow, pair):
    flow.history.undo()
    assert len(flow.nodes()) == 1 and not flow.edges()
    flow.history.undo()
    assert not flow.nodes()
    flow.history.redo()
    flow.history.redo()
    assert len(flow.nodes()) == 2 and len(flow.edges()) == 1


def test_undo_and_redo_count_as_unsaved_changes(flow, pair):
    # Otherwise closing the window would skip the question and lose the work.
    for step in (flow.history.undo, flow.history.redo):
        flow.set_clean()
        step()
        assert flow.is_dirty()


def test_paste_copies_nodes_with_the_arrows_between_them(flow, pair):
    for node in pair:
        node.setSelected(True)
    pasted = flow.paste_data(flow.copy_selection())
    assert len(flow.nodes()) == 4 and len(flow.edges()) == 2
    assert all(p.isSelected() for p in pasted)
    assert len({n.id for n in flow.nodes()}) == 4


@pytest.mark.parametrize("kind", NODE_TYPES)
def test_arrows_end_on_the_outline_of_every_shape(flow, kind):
    node = flow.add_node(kind, QPointF(1000, 1000))
    outline = node.mapToScene(node._shape_path())
    for side, (dx, dy) in SIDES.items():
        point, out = node.side_anchor(side), QPointF(dx, dy) * 4
        assert outline.contains(point - out), side
        assert not outline.contains(point + out), side


def test_free_lines_end_on_the_slanted_outline_of_input_output(flow):
    node = flow.add_node("io", QPointF(600, 600))
    center = node.center_scene()
    left = node.boundary_point(QPointF(center.x() - 1000, center.y()))
    assert left.x() - node.pos().x() == pytest.approx(node.width * 0.09, abs=1.5)


# -- automatic layout ---------------------------------------------------------
def test_layout_runs_from_top_to_bottom(flow):
    a = flow.add_node("terminal", QPointF(300, 5), center=True)
    b = flow.add_node("process", QPointF(-100, -50), center=True)
    c = flow.add_node("decision", QPointF(500, 400), center=True)
    flow.add_edge(a, b)
    flow.add_edge(b, c)
    flow.auto_layout()
    assert a.pos().y() < b.pos().y() < c.pos().y()


def middle(node):
    return node.center_scene().x()


def test_layout_puts_shapes_of_any_width_exactly_below_each_other(flow):
    column = [flow.add_node(t, QPointF(7 * i, 90 * i)) for i, t in enumerate(NODE_TYPES)]
    for upper, lower in zip(column, column[1:]):
        flow.add_edge(upper, lower)
    flow.auto_layout()
    steps = [n for n in column if n.node_type != "comment"]
    assert {middle(n) for n in steps} == {0}


@pytest.mark.parametrize("kinds", [("io", "document"), ("connector", "preparation", "process")])
def test_layout_spreads_a_row_evenly_around_the_middle(flow, kinds):
    top = flow.add_node("decision", QPointF(0, 0))
    row = [flow.add_node(k, QPointF(300 * i, 200)) for i, k in enumerate(kinds)]
    for node in row:
        flow.add_edge(top, node)
    flow.auto_layout()
    assert middle(top) == 0 == sum(middle(n) for n in row)
    assert len({b - a for a, b in zip(map(middle, row), map(middle, row[1:]))}) == 1
    assert all(middle(n) % GRID_SIZE == 0 for n in row)
    for left, right in zip(row, row[1:]):
        assert right.pos().x() - left.pos().x() - left.width >= 60


# -- the grid -----------------------------------------------------------------
def test_shapes_of_any_width_line_up_on_the_grid(window, flow):
    a = flow.add_node("terminal", QPointF(3, 0), center=True)
    b = flow.add_node("decision", QPointF(-4, 150), center=True)
    c = flow.add_node("process", QPointF(200, 300), center=True)
    assert middle(a) == middle(b) == 0
    drag(window.view, c.center_scene(), QPointF(6, 330))
    assert middle(c) == 0
    c.change_type("preparation")
    assert middle(c) == 0


def test_nodes_dragged_together_keep_their_places(window, flow):
    a = flow.add_node("terminal", QPointF(0, 0), center=True)
    b = flow.add_node("process", QPointF(0, 150), center=True)
    b.setPos(-73, 122)  # off the grid, like in files of older versions
    apart = b.pos() - a.pos()
    a.setSelected(True)
    b.setSelected(True)
    flow.commit_history()
    before, start = flow.to_dict(), a.pos()
    drag(window.view, a.center_scene(), a.center_scene() + QPointF(63, 41))
    assert a.pos() - start == QPointF(60, 40) and b.pos() - a.pos() == apart
    flow.history.undo()
    assert flow.to_dict() == before, "one step back"


def test_a_shaky_click_or_another_button_moves_nothing(window, flow):
    node = flow.add_node("terminal", QPointF(0, 0), center=True)
    node.setPos(-80, 0)  # half a step off
    port, spot = window.view.viewport(), window.view.mapFromScene(node.center_scene())
    for button, way in ((Qt.LeftButton, 3), (Qt.RightButton, 60)):
        QTest.mousePress(port, button, Qt.NoModifier, spot)
        QTest.mouseMove(port, spot + QPoint(way, way))
        QTest.mouseRelease(port, button, Qt.NoModifier, spot + QPoint(way, way))
        assert node.pos() == QPointF(-80, 0)


def test_opening_a_file_leaves_every_node_where_it_was(flow):
    flow.add_node("terminal", QPointF(0, 0))
    flow.add_node("process", QPointF(0, 150))
    data = flow.to_dict()
    for node, x in zip(data["nodes"], (-80.0, -73.0)):
        node["x"] = x
    flow.load_dict(data)
    assert flow.to_dict() == data


def test_loops_keep_the_order_and_run_beside_the_nodes(flow):
    a, b, c, d = (
        flow.add_node("process", QPointF(0, i * 20), text=t) for i, t in enumerate("ABCD")
    )
    flow.add_edge(a, b)
    flow.add_edge(b, c)
    back = flow.add_edge(c, a, "retry")
    flow.add_edge(c, d)
    flow.commit_history()
    flow.auto_layout()
    ys = [n.pos().y() for n in (a, b, c, d)]
    assert ys == sorted(set(ys))
    assert back.in_loop and not back.line_shape().intersects(b.sceneBoundingRect())

    b.setPos(QPointF(b.pos().x() + 60, b.pos().y()))
    assert not back.line_shape().intersects(b.sceneBoundingRect()), "follows moved nodes"

    flow.commit_history()
    flow.history.undo()
    assert sum(e.in_loop for e in flow.edges()) == 3, "known again after reloading"
    flow.remove_node(next(n for n in flow.nodes() if n.text == "B"))
    assert not any(e.in_loop for e in flow.edges())


def test_comments_hang_beside_their_step(flow):
    step = flow.add_node("decision", QPointF(0, 0))
    flow.add_edge(step, flow.add_node("process", QPointF(0, 200)))
    note = flow.add_node("comment", QPointF(400, 0))
    tie = flow.add_edge(step, note)
    flow.auto_layout()
    assert tie._sides == ("right", "left")
    assert note.pos().x() > step.pos().x() + step.width
    assert note.center_scene().y() == pytest.approx(step.center_scene().y(), abs=10)

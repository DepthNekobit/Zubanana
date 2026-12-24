"""Where arrows leave and enter nodes, by themselves and adjusted by hand."""

from types import SimpleNamespace

import pytest
from helpers import click, compose, double_click, drag, key, type_text
from PySide6.QtCore import QPointF, Qt


@pytest.fixture
def branch(flow):
    """A decision with a step to its lower left and one to its lower right."""
    cond = flow.add_node("decision", QPointF(0, 0), center=True, text="?")
    left = flow.add_node("process", QPointF(-200, 160), center=True, text="L")
    right = flow.add_node("process", QPointF(200, 160), center=True, text="R")
    end = flow.add_node("terminal", QPointF(0, 320), center=True, text="E")
    no = flow.add_edge(cond, left, "No")
    yes = flow.add_edge(cond, right, "Yes")
    merge = flow.add_edge(left, end)
    flow.commit_history()
    return SimpleNamespace(**locals())


def labelled(flow, text):
    return next(e for e in flow.edges() if e.text == text)


def test_branches_leave_sideways_and_arrive_at_the_top(flow, branch):
    assert branch.no._sides == ("left", "top")
    assert branch.yes._sides == ("right", "top")
    assert branch.merge._sides == ("bottom", "top")
    assert branch.no._tip == branch.left.side_anchor("top")


def test_a_node_on_top_of_the_target_changes_nothing(flow, branch):
    flow.add_node("process", branch.left.pos() + QPointF(20, 20))
    assert branch.no._sides == ("left", "top")


def test_arrow_goes_round_a_node_in_its_way(flow, branch):
    flow.remove_edge(branch.yes)
    down = flow.add_edge(branch.cond, branch.end)
    assert down._sides == ("bottom", "top")
    branch.right.setPos(QPointF(-60, 140))
    assert down._sides[0] in ("left", "right")
    assert not down.line_shape().intersects(branch.right.sceneBoundingRect())


def test_way_back_to_a_branch_keeps_off_the_way_out(flow, branch):
    back = flow.add_edge(branch.right, branch.cond)
    assert branch.yes._sides == ("right", "top")
    assert back.loops_back() and back._sides == ("right", "top")
    flow.remove_edge(branch.yes)
    down = flow.add_edge(branch.cond, branch.end)
    flow.add_edge(branch.end, branch.right)
    assert down._sides == ("bottom", "top") and back._sides == ("right", "right")


@pytest.mark.parametrize("style", ["straight", "curved", "orthogonal"])
def test_line_styles_survive_a_reload(flow, branch, style):
    assert branch.no.style == "orthogonal", "the default"
    branch.no.set_style(style)
    assert branch.no._path.length() > 0
    flow.load_dict(flow.to_dict())
    assert labelled(flow, "No").style == style


def test_side_and_position_set_by_hand(flow, branch):
    before = flow.to_dict()
    branch.no.set_sides("bottom", None)
    assert branch.no._sides == ("bottom", "top")
    branch.no.drag_bend(QPointF(0, branch.no._route.base + 20))
    assert abs(branch.no.bend) >= 10
    flow.commit_history()

    after = flow.to_dict()
    flow.load_dict(after)
    assert flow.to_dict() == after
    flow.history.undo()
    assert flow.to_dict() == before
    flow.history.redo()

    no = labelled(flow, "No")
    no.reset_adjustment()
    assert "from_side" not in no.to_dict()
    assert no._sides[0] == "left"


def test_grips_are_dragged_with_the_mouse(window, flow, branch):
    view, no = window.view, branch.no
    click(view, no._path.pointAtPercent(0.2))
    source, target, middle = no._handles
    assert no.isSelected() and source.isVisible() and target.isVisible()
    assert not middle.isVisible(), "a single corner has nothing to shift"

    unchanged = no.to_dict()
    click(view, source.scenePos())
    assert no.to_dict() == unchanged, "a click alone moves nothing"

    center = branch.cond.center_scene()
    drag(view, source.scenePos(), QPointF(center.x(), center.y() + 90))
    assert no._sides == ("bottom", "top") and middle.isVisible()

    grip = middle.scenePos()
    drag(view, grip, grip + QPointF(0, 20))
    assert no.bend


# -- labels -------------------------------------------------------------------
@pytest.mark.parametrize("at", [i / 20 for i in range(1, 20)])
def test_double_click_anywhere_on_an_arrow_edits_its_label(window, flow, at):
    """Also on a short one, where the grips take up much of the line."""
    a = flow.add_node("process", QPointF(0, 0), center=True)
    b = flow.add_node("process", QPointF(0, 120), center=True)
    arrow = flow.add_edge(a, b)
    flow.commit_history()
    double_click(window.view, arrow._path.pointAtPercent(at))
    assert flow._editing_node is arrow and len(flow.nodes()) == 2
    type_text(window.view, "Yes")
    key(window.view, Qt.Key_Return)
    assert arrow.text == "Yes" and flow._editing_node is None
    flow.history.undo()
    assert flow.edges()[0].text == ""


def test_label_can_be_clicked_beside_the_line(window, flow):
    a = flow.add_node("process", QPointF(0, 0), center=True)
    b = flow.add_node("process", QPointF(0, 160), center=True)
    arrow = flow.add_edge(a, b, "a long label")
    beside = arrow._mid + QPointF(arrow._label_size.width() / 2 - 4, 0)
    assert not arrow.line_shape().contains(beside)
    double_click(window.view, beside)
    assert flow._editing_node is arrow and len(flow.nodes()) == 2


def test_typing_on_a_selected_arrow(window, flow, branch):
    view, arrow = window.view, branch.merge
    click(view, arrow._path.pointAtPercent(0.5))
    assert all(h.isVisible() for h in arrow._handles[:2])
    compose(view, "かく")
    width = arrow._label_size.width()
    assert arrow._editing and not any(h.isVisible() for h in arrow._handles)
    compose(view, "かくにんするひとがいる")
    assert arrow._label_size.width() > width, "the pill grows while composing"
    assert arrow.boundingRect().contains(arrow._text_rect())
    compose(view, commit="確認する人がいる")
    key(view, Qt.Key_Return)
    assert arrow.text == "確認する人がいる" and arrow.isSelected()
    assert all(h.isVisible() for h in arrow._handles[:2])


def test_escape_keeps_the_label_and_an_empty_one_removes_it(window, flow, branch):
    arrow = branch.no
    for typed, finish, expected in (("X", Qt.Key_Escape, "No"), ("", Qt.Key_Return, "")):
        arrow.edit_label()
        arrow._editor.setPlainText(typed)
        key(window.view, finish)
        assert arrow.text == expected
    assert arrow._label_size.isEmpty()


# -- line styles --------------------------------------------------------------
def test_palette_changes_the_selected_arrows_in_one_step(window, flow, branch):
    before = flow.to_dict()
    curved = next(a for a in window._style_group.actions() if a.data() == "curved")
    branch.no.setSelected(True)
    branch.yes.setSelected(True)
    curved.trigger()
    assert [e.style for e in (branch.no, branch.yes, branch.merge)] == [
        "curved",
        "curved",
        "orthogonal",
    ]
    assert flow.add_edge(branch.right, branch.end).style == "curved", "new ones too"
    flow.history.undo()
    assert flow.to_dict() == before

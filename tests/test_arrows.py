"""Where arrows leave and enter nodes, by themselves and adjusted by hand."""

from types import SimpleNamespace

import pytest
from helpers import click, drag
from PySide6.QtCore import QPointF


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
    return next(e for e in flow.edges() if e.label == text)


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
    assert not down.shape().intersects(branch.right.sceneBoundingRect())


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

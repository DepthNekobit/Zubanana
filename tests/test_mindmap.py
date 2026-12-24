"""Mind maps: growing, arranging, folding and moving branches."""

import pytest
from helpers import click, double_click, drag, key, outline, topic, type_text
from PySide6.QtCore import QPointF, Qt

TREE = ["企画", ["A", "A1", "A2", "A3"], ["B", "B1"]]


@pytest.fixture
def grown(mind, app):
    """The map TREE: branch A on the right, branch B on the left."""
    mind.load_dict(
        {
            "root": {
                "text": "企画",
                "children": [
                    {
                        "text": "A",
                        "side": "right",
                        "children": [{"text": "A1"}, {"text": "A2"}, {"text": "A3"}],
                    },
                    {"text": "B", "side": "left", "children": [{"text": "B1"}]},
                ],
            }
        }
    )
    mind.reset_history()
    app.processEvents()
    assert outline(mind.center) == TREE
    return mind


def test_map_grows_from_the_keyboard(window, mind):
    view = window.view
    type_text(view, "企画")
    key(view, Qt.Key_Tab)  # finishes the label and adds a topic below it
    type_text(view, "A")
    key(view, Qt.Key_Tab)
    type_text(view, "A1")
    key(view, Qt.Key_Return)
    key(view, Qt.Key_Return)
    type_text(view, "A3")
    key(view, Qt.Key_Return)
    key(view, Qt.Key_Return, Qt.ShiftModifier)
    type_text(view, "A2")
    key(view, Qt.Key_Return)
    assert outline(mind.center) == ["企画", ["A", "A1", "A2", "A3"]]


def test_adding_and_typing_is_one_undo_step(window, grown):
    grown.select(topic(grown, "A"))
    key(window.view, Qt.Key_Tab)
    type_text(window.view, "A4")
    key(window.view, Qt.Key_Return)
    key(window.view, Qt.Key_Z, Qt.ControlModifier)
    assert outline(grown.center) == TREE
    assert grown.current().text == "A", "the selection stays nearby"
    key(window.view, Qt.Key_Y, Qt.ControlModifier)
    assert topic(grown, "A4")


def test_arrow_keys_follow_the_branches(window, grown):
    grown.select(grown.center)
    visited = []
    for code in (Qt.Key_Right, Qt.Key_Right, Qt.Key_Down, Qt.Key_Left, Qt.Key_Left, Qt.Key_Left):
        key(window.view, code)
        visited.append(grown.current().text)
    assert visited[0] == "A" and visited[1].startswith("A") and visited[3:] == ["A", "企画", "B"]


def test_alt_arrows_change_the_order(window, grown):
    grown.select(topic(grown, "A3"))
    key(window.view, Qt.Key_Up, Qt.AltModifier)
    assert outline(topic(grown, "A")) == ["A", "A1", "A3", "A2"]
    for _ in range(3):
        key(window.view, Qt.Key_Down, Qt.AltModifier)
    assert outline(topic(grown, "A")) == ["A", "A1", "A2", "A3"]


def test_double_click_adds_a_branch_on_that_side(window, mind):
    double_click(window.view, QPointF(-300, 60))
    type_text(window.view, "左")
    key(window.view, Qt.Key_Return)
    assert topic(mind, "左").side == "left"
    assert topic(mind, "左").box().right() < 0


def test_branches_have_their_own_colors(grown):
    assert topic(grown, "A").color != topic(grown, "B").color


def test_folding_hides_a_branch(window, grown):
    a = topic(grown, "A")
    click(window.view, a.box().center())
    click(window.view, a.button.scenePos())
    assert a.collapsed and not topic(grown, "A1").isVisible()
    grown.clearSelection()
    assert a.button.isVisible(), "the number of hidden topics stays"
    click(window.view, a.button.scenePos())
    assert not a.collapsed and topic(grown, "A1").isVisible()


def test_adding_to_a_folded_branch_opens_it(window, grown):
    a = topic(grown, "A")
    grown.select(a)
    key(window.view, Qt.Key_Slash, Qt.ControlModifier)
    assert a.collapsed
    key(window.view, Qt.Key_Tab)
    assert not a.collapsed


def test_delete_removes_the_branch_but_never_the_center(window, grown):
    grown.select(topic(grown, "A"))
    key(window.view, Qt.Key_Delete)
    assert outline(grown.center) == ["企画", ["B", "B1"]]
    grown.select(grown.center)
    key(window.view, Qt.Key_Delete)
    assert grown.center.scene() is grown


def test_copy_paste_and_duplicate(window, grown):
    grown.select(topic(grown, "A"))
    key(window.view, Qt.Key_C, Qt.ControlModifier)
    grown.select(topic(grown, "B1"))
    key(window.view, Qt.Key_V, Qt.ControlModifier)
    assert outline(topic(grown, "B")) == ["B", ["B1", ["A", "A1", "A2", "A3"]]]
    grown.select(grown.center.subtopics[0])
    key(window.view, Qt.Key_D, Qt.ControlModifier)
    assert [t.text for t in grown.center.subtopics].count("A") == 2
    ids = [t.id for t in grown.nodes()]
    assert len(ids) == len(set(ids))


# -- moving branches ----------------------------------------------------------
def test_branch_dropped_on_a_topic_moves_there(window, grown):
    drag(window.view, topic(grown, "A2").box().center(), topic(grown, "B1").box().center())
    assert outline(grown.center) == ["企画", ["A", "A1", "A3"], ["B", ["B1", "A2"]]]
    grown.history.undo()
    assert outline(grown.center) == TREE


def test_branch_dropped_between_topics_changes_the_order(window, grown):
    above_first = topic(grown, "A1").box().center() - QPointF(0, 20)
    drag(window.view, topic(grown, "A3").box().center(), above_first)
    assert outline(topic(grown, "A")) == ["A", "A3", "A1", "A2"]


def test_branch_cannot_move_into_itself(window, grown):
    drag(window.view, topic(grown, "A").box().center(), topic(grown, "A1").box().center())
    assert outline(grown.center) == TREE


def test_escape_cancels_a_move(window, grown):
    before = grown.to_dict()
    start, end = topic(grown, "A1").box().center(), topic(grown, "B1").box().center()
    drag(window.view, start, end, release=False)
    assert grown.is_moving()
    key(window.view, Qt.Key_Escape)
    assert not grown.is_moving() and grown.to_dict() == before


def test_balance_spreads_branches_over_both_sides(mind):
    mind.load_dict(
        {"root": {"text": "c", "children": [{"text": t, "side": "right"} for t in "abcd"]}}
    )
    mind.auto_layout()
    assert sorted(t.side for t in mind.center.subtopics) == ["left"] * 2 + ["right"] * 2
    mind.set_clean()
    mind.auto_layout()
    assert not mind.is_dirty(), "balancing a balanced map changes nothing"

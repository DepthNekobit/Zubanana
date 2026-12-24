"""Typing labels on the canvas, with plain keys and with an IME (Japanese)."""

import pytest
from helpers import click, compose, key, type_text
from PySide6.QtCore import QPointF, Qt


@pytest.fixture
def node(flow):
    node = flow.add_node("process", QPointF(0, 0), center=True, text="旧")
    flow.clearSelection()
    node.setSelected(True)
    return node


def test_typing_on_a_selected_node_replaces_its_label(window, node):
    type_text(window.view, "abc")
    key(window.view, Qt.Key_Return)
    assert node.text == "abc"


def test_enter_keeps_and_escape_drops_the_new_label(window, node):
    for finish, expected in ((Qt.Key_Escape, "旧"), (Qt.Key_Return, "新")):
        key(window.view, Qt.Key_F2)
        assert node._editing
        node._editor.setPlainText("新")
        key(window.view, finish)
        assert not node._editing and node.text == expected


def test_clicking_elsewhere_keeps_the_new_label(window, flow, node):
    node.edit_label()
    node._editor.setPlainText("確定")
    click(window.view, QPointF(-300, -200))
    assert node.text == "確定" and flow._editing_node is None


def test_ime_is_on_only_while_something_can_be_typed_on(window, flow, node):
    assert window.view.testAttribute(Qt.WA_InputMethodEnabled)
    flow.clearSelection()
    assert not window.view.testAttribute(Qt.WA_InputMethodEnabled)


def test_ime_starts_typing_on_a_selected_node(window, flow, node):
    compose(window.view, "か")
    compose(window.view, "かんじ")
    compose(window.view, commit="漢字")
    assert node._editing and node._editor.hasFocus()
    node.commit_edit()
    assert node.text == "漢字"
    assert flow.focusItem() is node, "ready to type again"


@pytest.mark.parametrize("open_editor", [False, True])
def test_unfinished_ime_text_is_not_lost(window, flow, node, open_editor):
    if open_editor:
        node.edit_label()
    compose(window.view, "途中")
    flow.finish_active_edit()
    assert node.text == "途中" and not node._editing


def test_ime_in_a_mind_map(window, mind):
    center, width = mind.center, mind.center.width
    compose(window.view, "きかくしょのたたきだいをつくる")
    assert center.width > width, "the box grows while composing"
    compose(window.view, commit="企画書のたたき台を作る")
    key(window.view, Qt.Key_Tab)
    assert center.text == "企画書のたたき台を作る"
    child = center.subtopics[0]
    compose(window.view, "よさん")
    compose(window.view, commit="予算")
    key(window.view, Qt.Key_Tab)
    assert child.text == "予算"
    assert mind._editing_node is child.subtopics[0]

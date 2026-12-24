"""Random editing must never leave a mind map overlapping or out of step."""

import json
import random

import pytest
from PySide6.QtCore import QPointF

from zubanana.mindmap.scene import MindScene
from zubanana.mindmap.topic import Topic, TopicLink


def check(scene):
    boxes = [(t, t.box()) for t in scene.visible_topics()]
    for i, (topic, box) in enumerate(boxes):
        for other, other_box in boxes[i + 1 :]:
            assert not box.adjusted(0.5, 0.5, -0.5, -0.5).intersects(other_box), (
                f"{topic.text} overlaps {other.text}"
            )
        if topic.up:
            outwards = box.center().x() - topic.up.box().center().x()
            assert outwards * topic.direction() > 0
            assert topic.link.isVisible() and topic in topic.up.subtopics
    topics = scene.nodes()
    for topic in topics:
        up, hidden = topic.up, False
        while up:
            hidden |= up.collapsed
            up = up.up
        assert topic.isVisible() == (not hidden)
        assert topic.subtopics or not topic.collapsed
    assert len({t.id for t in topics}) == len(topics)
    items = scene.items()
    assert sum(isinstance(i, Topic) for i in items) == len(topics)
    assert sum(isinstance(i, TopicLink) for i in items) == len(topics) - 1


def step(scene, rnd):
    topic = rnd.choice(scene.nodes())
    if topic.isVisible():
        scene.select(topic)
    size = len(scene.nodes())
    action = rnd.randrange(9)
    if action < 3:
        scene.add_subtopic(topic)._editor.setPlainText("語" * rnd.choice([1, 4, 12, 40, 90]))
        scene.finish_active_edit()
    elif action == 3:
        scene.add_sibling(topic, rnd.random() < 0.5)
        scene.finish_active_edit()
    elif action == 4:
        scene.toggle(topic)
    elif action == 5 and size > 4:
        scene.delete_selected()
    elif action == 6 and topic.up and topic.isVisible():
        scene.begin_move(topic, topic.box().center())
        area = scene.content_rect().adjusted(-50, -50, 50, 50)
        for _ in range(3):
            x = rnd.uniform(area.left(), area.right())
            scene.update_move(QPointF(x, rnd.uniform(area.top(), area.bottom())))
        scene.finish_move()
    elif action == 7 and size < 60:
        scene.copy_selected()
        scene.paste_clipboard()
    elif action == 8:
        scene.auto_layout()


@pytest.mark.parametrize("seed", range(40))
def test_random_editing(app, seed):
    rnd = random.Random(seed)
    scene = MindScene()
    scene.reset_history()
    for _ in range(30):
        step(scene, rnd)
        check(scene)

    end = scene.to_dict()
    while scene.history.can_undo():
        scene.history.undo()
    check(scene)
    assert len(scene.nodes()) == 1
    while scene.history.can_redo():
        scene.history.redo()
    assert scene.to_dict() == end

    reloaded = MindScene()
    reloaded.load_dict(json.loads(json.dumps(end)))
    assert reloaded.to_dict() == end

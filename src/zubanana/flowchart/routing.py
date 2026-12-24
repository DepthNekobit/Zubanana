"""Where an arrow leaves one node, enters the next, and how it gets there.

Plain geometry without Qt: points are ``(x, y)``, boxes are
``(left, top, right, bottom)`` and sides are the names in ``SIDES``.
"""

from __future__ import annotations

from dataclasses import dataclass

Point = tuple[float, float]
Box = tuple[float, float, float, float]

# Side name -> direction pointing out of the node (y grows downwards).
SIDES = {"top": (0, -1), "right": (1, 0), "bottom": (0, 1), "left": (-1, 0)}

GAP = 24.0  # clearance between a line and the nodes it runs around
MIN_RUN = 10.0  # shortest piece worth drawing before or after a corner
ALIGNED = 16.0  # ends closer than this are joined without a corner

# For each side a line can leave from: the turn (u = a*x + b*y, v = c*x + d*y)
# that makes it leave downwards, so only that one case has to be planned.
_TURNS = {
    "bottom": (1, 0, 0, 1),
    "top": (1, 0, 0, -1),
    "right": (0, 1, 1, 0),
    "left": (0, 1, -1, 0),
}


@dataclass
class Route:
    points: list[Point]  # start, corners, end
    bend: int | None = None  # the piece points[bend] -> points[bend + 1] can move
    base: float = 0.0  # x or y of that piece before any manual shift
    wraps: bool = False  # goes around a node rather than straight on


def auto_sides(
    src: Box, dst: Box, branches: bool, comment: bool = False
) -> tuple[str, str]:
    """Pick the sides for a chart that reads from top to bottom.

    A line drops out of the bottom and enters at the top. A branching node
    (``branches``) sends a line to a target diagonally below out of its side.
    A ``comment`` is not a step, so it is attached sideways where possible.
    """
    sx, sy = (src[0] + src[2]) / 2, (src[1] + src[3]) / 2
    dx, dy = (dst[0] + dst[2]) / 2 - sx, (dst[1] + dst[3]) / 2 - sy
    sideways = "right" if dx > 0 else "left"
    apart = max(dst[0] - src[2], src[0] - dst[2])
    if comment and apart > 0:
        return sideways, ("left" if dx > 0 else "right")
    if (
        branches
        and dst[1] - sy >= 2 * MIN_RUN
        and abs(dx) >= (src[2] - src[0]) / 2 + MIN_RUN
    ):
        return sideways, "top"
    if dst[1] - src[3] >= 2 * MIN_RUN:
        return "bottom", "top"
    above = src[1] - dst[3] >= 2 * MIN_RUN
    if apart > 0 and (not above or abs(dx) > abs(dy)):
        return sideways, ("left" if dx > 0 else "right")
    return ("bottom", "top") if dy >= 0 else ("top", "bottom")


def route(
    src: Box,
    dst: Box,
    start: Point,
    leave: str,
    end: Point,
    enter: str,
    others: list[Box] | tuple = (),
    shift: float = 0.0,
) -> Route:
    """Right-angled path from ``start`` (on side ``leave`` of ``src``) to ``end``.

    ``others`` are further nodes to stay clear of where the path has a choice.
    ``shift`` moves the adjustable piece (see ``Route.bend``) off its place.
    """
    a, b, c, d = _TURNS[leave]
    ex, ey = SIDES[enter]
    if a * ex + b * ey > 0:  # also mirror, so a side entry is always the left one
        a, b = -a, -b

    def turn(p: Point) -> Point:
        return a * p[0] + b * p[1], c * p[0] + d * p[1]

    def turn_box(box: Box) -> Box:
        (u1, v1), (u2, v2) = turn(box[:2]), turn(box[2:])
        return min(u1, u2), min(v1, v2), max(u1, u2), max(v1, v2)

    plan = {(0, -1): _facing, (0, 1): _same_way, (-1, 0): _from_side}[turn((ex, ey))]
    corners, bend, base, wraps = plan(
        turn_box(src),
        turn_box(dst),
        *turn(start),
        *turn(end),
        [turn_box(o) for o in others],
        shift * (a + b),
        shift * (c + d),
    )
    points = [start, *((a * u + c * v, b * u + d * v) for u, v in corners), end]
    if bend is not None:
        # A piece lying along u moves along v, and the other way round.
        flat = abs(corners[bend - 1][1] - corners[bend][1]) < 1e-9
        base *= (c + d) if flat else (a + b)
    return Route(points, bend, base, wraps)


def overlap(s: Box, t: Box) -> bool:
    return s[0] < t[2] and s[2] > t[0] and s[1] < t[3] and s[3] > t[1]


def length(points: list[Point]) -> float:
    return sum(
        abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(points, points[1:])
    )


def crossings(points: list[Point], boxes: list[Box]) -> int:
    """How often the (right-angled) path runs through one of the boxes."""
    count = 0
    for p, q in zip(points, points[1:]):
        x1, x2 = (p[0], q[0]) if p[0] <= q[0] else (q[0], p[0])
        y1, y2 = (p[1], q[1]) if p[1] <= q[1] else (q[1], p[1])
        for box in boxes:
            if x1 < box[2] and x2 > box[0] and y1 < box[3] and y2 > box[1]:
                count += 1
    return count


# -- plans ------------------------------------------------------------------
# All of these leave ``s`` downwards at (x1, y1) and end on ``t`` at (x2, y2).
# ``du`` / ``dv`` is the manual shift for a piece that moves sideways / up and
# down. They return (corners, index of the adjustable piece, its base, wraps).

_DIRECT = ([], None, 0.0, False)


def _clamp(value: float, low: float, high: float) -> float:
    if low > high:  # no room to choose: stay in the middle
        return (low + high) / 2
    return max(low, min(high, value))


def _clear(start: float, spans) -> float:
    """First free lane beyond ``start``; spans are (near, far) of obstacles."""
    lane = start + GAP
    for near, far in sorted(spans):
        if near - GAP / 2 < lane < far + GAP:
            lane = far + GAP
    return lane


def _beside(boxes, x1, x2, du, others=()) -> tuple[float, float]:
    """Column left or right of all ``boxes``, whichever is the shorter way."""
    left, right = min(b[0] for b in boxes), max(b[2] for b in boxes)
    to_right = _clear(right, [(o[0], o[2]) for o in others])
    to_left = -_clear(-left, [(-o[2], -o[0]) for o in others])
    if abs(to_right - x1) + abs(to_right - x2) <= abs(to_left - x1) + abs(to_left - x2):
        return to_right, max(to_right + du, right + MIN_RUN)
    return to_left, min(to_left + du, left - MIN_RUN)


def _facing(s, t, x1, y1, x2, y2, others, du, dv):
    """Enters ``t`` at the top."""
    if y2 > y1:
        if abs(x1 - x2) <= ALIGNED:
            return _DIRECT
        base = (y1 + y2) / 2
        y = _clamp(base + dv, y1 + MIN_RUN, y2 - MIN_RUN)
        return [(x1, y), (x2, y)], 1, base, False
    if overlap(s, t):
        return _DIRECT
    low, high = (s[2], t[0]) if t[0] >= s[2] else (t[2], s[0])
    if high - low >= 2 * MIN_RUN:  # there is room to go up between the two
        base = (low + high) / 2
        x = _clamp(base + du, low + MIN_RUN, high - MIN_RUN)
        y_out, y_in = s[3] + GAP, t[1] - GAP
    else:
        y_out, y_in = max(s[3], t[3]) + GAP, min(s[1], t[1]) - GAP
        level = [o for o in others if o[1] < y_out and o[3] > y_in]
        base, x = _beside((s, t), x1, x2, du, level)
    return [(x1, y_out), (x, y_out), (x, y_in), (x2, y_in)], 2, base, True


def _same_way(s, t, x1, y1, x2, y2, others, du, dv):
    """Enters ``t`` at the bottom."""
    if t[1] >= s[3] and t[0] - MIN_RUN < x1 < t[2] + MIN_RUN:  # t is in the way
        y = (s[3] + t[1]) / 2
        base, x = _beside((t,), x1, x2, du)
        return [(x1, y), (x, y), (x, t[3] + GAP), (x2, t[3] + GAP)], 2, base, True
    if s[1] >= t[3] and s[0] - MIN_RUN < x2 < s[2] + MIN_RUN:  # s is in the way
        y = (t[3] + s[1]) / 2
        base, x = _beside((s,), x1, x2, du)
        return [(x1, s[3] + GAP), (x, s[3] + GAP), (x, y), (x2, y)], 2, base, True
    start = max(s[3], t[3])
    low, high = min(x1, x2), max(x1, x2)
    base = _clear(start, [(o[1], o[3]) for o in others if o[2] > low and o[0] < high])
    y = max(base + dv, start + MIN_RUN)
    return [(x1, y), (x2, y)], 1, base, True


def _from_side(s, t, x1, y1, x2, y2, others, du, dv):
    """Enters ``t`` at its left side."""
    if y2 - y1 >= MIN_RUN and x2 - x1 >= MIN_RUN:
        return [(x1, y2)], None, 0.0, False
    if overlap(s, t):
        return _DIRECT
    x = t[0] - GAP
    if y2 < s[3] and s[0] - MIN_RUN < x < s[2] + MIN_RUN:  # would cut through s
        x = (s[2] + t[0]) / 2 if t[0] > s[2] else min(s[0], t[0]) - GAP
    if t[1] - s[3] >= 2 * MIN_RUN:
        base = (s[3] + t[1]) / 2
        y = _clamp(base + dv, s[3] + MIN_RUN, t[1] - MIN_RUN)
    else:
        start = max(s[3], t[3]) if x1 > t[0] - MIN_RUN else s[3]
        low, high = min(x, x1), max(x, x1)
        base = _clear(
            start, [(o[1], o[3]) for o in others if o[2] > low and o[0] < high]
        )
        y = max(base + dv, start + MIN_RUN)
    return [(x1, y), (x, y), (x, y2)], 1, base, True

"""Directed-graph helpers behind auto layout and loop-back arrows.

These work on plain node ids and ``(source id, dest id)`` links, so they need
neither Qt nor a scene. The order of ``ids`` decides ties, which keeps results
stable between runs.
"""

from __future__ import annotations

Links = list[tuple[str, str]]


def _walk(ids: list[str], links: Links) -> tuple[list[str], dict[str, list[str]]]:
    """Depth-first walk over the whole graph.

    Returns the ids in the order they were finished, and the successors of each
    id without the links that lead back to a node on the current path (loops).
    """
    rank = {nid: i for i, nid in enumerate(ids)}
    succ: dict[str, list[str]] = {nid: [] for nid in ids}
    has_incoming = {dest for _, dest in links}
    for source, dest in links:
        succ[source].append(dest)
    for targets in succ.values():
        targets.sort(key=rank.__getitem__)

    # Begin at the real starting points. Nodes that are only reachable inside a
    # loop are entered from whichever comes first in ``ids``.
    roots = [n for n in ids if n not in has_incoming]
    roots += [n for n in ids if n in has_incoming]

    forward: dict[str, list[str]] = {nid: [] for nid in ids}
    finished: list[str] = []
    seen: set[str] = set()
    on_path: set[str] = set()
    for root in roots:
        if root in seen:
            continue
        seen.add(root)
        on_path.add(root)
        stack = [(root, iter(succ[root]))]
        while stack:
            nid, targets = stack[-1]
            for dest in targets:
                if dest in on_path:
                    continue
                forward[nid].append(dest)
                if dest not in seen:
                    seen.add(dest)
                    on_path.add(dest)
                    stack.append((dest, iter(succ[dest])))
                    break
            else:
                on_path.discard(nid)
                finished.append(nid)
                stack.pop()
    return finished, forward


def layers(ids: list[str], links: Links) -> dict[str, int]:
    """Row of each node: its longest distance from a start, ignoring loops."""
    finished, forward = _walk(ids, links)
    layer = {nid: 0 for nid in ids}
    for nid in reversed(finished):  # topological order once loops are dropped
        for dest in forward[nid]:
            layer[dest] = max(layer[dest], layer[nid] + 1)
    return layer


def loop_groups(ids: list[str], links: Links) -> dict[str, int]:
    """Number the strongly connected components (Kosaraju's algorithm).

    A link is part of a loop exactly when both of its ends share a number.
    """
    finished, _ = _walk(ids, links)
    pred: dict[str, list[str]] = {nid: [] for nid in ids}
    for source, dest in links:
        pred[dest].append(source)
    group: dict[str, int] = {}
    for number, start in enumerate(reversed(finished)):
        if start in group:
            continue
        group[start] = number
        todo = [start]
        while todo:
            for source in pred[todo.pop()]:
                if source not in group:
                    group[source] = number
                    todo.append(source)
    return group

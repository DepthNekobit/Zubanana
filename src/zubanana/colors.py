"""The light and dark color sets, and which of them is in use.

Everything that paints asks :func:`current` at paint time, so switching the
theme only needs a repaint. Node colors sit with the other node data in
:mod:`zubanana.constants`.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass

from .constants import NODE_TYPES


@dataclass(frozen=True)
class Colors:
    dark: bool
    # Canvas and everything on it.
    canvas: str
    grid: str
    hint_title: str
    hint_text: str
    selection: str
    node_text: str
    shadow: tuple[int, int, int]
    shadow_strength: int  # alpha of the darker shadow layer
    port_fill: str
    edge: str
    edge_hover: str
    label_fill: str
    label_border: str
    label_text: str
    # Mind maps: the center, and (line, fill) for each branch in turn.
    center_fill: str
    center_text: str
    branches: tuple[tuple[str, str], ...]
    # Window chrome (menus, palette, status bar, dialogs).
    chrome: str
    chrome_border: str
    chrome_line: str
    chrome_text: str
    chrome_muted: str
    chrome_disabled: str
    chrome_hover: str
    chrome_pressed: str
    chrome_checked: str
    chrome_checked_border: str
    chrome_checked_text: str
    field: str
    tooltip: str
    tooltip_text: str
    scrollbar: str
    scrollbar_hover: str

    def node(self, node_type: str) -> tuple[str, str]:
        """(fill, outline) of a node type."""
        meta = NODE_TYPES[node_type]
        if self.dark:
            return meta["dark_fill"], meta["dark_stroke"]
        return meta["fill"], meta["stroke"]


LIGHT = Colors(
    dark=False,
    canvas="#F6F8FB",
    grid="#DCE3EE",
    hint_title="#9AA5B5",
    hint_text="#B4BDCA",
    selection="#2F6BE0",
    node_text="#20303F",
    shadow=(24, 39, 63),
    shadow_strength=18,
    port_fill="#FFFFFF",
    edge="#5A6572",
    edge_hover="#4C7FE6",
    label_fill="#FFFFFF",
    label_border="#D5DCE6",
    label_text="#3D4A5D",
    center_fill="#2C3E5B",
    center_text="#FFFFFF",
    branches=(
        ("#DD7A2B", "#FDEFE1"),
        ("#2596A3", "#E1F4F6"),
        ("#8159CE", "#F0E9FC"),
        ("#3E9C5C", "#E4F5E9"),
        ("#CF4E86", "#FCE8F0"),
        ("#B98A12", "#FBF3D9"),
        ("#4E7CC4", "#E7EFFB"),
        ("#C95448", "#FCE9E7"),
    ),
    chrome="#FFFFFF",
    chrome_border="#E3E8F0",
    chrome_line="#ECF0F6",
    chrome_text="#2A3442",
    chrome_muted="#66707A",
    chrome_disabled="#A8B1BE",
    chrome_hover="#EDF2FA",
    chrome_pressed="#E3EBF8",
    chrome_checked="#E3EDFD",
    chrome_checked_border="#C3D5F6",
    chrome_checked_text="#174EA6",
    field="#FFFFFF",
    tooltip="#232E3F",
    tooltip_text="#F5F7FA",
    scrollbar="#C9D2DE",
    scrollbar_hover="#AFBACA",
)

DARK = Colors(
    dark=True,
    canvas="#1A1E25",
    grid="#323A47",
    hint_title="#8B96A8",
    hint_text="#717C8E",
    selection="#6C9DF8",
    node_text="#E8EDF4",
    shadow=(0, 0, 0),
    shadow_strength=70,
    port_fill="#1A1E25",
    edge="#9AA7B8",
    edge_hover="#8DB3FA",
    label_fill="#2B323E",
    label_border="#475163",
    label_text="#DCE3EC",
    center_fill="#D5DEEC",
    center_text="#1B2432",
    branches=(
        ("#E99A56", "#40301F"),
        ("#4FBCC8", "#1C393E"),
        ("#AB8AEA", "#332A48"),
        ("#67BE83", "#203A2A"),
        ("#E57FAA", "#43283A"),
        ("#D3AC45", "#3B331B"),
        ("#84A9E4", "#26364F"),
        ("#E5857A", "#442A29"),
    ),
    chrome="#232831",
    chrome_border="#363E4B",
    chrome_line="#323945",
    chrome_text="#DCE3EC",
    chrome_muted="#9CA7B7",
    chrome_disabled="#667181",
    chrome_hover="#2F3642",
    chrome_pressed="#39424F",
    chrome_checked="#2B3E5E",
    chrome_checked_border="#46628F",
    chrome_checked_text="#BCD3FD",
    field="#1A1E25",
    tooltip="#3A4453",
    tooltip_text="#F0F4F9",
    scrollbar="#454F5E",
    scrollbar_hover="#5A6677",
)

_current = LIGHT


def current() -> Colors:
    return _current


def use(colors: Colors) -> None:
    global _current
    _current = colors


@contextmanager
def using(colors: Colors):
    """Paint with ``colors`` for a while (exports are always light)."""
    previous = _current
    use(colors)
    try:
        yield
    finally:
        use(previous)

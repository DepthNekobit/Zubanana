"""Shared constants: node types, geometry, colors."""

# Project file format version.
PROJECT_VERSION = 1
PROJECT_EXTENSION = "lbproj"

# Canvas grid (px) used for snapping node positions.
GRID_SIZE = 20

# Radius (px) of the connection handles shown around a hovered node.
PORT_RADIUS = 6

# Arrowhead size (px) at the end of an edge.
ARROW_SIZE = 12

# Node type metadata. Each entry drives the palette, default geometry,
# fill / stroke colors and the placeholder label used on creation.
NODE_TYPES = {
    "terminal": {
        "label": "開始/終了",
        "w": 140,
        "h": 56,
        "fill": "#E7F6EC",
        "stroke": "#3F9D5B",
        "placeholder": "開始",
    },
    "process": {
        "label": "処理",
        "w": 150,
        "h": 64,
        "fill": "#E8F0FE",
        "stroke": "#4A6FA5",
        "placeholder": "処理",
    },
    "decision": {
        "label": "分岐",
        "w": 160,
        "h": 100,
        "fill": "#FFF4E5",
        "stroke": "#C98A3B",
        "placeholder": "条件?",
    },
    "io": {
        "label": "入出力",
        "w": 160,
        "h": 66,
        "fill": "#F3E8FD",
        "stroke": "#8A5CC0",
        "placeholder": "入出力",
    },
    "subprocess": {
        "label": "定義済み処理",
        "w": 160,
        "h": 64,
        "fill": "#E8F0FE",
        "stroke": "#4A6FA5",
        "placeholder": "サブ処理",
    },
    "database": {
        "label": "データ",
        "w": 130,
        "h": 84,
        "fill": "#E5F5F6",
        "stroke": "#3C93A0",
        "placeholder": "データ",
    },
    "document": {
        "label": "書類",
        "w": 150,
        "h": 76,
        "fill": "#FEF6E0",
        "stroke": "#C0A02B",
        "placeholder": "書類",
    },
    "preparation": {
        "label": "準備",
        "w": 170,
        "h": 66,
        "fill": "#FBEAF0",
        "stroke": "#C0567E",
        "placeholder": "準備",
    },
    "manual": {
        "label": "手操作入力",
        "w": 160,
        "h": 66,
        "fill": "#EDEFF2",
        "stroke": "#6C7A8C",
        "placeholder": "手入力",
    },
    "connector": {
        "label": "結合子",
        "w": 60,
        "h": 60,
        "fill": "#F0F0F0",
        "stroke": "#7A7A7A",
        "placeholder": "A",
    },
}

# Order used to lay out the palette / toolbar.
NODE_TYPE_ORDER = [
    "terminal",
    "process",
    "decision",
    "io",
    "subprocess",
    "database",
    "document",
    "preparation",
    "manual",
    "connector",
]

# Default type used when a node is created by double-clicking empty canvas.
DEFAULT_NODE_TYPE = "process"

# Edge line styles. "orthogonal" = right-angle (カクカク) elbows.
EDGE_STYLES = {
    "orthogonal": "カクカク",
    "straight": "直線",
    "curved": "曲線",
}
EDGE_STYLE_ORDER = ["orthogonal", "straight", "curved"]
DEFAULT_EDGE_STYLE = "orthogonal"

TEXT_COLOR = "#20303F"
EDGE_COLOR = "#5A6572"
SELECTION_COLOR = "#2F6BE0"

# Canvas chrome.
CANVAS_BG = "#F6F8FB"
GRID_COLOR = "#DCE3EE"

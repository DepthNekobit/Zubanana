"""Shared constants: node types, geometry, edge styles."""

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
# fill / stroke colors (light and dark theme) and the placeholder label used
# on creation.
NODE_TYPES = {
    "terminal": {
        "label": "開始/終了",
        "w": 140,
        "h": 56,
        "fill": "#E7F6EC",
        "stroke": "#3F9D5B",
        "dark_fill": "#1F3A2A",
        "dark_stroke": "#62BE80",
        "placeholder": "開始",
    },
    "process": {
        "label": "処理",
        "w": 150,
        "h": 64,
        "fill": "#E8F0FE",
        "stroke": "#4A6FA5",
        "dark_fill": "#20324C",
        "dark_stroke": "#7FA8E2",
        "placeholder": "処理",
    },
    "decision": {
        "label": "分岐",
        "w": 160,
        "h": 100,
        "fill": "#FFF4E5",
        "stroke": "#C98A3B",
        "dark_fill": "#42321D",
        "dark_stroke": "#DFA75E",
        "placeholder": "条件?",
    },
    "io": {
        "label": "入出力",
        "w": 160,
        "h": 66,
        "fill": "#F3E8FD",
        "stroke": "#8A5CC0",
        "dark_fill": "#35284B",
        "dark_stroke": "#B18BE8",
        "placeholder": "入出力",
    },
    "subprocess": {
        "label": "定義済み処理",
        "w": 160,
        "h": 64,
        "fill": "#E8F0FE",
        "stroke": "#4A6FA5",
        "dark_fill": "#20324C",
        "dark_stroke": "#7FA8E2",
        "placeholder": "サブ処理",
    },
    "database": {
        "label": "データ",
        "w": 130,
        "h": 84,
        "fill": "#E5F5F6",
        "stroke": "#3C93A0",
        "dark_fill": "#1A3A40",
        "dark_stroke": "#5EB8C5",
        "placeholder": "データ",
    },
    "document": {
        "label": "書類",
        "w": 150,
        "h": 76,
        "fill": "#FEF6E0",
        "stroke": "#C0A02B",
        "dark_fill": "#3C351C",
        "dark_stroke": "#D4BA50",
        "placeholder": "書類",
    },
    "preparation": {
        "label": "準備",
        "w": 170,
        "h": 66,
        "fill": "#FBEAF0",
        "stroke": "#C0567E",
        "dark_fill": "#432530",
        "dark_stroke": "#E07FA3",
        "placeholder": "準備",
    },
    "manual": {
        "label": "手操作入力",
        "w": 160,
        "h": 66,
        "fill": "#EDEFF2",
        "stroke": "#6C7A8C",
        "dark_fill": "#2D3540",
        "dark_stroke": "#98A7BA",
        "placeholder": "手入力",
    },
    "connector": {
        "label": "結合子",
        "w": 60,
        "h": 60,
        "fill": "#F0F0F0",
        "stroke": "#7A7A7A",
        "dark_fill": "#343739",
        "dark_stroke": "#A9ADB1",
        "placeholder": "A",
    },
    "loop_start": {
        "label": "ループ始端",
        "w": 160,
        "h": 60,
        "fill": "#EAF3E1",
        "stroke": "#6D9440",
        "dark_fill": "#2A3820",
        "dark_stroke": "#9CC46B",
        "placeholder": "ループ開始",
    },
    "loop_end": {
        "label": "ループ終端",
        "w": 160,
        "h": 60,
        "fill": "#EAF3E1",
        "stroke": "#6D9440",
        "dark_fill": "#2A3820",
        "dark_stroke": "#9CC46B",
        "placeholder": "ループ終了",
    },
    "display": {
        "label": "表示",
        "w": 160,
        "h": 66,
        "fill": "#FDEDE6",
        "stroke": "#C8704A",
        "dark_fill": "#432C22",
        "dark_stroke": "#E3946F",
        "placeholder": "表示",
    },
    "manual_op": {
        "label": "手作業",
        "w": 160,
        "h": 66,
        "fill": "#EDEFF2",
        "stroke": "#6C7A8C",
        "dark_fill": "#2D3540",
        "dark_stroke": "#98A7BA",
        "placeholder": "手作業",
    },
    "offpage": {
        "label": "他ページ",
        "w": 64,
        "h": 64,
        "fill": "#F0F0F0",
        "stroke": "#7A7A7A",
        "dark_fill": "#343739",
        "dark_stroke": "#A9ADB1",
        "placeholder": "1",
    },
    "comment": {
        "label": "注釈",
        "w": 160,
        "h": 56,
        "fill": "#FFFFFF",
        "stroke": "#8A94A6",
        "dark_fill": "#232831",
        "dark_stroke": "#8B96A8",
        "placeholder": "コメント",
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
    "manual_op",
    "display",
    "loop_start",
    "loop_end",
    "connector",
    "offpage",
    "comment",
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

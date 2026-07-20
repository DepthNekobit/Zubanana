"""App-wide look & feel: stylesheet, palette icons and the app icon.

The chrome (menus, toolbar, status bar) stays neutral and calm so the
node colors — which encode meaning — remain the most colorful thing on
screen. Node colors themselves live in :mod:`bananode.constants`.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)

from .constants import EDGE_COLOR, NODE_TYPES

APP_QSS = """
QMainWindow { background: #FFFFFF; }
QGraphicsView { border: none; }

QMenuBar {
    background: #FFFFFF;
    border-bottom: 1px solid #E3E8F0;
    padding: 2px 6px;
}
QMenuBar::item { padding: 5px 10px; border-radius: 6px; color: #2A3442; }
QMenuBar::item:selected { background: #EDF2FA; }
QMenuBar::item:pressed { background: #E3EBF8; }

QMenu {
    background: #FFFFFF;
    border: 1px solid #D9E0EA;
    padding: 5px;
}
QMenu::item {
    padding: 6px 24px 6px 24px;
    border-radius: 6px;
    color: #2A3442;
}
QMenu::item:selected { background: #EAF1FE; }
QMenu::item:disabled { color: #A8B1BE; }
QMenu::separator { height: 1px; background: #ECF0F6; margin: 5px 8px; }

QToolBar {
    background: #FFFFFF;
    border: none;
    border-right: 1px solid #E3E8F0;
    padding: 8px 6px;
    spacing: 2px;
}
QToolBar::separator { background: #ECF0F6; height: 1px; margin: 8px 4px; }
QToolButton {
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 8px;
    color: #334052;
}
QToolButton:hover { background: #EFF3FA; }
QToolButton:pressed { background: #E6EDF9; }
QToolButton:checked {
    background: #E3EDFD;
    border: 1px solid #C3D5F6;
    color: #174EA6;
}

QStatusBar {
    background: #FFFFFF;
    border-top: 1px solid #E3E8F0;
    color: #66707A;
}
QStatusBar::item { border: none; }

QToolTip {
    background-color: #232E3F;
    color: #F5F7FA;
    border: none;
    padding: 5px 9px;
    font-size: 11px;
}

QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle:vertical,
QScrollBar::handle:horizontal { background: #C9D2DE; border-radius: 4px; }
QScrollBar::handle:vertical { min-height: 30px; }
QScrollBar::handle:horizontal { min-width: 30px; }
QScrollBar::handle:vertical:hover,
QScrollBar::handle:horizontal:hover { background: #AFBACA; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""


def apply_theme(app) -> None:
    """Fusion base style (consistent QSS rendering) + stylesheet + icon."""
    app.setStyle("Fusion")
    app.setStyleSheet(APP_QSS)
    app.setWindowIcon(app_icon())


def _pixmap(w: int, h: int) -> QPixmap:
    """Transparent pixmap rendered at 2x for crisp HiDPI icons."""
    pm = QPixmap(w * 2, h * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    return pm


def app_icon() -> QIcon:
    pm = _pixmap(32, 32)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    font = QFont("Segoe UI Emoji")
    font.setPointSize(18)
    painter.setFont(font)
    painter.drawText(QRectF(0, 0, 32, 32), Qt.AlignCenter, "\U0001F34C")
    painter.end()
    return QIcon(pm)


def node_type_icon(node_type: str) -> QIcon:
    """A mini preview of the node shape, shown in the left palette."""
    from .items import NodeItem  # local import to avoid an import cycle

    meta = NODE_TYPES[node_type]
    node = NodeItem(node_type)
    box_w, box_h = 32.0, 22.0
    s = min((box_w - 5) / node.width, (box_h - 5) / node.height)
    tr = QTransform().scale(s, s)
    shape = tr.map(node._shape_path())
    br = shape.boundingRect()

    pm = _pixmap(int(box_w), int(box_h))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.translate(
        (box_w - br.width()) / 2 - br.left(),
        (box_h - br.height()) / 2 - br.top(),
    )
    painter.setBrush(QColor(meta["fill"]))
    painter.setPen(QPen(QColor(meta["stroke"]), 1.4))
    painter.drawPath(shape)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor(meta["stroke"]), 1.1))
    for deco in node._decoration_paths():
        painter.drawPath(tr.map(deco))
    painter.end()
    return QIcon(pm)


def edge_style_icon(style: str) -> QIcon:
    """A mini preview of an edge routing style."""
    pm = _pixmap(32, 22)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(EDGE_COLOR), 1.8)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)

    p1, p2 = QPointF(5, 17), QPointF(27, 5)
    path = QPainterPath(p1)
    if style == "orthogonal":
        path.lineTo(QPointF(16, 17))
        path.lineTo(QPointF(16, 5))
        path.lineTo(p2)
    elif style == "curved":
        path.cubicTo(QPointF(18, 17), QPointF(14, 5), p2)
    else:  # straight
        path.lineTo(p2)
    painter.drawPath(path)
    painter.end()
    return QIcon(pm)

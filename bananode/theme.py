"""App-wide look & feel: stylesheet, palette icons and the app icon.

The chrome (menus, toolbar, status bar) stays neutral and calm so the
node colors — which encode meaning — remain the most colorful thing on
screen. The colors of both themes live in :mod:`bananode.colors`.
"""

from __future__ import annotations

from dataclasses import asdict
from string import Template

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QTransform,
)

from . import colors

# $names are fields of colors.Colors.
APP_QSS = Template("""
QMainWindow { background: $chrome; }
QGraphicsView { border: none; }

QMenuBar {
    background: $chrome;
    border-bottom: 1px solid $chrome_border;
    padding: 2px 6px;
}
QMenuBar::item { padding: 5px 10px; border-radius: 6px; color: $chrome_text; }
QMenuBar::item:selected { background: $chrome_hover; }
QMenuBar::item:pressed { background: $chrome_pressed; }

QMenu {
    background: $chrome;
    border: 1px solid $chrome_border;
    padding: 5px;
}
QMenu::item {
    padding: 6px 24px 6px 24px;
    border-radius: 6px;
    color: $chrome_text;
}
QMenu::item:selected { background: $chrome_hover; }
QMenu::item:disabled { color: $chrome_disabled; }
QMenu::separator { height: 1px; background: $chrome_line; margin: 5px 8px; }

QToolBar {
    background: $chrome;
    border: none;
    border-right: 1px solid $chrome_border;
    padding: 8px 6px;
    spacing: 2px;
}
QToolBar::separator { background: $chrome_line; height: 1px; margin: 8px 4px; }
QToolButton {
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 8px;
    color: $chrome_text;
}
QWidget#palettePanel QToolButton { padding: 3px 2px 2px 2px; font-size: 11px; }
QToolButton:hover { background: $chrome_hover; }
QToolButton:pressed { background: $chrome_pressed; }
QToolButton:checked {
    background: $chrome_checked;
    border: 1px solid $chrome_checked_border;
    color: $chrome_checked_text;
}

QStatusBar {
    background: $chrome;
    border-top: 1px solid $chrome_border;
    color: $chrome_muted;
}
QStatusBar::item { border: none; }

QLabel#paletteTitle {
    color: $chrome_muted;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 4px 2px 2px;
}
QLabel#statusHint { color: $chrome_muted; font-size: 11px; }
QLabel#statusZoom { color: $chrome_muted; font-size: 11px; padding-right: 6px; }

QToolTip {
    background-color: $tooltip;
    color: $tooltip_text;
    border: none;
    padding: 5px 9px;
    font-size: 11px;
}

QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle:vertical,
QScrollBar::handle:horizontal { background: $scrollbar; border-radius: 4px; }
QScrollBar::handle:vertical { min-height: 30px; }
QScrollBar::handle:horizontal { min-width: 30px; }
QScrollBar::handle:vertical:hover,
QScrollBar::handle:horizontal:hover { background: $scrollbar_hover; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
""")


def _settings() -> QSettings:
    return QSettings(QSettings.defaultFormat(), QSettings.UserScope, "Bananode", "Bananode")


def saved_dark_mode() -> bool:
    """The theme chosen last time; light unless dark mode was switched on."""
    return _settings().value("dark_mode", False, type=bool)


def save_dark_mode(dark: bool) -> None:
    _settings().setValue("dark_mode", dark)


def apply_theme(app, dark: bool = False) -> None:
    """Fusion base style (consistent QSS rendering) + colors + icon."""
    colors.use(colors.DARK if dark else colors.LIGHT)
    c = colors.current()
    app.setStyle("Fusion")
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):  # Qt 6.8+: also colors the title bar
        hints.setColorScheme(Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light)
    app.setPalette(_widget_palette(c))
    app.setStyleSheet(APP_QSS.substitute(asdict(c)))
    app.setWindowIcon(app_icon())


def _widget_palette(c: colors.Colors) -> QPalette:
    """Colors for what the stylesheet leaves alone, such as dialogs."""
    palette = QPalette(QColor(c.chrome_hover), QColor(c.chrome))
    for role, value in (
        (QPalette.WindowText, c.chrome_text),
        (QPalette.Text, c.chrome_text),
        (QPalette.ButtonText, c.chrome_text),
        (QPalette.PlaceholderText, c.chrome_disabled),
        (QPalette.Base, c.field),
        (QPalette.AlternateBase, c.chrome_hover),
        (QPalette.Highlight, c.selection),
        (QPalette.HighlightedText, "#FFFFFF" if not c.dark else "#101318"),
        (QPalette.ToolTipBase, c.tooltip),
        (QPalette.ToolTipText, c.tooltip_text),
    ):
        palette.setColor(role, QColor(value))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(c.chrome_disabled))
    return palette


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

    fill, stroke = colors.current().node(node_type)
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
    painter.setBrush(QColor(fill))
    painter.setPen(Qt.NoPen if node_type == "comment" else QPen(QColor(stroke), 1.4))
    painter.drawPath(shape)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor(stroke), 1.1))
    for deco in node._decoration_paths():
        painter.drawPath(tr.map(deco))
    if node_type == "comment":  # a bracket alone says little: hint at the text
        for y, end in ((0.35, 0.85), (0.65, 0.65)):
            y *= br.height()
            painter.drawLine(QPointF(br.width() * 0.25, y), QPointF(br.width() * end, y))
    painter.end()
    return QIcon(pm)


def node_drag_pixmap(node_type: str, scale: float, pixel_ratio: float) -> QPixmap:
    """The node as it will appear on the canvas, to carry along under the cursor."""
    from .items import NodeItem

    node = NodeItem(node_type)
    pad = 4.0
    w, h = (node.width + 2 * pad) * scale, (node.height + 2 * pad) * scale
    pm = QPixmap(round(w * pixel_ratio), round(h * pixel_ratio))
    pm.setDevicePixelRatio(pixel_ratio)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setOpacity(0.8)
    painter.scale(scale, scale)
    painter.translate(pad, pad)
    node.paint(painter, None)
    painter.end()
    return pm


def edge_style_icon(style: str) -> QIcon:
    """A mini preview of an edge routing style."""
    pm = _pixmap(32, 22)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(colors.current().edge), 1.8)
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


def topic_icon(name: str) -> QIcon:
    """Palette icons for mind maps: "child", "sibling", "fold" or "balance"."""
    c = colors.current()
    old, new = QColor(c.chrome_muted), QColor(c.selection)
    pm = _pixmap(32, 22)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)

    def topic(x: float, y: float, color: QColor, width: float = 9.0):
        painter.setPen(QPen(color, 1.4))
        fill = QColor(color)
        fill.setAlpha(50)
        painter.setBrush(fill)
        painter.drawRoundedRect(QRectF(x, y - 3, width, 6), 2, 2)

    def link(x1: float, y1: float, x2: float, y2: float, color: QColor):
        path = QPainterPath(QPointF(x1, y1))
        middle = (x1 + x2) / 2
        path.cubicTo(QPointF(middle, y1), QPointF(middle, y2), QPointF(x2, y2))
        painter.setPen(QPen(color, 1.4))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

    if name == "child":
        link(12, 11, 20, 11, new)
        topic(3, 11, old)
        topic(20, 11, new)
    elif name == "sibling":
        link(12, 11, 20, 5, old)
        link(12, 11, 20, 17, new)
        topic(3, 11, old)
        topic(20, 5, old)
        topic(20, 17, new)
    elif name == "fold":
        link(23, 11, 30, 5, old)
        link(23, 11, 30, 17, old)
        topic(3, 11, old, 12)
        painter.setPen(QPen(new, 1.4))
        painter.drawEllipse(QPointF(19, 11), 4, 4)
        painter.drawLine(QPointF(17, 11), QPointF(21, 11))
    else:
        for x, end in ((20, 24), (12, 8)):
            link(x, 11, end, 5, new)
            link(x, 11, end, 17, new)
        topic(12, 11, old, 8)
        for x in (2, 24):
            topic(x, 5, new, 6)
            topic(x, 17, new, 6)
    painter.end()
    return QIcon(pm)

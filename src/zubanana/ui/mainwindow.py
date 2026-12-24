"""The application main window: menus, toolbar and file actions."""

from __future__ import annotations

import os
from typing import NamedTuple

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QDrag, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QGridLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QToolBar,
    QToolButton,
    QWidget,
)

from .. import __app_name__, __url__, __version__, colors, io
from ..canvas.view import NODE_MIME, CanvasView
from ..constants import (
    EDGE_STYLE_ORDER,
    EDGE_STYLES,
    NODE_TYPE_ORDER,
    NODE_TYPES,
    PROJECT_EXTENSION,
)
from ..flowchart.scene import FlowScene
from ..mindmap.scene import MindScene
from .theme import (
    apply_theme,
    edge_style_icon,
    node_drag_pixmap,
    node_type_icon,
    save_dark_mode,
    topic_icon,
)

PROJECT_FILTER = f"Zubanana プロジェクト (*.{PROJECT_EXTENSION})"

# The LGPL asks for the notice about Qt and for a pointer to its license text.
ABOUT = f"""<h3>{__app_name__} {__version__}</h3>
<p>フローチャートとマインドマップを気軽に作れるエディタ</p>
<p>Copyright © 2026 DepthNekobit<br>MIT License で公開しています。<br>
<a href="{__url__}">{__url__}</a></p>
<p>このソフトウェアは Qt と Qt for Python（PySide6）を使用しています。<br>
Copyright © The Qt Company Ltd. and other contributors<br>
これらは GNU LGPL version 3 のもとで利用しています。</p>
<p>ライセンスの全文と Qt のソースコードの入手先:<br>
<a href="{__url__}/blob/main/THIRD_PARTY_NOTICES.md">THIRD_PARTY_NOTICES.md</a>
（Windows 版では、アプリと同じフォルダにも入っています）</p>"""


class _Texts(NamedTuple):
    """What the window says differently for each type of document."""

    arrange: str
    hint: str
    help: str


_TEXTS = {
    FlowScene.kind: _Texts(
        arrange="自動整列",
        hint="図形をドラッグ / ダブルクリック: ノード追加 ／ 端の○をドラッグ: 接続 ／ "
        "選択して入力: ラベル編集 ／ 矢印を選択: 線の位置を調整",
        help="・左の図形をキャンバスへドラッグ: その場所にノードを作成\n"
        "・空白をダブルクリック: 選んでいる図形でノードを作成（その場で文字入力）\n"
        "・ノードにマウスを乗せて端の○からドラッグ: 矢印で接続\n"
        "  （空白で離すと新しいノードを作って自動接続）\n"
        "・ノードをダブルクリック: その場でラベルを編集（Enterで確定 / Escで取消）\n"
        "・ノードを選択して F2 / Enter、または文字を打つ: すぐにラベルを入力\n"
        "・矢印もダブルクリック、または選んで文字を打つ: ラベル（Yes/No など）を入力\n"
        "・矢印をクリックして選択: 両端の●をドラッグでつなぐ位置（上下左右）を変更、\n"
        "  途中の■をドラッグで線をずらす\n"
        "・矢印を右クリック: 線のスタイル（カクカク/直線/曲線）やつなぐ位置を変更、\n"
        "  「線の位置を自動に戻す」\n"
        "・右クリック: 種類変更 / 削除\n"
        "・ドラッグで移動、Delete で削除\n"
        "・Ctrl+Z 元に戻す / Ctrl+Y やり直し\n"
        "・Ctrl+C コピー / Ctrl+V 貼り付け / Ctrl+D 複製\n"
        "・「編集 → 自動整列」で上から下へ自動レイアウト（全体を表示します）\n"
        "・左パレット「線」: 選んでいる矢印と、これから引く矢印の線の種類\n"
        "・空白ドラッグ/中ボタン: 画面移動、ホイール: 拡大縮小\n"
        "・Ctrl+1 全体を表示 / Ctrl+0 等倍に戻す\n"
        "・「表示 → ダークモード」で暗い配色に切り替え（書き出す画像は明るい配色のまま）",
    ),
    MindScene.kind: _Texts(
        arrange="左右のバランスを整える",
        hint="Tab: 子を追加 ／ Enter: 兄弟を追加 ／ 選択して入力: 書き換え ／ "
        "矢印キー: 移動 ／ ドラッグ: 付け替え ／ Ctrl+/: 開閉",
        help="・Tab: 選んだトピックに子を追加（入力中に押すと、確定して子を追加）\n"
        "・Enter: 兄弟を下に追加 / Shift+Enter: 上に追加\n"
        "・空白をダブルクリック: その側に新しい枝を追加\n"
        "・トピックの端の＋: 子を追加、−: 枝を折りたたむ、数字: 枝を開く（Ctrl+/）\n"
        "・ダブルクリック / F2: 文字を編集（Enter で確定、Shift+Enter で改行、Esc で取消）\n"
        "・トピックを選択して文字を打つ: 書き換え\n"
        "・矢印キー: 隣のトピックへ移動\n"
        "・ドラッグ: ほかの枝へ付け替え、並べ替え（Esc で中止）\n"
        "・Alt+↑ / Alt+↓: 順番を入れ替え\n"
        "・Delete: 枝ごと削除\n"
        "・Ctrl+Z 元に戻す / Ctrl+Y やり直し\n"
        "・Ctrl+C コピー / Ctrl+V 選んだトピックの下に貼り付け / Ctrl+D 複製\n"
        "・位置は自動で決まります。「編集 → 左右のバランスを整える」で枝を左右に振り分け\n"
        "・空白ドラッグ/中ボタン: 画面移動、ホイール: 拡大縮小\n"
        "・Ctrl+1 全体を表示 / Ctrl+0 等倍に戻す",
    ),
}


class _ShapeDrag(QObject):
    """Lets a palette button be dragged onto the canvas to place its shape.

    A plain click still works as before and only picks the shape.
    """

    def __init__(self, button, node_type: str, view: CanvasView):
        super().__init__(button)
        self._button = button
        self._node_type = node_type
        self._view = view
        self._pressed_at = None
        button.installEventFilter(self)

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._pressed_at = event.position().toPoint()
        elif kind == QEvent.MouseButtonRelease:
            self._pressed_at = None
        elif kind == QEvent.MouseMove and self._pressed_at is not None:
            moved = event.position().toPoint() - self._pressed_at
            if moved.manhattanLength() >= QApplication.startDragDistance():
                self._pressed_at = None
                self._button.setDown(False)  # the drag swallows the release
                self._start()
                return True
        return False

    def _start(self):
        data = QMimeData()
        data.setData(NODE_MIME, self._node_type.encode())
        pixmap = node_drag_pixmap(
            self._node_type,
            self._view.transform().m11(),
            self._view.devicePixelRatioF(),
        )
        drag = QDrag(self._button)
        drag.setMimeData(data)
        drag.setPixmap(pixmap)
        size = pixmap.deviceIndependentSize()
        drag.setHotSpot(QPoint(round(size.width() / 2), round(size.height() / 2)))
        drag.exec(Qt.CopyAction)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # One scene per type of document; only one of them is in use.
        self._scenes = {s.kind: s for s in (FlowScene(self), MindScene(self))}
        self.scene = self._scenes[FlowScene.kind]
        self.view = CanvasView(self.scene, self)
        self.setCentralWidget(self.view)
        self.current_path: str | None = None
        for scene in self._scenes.values():
            scene.dirtyChanged.connect(self._show_unsaved)

        self._build_menu()
        self._build_toolbar()
        self._build_statusbar()
        self._use_scene(FlowScene.kind)
        self.resize(1100, 760)
        self._update_title()

    # -- UI construction ----------------------------------------------------
    def _build_menu(self):
        bar = self.menuBar()

        file_menu = bar.addMenu("ファイル")
        new_menu = file_menu.addMenu("新規")
        self._add_action(
            new_menu, "フローチャート", lambda: self.new_project(), QKeySequence.New
        )
        self._add_action(
            new_menu,
            "マインドマップ",
            lambda: self.new_project(MindScene.kind),
            "Ctrl+Shift+N",
        )
        self._add_action(file_menu, "開く…", self.open_project, QKeySequence.Open)
        self._add_action(file_menu, "保存", self.save_project, QKeySequence.Save)
        self._add_action(
            file_menu, "名前を付けて保存…", self.save_project_as, QKeySequence.SaveAs
        )
        file_menu.addSeparator()
        export_menu = file_menu.addMenu("エクスポート")
        self._add_action(export_menu, "PNG 画像…", self.export_png)
        self._add_action(export_menu, "PDF…", self.export_pdf)
        self._add_action(export_menu, "SVG…", self.export_svg)
        file_menu.addSeparator()
        # Not QKeySequence.Quit: on Windows that is a key hardly any keyboard has.
        self._add_action(file_menu, "終了", self.close, "Ctrl+Q")

        edit_menu = bar.addMenu("編集")
        # No accelerators here: the canvas view handles these keys itself so
        # they don't get hijacked while a label is being edited.
        self._add_action(edit_menu, "元に戻す (Ctrl+Z)", lambda: self.scene.history.undo())
        self._add_action(edit_menu, "やり直し (Ctrl+Y)", lambda: self.scene.history.redo())
        edit_menu.addSeparator()
        self._add_action(edit_menu, "コピー (Ctrl+C)", lambda: self.scene.copy_selected())
        self._add_action(edit_menu, "貼り付け (Ctrl+V)", lambda: self.scene.paste_clipboard())
        self._add_action(edit_menu, "複製 (Ctrl+D)", lambda: self.scene.duplicate_selected())
        edit_menu.addSeparator()
        self._add_action(edit_menu, "選択を削除 (Delete)", lambda: self.scene.delete_selected())
        self._arrange_action = self._add_action(edit_menu, "", self.arrange)

        view_menu = bar.addMenu("表示")
        self._add_action(view_menu, "拡大", self.view.zoom_in, QKeySequence.ZoomIn)
        self._add_action(view_menu, "縮小", self.view.zoom_out, QKeySequence.ZoomOut)
        self._add_action(view_menu, "等倍に戻す", self.view.reset_zoom, "Ctrl+0")
        view_menu.addSeparator()
        self._add_action(view_menu, "全体を表示", self.view.fit_all, "Ctrl+1")
        view_menu.addSeparator()
        self._dark_action = QAction("ダークモード", self)
        self._dark_action.setCheckable(True)
        self._dark_action.setChecked(colors.current().dark)
        self._dark_action.toggled.connect(self.set_dark_mode)
        view_menu.addAction(self._dark_action)

        help_menu = bar.addMenu("ヘルプ")
        self._add_action(help_menu, "使い方", self._show_help, QKeySequence.HelpContents)
        help_menu.addSeparator()
        self._add_action(help_menu, f"{__app_name__} について", self._show_about)
        self._add_action(help_menu, "Qt について", QApplication.aboutQt)

    def _build_toolbar(self):
        toolbar = QToolBar("パレット")
        toolbar.setMovable(False)
        self.addToolBar(Qt.LeftToolBarArea, toolbar)
        # What to show on the toolbar for each type of document.
        self._palettes = {
            FlowScene.kind: self._build_shape_palette(toolbar),
            MindScene.kind: self._build_topic_palette(toolbar),
        }

    def _build_topic_palette(self, toolbar) -> list[QAction]:
        scene = self._scenes[MindScene.kind]
        self._topic_actions = []
        for icon, text, slot, tip in (
            ("child", "子を追加", scene.add_to_selected, "選んだトピックに子を追加 (Tab)"),
            ("sibling", "兄弟を追加", scene.add_beside_selected, "同じ段に追加 (Enter)"),
            ("fold", "枝を開閉", scene.toggle_selected, "枝を折りたたむ / 開く (Ctrl+/)"),
            ("balance", "左右を整える", self.arrange, "枝を左右に均等に振り分ける"),
        ):
            act = QAction(topic_icon(icon), text, self)
            act.setData(icon)
            act.setToolTip(tip)
            act.triggered.connect(lambda checked=False, s=slot: self._on_canvas(s))
            self._topic_actions.append(act)
        return [
            toolbar.addWidget(self._toolbar_label("トピック")),
            toolbar.addWidget(self._button_grid(self._topic_actions, columns=2)),
        ]

    def _on_canvas(self, slot):
        """Run a palette command; typing goes on on the canvas afterwards."""
        self.view.setFocus()
        slot()

    def _build_shape_palette(self, toolbar) -> list[QAction]:
        scene = self._scenes[FlowScene.kind]
        parts = [toolbar.addWidget(self._toolbar_label("図形"))]
        self._type_group = QActionGroup(self)
        self._type_group.setExclusive(True)
        for node_type in NODE_TYPE_ORDER:
            meta = NODE_TYPES[node_type]
            act = QAction(node_type_icon(node_type), meta["label"], self)
            act.setCheckable(True)
            act.setData(node_type)
            act.setChecked(node_type == scene.default_type())
            act.setToolTip(
                f"{meta['label']}: キャンバスへドラッグして配置\n"
                "（クリックで選び、空白をダブルクリックしても追加できます）"
            )
            act.triggered.connect(lambda checked, t=node_type: scene.set_default_type(t))
            self._type_group.addAction(act)
        shapes = self._button_grid(self._type_group.actions(), columns=2)
        for button in shapes.findChildren(QToolButton):
            _ShapeDrag(button, button.defaultAction().data(), self.view)
        parts.append(toolbar.addWidget(shapes))

        parts.append(toolbar.addSeparator())
        parts.append(toolbar.addWidget(self._toolbar_label("線")))
        self._style_group = QActionGroup(self)
        self._style_group.setExclusive(True)
        for style in EDGE_STYLE_ORDER:
            act = QAction(edge_style_icon(style), EDGE_STYLES[style], self)
            act.setCheckable(True)
            act.setData(style)
            act.setChecked(style == scene.default_edge_style())
            act.setToolTip(
                f"線: {EDGE_STYLES[style]}\n（選んでいる矢印と、これから引く矢印に使います）"
            )
            act.triggered.connect(lambda checked, s=style: scene.choose_edge_style(s))
            self._style_group.addAction(act)
        styles = self._button_grid(self._style_group.actions(), columns=3)
        parts.append(toolbar.addWidget(styles))
        return parts

    @staticmethod
    def _button_grid(actions, columns: int) -> QWidget:
        """Palette buttons (icon above name) in rows of ``columns``."""
        panel = QWidget()
        panel.setObjectName("palettePanel")
        grid = QGridLayout(panel)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        for i, act in enumerate(actions):
            button = QToolButton()
            button.setDefaultAction(act)
            button.setIconSize(QSize(32, 22))
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setFixedWidth(168 // columns)
            grid.addWidget(button, i // columns, i % columns)
        return panel

    def _build_statusbar(self):
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self._hint_label = QLabel()
        self._hint_label.setObjectName("statusHint")
        sb.addWidget(self._hint_label)
        self._zoom_label = QLabel("100%")
        self._zoom_label.setObjectName("statusZoom")
        sb.addPermanentWidget(self._zoom_label)
        self.view.zoomChanged.connect(self._set_zoom_text)

    def _set_zoom_text(self, scale: float):
        self._zoom_label.setText(f"{round(scale * 100)}%")

    def _toolbar_label(self, text: str) -> QWidget:
        label = QLabel(f" {text} ")
        label.setObjectName("paletteTitle")
        return label

    def set_dark_mode(self, dark: bool):
        self.scene.finish_active_edit()
        apply_theme(QApplication.instance(), dark)
        for act in self._type_group.actions():
            act.setIcon(node_type_icon(act.data()))
        for act in self._style_group.actions():
            act.setIcon(edge_style_icon(act.data()))
        for act in self._topic_actions:
            act.setIcon(topic_icon(act.data()))
        self.view.refresh_colors()
        save_dark_mode(dark)

    def _add_action(self, menu, text, slot, shortcut=None):
        act = QAction(text, self)
        act.triggered.connect(slot)
        if shortcut is not None:
            act.setShortcut(shortcut)
        menu.addAction(act)
        return act

    def _use_scene(self, kind: str):
        """Set the canvas, palette and texts up for a type of document."""
        scene = self._scenes[kind]
        if scene is not self.scene:
            self.scene = scene
            self.view.show_scene(scene)
        for name, parts in self._palettes.items():
            for part in parts:
                part.setVisible(name == kind)
        self._arrange_action.setText(_TEXTS[kind].arrange)
        self._hint_label.setText(_TEXTS[kind].hint)

    def arrange(self):
        """Lay the document out anew and show the result, wherever it ended up."""
        self.scene.auto_layout()
        self.view.fit_all()

    # -- file actions -------------------------------------------------------
    def new_project(self, kind: str = FlowScene.kind):
        if not self._confirm_discard():
            return
        self._use_scene(kind)
        self.scene.clear_all()
        self.scene.set_clean()
        self.scene.reset_history()
        self.current_path = None
        self._update_title()
        self.view.reset_zoom()
        self.view.centerOn(0, 0)
        self.view.setFocus()

    def open_project(self):
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "開く", "", PROJECT_FILTER)
        if not path:
            return
        try:
            kind = io.project_kind(path)
            if kind not in self._scenes:
                raise ValueError("新しいバージョンの Zubanana で作られたファイルです")
            io.load_project(self._scenes[kind], path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "エラー", f"読み込みに失敗しました:\n{exc}")
            return
        self._use_scene(kind)
        self.scene.reset_history()
        self.current_path = path
        self._update_title()
        self.view.fit_all()

    def save_project(self) -> bool:
        if self.current_path is None:
            return self.save_project_as()
        return self._write_project(self.current_path)

    def save_project_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(self, "名前を付けて保存", "", PROJECT_FILTER)
        if not path:
            return False
        if not path.endswith(f".{PROJECT_EXTENSION}"):
            path += f".{PROJECT_EXTENSION}"
        if self._write_project(path):
            self.current_path = path
            self._update_title()
            return True
        return False

    def _write_project(self, path: str) -> bool:
        try:
            io.save_project(self.scene, path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "エラー", f"保存に失敗しました:\n{exc}")
            return False
        return True

    def export_png(self):
        path = self._ask_export_path("PNG 画像 (*.png)", ".png")
        if path and not io.export_png(self.scene, path):
            self._export_failed()

    def export_pdf(self):
        path = self._ask_export_path("PDF (*.pdf)", ".pdf")
        if path and not io.export_pdf(self.scene, path):
            self._export_failed()

    def export_svg(self):
        path = self._ask_export_path("SVG (*.svg)", ".svg")
        if path and not io.export_svg(self.scene, path):
            self._export_failed()

    def _ask_export_path(self, file_filter: str, ext: str) -> str | None:
        path, _ = QFileDialog.getSaveFileName(self, "エクスポート", "", file_filter)
        if not path:
            return None
        if not path.lower().endswith(ext):
            path += ext
        return path

    def _export_failed(self):
        QMessageBox.information(
            self, "エクスポート", "図が空のためエクスポートできませんでした。"
        )

    # -- helpers ------------------------------------------------------------
    def _confirm_discard(self) -> bool:
        self.scene.finish_active_edit()
        if not self.scene.is_dirty():
            return True
        reply = QMessageBox.question(
            self,
            "確認",
            "保存されていない変更があります。保存しますか?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        if reply == QMessageBox.Save:
            return self.save_project()
        return reply == QMessageBox.Discard

    def _update_title(self):
        name = os.path.basename(self.current_path) if self.current_path else "無題"
        # Qt puts a * in place of [*] while there are unsaved changes.
        self.setWindowTitle(f"{name}[*] - {__app_name__} {__version__}")
        self._show_unsaved()

    def _show_unsaved(self):
        self.setWindowModified(self.scene.is_dirty())

    def _show_help(self):
        QMessageBox.information(
            self,
            "使い方",
            _TEXTS[self.scene.kind].help,
        )

    def _show_about(self):
        QMessageBox.about(self, f"{__app_name__} について", ABOUT)

    def closeEvent(self, event):
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()

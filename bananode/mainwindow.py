"""The application main window: menus, toolbar and file actions."""

from __future__ import annotations

import os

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

from . import __app_name__, __version__, colors, io
from .constants import (
    EDGE_STYLES,
    EDGE_STYLE_ORDER,
    NODE_TYPES,
    NODE_TYPE_ORDER,
    PROJECT_EXTENSION,
)
from .scene import FlowScene
from .theme import (
    apply_theme,
    edge_style_icon,
    node_drag_pixmap,
    node_type_icon,
    save_dark_mode,
)
from .view import NODE_MIME, FlowView

PROJECT_FILTER = f"Bananode プロジェクト (*.{PROJECT_EXTENSION})"


class _ShapeDrag(QObject):
    """Lets a palette button be dragged onto the canvas to place its shape.

    A plain click still works as before and only picks the shape.
    """

    def __init__(self, button, node_type: str, view: FlowView):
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
        self.scene = FlowScene(self)
        self.view = FlowView(self.scene, self)
        self.setCentralWidget(self.view)
        self.current_path: str | None = None

        self._build_menu()
        self._build_toolbar()
        self._build_statusbar()
        self.resize(1100, 760)
        self._update_title()

    # -- UI construction ----------------------------------------------------
    def _build_menu(self):
        bar = self.menuBar()

        file_menu = bar.addMenu("ファイル")
        self._add_action(file_menu, "新規", self.new_project, QKeySequence.New)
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
        self._add_action(file_menu, "終了", self.close, QKeySequence.Quit)

        edit_menu = bar.addMenu("編集")
        # No accelerators here: the canvas view handles these keys itself so
        # they don't get hijacked while a label is being edited.
        self._add_action(edit_menu, "元に戻す (Ctrl+Z)", self.scene.history.undo)
        self._add_action(edit_menu, "やり直し (Ctrl+Y)", self.scene.history.redo)
        edit_menu.addSeparator()
        self._add_action(edit_menu, "コピー (Ctrl+C)", self.scene.copy_selected)
        self._add_action(edit_menu, "貼り付け (Ctrl+V)", self.scene.paste_clipboard)
        self._add_action(edit_menu, "複製 (Ctrl+D)", self.scene.duplicate_selected)
        edit_menu.addSeparator()
        self._add_action(edit_menu, "選択を削除 (Delete)", self.scene.delete_selected)
        self._add_action(edit_menu, "自動整列", self.scene.auto_layout)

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

    def _build_toolbar(self):
        toolbar = QToolBar("ノード")
        toolbar.setMovable(False)
        self.addToolBar(Qt.LeftToolBarArea, toolbar)

        toolbar.addWidget(self._toolbar_label("図形"))
        self._type_group = QActionGroup(self)
        self._type_group.setExclusive(True)
        for node_type in NODE_TYPE_ORDER:
            meta = NODE_TYPES[node_type]
            act = QAction(node_type_icon(node_type), meta["label"], self)
            act.setCheckable(True)
            act.setData(node_type)
            act.setChecked(node_type == self.scene.default_type())
            act.setToolTip(
                f"{meta['label']}: キャンバスへドラッグして配置\n"
                "（クリックで選び、空白をダブルクリックしても追加できます）"
            )
            act.triggered.connect(
                lambda checked, t=node_type: self.scene.set_default_type(t)
            )
            self._type_group.addAction(act)
        shapes = self._button_grid(self._type_group.actions(), columns=2)
        for button in shapes.findChildren(QToolButton):
            _ShapeDrag(button, button.defaultAction().data(), self.view)
        toolbar.addWidget(shapes)

        toolbar.addSeparator()
        toolbar.addWidget(self._toolbar_label("線"))
        self._style_group = QActionGroup(self)
        self._style_group.setExclusive(True)
        for style in EDGE_STYLE_ORDER:
            act = QAction(edge_style_icon(style), EDGE_STYLES[style], self)
            act.setCheckable(True)
            act.setData(style)
            act.setChecked(style == self.scene.default_edge_style())
            act.setToolTip(f"新しい矢印の線: {EDGE_STYLES[style]}")
            act.triggered.connect(
                lambda checked, s=style: self.scene.set_default_edge_style(s)
            )
            self._style_group.addAction(act)
        toolbar.addWidget(self._button_grid(self._style_group.actions(), columns=3))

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
        hint = QLabel(
            "図形をドラッグ / ダブルクリック: ノード追加 ／ 端の○をドラッグ: 接続 ／ "
            "選択して入力: ラベル編集 ／ 矢印を選択: 線の位置を調整"
        )
        hint.setObjectName("statusHint")
        sb.addWidget(hint)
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
        self.view.refresh_colors()
        save_dark_mode(dark)

    def _add_action(self, menu, text, slot, shortcut=None):
        act = QAction(text, self)
        act.triggered.connect(slot)
        if shortcut is not None:
            act.setShortcut(shortcut)
        menu.addAction(act)
        return act

    # -- file actions -------------------------------------------------------
    def new_project(self):
        if not self._confirm_discard():
            return
        self.scene.clear_all()
        self.scene.set_clean()
        self.scene.reset_history()
        self.current_path = None
        self._update_title()

    def open_project(self):
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "開く", "", PROJECT_FILTER)
        if not path:
            return
        try:
            io.load_project(self.scene, path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "エラー", f"読み込みに失敗しました:\n{exc}")
            return
        self.scene.reset_history()
        self.current_path = path
        self._update_title()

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
        self.setWindowTitle(f"{name} - {__app_name__} {__version__}")

    def _show_help(self):
        QMessageBox.information(
            self,
            "使い方",
            "・左の図形をキャンバスへドラッグ: その場所にノードを作成\n"
            "・空白をダブルクリック: 選んでいる図形でノードを作成（その場で文字入力）\n"
            "・ノードにマウスを乗せて端の○からドラッグ: 矢印で接続\n"
            "  （空白で離すと新しいノードを作って自動接続）\n"
            "・ノードをダブルクリック: その場でラベルを編集（Enterで確定 / Escで取消）\n"
            "・ノードを選択して F2 / Enter、または文字を打つ: すぐにラベルを入力\n"
            "・矢印をダブルクリック: ラベル（Yes/No など）を編集\n"
            "・矢印をクリックして選択: 両端の●をドラッグでつなぐ位置（上下左右）を変更、\n"
            "  途中の■をドラッグで線をずらす\n"
            "・矢印を右クリック: 線のスタイル（カクカク/直線/曲線）やつなぐ位置を変更、\n"
            "  「線の位置を自動に戻す」\n"
            "・右クリック: 種類変更 / 削除\n"
            "・ドラッグで移動、Delete で削除\n"
            "・Ctrl+Z 元に戻す / Ctrl+Y やり直し\n"
            "・Ctrl+C コピー / Ctrl+V 貼り付け / Ctrl+D 複製\n"
            "・「編集 → 自動整列」で上から下へ自動レイアウト\n"
            "・左パレット「線」: 新しい矢印の既定スタイル（初期はカクカク）\n"
            "・空白ドラッグ/中ボタン: 画面移動、ホイール: 拡大縮小\n"
            "・Ctrl+1 全体を表示 / Ctrl+0 等倍に戻す\n"
            "・「表示 → ダークモード」で暗い配色に切り替え（書き出す画像は明るい配色のまま）",
        )

    def closeEvent(self, event):
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()

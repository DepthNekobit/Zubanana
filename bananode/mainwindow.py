"""The application main window: menus, toolbar and file actions."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QToolBar,
    QWidget,
)

from . import __app_name__, __version__, io
from .constants import NODE_TYPES, NODE_TYPE_ORDER, PROJECT_EXTENSION
from .scene import FlowScene
from .view import FlowView

PROJECT_FILTER = f"Bananode プロジェクト (*.{PROJECT_EXTENSION})"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.scene = FlowScene(self)
        self.view = FlowView(self.scene, self)
        self.setCentralWidget(self.view)
        self.current_path: str | None = None

        self._build_menu()
        self._build_toolbar()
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
        # No Delete accelerator here: the canvas view handles the Delete key
        # itself so it doesn't hijack Delete while a label is being edited.
        self._add_action(edit_menu, "選択を削除 (Delete)", self.scene.delete_selected)

        view_menu = bar.addMenu("表示")
        self._add_action(view_menu, "拡大", self.view.zoom_in, QKeySequence.ZoomIn)
        self._add_action(view_menu, "縮小", self.view.zoom_out, QKeySequence.ZoomOut)
        self._add_action(view_menu, "等倍に戻す", self.view.reset_zoom, "Ctrl+0")

        help_menu = bar.addMenu("ヘルプ")
        self._add_action(help_menu, "使い方", self._show_help)

    def _build_toolbar(self):
        toolbar = QToolBar("ノード")
        toolbar.setMovable(False)
        self.addToolBar(Qt.LeftToolBarArea, toolbar)

        toolbar.addWidget(self._toolbar_label("図形"))
        self._type_group = QActionGroup(self)
        self._type_group.setExclusive(True)
        for node_type in NODE_TYPE_ORDER:
            meta = NODE_TYPES[node_type]
            act = QAction(meta["label"], self)
            act.setCheckable(True)
            act.setData(node_type)
            act.setChecked(node_type == self.scene.default_type())
            act.triggered.connect(
                lambda checked, t=node_type: self.scene.set_default_type(t)
            )
            self._type_group.addAction(act)
            toolbar.addAction(act)

    def _toolbar_label(self, text: str) -> QWidget:
        from PySide6.QtWidgets import QLabel

        label = QLabel(f" {text} ")
        label.setStyleSheet("color:#66707A; font-size:11px;")
        return label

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
            "・空白をダブルクリック: ノードを作成（その場で文字入力）\n"
            "・ノードにマウスを乗せて端の○からドラッグ: 矢印で接続\n"
            "  （空白で離すと新しいノードを作って自動接続）\n"
            "・ノードをダブルクリック: その場でラベルを編集（Enterで確定 / Escで取消）\n"
            "・矢印をダブルクリック: ラベル（Yes/No など）を編集\n"
            "・右クリック: 種類変更 / 削除\n"
            "・ドラッグで移動、Delete で削除\n"
            "・空白ドラッグ/中ボタン: 画面移動、ホイール: 拡大縮小",
        )

    def closeEvent(self, event):
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()

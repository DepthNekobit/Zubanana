"""Entry point for Bananode, the flowchart and mind map editor."""

import sys

from PySide6.QtWidgets import QApplication

from bananode import __app_name__
from bananode.mainwindow import MainWindow
from bananode.theme import apply_theme, saved_dark_mode


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    apply_theme(app, saved_dark_mode())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

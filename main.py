"""Entry point for the Bananode flowchart editor."""

import sys

from PySide6.QtWidgets import QApplication

from bananode import __app_name__
from bananode.mainwindow import MainWindow
from bananode.theme import apply_theme


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    apply_theme(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

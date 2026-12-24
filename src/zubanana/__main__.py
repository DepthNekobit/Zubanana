"""Entry point: ``python -m zubanana`` or the ``zubanana`` command."""

import sys

from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtWidgets import QApplication

from zubanana import __app_name__
from zubanana.ui.mainwindow import MainWindow
from zubanana.ui.theme import apply_theme, saved_dark_mode


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    # Qt's own texts, such as the buttons of message boxes.
    translator = QTranslator(app)
    if translator.load("qtbase_ja", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    apply_theme(app, saved_dark_mode())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

"""Build dist/Zubanana-vX.Y.Z-windows.zip.

    python -m venv build/venv
    build/venv/Scripts/python -m pip install -r packaging/requirements.txt
    build/venv/Scripts/python packaging/build_windows.py
"""

import os
import shutil
import struct
import sys
from importlib.metadata import distribution, version
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LICENSES = ROOT / "packaging" / "licenses"
BUILD, DIST = ROOT / "build", ROOT / "dist"
sys.path.insert(0, str(ROOT / "src"))

README = """\
Zubanana {version}
フローチャートとマインドマップを気軽に作れるエディタ

■ 使い方
Zubanana.exe をダブルクリックすると起動します。インストールは不要です。
操作の一覧は、アプリの「ヘルプ → 使い方」にあります。
_internal フォルダは動作に必要です。消したり移動したりしないでください。

■ 「Windows によって PC が保護されました」と出たとき
コード署名をしていないために出る表示です。「詳細情報 → 実行」で起動できます。

■ 削除するとき
このフォルダを削除してください。ダークモードの設定だけはレジストリの
HKEY_CURRENT_USER\\Software\\Zubanana に残るので、不要なら削除してください。

■ ライセンス
Zubanana は MIT License です（LICENSE.txt）。
使用しているソフトウェアのライセンスと、Qt のソースコードの入手先は
THIRD_PARTY_NOTICES.md と licenses フォルダにあります。

{url}
"""


def write_icon(svg: Path, ico: Path):
    """Render the icon in the sizes Windows asks for."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication([])
    renderer, images = QSvgRenderer(str(svg)), []
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        image = QImage(size, size, QImage.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        buffer = QBuffer()
        buffer.open(QBuffer.WriteOnly)
        image.save(buffer, "PNG")
        images.append((size, buffer.data().data()))
    app.quit()

    # An .ico file is a table of contents followed by the PNG files.
    offset = 6 + 16 * len(images)
    header, body = struct.pack("<HHH", 0, 1, len(images)), b""
    for size, png in images:
        side = size % 256  # 0 stands for 256
        header += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset + len(body))
        body += png
    ico.write_bytes(header + body)


def add_documents(app: Path, app_version: str, url: str):
    """Everything the licenses ask to hand over, next to the program."""
    text = README.format(version=app_version, url=url)
    (app / "README.txt").write_text(text, encoding="utf-8-sig", newline="\r\n")
    shutil.copy(ROOT / "LICENSE", app / "LICENSE.txt")
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for link, here in (("packaging/licenses/", "licenses/"), ("(LICENSE)", "(LICENSE.txt)")):
        notices = notices.replace(link, here)
    (app / "THIRD_PARTY_NOTICES.md").write_text(notices, encoding="utf-8")
    target = app / "licenses"
    shutil.copytree(LICENSES, target)
    # These two belong to the Python and PyInstaller that made this build.
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    copying = next(f for f in distribution("pyinstaller").files if f.name == "COPYING.txt")
    shutil.copy(copying.locate(), target / "PyInstaller.txt")


def main():
    from PyInstaller.__main__ import run

    from zubanana import __url__, __version__

    qt, described = version("PySide6-Essentials"), (LICENSES / "QT_VERSION").read_text().strip()
    if qt != described:
        sys.exit(f"packaging/licenses is for Qt {described}, not {qt}: run update_licenses.py")

    BUILD.mkdir(exist_ok=True)
    write_icon(ROOT / "src" / "zubanana" / "assets" / "icon.svg", BUILD / "zubanana.ico")
    spec = str(ROOT / "packaging" / "zubanana.spec")
    run([spec, "--noconfirm", "--clean", "--distpath", str(DIST), "--workpath", str(BUILD)])

    app = DIST / "Zubanana"
    add_documents(app, __version__, __url__)
    archive = DIST / f"Zubanana-v{__version__}-windows"
    print(shutil.make_archive(str(archive), "zip", DIST, "Zubanana"))


if __name__ == "__main__":
    main()

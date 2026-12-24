# PyInstaller recipe for the Windows build; run through build_windows.py.
import sys
from pathlib import Path, PurePath

from PyInstaller.utils.win32 import versioninfo as vi

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from zubanana import __version__  # noqa: E402

# Only these parts of Qt are shipped. PyInstaller would add every plugin and
# what the plugins need, among them the Qt Virtual Keyboard, which is not
# available under the LGPL. Parts added here need their notices as well: see
# update_licenses.py.
QT_LIBRARIES = {"Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Svg.dll"}
QT_PLUGINS = {"platforms/qwindows.dll", "iconengines/qsvgicon.dll", "imageformats/qsvg.dll"}
QT_TRANSLATIONS = {"qtbase_ja.qm"}


def wanted(entry) -> bool:
    path = PurePath(entry[0]).as_posix()
    name = path.rsplit("/", 1)[-1]
    if "/plugins/" in path:
        return path.split("/plugins/", 1)[1] in QT_PLUGINS
    if "/translations/" in path:
        return name in QT_TRANSLATIONS
    if name == "opengl32sw.dll":  # software OpenGL (Mesa), nothing here uses it
        return False
    return not name.startswith("Qt6") or name in QT_LIBRARIES


numbers = (*(int(n) for n in __version__.split(".")), 0)
version = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        vi.StringFileInfo(
            [
                vi.StringTable(
                    "041104B0",  # Japanese, Unicode
                    [
                        vi.StringStruct("ProductName", "Zubanana"),
                        vi.StringStruct("FileDescription", "Zubanana"),
                        vi.StringStruct("ProductVersion", __version__),
                        vi.StringStruct("FileVersion", __version__),
                        vi.StringStruct("LegalCopyright", "Copyright (c) 2026 DepthNekobit"),
                        vi.StringStruct("OriginalFilename", "Zubanana.exe"),
                    ],
                )
            ]
        ),
        vi.VarFileInfo([vi.VarStruct("Translation", [0x0411, 1200])]),
    ],
)

a = Analysis(
    [str(ROOT / "src" / "zubanana" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ROOT / "src" / "zubanana" / "assets"), "zubanana/assets")],
    # The program never goes online: leave networking and OpenSSL out.
    excludes=["PySide6.QtNetwork", "_ssl", "_hashlib"],
)
a.binaries = [entry for entry in a.binaries if wanted(entry)]
a.datas = [entry for entry in a.datas if wanted(entry)]

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="Zubanana",
    console=False,
    upx=False,
    icon=str(ROOT / "build" / "zubanana.ico"),
    version=version,
)
# A folder, not a single file: users can replace the Qt libraries (LGPL).
COLLECT(exe, a.binaries, a.datas, name="Zubanana", upx=False)

"""Collect the license texts of the Qt parts that ship with the Windows build.

Run this after changing the PySide6 version in requirements.txt:

    python packaging/update_licenses.py 6.11.1

It reads the records Qt keeps about third-party code ("qt_attribution.json")
from Qt's own source repositories at that version, and rewrites
packaging/licenses/.
"""

import json
import posixpath
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).resolve().parent / "licenses"
RAW = "https://raw.githubusercontent.com/{repo}/v{version}/{path}"

# Third-party code inside Qt6Core, Qt6Gui, Qt6Widgets, Qt6Svg and the Windows
# platform plugin, by the folder of its record. Left out: code for other
# systems, build tools, and libraries of plugins that are not shipped.
ATTRIBUTIONS = {
    "qt/qtbase": [
        "src/3rdparty/D3D12MemoryAllocator",
        "src/3rdparty/VulkanMemoryAllocator",
        "src/3rdparty/blake2",
        "src/3rdparty/double-conversion",
        "src/3rdparty/easing",
        "src/3rdparty/emoji-segmenter",
        "src/3rdparty/freetype",
        "src/3rdparty/harfbuzz-ng",
        "src/3rdparty/icc",
        "src/3rdparty/libpng",
        "src/3rdparty/md4",
        "src/3rdparty/md4c",
        "src/3rdparty/md5",
        "src/3rdparty/pcre2",
        "src/3rdparty/rfc6234",
        "src/3rdparty/sha1",
        "src/3rdparty/sha3",
        "src/3rdparty/siphash",
        "src/3rdparty/tinycbor",
        "src/3rdparty/wintab",
        "src/3rdparty/zlib",
        "src/corelib/global",
        "src/corelib/mimetypes/3rdparty",
        "src/corelib/text",
        "src/gui/opengl",
        "src/gui/painting",
        "src/gui/rhi",
        "src/gui/text",
        "src/gui/vulkan",
        "util/gradientgen",
    ],
    "qt/qtsvg": ["src/svg"],
}


def fetch(repo: str, version: str, path: str) -> str:
    url = RAW.format(repo=repo, version=version, path=path)
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read().decode("utf-8", "replace").replace("\r\n", "\n")


def as_list(value) -> list[str]:
    return value if isinstance(value, list) else [value] if value else []


def notice(version: str, repo: str, folder: str, record: dict) -> str:
    """Name, copyright and full license text of one component."""
    files = as_list(record.get("LicenseFiles") or record.get("LicenseFile"))
    paths = [posixpath.normpath(f"{folder}/{name}") for name in files]
    if not paths:  # only named by its identifier: use Qt's copy of that text
        names = record["LicenseId"].replace("(", " ").replace(")", " ").split()
        paths = [f"LICENSES/{n}.txt" for n in names if n not in ("AND", "OR", "WITH")]
    title = f"{record['Name']} {record.get('Version', '')}".strip()
    lines = ["=" * 78, title, f"License: {record['License']} ({record['LicenseId']})"]
    if record.get("Homepage"):
        lines.append(record["Homepage"])
    lines += ["=" * 78, "", *as_list(record.get("Copyright")), ""]
    lines += [fetch(repo, version, path).strip("\n") + "\n" for path in paths]
    return "\n".join(lines)


def main(version: str):
    jobs = []
    for repo, folders in ATTRIBUTIONS.items():
        for folder in folders:
            data = json.loads(
                fetch(repo, version, f"{folder}/qt_attribution.json"), strict=False
            )
            for record in data if isinstance(data, list) else [data]:
                if "macOS" not in record.get("QtUsage", ""):
                    jobs.append((version, repo, folder, record))
    with ThreadPoolExecutor(8) as pool:
        notices = list(pool.map(lambda job: notice(*job), jobs))
    python_parts = fetch(
        "pyside/pyside-setup", version, "sources/shiboken6/libshiboken/embed/qt_python_license.txt"
    )

    def write(name: str, text: str):
        (OUT / name).write_text(text.rstrip("\n") + "\n", encoding="utf-8", newline="\n")

    OUT.mkdir(exist_ok=True)
    write("LGPL-3.0.txt", fetch("qt/qtbase", version, "LICENSES/LGPL-3.0-only.txt"))
    write("GPL-3.0.txt", fetch("qt/qtbase", version, "LICENSES/GPL-3.0-only.txt"))
    write(
        "Qt-third-party.txt",
        f"Third-party code contained in Qt {version} as shipped with Zubanana\n"
        "(collected from the Qt sources by packaging/update_licenses.py)\n\n"
        + "\n\n".join(notices),
    )
    write("Shiboken-python-parts.txt", python_parts)
    write("QT_VERSION", version)
    print(f"{len(notices)} components, Qt {version}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])

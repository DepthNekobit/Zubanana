# 使用しているソフトウェア / Third-party notices

Zubanana 自体は [MIT License](LICENSE) です。このページは、Zubanana が使っているほかの
ソフトウェアのライセンスをまとめたものです。

- **ソースコード（このリポジトリ）** には、ほかのソフトウェアのコードは含まれていません。
  Qt for Python は `pip` が公式の配布元から取得します。
- **Windows 版の zip** には、下の表のソフトウェアが入っています。
  ライセンスの全文は zip の `licenses` フォルダにあります。

| ソフトウェア | ライセンス | zip の中の場所 | 全文 |
|---|---|---|---|
| [Qt](https://www.qt.io/) 6.11.1（Core, Gui, Widgets, Svg, 日本語の翻訳） | LGPL-3.0 | `_internal/PySide6` | [LGPL-3.0](packaging/licenses/LGPL-3.0.txt), [GPL-3.0](packaging/licenses/GPL-3.0.txt) |
| [Qt for Python](https://pyside.org/)（PySide6, Shiboken6）6.11.1 | LGPL-3.0 | `_internal/PySide6`, `_internal/shiboken6` | 同上, [Python 由来の部分](packaging/licenses/Shiboken-python-parts.txt) |
| Qt に含まれる第三者のコード（FreeType, HarfBuzz, libpng, PCRE2, zlib など 40 件） | それぞれのライセンス | Qt の DLL の中 | [Qt-third-party.txt](packaging/licenses/Qt-third-party.txt) |
| [Python](https://www.python.org/) 3.13 と、その標準ライブラリ（bzip2, libffi などを含む） | PSF License ほか | `_internal` | zip の `licenses/Python.txt` |
| [PyInstaller](https://pyinstaller.org/) の起動プログラム | GPL-2.0（生成したアプリの配布を無制限に認める例外つき）、一部 Apache-2.0 | `Zubanana.exe` | zip の `licenses/PyInstaller.txt` |
| Microsoft Visual C++ ランタイム | Microsoft の再頒布可能コードの条件 | `_internal` の `VCRUNTIME*.dll`, `MSVCP*.dll` | zip の `licenses/Python.txt`（Additional Conditions の節） |

## Qt と Qt for Python について（LGPL version 3）

Zubanana uses Qt and Qt for Python under the GNU Lesser General Public License
version 3. Copyright © The Qt Company Ltd. and other contributors.
Zubanana is not affiliated with or endorsed by The Qt Company.

**改変していません。** Qt Company が PyPI で配布している
[PySide6-Essentials 6.11.1](https://pypi.org/project/PySide6-Essentials/6.11.1/) と
[shiboken6 6.11.1](https://pypi.org/project/shiboken6/6.11.1/) を、そのまま使っています。

**ソースコードの入手先（Corresponding Source）:**

- Qt 6.11.1: <https://download.qt.io/official_releases/qt/6.11/6.11.1/submodules/>
  （`qtbase`, `qtsvg`, `qttranslations`）
- Qt for Python 6.11.1:
  <https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.1-src/>

リンク先が見つからないときは、[Issue](https://github.com/DepthNekobit/Zubanana/issues)
でお知らせください。入手できるようにします。

**入れ替えて使えます。** Qt のライブラリは独立した DLL として `_internal/PySide6` に入っています。
互換性のある別のバージョンや、ご自分で改変・ビルドしたものに置き換えて動かせます。
そのための改変と、デバッグのためのリバースエンジニアリングを制限しません。

## 商標

Qt は The Qt Company Ltd. の、Windows は Microsoft グループの、Python は Python Software
Foundation の商標または登録商標です。

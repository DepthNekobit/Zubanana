<p align="center"><img src="src/zubanana/assets/icon.svg" width="96" alt=""></p>

# Zubanana（ズバナナ）

[![Test](https://github.com/DepthNekobit/Zubanana/actions/workflows/test.yml/badge.svg)](https://github.com/DepthNekobit/Zubanana/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/DepthNekobit/Zubanana)](https://github.com/DepthNekobit/Zubanana/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**フローチャートとマインドマップを気軽に作れる、軽量なデスクトップアプリです。**
アカウント登録もブラウザも不要で、図は手元のファイルに保存されます。アプリが通信することはありません。

*A lightweight desktop editor for flowcharts and mind maps, written in Python with PySide6 (Qt).
The user interface is in Japanese. MIT licensed.*

![フローチャートの編集画面](docs/images/flowchart.png)

| マインドマップ | ダークモード |
|---|---|
| ![マインドマップの編集画面](docs/images/mindmap.png) | ![ダークモードの編集画面](docs/images/mindmap-dark.png) |

## ダウンロード（Windows）

1. [最新のリリース](https://github.com/DepthNekobit/Zubanana/releases/latest)から
   `Zubanana-vX.Y.Z-windows.zip` をダウンロードして展開します
2. フォルダの中の `Zubanana.exe` を実行します（インストールも Python も不要です）

コード署名をしていないため、初回に「Windows によって PC が保護されました」と表示されることが
あります。「詳細情報 → 実行」で起動できます。

ほかの環境や、Python から動かす場合は「[Python で動かす](#python-で動かす)」をご覧ください。

## できること

### フローチャート

- 左の図形を**ドラッグ＆ドロップ**するか、空白を**ダブルクリック**してノードを追加し、そのまま文字を入力
- ノードの端の **○ からドラッグ**して矢印で接続。空白で離すと、新しいノードを作って接続
- 図形は 16 種類（処理・分岐・入出力・データ・書類・ループ端・結合子・注釈など）
- 矢印は**上から下へ**自然につながり、分岐は左右から出ます。つなぐ位置や線の通り道は手でも調整できます
- 線は「カクカク・直線・曲線」から選択
- **自動整列**で、つながりに沿って上から下へ並べ直し

### マインドマップ

- **Tab で子、Enter で兄弟**を追加。キーボードだけで枝を伸ばせます
- **配置は自動**。文字や枝が増えても重なりません
- 枝ごとの色分け、折りたたみ、ドラッグでの付け替え・並べ替え

### 共通

- 日本語入力（IME）に対応したキャンバス上での文字入力
- 元に戻す / やり直し、コピー / 貼り付け / 複製
- **PNG / PDF / SVG** への書き出し
- ダークモード（書き出す画像は常に明るい配色）
- 保存形式は中身が JSON の `.lbproj`（[仕様](docs/file-format.md)）

## 操作方法

アプリの「ヘルプ → 使い方」でも確認できます。

<details>
<summary><b>フローチャートの操作一覧</b></summary>

| 操作 | 挙動 |
|---|---|
| 左の図形をキャンバスへドラッグ | その場所にノードを配置（続けて文字を打つとラベル入力） |
| 空白をダブルクリック | 選択中の図形でノードを作成し、その場で文字入力 |
| ノードにマウスを乗せ、端の ○ をドラッグ | 矢印で接続。空白で離すと新しいノードを作成して接続 |
| ノードをダブルクリック / F2 / Enter | ラベルを編集（Enter 確定、Esc 取消） |
| ノードを選択して文字入力 | すぐに入力を開始（ラベルを置き換え） |
| 矢印をダブルクリック、または選択して文字入力 | ラベル（Yes / No など）をその場で入力 |
| 矢印を選択 → 左の「線」をクリック | 線の種類（カクカク / 直線 / 曲線）を変更 |
| 矢印を選択 → 端の ● をドラッグ | つなぐ位置（上 / 右 / 下 / 左）を変更 |
| 矢印を選択 → 途中の ■ をドラッグ | 線の通る位置をずらす |
| 矢印を右クリック | 線のスタイルやつなぐ位置を変更、線の位置を自動に戻す、削除 |
| ノードを右クリック | 種類の変更、ラベルの編集、削除 |
| ノードをドラッグ | 移動（方眼に吸着） |
| 編集 → 自動整列 | 上から下へ自動で配置し、全体を表示 |

</details>

<details>
<summary><b>マインドマップの操作一覧</b></summary>

| 操作 | 挙動 |
|---|---|
| Tab | 選んだトピックに子を追加（入力中に押すと、確定して子を追加） |
| Enter / Shift+Enter | 兄弟を下 / 上に追加 |
| 文字入力 / F2 / ダブルクリック | 書き換え / 編集（Enter 確定、Shift+Enter 改行、Esc 取消） |
| 空白をダブルクリック | その側に新しい枝を追加 |
| トピックの端の ＋ / − / 数字 | 子を追加 / 枝を折りたたむ / 枝を開く（開閉は Ctrl+/ でも可） |
| 矢印キー | 隣のトピックへ移動 |
| ドラッグ | ほかの枝へ付け替え、並べ替え（Esc で中止） |
| Alt+↑ / Alt+↓ | 順番を入れ替え |
| 編集 → 左右のバランスを整える | 枝を左右に均等に振り分け |

</details>

<details>
<summary><b>共通の操作一覧</b></summary>

| 操作 | 挙動 |
|---|---|
| Ctrl+N / Ctrl+Shift+N | 新しいフローチャート / マインドマップ |
| Ctrl+O / Ctrl+S | 開く / 保存（未保存の変更があると、タイトルに * が付きます） |
| Ctrl+Z / Ctrl+Y | 元に戻す / やり直し |
| Ctrl+C / Ctrl+V / Ctrl+D | コピー / 貼り付け / 複製 |
| Delete / Backspace | 選択を削除 |
| 空白をドラッグ / 中ボタンでドラッグ | 画面を移動 |
| ホイール | 拡大 / 縮小 |
| Ctrl+1 / Ctrl+0 | 全体を表示 / 等倍に戻す |
| Ctrl+Q | 終了 |

</details>

## Python で動かす

Python 3.10 以降が必要です。

```bash
pip install git+https://github.com/DepthNekobit/Zubanana
zubanana
```

動作を確認しているのは Windows 11 です。Linux では自動テストだけを行っています。
Linux で起動しないときは、Qt に必要なライブラリを入れてください（Debian / Ubuntu の例）。

```bash
sudo apt-get install -y libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libxcb-cursor0
```

## 不具合の報告・開発への参加

不具合や要望は [Issues](https://github.com/DepthNekobit/Zubanana/issues) へお願いします。
開発環境の作り方とコードの構成は [CONTRIBUTING.md](CONTRIBUTING.md) に、
変更の履歴は [CHANGELOG.md](CHANGELOG.md) にあります。

## ライセンス

Zubanana は [MIT License](LICENSE) です。商用・非商用を問わず、無料で利用・改変・再配布できます。
作った図の権利は、作った人のものです。

[Qt / Qt for Python（PySide6）](https://www.qt.io/qt-for-python)を LGPL version 3 のもとで使用しています。
使用しているソフトウェアのライセンスと、Qt のソースコードの入手先は
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) をご覧ください。

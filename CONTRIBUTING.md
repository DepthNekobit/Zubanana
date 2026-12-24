# 開発への参加

不具合の報告、要望、プルリクエストを歓迎します。大きな変更は、先に
[Issue](https://github.com/DepthNekobit/Zubanana/issues) で相談してもらえると助かります。
送ってもらったコードは、このプロジェクトと同じ [MIT License](LICENSE) で公開します。

## 開発環境

Python 3.10 以降で、次のようにします（Windows / PowerShell の例）。

```powershell
git clone https://github.com/DepthNekobit/Zubanana
cd Zubanana
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m zubanana
```

変更したら、テストと静的チェックを通してください。テストは画面を表示せずに数秒で終わります。

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\ruff check .
```

## 構成

```
src/zubanana/
  __main__.py        起動
  constants.py       図形の種類・寸法などの定義
  colors.py          ライト / ダークの配色
  io.py              保存・読込と PNG / PDF / SVG への書き出し
  canvas/            フローチャートとマインドマップに共通の部分
    scene.py           図（編集状態・未保存の管理・背景）
    view.py            表示（移動・拡大縮小・キー操作・ドロップ）
    label.py           キャンバス上の文字入力（IME 対応）
    history.py         元に戻す / やり直し
  flowchart/
    scene.py           ノードと矢印の作成・整列・コピー
    items.py           ノード・矢印・つまみの描画と操作
    routing.py         矢印の出入り口と経路の計算（Qt に依存しない）
    graph.py           段の計算とループの検出（Qt に依存しない）
  mindmap/
    scene.py           自動配置・付け替え・キー操作
    topic.py           トピックと枝の描画
  ui/
    mainwindow.py      メニュー・パレット・ファイル操作
    theme.py           見た目とアイコン
  assets/            アイコン
tests/               自動テスト
packaging/           Windows 版の作成と、同梱するライセンス文書
docs/                ファイル形式の仕様と画像
```

コードのコメントは英語、画面の文言は日本語で書いています。

## Windows 版の作成

```powershell
python -m venv build\venv
build\venv\Scripts\python -m pip install -r packaging\requirements.txt
build\venv\Scripts\python packaging\build_windows.py
```

`dist\Zubanana-vX.Y.Z-windows.zip` ができます。

配布物にはライセンス上の決まりがあります。次のことを守ってください。

- Qt の部品は [`zubanana.spec`](packaging/zubanana.spec) に挙げたものだけを同梱します。
  増やすときは、LGPL で使えることを確かめ（Qt Virtual Keyboard や Qt Charts などは使えません）、
  [`update_licenses.py`](packaging/update_licenses.py) の一覧にも加えます
- PySide6 のバージョンを変えたら `python packaging/update_licenses.py <バージョン>` を実行し、
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) のバージョンとリンクも直します
- 1 つの exe にまとめる形式（onefile）にはしません。Qt を入れ替えられるようにするためです

## リリースの手順

1. `src/zubanana/__init__.py` のバージョンと [CHANGELOG.md](CHANGELOG.md) を更新する
2. Windows 版を作り、展開して起動を確かめる
3. `vX.Y.Z` のタグで GitHub のリリースを作り、zip を添付する

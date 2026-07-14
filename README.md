# LogicalBanana (Bananode)

マウスで気軽にフローチャートを作れる、軽量なデスクトップアプリです。
ブラウザ不要のネイティブアプリ（Python + PySide6 / Qt）。

## 特徴

- **空白をダブルクリック**してノードを作成、すぐにラベル入力
- ノードの端の **○ からドラッグして矢印で接続**。空白で離すと **新しいノードを自動生成して接続**
- 図形は 4 種類：開始/終了（角丸）・処理（長方形）・分岐（ひし形）・入出力（平行四辺形）
- ドラッグで移動（グリッドにスナップ）、右クリックで種類変更 / 削除
- 画面のパン（空白ドラッグ / 中ボタン）とズーム（ホイール）
- **プロジェクト保存 / 再編集**（`.lbproj`、中身は JSON）
- **PNG / PDF / SVG エクスポート**

## 動作環境

- Python 3.10+
- PySide6

### セットアップ

```bash
pip install -r requirements.txt
python main.py
```

Linux でヘッドレス環境などに導入する場合、Qt の実行に以下の
システムライブラリが必要になることがあります:

```bash
sudo apt-get install -y libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1
```

## 操作方法

| 操作 | 挙動 |
|---|---|
| 空白をダブルクリック | ノードを作成し、ラベル入力 |
| ノードにホバー → 端の ○ をドラッグ | 矢印で接続。空白で離すと新ノードを作成して接続 |
| ノードをダブルクリック | ラベルを編集 |
| ノードを右クリック | 種類変更 / ラベル編集 / 削除 |
| ドラッグ | ノードを移動（グリッドスナップ） |
| Delete / Backspace | 選択を削除 |
| 空白ドラッグ・中ボタンドラッグ | 画面を移動 |
| ホイール | 拡大 / 縮小 |
| 左パレット | 新規ノードの図形を選択 |

作成中の図は「ファイル → 保存」で `.lbproj` として保存し、あとで
「開く」から再編集できます。「ファイル → エクスポート」で PNG / PDF / SVG
に書き出せます。

## プロジェクトファイル形式（`.lbproj`）

```json
{
  "version": 1,
  "nodes": [
    { "id": "a1b2c3d4", "type": "terminal", "x": 200, "y": 40, "w": 140, "h": 56, "text": "開始" }
  ],
  "edges": [
    { "from": "a1b2c3d4", "to": "e5f6a7b8", "label": "Yes" }
  ]
}
```

## 構成

```
main.py                  エントリポイント
bananode/
  constants.py           図形の種類・色・寸法などの定義
  items.py               ノード / 接続ハンドル / 矢印の描画アイテム
  scene.py               シーン（作成・接続・削除・保存/読込）
  view.py                キャンバス（パン・ズーム・キー操作）
  io.py                  保存/読込と PNG/PDF/SVG エクスポート
  mainwindow.py          メニュー・ツールバー・ファイル操作
scripts/
  verify_headless.py     ヘッドレス動作確認（描画・エクスポート・保存/読込）
```

### 動作確認（ヘッドレス）

GUI を開かずに主要機能を検証できます:

```bash
QT_QPA_PLATFORM=offscreen python3 scripts/verify_headless.py
```

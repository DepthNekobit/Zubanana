# プロジェクトファイル形式（`.lbproj`）

中身は UTF-8 の JSON です。拡張子は、開発時の名前「LogicalBanana」に由来します。

## フローチャート

```json
{
  "version": 1,
  "nodes": [
    { "id": "a1b2c3d4", "type": "terminal", "x": 200, "y": 40, "w": 140, "h": 56, "text": "開始" }
  ],
  "edges": [
    { "from": "a1b2c3d4", "to": "e5f6a7b8", "label": "Yes", "style": "orthogonal" }
  ]
}
```

- `type`: 図形の種類。一覧は [`constants.py`](../src/zubanana/constants.py) の `NODE_TYPES`
- `style`: `orthogonal`（カクカク）/ `straight`（直線）/ `curved`（曲線）
- 矢印を手動で調整したときだけ、`edges` の項目に次が加わります
  - `from_side` / `to_side`: つなぐ位置（`top` / `right` / `bottom` / `left`）
  - `bend`: 線をずらした量

## マインドマップ

`kind` と、入れ子になった `root` を持ちます。位置は保存せず、開くときに計算します。

```json
{
  "version": 1,
  "kind": "mindmap",
  "root": {
    "id": "a1b2c3d4", "text": "中心テーマ",
    "children": [
      { "id": "e5f6a7b8", "text": "枝", "side": "right", "color": 0, "collapsed": true,
        "children": [{ "id": "c9d0e1f2", "text": "トピック" }] }
    ]
  }
}
```

- `side`（左右）と `color`（枝の色の番号）は、中心のすぐ下のトピックだけが持ちます
- `collapsed`: 折りたたんでいるときだけ `true`

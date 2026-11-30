# チャットの候補選択の形式検証

[Aoi のリクエスト選択](https://github.com/myon-bioinformatics/Aoi/blob/main/formal/README.md) と同様に、
一度の選択に使う入力を固定し、Lean 4.36.0 と実装を直接呼ぶ Python テストで検査する。
対象は [候補選択](../src/mcp_toolcall_lab/jev_router.py) と
[`Session.ask` 後のモデルからの道具呼び出し](../src/mcp_toolcall_lab/mcp_inprocess.py) である。

| Lean の表現 | 実装との対応 |
|---|---|
| `prior`、`catalog`、`inFamily` | 元の候補、登録順の道具一覧、各道具の所属 |
| `configuredFamilies` と `expectedLabels` | 仮説を持つ分類から、登録済み道具のある分類を抽出する。分類があれば「道具不要」も加える |
| `scores` と `unit` | 数値であることを確認した辞書。分類キーは一意とし、各スコアを共通の正の分母で整数化する |
| `dispatchAllowed` | 選択後の提供リスト、呼び出し残数、実行時の登録確認、JSON と入力スキーマの検査結果 |

| 定理 | 保証する性質 |
|---|---|
| `existing_candidates_preserved` | 元の候補があればそのまま渡す |
| `invalid_scores_preserve_route` | スコアの欠落、余分な分類、範囲外の値があると元の候補を渡す |
| `accepted_scores_valid` | 受理したスコア集合は分類と範囲の条件を満たす |
| `accepted_unique_winner` | 選んだ分類に道具があり、そのスコアが0.5以上かつ一意の最大値である |
| `no_qualified_score_preserves_route` | 閾値未満、最高値同点、「道具不要」などで適格な分類がなければ元の候補を渡す |
| `qualified_score_enables_selection` | 元の候補がなく、有効な入力と条件を満たす分類があれば選択できる |
| `accepted_family_has_registered_tool` | 選んだ分類に登録済みの道具が少なくとも1個ある |
| `offered_tools_registered` | NLI で追加する道具は一覧に登録済みで、選んだ分類に属する |
| `dispatch_requires_guards` | 実行の前に提供済み、登録済み、残数あり、引数有効の全条件が必要になる |

[Python テスト](../tests/test_formal_nli_routing.py) は本物の `apply_nli` と `Session.call` を呼ぶ。
0.5 の前後と同点を含む6値、3分類、分類順の全組合せ1296件を試し、
分類の欠落、余分な分類、非数値、無限大、未登録・未提供、引数エラー、呼び出し上限も確認する。
候補として誤った分類を高く採点するかどうか、モデルの正答率、所要時間は実測で扱う。
Lean の証明範囲は固定された選択と実行条件のモデルであり、スコアの数値変換や同時更新の性質は別途検証を要する。

Python の接続テストはリポジトリのルートから実行する。

```sh
PYTHONPATH=src python -S -m unittest discover -s tests -p test_formal_nli_routing.py
```

Lean の検査と公理監査は、Aoi と同じ親リポジトリの
[`lean_verify.py`](https://github.com/myon-bioinformatics/myon-bioinformatics/blob/main/lean_verify.py) で実行する。
以下は親リポジトリを隣にチェックアウトした場合の例である。

```sh
python -S ../myon-bioinformatics/lean_verify.py \
  --cwd formal --required \
  --theorem McpToolcallLab.existing_candidates_preserved \
  --theorem McpToolcallLab.invalid_scores_preserve_route \
  --theorem McpToolcallLab.accepted_scores_valid \
  --theorem McpToolcallLab.accepted_unique_winner \
  --theorem McpToolcallLab.no_qualified_score_preserves_route \
  --theorem McpToolcallLab.qualified_score_enables_selection \
  --theorem McpToolcallLab.accepted_family_has_registered_tool \
  --theorem McpToolcallLab.offered_tools_registered \
  --theorem McpToolcallLab.dispatch_requires_guards \
  --json-output build/lean-verification.json \
  NliRouting.lean
```

CI も親リポジトリの [共通 Lean 検証](https://github.com/myon-bioinformatics/myon-bioinformatics/blob/main/docs/lean-verify.md)
経由で同じラッパーを実行する。検証結果は `lean-verification` の成果物に保存される。
ブラウザと通常の Python 実行には Lean は不要である。

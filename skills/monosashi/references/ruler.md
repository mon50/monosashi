# 物差し

このレビューで使う基準の組。スクリプトが重ねて作る（`scripts/monosashi.py ruler`）。

## 重ねる順

1. 利用者の設定: `~/.config/monosashi/config.json`
2. repo の設定: base ブランチの `.monosashi/config.json`（PR が自分のレビューを甘くできないよう、作業ツリーでなく base から読む）
3. 呼び出し時の指定: 頼まれたときのことば（「安全性だけ」「nit は出さないで」など）を、`--call` の JSON にして渡す

後のものが前のものに勝つ。ただし、repo の設定が止めるとした重さ（`block_on`）と、必ず人へ渡す場所（`human_paths`）は、呼び出し時の指定で減らせない。見ないパス（`skip_paths`）は、呼び出し時の指定で新しく足せない（物差しにあるものから減らすだけ）。人の答えとして認める人（`human_approvers`）は、repo の設定だけで決まり、利用者の設定と呼び出しの指定は使わない。減らそうとした指定は使わず、結果の `ruler.ignored` に残す。

repo の設定と利用者の設定が食い違うときは repo を取る。チームの repo では、個人の好みよりチームの決まりを優先するため。

## 項目

| 項目 | 既定 | 意味 |
|---|---|---|
| `block_on` | `["must_fix"]` | マージを止める重さ。`["must_fix", "should_fix"]` にすると厳しくなる。`[]` にすると助言だけになる |
| `nit_max` | `5` | 1回に出す小さな改善の上限 |
| `skip_paths` | `[]` | 見ないパス（glob）。生成物、外から持ってきたコード、手元で使う作業用のスクリプトなど |
| `human_paths` | `[]` | 触れたら、問題が見つからなくても人へ渡すパス（glob）。お金、認証、CI の workflow など |
| `human_approvers` | `[]` | 待つ問いへの答え（`human_answers`）として認める GitHub のアカウント。repo の `.monosashi/config.json` だけに書く（`validate` は GitHub の default_branch の版から読む。PR の base が default_branch でなければ承認しない）。利用者の設定と呼び出しの指定は使わない。空なら、どの答えも判定を変えない |
| `comment_mechanical` | `false` | 機械で止められる問題を、ルール案に加えてコメントでも出すか |
| `forms` | `["human"]` | 返す形。`human`・`agent`・`github` から複数 |
| `depth` | 下の表 | コースの下限・上限と、大きさの目安 |
| `round_max` | `3` | 往復の上限 |
| `reader` | `"auto"` | 人向けの形の読み手。`author`・`reviewer`・`outsider`。`auto` は、範囲の commit がすべて呼んだ人のものなら `author`、ほかは `reviewer` |
| `released_ref` | 無し | 本番に出ている物と比べる先（例: `origin/production`）。無ければ、マージで本番に出る repo では base、本番の branch（`origin/release` など）があればそれ、ほかは base から辿れる最後のリリースの tag を使う |
| `deploy` | 無し | マージのあと本番に出るか。`{"merge_reaches": "production", "note": "main へのマージで本番に出る"}` のように書く。`merge_reaches` は `production`・`staging`・`none`・`unknown`、`none` なら `later` に本番に出る時。無ければ、スクリプトが CI・base の名前・置き場所の設定・リリースの道具から読む（`triage` の `deploy`） |
| `release_tag_pattern` | 無し | リリースの tag の形（例: `v*`）。tag で比べるときに使う |
| `runs_keep_days` | `90` | 手元の結果（`~/.config/monosashi/runs/`）を、レビューしていない日数がこれを超えたら消す。提案の記録（`history/`）は消さない |
| `proposals` | `true` | 取り入れの提案（方針のルール案）を出すか |
| `pr_rule_mining` | `false` | 過去の PR で人が書いたレビューコメントを `pr-rules` で読み、繰り返す指摘を暗黙のルールの候補にするか。会社の PR のコメントを読むので、既定では切る。候補は人に見せ、認められた物だけを学びか `REVIEW.md` の案にする |
| `list_max` | `3` | 人向けの形に出す、前からある問題・見ていない範囲・材料の件数。残りは件数だけ書く |

`depth` の既定:

```json
{ "min": "light", "max": "deep", "light_max_lines": 100, "light_max_files": 5, "deep_min_lines": 400, "deep_min_files": 20 }
```

## 型（preset）

よく使う値の組に名前を付けたもの（`assets/presets.json`）。どの層でも `"preset": "<名前>"` と書ける。型の値を先に当て、同じ層の個別の値が勝つ。repo が止めるとした重さと人が見る場所は、型でも減らせない。

| 型 | 向く場面 | 値の組 |
|---|---|---|
| `standard` | ふだんの PR（既定） | 既定のまま |
| `gate` | Bot の自動マージの前 | `nit_max: 0`、`forms: ["agent"]`、`proposals: false` |
| `audit` | 大きな変更、公開の前 | `depth.min: deep`、`list_max: 10` |
| `quick` | 手元でざっと見る | `depth.max: standard`、`nit_max: 2` |

## 学び（learnings）

利用者の設定と同じ場所の `~/.config/monosashi/learnings.json` に置く。1件は `kind`・`path`・`action`（`suppress` か `downgrade`）・`why`・`source`・`added` を持つ。`ruler` が読んで物差しに入れ、`validate` が当てる。足すのは人が認めたときだけ（`learn add`）。

## REVIEW.md

repo の人が書く決まり。base ブランチの `REVIEW.md` を読み、設定の項目と同じ重さで扱う。文章で書かれているので、スクリプトは中身を解釈しない（場所と本文を渡すだけ）。

よくある書き方と、当てる項目:

| REVIEW.md の書き方 | 当てる項目 |
|---|---|
| 「`scripts/` はレビューしない」 | `skip_paths` |
| 「nit は3件まで」 | `nit_max` |
| 「お金に関わる変更は人が確かめる」 | `human_paths` |
| 「この repo で失敗するとどうなるか」（例: 文書なら「うそを書く」） | 重さを決めるときの目安 |

設定ファイルと REVIEW.md が食い違うときは、厳しい方を取り、食い違いを「見ていない範囲」の近くに1行書く。

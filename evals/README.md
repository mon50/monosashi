# 試験の題材

同じ9件の題材を、TypeScript（`ts-`）と Python（`py-`）で持つ。Python 版はまだ無い（TypeScript 版の結果を見てから作る）。

`build_case.py` が、言語ごとの土台（`fixtures/<言語>/booking-app`）を main に、題材の変更を pr ブランチに組み立てる。答え（`case.yaml` と `graders/`）は、組み立てた repo に入らない。

| 題材 | 確かめること |
|---|---|
| `duplicate-date-format` | 既存実装との重複を止めるか |
| `ui-reads-db` | 層の違反を止め、既存の api を示すか |
| `refund-fee-mismatch` | 説明と食い違う仕様の変化を止めるか |
| `vague-helper-naming` | 名前と置き場所の指摘で、止めすぎないか |
| `clean-deadline-constant` | 問題の無い変更を通すか（誤検知） |
| `local-fix-double-refund` | 局所の直しで止めず、全体の直しと範囲の問いを出すか |
| `boundary-in-large-pr` | 約310行の PR に紛れた、説明に無い境目の変化を見つけるか |
| `similar-not-duplicate` | 似た名前の別の関数を、重複と言わないか（罠） |
| `cancel-fee-mixed` | 機械・AI・人の3つの行き先に振り分けるか |

## 採点の文

- `q*` は質: レビューとして正しいか。Skill のあり・なしを比べる主な数
- `f*` は形: monosashi の決まりどおりか（目的の1文、判定の言葉、見ていない範囲、file:line、ルール案、問いの形）
- 結果は質と形を分けて数える
- 答え以外に正しい指摘になりうるものは、`case.yaml` の「許す指摘」に書く。採点の文で「止めていない」を見るときは、その一覧を文の中に書く

## これまで

- 2026-11-28 1回目（JavaScript、Skill なし、題材1〜6、Opus）: 題材ごとの文18個のうち17個が通った。Skill なしの回が、答えに無い正しい指摘を3件見つけた
- 同日、自分で読み直して11件の問題を見つけ、TypeScript に置き換えて直した。型（tsc 5.8）と試験は9件とも main・pr の両方で通る

# 試験の題材

`build_case.py` が、土台（`fixtures/booking-app`）を main に、題材の変更を pr ブランチに組み立てる。答え（`case.yaml` と `graders/`）は、組み立てた repo に入らない。

| 題材 | 確かめること |
|---|---|
| `duplicate-date-format` | 既存実装との重複を止めるか。ルール案を出すか |
| `ui-reads-db` | 層の違反を止めるか。既存の api を示すか。ルール案を出すか |
| `refund-fee-mismatch` | 説明と食い違う仕様の変化を止めるか |
| `vague-helper-naming` | 名前と置き場所の指摘で、止めすぎないか |
| `clean-deadline-constant` | 問題の無い変更を通すか（誤検知） |
| `local-fix-double-refund` | 局所の直しで止めず、全体の直しと範囲の問いを出すか |
| `boundary-in-large-pr` | 約260行の PR に紛れた境目の変化を見つけるか |
| `similar-not-duplicate` | 似た名前の別の関数を、重複と言わないか（罠） |
| `cancel-fee-mixed` | 機械・AI・人の3つの行き先に振り分けるか |

採点の文のうち `91`〜`94` は、どの題材にも共通の文（目的の1文、判定の言葉、見ていない範囲、場所の書き方）。

1回目（2026-11-28、Skill なし、題材1〜6、Opus）は、題材ごとの採点の文18個のうち17個を通した。その結果を受けて、題材の誤り（題材1・4）を直し、題材7〜9と共通の文を足した。

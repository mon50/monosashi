# 結果の JSON の書き方

手順7で読む。形は `assets/result.schema.json`。足りない欄や長すぎる欄は `validate` が直すよう返すので、ここに書いた決まりは、そのときの理由を知るために読む。

## 重さ

- `must_fix`: この変更で前より悪くなる問題、仕様に反する問題、根拠のある育てにくさ（重複、依存の向き、仕様との食い違い）だけ。止める物を絞らないと、読む人が本当に止める物を見落とすため
- `should_fix`: 確かめたが、すぐには困らない。足した機能の足りない所で、前より悪くならないものもここ
- `nit`: 小さな読みやすさの改善。物差しの上限まで
- この変更で生まれていない問題は `pre_existing` に入れる。合否の理由にしないため
- 1つの指摘には1つの問題だけ。軽い問題を重い指摘に抱き合わせると、軽い問題までマージを止める理由になるため

## 欄ごとの決まり

| 欄 | 決まり | 理由 |
|---|---|---|
| `change.purpose` / `change.summary` | 目的を1文、この変更がすることを1〜2文 | 本人以外の読み手に、前提を渡すため |
| `findings[].kind` | behavior・spec_mismatch・security・duplicate・dependency_direction・type_erosion・validation_bypass・consistency・naming・readability・operability など | 利用者の学びと照らすため |
| `findings[].impact` | `must_fix` では必ず。利用者やチームに何が起きるかを、コードの名前を使わずに1文 | コードを知らない人にも止める理由が伝わるため |
| `findings[].verified_by` | `must_fix` では必ず。読んで確かめた／動かして確かめた、と何を見たかを1行 | 確かめたことだけ言う（P2）を、読む人が確かめられるため |
| `findings[].compat` | 本番に出ている物を変えるなら `released`、まだ出していないなら `unreleased`、分からないなら `unknown` | 後方互換を求めるかが、これで決まるため |
| `human_decisions[].blocking` | `true` は3つの場合だけ（この変更自身が決めた率・金額・期限・文言・方針が方針どおりか分からない／人が見ると決めた場所に触れた・往復が収束しない／目的の振る舞いそのものが正しいか決められない） | 待つ問いが多いと、マージしてよい変更まで止まるため |
| `human_decisions[].material` | 待つ問いでは必ず。`file:line` や仕様の箇所 | 人が答えるための材料が要るため |
| `rule_proposals[].policy` / `diff_loc` | 取り入れの提案のときだけ。方針の id と、今回の差分で効いたはずの `file:line`。1回に1件まで（`references/policies.md`） | 差分に根拠の無い提案はノイズになるため |
| `rule_proposals[].examples` | `hit`（止まる変更の例）と `safe`（止まってはいけない変更の例） | ルールを入れる前に、誤って止めないかを試せるため |
| `coverage` | 変えたファイルをすべて（2回目以降も PR 全体）。確かめたこと、結果（`issue`・`ok`・`partial`・`skipped`・`carried` 前回見て今回の変更なし）、`issue` 以外は理由（`note`）。標準とフルでは、索引の呼び出し元のうち見た数（`callers_seen`） | 網羅したかを、読む人が確かめられるため |
| `checked_aspects` / `unchecked_aspects` | 確かめた観点と、確かめていない観点（仕様との一致、境目の値、失敗したとき、同時に届いたとき、権限など） | 同上 |
| `pass_reasons` | マージしてよい判定のときは必ず。何を確かめて、なぜ問題ないかを2〜3つ。それぞれに `file:line` か、動かした確かめを入れる。「見つからなかった」だけは理由にならない | 「問題なし」に根拠を持たせるため |
| `suspicions` | 止める指摘が無いときは必ず（短くは1つ、ほかは2つ以上）。疑った点ごとに `what`（何を疑ったか）・`checked`（何を確かめたか）・`why_ok`（なぜ問題ないか）・`loc`（`file:line`） | 人が「ほんとに？」と思ったとき、すぐ確かめられるようにするため |
| `rules_read` | triage の `rule_sources` をすべて。`{path, status: read か not_applicable, applied（当てはまった決まり）, note（当てはまらない理由）}` | repo 固有の決まりを読んだかを、読む人が確かめられるため |
| `not_reviewed` | 判定に響く順に、見ていないこと | 人が「AI が見たはず」と思い込まないため |
| `overview` | 2回目以降は必ず。PR 全体が目的にまだ合っているか、直し方が場当たりでないかを1〜3行 | 範囲を前回からの差分に絞っても、全体を見る目を落とさないため |
| `previous` | 2回目以降は必ず。前回の指摘を `resolved`（直った）か `carried_over`（残っている）に、前回の同じ原因の場所を `systemic` に `{finding, loc, status: fixed か remaining}` で書く | 言われた所だけを直して、同じ原因のほかの場所が残るのを見落とさないため |

人が読む欄は短く書く（症状・原因は200字、確かめ方は100字など。上限は `validate` が確かめる）。commit のハッシュは書かない。何が変わったかで書く。

## 後方互換

索引の `released` で決める。

- 本番に出ている物（本番、公開した package、古いアプリが残る API、保存済みのデータ）を、移す手立てなしに壊す → `must_fix`
- まだ出していない物を変える → 後方互換を求めない。互換のための層も勧めない
- 分からない → 壊す変更のときだけ、「本番に出ていますか」を待つ問い（`cannot_verify`）にする

## 記入済みの見本

止める変更の、短い見本。欄の埋め方の目安にする。

```json
{
  "version": "1",
  "change": {
    "base": "main", "head": "HEAD",
    "purpose": "管理画面の返金ボタンの2度押しで、二重に返金されないようにする（issue #44）",
    "summary": "管理画面の返金で、返金済みなら何もしないようにした"
  },
  "reader": "author",
  "triage": { "depth": "standard", "reason": "120行・3ファイルで、フルの条件に当たる行が無いため" },
  "findings": [{
    "id": "F1", "question": "breaks", "kind": "behavior", "severity": "must_fix",
    "file": "src/booking/cancel.ts", "line": 11,
    "title": "管理画面で返金した予約が、キャンセルで再び全額返る",
    "symptom": "管理画面で全額を返金したあと、利用者がキャンセルすると、もう一度全額が返る",
    "cause": "キャンセルの返金が、返金済みの額を見ずに代金の全額を返す",
    "condition": "管理画面で返金した予約を、期限内に利用者がキャンセルしたとき",
    "impact": "利用者に、払った額の2倍が返る",
    "fix": {
      "local": "キャンセルの返金額を「代金 − 返金済みの額」にする",
      "systemic": "返金の共通処理で、払った額を超えないよう上限をかける",
      "systemic_evidence": ["src/booking/reschedule.ts:18"],
      "recommended": "systemic"
    },
    "verified_by": "試験の予約で、管理画面の返金のあとにキャンセルを動かし、2回目の全額返金を確かめた",
    "compat": "released"
  }],
  "human_decisions": [{
    "id": "H1", "question": "全体の直し（返金の共通処理に上限）を、この PR に含めますか",
    "answer_form": "yes_no", "reason_kind": "scope_decision", "blocking": false,
    "reason": "全体の直しは、issue #44 の範囲を超えるため",
    "material": ["src/billing/refund.ts:6", "src/booking/reschedule.ts:18"],
    "after": "いいえなら、この PR ではキャンセルの返金額だけを直す"
  }],
  "rule_proposals": [{
    "id": "R1", "place": "test/refund.test.ts",
    "content": "test('返金の合計は払った額を超えない', ...)",
    "covers": "返金の合計が払った額を超える変更を、試験で止める",
    "examples": { "hit": "返金済みの額を見ずに返す変更", "safe": "返金の通知の文言だけを変える変更" },
    "false_positive_risk": "低い。払った額の扱いを変えたときだけ落ちる"
  }],
  "coverage": [
    { "file": "src/admin/refund.ts", "checked": "全部読んだ。呼び出し元を追った", "result": "ok", "note": "返金済みなら何もしない形になり、2度押しでは返らない", "callers_seen": 2 },
    { "file": "src/booking/cancel.ts", "checked": "全部読んだ", "result": "issue", "callers_seen": 3 },
    { "file": "test/admin-refund.test.ts", "checked": "読んで、試験を動かした", "result": "ok", "note": "2度押しの試験が足されている" }
  ],
  "checked_aspects": ["仕様との一致", "2度押し", "ほかの返金の入口"],
  "unchecked_aspects": ["権限（この変更は触れていない）"],
  "pre_existing": ["src/billing/refund.ts:6 返金の送信が失敗しても、返金済みとして記録する"],
  "not_reviewed": ["型の検査と lint（依存が入っておらず動かしていない）"]
}
```

マージしてよいときは、`findings` に `must_fix` が無く、`pass_reasons` を書く。例: `"pass_reasons": ["期限の値と比べ方が、変更の前後で同じことを、両方のコードを並べて確かめた", "試験12件が通ることを動かして確かめた"]`。

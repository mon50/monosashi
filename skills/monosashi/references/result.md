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
| `findings[].kind` | behavior・spec_mismatch・security・duplicate・dependency_direction・type_erosion・validation_bypass・second_source・second_owner・consistency・naming・readability・operability など | 利用者の学びと照らすため |
| `findings[].impact` | `must_fix` では必ず。利用者やチームに何が起きるかを、コードの名前を使わずに1文 | コードを知らない人にも止める理由が伝わるため |
| 根拠（`proof`・`key_fact`・`pass_reasons[]`・`suspicions[].proof`・`design.map` の各行） | どれも同じ形 `{claim, loc, level, run}`。`claim` は何を確かめたか、`loc` は見た場所の `file:line` のリスト（レビューした版の行。消した行など base にしか無い物は base の行）、`level` は確かさの段、`run` は段4以上で動かしたものと結果 | 根拠の確かさを1つの物差しで見せ、`validate` が1か所で確かめるため |
| 確かさの段（`level`） | 2 行を示した、3 道筋をたどった（`loc` を2つ以上）、4 動かした（`run` が要る）、5 動いているアプリで再現した。1（言っただけ）は根拠にならない | 「指摘なし」や「確かめた」が、どこまで本当かを読む人が分かるため（pstack の blast-radius の考え方） |
| `findings[].proof` | `must_fix` では必ず、段3以上。`second_source`・`second_owner` は `loc` に2つの場所 | 確かめたことだけ言う（P2）を、読む人が確かめられるため |
| `findings[].compat` | 本番に出ている物を変えるなら `released`、まだ出していないなら `unreleased`、分からないなら `unknown` | 後方互換を求めるかが、これで決まるため |
| `human_decisions[].blocking` | `true` は3つの場合だけ（この変更自身が決めた率・金額・期限・文言・方針が方針どおりか分からない／人が見ると決めた場所に触れた・往復が収束しない／目的の振る舞いそのものが正しいか決められない） | 待つ問いが多いと、マージしてよい変更まで止まるため |
| `human_decisions[].material` | 待つ問いでは必ず。`file:line` や仕様の箇所 | 人が答えるための材料が要るため |
| `rule_proposals[].policy` / `diff_loc` | 取り入れの提案のときだけ。方針の id と、今回の差分で効いたはずの `file:line`。1回に1件まで（`references/policies.md`） | 差分に根拠の無い提案はノイズになるため |
| `rule_proposals[].examples` | `hit`（止まる変更の例）と `safe`（止まってはいけない変更の例） | ルールを入れる前に、誤って止めないかを試せるため |
| `coverage` | 変えたファイルをすべて（2回目以降も PR 全体）。確かめたこと、結果（`issue`・`ok`・`partial`・`skipped`・`carried` 前回見て今回の変更なし）、`issue` 以外は理由（`note`）。標準とフルでは、索引の呼び出し元のうち見た数（`callers_seen`） | 網羅したかを、読む人が確かめられるため |
| `checked_aspects` / `unchecked_aspects` | 確かめた観点と、確かめていない観点（仕様との一致、境目の値、失敗したとき、同時に届いたとき、権限など） | 同上 |
| `pass_reasons` | マージしてよい判定のときは必ず。何を確かめて、なぜ問題ないかを2〜3つ、根拠の形で。「見つからなかった」だけは理由にならない | 「問題なし」に根拠を持たせるため |
| `key_fact` | マージしてよいときは必ず（見送りを除く）。安全と言える決め手の事実を1つ。段4に届かなければ、届いた段のまま書く。加えて `impact`（本番で何が変わり、何が変わらないか。本番に出ていない物ならそう書く）と `why_ok`（それで問題ないと言える理由）を書く | 安全だと言える理由の多くは1つの事実にかかっており、それを確かめれば多くの心配が一度に消えるため。「本番に影響が無いから」なのか「本番で変わるが確かめて問題ない」のかを、読む人が区別できるようにするため（2026-12-08 作者の指摘） |
| `suspicions` | 止める指摘が無いときは必ず（短くは1つ、ほかは2つ以上）。疑った点ごとに `what`（何を疑ったか）・`why_ok`（なぜ問題ないか）・`proof`（根拠） | 人が「ほんとに？」と思ったとき、すぐ確かめられるようにするため |
| `design` | 標準とフルでは必ず。`summary`（全体の形の見立て、3行まで）、`map`（`owners` 状態の持ち主・`decisions` 判断の場所・`boundaries` 外のデータを確かめる所。1行以上）、`from_scratch`（`same` と、false なら `shape` と数の入った `reduces`）。triage の `design_signals` があれば、どのコースでも `signals_checked` に `{loc, status: issue か ok, note}` で全件。短くでは `signals_checked` だけでよい（人向けの形に「全体の形」は出ない） | 変更が全体の形に合うかを、好みでなく場所と数で示すため |
| `rules_read` | triage の `rule_sources` をすべて。`{path, status: read か not_applicable, applied（当てはまった決まり）, note（当てはまらない理由）}` | repo 固有の決まりを読んだかを、読む人が確かめられるため |
| `not_reviewed` | 判定に響く順に、見ていないこと | 人が「AI が見たはず」と思い込まないため |
| `deploy` | 見送りを除き必ず（triage を渡したとき）。`merge_reaches`（`production` マージで本番に出る・`staging` 本番の前の環境に出る・`none` マージでは出ない・`unknown` 分からない）、`how`（いつ・どうやって本番に出るかと、その根拠を1文）、`later`（`none` のとき、本番に出る時。例: release ブランチに入れたとき）、`loc`（読んだ場所）。triage の `deploy` が手がかり。triage が CI や物差しから読んだ答えと変えるなら `override_reason`。triage が分からなかったのに答えを書くなら `loc` | 出し方で、マージの判断の慎重さが変わるため。マージで本番に出るなら、マージが最後の関門になる（2026-12-13 本人の指摘） |
| `overview` | 2回目以降は必ず。PR 全体が目的にまだ合っているか、直し方が場当たりでないかを1〜3行 | 範囲を前回からの差分に絞っても、全体を見る目を落とさないため |
| `previous` | 2回目以降は必ず。前回の指摘を `resolved`（直った）か `carried_over`（残っている）に、前回の同じ原因の場所を `systemic` に `{finding, loc, status: fixed か remaining}` で書く | 言われた所だけを直して、同じ原因のほかの場所が残るのを見落とさないため |
| `round` / `round_basis` | `round` は triage の値を写す。`round_basis`（往復に数えたかの根拠）は `validate --triage` が写すので、自分では書かない | rebase で中身が変わらないのに往復が増え、上限で止まるのを防ぎ、その判断を後から確かめられるようにするため（2026-12-09） |
| `human_answers` | 答えを待つ問いに人が答えたときだけ。`{decision, approved, by, at, text, source}`。下の「人の答えの写し方」に従う | 人が「よい」と答えた問いで、マージを止め続けないため（2026-12-09） |

人が読む欄は短く書く（題は30字、症状・原因は200字、根拠の文は150字、動かしたものは100字、全体の形は200字など。上限は `validate` が確かめる）。commit のハッシュは書かない。何が変わったかで書く。前の版と比べる根拠に限り、`claim` か `run` に `commit:<40文字の sha>` の形で1つの根拠に2つまで書ける。`validate --repo` が、repo にある commit で、レビューした head から辿れるか前回の head であることを確かめる。人向けの形では `abc1234` の7文字で出す。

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
    "proof": {
      "claim": "管理画面の返金のあとにキャンセルすると、2回目の全額返金が起きる",
      "loc": ["src/booking/cancel.ts:11", "src/admin/refund.ts:6"], "level": 4,
      "run": "試験の予約で、管理画面の返金のあとにキャンセルを動かした"
    },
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
  "design": {
    "summary": "返金の状態を書き換えるのは返金の共通処理だけで、変更もそれに沿っている",
    "map": {
      "owners": [{ "claim": "返金済みの額を書き換えるのは返金の共通処理だけ", "loc": ["src/billing/refund.ts:6", "src/admin/refund.ts:9"], "level": 3 }]
    },
    "from_scratch": { "same": true }
  },
  "deploy": {
    "merge_reaches": "production",
    "how": ".github/workflows/deploy.yml が main への push で本番に deploy する",
    "loc": [".github/workflows/deploy.yml:4"]
  },
  "checked_aspects": ["仕様との一致", "2度押し", "ほかの返金の入口"],
  "unchecked_aspects": ["権限（この変更は触れていない）"],
  "pre_existing": ["src/billing/refund.ts:6 返金の送信が失敗しても、返金済みとして記録する"],
  "not_reviewed": ["型の検査と lint（依存が入っておらず動かしていない）"]
}
```

マージしてよいときは、`findings` に `must_fix` が無く、`key_fact` と `pass_reasons` と `suspicions` を書く。マージで本番に出る（`deploy.merge_reaches` が `production`）なら、`key_fact` は段3以上にする（`validate` が確かめる）。段4に届かなければ、結論に「動かしては確かめていません」と出る。

問題ないと言える理由（`why_ok`）の種類は決めない。漏れがあると困るため、型にはめず、その変更で本当に言える理由を書く。よくある形の例（これに限らない）:

- 変えた物がまだ本番に出ていない（索引の比べた先に無い）
- 本番の振る舞いが変わらない（変更の前後で同じことを確かめた）
- 本番の振る舞いは変わるが、変わった後も仕様どおり（動かして確かめた）
- 変えた所に届く道が限られる（呼び出し元を読んだ）

スクリプトが索引から「比べた先と、変えた関数や型のうち本番に出ている数」を理由の横に添える。理由の文と食い違わないかを、読む人が照らせるようにするため。

例:

```json
{
  "key_fact": { "claim": "期限の値と比べ方が、変更の前後で同じ", "loc": ["src/booking/cancel.ts:14", "src/lib/date.ts:3"], "level": 4, "run": "試験『ちょうど24時間前』を含む12件を動かし、通った",
                "impact": "キャンセルと変更の期限は本番でも24時間のまま。定数の置き場所だけが変わる",
                "why_ok": "期限の値と比べ方が前後で同じで、消した定数を使う所も残っていない" },
  "pass_reasons": [{ "claim": "消した定数を使う所が残っていない", "loc": ["src/booking/cancel.ts:3"], "level": 2 }]
}
```

## 人の答えの写し方

答えを待つ問い（`blocking: true`）には、人が PR の会話欄に、1行目が `承認 H1 <head の sha 40文字>`（認めないなら `却下 H1 <sha>`）のコメントで答える（README の「人が決めたことの書き方」）。そのコメントを `human_answers` に1問1件で写す。`validate --pr owner/name#12 --repo <repo>` がコメントを GitHub から取りに行って確かめ、待つ問いすべてに確かめた `承認` がそろったときだけ、判定を「人が決めるまで待つ」から外す。

- **人が書いたコメントから、本文全体をそのまま写す。** 答えを作らない。要約しない。一部だけを写さない。会話の流れから「認めたはず」と読み取らない。審査する側が答えを作れると、人が決める線が消えるため
- `decision`・`approved`・`head`: コメントの1行目の問いの番号、`承認` なら true・`却下` なら false、sha。`validate` は1行目からだけ読み、ここに書いた値と違えば確かめられないとする
- `question`: 答えた問いの原文（`human_decisions[].question`）
- `by` と `at`: コメントを書いた人の GitHub のアカウントと、コメントの日時（時差つきの ISO 8601）
- `text`: コメントの本文全体
- `source`: `{"kind": "github", "url": "<この PR の会話欄のコメントの URL（#issuecomment-…）>"}`。review と行コメントは出どころにしない。1つのコメントは1つの答えにだけ使う。会話の道具での答え `{"kind": "chat", "tool", "item", "event"}`（0.13.0 までの `orca` も同じ扱い）も書けるが、`validate` から取りに行けないので、その問いは待つまま残る
- `verification` は `validate` が書き直す。自分では書かない

`validate` が確かめること（どれか1つでも外れたら、その問いは待つまま。形が崩れていれば落とす）:

1. URL が、このレビューの PR の会話欄のコメントで、GitHub から取れる
2. PR の base が repo の default_branch で、`by` が default_branch の `.monosashi/config.json` の `human_approvers` にいる（GitHub から読む。`--ruler` や利用者の設定は使わない）
3. コメントを書いた人が `by` と同じで、`type` が `User`、GitHub App を通していない
4. `text` がコメントの本文全体と一致し、AI が書いた印（`Generated with [Claude Code]` など）が無い
5. 1行目が `承認|却下 H<番号> <sha 40文字>` の形で、2行目より後に承認・却下の行が無く、番号・認めたかが `decision`・`approved` と同じ、問いの原文が今回の問いと同じ
6. 1行目の sha が、GitHub の PR の今の head と40文字すべて同じ（前の head への承認は、中身が同じ rebase でも引き継がない。結果の `round_basis`・`change.head_sha`・`--triage` のファイル・手元の clone は使わない）。`at` が GitHub の記録と2分以内で合う
7. 同じコメントを、ほかの問いへの答えに使っていない

確かめられないこと: その人のトークンを持つ道具（Bot など）が書いたコメントと、その人が手で書いたコメントは、GitHub の記録では区別できない（README の「確かめられないこと」）。

```json
{"human_answers": [{
  "decision": "H1", "question": "workflow の変更を入れてよいですか", "head": "c5809754ea39f1d2b7e6a0c4d8b3f5e9a1c2d7e6",
  "approved": true, "by": "alice", "at": "2026-12-09T10:12:00+09:00",
  "text": "承認 H1 c5809754ea39f1d2b7e6a0c4d8b3f5e9a1c2d7e6\nworkflow の変更はこれでよいです",
  "source": { "kind": "github", "url": "https://github.com/owner/name/pull/12#issuecomment-123456" }
}]}
```

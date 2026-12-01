# booking-app

予約とキャンセルを扱う小さなサービス。TypeScript。Node 26 で型を外してそのまま動かす。

## 層の決まり

- `src/ui/` は画面。データは `src/api/` を通して取る。`src/db/` を直接読まない
- `src/api/` は画面向けの入口。`src/booking/` と `src/db/` を呼ぶ
- `src/booking/`・`src/billing/`・`src/admin/` は、決まりごとの処理を持つ
- `src/admin/` は管理画面とその処理を持つ。管理画面は `src/db/` を読んでよい
- 日時の表示は `src/lib/date.ts` の `formatJst()` を使う。同じ処理を書き直さない
- 予約の ID は `src/lib/ids.ts` の `BookingId` で受け渡す。外から来た文字列は `parseBookingId()` を通してから渡す。`as BookingId` は `ids.ts` の中だけで使う（別の文字列を予約の ID として渡す誤りを、型で止めるため）
- 予約の決まり（期限、返金）は `docs/rules.md` にある

## 確かめ方

- 試験: `npm test`
- 型と lint は CI で動かす（手元では `npm install` のあと `npm run typecheck`・`npm run lint`）

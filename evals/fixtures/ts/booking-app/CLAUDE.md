# booking-app

予約とキャンセルを扱う小さなサービス。TypeScript。Node 26 で型を外してそのまま動かす。

## 層の決まり

- `src/ui/` は画面。データは `src/api/` を通して取る。`src/db/` を直接読まない
- `src/api/` は画面向けの入口。`src/booking/` と `src/db/` を呼ぶ
- `src/booking/`・`src/billing/`・`src/admin/` は、決まりごとの処理を持つ
- 予約の決まり（期限、返金）は `docs/rules.md` にある

## 確かめ方

- 試験: `npm test`（`node --test`）
- 型: `npm run typecheck`
- lint: `npm run lint`

<!-- 要約のコメント（PR に1つ） -->
### レビュー: マージ前に直すことが2つあります

返金の処理に触れているので、いつもより深く見ました。行ごとのコメントも付けています。

**マージ前に直すこと**
- [ ] 同じ予約を2回キャンセルすると、返金が2回行われる（[`cancel.ts:41`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L41)）
- [ ] 日付の処理が `src/lib/date.ts` の `formatJst()` と重なっている（[`cancel.ts:12`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L12)）

**決めてほしいこと**（このコメントへの返信で答えてください）
- [ ] 二重の返金を、返金の側で直しますか？ 予約の変更と管理画面からの返金も、確かめずに返金を呼んでいます。直す範囲がこの PR を超えるので、AI では決められませんでした。
- [ ] キャンセルの期限は「予約の24時間前まで」で合っていますか？ （[`cancel.ts:33`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L33)）PR の説明と #40 に期限が書いていないので、AI では決められませんでした。予約の変更も24時間前までです。
- [ ] 返金の処理を、人が確かめてください。この repo では、お金に関わる変更は人が見ると決めています。

<details>
<summary>直すとよいこと（1つ）と、次から機械で止める案（1つ）</summary>

- 関数名 `handle2`（[`cancel.ts:27`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L27)）では、何をするか分かりません。`cancelBooking` のような名前にすると、呼び出す側で迷いません。
- `console.log` の消し忘れが2か所ありました（[`cancel.ts:55`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L55)・[`refund.ts:30`](https://github.com/example/booking-app/blob/a1b2c3d/src/billing/refund.ts#L30)）。ESLint に次の1行を足すと、次からは CI で止まります（`scripts/` は対象外）。
  ```json
  "no-console": ["error", { "allow": ["warn", "error"] }]
  ```
</details>

<details>
<summary>このレビューで見ていないこと</summary>

決済会社の試験用の画面での動き。
</details>

---

<!-- 行ごとのコメント（cancel.ts 41行目） -->
**同じ予約を2回キャンセルすると、返金が2回行われます**

キャンセル済みかを確かめないまま `refund()` を呼んでいます。利用者がボタンを2回押したときや、通信が再送されたときに起きます。

直し方は2つあります。

- **全体での直し（おすすめ）**: 返金の側で、同じ予約に二重に返金できないようにする。予約の変更（[`reschedule.ts:48`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/reschedule.ts#L48)）と管理画面（[`admin/refund.ts:22`](https://github.com/example/booking-app/blob/a1b2c3d/src/admin/refund.ts#L22)）も同じ形で返金を呼んでいます。この PR の範囲を超えるので、要約のコメントで決めてください。
- **この PR での直し**: 下の案のとおり、キャンセル済みなら何もせずに返す。

<details>
<summary>この PR での直しの案</summary>

```suggestion
if (booking.status === "cancelled") return booking;
await refund(booking);
```

「2回目のキャンセル」のテストも足してください。
</details>

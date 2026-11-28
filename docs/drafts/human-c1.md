**まず、返金が2回行われる不具合を直してください。** 直し方は2つあり、おすすめは返金の側で直す方です。このままではマージできません。

| | 一言で | 場所 |
|---|---|---|
| 🔴 **1** | 2回キャンセルすると返金が2回 | [`cancel.ts:41`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L41) |
| 🔴 2 | 日付の処理が2か所にある | [`cancel.ts:12`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L12) |
| ❓ 3 | 二重の返金を、返金の側で直す？ | [`refund.ts:18`](https://github.com/example/booking-app/blob/a1b2c3d/src/billing/refund.ts#L18) |
| ❓ 4 | 期限は24時間前で合っている？ | [`cancel.ts:33`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L33) |
| ❓ 5 | 返金の処理を人が確かめる | [`refund.ts`](https://github.com/example/booking-app/blob/a1b2c3d/src/billing/refund.ts) |
| 🟡 6 | 関数名 `handle2` が分かりにくい | [`cancel.ts:27`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L27) |
| ⚙️ 7 | `console.log` を ESLint で止める | [`cancel.ts:55`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/cancel.ts#L55)・[`refund.ts:30`](https://github.com/example/booking-app/blob/a1b2c3d/src/billing/refund.ts#L30) |

🔴 マージ前に直す　❓ 決めてほしい　🟡 直すとよい　⚙️ 次から機械で

<details><summary>🔴 1 同じ予約を2回キャンセルすると、返金が2回行われる</summary>

キャンセル済みかを確かめずに、返金の処理を呼んでいます。ボタンの2度押しや通信の再送で起きます。

- この PR での直し: 返金の前に、キャンセル済みなら何もせずに返す。「2回目のキャンセル」のテストを足す
- 全体での直し（おすすめ）: 返金の側で、同じ予約に二重に返金できないようにする。予約の変更（[`reschedule.ts:48`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/reschedule.ts#L48)）と管理画面（[`admin/refund.ts:22`](https://github.com/example/booking-app/blob/a1b2c3d/src/admin/refund.ts#L22)）も、確かめずに返金を呼んでいます。「返金は1つの予約に1回だけ」という目的には、こちらが合います

全体で直すと、この PR の範囲を超えます。どちらで直すかは ❓ 3 で決めてください。
</details>
<details><summary>🔴 2 日付の処理が2か所にある</summary>

`toJstString()` は [`src/lib/date.ts:8`](https://github.com/example/booking-app/blob/a1b2c3d/src/lib/date.ts#L8) の `formatJst()` と同じ処理です。書き方を変えるとき2か所を直すことになります。
直し方: `formatJst()` を使い、`toJstString()` を消す。
</details>
<details><summary>❓ 3 二重の返金を、返金の側で直す？（はい／いいえ）</summary>

はい: 返金の側で直す PR を別に作り、この PR はそれを使う形にする。
いいえ: この PR では、キャンセル済みなら返す直しだけを入れる。予約の変更と管理画面には同じ不具合が残るので、別の作業として記録する。
AI が決められなかった理由: 直す範囲がこの PR を超えるため、どこまで今回やるかは人が決めることだからです。
</details>
<details><summary>❓ 4 期限は24時間前で合っている？（はい／いいえ）</summary>

PR の説明にも issue #40 にも期限が無いので、AI では決められませんでした。予約の変更（[`reschedule.ts:20`](https://github.com/example/booking-app/blob/a1b2c3d/src/booking/reschedule.ts#L20)）も24時間前までです。
</details>
<details><summary>❓ 5 返金の処理を人が確かめる（はい／いいえ）</summary>

この repo では、お金に関わる変更は人が見ると決めています。AI は決済会社の試験用の画面では動かしていません。
</details>
<details><summary>🟡 6・⚙️ 7</summary>

- 6: `cancelBooking` のような名前にすると、呼び出す側で迷いません。
- 7: ESLint に `"no-console": ["error", { "allow": ["warn", "error"] }]` を足す（`scripts/` は対象外）。
</details>

深く見ました（返金に触れるため）。この PR の目的は「利用者が自分で予約を取り消せるようにする」（issue #40）と読みました。見ていないのは、決済会社の試験用の画面での動き。リンクは、レビューした commit（`a1b2c3d`）の行を開きます。

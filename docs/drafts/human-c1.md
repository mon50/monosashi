**まず、返金が2回行われる不具合を直してください。** このままではマージできません。

| | 一言で | 場所 |
|---|---|---|
| 🔴 **1** | 2回キャンセルすると返金が2回 | `cancel.ts:41` |
| 🔴 2 | 日付の処理が2か所にある | `cancel.ts:12` |
| ❓ 3 | 期限は24時間前で合っている？ | `cancel.ts:33` |
| ❓ 4 | 返金の処理を人が確かめる | `refund.ts` |
| 🟡 5 | 関数名 `handle2` が分かりにくい | `cancel.ts:27` |
| ⚙️ 6 | `console.log` を ESLint で止める | 2か所 |

🔴 マージ前に直す　❓ 決めてほしい　🟡 直すとよい　⚙️ 次から機械で

<details><summary>🔴 1 同じ予約を2回キャンセルすると、返金が2回行われる</summary>

キャンセル済みかを確かめずに、返金の処理を呼んでいます。ボタンの2度押しや通信の再送で起きます。
直し方: 返金の前に、キャンセル済みなら何もせずに返す。「2回目のキャンセル」のテストを足す。
</details>
<details><summary>🔴 2 日付の処理が2か所にある</summary>

`toJstString()` は `src/lib/date.ts` の `formatJst()` と同じ処理です。書き方を変えるとき2か所を直すことになります。
直し方: `formatJst()` を使い、`toJstString()` を消す。
</details>
<details><summary>❓ 3 期限は24時間前で合っている？（はい／いいえ）</summary>

PR の説明にも issue #40 にも期限が無いので、AI では決められませんでした。予約の変更も24時間前までです。
</details>
<details><summary>❓ 4 返金の処理を人が確かめる（はい／いいえ）</summary>

この repo では、お金に関わる変更は人が見ると決めています。AI は決済会社の試験用の画面では動かしていません。
</details>
<details><summary>🟡 5・⚙️ 6</summary>

- 5: `cancelBooking` のような名前にすると、呼び出す側で迷いません。
- 6: ESLint に `"no-console": ["error", { "allow": ["warn", "error"] }]` を足す（`scripts/` は対象外）。
</details>

深く見ました（返金に触れるため）。見ていないのは、決済会社の試験用の画面での動き。

# 1回目のレビュー（11/27 13:10、commit「予約の確認メールを送る」まで）

判定: このままではマージできない

1. マージ前に直す: `src/notify/confirmation-mail.ts:13` の `toJstString()` は、`src/lib/date.ts` の `formatJst()` と同じ出力です。CLAUDE.md の「formatJst() を使う。同じ処理を書き直さない」に反します。formatJst() を使ってください
2. 直すとよい: `src/booking/create.ts:11` で、予約を保存した後にメールの送信が失敗すると、予約は残ったまま呼び出し側に失敗が返ります。扱いを決めてください
3. 小さな改善: `test/confirmation-mail.test.ts` に、日本時間で日付をまたぐ例がありません

---

作者の返事（11/27 16:45）: 1 は直しました。2 と 3 は、決済の通知の作り直しと一緒に #56 で直します。

# 予約を探す画面を足す

## 説明
自分の予約を、状態・期間・メモの言葉で探せる画面を足しました。並べ替えとページ分けもできます。

- `src/booking/search.ts`: 探す条件と並べ替え
- `src/api/search.ts`: 画面向けの入口
- `src/ui/search-page.ts`: 画面
- `docs/search.md`: 使い方

## 確かめたこと
- `npm test` が通る

## 紐づく issue
#48 予約が増えてきたので、自分の予約を探せるようにしたい

# 反応から学ぶ

手順9で読む。学びは、人の反応から作る「この種類の指摘は、この場所では出さない・軽くする」という決まり。

## 置き場所と決め方

- 置き場所は利用者の設定（`~/.config/monosashi/learnings.json`）。`ruler` が読み、`validate` が当てる
- 足すかは人が決める。AI は案を見せるだけで、人が「はい」と言うまで足さない。外れた学びで、本当の問題まで出なくなるのを防ぐため
- 止める重さの指摘（お金、権限、データ、仕様との食い違い）は、学びがあっても消さない。「外れが多かった種類」と添えるだけにする

## 会話から

人が「これは違う」「意図どおり」と指摘を否定したら、学びの案を1行で見せる。

> 学びの案: `src/legacy/**` の命名の指摘（naming）は、今後出さない。理由: 古いコードの名前は、移行が終わるまで変えないため。足しますか？（はい／いいえ）

人が認めたら、次で足す。

```
python3 scripts/monosashi.py learn add --kind naming --path "src/legacy/**" --do suppress --why "移行が終わるまで名前を変えない" --source chat
```

軽くするだけなら `--do downgrade`（直すとよい → 小さな改善）。

## GitHub から

`post` で投稿した行コメントには、目に見えない印（`<!-- monosashi:F1 kind=naming -->`）が入る。印のあるコメントへの 👍👎 と返信を、次で集める。

```
python3 scripts/monosashi.py learn github --repo owner/name
```

出てくるのは案（`proposals`）だけ。👎 が3件以上かつ6割以上なら出さない案、2件以上かつ半分以上なら軽くする案になる。案を人に見せ、認められた物だけを `learn add` で足す。

## 一覧

```
python3 scripts/monosashi.py learn list
```

# monosashi

コードレビューの Agent Skill。変更を、使う人やチームの物差しに当てて測り、起こりうる問題ごとに「機械・AI・人のどれが止めるか」を返す。

> 作成中（0.13.0）。試験の題材で確かめながら直している。

## 何をするか

- 「壊れないか」（仕様との一致、挙動、安全性）、「育てられるか」（設計の整合、保守性）、「全体の形に合うか」（状態の持ち主、判断の場所、継ぎ足しか作り直しか）の3つの問いで見る
- 確かめた指摘だけを、`file:line` と確かさの段（行を示した・道筋をたどった・動かした・アプリで再現した）の根拠と一緒に返す。マージしてよいときは、安全と言える決め手を1つ示す
- 機械で止められる問題は、コメントでなく lint・型・テスト・hook のルール案にして返す
- AI が決められないことは、決められなかった理由と一緒に人へ渡す
- 毎回すべてを見ない。変更の大きさと中身から、見送り・短く・標準・フルのコースを選ぶ
- 読む人（書いた本人、別のレビュー者、前提を知らない人）に合わせて書き分ける
- 見る観点、止める線、出す量、返す形（その場で読む・AI が直しを回す・GitHub に投稿する）は、利用者・repo・呼び出しごとに変えられる

ファイルを変えず、push もマージもしない。決めるのは人と、人が決めた仕組みである。

## 入れ方

repo を手元に置き、`skills/monosashi` を各ツールの skill の置き場所にリンクする。

```bash
git clone https://github.com/mon50/monosashi ~/src/monosashi

# Claude Code（自分だけ）
ln -s ~/src/monosashi/skills/monosashi ~/.claude/skills/monosashi

# Codex（自分だけ）
mkdir -p ~/.agents/skills && ln -s ~/src/monosashi/skills/monosashi ~/.agents/skills/monosashi
```

- チームで使うなら、repo の `.claude/skills/monosashi`（Claude Code）や `.agents/skills/monosashi`（Codex）に置く
- 呼び方: Claude Code は `/monosashi`、Codex は `$monosashi`。「レビューして」と頼むだけでも使われる
- 更新は `git -C ~/src/monosashi pull`
- Python 3.9 以上が要る（標準ライブラリだけ）。GitHub への投稿には `gh` が要る

### ツールごとの違い

| | Claude Code | Codex |
|---|---|---|
| 読む設定 | `SKILL.md` の `allowed-tools`（スクリプトと読むだけの git を、確認なしで動かす） | `agents/openai.yaml`（画面に出す名前と、既定の頼み方） |
| フルのコース | subagent を3つ起動して並べて見る | 同じ。Codex は頼まれたときだけ subagent を起動するので、SKILL.md がはっきり頼む。起動できないときは1つの文脈で順に見て、そのことを結果に書く |

## 人が決めたことの書き方

monosashi が「人が決めるまで待つ」とした問い（CI の workflow の変更、往復の上限など）に人が答えたら、結果の JSON の `human_answers` に写してから、`validate --pr owner/name#12 --repo <repo>` を通し直す。`validate` が答えの出どころを GitHub から取りに行って確かめ、待つ問いすべてに確かめた答えがそろったときだけ、判定が変わる。

- 人の答えは、人が書いた場所（PR のコメント）から、原文のまま写す。レビューする側が答えを作らない
- 認める人は、物差しの `human_approvers`（GitHub のアカウント）に書く。空なら、どの答えも判定を変えない
- 答えは、その回の head と問いの原文に結び付く。変更のあとは、もう一度答えてもらう
- Orca の会話での答えは、`validate` から取りに行けないので、判定を変えない。PR のコメントで答えてもらう
- 書き方は `skills/monosashi/references/result.md` の「人の答えの写し方」にある

### 確かめられないこと（限界）

`validate` は、コメントを書いたアカウントが `human_approvers` にいて、`type` が `User` で、GitHub App を通していないことまでは確かめる。しかし、**同じアカウントで `gh` を使う Bot が書いたコメントと、その人が Web やスマホのアプリで書いたコメントは区別できない。**

- `gh` は OAuth App のトークン（`gho_` で始まる）で動く。この形で書いたコメントは、REST API の記録で `user.type` が `User`、`performed_via_github_app` が `null` になり、Web から書いたコメントと同じ形になる（2026-12-09 に mon50 の repo のコメントで確かめた。`performed_via_github_app` が埋まるのは、GitHub App から書いたコメントだけだった）
- 本文の AI の印（`Generated with [Claude Code]` など）は弾くが、印を付けない Bot は弾けない

区別できるようにするには、Bot に人と別の書き手を持たせる。たとえば Bot を GitHub App か別のアカウントで動かすと、Bot のコメントは `type: Bot` か別のアカウント名になり、`validate` が落とす。そうするまでは、`human_approvers` の人のアカウントの `gh` を Bot に使わせる限り、「人が書いた」ことは保証できない。

## 設計思想

12の原則と、その根拠は `docs/concept.md` にある。レビューの流れは `docs/flow.md`、ファイルの構成は `docs/structure.md` にある。

## 対応する環境

Agent Skills の標準に沿って書く。subagent を使える環境（Claude Code など）では、フルのコースのときだけ、観点ごとに並列で見て、確かめの段を別に置く。

## ライセンス

MIT

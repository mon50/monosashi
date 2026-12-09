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

monosashi が「人が決めるまで待つ」とした問い（CI の workflow の変更、往復の上限など）には、人が PR の会話欄にコメントで答える。1行目は次の形にする。

```
承認 H1 c5809754ea39f1d2b7e6a0c4d8b3f5e9a1c2d7e6
workflow の変更はこれでよいです
```

- 1行目: `承認`（認めない答えは `却下`）、問いの番号（`H1`）、答えた時点の PR の head の sha（40文字すべて。`git rev-parse HEAD` か PR の Commits の画面で写す）。2行目からは自由に書いてよいが、承認・却下の形の行は書かない（書くと落ちる）
- 1つのコメントで答えるのは1つの問いだけ。問いが2つなら、コメントも2つ書く
- head が変わったら、新しい head の sha でもう一度答える。中身が同じ rebase でも答え直す（中身が同じかは手元の clone で計算するしかなく、clone は書き換えられるため）

レビューする側は、そのコメントを本文ごと `human_answers` に写し、`validate --pr owner/name#12 --repo <repo>` を通し直す。問いの番号・認めたか・head は、`validate` がコメントの1行目からだけ読む。待つ問いすべてに確かめた `承認` がそろったときだけ、判定が変わる。

- 人の答えは、人が書いたコメントから、本文全体をそのまま写す。レビューする側が答えを作らない。一部だけを写すと落ちる
- 認める人は、repo の default_branch の `.monosashi/config.json` の `human_approvers`（GitHub のアカウント）だけで決まる。`validate` が GitHub から default_branch の版を読む。`--ruler`、利用者の設定（`~/.config/monosashi/config.json`）、呼び出しの指定、手元の clone では足せない。PR の base が default_branch でなければ、承認しない
- 今の head は、`validate` が GitHub の PR から取る。結果の JSON や `--triage` のファイルに書かれた head や `round_basis` は使わない。承認は、1行目の sha が今の head と40文字すべて同じときだけ使う。中身が同じ rebase でも、前の head への承認は引き継がない。push したら、今の head でもう一度答えてもらう
- Orca の会話での答えは、`validate` から取りに行けないので、判定を変えない
- 書き方は `skills/monosashi/references/result.md` の「人の答えの写し方」にある

### 確かめられないこと（限界）

`validate` は、コメントを書いたアカウントが `human_approvers` にいて、`type` が `User` で、GitHub App を通していないことまでは確かめる。しかし、次のことは保証できない。

1. **その人のトークンを持つ道具の投稿は、その人の手の投稿と区別できない。** `gh` に限らず、その人の PAT（個人用のトークン）や OAuth のトークンで動く道具（Bot、スクリプト、エディタの拡張など）が書いたコメントは、REST API の記録で `user.type` が `User`、`performed_via_github_app` が `null` になり、Web やスマホのアプリから書いたコメントと同じ形になる。GraphQL の IssueComment にも、どこから書いたかを示す欄は無い（メールからの投稿を示す `createdViaEmail` だけ）。2026-12-09 に mon50 の repo のコメントで確かめた。`performed_via_github_app` が埋まっていたのは、GitHub App（Codex）のコメントだけだった
2. **review と行コメントは出どころにしない。** review（Approve や Request changes の本文）の REST API の記録には `performed_via_github_app` の欄が無く、GitHub App が書いた review を見分けられないため。出どころは PR の会話欄のコメントだけにする
3. **認める人の一覧は、default_branch の `.monosashi/config.json` だけから読む。** PR の中で一覧を書き換えても、default_branch にマージされるまで効かない。PR の base が default_branch でないときは承認しない。一覧を書き換えたブランチへ PR の base を向け直せるため。`--ruler` や利用者の設定から足せると、レビューする側の Bot が自分を足せるため

4. **往復の数は、前回の結果に頼る。** `triage` は、前回の結果（`--previous` のファイル、PR に残した印のコメント、`~/.config/monosashi/runs/` のファイル）の `round` と `head` に1を足して数える。Bot はこれらを書けるので、`round` を小さく書けば上限を逃れられる。中身の比べ（base は GitHub の PR の base の sha）は固めたが、数の出発点は守れていない

区別できるようにするには、Bot に人と別の書き手を持たせる。たとえば Bot を GitHub App か別のアカウントで動かすと、Bot のコメントは `type: Bot`、App の名前つき、または別のアカウント名になり、`validate` が落とす。そうするまでは、`human_approvers` の人のトークンを Bot に使わせる限り、「人が書いた」ことは保証できない。

## 設計思想

12の原則と、その根拠は `docs/concept.md` にある。レビューの流れは `docs/flow.md`、ファイルの構成は `docs/structure.md` にある。

## 対応する環境

Agent Skills の標準に沿って書く。subagent を使える環境（Claude Code など）では、フルのコースのときだけ、観点ごとに並列で見て、確かめの段を別に置く。

## ライセンス

MIT

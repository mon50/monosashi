# monosashi

[![test](https://github.com/mon50/monosashi/actions/workflows/test.yml/badge.svg)](https://github.com/mon50/monosashi/actions/workflows/test.yml)

コードレビューの Agent Skill。変更を、使う人やチームの物差しに当てて測り、起こりうる問題ごとに「機械・AI・人のどれが止めるか」を返す。

[English README](README.md)

> **言葉について:** skill の本文（`SKILL.md`・`prompts/`・`references/`）と出力の見出しは日本語で書いている。英語で頼むと、人が書く欄は英語になるが、見出しは日本語のまま。1.0.0 の出力は日本語で、英語の出力は今後の版で扱う。訳の貢献を歓迎する（[CONTRIBUTING.md](CONTRIBUTING.md)）。

## 何をするか

- 「壊れないか」（仕様との一致、挙動、安全性）、「育てられるか」（設計の整合、保守性）、「全体の形に合うか」（状態の持ち主、判断の場所、継ぎ足しか作り直しか）の3つの問いで見る
- 確かめた指摘だけを、`file:line` と確かさの段（行を示した・道筋をたどった・動かした・アプリで再現した）の根拠と一緒に返す。マージしてよいときは、安全と言える決め手を1つ示す
- 機械で止められる問題は、コメントでなく lint・型・テスト・hook のルール案にして返す
- AI が決められないことは、決められなかった理由と一緒に人へ渡す
- 毎回すべてを見ない。変更の大きさと中身から、見送り・短く・標準・フルのコースを選ぶ
- 読む人（書いた本人、別のレビュー者、前提を知らない人）に合わせて書き分ける
- 見る観点、止める線、出す量、返す形（その場で読む・AI が直しを回す・GitHub に投稿する）は、利用者・repo・呼び出しごとに変えられる

ファイルを変えず、push もマージもしない。決めるのは人と、人が決めた仕組みである。

## 要る物

- Python 3.9 以上（標準ライブラリだけ）
- Git
- [`gh`](https://cli.github.com/)（GitHub への投稿と、人の答えを確かめるときだけ）
- Agent Skills を読めるエージェント（Claude Code、Codex など）

## 入れ方

repo をどこかに置き、`skills/monosashi` を各ツールの skill の置き場所にリンクする。例では `~/monosashi` に置く。場所はどこでもよい。

```bash
git clone https://github.com/mon50/monosashi.git ~/monosashi

# Claude Code（自分だけ）
mkdir -p ~/.claude/skills && ln -s ~/monosashi/skills/monosashi ~/.claude/skills/monosashi

# Codex（自分だけ）
mkdir -p ~/.agents/skills && ln -s ~/monosashi/skills/monosashi ~/.agents/skills/monosashi
```

- チームで使うなら、repo の `.claude/skills/monosashi`（Claude Code）や `.agents/skills/monosashi`（Codex）に置く
- 更新は `git -C ~/monosashi pull`。版を決めて使うなら `git -C ~/monosashi checkout v1.0.0`

### ツールごとの違い

| | Claude Code | Codex |
|---|---|---|
| 読む設定 | `SKILL.md` の `allowed-tools`（スクリプトと読むだけの git を、確認なしで動かす） | `agents/openai.yaml`（画面に出す名前と、既定の頼み方） |
| フルのコース | subagent を3つ起動して並べて見る | 同じ。Codex は頼まれたときだけ subagent を起動するので、SKILL.md がはっきり頼む。起動できないときは1つの文脈で順に見て、そのことを結果に書く |

## 使い方

- 呼び方: Claude Code は `/monosashi`、Codex は `$monosashi`。「レビューして」「マージしてよいか見て」と頼むだけでも使われる
- 「ざっと」「公開前に」などと頼むと、型（`quick`・`audit` など）に置き換えて渡す

決まった処理は `skills/monosashi/scripts/monosashi.py` が行う。エージェントが呼ぶが、自分で動かしてもよい。

```bash
S=~/monosashi/skills/monosashi/scripts/monosashi.py
python3 $S ruler   --repo . --base main > ruler.json          # 物差しを重ねる
python3 $S triage  --repo . --base main --ruler ruler.json    # 大きさ、種類、コース、往復の回数
python3 $S index   --repo . --base main                       # 呼び出し元、試験、同じ名前の定義
python3 $S validate result.json --ruler ruler.json --triage triage.json --repo . --pr owner/name#12
python3 $S save    result.json --repo .                       # 次の回のために残す
python3 $S render  result.json --form human                   # agent・github も選べる
python3 $S post    result.json --repo owner/name --pr 12      # 中身を表示する。--yes で投稿する
python3 $S --version
```

`validate` は結果の形と `file:line` の実在を確かめ、判定（`pass`・`needs_human`・`block`）を計算して結果に書き込む。判定をエージェントが自分で付けることはない。

## 設定

次の順に重ね、後のものが勝つ。

1. 利用者: `~/.config/monosashi/config.json`
2. repo: **base ブランチ**の `.monosashi/config.json`（PR が自分のレビューを甘くできないよう、作業ツリーでなく base から読む）
3. 呼び出し: 頼まれたことばを `--call` の JSON にして渡す

repo が止めるとした重さ（`block_on`）と、人へ渡す場所（`human_paths`）は、呼び出しで減らせない。減らそうとした指定は使わず、結果の `ruler.ignored` に残す。

`.monosashi/config.json` の例:

```json
{
  "block_on": ["must_fix"],
  "nit_max": 3,
  "skip_paths": ["vendor/**", "**/*.generated.ts"],
  "human_paths": ["src/billing/**", ".github/workflows/**"],
  "human_approvers": ["alice", "bob"],
  "round_max": 3,
  "preset": "standard"
}
```

| 項目 | 既定 | 意味 |
|---|---|---|
| `block_on` | `["must_fix"]` | マージを止める重さ。`[]` にすると助言だけになる |
| `nit_max` | `5` | 1回に出す小さな改善の上限 |
| `skip_paths` | `[]` | 見ないパス（glob） |
| `human_paths` | `[]` | 触れたら、問題が無くても人へ渡すパス（お金、認証、CI など） |
| `human_approvers` | `[]` | 待つ問いへの答えとして認める GitHub のアカウント。GitHub の default_branch の版**だけ**から読む（下を参照） |
| `forms` | `["human"]` | 返す形。`human`・`agent`・`github` |
| `depth` | `references/ruler.md` | コースの下限・上限と、大きさの目安 |
| `round_max` | `3` | 往復の上限。超えたら「やり方を考え直す」を人へ渡す |
| `reader` | `"auto"` | `author`・`reviewer`・`outsider`・`auto` |
| `preset` | 無し | `standard`・`gate`・`audit`・`quick`（`assets/presets.json`） |

すべての項目は [`skills/monosashi/references/ruler.md`](skills/monosashi/references/ruler.md) と [`assets/config.schema.json`](skills/monosashi/assets/config.schema.json) にある。base ブランチの `REVIEW.md` も、レビューの決まりとして読む。

手元に残す物（結果、学び、提案の記録）は `~/.config/monosashi/` に置く。別の場所にするなら `MONOSASHI_HOME` を指定する。

## 人が決めたことの書き方

monosashi が「人が決めるまで待つ」とした問い（CI の workflow の変更、往復の上限など）には、`human_approvers` の人が PR の会話欄にコメントで答える。1行目は次の形にする。

```
承認 H1 c5809754ea39f1d2b7e6a0c4d8b3f5e9a1c2d7e6
workflow の変更はこれでよいです
```

- 1行目: `承認`（認めない答えは `却下`）、問いの番号（`H1`）、答えた時点の PR の head の sha（40文字すべて。`git rev-parse HEAD` か PR の Commits の画面で写す）。2行目からは自由に書いてよいが、承認・却下の形の行は書かない（書くと落ちる）
- 1つのコメントで答えるのは1つの問いだけ。問いが2つなら、コメントも2つ書く
- head が変わったら、新しい head の sha でもう一度答える。中身が同じ rebase でも答え直す（中身が同じかは手元の clone で計算するしかなく、clone は書き換えられるため）

レビューする側は、そのコメントを本文ごと `human_answers` に写し、`validate --pr owner/name#12 --repo <repo>` を通し直す。問いの番号・認めたか・head は、`validate` がコメントの1行目からだけ読む。待つ問いすべてに確かめた `承認` がそろったときだけ、判定が変わる。

- 人の答えは、人が書いたコメントから、本文全体をそのまま写す。レビューする側が答えを作らない。一部だけを写すと落ちる
- 認める人は、repo の default_branch の `.monosashi/config.json` の `human_approvers`（GitHub のアカウント）だけで決まる。`validate` が GitHub から default_branch の版を読む。`--ruler`、利用者の設定、呼び出しの指定、手元の clone では足せない。PR の base が default_branch でなければ、承認しない
- 今の head は、`validate` が GitHub の PR から取る。結果の JSON や `--triage` のファイルに書かれた head や `round_basis` は使わない。承認は、1行目の sha が今の head と40文字すべて同じときだけ使う。中身が同じ rebase でも、前の head への承認は引き継がない。push したら、今の head でもう一度答えてもらう
- 会話の道具（チャットなど）での答えは、`validate` から取りに行けないので、判定を変えない
- 書き方は `skills/monosashi/references/result.md` の「人の答えの写し方」にある

## 確かめられないこと（限界）

`validate` は、コメントを書いたアカウントが `human_approvers` にいて、`type` が `User` で、GitHub App を通していないことまでは確かめる。しかし、次のことは保証できない。

1. **その人のトークンを持つ道具の投稿は、その人の手の投稿と区別できない。** `gh` に限らず、その人の PAT（個人用のトークン）や OAuth のトークンで動く道具（Bot、スクリプト、エディタの拡張など）が書いたコメントは、REST API の記録で `user.type` が `User`、`performed_via_github_app` が `null` になり、Web やスマホのアプリから書いたコメントと同じ形になる。GraphQL の IssueComment にも、どこから書いたかを示す欄は無い（メールからの投稿を示す `createdViaEmail` だけ）。2026-12-09 に作者の repo のコメントで確かめた。`performed_via_github_app` が埋まっていたのは、GitHub App（Codex）のコメントだけだった
2. **review と行コメントは出どころにしない。** review（Approve や Request changes の本文）の REST API の記録には `performed_via_github_app` の欄が無く、GitHub App が書いた review を見分けられないため。出どころは PR の会話欄のコメントだけにする
3. **認める人の一覧は、default_branch の `.monosashi/config.json` だけから読む。** PR の中で一覧を書き換えても、default_branch にマージされるまで効かない。PR の base が default_branch でないときは承認しない。一覧を書き換えたブランチへ PR の base を向け直せるため。`--ruler` や利用者の設定から足せると、レビューする側の Bot が自分を足せるため
4. **往復の数は、前回の結果に頼る。** `triage` は、前回の結果（`--previous` のファイル、PR に残した印のコメント、`~/.config/monosashi/runs/` のファイル）の `round` と `head` に1を足して数える。Bot はこれらを書けるので、`round` を小さく書けば上限を逃れられる。中身の比べ（base は GitHub の PR の base の sha）は固めたが、数の出発点は守れていない
5. **base が動いた回は、「中身が同じ」に小さなずれを許す。** merge-base が前回と同じなら、head の木が同じときだけ往復に数えない。変わったなら、足した行・消した行が1バイトまで同じで、変えたまとまりごとの置き場所（merge-base の行番号を、base の変化に沿って写したもの）も同じときだけ、往復に数えない。ただし、新しい base にだけある行をまたぐずれは、base が変えた所がファイルの中で2,000行を超えるときは、置き場所を比べずに往復に数える。また、写せる一番近い上か下の行までの距離が同じなら許す。そのため、base が足したばかりの行の反対側へまとまりを動かした push は、動かしていないとみなす

区別できるようにするには、Bot に人と別の書き手を持たせる。たとえば Bot を GitHub App か別のアカウントで動かすと、Bot のコメントは `type: Bot`、App の名前つき、または別のアカウント名になり、`validate` が落とす。そうするまでは、`human_approvers` の人のトークンを Bot に使わせる限り、「人が書いた」ことは保証できない。

ほかの限界: 呼び出し元の索引（`index`）は名前で探す近似で、型を解かないので、取りこぼしと数えすぎがありうる。skill の本文は日本語である（冒頭の「言葉について」）。

## 版の決まり

[Semantic Versioning](https://semver.org/lang/ja/) に従う。公開の取り決めは次のとおり。

- `monosashi.py` のコマンド、オプション、終了コード
- JSON の形: `result.schema.json`、`config.schema.json`、`references/` に書いた `triage`・`index` の出力の欄
- 設定の項目と、人の答えの書き方

これらを壊す変更はメジャーを上げる。欄・オプションの追加と、もともと決まりに反していた結果だけを新しく落とす確かめはマイナーを上げる。直しはパッチを上げる。版は `SKILL.md`（`metadata.version`）、`monosashi.py`（`VERSION`）、`CHANGELOG.md` に書き、試験がそろっているかを確かめる。リリースは git の tag `vX.Y.Z` にする。

## 設計思想

12の原則と、その根拠は [`docs/concept.md`](docs/concept.md) にある。レビューの流れは [`docs/flow.md`](docs/flow.md)、ファイルの構成は [`docs/structure.md`](docs/structure.md) にある。

## 貢献と安全

- [CONTRIBUTING.md](CONTRIBUTING.md): 試験の流し方と、変更の送り方
- [SECURITY.md](SECURITY.md): 弱点の知らせ方
- [CHANGELOG.md](CHANGELOG.md): 版ごとの変更

## ライセンス

[MIT](LICENSE)

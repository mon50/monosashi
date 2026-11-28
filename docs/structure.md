# monosashi のファイル構成

2026-11-28 に本人が決めた構成。根拠は Skill 作成のベストプラクティスの調査（作者の調査メモ、2026-11-28）。

```text
monosashi/                      # repo の根 = plugin の根
├── .claude-plugin/             # marketplace.json と plugin.json。配るための入れ物
├── skills/monosashi/           # 配る物はここだけ
│   ├── SKILL.md                # 手順の全体、出力の約束、出さない物、環境ごとの代わり
│   ├── LICENSE                 # フォルダだけで配られることがあるため
│   ├── references/             # 用語集、物差し、見立て、振り分け、重さ。分かれ道で読む物
│   ├── prompts/                # 壊れないか、育てられるか、確かめ。subagent が読む素の文
│   ├── scripts/monosashi.py    # 設定、見立て、検証、描き分け、投稿（投稿は指定したときだけ）
│   └── assets/                 # 結果と設定の JSON Schema、既定の設定、REVIEW.md のひな形
├── evals/                      # 試験の題材。配らない
├── tests/                      # scripts の試験。配らない
├── docs/                       # 設計思想、流れ、構成、見本。配らない
└── README.md・LICENSE・CHANGELOG.md
```

## 決めたこと

| 項目 | 決めたこと | 理由 |
|---|---|---|
| Skill の数 | 配る Skill は `skills/monosashi/` の1つ | 段ごとに Skill を分けると Skill から Skill を呼ぶ仕組みが要るが、その仕組みは agent ごとに違い、標準の仕様にも無い |
| plugin | 配るための入れ物として包むだけ。`agents/` と `hooks/` は後から足す | Claude Code だけで動く物を最初から入れると、ほかの agent で動かない部分が増える |
| references の分け方 | 分かれ道で読む物（深さ、型、環境で変わる物）だけを分ける。毎回通る手順、出力の約束、出さない物の一覧は SKILL.md に置く | 毎回読む物を分けても、読んだ分は会話に残るので tokens は減らない |
| subagent への指示 | `prompts/*.md` に、frontmatter の無い素の文で置く | agent 定義の形式は agent ごとに違う。subagent が使えない環境では、1体が同じ文を順に読めば動く |
| スクリプト | Python 3.9 以上の標準ライブラリだけ | 追加の install が要らない。手元の Mac は 3.9.6 |
| 設定の形式 | 機械が読む値は JSON。人が書く決まりは `REVIEW.md` | Python も Node も標準で読め、JSON Schema で確かめられる |
| 設定の置き場所 | 利用者: `~/.config/monosashi/config.json`。repo: `.monosashi/config.json` と `REVIEW.md`（base ブランチから読む） | 多くの CLI と同じ置き場所。repo の設定を base から読むのは、PR が自分のレビューを甘くできないようにするため |
| 配らない物 | `evals/`・`tests/`・`docs/` は Skill のフォルダの外 | `npx skills add` などは Skill のフォルダを丸ごと入れる |
| 大きさの目安 | SKILL.md は行数でなくバイト数で見る | 日本語は1行が長い。yomiyasu の SKILL.md は177行で16,412字ある |

## まだ決めていないこと

- 型（物差しのひな形）の数と中身
- 作者の手元にある非公開の試験（実際の不具合12件）を `evals/` に取り込むか
- SKILL.md の大きさの上限（`REVIEW.md` から取り込める上限は30,000バイト）

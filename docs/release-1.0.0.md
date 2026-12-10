# monosashi 1.0.0 のリリース

このファイルには、リリースノートの下書き（英語と日本語の要約）と、管理者が tag を打って GitHub Release を作る手順を置く。

## リリースノートの下書き

`<!-- notes:start -->` から `<!-- notes:end -->` までを、そのまま Release の本文にする（手順の 9 で取り出す）。

<!-- notes:start -->
monosashi 1.0.0 is the first stable release of the code review Agent Skill. From this version on, the `monosashi.py` commands and options, the JSON shapes (`result.schema.json`, `config.schema.json`), the settings keys, and the human answer format follow [Semantic Versioning](https://semver.org/).

### Highlights

- **Fewer false rounds.** When the base moved, the change is compared without diff context, and each block's position is checked through the base change. A rebase that only fixes a conflict next to the PR's lines no longer uses up a round. When the base did not move, the round is not counted only if the head trees are identical. Changed lines, moved blocks, and binary changes still count, and the same head is decided before any GitHub or clone check.
- **Japanese file names and binary files.** Paths are no longer shown in git's quoted form, renamed paths are right, and images no longer stop `triage`, `index`, or `validate`.
- **Documents-only repos.** Markdown drafts are no longer collected as rule sources.
- **Commits in evidence.** Evidence may name an earlier version as `commit:<sha>`. `validate --repo` checks that it exists and is reachable from the reviewed head.
- **Stable save folder.** Results are no longer saved under names like `dev__name` when `origin` is a local path; old results are still found.
- **Open source basics.** English README (Japanese in `README.ja.md`), CONTRIBUTING, SECURITY, CHANGELOG, CI on every push and pull request, and `--version`.

### Upgrading from 0.13.0

- No settings change is needed.
- Human answers recorded with `source.kind: "orca"` are still read; new ones should use `"chat"`.
- The first round after upgrading may find results saved under the old folder name; this is expected.

See [CHANGELOG.md](https://github.com/mon50/monosashi/blob/v1.0.0/CHANGELOG.md) for the full list.

### 日本語の要約

コードレビューの Agent Skill、monosashi の最初の安定版。コマンドとオプション、JSON の形、設定の項目、人の答えの書き方を公開の取り決めとし、これからは SemVer に従う。

- 往復の数え方: base が動いた回は差分を文脈なしで比べ、まとまりの置き場所は base の変化に沿って写して比べる。PR の行の隣を base が変えただけの rebase（README の衝突の直しなど）は往復に数えない。base が動いていない回は、head の木が同じときだけ数えない（0.13.0 の文脈3行の比べより厳しい）。行の中身の違い、行の移動、バイナリの違いは数える。同じ head は GitHub や clone の確かめより先に決める
- 日本語のファイル名を git の引用形にしない。名前の変更のパスも直した。画像などのバイナリで止まらない
- 文書だけの repo で、下書きの Markdown を決まりとして集めない
- 根拠に `commit:<sha>` の形で前の版を示せる。`validate --repo` が、repo にあり head から辿れることを確かめる
- origin が手元のパスでも、`dev__name` のような保存先を作らない。前の名前の結果も探す
- 英語の README（日本語は `README.ja.md`）、CONTRIBUTING、SECURITY、CHANGELOG、push と PR で回る CI、`--version` を足した
<!-- notes:end -->

## tag を打って Release を作る手順

1.0.0 の PR がマージされた後に、手元の clone で行う。所要時間は約15分（CI を待つ約5分を含む）。

1. main を最新にする。

   ```bash
   git checkout main && git pull --ff-only
   ```

2. 試験がすべて通るか確かめる（約15秒）。

   ```bash
   python3 -m unittest discover -s tests
   ```

3. 版がそろっているか確かめる。`monosashi 1.0.0` と出ればよい。

   ```bash
   python3 skills/monosashi/scripts/monosashi.py --version
   ```

4. `CHANGELOG.md` の `## [1.0.0] - TBD` の `TBD` を、今日の日付に書き換える。

   ```bash
   sed -i.bak "s/^## \[1.0.0\] - TBD$/## [1.0.0] - $(date +%Y-%m-%d)/" CHANGELOG.md && rm CHANGELOG.md.bak
   ```

5. 日付の直しを commit して main に push する（main を守る設定で直接 push できないなら、PR にしてマージし、手順の1からやり直す）。

   ```bash
   git commit -am "docs: 1.0.0 の日付を書く" && git push origin main
   ```

6. その commit の CI が終わるまで待つ。push の直後は run がまだ無いので、10秒ごとに最大30回（約5分）探してから見守る。最後に `green` と出れば次へ進む。`red` と出たら tag を打たずに直す。`no run` と出たら、その commit の CI が動いていない（CI を飛ばした commit など）ので、tag を打たずに Actions の画面を確かめる。

   ```bash
   sha=$(git rev-parse HEAD); id=""; for i in $(seq 1 30); do sleep 10; id=$(gh run list --branch main --commit "$sha" --limit 1 --json databaseId --jq '.[0].databaseId // empty'); [ -n "$id" ] && break; done; if [ -z "$id" ]; then echo "no run"; else gh run watch --exit-status "$id" && echo green || echo red; fi
   ```

7. 弱点の非公開の知らせを受け付ける（`SECURITY.md` が案内する窓口。今は切ってある）。Release を出す前に開いておく。

   ```bash
   gh api -X PUT repos/mon50/monosashi/private-vulnerability-reporting
   ```

8. 窓口が開いたか確かめる。`{"enabled":true}` と出ればよい。

   ```bash
   gh api repos/mon50/monosashi/private-vulnerability-reporting
   ```

9. CI が緑の commit に、注釈つきの tag を打つ。

   ```bash
   git tag -a v1.0.0 -m "monosashi 1.0.0"
   ```

10. tag を push する。

    ```bash
    git push origin v1.0.0
    ```

11. リリースノートを取り出す。

    ```bash
    awk '/<!-- notes:start -->/{f=1;next}/<!-- notes:end -->/{f=0}f' docs/release-1.0.0.md > /tmp/monosashi-1.0.0-notes.md
    ```

12. GitHub Release を作る。

    ```bash
    gh release create v1.0.0 --title "monosashi 1.0.0" --notes-file /tmp/monosashi-1.0.0-notes.md --verify-tag
    ```

13. Release の画面を開いて、本文と tag を確かめる。

    ```bash
    gh release view v1.0.0 --web
    ```

## 戻し方

tag や Release を誤って作ったときだけ行う。

```bash
gh release delete v1.0.0 --yes
git push origin :refs/tags/v1.0.0 && git tag -d v1.0.0
```

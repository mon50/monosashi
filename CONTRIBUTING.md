# Contributing to monosashi

Thank you for helping. Issues and pull requests are welcome in English or Japanese.

[日本語は下にあります](#日本語)

## Ground rules

- monosashi never edits the reviewed repo, pushes, merges, or approves. Changes that break this rule are not accepted.
- The script uses only the Python 3.9+ standard library. Do not add dependencies.
- The checks that keep a review honest (human answers, the round count, settings read from the base branch) must not get weaker. If a change trades safety for convenience, say so in the PR and explain why it is still safe.
- `SKILL.md` must stay under about 4,500 characters (a test checks it). Put details in `references/`.

## Development

```bash
git clone https://github.com/mon50/monosashi.git
cd monosashi
python3 -m unittest discover -s tests        # all tests; about 15 seconds
python3 -m unittest tests.test_monosashi.RebaseRound   # one group
```

- The tests create temporary git repos and need `git` 2.28 or later. They do not use the network: calls to GitHub are replaced with fake functions.
- CI runs the tests on every push and pull request (Python 3.13 on Ubuntu; Python 3.9 and 3.13 on macOS). See `.github/workflows/test.yml`.
- Add a test for every fix or new check. For a security-related change, add a test that shows the attack is rejected.
- `evals/` holds review cases for the skill as a whole (`evals/README.md`). They need an agent to run and are not part of CI.

## Layout

| Path | What |
|---|---|
| `skills/monosashi/SKILL.md` | Entry point the agent reads |
| `skills/monosashi/references/`, `prompts/` | Rules and prompts read at each step |
| `skills/monosashi/scripts/monosashi.py` | Fixed steps: settings, triage, index, validate, render, post, save, learn |
| `skills/monosashi/assets/` | JSON Schemas, default settings, presets, policies |
| `tests/` | Tests for the script |
| `docs/` | Design notes (Japanese) |

## Pull requests

1. Branch from `main`.
2. Keep one topic per PR. Describe why, what changed, and how you tested it.
3. Run the tests and make sure CI is green.
4. Add a line under `## [Unreleased]` in `CHANGELOG.md`.

Commit messages follow `type: summary` (`feat`, `fix`, `docs`, `test`, `ci`, `chore`).

## Versioning and releases

monosashi follows [Semantic Versioning](https://semver.org/). The public interface is listed in the README ("Versioning"). In short:

- **Major**: removing or renaming a command, option, setting key, or JSON field; changing the human answer format
- **Minor**: new commands, options, fields, or checks
- **Patch**: bug fixes and documentation

When releasing, the maintainer updates `metadata.version` in `SKILL.md`, `VERSION` in `monosashi.py`, and `CHANGELOG.md` together (a test keeps them equal), then tags `vX.Y.Z` on `main`. Contributors do not need to bump the version.

## Translating the skill

The skill text is Japanese. An English translation of `SKILL.md`, `references/`, and `prompts/` is welcome. Please open an issue first so we can agree on the layout (for example, a separate skill folder) before you start; output headings come from `monosashi.py` and would need a language option as well.

## 日本語

- 試験: `python3 -m unittest discover -s tests`（外へ通信しない。git 2.28 以上が要る）
- 直しと新しい確かめには、試験を足す。安全に関わる変更は、攻撃が落ちることを示す試験を足す
- レビューを正直に保つ確かめ（人の答え、往復の数、base から読む設定）を弱めない。便利さと引き換えにするなら、PR にそう書き、なぜ安全かを書く
- PR は1つの話題ごとに。なぜ・何を変えたか・どう確かめたかを書き、`CHANGELOG.md` の `## [Unreleased]` に1行足す
- 版の決まりは README の「版の決まり」を参照。版を上げるのは管理者で、`SKILL.md`・`monosashi.py`・`CHANGELOG.md` をそろえて上げ、`main` に `vX.Y.Z` の tag を打つ

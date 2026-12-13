# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Versions before 1.0.0 were not tagged; their dates are the dates of the commits that set the version.

## [Unreleased]

### Added

- `triage` reports `deploy`: whether merging into the base ships to production right away (`production`), to a pre-production environment (`staging`), or not until a later step such as a release branch, a tag, or a manual run (`none`), or `unknown`. It reads, in order, the `deploy` setting, GitHub Actions workflows that run a deploy command (by their push branches, tags, release, or manual trigger), the base branch name, platform files such as `vercel.json`, and release tools. Deploy-related lines in `README.md` and `docs/` are listed as `doc_hints` for the agent to read.
- New setting `deploy` (`merge_reaches`, `later`, `note`) for teams to state how merges reach production. It wins over what the script reads.
- When merging ships to production and the change touches code, config, CI, or migrations, `triage` raises the course to at least standard. In that case a passing result needs a key fact at level 3 or higher, and the human and GitHub output say so when the key fact was not run (level 4).
- Results take a `deploy` field (`merge_reaches`, `how`, `later`, `loc`, `override_reason`). `validate` requires it when the triage passed to it has `deploy`, and asks for `override_reason` when it disagrees with what the script read from the settings or CI. Results validated without such a triage are checked as before.
- The human output shows one line on how the merge reaches production, and the GitHub summary shows it in the "本番" line.

### Changed

- `index` compares with the base branch when merging ships to production (read from settings, CI, or the branch name), and with a production branch such as `origin/release` when one exists and merges do not ship. The `released_ref` setting still wins, and tags are used otherwise.

### Fixed

- `validate` rejects `rules_read[].applied` and `note` written as lists. Before, they passed and `render` stopped with an error.

## [1.0.0] - 2026-12-11

First stable release. The commands, options, JSON shapes, settings keys, and the human answer format are now the public interface (see "Versioning" in the README).

### Added

- English `README.md` (the Japanese one moved to `README.ja.md`), `CONTRIBUTING.md`, `SECURITY.md`, and this changelog.
- GitHub Actions CI that runs the tests on every push and pull request (Python 3.13 on Ubuntu; Python 3.9 and 3.13 on macOS).
- `monosashi.py --version`. A test keeps the version in `SKILL.md`, `monosashi.py`, and `CHANGELOG.md` equal.
- Evidence (`claim`, `run`) may name a commit as `commit:<40-character sha>`, at most two per evidence item, to compare with an earlier version. `validate --repo` checks that the commit exists and is reachable from the reviewed head or is the previous head. Human output shows it as a 7-character `abc1234`. Bare hashes are still rejected everywhere.
- Note: the skill text and the headings of the review output stay in Japanese in 1.0.0. English output is planned for a later version.
- A human answer from a chat tool can be recorded as `source.kind: "chat"` (with an optional `tool`). It still never changes the verdict.

### Changed

- Round counting when the base moved. If the merge-base is the same as last time, the round is not counted only when the head trees are identical (stricter than 0.13.0, which compared a 3-line-context patch-id and missed blocks moved between places with the same surrounding lines). If the base changed more than 2,000 lines of a file, positions are not compared and the round counts. If the base moved, the change is compared without context, and the position of each changed block is checked by mapping its merge-base line numbers through the base change. A rebase where the base only added or rewrote lines next to the PR's lines (for example, a fixed conflict in a README list) no longer counts as a new round. Added or removed lines that differ by a single byte, a block moved past any line the base did not change, a block shifted inside lines the base rewrote, and binary changes still count.
- When the previous head and the current head are the same commit, `triage` decides "not a new round" before asking GitHub for `base.sha` and before the shallow-clone and history-override checks. Safety is unchanged: the same commit id always means the same content.
- In a repo with no code files (a documents-only repo), `triage` no longer collects every Markdown draft as a rule source. It reads files with rule names (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, ...) and the `README.md` files in the folders above the changed files.
- `source.kind: "orca"` in human answers is renamed to `"chat"`. `"orca"` is still accepted with the same meaning.

### Fixed

- Non-ASCII file names (such as Japanese) no longer appear in git's quoted form (`"\343\201..."`) in `triage`, `index`, coverage checks, and line checks. All git calls run with `core.quotePath=false`, and `--numstat` output is read with `-z`.
- Renamed files inside a folder (`src/{old => new}/f.py`) get the right path.
- Binary files (images and so on) no longer stop `triage`, `index`, or `validate` with `UnicodeDecodeError`. Round comparison keeps working on raw bytes so that different contents never look equal.
- Saved results no longer go to a folder like `dev__name` when `origin` is a local path. The folder is now `<name>-<first commit>`; results saved under the old name are still found for the next round.

## [0.13.0] - 2026-12-09

### Added

- A rebase with the same content does not count as a new round. The base comes only from GitHub's PR `base.sha`; shallow clones, `refs/replace/`, and `info/grafts` make it count.
- Human answers (`human_answers`): a person in `human_approvers` answers a waiting question with a PR comment whose first line is `承認 H1 <40-character head sha>`. `validate --pr` fetches and checks the comment, the author, the approver list on the default branch, and the current head on GitHub.
- README section on what cannot be verified.

## [0.12.0] - 2026-12-08

### Changed

- The GitHub summary is short; details go to line comments. A "safe to merge" result states the production impact and why it is fine.
- Claude Code and Codex settings (`allowed-tools`, `agents/openai.yaml`).

## [0.11.0] - 2026-12-08

### Added

- A third question, "Does it fit the whole?" (state owners, decision points, boundaries).
- A single evidence shape (`claim`, `loc`, `level`, `run`) with levels of certainty, and a key fact for "safe to merge".

## [0.10.0] - 2026-12-06

### Added

- Rule sources are found regardless of repo layout (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules`, ADRs, rule lines in docs), plus exemplar files for unwritten rules.
- A review with no findings must show evidence (suspicions checked and a key fact).

## [0.9.0] - 2026-12-02

### Added

- A policy catalog and adoption proposals (at most one per review, not repeated after a refusal).

## [0.8.0] - 2026-12-02

### Added

- Presets: `standard`, `gate`, `audit`, `quick`.

## [0.7.0] - 2026-12-02

### Added

- Results are saved locally and as a marker on the PR. From the second round on, the review reads the change since last time but still checks purpose and coverage across the whole PR.

## [0.6.0] - 2026-12-01

### Added

- `guarantee_signals`: catches type widening, escape hatches, and validation bypasses.

## [0.5.0] - 2026-12-01

### Changed

- `SKILL.md` shortened to about 3,200 characters; subagent prompts aligned.

## [0.4.0] - 2026-11-30

### Added

- `index` (callers, tests, same-name definitions), whether the changed code is in production, and learning from human reactions.

## [0.3.0] - 2026-11-30

### Changed

- Human output grouped by what the reader should do, with a coverage table.

## [0.2.1] - 2026-11-29

### Fixed

- Narrower conditions for "fix before merge" and for questions that wait for a human.

## [0.2.0] - 2026-11-29

### Added

- Courses chosen from a suggestion with stated reasons, writing for the reader, and length limits.

## [0.1.0] - 2026-11-28

### Added

- First version: `SKILL.md`, three subagent prompts, references, assets, `scripts/monosashi.py`, and tests.

[Unreleased]: https://github.com/mon50/monosashi/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/mon50/monosashi/releases/tag/v1.0.0

# monosashi

[![test](https://github.com/mon50/monosashi/actions/workflows/test.yml/badge.svg)](https://github.com/mon50/monosashi/actions/workflows/test.yml)

An Agent Skill for code review. monosashi ("ruler" in Japanese) measures a change against the standards of the person or team using it. For each problem the change could cause, it says **who should stop it: a machine, an AI, or a human**.

[日本語の README はこちら](README.ja.md)

> **Language note:** the skill's instructions (`SKILL.md`, `prompts/`, `references/`) and the headings of its output are written in Japanese. When you ask in English, the agent writes the free-text fields in English, but the headings stay in Japanese. In 1.0.0 the output is Japanese; English output is planned for a later version. Translating the skill is welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

## What it does

- Reviews a change (a PR, a branch, a commit range, or the working tree) with three questions: **Does it break?** (matches the spec, behavior, security), **Can it grow?** (consistent design, maintainability), and **Does it fit the whole?** (who owns each piece of state, where each decision lives, patch-on versus rebuild).
- Returns only checked findings. Each one comes with a `file:line` and a level of evidence: *pointed at the line*, *traced the path*, *ran it*, or *reproduced it in the running app*. When the change is safe to merge, it names the one fact that makes it safe.
- Turns problems a machine can catch into rule proposals (lint, types, tests, hooks) instead of comments.
- Hands decisions an AI cannot make to a human, with the reason it could not decide.
- Does not look at everything every time. It picks a course from the size and content of the change: skip, light, standard, or full.
- Writes for the reader: the author, another reviewer, or someone without context.
- Lets the user, the repo, and each call change what to look at, what blocks a merge, how much to output, and the output form (read in place, an AI fix loop, or a GitHub review).

monosashi never edits files, pushes, merges, or approves. People decide, and so do the systems people set up.

## Requirements

- Python 3.9 or later (standard library only)
- Git
- [`gh`](https://cli.github.com/) (GitHub CLI), only for posting to GitHub and for checking human answers
- An agent that supports Agent Skills, such as Claude Code or Codex

## Install

Clone the repo anywhere, then link `skills/monosashi` into the skill folder of your tool. The examples use `~/monosashi`; any path works.

```bash
git clone https://github.com/mon50/monosashi.git ~/monosashi

# Claude Code (just for you)
mkdir -p ~/.claude/skills && ln -s ~/monosashi/skills/monosashi ~/.claude/skills/monosashi

# Codex (just for you)
mkdir -p ~/.agents/skills && ln -s ~/monosashi/skills/monosashi ~/.agents/skills/monosashi
```

- For a team, put the skill in the repo: `.claude/skills/monosashi` (Claude Code) or `.agents/skills/monosashi` (Codex).
- To update: `git -C ~/monosashi pull`. To pin a release: `git -C ~/monosashi checkout v1.0.0`.

### Differences between tools

| | Claude Code | Codex |
|---|---|---|
| Settings it reads | `allowed-tools` in `SKILL.md` (runs the script and read-only git without asking) | `agents/openai.yaml` (display name and default prompt) |
| Full course | Starts three subagents and reviews in parallel | Same. Codex starts subagents only when asked, so `SKILL.md` asks explicitly. If it cannot, it reviews in one context in order and says so in the result |

## Usage

- Claude Code: `/monosashi`. Codex: `$monosashi`. Asking "review this PR" or "can I merge this?" also works.
- Ask for a lighter or heavier review in plain words ("a quick look", "before the release"). The agent maps them to a preset (`quick`, `audit`, ...).

The fixed steps are done by `skills/monosashi/scripts/monosashi.py`. The agent calls it; you can run it yourself too:

```bash
S=~/monosashi/skills/monosashi/scripts/monosashi.py
python3 $S ruler   --repo . --base main > ruler.json          # merge the settings
python3 $S triage  --repo . --base main --ruler ruler.json    # size, kinds, course, round
python3 $S index   --repo . --base main                       # callers, tests, same-name definitions
python3 $S validate result.json --ruler ruler.json --triage triage.json --repo . --pr owner/name#12
python3 $S save    result.json --repo .                       # keep it for the next round
python3 $S render  result.json --form human                   # or agent / github
python3 $S post    result.json --repo owner/name --pr 12      # prints; add --yes to post
python3 $S --version
```

`validate` checks the shape of the result and that every `file:line` exists, then computes the verdict (`pass`, `needs_human`, or `block`) and writes it into the result. The agent never sets the verdict itself.

## Configuration

Settings are merged in this order, and later layers win:

1. User: `~/.config/monosashi/config.json`
2. Repo: `.monosashi/config.json` on the **base branch** (not the working tree, so a PR cannot loosen its own review)
3. Call: what you asked for, passed as `--call` JSON

A call cannot remove what the repo blocks on (`block_on`) or the paths the repo sends to a human (`human_paths`). Ignored attempts are recorded in the result under `ruler.ignored`.

Example `.monosashi/config.json`:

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

| Key | Default | Meaning |
|---|---|---|
| `block_on` | `["must_fix"]` | Severities that block a merge. `[]` makes the review advisory only |
| `nit_max` | `5` | Maximum small suggestions per review |
| `skip_paths` | `[]` | Paths not reviewed (glob) |
| `human_paths` | `[]` | Paths that always go to a human, even with no findings (money, auth, CI) |
| `human_approvers` | `[]` | GitHub accounts whose answers can settle a waiting question. Read **only** from the repo's default branch on GitHub (see below) |
| `forms` | `["human"]` | Output forms: `human`, `agent`, `github` |
| `depth` | see `references/ruler.md` | Lower and upper course limits and size thresholds |
| `round_max` | `3` | Maximum review rounds before it asks a human to rethink the approach |
| `reader` | `"auto"` | `author`, `reviewer`, `outsider`, or `auto` |
| `preset` | none | `standard`, `gate`, `audit`, `quick` (`assets/presets.json`) |

All keys are in [`skills/monosashi/references/ruler.md`](skills/monosashi/references/ruler.md) and [`assets/config.schema.json`](skills/monosashi/assets/config.schema.json). A `REVIEW.md` on the base branch is also read as review rules.

Local data (saved results, learnings, proposal history) lives in `~/.config/monosashi/`. Set `MONOSASHI_HOME` to use another folder.

## Answering a waiting question

Some questions wait for a human (a CI workflow change, the round limit, and so on). A person in `human_approvers` answers with a comment in the PR conversation. The first line has a fixed form:

```
承認 H1 c5809754ea39f1d2b7e6a0c4d8b3f5e9a1c2d7e6
The workflow change is fine.
```

- First line: `承認` (approve) or `却下` (reject), the question id (`H1`), and the PR head SHA at the time of the answer (all 40 characters; copy it with `git rev-parse HEAD` or from the PR's Commits page). The keywords are Japanese because the parser matches them exactly. Free text may follow from line 2, but not another approve/reject line (a comment with one is rejected).
- One comment answers one question. Two questions need two comments.
- If the head changes, answer again with the new SHA, even after a rebase with the same content (whether the content is the same can only be computed in a local clone, and a clone can be rewritten).

The reviewer copies the whole comment into `human_answers` and runs `validate --pr owner/name#12 --repo <repo>` again. `validate` reads the question id, the decision, and the SHA from the first line only. The verdict changes only when every waiting question has a verified approval.

- The reviewer copies the whole body of the human's comment as is and never writes an answer itself. Copying only part of it is rejected.
- `human_approvers` comes only from `.monosashi/config.json` on the repo's default branch, fetched from GitHub. `--ruler`, the user config, the call, and the local clone cannot add approvers. If the PR's base is not the default branch, no approval counts.
- The current head comes from the GitHub PR. The head and `round_basis` written in the result JSON or the `--triage` file are not used. An approval counts only if its SHA equals the current head in all 40 characters. An approval of an earlier head never carries over, even after a rebase with the same content: after a push, ask for a new answer.
- Answers given in a chat tool cannot be fetched by `validate`, so they never change the verdict.

Details: "人の答えの写し方" in [`references/result.md`](skills/monosashi/references/result.md).

## Limits

`validate` checks that the comment author is in `human_approvers`, has `type: User`, and did not post through a GitHub App. It cannot guarantee the following:

1. **A tool holding a person's token looks the same as that person.** A comment written by any tool using that person's PAT or OAuth token (a bot, a script, an editor extension, `gh`) has `user.type: User` and `performed_via_github_app: null` in the REST API, the same as a comment typed on the web or the mobile app. GraphQL `IssueComment` has no field for where a comment came from either (only `createdViaEmail`). Verified on 2026-12-09 against the author's own repositories: only the comments from a GitHub App (Codex) had `performed_via_github_app` set.
2. **Reviews and line comments are not accepted as a source.** The REST API record of a review has no `performed_via_github_app` field, so a review written by a GitHub App cannot be told apart. Only PR conversation comments count.
3. **The approver list is read only from the default branch.** Changing it in a PR has no effect until merged. A PR whose base is not the default branch gets no approvals, because the base could be pointed at a branch with an edited list. Allowing `--ruler` or the user config to add approvers would let a reviewing bot add itself.
4. **The round count trusts the previous result.** `triage` adds 1 to the `round` and `head` of the previous result (`--previous`, the marker comment on the PR, or `~/.config/monosashi/runs/`). A bot can write these, so writing a smaller `round` escapes the limit. The content comparison is hardened (the base comes from GitHub's `base.sha`), but the starting count is not.
5. **After the base moves, "same content" allows small shifts.** If the merge-base did not change, the head trees must be identical. If it changed, the added and removed lines must be byte-identical, and each block must sit at the same place, measured in merge-base line numbers mapped through the base change. A block may still shift across lines that only the new base has, as long as it keeps its distance to the nearest unchanged line above or below. If the part of a file the base changed is larger than 2,000 lines, the positions are not compared and the push counts as a new round. So a push that moves a block from one side of lines the base just added to the other side is treated as unmoved.

To tell a bot apart from a person, give the bot its own identity. Run it as a GitHub App or a separate account; its comments then show `type: Bot`, an app name, or another login, and `validate` rejects them. Until then, as long as a bot uses the token of someone in `human_approvers`, "a human wrote this" cannot be guaranteed.

Other limits: the caller index (`index`) matches names, not types, so it can miss or over-count callers. The skill text is Japanese (see the note at the top).

## Versioning

monosashi follows [Semantic Versioning](https://semver.org/). The public interface is:

- the `monosashi.py` commands, their options, and their exit codes
- the JSON shapes: `result.schema.json`, `config.schema.json`, and the `triage` / `index` output fields documented in `references/`
- the settings keys and the human answer format

A breaking change to any of these bumps the major version. New fields, options, or checks that only reject results that were already against the rules bump the minor version. Fixes bump the patch version. The version is written in `SKILL.md` (`metadata.version`), `monosashi.py` (`VERSION`), and `CHANGELOG.md`; a test keeps them equal. Releases are git tags `vX.Y.Z`.

## Design

The 12 principles and their reasons are in [`docs/concept.md`](docs/concept.md). The review flow is in [`docs/flow.md`](docs/flow.md), and the file layout in [`docs/structure.md`](docs/structure.md). These documents are in Japanese.

## Contributing and security

- [CONTRIBUTING.md](CONTRIBUTING.md): how to run the tests and send changes
- [SECURITY.md](SECURITY.md): how to report a vulnerability
- [CHANGELOG.md](CHANGELOG.md): what changed in each version

## License

[MIT](LICENSE)

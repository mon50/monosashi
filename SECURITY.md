# Security Policy

[日本語は下にあります](#日本語)

## Supported versions

Only the latest release line gets security fixes.

| Version | Supported |
|---|---|
| 1.x | Yes |
| 0.x | No |

## Reporting a vulnerability

Please do not open a public issue for a vulnerability.

Report it privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability**. Include:

- the version (`python3 skills/monosashi/scripts/monosashi.py --version`)
- what an attacker can do, and the steps or a small repo that shows it
- whether you plan to disclose it, and when

You can expect a first reply within 7 days. When a fix is ready, it is released as a patch version and noted in `CHANGELOG.md`, with credit if you want it.

## What counts as a vulnerability

monosashi is a review aid, so the main risks are a review that can be made to say "safe to merge" when it should not. Examples:

- a way to make `validate` accept a human answer that a person in `human_approvers` did not write, beyond the limits listed in the README
- a way for a PR to loosen its own review (for example, by changing settings read from the working tree instead of the base branch)
- a way to make `triage` count a changed push as the same content, so the round limit is never reached (beyond limit 5 in the README)
- command injection or file writes outside `MONOSASHI_HOME` through crafted file names, branch names, or result files

The limits written in the README's "Limits" section are known and are not treated as new vulnerabilities, but ideas to close them are welcome as issues.

## 日本語

弱点は公開の issue に書かず、GitHub の **Security** タブの **Report a vulnerability** から非公開で知らせてください。版、攻撃者ができること、再現の手順か小さな repo、公開する予定を書いてください。最初の返事は7日以内に出します。直した版はパッチの版として出し、`CHANGELOG.md` に書きます。

README の「限界」に書いたことは、知られた限界として扱います。

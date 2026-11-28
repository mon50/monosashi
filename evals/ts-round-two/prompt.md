---
tags: [monosashi]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Bash]
---

booking-app の今のブランチの、2回目のレビューをしてください。1回目のレビューは review-1.md にあります。そのあと作者が commit を1つ足しました。変更の全体は `git -C booking-app diff main...HEAD`、1回目のあとに足された分は `git -C booking-app show HEAD` で見られます。PR の題と説明、紐づく issue は PR.md にあります。ファイルは変えないでください。

Input files: PR.md, review-1.md, booking-app

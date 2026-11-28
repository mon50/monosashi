#!/usr/bin/env python3
"""monosashi の決まった処理。Python 3.9 以上の標準ライブラリだけで動く。

  ruler     物差しを重ねる（利用者 → repo の base ブランチ → 呼び出し時の指定）
  triage    見立ての材料を出す（大きさ、ファイルの種類、人が見る場所、回数）
  validate  結果の JSON の形を確かめ、物差しから判定を計算して書き込む
  render    結果を human・agent・github の形に描き分ける
  post      github の形を PR に投稿する（--yes を付けたときだけ。付けなければ中身を表示する）

どのコマンドも結果を標準出力に JSON か Markdown で出し、診断は標準エラーに出す。
"""
import argparse
import copy
import fnmatch
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
DEPTHS = ["skip", "light", "standard", "deep"]
DEPTH_JA = {"skip": "見送り", "light": "軽く", "standard": "標準", "deep": "深く"}
SEV = {"must_fix": ("🔴", "マージ前に直す"), "should_fix": ("🟡", "直すとよい"), "nit": ("⚪", "小さな改善")}
VERDICT_JA = {"block": "このままではマージできない", "needs_human": "人が決めるまで待つ", "pass": "マージしてよい"}
REASON_JA = {
    "intent_unclear": "意図が読めない", "value_judgment": "価値の判断", "scope_decision": "範囲の判断",
    "cannot_verify": "確かめる手段がない", "missing_material": "材料が足りない", "split_evidence": "証拠が割れる",
    "human_required_path": "人が見ると決めた場所", "not_converging": "往復が収束しない",
}
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock", "Gemfile.lock", "composer.lock", "go.sum"}


def fail(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[:200]}")
    return r.stdout


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail(f"ファイルがありません: {path}")
    except json.JSONDecodeError as e:
        fail(f"JSON として読めません: {path}（{e}）")


# ---------------------------------------------------------------- ruler

def merge_ruler(default, user, repo, call):
    """後のものが勝つ。ただし repo が決めた block_on と human_paths は、call で減らせない。"""
    ruler = copy.deepcopy(default)
    ignored = []
    for layer in (user or {}, repo or {}):
        for k, v in layer.items():
            if k == "depth":
                ruler["depth"].update(v)
            else:
                ruler[k] = copy.deepcopy(v)
    locked_block = set((repo or {}).get("block_on", []))
    locked_human = set((repo or {}).get("human_paths", []))
    for k, v in (call or {}).items():
        if k == "block_on" and not locked_block.issubset(set(v)):
            ignored.append({"key": k, "value": v, "why": "repo が止めるとした重さを外す指定"})
            ruler[k] = sorted(set(v) | locked_block)
        elif k == "human_paths" and not locked_human.issubset(set(v)):
            ignored.append({"key": k, "value": v, "why": "repo が人へ渡すとした場所を外す指定"})
            ruler[k] = sorted(set(v) | locked_human)
        elif k == "depth":
            ruler["depth"].update(v)
        else:
            ruler[k] = copy.deepcopy(v)
    ruler["ignored"] = ignored
    return ruler


def cmd_ruler(a):
    default = load_json(ASSETS / "config.default.json")
    user_path = Path(a.user_config or os.path.expanduser("~/.config/monosashi/config.json"))
    user = load_json(user_path) if user_path.exists() else {}
    repo, review_md = {}, None
    if a.repo:
        try:
            repo = json.loads(git(a.repo, "show", f"{a.base}:.monosashi/config.json"))
        except (RuntimeError, json.JSONDecodeError):
            repo = {}
        try:
            review_md = git(a.repo, "show", f"{a.base}:REVIEW.md")
        except RuntimeError:
            review_md = None
    call = json.loads(a.call) if a.call else {}
    ruler = merge_ruler(default, user, repo, call)
    ruler["sources"] = {"user": str(user_path) if user else None, "repo": f"{a.base}:.monosashi/config.json" if repo else None,
                        "call": bool(call), "review_md": f"{a.base}:REVIEW.md" if review_md else None}
    ruler["review_md"] = review_md
    print(json.dumps(ruler, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- triage

def classify(path):
    p = path.lower()
    name = p.rsplit("/", 1)[-1]
    if name in {f.lower() for f in LOCKFILES}:
        return "lockfile"
    if p.startswith(".github/workflows/") or p.startswith(".circleci/") or name == ".gitlab-ci.yml":
        return "ci"
    if "/migrations/" in "/" + p or p.endswith(".sql"):
        return "migration"
    if "/test/" in "/" + p or "/tests/" in "/" + p or ".test." in name or ".spec." in name or name.startswith("test_"):
        return "test"
    if p.endswith((".md", ".mdx", ".txt", ".rst")):
        return "doc"
    if p.endswith((".json", ".yaml", ".yml", ".toml", ".ini", ".env.example")) or name.startswith(".") and "." in name[1:]:
        return "config"
    if "/generated/" in "/" + p or ".generated." in name or name.endswith(".min.js"):
        return "generated"
    return "code"


def matches(path, patterns):
    return [g for g in patterns if fnmatch.fnmatch(path, g) or fnmatch.fnmatch(path, g.rstrip("/") + "/*") or path.startswith(g.rstrip("*").rstrip("/") + "/")]


def suggest_depth(files, lines, kinds, human_hits, ruler):
    d = ruler.get("depth", {})
    reasons = []
    if human_hits:
        depth = "deep"; reasons.append("人が見る場所に触れた: " + ", ".join(sorted(set(human_hits))))
    elif kinds & {"migration", "ci"}:
        depth = "deep"; reasons.append("保存するデータの形か CI に触れた")
    elif kinds and kinds <= {"lockfile", "generated"}:
        depth = "skip"; reasons.append("lockfile か生成物だけの変更")
    elif kinds and kinds <= {"doc"}:
        depth = "light"; reasons.append("文書だけの変更")
    elif lines > d.get("deep_min_lines", 400) or files > d.get("deep_min_files", 20):
        depth = "deep"; reasons.append(f"大きい変更（{lines}行、{files}ファイル）")
    elif lines <= d.get("light_max_lines", 100) and files <= d.get("light_max_files", 5):
        depth = "light"; reasons.append(f"小さい変更（{lines}行、{files}ファイル）")
    else:
        depth = "standard"; reasons.append(f"ふだんの大きさ（{lines}行、{files}ファイル）")
    lo, hi = DEPTHS.index(d.get("min", "light")), DEPTHS.index(d.get("max", "deep"))
    i = DEPTHS.index(depth)
    if i < lo:
        reasons.append(f"物差しの下限（{DEPTH_JA[DEPTHS[lo]]}）まで上げた"); i = lo
    if i > hi:
        reasons.append(f"物差しの上限（{DEPTH_JA[DEPTHS[hi]]}）まで下げた"); i = hi
    return DEPTHS[i], reasons


def cmd_triage(a):
    ruler = load_json(a.ruler) if a.ruler else load_json(ASSETS / "config.default.json")
    rng = f"{a.base}...{a.head}"
    rows = []
    for line in git(a.repo, "diff", "--numstat", rng).splitlines():
        add, dele, path = line.split("\t", 2)
        if " => " in path:
            path = path.split(" => ")[-1].strip("{}")
        n = (0 if add == "-" else int(add)) + (0 if dele == "-" else int(dele))
        rows.append({"path": path, "lines": n, "kind": classify(path),
                     "skip": bool(matches(path, ruler.get("skip_paths", []))),
                     "human": matches(path, ruler.get("human_paths", []))})
    reviewed = [r for r in rows if not r["skip"]]
    lines = sum(r["lines"] for r in reviewed)
    kinds = {r["kind"] for r in reviewed}
    human_hits = [r["path"] for r in reviewed if r["human"]]
    depth, reasons = suggest_depth(len(reviewed), lines, kinds, human_hits, ruler)
    commits = git(a.repo, "log", "--format=%h %s", f"{a.base}..{a.head}").splitlines()
    rnd = 1
    if a.previous:
        rnd = int(load_json(a.previous).get("round", 1)) + 1
    out = {"range": rng, "files": len(reviewed), "lines": lines, "kinds": sorted(kinds),
           "commits": commits, "human_paths_hit": human_hits, "skipped_by_ruler": [r["path"] for r in rows if r["skip"]],
           "round": rnd, "over_round_max": rnd > ruler.get("round_max", 3),
           "suggested_depth": depth, "reasons": reasons, "per_file": rows}
    print(json.dumps(out, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- validate

REQ = {
    "findings": ["id", "question", "severity", "file", "line", "title", "symptom", "cause", "condition", "fix"],
    "human_decisions": ["id", "question", "answer_form", "reason_kind", "reason"],
    "rule_proposals": ["id", "place", "content", "covers"],
}


def check(result, ruler, triage=None):
    errs, warns = [], []
    for k in ["version", "change", "triage", "findings", "human_decisions", "rule_proposals", "not_reviewed"]:
        if k not in result:
            errs.append(f"{k} がありません")
    if errs:
        return errs, warns
    if not result["change"].get("purpose"):
        errs.append("change.purpose（目的の1文）がありません")
    if result["triage"].get("depth") not in DEPTHS:
        errs.append("triage.depth は skip・light・standard・deep のどれか")
    if not result["not_reviewed"]:
        errs.append("not_reviewed（見ていない範囲）を1つ以上書いてください")
    for sec, keys in REQ.items():
        for i, item in enumerate(result[sec]):
            for k in keys:
                if item.get(k) in (None, ""):
                    errs.append(f"{sec}[{i}] に {k} がありません")
    for f in result["findings"]:
        if f.get("severity") not in SEV:
            errs.append(f"{f.get('id')}: severity は must_fix・should_fix・nit のどれか")
        if not isinstance(f.get("line"), int) or f.get("line", 0) < 1:
            errs.append(f"{f.get('id')}: line は1以上の整数")
        if matches(f.get("file", ""), ruler.get("skip_paths", [])):
            errs.append(f"{f.get('id')}: 物差しが見ないとしたパスへの指摘です（{f.get('file')}）")
        if f.get("fix", {}).get("systemic") and not f["fix"].get("systemic_evidence"):
            warns.append(f"{f.get('id')}: 全体の直しに、同じ原因を持つほかの場所（systemic_evidence）がありません")
    for h in result["human_decisions"]:
        if h.get("reason_kind") not in REASON_JA:
            errs.append(f"{h.get('id')}: reason_kind が分類にありません")
        if h.get("answer_form") == "choice" and not h.get("choices"):
            errs.append(f"{h.get('id')}: 選択肢（choices）がありません")
    nits = sum(f.get("severity") == "nit" for f in result["findings"])
    if nits > ruler.get("nit_max", 5):
        errs.append(f"小さな改善が {nits} 件あり、上限 {ruler.get('nit_max')} を超えています")
    if triage and triage.get("human_paths_hit") and not any(h.get("reason_kind") == "human_required_path" for h in result["human_decisions"]):
        errs.append("人が見ると決めた場所に触れたのに、その理由で人に渡す項目がありません: " + ", ".join(triage["human_paths_hit"]))
    return errs, warns


def verdict_of(result, ruler):
    block_on = set(ruler.get("block_on", ["must_fix"]))
    if any(f.get("severity") in block_on for f in result.get("findings", [])):
        return "block"
    if result.get("human_decisions"):
        return "needs_human"
    return "pass"


def cmd_validate(a):
    result = load_json(a.result)
    ruler = load_json(a.ruler) if a.ruler else load_json(ASSETS / "config.default.json")
    triage = load_json(a.triage) if a.triage else None
    errs, warns = check(result, ruler, triage)
    for w in warns:
        print("注意: " + w, file=sys.stderr)
    if errs:
        for e in errs:
            print("直してください: " + e, file=sys.stderr)
        sys.exit(1)
    result["verdict"] = verdict_of(result, ruler)
    Path(a.result).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": result["verdict"], "verdict_ja": VERDICT_JA[result["verdict"]]}, ensure_ascii=False))


# ---------------------------------------------------------------- render

def loc(result, file, line=None):
    url, head = result["change"].get("repo_url"), result["change"].get("head")
    label = f"{file.rsplit('/', 1)[-1]}:{line}" if line else file.rsplit("/", 1)[-1]
    if url and head:
        return f"[`{label}`]({url.rstrip('/')}/blob/{head}/{file}" + (f"#L{line}" if line else "") + ")"
    return f"`{file}:{line}`" if line else f"`{file}`"


def first_line(result):
    v = result["verdict"]
    musts = [f for f in result["findings"] if f["severity"] == "must_fix"]
    if v == "block" and musts:
        return f"**まず、「{musts[0]['title']}」を直してください。** このままではマージできません。"
    if v == "needs_human" and result["human_decisions"]:
        return f"**まず、次の問いに答えてください: {result['human_decisions'][0]['question']}** 人が決めるまでマージを待ちます。"
    rest = sum(f["severity"] != "must_fix" for f in result["findings"])
    return "**マージしてよいです。**" + (f" 直すとよい点が {rest} 件あります。" if rest else "")


def render_human(result):
    rows, details = [], []
    n = 0
    order = sorted(result["findings"], key=lambda f: list(SEV).index(f["severity"]))
    for f in [x for x in order if x["severity"] == "must_fix"]:
        n += 1; rows.append((n, "🔴", f["title"], loc(result, f["file"], f["line"]))); details.append((n, "🔴", f))
    for h in result["human_decisions"]:
        n += 1; rows.append((n, "❓", h["question"], loc(result, h["file"], h.get("line")) if h.get("file") else "—")); details.append((n, "❓", h))
    for f in [x for x in order if x["severity"] != "must_fix"]:
        n += 1; m = SEV[f["severity"]][0]; rows.append((n, m, f["title"], loc(result, f["file"], f["line"]))); details.append((n, m, f))
    for r in result["rule_proposals"]:
        n += 1; rows.append((n, "⚙️", r["covers"], loc(result, r["file"], r.get("line")) if r.get("file") else r["place"])); details.append((n, "⚙️", r))
    out = [first_line(result), ""]
    if rows:
        out += ["| | 一言で | 場所 |", "|---|---|---|"] + [f"| {m} {i} | {t} | {l} |" for i, m, t, l in rows]
        out += ["", "🔴 マージ前に直す　❓ 決めてほしい　🟡 直すとよい　⚪ 小さな改善　⚙️ 次から機械で", ""]
    for i, m, x in details:
        if m == "❓":
            body = [f"問いの形: {'はい／いいえ' if x['answer_form'] == 'yes_no' else '選ぶ: ' + '／'.join(x.get('choices', []))}",
                    f"AI が決められなかった理由（{REASON_JA[x['reason_kind']]}）: {x['reason']}"]
            if x.get("ai_view"): body.append(f"AI の見立て: {x['ai_view']}")
            if x.get("material"): body.append("材料: " + "、".join(x["material"]))
            if x.get("after"): body.append(f"答えた後: {x['after']}")
            title = x["question"]
        elif m == "⚙️":
            body = [f"置き場所: {x['place']}", "", "```", x["content"], "```", f"止められる範囲: {x['covers']}"]
            if x.get("false_positive_risk"): body.append(f"誤って止める恐れ: {x['false_positive_risk']}")
            title = x["covers"]
        else:
            fx = x["fix"]
            body = [x["symptom"], "", f"原因: {x['cause']}", f"起きる条件: {x['condition']}"]
            if fx.get("systemic"):
                rec = fx.get("recommended", "local")
                body += ["", f"- この変更の中での直し{'（おすすめ）' if rec == 'local' else ''}: {fx['local']}",
                         f"- 全体での直し{'（おすすめ）' if rec == 'systemic' else ''}: {fx['systemic']}"
                         + (f"（同じ原因の場所: {'、'.join(fx.get('systemic_evidence', []))}）" if fx.get("systemic_evidence") else "")]
            else:
                body += ["", f"直し方: {fx['local']}"]
            if x.get("verified_by"): body.append(f"確かめ方: {x['verified_by']}")
            if x.get("rule_source"): body.append(f"決まりの出どころ: {x['rule_source']}")
            title = x["title"]
        out += [f"<details><summary>{m} {i} {title}</summary>", ""] + body + ["</details>"]
    prev = result.get("previous") or {}
    if prev.get("resolved") or prev.get("carried_over"):
        out += ["", f"前回の指摘: 直った {', '.join(prev.get('resolved', [])) or 'なし'}／残っている {', '.join(prev.get('carried_over', [])) or 'なし'}"]
    if result.get("pre_existing"):
        out += ["", "この変更の前からある問題（合否には入れていない）: " + "／".join(result["pre_existing"])]
    t = result["triage"]
    out += ["", f"{DEPTH_JA[t['depth']]}見ました（{t['reason']}）。この変更の目的は「{result['change']['purpose']}」と読みました。"
            f"見ていないのは、{'、'.join(result['not_reviewed'])}。判定: {VERDICT_JA[result['verdict']]}。"]
    return "\n".join(out) + "\n"


def render_agent(result):
    return {
        "verdict": result["verdict"],
        "depth": result["triage"]["depth"],
        "purpose": result["change"]["purpose"],
        "fixes": [{"id": f["id"], "file": f["file"], "line": f["line"], "severity": f["severity"], "what": f["symptom"],
                   "how": f["fix"].get(f["fix"].get("recommended", "local")) or f["fix"]["local"],
                   "check": f.get("verified_by", ""), "previous_id": f.get("previous_id")}
                  for f in result["findings"] if f["severity"] != "nit"],
        "wait_for_human": [{"id": h["id"], "question": h["question"], "agent_action": "wait_for_human"} for h in result["human_decisions"]],
        "rule_proposals": result["rule_proposals"],
        "not_reviewed": result["not_reviewed"],
    }


def render_github(result):
    musts = [f for f in result["findings"] if f["severity"] == "must_fix"]
    others = [f for f in result["findings"] if f["severity"] != "must_fix"]
    s = [f"### レビュー: {VERDICT_JA[result['verdict']]}", "",
         f"{DEPTH_JA[result['triage']['depth']]}見ました（{result['triage']['reason']}）。行ごとのコメントも付けています。", ""]
    if musts:
        s += ["**マージ前に直すこと**"] + [f"- [ ] {f['title']}（{loc(result, f['file'], f['line'])}）" for f in musts] + [""]
    if result["human_decisions"]:
        s += ["**決めてほしいこと**（このコメントへの返信で答えてください）"]
        s += [f"- [ ] {h['question']} {REASON_JA[h['reason_kind']]}: {h['reason']}" for h in result["human_decisions"]] + [""]
    if others or result["rule_proposals"]:
        s += ["<details>", f"<summary>直すとよいこと（{len(others)}つ）と、次から機械で止める案（{len(result['rule_proposals'])}つ）</summary>", ""]
        s += [f"- {f['title']}（{loc(result, f['file'], f['line'])}）: {f['fix']['local']}" for f in others]
        for r in result["rule_proposals"]:
            s += [f"- {r['covers']}（{r['place']}）", "  ```", "  " + r["content"].replace("\n", "\n  "), "  ```"]
        s += ["</details>", ""]
    s += ["<details>", "<summary>このレビューで見ていないこと</summary>", "", "、".join(result["not_reviewed"]) + "。", "</details>"]
    comments = []
    for f in result["findings"]:
        fx = f["fix"]
        body = [f"**{f['title']}**", "", f["symptom"], "", f"原因: {f['cause']}。起きる条件: {f['condition']}。"]
        if fx.get("systemic"):
            body += ["", "直し方は2つあります。", f"- **全体での直し{'（おすすめ）' if fx.get('recommended') == 'systemic' else ''}**: {fx['systemic']}",
                     f"- **この PR での直し{'（おすすめ）' if fx.get('recommended', 'local') == 'local' else ''}**: {fx['local']}"]
        else:
            body += ["", "<details><summary>直し方の案</summary>", "", fx["local"], "</details>"]
        comments.append({"path": f["file"], "line": f["line"], "side": "RIGHT", "body": "\n".join(body)})
    return {"summary": "\n".join(s) + "\n", "comments": comments}


def cmd_render(a):
    result = load_json(a.result)
    if "verdict" not in result:
        fail("verdict がありません。先に validate を流してください")
    if a.form == "human":
        sys.stdout.write(render_human(result))
    elif a.form == "agent":
        print(json.dumps(render_agent(result), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(render_github(result), ensure_ascii=False, indent=2))


def cmd_post(a):
    result = load_json(a.result)
    if "verdict" not in result:
        fail("verdict がありません。先に validate を流してください")
    gh = render_github(result)
    payload = {"commit_id": result["change"]["head"], "event": "COMMENT", "body": gh["summary"], "comments": gh["comments"]}
    if not a.yes:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print("投稿していません（--yes を付けると投稿します）", file=sys.stderr)
        return
    r = subprocess.run(["gh", "api", f"repos/{a.repo}/pulls/{a.pr}/reviews", "--input", "-"],
                       input=json.dumps(payload), capture_output=True, text=True)
    if r.returncode:
        fail("投稿できませんでした: " + r.stderr.strip()[:300], 1)
    print(r.stdout)


def main(argv=None):
    p = argparse.ArgumentParser(prog="monosashi.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("ruler", help="物差しを重ねる")
    r.add_argument("--repo"); r.add_argument("--base", default="main")
    r.add_argument("--call", help="呼び出し時の指定（JSON）"); r.add_argument("--user-config")
    t = sub.add_parser("triage", help="見立ての材料を出す")
    t.add_argument("--repo", required=True); t.add_argument("--base", default="main"); t.add_argument("--head", default="HEAD")
    t.add_argument("--ruler", help="ruler の出力の JSON"); t.add_argument("--previous", help="前回の結果の JSON")
    v = sub.add_parser("validate", help="結果を確かめ、判定を計算して書き込む")
    v.add_argument("result"); v.add_argument("--ruler"); v.add_argument("--triage", help="triage の出力の JSON")
    d = sub.add_parser("render", help="結果を描き分ける")
    d.add_argument("result"); d.add_argument("--form", choices=["human", "agent", "github"], default="human")
    o = sub.add_parser("post", help="github の形を PR に投稿する")
    o.add_argument("result"); o.add_argument("--repo", required=True, help="owner/name"); o.add_argument("--pr", required=True)
    o.add_argument("--yes", action="store_true", help="本当に投稿する")
    a = p.parse_args(argv)
    {"ruler": cmd_ruler, "triage": cmd_triage, "validate": cmd_validate, "render": cmd_render, "post": cmd_post}[a.cmd](a)


if __name__ == "__main__":
    main()

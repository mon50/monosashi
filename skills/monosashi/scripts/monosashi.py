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
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
DEPTHS = ["skip", "light", "standard", "deep"]
DEPTH_JA = {"skip": "見送り", "light": "短く", "standard": "標準", "deep": "フル"}
READERS = ["author", "reviewer", "outsider"]
# 人が読む欄の字数の上限。長い説明は読まれないため（2026-11-29 本人の指摘）
LIMITS = {"title": 30, "symptom": 200, "cause": 200, "condition": 160, "impact": 120, "fix.local": 300,
          "fix.systemic": 300, "verified_by": 100, "question": 100, "reason": 160, "covers": 80,
          "change.purpose": 120, "change.summary": 160, "pre_existing": 100, "not_reviewed": 60, "triage.reason": 80}
HASH = re.compile(r"(?<![0-9A-Za-z#])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*[0-9])[0-9a-f]{7,40}(?![0-9A-Za-z])")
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


def my_email(repo):
    try:
        return git(repo, "config", "user.email").strip()
    except RuntimeError:
        return ""


def guess_reader(setting, authors, me):
    """読み手を決める。物差しか呼び出しが決めていればそれ。auto なら、commit がすべて呼んだ人のものなら本人。"""
    if setting in READERS:
        return setting, "物差しか呼び出しの指定"
    if me and authors and authors <= {me}:
        return "author", "commit がすべて呼んだ人のもの"
    return "reviewer", "commit に呼んだ人以外のものがある" if me else "呼んだ人が分からない"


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
    authors = set(git(a.repo, "log", "--format=%ae", f"{a.base}..{a.head}").split())
    rnd = 1
    if a.previous:
        rnd = int(load_json(a.previous).get("round", 1)) + 1
    reader, reader_why = guess_reader(ruler.get("reader", "auto"), authors, a.me or my_email(a.repo))
    out = {"range": rng, "files": len(reviewed), "lines": lines, "kinds": sorted(kinds),
           "commits": commits, "human_paths_hit": human_hits, "skipped_by_ruler": [r["path"] for r in rows if r["skip"]],
           "round": rnd, "over_round_max": rnd > ruler.get("round_max", 3),
           "suggested_depth": depth, "reasons": reasons,
           "reader": reader, "reader_reason": reader_why, "per_file": rows}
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
        if f.get("severity") == "must_fix" and not f.get("impact"):
            errs.append(f"{f.get('id')}: マージ前に直す指摘には impact（利用者やチームに何が起きるか）を書いてください")
        if f.get("fix", {}).get("systemic") and not f["fix"].get("systemic_evidence"):
            warns.append(f"{f.get('id')}: 全体の直しに、同じ原因を持つほかの場所（systemic_evidence）がありません")
    for h in result["human_decisions"]:
        if h.get("reason_kind") not in REASON_JA:
            errs.append(f"{h.get('id')}: reason_kind が分類にありません")
        if h.get("answer_form") == "choice" and not h.get("choices"):
            errs.append(f"{h.get('id')}: 選択肢（choices）がありません")
        if not isinstance(h.get("blocking"), bool):
            errs.append(f"{h.get('id')}: blocking（答えが出るまでマージを待つか）を true か false で書いてください")
        elif h.get("reason_kind") in ("human_required_path", "not_converging") and not h["blocking"]:
            errs.append(f"{h.get('id')}: {REASON_JA[h['reason_kind']]}の項目は、blocking を true にします")
    nits = sum(f.get("severity") == "nit" for f in result["findings"])
    if nits > ruler.get("nit_max", 5):
        errs.append(f"小さな改善が {nits} 件あり、上限 {ruler.get('nit_max')} を超えています")
    if triage and triage.get("human_paths_hit") and not any(h.get("reason_kind") == "human_required_path" for h in result["human_decisions"]):
        errs.append("人が見ると決めた場所に触れたのに、その理由で人に渡す項目がありません: " + ", ".join(triage["human_paths_hit"]))
    errs += check_course(result["triage"], triage)
    if result.get("reader") not in (None, *READERS):
        errs.append("reader は author・reviewer・outsider のどれか")
    errs += check_text(result)
    return errs, warns


def check_course(t, triage):
    """コースはスクリプトの案が下限。上げるときと、よく見るファイルには、理由と場所を書かせる。"""
    errs = []
    for i, f in enumerate(t.get("focus", [])):
        if not f.get("file") or not f.get("because"):
            errs.append(f"triage.focus[{i}] に file と because（よく見る理由）を書いてください")
    if not triage or triage.get("suggested_depth") not in DEPTHS or t.get("depth") not in DEPTHS:
        return errs
    got, sug = DEPTHS.index(t["depth"]), DEPTHS.index(triage["suggested_depth"])
    if got > sug:
        r = t.get("raise") or {}
        if not r.get("because") or not r.get("file"):
            errs.append(f"コースをスクリプトの案（{DEPTH_JA[DEPTHS[sug]]}）より上げるなら、triage.raise に because と file（file:line）を書いてください。"
                        "1つのファイルだけが気になるなら、コースは上げずに triage.focus に入れます")
    elif got < sug and not t.get("lowered_by_call"):
        errs.append(f"コースをスクリプトの案（{DEPTH_JA[DEPTHS[sug]]}）より下げられるのは、呼び出し時の指定（lowered_by_call）があるときだけです")
    return errs


def text_fields(result):
    """人が読む欄を (名前, 文字列) で返す。"""
    c, t = result.get("change", {}), result.get("triage", {})
    yield "change.purpose", c.get("purpose")
    yield "change.summary", c.get("summary")
    yield "triage.reason", t.get("reason")
    for f in result.get("findings", []):
        for k in ("title", "symptom", "cause", "condition", "impact", "verified_by"):
            yield k, f.get(k)
        for k in ("local", "systemic"):
            yield "fix." + k, f.get("fix", {}).get(k)
    for h in result.get("human_decisions", []):
        for k in ("question", "reason", "ai_view", "after"):
            yield k, h.get(k)
    for r in result.get("rule_proposals", []):
        yield "covers", r.get("covers")
    for x in result.get("pre_existing", []):
        yield "pre_existing", x
    for x in result.get("not_reviewed", []):
        yield "not_reviewed", x


def check_text(result):
    errs = []
    for name, v in text_fields(result):
        if not isinstance(v, str):
            continue
        if name in LIMITS and len(v) > LIMITS[name]:
            errs.append(f"{name} が {len(v)} 字あります。{LIMITS[name]} 字以内に縮めてください（詳しい根拠は書かず、要点だけ）: {v[:30]}…")
        m = HASH.search(v)
        if m:
            errs.append(f"{name} に commit のハッシュ（{m.group(0)}）があります。ハッシュでなく、何が変わったかで書いてください")
    return errs


def verdict_of(result, ruler):
    """止める指摘があれば block。答えが出るまで待つ問い（blocking）があれば needs_human。添えるだけの問いは判定を変えない。"""
    block_on = set(ruler.get("block_on", ["must_fix"]))
    if any(f.get("severity") in block_on for f in result.get("findings", [])):
        return "block"
    if any(h.get("blocking") for h in result.get("human_decisions", [])):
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


def clip(s):
    return s.rstrip("。．. ")


def first_line(result, reader):
    """1行目は、その読み手が今すること。"""
    v = result["verdict"]
    musts = [f for f in result["findings"] if f["severity"] == "must_fix"]
    waits = [h for h in result["human_decisions"] if h.get("blocking")]
    if v == "block" and musts:
        t = musts[0]["title"]
        if reader == "author":
            return f"**まず、「{t}」を直してください。** このままではマージできません。"
        if reader == "reviewer":
            return f"**マージを止めて、作者に「{t}」を直してもらってください。** このままではマージできません。"
        return f"**このままではマージできません。** {clip(musts[0].get('impact') or t)}ためです。"
    if v == "block":
        return "**このままではマージできません。** 止める線に当たる指摘があります。"
    if v == "needs_human" and waits:
        who = "まず、次の問いに答えてください" if reader == "author" else "マージの前に、次の問いを決めてください"
        return f"**{who}: {waits[0]['question']}** 人が決めるまでマージを待ちます。"
    s = "**マージしてよいです。**"
    asks = len(result["human_decisions"])
    rest = sum(f["severity"] != "must_fix" for f in result["findings"])
    if asks:
        s += f" 答えてほしい問いが {asks} 件あります（マージは止めません）。"
    if rest:
        s += f" 直すとよい点が {rest} 件あります。"
    return s


def context_line(result, reader):
    """2行目。本人には目的の読みだけ。ほかの人には、この変更がすることも書く。"""
    c = result["change"]
    purpose = f"この変更の目的は「{clip(c['purpose'])}」と読みました。"
    if reader != "author" and c.get("summary"):
        return f"この変更がすること: {clip(c['summary'])}。{purpose}"
    return purpose


def caps(result):
    ruler = result.get("ruler") or {}
    n = ruler.get("list_max", 3)
    short = result["triage"].get("depth") in ("skip", "light")
    return n, (2 if short else None), (1 if short else None)


def finding_body(f, reader, result):
    fx = f["fix"]
    if reader == "outsider":
        body = [f.get("impact") or f["symptom"], "", f"起きる条件: {f['condition']}"]
        if f.get("verified_by"):
            body.append(f"確かめ: {f['verified_by']}")
        return body
    body = []
    if reader == "reviewer" and f.get("impact"):
        body += [f"なぜ困るか: {f['impact']}", ""]
    body += [f["symptom"], "", f"原因: {f['cause']}", f"起きる条件: {f['condition']}"]
    if fx.get("systemic"):
        rec = fx.get("recommended", "local")
        ev = fx.get("systemic_evidence", [])
        body += ["", f"- この変更の中での直し{'（おすすめ）' if rec == 'local' else ''}: {fx['local']}",
                 f"- 全体での直し{'（おすすめ）' if rec == 'systemic' else ''}: {fx['systemic']}"
                 + (f"（同じ原因の場所: {'、'.join(loc(result, *split_loc(e)) for e in ev)}）" if ev else "")]
    else:
        body += ["", f"直し方: {fx['local']}"]
    if f.get("verified_by"):
        body.append(f"確かめ: {f['verified_by']}")
    if f.get("rule_source"):
        body.append(f"決まりの出どころ: {f['rule_source']}")
    return body


def split_loc(s):
    if ":" in s and s.rsplit(":", 1)[1].isdigit():
        f, l = s.rsplit(":", 1)
        return f, int(l)
    return s, None


def question_body(h, n):
    form = "はい／いいえ" if h["answer_form"] == "yes_no" else "選ぶ: " + "／".join(h.get("choices", []))
    body = [f"答え方: {form}" + ("。答えが出るまでマージを待ちます" if h.get("blocking") else "。マージは止めません"),
            f"AI が決められなかった理由（{REASON_JA[h['reason_kind']]}）: {h['reason']}"]
    if h.get("ai_view"):
        body.append(f"AI の見立て: {h['ai_view']}")
    if h.get("material"):
        body.append("材料: " + "、".join(h["material"][:n]))
    if h.get("after"):
        body.append(f"答えた後: {h['after']}")
    return body


def rule_body(r, max_lines=15):
    content = r["content"].split("\n")
    shown = "\n".join(content[:max_lines]) + (f"\n…（ほか {len(content) - max_lines} 行）" if len(content) > max_lines else "")
    body = [f"置き場所: {r['place']}", "", "```", shown, "```"]
    if r.get("false_positive_risk"):
        body.append(f"誤って止める恐れ: {r['false_positive_risk']}")
    return body


def render_human(result, reader=None):
    reader = reader or result.get("reader") or "author"
    n, minor_max, rule_max = caps(result)
    order = sorted(result["findings"], key=lambda f: list(SEV).index(f["severity"]))
    musts = [f for f in order if f["severity"] == "must_fix"]
    minors = [f for f in order if f["severity"] != "must_fix"]
    waits = [h for h in result["human_decisions"] if h.get("blocking")]
    asks = [h for h in result["human_decisions"] if not h.get("blocking")]
    rules = result["rule_proposals"]
    hidden = 0
    if minor_max is not None and len(minors) > minor_max:
        hidden += len(minors) - minor_max; minors = minors[:minor_max]
    if rule_max is not None and len(rules) > rule_max:
        hidden += len(rules) - rule_max; rules = rules[:rule_max]
    items = ([("🔴", f) for f in musts] + [("❓", h) for h in waits] + [("💬", h) for h in asks]
             + [(SEV[f["severity"]][0], f) for f in minors] + [("⚙️", r) for r in rules])
    out = [first_line(result, reader), context_line(result, reader), ""]
    if items:
        out += ["| | 一言で | 場所 |", "|---|---|---|"]
        for i, (m, x) in enumerate(items, 1):
            title = x.get("title") or x.get("question") or x.get("covers")
            where = loc(result, x["file"], x.get("line")) if x.get("file") else x.get("place", "—")
            out.append(f"| {m} {i} | {title} | {where} |")
        legend = {"🔴": "マージ前に直す", "❓": "決めてほしい（マージ前）", "💬": "答えてほしい（止めない）",
                  "🟡": "直すとよい", "⚪": "小さな改善", "⚙️": "次から機械で"}
        used = [m for m in legend if any(x[0] == m for x in items)]
        out += ["", "　".join(f"{m} {legend[m]}" for m in used), ""]
    for i, (m, x) in enumerate(items, 1):
        if m in ("❓", "💬"):
            title, body = x["question"], question_body(x, n)
        elif m == "⚙️":
            if reader == "outsider":
                continue
            title, body = x["covers"], rule_body(x)
        else:
            title, body = x["title"], finding_body(x, reader, result)
        out += [f"<details><summary>{m} {i} {title}</summary>", ""] + body + ["</details>"]
    if hidden:
        out += ["", f"ほかに小さな点と案が {hidden} 件あります（短く見たので、ここには出していません）。"]
    prev = result.get("previous") or {}
    if prev.get("resolved") or prev.get("carried_over"):
        out += ["", f"前回の指摘: 直った {', '.join(prev.get('resolved', [])) or 'なし'}／残っている {', '.join(prev.get('carried_over', [])) or 'なし'}"]
    out += ["", footer(result, n)]
    pre = result.get("pre_existing") or []
    if pre:
        more = f"（ほか {len(pre) - n} 件）" if len(pre) > n else ""
        out += [f"<details><summary>この変更の前からある問題 {len(pre)} 件（合否には入れていません）</summary>", ""]
        out += [f"- {x}" for x in pre[:n]] + ([more] if more else []) + ["</details>"]
    if result["change"].get("repo_url") and result["change"].get("head"):
        out += ["", "リンクは、レビューした時点のコードの行を開きます。"]
    return "\n".join(out) + "\n"


def footer(result, n):
    t = result["triage"]
    s = {"skip": "見送りました", "light": "短く見ました", "standard": "標準で見ました", "deep": "フルで見ました"}[t["depth"]] + f"（{clip(t['reason'])}）。"
    focus = t.get("focus") or []
    if focus:
        s += "よく見たファイル: " + "、".join(f"`{f['file']}`（{clip(f['because'])}）" for f in focus[:n]) + "。"
    nr = result["not_reviewed"]
    s += "見ていないのは、" + "、".join(clip(x) for x in nr[:n]) + (f"（ほか {len(nr) - n} 件）" if len(nr) > n else "") + "です。"
    return s


def render_agent(result):
    return {
        "verdict": result["verdict"],
        "depth": result["triage"]["depth"],
        "focus": result["triage"].get("focus", []),
        "purpose": result["change"]["purpose"],
        "fixes": [{"id": f["id"], "file": f["file"], "line": f["line"], "severity": f["severity"], "what": f["symptom"],
                   "how": f["fix"].get(f["fix"].get("recommended", "local")) or f["fix"]["local"],
                   "check": f.get("verified_by", ""), "previous_id": f.get("previous_id")}
                  for f in result["findings"] if f["severity"] != "nit"],
        "wait_for_human": [{"id": h["id"], "question": h["question"], "agent_action": "wait_for_human"}
                           for h in result["human_decisions"] if h.get("blocking")],
        "ask_human": [{"id": h["id"], "question": h["question"], "agent_action": "ask_without_waiting"}
                      for h in result["human_decisions"] if not h.get("blocking")],
        "rule_proposals": result["rule_proposals"],
        "pre_existing": result.get("pre_existing", []),
        "not_reviewed": result["not_reviewed"],
    }


def render_github(result):
    """PR には何人もが来るので、読み手は別のレビュー者に決めて書く。"""
    n = caps(result)[0]
    musts = [f for f in result["findings"] if f["severity"] == "must_fix"]
    others = [f for f in result["findings"] if f["severity"] != "must_fix"]
    waits = [h for h in result["human_decisions"] if h.get("blocking")]
    asks = [h for h in result["human_decisions"] if not h.get("blocking")]
    s = [f"### レビュー: {VERDICT_JA[result['verdict']]}", "", context_line(result, "reviewer"), ""]
    if musts:
        s += ["**マージ前に直すこと**"] + [f"- [ ] {f['title']}（{loc(result, f['file'], f['line'])}）" for f in musts] + [""]
    if waits:
        s += ["**マージ前に決めてほしいこと**（このコメントへの返信で答えてください）"]
        s += [f"- [ ] {h['question']}（{REASON_JA[h['reason_kind']]}: {h['reason']}）" for h in waits] + [""]
    if asks:
        s += ["**答えてほしいこと**（マージは止めません）"]
        s += [f"- {h['question']}（{REASON_JA[h['reason_kind']]}: {h['reason']}）" for h in asks] + [""]
    if others or result["rule_proposals"]:
        s += ["<details>", f"<summary>直すとよいこと（{len(others)}つ）と、次から機械で止める案（{len(result['rule_proposals'])}つ）</summary>", ""]
        s += [f"- {f['title']}（{loc(result, f['file'], f['line'])}）: {f['fix']['local']}" for f in others]
        for r in result["rule_proposals"]:
            s += [f"- {r['covers']}（{r['place']}）", "  ```", "  " + r["content"].replace("\n", "\n  "), "  ```"]
        s += ["</details>", ""]
    s += [footer(result, n)]
    pre = result.get("pre_existing") or []
    if pre:
        s += ["", "<details>", f"<summary>この変更の前からある問題 {len(pre)} 件（合否には入れていません）</summary>", ""]
        s += [f"- {x}" for x in pre[:n]] + ["</details>"]
    comments = []
    for f in result["findings"]:
        fx = f["fix"]
        body = [f"**{f['title']}**", ""]
        if f.get("impact"):
            body += [f"なぜ困るか: {f['impact']}", ""]
        body += [f["symptom"], "", f"原因: {f['cause']}。起きる条件: {f['condition']}。"]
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
        sys.stdout.write(render_human(result, a.reader))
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
    t.add_argument("--me", help="呼んだ人の email。省略すると git config user.email")
    v = sub.add_parser("validate", help="結果を確かめ、判定を計算して書き込む")
    v.add_argument("result"); v.add_argument("--ruler"); v.add_argument("--triage", help="triage の出力の JSON")
    d = sub.add_parser("render", help="結果を描き分ける")
    d.add_argument("result"); d.add_argument("--form", choices=["human", "agent", "github"], default="human")
    d.add_argument("--reader", choices=READERS, help="human の形の読み手。省略すると結果の reader")
    o = sub.add_parser("post", help="github の形を PR に投稿する")
    o.add_argument("result"); o.add_argument("--repo", required=True, help="owner/name"); o.add_argument("--pr", required=True)
    o.add_argument("--yes", action="store_true", help="本当に投稿する")
    a = p.parse_args(argv)
    {"ruler": cmd_ruler, "triage": cmd_triage, "validate": cmd_validate, "render": cmd_render, "post": cmd_post}[a.cmd](a)


if __name__ == "__main__":
    main()

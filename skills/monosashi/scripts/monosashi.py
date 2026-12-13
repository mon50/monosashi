#!/usr/bin/env python3
"""monosashi の決まった処理。Python 3.9 以上の標準ライブラリだけで動く。

  ruler     物差しを重ねる（利用者 → repo の base ブランチ → 呼び出し時の指定）
  triage    見立ての材料を出す（大きさ、ファイルの種類、人が見る場所、回数）
  validate  結果の JSON の形を確かめ、物差しから判定を計算して書き込む
  index     変えた関数・型の呼び出し元、試験、同じ名前の定義を repo 全体から集め、本番に出ているかを見る
  render    結果を human・agent・github の形に描き分ける
  learn     人の反応から学びの案を作る（github）、人が決めた学びを足す（add）、一覧（list）
  save      結果を手元に残す（次の回の triage が自動で読む）。提案の記録も残す
  pr-rules  過去の PR で人が書いたレビューコメントを集める（物差しの pr_rule_mining が true のときだけ使う）
  post      github の形を PR に投稿する（--yes を付けたときだけ。付けなければ中身を表示する）

どのコマンドも結果を標準出力に JSON か Markdown で出し、診断は標準エラーに出す。
"""
import argparse
import base64
import copy
import fnmatch
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"  # SKILL.md の metadata.version と CHANGELOG.md の最新の版とそろえる（試験が確かめる）
HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
DEPTHS = ["skip", "light", "standard", "deep"]
DEPTH_JA = {"skip": "見送り", "light": "短く", "standard": "標準", "deep": "フル"}
READERS = ["author", "reviewer", "outsider"]
# 人が読む欄の字数の上限。長い説明は読まれないため（2026-11-29 作者の指摘）
LIMITS = {"title": 30, "symptom": 200, "cause": 200, "condition": 160, "impact": 120, "fix.local": 300,
          "fix.systemic": 300, "claim": 150, "run": 100, "question": 100, "reason": 160, "covers": 80,
          "change.purpose": 120, "change.summary": 160, "pre_existing": 100, "not_reviewed": 60, "triage.reason": 80,
          "coverage.checked": 80, "coverage.note": 100, "pass_reasons": 150, "aspect": 40, "overview": 200,
          "suspicion": 150, "rule_note": 100, "design.summary": 200, "from_scratch": 150, "key_fact.impact": 150, "key_fact.why_ok": 150}
# 確かさの段（pstack の blast-radius の考え方）。1（言っただけ）は根拠にならない
LEVEL_JA = {2: "行を示した", 3: "道筋をたどった", 4: "動かして確かめた", 5: "動いているアプリで再現した"}
COMPAT = {"released": "本番に出ている物を変える。古い呼び出し元やデータが残る前提で直す",
          "unreleased": "まだ本番に出していない物。後方互換のための層は要らない",
          "unknown": "本番に出ているか分からない（tag も本番の branch も無い）"}
COVER = {"carried": "前回見た。今回の変更なし","issue": "指摘あり", "ok": "問題なし", "partial": "一部だけ見た", "skipped": "見ていない"}
# 根拠（claim・run）の中でだけ、commit をこの決まった形で示してよい（前の版との比べを書くため）。
# validate --repo が、手元の repo にある commit で、レビューした head の祖先か前回の head であることを確かめる。人向けの形では短い7文字で出す
COMMIT_REF = re.compile(r"(?<![0-9A-Za-z])commit:([0-9a-f]{40})(?![0-9A-Za-z])")
COMMIT_REF_MAX = 2  # 1つの根拠に示してよい commit の数
EVIDENCE_TEXT = ("claim", "run")
HASH = re.compile(r"(?<![0-9A-Za-z#])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*[0-9])[0-9a-f]{7,40}(?![0-9A-Za-z])")
SEV = {"must_fix": ("🔴", "マージ前に直す"), "should_fix": ("🟡", "直すとよい"), "nit": ("⚪", "小さな改善")}
VERDICT_JA = {"block": "このままではマージできない", "needs_human": "人が決めるまで待つ", "pass": "マージしてよい"}
REASON_JA = {
    "intent_unclear": "意図が読めない", "value_judgment": "価値の判断", "scope_decision": "範囲の判断",
    "cannot_verify": "確かめる手段がない", "missing_material": "材料が足りない", "split_evidence": "証拠が割れる",
    "human_required_path": "人が見ると決めた場所", "not_converging": "往復が収束しない",
}
HOME = Path(os.environ.get("MONOSASHI_HOME") or os.path.expanduser("~/.config/monosashi"))
LEARNINGS = str(HOME / "learnings.json")
RUNMARK = re.compile(r"<!-- monosashi:run (\{.*?\}) -->", re.S)
RUNS_KEEP_DAYS = 90
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock", "Gemfile.lock", "composer.lock", "go.sum"}


def fail(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


# git replace で別の中身を見せられないよう、この script の git はすべて置き換えを使わずに動かす
GIT_ENV = dict(os.environ, GIT_NO_REPLACE_OBJECTS="1")


# core.quotePath=false: 日本語などのファイル名を "\\343\\201..." の引用形にせず、そのまま出させる
GIT_BASE = ["git", "-c", "core.quotePath=false"]


def git_cmd(repo, *args):
    return [*GIT_BASE, "-C", str(repo), *args]


def git(repo, *args):
    """git を動かし、標準出力を文字列で返す。UTF-8 で読めないバイト（画像などのバイナリ）は置き換えて読む。
    中身の同一性を比べる所（own_patch_id）は、置き換えで別の中身が同じに見えないよう、バイトのまま扱う。"""
    r = subprocess.run(git_cmd(repo, *args), env=GIT_ENV, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return r.stdout.decode("utf-8", "replace")


def unquote_path(p):
    """git が引用形で出したパス（"a/\\343\\201\\202.md" や タブ・引用符を含む名前）を元に戻す。引用形でなければそのまま。"""
    if len(p) < 2 or not (p.startswith('"') and p.endswith('"')):
        return p
    body, out, i = p[1:-1], bytearray(), 0
    esc = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            if n in "01234567" and re.fullmatch(r"[0-7]{3}", body[i + 1:i + 4] or ""):
                out.append(int(body[i + 1:i + 4], 8)); i += 4; continue
            if n in esc:
                out.append(esc[n]); i += 2; continue
        out += c.encode("utf-8"); i += 1
    return out.decode("utf-8", "replace")


def diff_path(header, prefix="b/"):
    """diff の「+++ b/path」（prefix="a/" なら「--- a/path」）の行から path を取る。/dev/null なら None。"""
    p = unquote_path(header[4:].rstrip("\t"))
    return p[len(prefix):] if p.startswith(prefix) else None


def tree_files(repo, ref):
    """ref のファイルの一覧。-z で読むので、改行や引用符を含む名前もそのまま出る。"""
    return [f for f in git(repo, "ls-tree", "-r", "-z", "--name-only", ref).split("\0") if f]


def numstat(repo, rng, *paths):
    """git diff --numstat を -z で読み、(足した行, 消した行, path) を返す。バイナリは行数を 0 とし、名前の変更は新しい path にする。"""
    raw = git(repo, "diff", "--numstat", "-z", rng, "--", *paths)
    parts, out, i = raw.split("\0"), [], 0
    while i < len(parts):
        row = parts[i]
        if not row:
            i += 1; continue
        add, dele, path = row.split("\t", 2)
        if path == "":  # 名前の変更: 「足す\t消す\t」の後に、元の名前と新しい名前が続く
            path = parts[i + 2] if i + 2 < len(parts) else ""
            i += 3
        else:
            i += 1
        out.append((0 if add == "-" else int(add), 0 if dele == "-" else int(dele), path, add == "-"))
    return out


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail(f"ファイルがありません: {path}")
    except json.JSONDecodeError as e:
        fail(f"JSON として読めません: {path}（{e}）")


# ---------------------------------------------------------------- ruler

def expand_preset(layer, ignored):
    """型（物差しの値の組）を、その層の個別の値より先に当てる。"""
    if not layer or "preset" not in layer:
        return layer or {}
    presets = load_json(ASSETS / "presets.json")
    name = layer["preset"]
    if name not in presets:
        ignored.append({"key": "preset", "value": name, "why": "知らない型（" + "・".join(presets) + " のどれか）"})
        base = {}
    else:
        base = copy.deepcopy(presets[name])
    for k, v in layer.items():
        if k == "preset":
            continue
        if k == "depth":
            base.setdefault("depth", {}).update(v)
        else:
            base[k] = v
    base["_preset"] = name
    return base


def merge_ruler(default, user, repo, call):
    """後のものが勝つ。ただし repo が決めた block_on と human_paths は、call で減らせない。human_approvers は repo の層からだけ読む（validate は GitHub の base の版から読み直す）。型は各層の値より先に当てる。"""
    ruler = copy.deepcopy(default)
    ignored = []
    user, repo, call = (expand_preset(copy.deepcopy(x) if x else {}, ignored) for x in (user, repo, call))
    presets_used = [l.pop("_preset") for l in (user, repo, call) if "_preset" in l]
    pol = {"enable": [], "decline": []}
    for layer in (user, repo):
        lp = layer.pop("policies", None) or {}
        if layer is repo and "enable" in lp:
            pol["enable"] = list(lp["enable"])
        elif lp.get("enable") and not pol["enable"]:
            pol["enable"] = list(lp["enable"])
        pol["decline"] = sorted(set(pol["decline"]) | set(lp.get("decline", [])))
    cp = call.pop("policies", None) or {}
    pol["decline"] = sorted(set(pol["decline"]) | set(cp.get("decline", [])))
    if "human_approvers" in (user or {}):
        ignored.append({"key": "human_approvers", "value": user.pop("human_approvers"),
                        "why": "人の答えとして認める人は、base の .monosashi/config.json でだけ決める（利用者の設定では足せない）"})
    for layer in (user or {}, repo or {}):
        for k, v in layer.items():
            if k == "depth":
                ruler["depth"].update(v)
            else:
                ruler[k] = copy.deepcopy(v)
    locked_block = set((repo or {}).get("block_on", []))
    locked_human = set((repo or {}).get("human_paths", []))
    known_skip = set(ruler.get("skip_paths", []))
    for k, v in (call or {}).items():
        if k == "block_on" and not locked_block.issubset(set(v)):
            ignored.append({"key": k, "value": v, "why": "repo が止めるとした重さを外す指定"})
            ruler[k] = sorted(set(v) | locked_block)
        elif k == "human_paths" and not locked_human.issubset(set(v)):
            ignored.append({"key": k, "value": v, "why": "repo が人へ渡すとした場所を外す指定"})
            ruler[k] = sorted(set(v) | locked_human)
        elif k == "skip_paths" and not set(v) <= known_skip:
            ignored.append({"key": k, "value": v, "why": "見ないパスを、呼び出しで新しく足す指定（物差しにあるものから選ぶか、減らすだけにする）"})
            ruler[k] = sorted(set(v) & known_skip)
        elif k == "human_approvers":
            ignored.append({"key": k, "value": v, "why": "人の答えとして認める人は、base の .monosashi/config.json でだけ決める"})
        elif k == "depth":
            ruler["depth"].update(v)
        else:
            ruler[k] = copy.deepcopy(v)
    ruler["policies"] = pol
    ruler["ignored"] = ignored
    if presets_used:
        ruler["preset"] = presets_used[-1]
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
    lp = Path(a.learnings or LEARNINGS)
    ruler["learnings"] = load_json(lp).get("learnings", []) if lp.exists() else []
    ruler["sources"]["learnings"] = str(lp) if lp.exists() else None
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


WEAKEN = [
    ("test_skip", re.compile(r"\.(skip|only)\(|\bxit\(|\bxdescribe\(|@pytest\.mark\.skip|@unittest\.skip|\bt\.Skip\(")),
    ("lint_off", re.compile(r"eslint-disable|@ts-ignore|@ts-nocheck|@ts-expect-error|#\s*noqa|#\s*type:\s*ignore|nolint|rubocop:disable")),
    ("ci_soft", re.compile(r"continue-on-error:\s*true|--no-verify|\|\|\s*true\b|allow_failure:\s*true")),
]
THRESHOLD = re.compile(r"(threshold|coverage|min|max)[^\n]{0,40}?(\d+(?:\.\d+)?)", re.I)


def weakening_signals(repo, rng):
    """AI が書いた変更に出やすい「守りを弱める」兆候を差分から拾う。試験の削除、lint を外す、CI を甘くする、閾値を下げる。"""
    out, removed_tests, cur, ln = [], {}, None, 0
    for line in git(repo, "diff", "-U0", rng).splitlines():
        if line.startswith("+++ "):
            cur = diff_path(line)
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line); ln = int(m.group(1)) if m else 0
        elif cur and line.startswith("+") and not line.startswith("+++"):
            for kind, rx in WEAKEN:
                if rx.search(line):
                    out.append({"kind": kind, "file": cur, "line": ln, "text": line[1:].strip()[:80]})
            ln += 1
    for add, dele, path, binary in numstat(repo, rng):
        if classify(path) == "test" and not binary and dele > add + 5:
            out.append({"kind": "test_removed", "file": path, "line": 1, "text": f"試験の行が {dele - add} 行減った"})
    old_new = {}
    for line in git(repo, "diff", "-U0", rng, "--", "*.json", "*.yml", "*.yaml", "*.toml", "*.ini", "*.cfg", "*.js", "*.cjs", "*.mjs", "*.ts").splitlines():
        m = THRESHOLD.search(line)
        if m and line[:1] in "+-" and not line.startswith(("+++", "---")):
            old_new.setdefault(m.group(1).lower(), {})["-" if line[0] == "-" else "+"] = float(m.group(2))
    for key, v in old_new.items():
        if "-" in v and "+" in v and key in ("threshold", "coverage", "min") and v["+"] < v["-"]:
            out.append({"kind": "threshold_down", "file": "", "line": 1, "text": f"{key} が {v['-']:g} から {v['+']:g} に下がった"})
    return out


# 担保の引き継ぎ: 型や検証で守られていた値が、途中で守りを失う兆候
PRIMITIVE = {"string", "number", "any", "unknown", "object", "str", "int", "float", "Any", "dict", "Dict", "object"}
ANNOT = re.compile(r"\b([A-Za-z_$][\w$]*)\s*\??\s*:\s*([A-Za-z_$][\w$.]*(?:<[^>()]*>)?(?:\[\])?)")
ESCAPE = [
    ("as_any", re.compile(r"\bas\s+any\b|\bas\s+unknown\s+as\b|<any>")),
    ("any_annotation", re.compile(r":\s*any\b(?!\w)|->\s*Any\b|:\s*Any\b")),
    ("non_null", re.compile(r"[\w\)\]]!(?=[.\[\),;])")),
    ("cast", re.compile(r"\bcast\(|\btyping\.cast\(")),
]
RAW = re.compile(r"\b(req|request|ctx\.request)\.(body|query|params|args|form)\b|\bJSON\.parse\(|\bprocess\.env\.|\bos\.environ\b"
                 r"|\b(searchParams|formData|form|params)\.get\(|\bawait\s+\w+\.json\(\)|\bsys\.argv\b")
VALIDATOR = re.compile(r"\b(parse|safeParse|validate\w*|assert\w*|check\w*|schema|zod|z\.|yup|valibot|pydantic|model_validate|parse\w+)\b", re.I)


def guarantee_signals(repo, rng):
    """型の後退、型の確かめを外す抜け道、未検証の入り口を差分から拾う。名前で探す近似で、当たりかは AI が確かめる。"""
    out, cur, ln = [], None, 0
    removed, added = {}, {}
    for line in git(repo, "diff", "-U0", rng).splitlines():
        if line.startswith("+++ "):
            cur = diff_path(line)
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line); ln = int(m.group(1)) if m else 0
        elif cur and cur.endswith(CODE_EXT) and line[:1] in "+-" and not line.startswith(("+++", "---")):
            text = line[1:]
            if text.lstrip().startswith(("//", "#", "*")):
                if line[0] == "+":
                    ln += 1
                continue
            pairs = ANNOT.findall(text)
            if line[0] == "-":
                for name, typ in pairs:
                    removed.setdefault((cur, name), typ)
                continue
            for name, typ in pairs:
                added.setdefault((cur, name), (typ, ln, text.strip()[:80]))
            for kind, rx in ESCAPE:
                if rx.search(text):
                    out.append({"kind": "escape_hatch", "detail": kind, "file": cur, "line": ln, "text": text.strip()[:80]})
            if RAW.search(text) and not VALIDATOR.search(RAW.sub("", text)):
                out.append({"kind": "raw_input", "file": cur, "line": ln, "text": text.strip()[:80]})
            ln += 1
    for key, (typ, l, text) in added.items():
        old = removed.get(key)
        base = typ.split("<")[0].rstrip("[]")
        if old and old != typ and base in PRIMITIVE and old.split("<")[0].rstrip("[]") not in PRIMITIVE:
            out.append({"kind": "type_widened", "file": key[0], "line": l, "text": text, "before": f"{key[1]}: {old}", "after": f"{key[1]}: {typ}"})
    # 検証の関数に渡した変数を、同じファイルの足した行でそのまま読んでいたら、検証の抜けの候補にする
    head = rng.split("...")[-1]
    added_by_file = {}
    cur, ln = None, 0
    for line in git(repo, "diff", "-U0", rng).splitlines():
        if line.startswith("+++ "):
            cur = diff_path(line)
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line); ln = int(m.group(1)) if m else 0
        elif cur and line.startswith("+") and not line.startswith("+++"):
            added_by_file.setdefault(cur, []).append((ln, line[1:])); ln += 1
    call = re.compile(r"\b(\w*(?:parse|Parse|validate|Validate|assert|Assert|check|Check)\w*)\(\s*([A-Za-z_$][\w$]*)\s*\)")
    for f, lines in added_by_file.items():
        if not f.endswith(CODE_EXT):
            continue
        try:
            body = git(repo, "show", f"{head}:{f}")
        except RuntimeError:
            continue
        validated = {m.group(2): m.group(1) for m in call.finditer(body)}
        for l, text in lines:
            if text.lstrip().startswith(("//", "#", "*")):
                continue
            for var, fn in validated.items():
                if re.search(r"\b" + re.escape(var) + r"\b", text) and not re.search(re.escape(fn) + r"\(\s*" + re.escape(var), text):
                    out.append({"kind": "validation_bypass", "file": f, "line": l, "text": text.strip()[:80],
                                "before": f"{fn}({var}) で検証している", "after": f"{var} をそのまま読む"})
    # 同じファイルの中で検証している入り口を、検証を通さずに読んでいたら、検証の抜けの候補にする
    for sig in [x for x in out if x["kind"] == "raw_input"]:
        try:
            body = git(repo, "show", f"{rng.split('...')[-1]}:{sig['file']}")
        except RuntimeError:
            continue
        src = RAW.search(sig["text"])
        if src and re.search(VALIDATOR.pattern + r"[^\n]{0,40}" + re.escape(src.group(0)), body, re.I):
            sig["kind"] = "validation_bypass"
    return out


# 全体の形: 判断の散らばり、同期が要るフラグ、転送だけの層、古い道の残り（名前と文字で探す近似）
CMP_STR = re.compile(r"""(?:===|!==|==|!=)\s*(["'])([\w.-]{2,40})\1|(["'])([\w.-]{2,40})\3\s*(?:===|!==|==|!=)|\bcase\s+(["'])([\w.-]{2,40})\5\s*:""")
CMP_ENUM = re.compile(r"(?:===|!==|==|!=|\bis\b)\s*([A-Z]\w*\.[A-Z_]\w*)\b")
BOOL_FIELD = re.compile(r"^\s*(?:readonly\s+)?([A-Za-z_$][\w$]*)\s*\??\s*:\s*(?:boolean|bool)\b\s*[;,=]?")
STATE_FIELD = re.compile(r"^\s*(?:readonly\s+)?([A-Za-z_$][\w$]*)\s*\??\s*:\s*(boolean|bool\b|[^;,=]*)", re.I)
STATE_NAME = re.compile(r"^(status|state|phase|stage|kind|mode)$", re.I)
TYPE_HEAD = re.compile(r"^(\s*)(?:export\s+)?(?:declare\s+)?(?:interface|type|class)\s+\w+|^(\s*)class\s+\w+")
NEW_STATE = re.compile(r"^(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:new\s+(?:Map|Set|WeakMap|Array)\b|\[\s*\]|\{\s*\})"
                       r"|^([A-Za-z_]\w*)\s*(?::[^=]+)?=\s*(?:\{\s*\}|\[\s*\]|dict\(\)|set\(\)|defaultdict\()")
IMPORT_LINE = re.compile(r"^\s*(?:import\b|export\s*\{|from\s+\S+\s+import\b)|\brequire\(")
LEGACY = re.compile(r"^(?P<base>[A-Za-z_]\w*?)(?:_?[Vv]\d+|New|Legacy|Old|_new|_old|_legacy)$|^(?:new|legacy|old)(?P<base2>[A-Z]\w*)$|^(?:new|legacy|old)_(?P<base3>\w+)$")


def added_lines(repo, rng):
    out, cur, ln = {}, None, 0
    for line in git(repo, "diff", "-U0", rng).splitlines():
        if line.startswith("+++ "):
            cur = diff_path(line)
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line); ln = int(m.group(1)) if m else 0
        elif cur and line.startswith("+") and not line.startswith("+++"):
            out.setdefault(cur, []).append((ln, line[1:])); ln += 1
    return out


def files_with(repo, ref, value):
    """ref の code（試験を除く）で、value と比べている所のあるファイル。"""
    if "." in value and value[0].isupper():
        pat = r"(===|!==|==|!=|\bis\b)\s*" + re.escape(value) + r"\b"
    else:
        v = re.escape(value)
        pat = r"(===|!==|==|!=)\s*[\"']" + v + r"[\"']|[\"']" + v + r"[\"']\s*(===|!==|==|!=)|case\s+[\"']" + v + r"[\"']\s*:"
    try:
        raw = git(repo, "grep", "-l", "-I", "-P", pat, ref, "--")
    except RuntimeError:
        return set()
    files = {row.split(":", 1)[1] if row.startswith(ref + ":") else row for row in raw.splitlines()}
    return {f for f in files if f.endswith(CODE_EXT) and classify(f) == "code"}


def enclosing_fields(text, line):
    """line を含む型・class の欄（名前, 型の文字）を返す。中括弧の深さで囲みを探す近似。"""
    rows = text.splitlines()
    start = None
    for i in range(min(line, len(rows)) - 1, -1, -1):
        if TYPE_HEAD.match(rows[i]):
            start = i; break
    if start is None:
        return []
    if rows[start].rstrip().endswith(":"):  # Python の class は字下げで囲む
        ind, fields = len(rows[start]) - len(rows[start].lstrip()), []
        for j in range(start + 1, len(rows)):
            r = rows[j]
            if r.strip() and len(r) - len(r.lstrip()) <= ind:
                if j + 1 <= line:
                    return []
                break
            m = STATE_FIELD.match(r)
            if m and "(" not in r.split(":")[0] and not r.lstrip().startswith(("def ", "return", "#")):
                fields.append((m.group(1), m.group(2).strip()))
        return fields
    depth, fields = 0, []
    for j in range(start, len(rows)):
        r = rows[j]
        if j > start and depth == 1:
            m = STATE_FIELD.match(r)
            if m and "(" not in r.split(":")[0]:
                fields.append((m.group(1), m.group(2).strip()))
        depth += r.count("{") - r.count("}")
        if j > start and depth <= 0:
            if j + 1 < line:
                return []
            break
    return fields


def one_line_forward(text, line):
    """line で定義した関数が、ほかの関数を1回呼んで返すだけか。"""
    rows = text.splitlines()
    if line < 1 or line > len(rows):
        return None
    head = rows[line - 1]
    m = re.search(r"=>\s*([A-Za-z_$][\w$.]*)\([^()]*\)\s*;?\s*$", head)
    if m and "{" not in head.split("=>", 1)[1]:
        return m.group(1)
    body = []
    if head.rstrip().endswith(":"):  # Python
        ind = len(head) - len(head.lstrip())
        for r in rows[line:]:
            if not r.strip():
                continue
            if len(r) - len(r.lstrip()) <= ind:
                break
            body.append(r.strip())
    elif head.rstrip().endswith("{"):
        depth = 1
        for r in rows[line:]:
            depth += r.count("{") - r.count("}")
            if depth <= 0:
                break
            if r.strip():
                body.append(r.strip())
    if len(body) == 1:
        m = re.match(r"^return\s+(?:await\s+)?([A-Za-z_$][\w$.]*)\([^()]*\)\s*;?$", body[0])
        if m:
            return m.group(1)
    return None


def design_signals(repo, base, head):
    """全体の形が崩れる兆候。拾うだけで指摘にはしない（AI が確かめる）。"""
    rng = f"{base}...{head}"
    out, adds = [], added_lines(repo, rng)
    values = {}
    for f, rows in adds.items():
        if not f.endswith(CODE_EXT) or classify(f) != "code":
            continue
        for ln, text in rows:
            if text.lstrip().startswith(("//", "#", "*")):
                continue
            for m in CMP_STR.finditer(text):
                v = m.group(2) or m.group(4) or m.group(6)
                values.setdefault(v, (f, ln))
            for m in CMP_ENUM.finditer(text):
                values.setdefault(m.group(1), (f, ln))
    for v, (f, ln) in list(values.items())[:30]:
        now, before = files_with(repo, head, v), files_with(repo, base, v)
        if len(now) >= 3 and len(now) > len(before):
            out.append({"kind": "scattered_decision", "file": f, "line": ln, "value": v,
                        "files_before": len(before), "files_now": len(now), "where": sorted(now)[:8]})
    for f, rows in adds.items():
        if not f.endswith(CODE_EXT):
            continue
        try:
            text = git(repo, "show", f"{head}:{f}")
        except RuntimeError:
            continue
        for ln, row in rows:
            m = BOOL_FIELD.match(row)
            if not m:
                continue
            fields = enclosing_fields(text, ln)
            state = [n for n, t in fields if t.startswith("bool") or STATE_NAME.match(n)]
            if len(state) >= 2 and m.group(1) in state:
                out.append({"kind": "sync_flag", "file": f, "line": ln, "field": m.group(1), "state_fields": state[:6]})
    for f, rows in adds.items():
        if not f.endswith(CODE_EXT) or classify(f) != "code":
            continue
        for ln, row in rows:
            m = NEW_STATE.match(row)
            if m:
                out.append({"kind": "new_state", "file": f, "line": ln, "name": m.group(1) or m.group(2), "text": row.strip()[:80]})
    for e in changed_symbols(repo, rng):
        if e["change"] != "added" or not e.get("line"):
            continue
        try:
            text = git(repo, "show", f"{head}:{e['file']}")
        except RuntimeError:
            continue
        callee = one_line_forward(text, e["line"])
        refs = [h for h in grep_refs(repo, head, e["name"]) if f"{h[0]}:{h[1]}" != f"{e['file']}:{e['line']}"
                and not any(rx.match(h[2]) and rx.match(h[2]).group(1) == e["name"] for rx in DEFS)
                and not IMPORT_LINE.match(h[2])]
        if callee and len(refs) == 1:
            out.append({"kind": "forwarding_layer", "file": e["file"], "line": e["line"], "name": e["name"], "calls": callee,
                        "caller": f"{refs[0][0]}:{refs[0][1]}"})
        m = LEGACY.match(e["name"])
        old = m and (m.group("base") or m.group("base2") or m.group("base3"))
        if old and len(old) > 2:
            if m.group("base2"):
                old = old[0].lower() + old[1:]
            hits = [h for h in grep_refs(repo, head, old)
                    if not any(rx.match(h[2]) and rx.match(h[2]).group(1) == old for rx in DEFS)]
            defs = [h for h in grep_refs(repo, head, old) if any(rx.match(h[2]) and rx.match(h[2]).group(1) == old for rx in DEFS)]
            if defs and hits:
                out.append({"kind": "legacy_left", "file": e["file"], "line": e["line"], "name": e["name"], "old": old,
                            "old_def": f"{defs[0][0]}:{defs[0][1]}", "old_callers": len(hits)})
    return out


GUARD_RULES = {
    "ts": ["strict", "noUncheckedIndexedAccess", "no-explicit-any", "no-unsafe-argument", "no-unsafe-assignment",
           "no-unsafe-return", "consistent-type-assertions", "no-non-null-assertion", "ban-ts-comment"],
    "py": ["strict", "disallow_any_expr", "disallow_untyped_defs", "ANN401", "PGH003"],
}


def guard_config(repo, head):
    """repo が型と lint の守りをどこまで機械に任せているか。足りない物をルール案にするため。"""
    try:
        files = tree_files(repo, head)
    except RuntimeError:
        return {}
    names = [f for f in files if f.rsplit("/", 1)[-1] in ("tsconfig.json", "pyproject.toml", "mypy.ini", "setup.cfg", "ruff.toml", ".ruff.toml", "package.json")
             or f.rsplit("/", 1)[-1].startswith(("eslint.config", ".eslintrc"))]
    text = ""
    for f in names[:20]:
        try:
            text += git(repo, "show", f"{head}:{f}") + "\n"
        except RuntimeError:
            pass
    lang = "ts" if any(f.endswith((".ts", ".tsx")) for f in files) else ("py" if any(f.endswith(".py") for f in files) else None)
    if not lang:
        return {}
    found = {}
    for rule in GUARD_RULES[lang]:
        if rule == "strict":
            found[rule] = bool(re.search(r'"strict"\s*:\s*true|^\s*strict\s*=\s*true', text, re.M))
        else:
            found[rule] = rule in text
    found["recommended_preset"] = "configs.recommended" in text or "recommendedTypeChecked" in text or "strictTypeChecked" in text
    found["type_checked_preset"] = "TypeChecked" in text
    if lang == "ts" and found["recommended_preset"]:
        # typescript-eslint の recommended は no-explicit-any と ban-ts-comment を含む
        found["no-explicit-any"] = found["no-explicit-any"] or True
        found["ban-ts-comment"] = found["ban-ts-comment"] or True
    if lang == "ts" and found["type_checked_preset"]:
        for r in ("no-unsafe-argument", "no-unsafe-assignment", "no-unsafe-return"):
            found[r] = True
    return {"lang": lang, "files": names[:20], "found": found}


# マージのあと、どこまで出るか（本番に直に出るか、後に関門があるか）。CI・置き場所の設定・branch の名前から読む
DEPLOY_CMD = re.compile(r"\b(deploy|vercel\b.*--prod|wrangler (?:deploy|publish)|fly deploy|gcloud (?:run|app) deploy|firebase deploy|netlify deploy|"
                        r"serverless deploy|sls deploy|cdk deploy|terraform apply|kubectl (?:apply|rollout|set image)|helm (?:upgrade|install)|"
                        r"eb deploy|aws ecs update-service|aws s3 sync|heroku|gh-pages|npm publish|pnpm publish|twine upload|docker push|"
                        r"cap (?:production )?deploy|capistrano|amplify publish)", re.I)
PROD_ENV = re.compile(r"^\s*(?:environment|name|url)\s*:\s*['\"]?(?:production|prod|prd|live)\b|--prod\b|\bproduction\b", re.I | re.M)
STAGE_ENV = re.compile(r"\b(staging|stage|stg|preview|development|dev|qa|sandbox)\b", re.I)
RELEASE_BRANCH = re.compile(r"^(release|releases|production|prod|prd|live|stable|deploy|master-prod)(/|$)", re.I)
PRE_PROD_BRANCH = {"develop", "development", "dev", "staging", "stage", "stg", "next", "canary", "beta", "qa"}
PLATFORM_FILES = {"vercel.json": "Vercel", "netlify.toml": "Netlify", "render.yaml": "Render", "amplify.yml": "Amplify",
                  "app.json": "Heroku", "railway.json": "Railway", "railway.toml": "Railway"}
RELEASE_TOOLS = (".releaserc", ".releaserc.json", ".releaserc.yml", "release.config.js", "release-please-config.json",
                 ".release-please-manifest.json", ".changeset/config.json", ".goreleaser.yml", ".goreleaser.yaml")
DEPLOY_DOC = re.compile(r"デプロイ|本番|リリース|反映|\bdeploy|\bproduction\b|\brelease\b", re.I)
MERGE_REACHES = ("production", "staging", "none", "unknown")


def workflow_triggers(text):
    """workflow の on: から、push の branches・tags、release、手で動かす、を読む。YAML を解かない近似。"""
    lines = text.splitlines()
    out = {"branches": [], "tags": False, "release": False, "manual": False, "loc": {}}
    in_on, on_ind, key, key_ind = False, 0, None, 0
    for i, raw in enumerate(lines, 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        ind = len(raw) - len(raw.lstrip())
        t = raw.strip()
        m = re.match(r"^['\"]?on['\"]?\s*:\s*(.*)$", t)
        if ind == 0 and m:
            in_on, on_ind = True, ind
            rest = m.group(1)
            if rest:
                for ev in re.findall(r"[\w_]+", rest):
                    if ev == "push":
                        out["branches"].append("*"); out["loc"].setdefault("push", i)
                    elif ev == "release":
                        out["release"] = True; out["loc"].setdefault("release", i)
                    elif ev == "workflow_dispatch":
                        out["manual"] = True
                in_on = False
            continue
        if in_on and ind == 0:
            in_on = False
        if not in_on:
            continue
        km = re.match(r"^([\w-]+)\s*:\s*(.*)$", t)
        if km and ind <= on_ind + 4 and km.group(1) in ("push", "release", "workflow_dispatch", "pull_request", "schedule", "workflow_run"):
            key, key_ind = km.group(1), ind
            if key == "release":
                out["release"] = True; out["loc"].setdefault("release", i)
            elif key == "workflow_dispatch":
                out["manual"] = True
            elif key == "push":
                out["loc"].setdefault("push", i)
                if not km.group(2):
                    out["push_open"] = True
            continue
        if key == "push":
            bm = re.match(r"^(branches|tags)\s*:\s*(.*)$", t)
            if bm:
                sub = bm.group(1)
                inline = re.findall(r"[\w./*-]+", bm.group(2).strip("[]")) if bm.group(2) else []
                if sub == "tags":
                    out["tags"] = True; out["loc"].setdefault("tags", i)
                else:
                    out["branches"] += inline; out["loc"].setdefault("branches", i)
                out["_sub"] = sub
                out.pop("push_open", None)
                continue
            im = re.match(r"^-\s*['\"]?([\w./*-]+)['\"]?", t)
            if im and out.get("_sub") == "branches":
                out["branches"].append(im.group(1))
    if out.pop("push_open", False) and not out["branches"] and not out["tags"]:
        out["branches"].append("*")
    out.pop("_sub", None)
    return out


def deploy_model(repo, base, ruler=None):
    """マージした先（base）が本番に直に出るか。物差しの deploy → CI → base の名前 → 置き場所の設定 → リリースの道具、の順に読む。"""
    ruler = ruler or {}
    name = re.sub(r"^(refs/heads/|refs/remotes/origin/|origin/)", "", base)
    exp = ruler.get("deploy")
    if isinstance(exp, dict) and exp.get("merge_reaches") in MERGE_REACHES:
        return {"merge_reaches": exp["merge_reaches"], "later": exp.get("later"), "source": "ruler",
                "how": exp.get("note") or "物差しの deploy に書かれている", "evidence": [], "doc_hints": []}
    try:
        files = tree_files(repo, base)
    except RuntimeError:
        files = []
    show = lambda f: git(repo, "show", f"{base}:{f}")
    found = []  # (merge_reaches, later, how, evidence)
    for f in files:
        if not re.match(r"^\.github/workflows/[^/]+\.ya?ml$", f):
            continue
        try:
            text = show(f)
        except RuntimeError:
            continue
        # 実際に動かす行（run: や uses: の中）だけを見る。name: deploy のような名前は手がかりにしない
        cmd = next(((i, l.strip()) for i, l in enumerate(text.splitlines(), 1)
                    if DEPLOY_CMD.search(l) and not l.strip().startswith("#")
                    and not re.match(r"^\s*-?\s*(name|environment|description|concurrency|group)\s*:", l)
                    and not re.match(r"^\s*[\w-]+\s*:\s*$", l)), None)
        if not cmd:
            continue
        tr = workflow_triggers(text)
        ev = [{"loc": f"{f}:{cmd[0]}", "text": cmd[1][:80]}]
        for k in ("branches", "tags", "release", "push"):
            if k in tr["loc"]:
                ev.insert(0, {"loc": f"{f}:{tr['loc'][k]}", "text": "on: " + k}); break
        stage = bool(STAGE_ENV.search(text)) and not PROD_ENV.search(text)
        hit = [b for b in tr["branches"] if fnmatch.fnmatch(name, b)]
        if hit:
            found.append(("staging" if stage else "production", None, f"{f} が {name} への push で動き、deploy する", ev))
            continue
        rel = [b for b in tr["branches"] if RELEASE_BRANCH.match(b)]
        if rel:
            found.append(("none", f"{rel[0]} に入れたとき", f"{f} は {rel[0]} への push で deploy する", ev))
        elif tr["tags"]:
            found.append(("none", "tag を打ったとき", f"{f} は tag の push で deploy する", ev))
        elif tr["release"]:
            found.append(("none", "GitHub の release を出したとき", f"{f} は release を出したときに deploy する", ev))
        elif tr["manual"]:
            found.append(("none", "workflow を手で動かしたとき", f"{f} は手で動かす deploy", ev))
    pick = None
    for want in ("production", "staging", "none"):
        pick = next((x for x in found if x[0] == want), None)
        if pick:
            break
    source = "ci" if pick else None
    if not pick and name.lower() in PRE_PROD_BRANCH:
        pick, source = ("staging", None, f"マージ先の {name} は、本番の前の branch の名前", []), "branch"
    if not pick and RELEASE_BRANCH.match(name):
        pick, source = ("production", None, f"マージ先の {name} は、本番の branch の名前", []), "branch"
    if not pick:
        plat = [f for f in files if f in PLATFORM_FILES]
        if plat and name in ("main", "master", "trunk"):
            pick, source = ("production", None, f"{PLATFORM_FILES[plat[0]]}（{plat[0]}）は、既定では {name} を本番に出す（設定で変えられるので確かめる）",
                            [{"loc": f"{plat[0]}:1", "text": plat[0]}]), "platform"
    if not pick:
        tools = [f for f in files if f in RELEASE_TOOLS or f.startswith(".changeset/")]
        if tools:
            pick, source = ("none", "リリースの PR か tag で出すとき", f"リリースの道具（{tools[0]}）がある", [{"loc": f"{tools[0]}:1", "text": tools[0]}]), "tooling"
    try:
        remotes = [r for r in git(repo, "for-each-ref", "--format=%(refname:short)", "refs/remotes").split() if "/" in r]
    except RuntimeError:
        remotes = []
    rel_branches = [r for r in remotes if RELEASE_BRANCH.match(r.split("/", 1)[1]) and r.split("/", 1)[1] != name]
    hints = []
    for f in [x for x in files if x.lower().endswith((".md", ".mdx")) and (x.count("/") == 0 or x.lower().startswith(("docs/", ".github/")))][:40]:
        try:
            for i, l in enumerate(show(f).splitlines(), 1):
                if DEPLOY_DOC.search(l) and len(hints) < 8:
                    hints.append({"loc": f"{f}:{i}", "text": l.strip()[:80]})
        except RuntimeError:
            continue
    if not pick:
        if rel_branches:
            pick, source = ("none", f"{rel_branches[0]} に入れたとき", f"本番らしい branch（{rel_branches[0]}）がある", []), "branch"
        else:
            pick, source = ("unknown", None, "CI・置き場所の設定・branch の名前から読み取れなかった", []), "none"
    return {"merge_reaches": pick[0], "later": pick[1], "how": pick[2], "source": source, "evidence": pick[3],
            "release_branches": rel_branches[:5], "doc_hints": hints}


RULE_NAMES = {"agents.md", "claude.md", "gemini.md", ".cursorrules", ".windsurfrules", ".clinerules", "review.md",
              "contributing.md", "contributing", "architecture.md", "styleguide.md", "style_guide.md", "conventions.md",
              "codeowners", "copilot-instructions.md", "pull_request_template.md", "development.md", "coding_guidelines.md"}
RULE_DIRS = (".cursor/rules/", ".github/instructions/", ".clinerules/", "docs/adr/", "adr/", "docs/decisions/", "decisions/",
             "docs/architecture/", ".github/pull_request_template/")
RULE_WORDS = re.compile(r"必ず|禁止|しない(?:こと)?|してはいけない|しなければ|規約|決まり|ルール|原則|\bmust\b|\bmust not\b|\bnever\b|\balways\b|\bdo not\b|\bdon't\b|\bshould not\b|\bprohibited\b", re.I)
RULES_MAX = 20


def rule_sources(repo, base, changed):
    """repo の置き方に依らず、変えたファイルに効きそうな決まりを集める。近いフォルダの決まりが先。"""
    try:
        files = tree_files(repo, base)
    except RuntimeError:
        return []
    found = {}

    def add(path, kind, lines=None):
        e = found.setdefault(path, {"path": path, "kind": kind, "applies_to": [], "lines": lines or []})
        return e

    for f in files:
        name = f.rsplit("/", 1)[-1].lower()
        low = f.lower()
        if name in RULE_NAMES or name.endswith(".mdc") and low.startswith(".cursor/") or any(low.startswith(d) for d in RULE_DIRS):
            add(f, "rule_file")
    # 文書の中で決まりらしい行（docs と根の Markdown）
    ancestors = {""}
    for c in changed:
        parts = c.split("/")[:-1]
        for i in range(len(parts) + 1):
            ancestors.add("/".join(parts[:i]))
    # コードの無い repo（文書だけの repo）では、Markdown は決まりでなく中身（下書き・記事）なので、
    # 決まりの名前のファイル（上で拾った物）と、変えたファイルの上のフォルダの README.md だけを読む
    docs_only = not any(f.endswith(CODE_EXT) and classify(f) == "code" for f in files)

    def doc_like(f):
        low = f.lower()
        d = f.rsplit("/", 1)[0] if "/" in f else ""
        if docs_only:
            return low.rsplit("/", 1)[-1] == "readme.md" and d in ancestors and f not in changed
        return low.endswith((".md", ".mdx")) and (low.startswith("docs/") or "/docs/" in low or d in ancestors)
    mds = sorted([f for f in files if doc_like(f) and f not in found], key=lambda f: (f.count("/"), f), reverse=True)
    for f in mds[:60]:
        try:
            text = git(repo, "show", f"{base}:{f}")
        except RuntimeError:
            continue
        hits = [i + 1 for i, line in enumerate(text.splitlines()) if RULE_WORDS.search(line)]
        low = f.lower()
        home_dir = (f[: low.find("docs/") - 1] if "/docs/" in "/" + low and not low.startswith("docs/") else (f.rsplit("/", 1)[0] if "/" in f else ""))
        if hits:
            add(f, "doc_rules", hits[:8])
        elif home_dir and home_dir in ancestors:
            # 変えたファイルの近くの文書は、決まりの言葉が無くても読む（決まりは「〜まで」「〜ずに」のようにも書かれるため）
            add(f, "nearby_doc")
    # 当てはまる変えたファイル: 決まりのファイルのフォルダが、変えたファイルの上にあれば当てはまる
    for e in found.values():
        d = e["path"].rsplit("/", 1)[0] if "/" in e["path"] else ""
        if "/docs/" in "/" + e["path"].lower():
            d = e["path"][: e["path"].lower().find("docs/") - 1] if not e["path"].lower().startswith("docs/") else ""
        scoped = bool(d) and not any(d.lower().startswith(x.rstrip("/")) for x in (".github", ".cursor", "docs", "adr", "decisions", ".clinerules"))
        for c in changed:
            if not scoped or c.startswith(d + "/"):
                e["applies_to"].append(c)
        e["scope"] = d if scoped else "repo"
    def rank(e):
        depth = e["scope"].count("/") + 1 if e["scope"] != "repo" else 0
        return (0 if e["kind"] == "rule_file" else 1, -depth, e["path"])
    out = sorted([e for e in found.values() if e["applies_to"]], key=rank)
    return out[:RULES_MAX]


def exemplars(repo, base, changed, per_file=2):
    """書かれていない決まりを見るため、変えたファイルと同じフォルダ・同じ種類の、変えていないファイルを選ぶ。"""
    try:
        files = tree_files(repo, base)
    except RuntimeError:
        return []
    changed_set = set(changed)
    out = []
    for c in changed:
        if not c.endswith(CODE_EXT) or classify(c) == "test":
            continue
        d = c.rsplit("/", 1)[0] if "/" in c else ""
        ext = "." + c.rsplit(".", 1)[-1]
        same = [f for f in files if f not in changed_set and f.endswith(ext) and (f.rsplit("/", 1)[0] if "/" in f else "") == d and classify(f) != "test"]
        if not same and d:
            parent = d.rsplit("/", 1)[0] if "/" in d else ""
            same = [f for f in files if f not in changed_set and f.endswith(ext) and f.startswith(parent + "/" if parent else "") and classify(f) != "test"]
        if same:
            out.append({"file": c, "examples": sorted(same)[:per_file]})
    return out


def load_policies():
    return load_json(ASSETS / "policies.json").get("policies", [])


def policy_signals(repo, base, ruler, history=None):
    """方針ごとの状態を base から見分ける。明示（設定）・断った・見分けた・分からない。判定には明示だけが効く。"""
    try:
        files = tree_files(repo, base)
    except RuntimeError:
        files = []
    cache = {}

    def text(f):
        if f not in cache:
            try:
                cache[f] = git(repo, "show", f"{base}:{f}")
            except RuntimeError:
                cache[f] = ""
        return cache[f]

    pol = ruler.get("policies") or {}
    hist = history or {}
    reviews = int(hist.get("reviews", 0))
    out = []
    for pdef in load_policies():
        pid = pdef["id"]
        if pid in pol.get("decline", []):
            state, why = "declined", "物差しで断っている"
        elif pid in pol.get("enable", []):
            state, why = "explicit", "物差しで採っている"
        else:
            state, why = "unknown", ""
            for sig in pdef["signals"]:
                hits = [f for f in files if any(fnmatch.fnmatch(f.rsplit("/", 1)[-1], g) for g in sig["files"])]
                if hits and (not sig["contains"] or any(c in text(f) for f in hits for c in sig["contains"])):
                    state, why = "detected", "base の " + hits[0] + " に手がかりがある"
                    break
        last = max([x.get("review_no", 0) for x in hist.get("proposals", []) if x.get("policy") == pid] or [None], key=lambda v: v or 0)
        recent = last is not None and reviews - last < 5
        proposable = state == "unknown" and ruler.get("proposals", True) and not recent
        out.append({"id": pid, "name": pdef["name"], "state": state, "why": why, "proposable": proposable,
                    "first_step": pdef["first_step"], "recent_proposal": recent})
    return out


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


# https://host/owner/name、ssh://git@host/owner/name、git@host:owner/name、host:owner/name（@ の無い scp の形）。
# 「C:/x」のような Windows のパスは、ホストを2文字以上・コロンの後を / 以外に限って外す
REMOTE_URL = re.compile(r"^(?:[a-z][a-z0-9+.-]*://(?:[^@/]+@)?[^/]+/|(?:[^@/:]+@)?[^@/:]{2,}:(?!/))(?P<path>.+?)(?:\.git)?/*$", re.I)


def safe_key(s):
    """フォルダ名に使えない字を _ にする。"""
    return re.sub(r"[^\w.-]", "_", s).strip(".") or "_"


def repo_key(repo):
    """結果を置く repo の名前。origin がホストつきの URL（https://github.com/owner/name、git@host:owner/name）なら owner__name。
    origin が手元のパス（/Users/me/dev/name、file:///…）や無いときは、repo のフォルダ名と最初の commit。
    手元のパスの親フォルダ（dev など）を owner とみなして dev__name のような名前を作らないため。"""
    name = None
    try:
        url = git(repo, "remote", "get-url", "origin").strip()
        m = REMOTE_URL.match(url)
        if m and not url.lower().startswith("file:"):
            parts = [p for p in m.group("path").split("/") if p]
            if len(parts) >= 2:
                return "__".join(safe_key(p) for p in parts[-2:])
        name = re.sub(r"\.git$", "", url.rstrip("/\\").replace("\\", "/").rsplit("/", 1)[-1]) or None
    except RuntimeError:
        pass
    if not name:  # worktree でも同じ名前になるよう、作業フォルダでなく .git の置き場所の親を使う
        common = (Path(repo) / git(repo, "rev-parse", "--git-common-dir").strip()).resolve()
        name = Path(common).parent.name if Path(common).name == ".git" else re.sub(r"\.git$", "", Path(common).name)
    root = git(repo, "rev-list", "--max-parents=0", "HEAD").split()[0][:12]
    return f"{safe_key(name)}-{root}"


def branch_of(repo, head="HEAD"):
    name = git(repo, "rev-parse", "--abbrev-ref", head).strip()
    if name == "HEAD":
        name = git(repo, "rev-parse", head).strip()[:12]
    return name


def legacy_repo_key(repo):
    """0.13.0 までの名前の付け方。origin が手元のパスだと、親フォルダを owner とみなして dev__name になった。
    前回の結果を探すときだけ使う（往復の数を、名前の付け方を変えたことで振り出しに戻さないため）。"""
    try:
        url = git(repo, "remote", "get-url", "origin").strip()
    except RuntimeError:
        return None
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    return m.group(1).replace("/", "__") if m else None


def run_file(branch):
    return branch.replace("/", "__") + ".json"


def run_path(repo, branch):
    return HOME / "runs" / repo_key(repo) / run_file(branch)


def compact_run(result):
    """次の回に要る物だけ。PR の印にも、この形で残す。"""
    return {"round": result.get("round", 1),
            "head": result["change"].get("head_sha") or result["change"].get("head"),
            "findings": [{"id": f["id"], "title": f.get("title"), "file": f.get("file"), "line": f.get("line"),
                          "severity": f.get("severity"), "systemic_evidence": f.get("fix", {}).get("systemic_evidence", [])}
                         for f in result.get("findings", [])]}


def previous_from_github(pr):
    """owner/name#12 の PR から、monosashi が残した最後の印を読む。"""
    m = re.match(r"^([\w.-]+/[\w.-]+)#(\d+)$", pr or "")
    if not m:
        return None
    slug, num = m.group(1), m.group(2)
    bodies = []
    for path in (f"repos/{slug}/issues/{num}/comments?per_page=100", f"repos/{slug}/pulls/{num}/reviews?per_page=100"):
        r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
        if r.returncode == 0:
            try:
                bodies += [x.get("body") or "" for x in json.loads(r.stdout)]
            except json.JSONDecodeError:
                pass
    found = None
    for b in bodies:
        for mm in RUNMARK.finditer(b):
            try:
                found = json.loads(mm.group(1))
            except json.JSONDecodeError:
                continue
    return found


def find_previous(repo, head, explicit=None, pr=None):
    """前回の結果を探す。指定 → PR の印 → 手元、の順。見つからなければ1回目。"""
    if explicit:
        r = load_json(explicit)
        return (compact_run(r) if "change" in r else r), f"指定: {explicit}"
    if pr:
        g = previous_from_github(pr)
        if g:
            return g, f"GitHub の PR（{pr}）"
    try:
        branch = branch_of(repo, head)
        paths = [run_path(repo, branch)]
    except RuntimeError:
        return None, None
    old = legacy_repo_key(repo)
    if old and old != repo_key(repo):
        paths.append(HOME / "runs" / old / run_file(branch))
    for path in paths:
        if path.exists():
            r = load_json(path)
            return (compact_run(r) if "change" in r else r), str(path)
    return None, None


def is_ancestor(repo, a, b):
    r = subprocess.run(git_cmd(repo, "merge-base", "--is-ancestor", a, b), env=GIT_ENV, capture_output=True)
    return r.returncode == 0


def resolve_commit(repo, ref):
    """ref を commit の名前にする。手元に無ければ origin から取ってみる（force push で消えた前回の head のため）。"""
    for attempt in range(2):
        r = subprocess.run(git_cmd(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"), env=GIT_ENV, capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.strip(), attempt == 1
        if attempt == 0:
            try:
                subprocess.run(git_cmd(repo, "fetch", "--quiet", "--no-tags", "origin", ref),
                               env=GIT_ENV, capture_output=True, text=True, timeout=30)
            except (subprocess.TimeoutExpired, OSError):
                pass
    return None, False


def own_patch_id(repo, base, head, context=0):
    """base を除いた、この変更だけの差分（merge-base から head まで、文脈 context 行）と、その git patch-id --verbatim。
    返り値は (merge-base, id, 差分が空か, 差分のバイト)。id は失敗したとき None。
    --verbatim なので、空白・字下げ・末尾の改行の違いは別の中身とみなす。
    文脈なし（0）のときは行の位置が id に入らないので、same_placement で別に比べる。"""
    mb = git(repo, "merge-base", base, head).strip()
    # バイトのまま扱う。UTF-8 で読めないバイトを置き換えると、違う中身が同じ id になりうるため
    d = subprocess.run(git_cmd(repo, "diff", f"-U{context}", "--full-index", "--no-color", "--no-ext-diff", "--no-textconv", mb, head, "--"),
                       env=GIT_ENV, capture_output=True)
    if d.returncode:
        raise RuntimeError(f"git diff: {d.stderr.decode('utf-8', 'replace').strip()[:200]}")
    if not d.stdout.strip():
        return mb, None, True, b""
    r = subprocess.run(git_cmd(repo, "patch-id", "--verbatim"), input=d.stdout, env=GIT_ENV, capture_output=True)
    pid = (r.stdout.decode("ascii", "replace").split() or [""])[0] if r.returncode == 0 else ""
    return mb, (pid or None), False, d.stdout


HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_u0(raw):
    """文脈なしの差分を、ファイルごとの {head: 見出しの行, old, new, binary, hunks: [(古い側の開始, 行数, 中身)]} にする。
    見出しから index の行（blob の id は base で変わる）を除く。バイナリは index の行を残す（中身の違いを見るため）。"""
    files, cur = [], None
    for line in raw.split(b"\n"):
        if line.startswith(b"diff --git "):
            cur = {"head": [line], "old": None, "new": None, "binary": False, "hunks": [], "index": None}
            files.append(cur)
        elif cur is None:
            continue
        elif not cur["hunks"] and not line.startswith(b"@@"):
            text = line.decode("utf-8", "replace")
            if line.startswith(b"index "):
                cur["index"] = line
                continue
            if line.startswith(b"--- "):
                cur["old"] = diff_path(text, "a/")
            elif line.startswith(b"+++ "):
                cur["new"] = diff_path(text)
            elif line.startswith(b"Binary files ") or line.startswith(b"GIT binary patch"):
                cur["binary"] = True
            cur["head"].append(line)
        elif line.startswith(b"@@"):
            m = HUNK.match(line)
            a, b = int(m.group(1)), (1 if m.group(2) is None else int(m.group(2)))
            cur["hunks"].append([a, b, []])
        else:
            cur["hunks"][-1][2].append(line)
    for f in files:
        if f["binary"] and f["index"]:
            f["head"].append(f["index"])
    return files


# 置き場所を写すとき、頭と末尾の同じ行を除いた残り（前回と今の行数の和）の上限。
# 超えたら比べずに数える。difflib は同じ行がくり返されるファイルで遅くなる。Python 3.9 で、5,000行は手元の例で約0.6秒、
# レビューの例で約8秒かかった。2,000行なら手元の例で約0.1秒
LINE_MAP_MAX = 2000


def line_map(old, new):
    """old の行番号（1始まり）から、base の変化を経た new の行番号への対応。変えられた・消された行は入らない。
    0（ファイルの頭）と末尾の次（ファイルの終わり）は、いつも対応させる。
    頭と末尾の同じ行はそのまま対応させ、間の残りだけを difflib で比べる。残りが LINE_MAP_MAX を超えたら None。"""
    import difflib
    pre = 0
    while pre < len(old) and pre < len(new) and old[pre] == new[pre]:
        pre += 1
    suf = 0
    while suf < len(old) - pre and suf < len(new) - pre and old[-1 - suf] == new[-1 - suf]:
        suf += 1
    mid_old, mid_new = old[pre:len(old) - suf], new[pre:len(new) - suf]
    if len(mid_old) + len(mid_new) > LINE_MAP_MAX:
        return None
    out = {0: 0, len(old) + 1: len(new) + 1}
    for k in range(pre):
        out[k + 1] = k + 1
    for k in range(suf):
        out[len(old) - k] = len(new) - k
    sm = difflib.SequenceMatcher(None, mid_old, mid_new, autojunk=False)
    for i, j, n in sm.get_matching_blocks():
        for k in range(n):
            out[pre + i + k + 1] = pre + j + k + 1
    return out


def same_placement(repo, prev, cur):
    """base が前回と今で違う回に、文脈なしの差分（parse_u0 の形）の中身も置き場所も同じかを決める。返り値は (同じか, 理由)。
    足した行・消した行は1バイトでも違えば別。置き場所は、行の字面でなく merge-base の版の行番号で比べる。
    前回のまとまりのすぐ上と下の行（前回の merge-base の行）を、base の変化に沿って今の merge-base へ写し、
    今のまとまりがその間にあり、間に挟まる行がすべて base が足した・変えた行のときだけ同じとする。
    写せない行（base が変えた・消した行）は、写せる一番近い行まで広げてから比べる。迷う形は別の中身として数える。"""
    (pmb, praw, _), (cmb, craw, _) = prev, cur
    pf, cf = parse_u0(praw), parse_u0(craw)
    if len(pf) != len(cf):
        return False, "変えたファイルの数が違う"
    cache = {}

    def lines(ref, path):
        if not path:
            return []
        if (ref, path) not in cache:
            r = subprocess.run(git_cmd(repo, "show", f"{ref}:{path}"), env=GIT_ENV, capture_output=True)
            text = r.stdout.split(b"\n") if r.returncode == 0 else []
            if text and text[-1] == b"":
                text = text[:-1]
            cache[(ref, path)] = text
        return cache[(ref, path)]

    for a, b in zip(pf, cf):
        if a["head"] != b["head"] or len(a["hunks"]) != len(b["hunks"]):
            return False, f"{b['new'] or b['old']} の変え方が違う"
        old, new = lines(pmb, a["old"]), lines(cmb, b["old"])
        mp = line_map(old, new)
        if mp is None:
            return False, f"{b['new'] or b['old']} は base が変えた所が大きく（{LINE_MAP_MAX} 行を超える）、置き場所を比べない"
        mapped = set(mp.values())

        def up(i):  # i から上へ、写せる一番近い行（前回の行番号, 今の行番号）
            while i not in mp:
                i -= 1
            return i, mp[i]

        def down(i):  # i から下へ、写せる一番近い行（前回の行番号, 今の行番号）
            while i not in mp:
                i += 1
            return i, mp[i]

        for (pa, pb, pbody), (ca, cb, cbody) in zip(a["hunks"], b["hunks"]):
            if pbody != cbody:
                return False, f"{b['new'] or b['old']} の足した行か消した行が違う"
            # まとまりのすぐ上と下の行（merge-base の版の行番号）
            p_above, p_below = (pa - 1, pa + pb) if pb > 0 else (pa, pa + 1)
            c_above, c_below = (ca - 1, ca + cb) if cb > 0 else (ca, ca + 1)
            (lo_p, lo), (hi_p, hi) = up(p_above), down(p_below)
            if not (lo <= c_above and c_below <= hi):
                return False, f"{b['new'] or b['old']} の {ca} 行目あたりで、行の置き場所が違う"
            # 写せる上の行からの距離か、写せる下の行までの距離のどちらかが前回と同じこと。
            # base が書き換えた行のかたまりの中で、まとまりの位置をずらした push を同じとみなさないため
            if c_above - lo != p_above - lo_p and hi - c_below != hi_p - p_below:
                return False, f"{b['new'] or b['old']} の {ca} 行目あたりで、行の置き場所が違う"
            # 前回の上下の行と今の上下の行の間に挟まるのは、base が足した・変えた行だけ
            between = list(range(lo + 1, c_above + 1)) + list(range(c_below, hi))
            if any(i in mapped for i in between):
                return False, f"{b['new'] or b['old']} の {ca} 行目あたりで、行の置き場所が違う"
    return True, ""


def history_overrides(repo):
    """浅い clone、git replace（refs/replace/）、grafts（info/grafts）があれば、その名前を返す。あれば中身の比べを信じない。"""
    found = []
    try:
        if git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
            found.append("浅い clone（shallow）")
        if git(repo, "for-each-ref", "--count=1", "refs/replace/").strip():
            found.append("refs/replace/")
        gp = git(repo, "rev-parse", "--git-path", "info/grafts").strip()
        gp = gp if os.path.isabs(gp) else os.path.join(str(repo), gp)
        if os.path.exists(gp):
            found.append("info/grafts")
    except RuntimeError:
        found.append("git の設定を読めない")
    return "・".join(found)


def pr_base_sha(pr, fetch=None):
    """PR の base の sha を GitHub から取る。手元の refs/remotes/origin/... は Bot が向け直せるため使わない。"""
    m = re.match(r"^([\w.-]+)/([\w.-]+)#(\d+)$", pr or "")
    if not m:
        return None
    info = (fetch or gh_fetch)(f"repos/{m.group(1)}/{m.group(2)}/pulls/{m.group(3)}") or {}
    sha = (info.get("base") or {}).get("sha")
    return sha if sha and re.fullmatch(r"[0-9a-f]{40}", sha) else None


def decide_round(repo, pr, prev_head, head, fetch=None):
    """往復に数えるかを決める。base は GitHub の PR の base.sha だけを使う。
    取れないとき（--pr が無い、gh が失敗）は、手元の base ブランチは Bot が向け直せるので、比べずに1往復に数える。
    前回と同じ head なら、base も clone の確かめも要らないので、GitHub に聞く前に数えないと決める。
    同じ commit の id は同じ中身を指し、浅い clone や grafts でも変わらない（git replace は GIT_NO_REPLACE_OBJECTS で切ってある）。"""
    same = same_head(repo, prev_head, head)
    if same:
        return {"counted": False, "how": ROUND_HOW, "previous_head": same, "head": same, "base_from": None,
                "note": SAME_HEAD_NOTE}
    gh_base = pr_base_sha(pr, fetch)
    if not gh_base:
        return {"counted": True, "how": ROUND_HOW, "previous_head": prev_head, "head": None, "base_from": None,
                "note": "GitHub の PR の base.sha を取れない（--pr が無いか、gh が失敗した）ので、中身を比べない。1往復に数えた"}
    basis = round_basis(repo, gh_base, prev_head, head)
    basis["base_from"] = "GitHub の PR の base.sha"
    return basis


SAME_HEAD_NOTE = "前回と同じ head。往復に数えない"


def same_head(repo, prev_head, head):
    """前回の head が commit の番号で、今の head と同じ commit を指すなら、その40文字を返す。違う・確かめられないなら None。"""
    if not prev_head or not re.fullmatch(r"[0-9a-f]{7,40}", prev_head):
        return None
    ph, _ = resolve_commit(repo, prev_head)
    cur, _ = resolve_commit(repo, head)
    return ph if ph and ph == cur else None


ROUND_HOW = ("base を除いた差分の git patch-id --verbatim を比べた。base が前回と同じなら head の木の id で決め、"
             "base が変わったなら文脈なしで比べ、行の置き場所は merge-base の行番号を base の変化に沿って写して比べた")


def round_basis(repo, base, prev_head, head):
    """前回の head と今の head の中身が同じかを決め、その根拠を返す。同じなら往復の回数を増やさない。
    確かめられないとき（head が無い、差分や patch-id を作れない）は、いつも1往復に数える。"""
    out = {"counted": True, "how": ROUND_HOW, "previous_head": prev_head, "head": None}
    cur, _ = resolve_commit(repo, head)
    out["head"] = cur
    if not prev_head:
        out["note"] = "前回の結果に head が無いので、中身を比べられない。1往復に数えた"
        return out
    if not re.fullmatch(r"[0-9a-f]{7,40}", prev_head):
        # HEAD やブランチの名前は、今の head を指してしまう。commit の番号のときだけ比べる
        out["note"] = "前回の head が commit の番号でない（save を通していない結果）ので、中身を比べられない。1往復に数えた"
        return out
    ph, fetched = resolve_commit(repo, prev_head)
    if not ph or not cur:
        out["note"] = "前回の head が手元にも origin にも無いので、中身を比べられない。1往復に数えた"
        return out
    out["previous_head"] = ph
    if fetched:
        out["fetched_previous"] = True
    if ph == cur:  # 同じ commit なら、履歴の差し替えがあっても中身は同じ
        out.update({"counted": False, "note": SAME_HEAD_NOTE})
        return out
    tampered = history_overrides(repo)
    if tampered:
        out["note"] = f"手元の clone に履歴を差し替える物（{tampered}）があるので、中身を比べない。1往復に数えた"
        return out
    try:
        pmb, ppid, pempty, praw = own_patch_id(repo, base, ph)
        cmb, cpid, cempty, craw = own_patch_id(repo, base, cur)
        if pmb == cmb:
            # base が変わっていない回は、0.13.0 と同じく文脈3行つきで比べる（文脈なしに緩めるのは base が変わった回だけ）
            pmb, ppid, pempty, praw = own_patch_id(repo, base, ph, 3)
            cmb, cpid, cempty, craw = own_patch_id(repo, base, cur, 3)
    except RuntimeError as e:
        out["note"] = f"差分を作れないので、1往復に数えた（{str(e)[:120]}）"
        return out
    out.update({"previous_base": pmb, "base": cmb, "previous_patch_id": ppid, "patch_id": cpid})
    if pempty and cempty:
        out["note"] = "前回も今も、base を除いた差分が空。base の指し先が疑わしいので、1往復に数えた"
    elif (ppid is None and not pempty) or (cpid is None and not cempty):
        out["note"] = "git patch-id が id を返さなかったので、中身を比べられない。1往復に数えた"
    elif pmb == cmb:
        # merge-base が同じなら、中身が同じことと木が同じことは同じ。文脈3行の patch-id は行番号を見ないので、
        # 上下3行が同じ字面の場所へ動かした push を同じと見なしてしまう。木の id で決める
        try:
            ptree = git(repo, "rev-parse", f"{ph}^{{tree}}").strip()
            ctree = git(repo, "rev-parse", f"{cur}^{{tree}}").strip()
        except RuntimeError:
            ptree, ctree = None, ""
        out.update({"previous_tree": ptree, "tree": ctree})
        if ptree and ptree == ctree:
            out.update({"counted": False, "note": "base が前回と同じで、head の木も同じ。往復に数えない"})
        else:
            out["note"] = "base が前回と同じで、head の木が違う。1往復に数えた"
    elif ppid is not None and ppid == cpid:
        same, why = same_placement(repo, (pmb, praw, ph), (cmb, craw, cur))
        if same:
            out.update({"counted": False, "note": "base を除いた差分と行の置き場所が前回と同じ（rebase や base の取り込みだけ）。往復に数えない"})
        else:
            out["note"] = f"base を除いた差分の行は前回と同じだが、{why}。1往復に数えた"
    else:
        out["note"] = "base を除いた差分が前回と違う。1往復に数えた"
    return out


def numstat_rows(repo, rng, ruler):
    rows = []
    for add, dele, path, binary in numstat(repo, rng):
        rows.append({"path": path, "lines": add + dele, "kind": classify(path), **({"binary": True} if binary else {}),
                     "skip": bool(matches(path, ruler.get("skip_paths", []))),
                     "human": matches(path, ruler.get("human_paths", []))})
    return rows


def load_history(repo):
    try:
        hp = HOME / "history" / (repo_key(repo) + ".json")
    except RuntimeError:
        return {}
    return load_json(hp) if hp.exists() else {}


def cmd_triage(a):
    ruler = load_json(a.ruler) if a.ruler else load_json(ASSETS / "config.default.json")
    rng = f"{a.base}...{a.head}"
    rows = numstat_rows(a.repo, rng, ruler)
    reviewed = [r for r in rows if not r["skip"]]
    lines = sum(r["lines"] for r in reviewed)
    kinds = {r["kind"] for r in reviewed}
    human_hits = [r["path"] for r in reviewed if r["human"]]
    depth, reasons = suggest_depth(len(reviewed), lines, kinds, human_hits, ruler)
    signals = weakening_signals(a.repo, rng)
    guarantees = guarantee_signals(a.repo, rng)
    strong = [g for g in guarantees if g["kind"] in ("type_widened", "escape_hatch", "validation_bypass")]
    if strong and DEPTHS.index(depth) < DEPTHS.index("standard") <= DEPTHS.index(ruler.get("depth", {}).get("max", "deep")):
        depth = "standard"; reasons.append(f"型や検証の守りを弱める兆候があるため、標準まで上げた（{len(strong)}件）")
    dsig = design_signals(a.repo, a.base, a.head)
    dstrong = [x for x in dsig if x["kind"] != "forwarding_layer"]
    if dstrong and DEPTHS.index(depth) < DEPTHS.index("standard") <= DEPTHS.index(ruler.get("depth", {}).get("max", "deep")):
        depth = "standard"; reasons.append(f"全体の形が崩れる兆候があるため、標準まで上げた（{len(dstrong)}件）")
    if signals and DEPTHS.index(depth) < DEPTHS.index("standard") <= DEPTHS.index(ruler.get("depth", {}).get("max", "deep")):
        depth = "standard"; reasons.append(f"守りを弱める兆候があるため、標準まで上げた（{len(signals)}件）")
    deploy = deploy_model(a.repo, a.base, ruler)
    ships = kinds & {"code", "migration", "config", "ci"}
    if deploy["merge_reaches"] == "production" and ships and DEPTHS.index(depth) < DEPTHS.index("standard") <= DEPTHS.index(ruler.get("depth", {}).get("max", "deep")):
        depth = "standard"; reasons.append(f"マージすると本番に出るため、標準まで上げた（{deploy['how']}）")
    commits = git(a.repo, "log", "--format=%h %s", f"{a.base}..{a.head}").splitlines()
    authors = set(git(a.repo, "log", "--format=%ae", f"{a.base}..{a.head}").split())
    rnd = 1
    prev, prev_src = find_previous(a.repo, a.head, a.previous, a.pr)
    since = None
    basis = None
    if prev:
        ph = prev.get("head")
        basis = decide_round(a.repo, a.pr, ph, a.head)
        rnd = int(prev.get("round", 1)) + (1 if basis["counted"] else 0)
        if ph and is_ancestor(a.repo, ph, a.head):
            srows = [r for r in numstat_rows(a.repo, f"{ph}...{a.head}", ruler) if not r["skip"]]
            since = {"range": f"{ph}...{a.head}", "files": len(srows), "lines": sum(r["lines"] for r in srows), "per_file": srows}
            # 2回目以降は、前回からの差分の大きさでコースを選び直す（PR 全体の目的・網羅・同じ原因の場所は毎回見る）
            sdepth, sreasons = suggest_depth(len(srows), since["lines"], {r["kind"] for r in srows},
                                             [r["path"] for r in srows if r["human"]], ruler)
            if DEPTHS.index(sdepth) < DEPTHS.index(depth):
                reasons.append(f"前回からの差分は {since['lines']}行・{since['files']}ファイルなので、{DEPTH_JA[sdepth]}にした")
                depth = sdepth
    reader, reader_why = guess_reader(ruler.get("reader", "auto"), authors, a.me or my_email(a.repo))
    out = {"range": rng, "files": len(reviewed), "lines": lines, "kinds": sorted(kinds),
           "commits": commits, "human_paths_hit": human_hits, "skipped_by_ruler": [r["path"] for r in rows if r["skip"]],
           "round": rnd, "round_basis": basis, "over_round_max": rnd > ruler.get("round_max", 3),
           "suggested_depth": depth, "reasons": reasons,
           "reader": reader, "reader_reason": reader_why, "weakening_signals": signals,
           "guarantee_signals": guarantees, "guard_config": guard_config(a.repo, a.base),
           "policy_signals": policy_signals(a.repo, a.base, ruler, load_history(a.repo)),
           "rule_sources": rule_sources(a.repo, a.base, [r["path"] for r in reviewed]),
           "exemplars": exemplars(a.repo, a.base, [r["path"] for r in reviewed]), "per_file": rows,
           "design_signals": dsig, "deploy": deploy,
           "previous": None if not prev else {
               "source": prev_src, "round": prev.get("round", 1), "head": prev.get("head"),
               "findings": prev.get("findings", []),
               "systemic": [{"finding": f["id"], "loc": e} for f in prev.get("findings", []) for e in (f.get("systemic_evidence") or [])]},
           "since_previous": since}
    print(json.dumps(out, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- index

DEFS = [
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+([A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?(?:class|interface|enum|type)\s+([A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*class\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)"),
    re.compile(r"^\s*type\s+([A-Za-z_]\w*)\s+(?:struct|interface)"),
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:public|private|protected|internal)?\s*(?:static\s+)?(?:suspend\s+)?fun\s+([A-Za-z_]\w*)"),
]
CODE_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".rs", ".kt", ".swift", ".java", ".rb", ".php", ".cs")
REF_MAX = 40


def changed_symbols(repo, rng):
    """差分で足した・変えた・消した定義の名前を拾う。名前で探す近似で、型は解かない。"""
    syms, cur, old, ln = {}, None, None, 0
    for line in git(repo, "diff", "-U0", rng).splitlines():
        if line.startswith("--- "):
            old = diff_path(line, "a/")
        elif line.startswith("+++ "):
            cur = diff_path(line)
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line); ln = int(m.group(1)) if m else 0
            ctx = line.split("@@", 2)[-1].strip()
            if cur and cur.endswith(CODE_EXT) and ctx:
                for rx in DEFS:
                    mm = rx.match(ctx)
                    if mm and len(mm.group(1)) > 2:
                        e = syms.setdefault((mm.group(1), cur), {"name": mm.group(1), "file": cur, "line": None, "added": False, "removed": False, "body": False})
                        e["body"] = True
                        break
        elif line[:1] in "+-" and not line.startswith(("+++", "---")):
            f = cur if line[0] == "+" else (cur or old)
            if f and f.endswith(CODE_EXT):
                for rx in DEFS:
                    m = rx.match(line[1:])
                    if m and len(m.group(1)) > 2:
                        k = (m.group(1), f)
                        e = syms.setdefault(k, {"name": m.group(1), "file": f, "line": ln if line[0] == "+" else None, "added": False, "removed": False, "body": False})
                        e["added" if line[0] == "+" else "removed"] = True
                        if line[0] == "+":
                            e["line"] = ln
                        break
            if line[0] == "+":
                ln += 1
    out = []
    for e in syms.values():
        if e["added"] and e["removed"]:
            e["change"] = "signature"
        elif e["added"]:
            e["change"] = "added"
        elif e["removed"]:
            e["change"] = "removed"
        else:
            e["change"] = "body"
        for k in ("added", "removed", "body"):
            e.pop(k, None)
        out.append(e)
    return out


def grep_refs(repo, ref, name):
    try:
        raw = git(repo, "grep", "-n", "-w", "-I", "-F", name, ref, "--")
    except RuntimeError:
        return []
    hits = []
    for row in raw.splitlines():
        row = row.split(":", 1)[1] if row.startswith(ref + ":") else row
        f, l, text = (row.split(":", 2) + ["", ""])[:3]
        if l.isdigit():
            hits.append((f, int(l), text))
    return hits


def release_ref(repo, base, ruler, deploy=None):
    """本番に出ている物と比べる先。物差しの指定 → マージで本番に出るなら base → 本番の branch → 最後のリリースの tag、の順。"""
    r = ruler.get("released_ref")
    if r:
        try:
            git(repo, "rev-parse", "--verify", r + "^{commit}")
            return r, "物差しの released_ref"
        except RuntimeError:
            return None, f"物差しの released_ref（{r}）が見つからない"
    if deploy and deploy.get("merge_reaches") == "production" and deploy.get("source") in ("ruler", "ci", "branch"):
        return base, "マージで本番に出るので、base が本番"
    if deploy and deploy.get("merge_reaches") == "none" and deploy.get("release_branches"):
        return deploy["release_branches"][0], "本番の branch"
    pat = ruler.get("release_tag_pattern")
    args = ["describe", "--tags", "--abbrev=0"] + (["--match", pat] if pat else []) + [base]
    try:
        return git(repo, *args).strip(), "base から辿れる最後のリリースの tag"
    except RuntimeError:
        return None, "tag も released_ref も無い"


def exists_at(repo, ref, path, name=None):
    try:
        text = git(repo, "show", f"{ref}:{path}")
    except RuntimeError:
        return False
    return True if name is None else re.search(r"\b" + re.escape(name) + r"\b", text) is not None


def build_index(repo, base, head, ruler):
    rng = f"{base}...{head}"
    rel, rel_how = release_ref(repo, base, ruler, deploy_model(repo, base, ruler))
    out = []
    for e in changed_symbols(repo, rng):
        ref = head if e["change"] != "removed" else base
        hits = grep_refs(repo, ref if e["change"] != "removed" else head, e["name"])
        defs, refs = [], []
        for f, l, text in hits:
            if any(rx.match(text) and rx.match(text).group(1) == e["name"] for rx in DEFS):
                defs.append(f"{f}:{l}")
            else:
                refs.append(f"{f}:{l}")
        own = f"{e['file']}:{e['line']}" if e["line"] else None
        e["refs"] = refs[:REF_MAX]; e["refs_total"] = len(refs)
        e["tests"] = sorted({r.rsplit(":", 1)[0] for r in refs if classify(r.rsplit(":", 1)[0]) == "test"})
        e["other_defs"] = [d for d in defs if d != own and not d.startswith(e["file"] + ":")][:10]
        e["released"] = None if rel is None else exists_at(repo, rel, e["file"], e["name"])
        out.append(e)
    files = [path for _, _, path, _ in numstat(repo, rng)]
    file_rel = {f: (None if rel is None else exists_at(repo, rel, f)) for f in files}
    return {"release_ref": rel, "release_how": rel_how, "symbols": out, "files_released": file_rel,
            "note": "名前で探した近似。型や動的な呼び出しは解いていないので、取りこぼしと誤りがありうる"}


def cmd_index(a):
    ruler = load_json(a.ruler) if a.ruler else load_json(ASSETS / "config.default.json")
    print(json.dumps(build_index(a.repo, a.base, a.head, ruler), ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- validate

REQ = {
    "findings": ["id", "question", "severity", "file", "line", "title", "symptom", "cause", "condition", "fix"],
    "human_decisions": ["id", "question", "answer_form", "reason_kind", "reason"],
    "rule_proposals": ["id", "place", "content", "covers"],
}


GH_COMMENT_URL = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+)/(?:pull|issues)/(\d+)#issuecomment-(\d+)$")
# 承認のコメントの1行目。問いの番号・認めたか・head は、この行からだけ読む（結果に Bot が書いた値は使わない）
DECISION_LINE = re.compile(r"^\s*(承認|却下)\s+(H\d+)\s+(\S+)\s*$")
SHA_FULL = re.compile(r"[0-9a-f]{40}")
DECISION_LIKE = re.compile(r"^\s*(承認|却下)\s+H\d+", re.M)
PR_REF = re.compile(r"^([\w.-]+)/([\w.-]+)#(\d+)$")
ANSWER_AT_SLACK = 120  # 写した日時と、GitHub が記録した日時の差として許す秒数
APPROVERS_FILE = ".monosashi/config.json"
# 会話の道具（チャット、Bot の会話欄など）での答え。validate から取りに行けないので、判定は変えない。orca は 0.13.0 までの名前
CHAT_KINDS = ("chat", "orca")
BOT_SIGNS = ("Generated with [Claude Code]", "<!-- monosashi", "Co-Authored-By: Claude")


def answered(result):
    """人が認めた（approved: true）答えで、validate が出どころを取りに行って確かめた（verification.ok）物の、問いの id。"""
    return {x.get("decision") for x in result.get("human_answers") or []
            if isinstance(x, dict) and x.get("approved") is True and (x.get("verification") or {}).get("ok") is True}


def waiting(result):
    """答えを待つ問いのうち、まだ確かめた人の答えでそろっていない物。判定と表示は、これで「待つ」を決める。"""
    done = answered(result)
    return [h for h in result.get("human_decisions", []) if h.get("blocking") and h.get("id") not in done]


def parse_time(s):
    try:
        t = datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def check_human_answers(result):
    """人の答え（human_answers）の形を確かめる。中身が本当に人の答えかは verify_answers が出どころを取りに行って確かめる。"""
    errs = []
    ans = result.get("human_answers")
    if ans is None:
        return errs
    if not isinstance(ans, list):
        return ["human_answers は配列で書いてください"]
    blocking = {h.get("id") for h in result.get("human_decisions", []) if h.get("blocking")}
    seen, urls = set(), set()
    for i, x in enumerate(ans):
        name = f"human_answers[{i}]"
        if not isinstance(x, dict):
            errs.append(f"{name}: {{decision, approved, by, at, text, head, question, source}} の形で書いてください")
            continue
        for k in ("decision", "by", "at", "text", "head", "question"):
            if not isinstance(x.get(k), str) or not x[k].strip():
                errs.append(f"{name} に {k} がありません")
        if not isinstance(x.get("approved"), bool):
            errs.append(f"{name}: approved（人が認めたか）を true か false で書いてください")
        d = x.get("decision")
        if d and d not in blocking:
            errs.append(f"{name}: decision（{d}）が、答えを待つ問い（blocking が true の human_decisions）のどれとも対応しません")
        if d in seen:
            errs.append(f"{name}: {d} への答えが2つあります。最後の答えだけを書いてください")
        seen.add(d)
        if isinstance(x.get("at"), str) and x["at"].strip() and not parse_time(x["at"]):
            errs.append(f"{name}: at は時差つきの日時（ISO 8601。例 2026-12-09T10:00:00+09:00）で書いてください")
        src = x.get("source")
        if not isinstance(src, dict) or not src:
            errs.append(f"{name}: source（答えの出どころ）がありません。人が書いた場所を、PR のコメントの URL か、会話の道具の item と event で書いてください")
            continue
        kind = src.get("kind")
        if kind in CHAT_KINDS:
            for k in ("item", "event"):
                if not str(src.get(k) or "").strip():
                    errs.append(f"{name}: source.kind が {kind} なら、source.{k}（番号）を書いてください")
        elif kind == "github":
            url = str(src.get("url") or "")
            if not GH_COMMENT_URL.match(url):
                errs.append(f"{name}: source.url は PR の会話欄のコメントの URL（https://github.com/owner/name/pull/12#issuecomment-123）で書いてください。"
                            "review と行コメントは出どころにしません（GitHub App が書いたかを確かめる欄が無いため）")
            elif url in urls:
                errs.append(f"{name}: 同じコメント（{url}）を2つの答えに使っています。1つのコメントは1つの問いへの答えです")
            urls.add(url)
        else:
            errs.append(f"{name}: source.kind は github か chat のどちらか")
    return errs


def gh_fetch(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def same_sha(a, b):
    """承認の行の sha が、PR の今の head と40文字すべて同じか。頭だけの一致は認めない（頭がそろう commit を作れるため）。"""
    a, b = (a or "").lower(), (b or "").lower()
    return bool(SHA_FULL.fullmatch(a)) and a == b


def pr_context(owner, name, num, fetch=gh_fetch):
    """確かめに使う PR の事実を、GitHub からだけ取る。結果の JSON や --triage のファイルは使わない（Bot が書けるため）。
    返り値は {head, base, default_branch, approvers, how} か {error}。"""
    pr = fetch(f"repos/{owner}/{name}/pulls/{num}")
    head = ((pr or {}).get("head") or {}).get("sha")
    base = ((pr or {}).get("base") or {}).get("ref")
    if not head or not base or not re.fullmatch(r"[0-9a-f]{40}", head):
        return {"error": "PR の head と base を GitHub から取れない"}
    repo = fetch(f"repos/{owner}/{name}")
    default = (repo or {}).get("default_branch")
    if not default:
        return {"error": "repo の default_branch を GitHub から取れない"}
    if base != default:
        return {"error": f"PR の base（{base}）が default_branch（{default}）でない。認める人の一覧を書き換えたブランチへ向け直せるため、承認しない"}
    f = fetch(f"repos/{owner}/{name}/contents/{APPROVERS_FILE}?ref={default}")
    how = f"default_branch（{default}）の {APPROVERS_FILE}"
    ctx = {"head": head, "base": base, "default_branch": default, "how": how, "approvers": []}
    if not f or not f.get("content"):
        ctx["error"] = f"{how} が無い"
        return ctx
    try:
        cfg = json.loads(base64.b64decode(f["content"]).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        ctx["error"] = f"{how} を JSON として読めない"
        return ctx
    names = cfg.get("human_approvers") if isinstance(cfg, dict) else None
    if not isinstance(names, list) or not names:
        ctx["error"] = f"{how} に human_approvers が無い"
        return ctx
    ctx["approvers"] = [str(n).lower() for n in names]
    return ctx


def verify_answer(x, result, target, ctx, fetch=gh_fetch, used=None):
    """1つの答えを、PR の会話欄のコメントを取りに行って確かめる。返り値は {"ok", "why", "checked"}。
    問いの番号・認めたか・head は、コメントの1行目「承認 H1 <sha>」（認めないなら「却下 H1 <sha>」）からだけ読む。
    今の head・認める人は、GitHub から取った ctx だけを使う。sha は今の head と40文字すべて同じときだけ認める。
    前の head への承認は、中身が同じ rebase でも引き継がない。中身が同じかを手元の clone で計算すると、
    Bot が clone（refs/remotes や git replace）を書き換えて、中身を変えた push に前の承認を通せるため。
    確かめられない物（会話の道具での答え、PR が分からない、gh が使えないなど）は ok: false で、問いは待つまま残る。"""
    checked = []

    def no(why):
        return {"ok": False, "why": why, "checked": checked}

    src = x.get("source") or {}
    if src.get("kind") != "github":
        return no("会話の道具での答えは validate から取りに行けないので、確かめられない。PR のコメントで答えてもらう")
    pm = PR_REF.match(target or "")
    if not pm:
        return no("どの PR のレビューか分からない（validate --pr owner/name#12 か change.pr）")
    m = GH_COMMENT_URL.match(src.get("url") or "")
    if not m:
        return no("source.url が PR の会話欄のコメントの URL でない（review と行コメントは出どころにしない）")
    owner, name, num, cid = m.groups()
    if (owner.lower(), name.lower(), num) != (pm.group(1).lower(), pm.group(2).lower(), pm.group(3)):
        return no(f"source.url が、このレビューの PR（{target}）のコメントでない")
    checked.append("URL がこの PR のもの")
    if ctx.get("error"):
        return no(f"人の答えを確かめられない（{ctx['error']}）")
    how = ctx["how"]
    by = str(x.get("by") or "").strip()
    if by.lower() not in ctx["approvers"]:
        return no(f"by（{by}）が、{how} の human_approvers にいない")
    checked.append(f"by が {how} の human_approvers にいる")
    c = fetch(f"repos/{owner}/{name}/issues/comments/{cid}")
    if not c:
        return no("GitHub からコメントを取れない（gh が使えない、消された、番号が違う）")
    if not str(c.get("issue_url", "")).rstrip("/").endswith(f"/issues/{num}"):
        return no("コメントが、URL の PR のものでない")
    user = c.get("user") or {}
    if str(user.get("login", "")).lower() != by.lower():
        return no(f"コメントを書いた人（{user.get('login')}）が by と違う")
    if user.get("type") != "User" or c.get("performed_via_github_app"):
        return no("コメントが Bot か GitHub App から書かれている")
    checked.append("書いた人が by と同じで、type が User、GitHub App を通していない")
    body = (c.get("body") or "").replace("\r\n", "\n")
    if (x.get("text") or "").replace("\r\n", "\n").strip() != body.strip():
        return no("text が、コメントの本文全体と一致しない（一部だけを写さない）")
    if any(sign in body for sign in BOT_SIGNS):
        return no("コメントに、AI が書いた印（Generated with Claude Code など）がある")
    checked.append("text がコメントの本文全体と一致する")
    first, _, rest = body.strip().partition("\n")
    lm = DECISION_LINE.match(first)
    if not lm:
        return no("コメントの1行目が「承認 H1 <head の sha 40文字>」か「却下 H1 <sha>」の形でない")
    if DECISION_LIKE.search(rest):
        return no("2行目より後にも承認・却下の行がある。1つのコメントには1つの答えだけを書く")
    verb, qid, sha = lm.groups()
    approved = verb == "承認"
    if qid != x.get("decision"):
        return no(f"コメントは {qid} への答えで、decision（{x.get('decision')}）と違う")
    if approved is not x.get("approved"):
        return no(f"コメントは「{verb}」で、approved（{x.get('approved')}）と違う")
    checked.append(f"1行目が「{verb} {qid} <sha>」")
    q = {h.get("id"): h for h in result.get("human_decisions", [])}.get(qid) or {}
    if (x.get("question") or "").strip() != (q.get("question") or "").strip():
        return no("question が、今回の問いの原文と違う（前の回や別の問いへの答え）")
    if not SHA_FULL.fullmatch(sha.lower()):
        return no(f"1行目の sha（{sha}）が40文字でない。PR の今の head の sha を40文字すべて書いてもらう")
    if (x.get("head") or "").lower() != sha.lower():
        return no("head が、コメントの1行目の sha と違う")
    if not same_sha(sha, ctx["head"]):
        return no(f"1行目の sha（{sha[:12]}…）が、GitHub の PR の今の head と違う（前の回の答え。rebase だけでも、今の head でもう一度答えてもらう）")
    checked.append("1行目の sha が、GitHub の PR の今の head と40文字すべて同じ")
    ct, at = parse_time(c.get("created_at")), parse_time(x.get("at"))
    if not ct or not at or abs((ct - at).total_seconds()) > ANSWER_AT_SLACK:
        return no(f"at（{x.get('at')}）が、GitHub の記録（{c.get('created_at')}）と合わない")
    checked.append("at が GitHub の記録と合う")
    if used is not None:
        if cid in used:
            return no("同じコメントを、ほかの問いへの答えにも使っている")
        used.add(cid)
    return {"ok": True, "approved": approved, "why": "", "checked": checked,
            "limit": "その人のトークン（PAT や gh などの OAuth）を持つ道具の投稿と、その人の手の投稿は区別できない"}


def verify_answers(result, ruler=None, pr=None, repo=None, fetch=None):
    """すべての答えを確かめ、verification を書き直す。結果のファイルに書かれていた verification は信じない。
    ruler・結果の round_basis と change.head_sha・--triage のファイル・手元の clone（repo）は使わない。
    今の head と認める人は GitHub から取る。repo は呼び出しの形を変えないために受け取るだけ。"""
    fetch = fetch or gh_fetch
    target = pr or (result.get("change") or {}).get("pr")
    ctx = None
    used = set()
    for x in result.get("human_answers") or []:
        if isinstance(x, dict):
            x.pop("verification", None)
            try:
                if ctx is None and (x.get("source") or {}).get("kind") == "github":
                    pm = PR_REF.match(target or "")
                    ctx = pr_context(*pm.groups(), fetch=fetch) if pm else {"error": "どの PR のレビューか分からない"}
                x["verification"] = verify_answer(x, result, target, ctx or {}, fetch, used)
            except Exception as e:  # 形の崩れた答えは check_human_answers が落とす。ここでは待つまま残す
                x["verification"] = {"ok": False, "why": f"確かめる途中で失敗した（{type(e).__name__}）", "checked": []}
    return result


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
        if f.get("verified_by"):
            errs.append(f"{f.get('id')}: verified_by は 0.11.0 でなくなりました。proof（claim・loc・level・run）に書いてください")
        if f.get("severity") == "must_fix" and not f.get("proof"):
            errs.append(f"{f.get('id')}: マージ前に直す指摘には proof（何をどこまで確かめたか。段3以上）を書いてください")
        elif f.get("proof"):
            errs += check_claim(f["proof"], f"{f.get('id')}.proof", 3 if f.get("severity") == "must_fix" else 2)
        if f.get("kind") in ("second_source", "second_owner") and f.get("severity") == "must_fix" and len((f.get("proof") or {}).get("loc") or []) < 2:
            errs.append(f"{f.get('id')}: 出どころや持ち主が2つになったと言うなら、proof.loc に2つの場所を書いてください")
        if f.get("compat") not in (None, "released", "unreleased", "unknown"):
            errs.append(f"{f.get('id')}: compat は released・unreleased・unknown のどれか")
        if f.get("severity") == "must_fix" and not f.get("impact"):
            errs.append(f"{f.get('id')}: マージ前に直す指摘には impact（利用者やチームに何が起きるか）を書いてください")
        if f.get("fix", {}).get("systemic") and not f["fix"].get("systemic_evidence"):
            warns.append(f"{f.get('id')}: 全体の直しに、同じ原因を持つほかの場所（systemic_evidence）がありません")
    for h in result["human_decisions"]:
        if h.get("reason_kind") not in REASON_JA:
            errs.append(f"{h.get('id')}: reason_kind が分類にありません")
        if h.get("answer_form") == "choice" and not h.get("choices"):
            errs.append(f"{h.get('id')}: 選択肢（choices）がありません")
        if h.get("blocking") and not h.get("material"):
            errs.append(f"{h.get('id')}: 答えを待つ問いには material（判断の材料。file:line や仕様の箇所）を書いてください")
        if not isinstance(h.get("blocking"), bool):
            errs.append(f"{h.get('id')}: blocking（答えが出るまでマージを待つか）を true か false で書いてください")
        elif h.get("reason_kind") in ("human_required_path", "not_converging") and not h["blocking"]:
            errs.append(f"{h.get('id')}: {REASON_JA[h['reason_kind']]}の項目は、blocking を true にします")
    nits = sum(f.get("severity") == "nit" for f in result["findings"])
    if nits > ruler.get("nit_max", 5):
        errs.append(f"小さな改善が {nits} 件あり、上限 {ruler.get('nit_max')} を超えています")
    if triage and triage.get("human_paths_hit") and not any(h.get("reason_kind") == "human_required_path" for h in result["human_decisions"]):
        errs.append("人が見ると決めた場所に触れたのに、その理由で人に渡す項目がありません: " + ", ".join(triage["human_paths_hit"]))
    errs += check_human_answers(result)
    if triage and isinstance(triage.get("round"), int) and isinstance(result.get("round"), int) and result["round"] != triage["round"]:
        errs.append(f"round（{result['round']}）が triage の round（{triage['round']}）と違います。triage の値を写してください")
    errs += check_course(result["triage"], triage)
    errs += check_coverage(result, ruler, triage)
    errs += check_previous(result, triage)
    if triage and triage.get("over_round_max") and not any(h.get("reason_kind") == "not_converging" for h in result["human_decisions"]):
        errs.append("往復の上限を超えています。個々の指摘をやめ、「やり方を考え直す」を not_converging の項目として1つ返してください")
    errs += check_policy_proposals(result, ruler, triage)
    errs += check_rules_read(result, triage)
    errs += check_no_finding_evidence(result, ruler)
    errs += check_design(result, triage)
    errs += check_deploy(result, triage)
    for r in result["rule_proposals"]:
        ex = r.get("examples") or {}
        if not ex.get("hit") or not ex.get("safe"):
            errs.append(f"{r.get('id')}: ルール案に examples.hit（止まる変更の例）と examples.safe（止まってはいけない変更の例）を書いてください")
    if result.get("reader") not in (None, *READERS):
        errs.append("reader は author・reviewer・outsider のどれか")
    errs += check_text(result)
    return errs, warns


LOC_RE = re.compile(r"[\w./@-]+\.\w+:\d+")
RUN_RE = re.compile(r"動かし|実行し|試験.*通|テスト.*通|tsc|lint|npm test|pytest|node --test")


def check_rules_read(result, triage):
    """集めた決まりを、すべて読んだか当てはまらないかに振り分けたか。"""
    errs = []
    for r in result.get("rules_read", []):
        for k in ("applied", "note"):
            if k in r and not isinstance(r[k], str):
                errs.append(f"rules_read（{r.get('path')}）: {k} は1つの文字列で書いてください（リストにしない）")
    srcs = (triage or {}).get("rule_sources") or []
    if not srcs:
        return errs
    got = {r.get("path"): r for r in result.get("rules_read", [])}
    lack = [x["path"] for x in srcs if x["path"] not in got]
    if lack:
        errs.append("集めた決まりを、rules_read に status（read か not_applicable）つきで書いてください: " + ", ".join(lack[:8]) + ("…" if len(lack) > 8 else ""))
    for path, r in got.items():
        if r.get("status") not in ("read", "not_applicable"):
            errs.append(f"rules_read（{path}）: status は read か not_applicable")
        elif r["status"] == "not_applicable" and not r.get("note"):
            errs.append(f"rules_read（{path}）: 当てはまらないなら、note にその理由を書いてください")
    return errs


def check_claim(c, name, min_level=2):
    """根拠の形はどこでも同じ: 何を言うか（claim）、どこを見たか（loc）、確かさの段（level）、動かしたもの（run）。"""
    if not isinstance(c, dict):
        return [f"{name}: 根拠は {{claim, loc, level, run}} の形で書いてください"]
    errs = []
    if not c.get("claim"):
        errs.append(f"{name}: claim（何を確かめたか）がありません")
    lv = c.get("level")
    if not isinstance(lv, int) or not 1 <= lv <= 5:
        return errs + [f"{name}: level は1〜5の整数（2 行を示した、3 道筋をたどった、4 動かした、5 アプリで再現した）"]
    if lv < 2:
        return errs + [f"{name}: 言っただけ（段1）は根拠になりません。file:line を示すか、動かして確かめてください"]
    locs = c.get("loc") or []
    if not isinstance(locs, list) or not locs or not all(isinstance(x, str) and LOC_RE.fullmatch(x.strip()) for x in locs):
        errs.append(f"{name}: loc に file:line を1つ以上、リストで書いてください")
    elif lv >= 3 and len(locs) < 2:
        errs.append(f"{name}: 道筋をたどった（段3）なら、たどった場所を2つ以上 loc に書いてください")
    if lv >= 4 and not c.get("run"):
        errs.append(f"{name}: 段{lv}なら、run に動かしたもの（試験の名前か確かめのスクリプト）と結果を書いてください")
    if lv < min_level:
        errs.append(f"{name}: ここでは段{min_level}以上の根拠が要ります（今は段{lv}）")
    return errs


def claims_of(result):
    """結果の中の根拠を、(名前, 根拠) で返す。"""
    for f in result.get("findings", []):
        if isinstance(f.get("proof"), dict):
            yield f"{f.get('id')}.proof", f["proof"]
    if isinstance(result.get("key_fact"), dict):
        yield "key_fact", result["key_fact"]
    for i, r in enumerate(result.get("pass_reasons") or []):
        yield f"pass_reasons[{i}]", r
    for i, x in enumerate(result.get("suspicions") or []):
        if isinstance(x.get("proof"), dict):
            yield f"suspicions[{i}].proof", x["proof"]
    for part in ("owners", "decisions", "boundaries"):
        for i, r in enumerate(((result.get("design") or {}).get("map") or {}).get(part) or []):
            yield f"design.map.{part}[{i}]", r


def check_no_finding_evidence(result, ruler):
    """止める指摘が無いときは、疑った点と、マージしてよい理由に根拠を書かせる。「ほんとに？」に答えられるように。"""
    errs = []
    for i, r in enumerate(result.get("pass_reasons") or []):
        errs += check_claim(r, f"pass_reasons[{i}]")
    blocks = set(ruler.get("block_on", ["must_fix"]))
    if any(f.get("severity") in blocks for f in result.get("findings", [])):
        return errs
    depth = result.get("triage", {}).get("depth")
    need = 1 if depth in ("skip", "light") else 2
    sus = result.get("suspicions") or []
    if depth != "skip" and len(sus) < need:
        errs.append(f"止める指摘がありません。suspicions（疑ったが問題なしとした点）を{need}つ以上、what・why_ok・proof つきで書いてください")
    for i, x in enumerate(sus):
        if not x.get("what") or not x.get("why_ok"):
            errs.append(f"suspicions[{i}] に what（何を疑ったか）と why_ok（なぜ問題ないか）を書いてください")
        errs += check_claim(x.get("proof"), f"suspicions[{i}].proof")
    passing = not waiting(result)
    if passing and depth != "skip":
        if not result.get("key_fact"):
            errs.append("マージしてよい判定になります。key_fact（安全と言える決め手の事実を1つ。どの段まで確かめたか）を書いてください")
        else:
            errs += check_claim(result["key_fact"], "key_fact")
            if not result["key_fact"].get("impact") or not result["key_fact"].get("why_ok"):
                errs.append("key_fact に impact（本番で何が変わり、何が変わらないか。本番に出ていない物ならそう書く）と、why_ok（それで問題ないと言える理由）を書いてください")
    return errs


DEPLOY_JA = {"production": "マージすると本番に出る", "staging": "マージすると本番の前の環境に出る",
             "none": "マージしても本番には出ない", "unknown": "マージのあと本番に出るかは分からない"}


def check_deploy(result, triage):
    """マージのあと本番に出るかを書かせる。出し方で、マージの判断の慎重さが変わるため（2026-12-13 本人の指摘）。"""
    errs = []
    depth = result.get("triage", {}).get("depth")
    if depth == "skip" or (not result.get("deploy") and "deploy" not in (triage or {})):
        return errs  # triage を渡さない使い方（1.0.0 まで）は、これまでどおり通す
    d = result.get("deploy")
    if not isinstance(d, dict) or d.get("merge_reaches") not in MERGE_REACHES or not d.get("how"):
        return ["deploy に merge_reaches（production・staging・none・unknown）と how（マージのあと、いつ・どうやって本番に出るかを1文）を書いてください。"
                "triage の deploy が手がかり。分からなければ README・CI・docs を読み、それでも分からなければ unknown"]
    t = (triage or {}).get("deploy") or {}
    if t.get("source") in ("ruler", "ci") and t.get("merge_reaches") != d["merge_reaches"] and not d.get("override_reason"):
        errs.append(f"deploy.merge_reaches が、triage の読み（{t['merge_reaches']}: {t.get('how', '')}）と違います。違うと言うなら override_reason に根拠（file:line）を書いてください")
    if t.get("merge_reaches") == "unknown" and d["merge_reaches"] != "unknown" and not d.get("loc"):
        errs.append("triage では出し方が分からなかったのに、deploy に答えを書いています。読んだ場所を deploy.loc（file:line のリスト）に書いてください")
    for x in d.get("loc") or []:
        if not isinstance(x, str) or not LOC_RE.fullmatch(x.strip()):
            errs.append(f"deploy.loc は file:line のリスト: {x}")
    k = result.get("key_fact") or {}
    passing = not any(f.get("severity") == "must_fix" for f in result.get("findings", [])) and not waiting(result)
    if passing and d["merge_reaches"] == "production" and isinstance(k, dict) and isinstance(k.get("level"), int) and k["level"] < 3:
        errs.append("マージすると本番に出ます。安全の決め手（key_fact）は、道筋をたどる（段3）か動かして確かめる（段4）まで確かめてください")
    return errs


def check_design(result, triage):
    """全体の形: 兆候をすべて振り分けたか。標準とフルでは、地図と「最初から作るなら」を書いたか。"""
    errs = []
    depth = result.get("triage", {}).get("depth")
    if depth == "skip":
        return errs
    d = result.get("design") or {}
    sigs = (triage or {}).get("design_signals") or []
    got = {x.get("loc"): x for x in d.get("signals_checked") or []}
    lack = [f"{x['file']}:{x['line']}" for x in sigs if f"{x['file']}:{x['line']}" not in got]
    if lack:
        errs.append("全体の形の兆候を、design.signals_checked に status（issue か ok）と note つきで振り分けてください: " + ", ".join(lack[:8]))
    for loc_, x in got.items():
        if x.get("status") not in ("issue", "ok") or not x.get("note"):
            errs.append(f"design.signals_checked（{loc_}）: status は issue か ok。note に確かめたことを書いてください")
    if depth not in ("standard", "deep"):
        return errs
    if not d.get("summary"):
        errs.append("design.summary（全体の形の見立て。1〜3行）を書いてください")
    mp = d.get("map") or {}
    rows = [r for part in ("owners", "decisions", "boundaries") for r in (mp.get(part) or [])]
    if not rows:
        errs.append("design.map に、owners（状態の持ち主）・decisions（判断の場所）・boundaries（外のデータを確かめる所）のどれかを1行以上書いてください")
    fs = d.get("from_scratch")
    if not isinstance(fs, dict) or not isinstance(fs.get("same"), bool):
        errs.append("design.from_scratch に same（最初から作っても今の形か: true か false）を書いてください")
    elif not fs["same"] and not (fs.get("shape") and re.search(r"\d", fs.get("reduces") or "")):
        errs.append("最初から作るなら違う形だと言うなら、from_scratch に shape（その形）と reduces（減る分岐や状態の数。例: 判断 3か所→1か所）を書いてください")
    for name, c in claims_of({"design": d}):
        errs += check_claim(c, name)
    return errs


def check_policy_proposals(result, ruler, triage):
    """取り入れの提案は、差分で効いた場所つきで1件まで。断った方針、採っている方針、間を空けている方針は出さない。"""
    errs = []
    props = [r for r in result.get("rule_proposals", []) if r.get("policy")]
    if not props:
        return errs
    if not ruler.get("proposals", True):
        errs.append("この物差し（型）では、取り入れの提案（policy つきのルール案）を出しません")
    if len(props) > 1:
        errs.append(f"取り入れの提案は1回に1件までです（{len(props)}件ある）")
    sig = {x["id"]: x for x in (triage or {}).get("policy_signals", [])}
    for r in props:
        if not r.get("diff_loc"):
            errs.append(f"{r.get('id')}: 取り入れの提案には diff_loc（今回の差分で効いたはずの file:line）を書いてください")
        s = sig.get(r["policy"])
        if sig and not s:
            errs.append(f"{r.get('id')}: 知らない方針です（{r['policy']}）")
        elif s and not s["proposable"]:
            why = {"declined": "断られている", "explicit": "もう採っている", "detected": "もう採っているように見える"}.get(s["state"], "前の提案から5回たっていない")
            errs.append(f"{r.get('id')}: この方針は提案しません（{why}）")
    return errs


def check_previous(result, triage):
    """前回の指摘と、同じ原因の場所を、すべて「直った／残っている」に振り分けたか。2回目以降は全体の見立てを書いたか。"""
    errs = []
    prev = (triage or {}).get("previous")
    if not prev:
        return errs
    if not result.get("overview"):
        errs.append("2回目以降のレビューです。overview（PR 全体が目的にまだ合っているか、直し方が場当たりでないかの見立て）を1〜3行で書いてください")
    ids = {f["id"] for f in prev.get("findings", [])}
    pv = result.get("previous") or {}
    res, car = set(pv.get("resolved", [])), set(pv.get("carried_over", []))
    unknown = sorted((res | car) - ids)
    if unknown:
        errs.append("previous に、前回の結果に無い番号があります: " + ", ".join(unknown))
    need = {f["id"] for f in prev.get("findings", []) if f.get("severity") in ("must_fix", "should_fix")}
    missing = sorted(need - res - car)
    if missing:
        errs.append("前回の指摘を、resolved（直った）か carried_over（残っている）に入れてください: " + ", ".join(missing))
    got = {(x.get("finding"), x.get("loc")) for x in pv.get("systemic", []) if x.get("status") in ("fixed", "remaining")}
    lack = [f"{x['finding']} の {x['loc']}" for x in prev.get("systemic", []) if (x["finding"], x["loc"]) not in got]
    if lack:
        errs.append("前回の同じ原因の場所を、previous.systemic に status（fixed か remaining）つきで書いてください。言われた所だけ直していないかを確かめるため: " + "、".join(lack))
    return errs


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


def check_coverage(result, ruler, triage):
    """変えたファイルをすべて、何で確かめたかと一緒に書かせる。問題なしには理由を書かせる。"""
    errs = []
    cov = result.get("coverage")
    if not cov:
        return ["coverage（確かめた範囲。変えたファイルごとに、確かめたことと結果）を書いてください"]
    for i, c in enumerate(cov):
        if not c.get("file") or not c.get("checked"):
            errs.append(f"coverage[{i}] に file と checked（確かめたこと）を書いてください")
        if c.get("result") not in COVER:
            errs.append(f"coverage[{i}]: result は issue・ok・partial・skipped・carried のどれか")
        elif c["result"] != "issue" and not c.get("note"):
            errs.append(f"coverage[{i}]（{c.get('file')}）: {COVER[c['result']]}なら、note にその理由を書いてください")
    if triage and triage.get("per_file"):
        listed = {c.get("file") for c in cov}
        missing = [r["path"] for r in triage["per_file"] if not r.get("skip") and r["path"] not in listed]
        if missing:
            errs.append("確かめた範囲（coverage）に無い、変えたファイルがあります: " + ", ".join(missing[:10]) + ("…" if len(missing) > 10 else ""))
    idx = (triage or {}).get("index")
    if idx and result.get("triage", {}).get("depth") in ("standard", "deep"):
        need = {}
        for e in idx.get("symbols", []):
            if e.get("refs_total"):
                need[e["file"]] = need.get(e["file"], 0) + e["refs_total"]
        for c in cov:
            if c.get("file") in need and not isinstance(c.get("callers_seen"), int):
                errs.append(f"coverage（{c['file']}）: 索引では呼び出し元が {need[c['file']]} か所あります。callers_seen（見た数）を書いてください")
    blocks = set(ruler.get("block_on", ["must_fix"]))
    passing = not any(f.get("severity") in blocks for f in result.get("findings", [])) and not waiting(result)
    if passing and not result.get("pass_reasons"):
        errs.append("マージしてよい判定になります。pass_reasons（マージしてよい理由。何を確かめて、なぜ問題ないか）を1つ以上書いてください")
    return errs


def text_fields(result):
    """人が読む欄を (名前, 文字列) で返す。"""
    c, t = result.get("change", {}), result.get("triage", {})
    yield "change.purpose", c.get("purpose")
    yield "change.summary", c.get("summary")
    yield "triage.reason", t.get("reason")
    yield "overview", result.get("overview")
    for f in result.get("findings", []):
        for k in ("title", "symptom", "cause", "condition", "impact"):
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
    for c in result.get("coverage", []):
        yield "coverage.checked", c.get("checked")
        yield "coverage.note", c.get("note")
    for _, c in claims_of(result):
        if isinstance(c, dict):
            yield "claim", c.get("claim")
            yield "run", c.get("run")
    for x in result.get("suspicions", []):
        yield "suspicion", x.get("what")
        yield "suspicion", x.get("why_ok")
    k = result.get("key_fact") or {}
    if isinstance(k, dict):
        yield "key_fact.impact", k.get("impact")
        yield "key_fact.why_ok", k.get("why_ok")
    d = result.get("design") or {}
    yield "design.summary", d.get("summary")
    fs = d.get("from_scratch") or {}
    if isinstance(fs, dict):
        yield "from_scratch", fs.get("shape")
    for x in d.get("signals_checked") or []:
        yield "rule_note", x.get("note")
    for x in result.get("rules_read", []):
        yield "rule_note", x.get("note")
        yield "rule_note", x.get("applied")
    for x in result.get("checked_aspects", []) + result.get("unchecked_aspects", []):
        yield "aspect", x


def short_refs(s):
    """根拠の中の commit:<40文字> を、読む人向けの `abc1234` にする。"""
    return COMMIT_REF.sub(lambda m: f"`{m.group(1)[:7]}`", s or "")


def check_text(result):
    errs = []
    for name, v in text_fields(result):
        if not isinstance(v, str):
            continue
        if name in EVIDENCE_TEXT:
            refs = COMMIT_REF.findall(v)
            if len(refs) > COMMIT_REF_MAX:
                errs.append(f"{name} に commit が {len(refs)} 個あります。1つの根拠に {COMMIT_REF_MAX} 個までにしてください: {v[:30]}…")
            # 決まった形の commit はハッシュとして落とさない。字数は人向けの形（`abc1234` の9字）で数える
            v = COMMIT_REF.sub("_" * 9, v)
        if name in LIMITS and len(v) > LIMITS[name]:
            errs.append(f"{name} が {len(v)} 字あります。{LIMITS[name]} 字以内に縮めてください（詳しい根拠は書かず、要点だけ）: {v[:30]}…")
        m = HASH.search(v)
        if m:
            hint = "。前の版と比べる根拠なら、claim か run に commit:<40文字の sha> の形で書けます" if name in EVIDENCE_TEXT else ""
            errs.append(f"{name} に commit のハッシュ（{m.group(0)}）があります。ハッシュでなく、何が変わったかで書いてください{hint}")
    return errs


def commit_refs(result):
    """根拠に示した commit を (根拠の名前, sha) で返す。"""
    for name, c in claims_of(result):
        if isinstance(c, dict):
            for k in EVIDENCE_TEXT:
                for sha in COMMIT_REF.findall(c.get(k) or "" if isinstance(c.get(k), str) else ""):
                    yield name, sha


def check_commit_refs(result, repo, triage=None):
    """根拠に示した commit が、作り話の sha でないかを確かめる。手元の repo にある commit で、
    レビューした head から辿れる（祖先か head そのもの）か、triage が見つけた前回の head のときだけ通す。"""
    refs = list(commit_refs(result))
    if not refs:
        return []
    if not repo:
        return [f"{refs[0][0]}: 根拠に commit を示すときは、validate に --repo を付けてください（commit が repo にあるかを確かめるため）"]
    errs, head = [], result["change"].get("head") or "HEAD"
    prev = {x for x in (((triage or {}).get("round_basis") or {}).get("previous_head"),
                        ((triage or {}).get("previous") or {}).get("head")) if isinstance(x, str)}
    cur, _ = resolve_commit(repo, head)
    for name, sha in refs:
        r = subprocess.run(git_cmd(repo, "cat-file", "-e", f"{sha}^{{commit}}"), env=GIT_ENV, capture_output=True)
        if r.returncode:
            errs.append(f"{name}: commit:{sha[:12]}… が repo にありません")
        elif not (cur and is_ancestor(repo, sha, cur)) and not any(p and sha.startswith(p) for p in prev):
            errs.append(f"{name}: commit:{sha[:12]}… は、レビューした head から辿れず、前回の head でもありません")
    return errs


def check_lines(result, repo):
    """指摘の file:line が、レビューした版に本当にあるか。確かめたことだけ言う（P2）を形で支える。"""
    errs, head = [], result["change"].get("head") or "HEAD"
    base = result["change"].get("base") or "main"
    for f in result.get("findings", []):
        text = None
        for ref in (head, base):
            try:
                text = git(repo, "show", f"{ref}:{f.get('file')}"); break
            except RuntimeError:
                continue
        if text is None:
            errs.append(f"{f.get('id')}: {f.get('file')} がレビューした版にありません")
        elif isinstance(f.get("line"), int) and f["line"] > len(text.splitlines()):
            errs.append(f"{f.get('id')}: {f.get('file')} は {len(text.splitlines())} 行しかありません（line {f['line']}）")
    cache = {}
    for name, c in claims_of(result):
        for x in (c.get("loc") or []) if isinstance(c, dict) else []:
            if not isinstance(x, str) or not LOC_RE.fullmatch(x.strip()):
                continue
            fpath, l = x.strip().rsplit(":", 1)
            if fpath not in cache:  # レビューした版と base の長いほう（base の様子を示す根拠も通す）
                cache[fpath] = None
                for ref in (head, base):
                    try:
                        n_ = len(git(repo, "show", f"{ref}:{fpath}").splitlines())
                        cache[fpath] = max(cache[fpath] or 0, n_)
                    except RuntimeError:
                        continue
            if cache[fpath] is None:
                errs.append(f"{name}: {fpath} がレビューした版にありません")
            elif int(l) > cache[fpath]:
                errs.append(f"{name}: {fpath} は {cache[fpath]} 行しかありません（{x}）")
    return errs


def apply_learnings(result, learnings):
    """利用者の学びを当てる。止める重さの指摘は消さず、外れが多い種類だと添えるだけにする。"""
    kept, hidden = [], result.get("suppressed", [])
    for f in result.get("findings", []):
        hit = next((l for l in learnings if l.get("kind") and l["kind"] == f.get("kind")
                    and (not l.get("path") or matches(f.get("file", ""), [l["path"]]))), None)
        if not hit:
            kept.append(f); continue
        if f.get("severity") == "must_fix":
            f["learning_note"] = f"過去に外れが多かった種類（{hit.get('why', '')}）。確かめ直したうえで出しています"
            kept.append(f)
        elif hit.get("action") == "downgrade" and f.get("severity") == "should_fix":
            f["severity"] = "nit"; f["learning_note"] = f"過去の反応から軽くしました（{hit.get('why', '')}）"; kept.append(f)
        else:
            hidden.append({"id": f.get("id"), "kind": f.get("kind"), "file": f.get("file"), "title": f.get("title"), "why": hit.get("why", "")})
    result["findings"] = kept
    if hidden:
        result["suppressed"] = hidden
    return result


def verdict_of(result, ruler):
    """止める指摘があれば block。答えが出るまで待つ問い（blocking）に、人が認めた答え（human_answers）がそろっていなければ needs_human。
    添えるだけの問いは判定を変えない。"""
    block_on = set(ruler.get("block_on", ["must_fix"]))
    if any(f.get("severity") in block_on for f in result.get("findings", [])):
        return "block"
    if waiting(result):
        return "needs_human"
    return "pass"


def cmd_validate(a):
    result = load_json(a.result)
    ruler = load_json(a.ruler) if a.ruler else load_json(ASSETS / "config.default.json")
    triage = load_json(a.triage) if a.triage else None
    if triage is not None and a.index:
        triage["index"] = load_json(a.index)
    elif a.index:
        triage = {"index": load_json(a.index)}
    verify_answers(result, ruler, a.pr, a.repo)
    errs, warns = check(result, ruler, triage)
    for x in result.get("human_answers") or []:
        if isinstance(x, dict) and x.get("approved") is True and not (x.get("verification") or {}).get("ok"):
            warns.append(f"人の答え（{x.get('decision')}）を確かめられないので、その問いは待つまま残します: {(x.get('verification') or {}).get('why')}")
    if a.repo:
        errs += check_lines(result, a.repo)
    errs += check_commit_refs(result, a.repo, triage)
    for w in warns:
        print("注意: " + w, file=sys.stderr)
    if errs:
        for e in errs:
            print("直してください: " + e, file=sys.stderr)
        sys.exit(1)
    if triage and triage.get("index"):
        totals = {}
        for e in triage["index"].get("symbols", []):
            totals[e["file"]] = totals.get(e["file"], 0) + e.get("refs_total", 0)
        for c in result.get("coverage", []):
            if c.get("file") in totals and isinstance(c.get("callers_seen"), int):
                c["callers_total"] = totals[c["file"]]
        result["index_note"] = triage["index"].get("note")
        syms = triage["index"].get("symbols", [])
        result["release"] = {"ref": triage["index"].get("release_ref"), "how": triage["index"].get("release_how"),
                             "changed_total": len(syms), "changed_released": sum(1 for e in syms if e.get("released"))}
    if triage and isinstance(triage.get("round"), int):
        result["round"] = triage["round"]
        if triage.get("round_basis"):
            result["round_basis"] = triage["round_basis"]
    apply_learnings(result, ruler.get("learnings", []))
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


def conclusion(result, reader):
    """結論の見出しと、その下の1行。読み手が今することを先に書く。"""
    v = result["verdict"]
    musts = [f for f in result["findings"] if f["severity"] == "must_fix"]
    waits = waiting(result)
    asks = [h for h in result["human_decisions"] if not h.get("blocking")]
    head = {"block": "このままではマージできません", "needs_human": "人が決めるまでマージを待ちます", "pass": "マージしてよいです"}[v]
    if v == "pass" and result["triage"].get("depth") in ("skip", "light"):
        head += "（差分と、直接呼ぶ所までを見た範囲で）"
    parts = []
    if musts:
        parts.append(f"直すことが{len(musts)}件")
    if waits:
        parts.append(f"決めてほしいことが{len(waits)}件")
    if asks:
        parts.append(f"答えてほしいこと（マージは止めません）が{len(asks)}件")
    line = ("、".join(parts) + "あります。") if parts else ""
    if v == "block" and reader == "reviewer":
        line = "作者に直してもらってください。" + line
    if v == "block" and reader == "outsider" and musts:
        line = f"{clip(musts[0].get('impact') or musts[0]['title'])}ためです。" + line
    return f"## 結論: {head}", line


def deploy_line(result):
    """マージのあと本番に出るか。本番に直に出るのに動かして確かめていなければ、そう添える。"""
    d = result.get("deploy") or {}
    if d.get("merge_reaches") not in MERGE_REACHES:
        return ""
    how = clip(d.get("how") or "")
    s = {"production": f"マージすると本番に出ます（根拠: {how}）。",
         "staging": f"マージすると本番の前の環境に出ます（根拠: {how}）。",
         "none": f"マージしても本番には出ません" + (f"。本番に出るのは、{clip(d['later'])}です" if d.get("later") else "") + f"（根拠: {how}）。",
         "unknown": f"マージのあと本番に出るかは分かりませんでした（{how}）。"}[d["merge_reaches"]]
    k = result.get("key_fact") or {}
    if result.get("verdict") == "pass" and d["merge_reaches"] == "production" and isinstance(k, dict) and (k.get("level") or 0) < 4:
        s += "安全の決め手は、動かしては確かめていません。"
    return s


def context_line(result, reader):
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


def proof_text(c):
    """根拠を1行にする: 「確かめたこと（段の言葉。動かしたもの）」。"""
    if not isinstance(c, dict):
        return ""
    how = LEVEL_JA.get(c.get("level"), "")
    if c.get("run"):
        how += f"。{clip(short_refs(c['run']))}"
    text = clip(short_refs(c.get("claim", "")))
    return f"{text}（{how}）" if how else text


def design_block(result):
    """結論のすぐ後に置く、全体の形の見立て。短くのコースでは出さない。"""
    d = result.get("design") or {}
    if result["triage"].get("depth") in ("skip", "light") or not d.get("summary"):
        return []
    out = ["### 全体の形", "", clip(d["summary"]) + "。"]
    fs = d.get("from_scratch") or {}
    if isinstance(fs, dict) and fs.get("same") is False and fs.get("shape"):
        out.append(f"最初から作るなら: {clip(fs['shape'])}（{clip(fs.get('reduces', ''))}）。")
    return out + [""]


def split_loc(s):
    if ":" in s and s.rsplit(":", 1)[1].isdigit():
        f, l = s.rsplit(":", 1)
        return f, int(l)
    return s, None


def must_block(i, f, reader, result):
    out = [f"**{i}. {f['title']}** — {loc(result, f['file'], f['line'])}", ""]
    if reader == "outsider":
        out += [f"- 何が起きるか: {f.get('impact') or f['symptom']}", f"- 起きる条件: {f['condition']}"]
        if f.get("proof"):
            out.append(f"- 確かめ方: {proof_text(f['proof'])}")
        return out + [""]
    if reader == "reviewer" and f.get("impact"):
        out.append(f"- なぜ困るか: {f['impact']}")
    out += [f"- 何が起きるか: {f['symptom']}", f"- 起きる条件: {f['condition']}", f"- なぜ: {f['cause']}"]
    fx = f["fix"]
    if fx.get("systemic"):
        rec = fx.get("recommended", "local")
        ev = fx.get("systemic_evidence", [])
        out.append(f"- 直し方（この変更の中で{'。おすすめ' if rec == 'local' else ''}）: {fx['local']}")
        out.append(f"- 直し方（全体で{'。おすすめ' if rec == 'systemic' else ''}）: {fx['systemic']}"
                   + (f"（同じ原因の場所: {'、'.join(loc(result, *split_loc(e)) for e in ev)}）" if ev else ""))
    else:
        out.append(f"- 直し方: {fx['local']}")
    if f.get("compat"):
        out.append("- 本番との関係: " + COMPAT[f["compat"]])
    if f.get("proof"):
        out.append(f"- 確かめ方: {proof_text(f['proof'])}")
    if f.get("rule_source"):
        out.append(f"- 決まりの出どころ: {f['rule_source']}")
    if f.get("learning_note"):
        out.append(f"- 補足: {f['learning_note']}")
    return out + [""]


def question_block(i, h, n, result):
    form = "はい／いいえ" if h["answer_form"] == "yes_no" else "選んでください: " + "／".join(h.get("choices", []))
    where = f" — {loc(result, h['file'], h.get('line'))}" if h.get("file") else ""
    out = [f"**{i}. {h['question']}**（{form}）{where}", ""]
    if h.get("after"):
        out.append(f"- 答えた後: {h['after']}")
    out.append(f"- AI が決められない理由: {h['reason']}")
    if h.get("ai_view"):
        out.append(f"- AI の見立て: {h['ai_view']}")
    if h.get("material"):
        out.append("- 材料: " + "、".join(h["material"][:n]))
    return out + [""]


def answer_state(x):
    if not x.get("approved"):
        return "認めなかった"
    v = x.get("verification") or {}
    return "認めた（出どころを確かめた）" if v.get("ok") else f"認めたと書かれているが、確かめられない（{v.get('why') or '確かめていない'}）"


def answer_source(x):
    src = x.get("source") or {}
    if src.get("kind") == "github":
        return f"[PR のコメント]({src.get('url')})"
    tool = src.get("tool") or "会話"
    return f"{tool} の item {src.get('item')}・event {src.get('event')}"


def answers_block(result):
    """人が決めたこと。どの問いに、誰が、いつ、何と答えたかを、出どころつきで見せる。"""
    qs = {h.get("id"): h for h in result.get("human_decisions", [])}
    ans = result.get("human_answers") or []
    if not ans:
        return []
    out = [f"### 人が決めたこと（{len(ans)}件）", ""]
    for x in ans:
        q = qs.get(x.get("decision"), {}).get("question", x.get("decision"))
        out.append(f"- {q} — {x.get('by')}: {answer_state(x)}（{x.get('at')}、{answer_source(x)}）。答え: 「{clip(x.get('text') or '')}」")
    return out + [""]


def coverage_block(result, n):
    cov = result.get("coverage") or []
    out = ["### 確かめた範囲", ""]
    if cov:
        out += ["| ファイル | 確かめたこと | 結果 |", "|---|---|---|"]
        for c in cov:
            res = COVER.get(c.get("result"), c.get("result", ""))
            note = f"（{clip(c['note'])}）" if c.get("note") else ""
            checked = clip(c["checked"])
            if isinstance(c.get("callers_seen"), int) and isinstance(c.get("callers_total"), int):
                checked += f"。呼び出し元 {c['callers_total']}か所のうち {c['callers_seen']}か所を見た"
            out.append(f"| {loc(result, c['file'])} | {checked} | {res}{note} |")
        out.append("")
        if any("callers_total" in c for c in cov):
            out.append("- 呼び出し元の数は、名前で repo 全体を探した近似です")
    if result.get("checked_aspects"):
        out.append("- 確かめた観点: " + "、".join(result["checked_aspects"]))
    if result.get("unchecked_aspects"):
        out.append("- 確かめていない観点: " + "、".join(result["unchecked_aspects"]))
    nr = result["not_reviewed"]
    out.append("- 見ていないこと: " + "、".join(clip(x) for x in nr[:n]) + (f"（ほか{len(nr) - n}件）" if len(nr) > n else ""))
    t = result["triage"]
    for f in (t.get("focus") or [])[:n]:
        out.append(f"- 特によく見たファイル: `{f['file']}`（{clip(f['because'])}）")
    rr = result.get("rules_read") or []
    if rr:
        read = [r for r in rr if r.get("status") == "read"]
        out.append(f"- 読んだ決まり: {len(read)}件（当てはまらないとした物 {len(rr) - len(read)}件）")
        for r in read[:n]:
            out.append(f"  - `{r['path']}`" + (f": {clip(r['applied'])}" if r.get("applied") else ""))
        if len(read) > n:
            out.append(f"  - ほか{len(read) - n}件")
    sup = result.get("suppressed") or []
    if sup:
        out.append(f"- 出していない指摘: {len(sup)}件（過去の反応で、不要とされることが多かった種類のため）")
    return out + [""]


HOW = {"skip": "lockfile や生成物だけの変更なので、中身は見ていません",
       "light": "小さい変更なので、差分と、直接呼ぶ所まで見ました",
       "standard": "差分に加え、呼び出し元と、同じことをする既存の実装、repo の決まりまで見ました",
       "deep": "いちばん細かく見ました（呼び出し元まで追い、repo 全体を探しました）"}


def render_human(result, reader=None):
    """端末でも読めるよう、HTML を使わない。直すことと決めることを上に開いたまま置き、任意の物は下に置く。"""
    reader = reader or result.get("reader") or "author"
    n, minor_max, rule_max = caps(result)
    order = sorted(result["findings"], key=lambda f: list(SEV).index(f["severity"]))
    musts = [f for f in order if f["severity"] == "must_fix"]
    minors = [f for f in order if f["severity"] != "must_fix"]
    waits = waiting(result)
    asks = [h for h in result["human_decisions"] if not h.get("blocking")]
    rules = result["rule_proposals"]
    hidden_minor = max(0, len(minors) - minor_max) if minor_max is not None else 0
    hidden_rule = max(0, len(rules) - rule_max) if rule_max is not None else 0
    minors = minors[:minor_max] if minor_max is not None else minors
    rules = rules[:rule_max] if rule_max is not None else rules
    head, line = conclusion(result, reader)
    out = [head, ""] + ([line] if line else []) + [context_line(result, reader)] + ([deploy_line(result)] if deploy_line(result) else [])
    if result.get("overview"):
        out.append(f"全体の見立て: {clip(result['overview'])}。")
    out.append("")
    out += design_block(result)
    i = 0
    if musts:
        out += [f"### マージの前に直してください（{len(musts)}件）", ""]
        for f in musts:
            i += 1; out += must_block(i, f, reader, result)
    if waits:
        out += [f"### 決めてほしいこと（{len(waits)}件。答えが出るまでマージを待ちます）", ""]
        for h in waits:
            i += 1; out += question_block(i, h, n, result)
    out += answers_block(result)
    if result["verdict"] == "pass" and (result.get("pass_reasons") or result.get("key_fact")):
        out += ["### マージしてよい理由", ""] + pass_lines(result)
        out += [f"- {proof_text(x)}" for x in result.get("pass_reasons") or []] + [""]
    if result.get("suspicions") and not musts:
        out += ["### 疑ったが、問題なしとした点", ""]
        for x in result["suspicions"]:
            pr = x.get("proof") or {}
            where = "、".join(loc(result, *split_loc(l)) for l in (pr.get("loc") or [])[:2])
            out.append(f"- {x['what']} — {where}。確かめたこと: {proof_text(pr)}。問題なしとした理由: {clip(x['why_ok'])}")
        out.append("")
    out += coverage_block(result, n)
    if asks:
        out += [f"### 答えてほしいこと（{len(asks)}件。マージは止めません）", ""]
        for h in asks:
            i += 1; out += question_block(i, h, n, result)
    if minors:
        out += [f"### 余裕があれば直すとよいこと（{len(minors) + hidden_minor}件）", ""]
        for f in minors:
            i += 1
            out.append(f"- {i}. {f['title']} — {loc(result, f['file'], f['line'])}。{clip(f['fix']['local'])}")
        if hidden_minor:
            out.append(f"- ほか{hidden_minor}件（小さい変更なので、ここには出していません）")
        out.append("")
    if rules and reader != "outsider":
        out += [f"### 次から自動のチェック（lint・テストなど）で止める案（{len(rules) + hidden_rule}件）", ""]
        for r in rules:
            i += 1
            tag = f"取り入れの提案（{r['policy']}）: " if r.get("policy") else ""
            out.append(f"- {i}. {tag}{r['covers']}（置き場所: {r['place']}）")
            if r.get("diff_loc"):
                out.append(f"  - 今回の差分で効いた場所: {loc(result, *split_loc(r['diff_loc']))}")
            body = r["content"].split("\n")
            if len(body) <= 8:
                out += ["", "  ```"] + ["  " + x for x in body] + ["  ```", ""]
            ex = r.get("examples") or {}
            if ex.get("hit"):
                out.append(f"  - 止まる例: {ex['hit']}")
            if ex.get("safe"):
                out.append(f"  - 止まらない例: {ex['safe']}")
            if r.get("false_positive_risk"):
                out.append(f"  - 誤って止める恐れ: {r['false_positive_risk']}")
        if hidden_rule:
            out.append(f"- ほか{hidden_rule}件")
        out.append("")
    prev = result.get("previous") or {}
    if prev.get("resolved") or prev.get("carried_over") or prev.get("systemic"):
        out += ["### 前回の指摘", "", f"- 直った: {', '.join(prev.get('resolved', [])) or 'なし'}",
                f"- 残っている: {', '.join(prev.get('carried_over', [])) or 'なし'}"]
        sysl = prev.get("systemic") or []
        if sysl:
            fixed = [x["loc"] for x in sysl if x.get("status") == "fixed"]
            remain = [x["loc"] for x in sysl if x.get("status") == "remaining"]
            out.append(f"- 同じ原因のほかの場所: 直った {len(fixed)}か所、残っている {len(remain)}か所"
                       + (f"（{', '.join(remain[:n])}）" if remain else ""))
        out.append("")
    pre = result.get("pre_existing") or []
    if pre:
        out += [f"### この変更の前からある問題（{len(pre)}件。今回の合否には入れていません）", ""]
        out += [f"- {x}" for x in pre[:n]] + ([f"- ほか{len(pre) - n}件"] if len(pre) > n else []) + [""]
    t = result["triage"]
    out += ["---", f"見方: {HOW[t['depth']]}（{clip(t['reason'])}）。"]
    if result["change"].get("repo_url") and result["change"].get("head"):
        out.append("リンクは、レビューした時点のコードの行を開きます。")
    return "\n".join(out) + "\n"


def footer(result, n):
    t = result["triage"]
    s = f"見方: {HOW[t['depth']]}（{clip(t['reason'])}）。"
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
                   "check": f.get("proof"), "previous_id": f.get("previous_id")}
                  for f in result["findings"] if f["severity"] != "nit"],
        "wait_for_human": [{"id": h["id"], "question": h["question"], "agent_action": "wait_for_human"}
                           for h in waiting(result)],
        "human_answers": result.get("human_answers", []),
        "ask_human": [{"id": h["id"], "question": h["question"], "agent_action": "ask_without_waiting"}
                      for h in result["human_decisions"] if not h.get("blocking")],
        "rule_proposals": [r for r in result["rule_proposals"] if not r.get("policy")],
        "pre_existing": result.get("pre_existing", []),
        "coverage": result.get("coverage", []),
        "suppressed": result.get("suppressed", []),
        "design": result.get("design"),
        "key_fact": result.get("key_fact"),
        "pass_reasons": result.get("pass_reasons", []),
        "suspicions": result.get("suspicions", []),
        "rules_read": result.get("rules_read", []),
        "not_reviewed": result["not_reviewed"],
    }


def commentable_lines(repo_dir, base, head):
    """GitHub が行コメントを付けられる行（差分の hunk に入る、変更後の行）。"""
    out, cur = {}, None
    try:
        raw = git(repo_dir, "diff", "-U3", f"{base}...{head}")
    except RuntimeError:
        return None
    ln = 0
    for line in raw.splitlines():
        if line.startswith("+++ "):
            cur = diff_path(line)
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            ln = int(m.group(1)) if m else 0
        elif cur is not None and line[:1] in (" ", "+"):
            out.setdefault(cur, set()).add(ln); ln += 1
    return out


def release_note(result):
    """索引から分かる、本番に出ているかの事実。理由の文と並べて、人が照らせるようにする。"""
    rel = result.get("release") or {}
    if not rel.get("ref"):
        return "本番に出ているかは分からない（tag も、物差しの released_ref も無い）" if rel else ""
    tot, on = rel.get("changed_total"), rel.get("changed_released")
    if isinstance(tot, int) and tot:
        return f"比べた先 {rel['ref']}。変えた関数や型 {tot} 個のうち、本番に出ている物 {on} 個"
    return f"比べた先 {rel['ref']}"


def pass_lines(result):
    """マージしてよい理由の頭。本番への影響と、それで問題ないと言える理由を、決め手と一緒に。"""
    k = result.get("key_fact") or {}
    out = []
    if k.get("impact"):
        rn = release_note(result)
        out.append(f"- 本番への影響: {clip(k['impact'])}" + (f"（{rn}）" if rn else ""))
    if k.get("why_ok"):
        out.append(f"- 問題ないと言える理由: {clip(k['why_ok'])}")
    if k:
        out.append(f"- 決め手: {proof_text(k)}")
    return out


def render_github(result, commentable=None):
    """PR には何人もが来るので、読み手は別のレビュー者に決めて書く。要約は短くし、中身は行コメントに置く。"""
    musts = [f for f in result["findings"] if f["severity"] == "must_fix"]
    waits = waiting(result)
    asks = [h for h in result["human_decisions"] if not h.get("blocking")]
    comments, off = [], []

    def can(file, line):
        return commentable is None or line in (commentable.get(file) or set())

    def place(file, line, body, label, alts=()):
        for f2, l2 in [(file, line)] + [split_loc(x) for x in alts]:
            if f2 and isinstance(l2, int) and can(f2, l2):
                comments.append({"path": f2, "line": l2, "side": "RIGHT", "body": body})
                return
        else:
            # 差分の外の行には行コメントを付けられない。中身ごと要約の折りたたみに入れる
            where = f"（{loc(result, file, line)}）" if file else ""
            rest = "\n".join(x for x in body.split("\n")[1:] if not x.startswith("<!--")).strip()
            off.append([f"**{label}**{where}", "", rest, ""])

    for f in result["findings"]:
        fx = f["fix"]
        body = [f"**{SEV[f['severity']][1]}: {f['title']}**", ""]
        if f.get("impact"):
            body += [f"なぜ困るか: {f['impact']}", ""]
        body += [f["symptom"], "", f"原因: {f['cause']}。起きる条件: {f['condition']}。"]
        if fx.get("systemic"):
            body += ["", "直し方は2つあります。", f"- **全体での直し{'（おすすめ）' if fx.get('recommended') == 'systemic' else ''}**: {fx['systemic']}",
                     f"- **この PR での直し{'（おすすめ）' if fx.get('recommended', 'local') == 'local' else ''}**: {fx['local']}"]
        else:
            body += ["", f"直し方: {fx['local']}"]
        if f.get("proof"):
            body += ["", f"確かめ方: {proof_text(f['proof'])}"]
        body.append(f"\n<!-- monosashi:{f['id']} kind={f.get('kind', '')} -->")
        place(f["file"], f["line"], "\n".join(body), f"{SEV[f['severity']][1]}: {f['title']}")
    for h in waits + asks:
        form = "はい／いいえ" if h["answer_form"] == "yes_no" else "／".join(h.get("choices", []))
        tag = "決めてほしいこと（答えが出るまでマージを待ちます）" if h.get("blocking") else "答えてほしいこと（マージは止めません）"
        body = [f"**{tag}: {h['question']}**（{form}。このコメントへの返信で答えてください）", "", f"AI が決められない理由: {h['reason']}"]
        if h.get("after"):
            body.append(f"答えた後: {h['after']}")
        if h.get("material"):
            body.append("材料: " + "、".join(h["material"][:3]))
        place(h.get("file"), h.get("line"), "\n".join(body), f"{tag}: {h['question']}")
    for x in result.get("suspicions") or []:
        pr = x.get("proof") or {}
        f_, l_ = split_loc((pr.get("loc") or [""])[0])
        place(f_, l_, f"**疑ったが、問題なしとした点: {x['what']}**\n\n確かめたこと: {proof_text(pr)}\n\n問題なしとした理由: {x['why_ok']}",
              f"疑ったが問題なし: {x['what']}", (pr.get("loc") or [])[1:])
    d = result.get("design") or {}
    if d.get("summary") and result["triage"].get("depth") not in ("skip", "light"):
        rows = [r for part in ("decisions", "owners", "boundaries") for r in ((d.get("map") or {}).get(part) or [])]
        f_, l_ = split_loc((rows[0].get("loc") or [""])[0]) if rows else ("", None)
        body = [f"**全体の形**", "", clip(d["summary"]) + "。"]
        fs = d.get("from_scratch") or {}
        if isinstance(fs, dict) and fs.get("same") is False and fs.get("shape"):
            body.append(f"最初から作るなら: {clip(fs['shape'])}（{clip(fs.get('reduces', ''))}）。")
        alts = [x for r in rows for x in (r.get("loc") or [])] + [x.get("loc", "") for x in d.get("signals_checked") or []]
        place(f_, l_, "\n".join(body), "全体の形", alts)
    for r in result["rule_proposals"]:
        f_, l_ = split_loc(r.get("diff_loc") or "")
        body = f"**次から自動のチェックで止める案: {r['covers']}**（置き場所: {r['place']}）\n\n```\n{r['content']}\n```"
        place(f_ if r.get("diff_loc") else None, l_, body, f"次から自動のチェックで止める案: {r['covers']}（{r['place']}）")

    # 要約: 判定・理由・することだけ（作者の指摘: 長い1件の投稿は要点が分からない）
    s = [f"### レビュー: {VERDICT_JA[result['verdict']]}", ""]
    if musts:
        s.append(clip(musts[0].get("impact") or musts[0]["symptom"]) + "。")
    elif waits:
        s.append(f"{clip(waits[0]['reason'])}ため、人の答えを待ちます。")
    else:
        k = result.get("key_fact") or {}
        s.append(f"{clip(k.get('impact') or result['change'].get('summary') or '')}。{clip(k.get('why_ok') or '')}。".replace("。。", "。"))
    s.append("")
    s += [f"- [ ] {f['title']}（{loc(result, f['file'], f['line'])}）" for f in musts]
    s += [f"- [ ] 決めてほしいこと: {h['question']}" for h in waits]
    qs = {h.get("id"): h.get("question") for h in result["human_decisions"]}
    done = answered(result)
    s += [f"- [{'x' if x.get('decision') in done and x.get('approved') is True and (x.get('verification') or {}).get('ok') else ' '}] "
          f"人の答え: {qs.get(x.get('decision'), x.get('decision'))} — {x.get('by')}: {answer_state(x)}（{answer_source(x)}）"
          for x in result.get("human_answers") or []]
    cov = result.get("coverage") or []
    s.append(f"- 確かめた範囲: 変えた{len(cov)}ファイルすべて（詳しくは各行のコメント）")
    dl = deploy_line(result)
    rn = release_note(result) if result["verdict"] == "pass" else ""
    if dl or rn:
        s.append("- 本番: " + "。".join(x.rstrip("。") for x in (dl, rn) if x))
    s.append(f"- 見ていないこと: {clip(result['not_reviewed'][0])}" + (f" ほか{len(result['not_reviewed']) - 1}件" if len(result["not_reviewed"]) > 1 else ""))
    if off:
        s += ["", "<details>", f"<summary>行コメントにできなかった物（{len(off)}件。差分の外の行や、行の無いルール案）</summary>", ""]
        for o in off:
            s += o
        s += ["</details>"]
    s += ["", "<!-- monosashi:run " + json.dumps(compact_run(result), ensure_ascii=False).replace("--", "- -") + " -->"]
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
        cm = commentable_lines(a.dir, result["change"].get("base") or "main", result["change"].get("head_sha") or result["change"].get("head") or "HEAD") if a.dir else None
        print(json.dumps(render_github(result, cm), ensure_ascii=False, indent=2))


def posted_prev(result, posted):
    """前回と同じ指摘で、PR にもう投稿された物の、今回の番号。"""
    return {f["id"] for f in result["findings"] if f.get("previous_id") and f["previous_id"] in posted}


def filter_posted(comments, findings, posted):
    """前回の指摘と同じ物（previous_id が PR にもう投稿されている）は、行コメントを出し直さない。"""
    keep = []
    for c, f in zip(comments, findings):
        if f.get("previous_id") and f["previous_id"] in posted:
            continue
        keep.append(c)
    return keep


def cmd_post(a):
    result = load_json(a.result)
    if "verdict" not in result:
        fail("verdict がありません。先に validate を流してください")
    cm = commentable_lines(a.dir, result["change"].get("base") or "main", result["change"].get("head_sha") or result["change"].get("head") or "HEAD") if a.dir else None
    if cm is None:
        print("注意: --dir（手元の repo）が無いので、差分の外の行かを確かめずに行コメントにします。外の行があると投稿が失敗します", file=sys.stderr)
    gh = render_github(result, cm)
    posted = set()
    r = subprocess.run(["gh", "api", f"repos/{a.repo}/pulls/{a.pr}/comments?per_page=100"], capture_output=True, text=True)
    if r.returncode == 0:
        try:
            posted = {m.group(1) for c in json.loads(r.stdout) for m in [MARK.search(c.get("body") or "")] if m}
        except json.JSONDecodeError:
            pass
    comments = [c for c in gh["comments"] if not any(f"<!-- monosashi:{p} " in c["body"] for p in posted_prev(result, posted))]
    payload = {"commit_id": result["change"].get("head_sha") or result["change"]["head"], "event": "COMMENT", "body": gh["summary"], "comments": comments}
    if not a.yes:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print("投稿していません（--yes を付けると投稿します）", file=sys.stderr)
        return
    r = subprocess.run(["gh", "api", f"repos/{a.repo}/pulls/{a.pr}/reviews", "--input", "-"],
                       input=json.dumps(payload), capture_output=True, text=True)
    if r.returncode:
        fail("投稿できませんでした: " + r.stderr.strip()[:300], 1)
    print(r.stdout)


# ---------------------------------------------------------------- learn

MARK = re.compile(r"<!-- monosashi:(F\d+) kind=([\w-]*) -->")


def gh_json(*args):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if r.returncode:
        fail("gh api が失敗しました: " + r.stderr.strip()[:300], 1)
    return json.loads(r.stdout or "[]")


def summarize_reactions(comments):
    """monosashi が出した行コメントへの反応を、種類と置き場所の組で数える。"""
    by_id = {c["id"]: c for c in comments}
    stats = {}
    for c in comments:
        m = MARK.search(c.get("body") or "")
        if not m or not m.group(2):
            continue
        top = "/".join(c.get("path", "").split("/")[:2]) + "/**" if "/" in c.get("path", "") else c.get("path", "")
        e = stats.setdefault((m.group(2), top), {"kind": m.group(2), "path": top, "up": 0, "down": 0, "replies": []})
        rx = c.get("reactions") or {}
        e["up"] += rx.get("+1", 0); e["down"] += rx.get("-1", 0)
    for c in comments:
        parent = by_id.get(c.get("in_reply_to_id"))
        if parent:
            m = MARK.search(parent.get("body") or "")
            if m and m.group(2):
                top = "/".join(parent.get("path", "").split("/")[:2]) + "/**" if "/" in parent.get("path", "") else parent.get("path", "")
                stats.get((m.group(2), top), {"replies": []})["replies"].append((c.get("body") or "")[:120])
    props = []
    for e in stats.values():
        n = e["up"] + e["down"]
        if e["down"] >= 3 and e["down"] / n >= 0.6:
            props.append(dict(e, action="suppress", why=f"👎 {e['down']} / {n}"))
        elif e["down"] >= 2 and e["down"] / n >= 0.5:
            props.append(dict(e, action="downgrade", why=f"👎 {e['down']} / {n}"))
    return {"stats": list(stats.values()), "proposals": props,
            "note": "案だけ。足すかは人が決め、決めたものを learn add で足す"}


def cmd_learn(a):
    path = Path(a.learnings or LEARNINGS)
    data = load_json(path) if path.exists() else {"version": "1", "learnings": []}
    if a.action == "list":
        print(json.dumps(data, ensure_ascii=False, indent=2)); return
    if a.action == "github":
        if not a.repo:
            fail("--repo owner/name を指定してください")
        comments = gh_json(f"repos/{a.repo}/pulls/comments?per_page=100&sort=created&direction=desc" + (f"&since={a.since}" if a.since else ""))
        print(json.dumps(summarize_reactions(comments), ensure_ascii=False, indent=2)); return
    if a.action == "add":
        if not a.kind or not a.why:
            fail("--kind と --why を指定してください（--path と --action は任意）")
        item = {"kind": a.kind, "path": a.path or "", "action": a.do or "suppress", "why": a.why, "source": a.source or "chat",
                "added": __import__("datetime").date.today().isoformat()}
        data["learnings"] = [l for l in data["learnings"] if not (l["kind"] == item["kind"] and l.get("path", "") == item["path"])] + [item]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(item, ensure_ascii=False)); return


def prune_runs(days):
    import time
    cut = time.time() - days * 86400
    for f in (HOME / "runs").glob("*/*.json"):
        if f.stat().st_mtime < cut:
            f.unlink()


def cmd_save(a):
    result = load_json(a.result)
    if "verdict" not in result:
        fail("verdict がありません。先に validate を流してください")
    head = git(a.repo, "rev-parse", result["change"].get("head") or "HEAD").strip()
    result["change"]["head_sha"] = head
    Path(a.result).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path = run_path(a.repo, a.branch or branch_of(a.repo, "HEAD"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    hp = HOME / "history" / (repo_key(a.repo) + ".json")
    hist = load_json(hp) if hp.exists() else {"version": "1", "proposals": []}
    hist["reviews"] = int(hist.get("reviews", 0)) + 1
    import datetime
    for r in result.get("rule_proposals", []):
        if r.get("policy"):
            hist["proposals"].append({"policy": r["policy"], "date": datetime.date.today().isoformat(),
                                      "branch": path.stem, "round": result.get("round", 1), "rule": r.get("id"),
                                      "review_no": hist["reviews"]})
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(json.dumps(hist, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ruler = result.get("ruler") or {}
    prune_runs(int(ruler.get("runs_keep_days", RUNS_KEEP_DAYS)))
    print(json.dumps({"saved": str(path), "history": str(hp)}, ensure_ascii=False))


BOT = re.compile(r"\[bot\]$|^(github-actions|dependabot|renovate|coderabbitai|copilot)", re.I)


def cmd_pr_rules(a):
    """過去の PR で人が書いたレビューコメントを集める。繰り返す指摘を、暗黙のルールの候補にするため。"""
    comments = gh_json(f"repos/{a.repo}/pulls/comments?per_page=100&sort=created&direction=desc")[:a.limit]
    out = []
    for c in comments:
        user = (c.get("user") or {}).get("login", "")
        body = (c.get("body") or "").strip()
        if not body or BOT.search(user) or MARK.search(body):
            continue
        out.append({"path": c.get("path"), "body": body[:300], "pr": (c.get("pull_request_url") or "").rsplit("/", 1)[-1]})
    dirs = {}
    for x in out:
        d = (x["path"] or "").rsplit("/", 1)[0]
        dirs[d] = dirs.get(d, 0) + 1
    print(json.dumps({"comments": out, "by_dir": dict(sorted(dirs.items(), key=lambda kv: -kv[1])),
                      "note": "暗黙のルールの候補を作る材料。候補は人に見せ、認められた物だけを学びか REVIEW.md の案にする"}, ensure_ascii=False, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(prog="monosashi.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"monosashi {VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("ruler", help="物差しを重ねる")
    r.add_argument("--repo"); r.add_argument("--base", default="main")
    r.add_argument("--call", help="呼び出し時の指定（JSON）"); r.add_argument("--user-config")
    r.add_argument("--learnings", help="学びのファイル。省略すると ~/.config/monosashi/learnings.json")
    t = sub.add_parser("triage", help="見立ての材料を出す")
    t.add_argument("--repo", required=True); t.add_argument("--base", default="main"); t.add_argument("--head", default="HEAD")
    t.add_argument("--ruler", help="ruler の出力の JSON"); t.add_argument("--previous", help="前回の結果の JSON")
    t.add_argument("--me", help="呼んだ人の email。省略すると git config user.email")
    t.add_argument("--pr", help="owner/name#12。PR に残した印から前回の結果を読む")
    v = sub.add_parser("validate", help="結果を確かめ、判定を計算して書き込む")
    v.add_argument("result"); v.add_argument("--ruler"); v.add_argument("--triage", help="triage の出力の JSON")
    v.add_argument("--index", help="index の出力の JSON"); v.add_argument("--repo", help="指摘の file:line がレビューした版にあるかを確かめる repo")
    v.add_argument("--pr", help="owner/name#12。人の答え（human_answers）の PR のコメントが、この PR のものかを確かめる")
    x = sub.add_parser("index", help="呼び出し元・試験・同じ名前の定義を集め、本番に出ているかを見る")
    x.add_argument("--repo", required=True); x.add_argument("--base", default="main"); x.add_argument("--head", default="HEAD"); x.add_argument("--ruler")
    pr_ = sub.add_parser("pr-rules", help="過去の PR のレビューコメントを集める（pr_rule_mining が true のとき）")
    pr_.add_argument("--repo", required=True, help="owner/name"); pr_.add_argument("--limit", type=int, default=100)
    sv = sub.add_parser("save", help="結果を手元に残す")
    sv.add_argument("result"); sv.add_argument("--repo", required=True); sv.add_argument("--branch")
    n = sub.add_parser("learn", help="反応から学びの案を作る・人が決めた学びを足す")
    n.add_argument("action", choices=["github", "add", "list"]); n.add_argument("--repo", help="owner/name（github のとき）")
    n.add_argument("--since"); n.add_argument("--kind"); n.add_argument("--path"); n.add_argument("--do", choices=["suppress", "downgrade"])
    n.add_argument("--why"); n.add_argument("--source", choices=["github", "chat"]); n.add_argument("--learnings")
    d = sub.add_parser("render", help="結果を描き分ける")
    d.add_argument("result"); d.add_argument("--form", choices=["human", "agent", "github"], default="human")
    d.add_argument("--reader", choices=READERS, help="human の形の読み手。省略すると結果の reader")
    d.add_argument("--dir", help="github の形で、行コメントを付けられる行を確かめる手元の repo")
    o = sub.add_parser("post", help="github の形を PR に投稿する")
    o.add_argument("result"); o.add_argument("--repo", required=True, help="owner/name"); o.add_argument("--pr", required=True)
    o.add_argument("--yes", action="store_true", help="本当に投稿する")
    o.add_argument("--dir", help="行コメントを付けられる行を確かめる手元の repo（差分の外の行は要約に回す）")
    a = p.parse_args(argv)
    {"ruler": cmd_ruler, "triage": cmd_triage, "index": cmd_index, "validate": cmd_validate, "render": cmd_render,
     "post": cmd_post, "learn": cmd_learn, "save": cmd_save, "pr-rules": cmd_pr_rules}[a.cmd](a)


if __name__ == "__main__":
    main()

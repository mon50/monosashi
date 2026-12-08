import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "monosashi" / "scripts"))
import monosashi as m  # noqa: E402

DEFAULT = json.loads((ROOT / "skills/monosashi/assets/config.default.json").read_text())


def claim(text, loc, level=2, run=None):
    c = {"claim": text, "loc": loc, "level": level}
    if run:
        c["run"] = run
    return c


def result(**kw):
    r = {"version": "1", "change": {"base": "main", "head": "abc1234", "purpose": "予約の確認メールを送る"},
         "triage": {"depth": "standard", "reason": "ふだんの大きさ"}, "findings": [], "human_decisions": [],
         "rule_proposals": [], "not_reviewed": ["実機での動き"],
         "coverage": [{"file": "src/a.ts", "checked": "全部読んだ", "result": "ok", "note": "確かめ済み"}],
         "pass_reasons": [claim("送る先と回数が仕様どおり", ["src/a.ts:3"])],
         "key_fact": dict(claim("送るのは確定のときだけ", ["src/a.ts:3", "src/b.ts:5"], 4, "試験『確定で1通』を動かして通った"),
                          impact="本番では、確定のときに1通送るだけで、ほかの動きは変わらない", why_ok="送る条件と回数が仕様どおり"),
         "suspicions": [{"what": "2回送らないか", "why_ok": "1か所からしか呼ばない", "proof": claim("呼び出し元は1か所", ["src/a.ts:3"])},
                        {"what": "宛先が空のとき", "why_ok": "手前で止める", "proof": claim("空なら投げる", ["src/a.ts:2"])}],
         "design": {"summary": "送る判断は確定の処理だけにある", "map": {"decisions": [claim("確定のときだけ送る", ["src/a.ts:3"])]},
                    "from_scratch": {"same": True}}}
    r.update(kw)
    return r


def finding(sev="must_fix", file="src/a.ts", line=3, **kw):
    f = {"id": "F1", "question": "breaks", "severity": sev, "file": file, "line": line, "title": "返金が2回",
         "symptom": "返金が2回行われる", "cause": "確かめていない", "condition": "2度押し", "fix": {"local": "確かめる"},
         "impact": "利用者に2回返金される",
         "proof": claim("2度押しで返金が2回呼ばれる", ["src/a.ts:3", "src/b.ts:5"], 3)}
    f.update(kw)
    return f


class Ruler(unittest.TestCase):
    def test_call_cannot_remove_repo_block(self):
        r = m.merge_ruler(DEFAULT, {}, {"block_on": ["must_fix", "should_fix"]}, {"block_on": []})
        self.assertEqual(r["block_on"], ["must_fix", "should_fix"])
        self.assertEqual(r["ignored"][0]["key"], "block_on")

    def test_repo_beats_user(self):
        r = m.merge_ruler(DEFAULT, {"nit_max": 9}, {"nit_max": 2}, {})
        self.assertEqual(r["nit_max"], 2)

    def test_call_can_tighten(self):
        r = m.merge_ruler(DEFAULT, {}, {}, {"nit_max": 0, "depth": {"min": "deep"}})
        self.assertEqual((r["nit_max"], r["depth"]["min"], r["depth"]["max"]), (0, "deep", "deep"))

    def test_human_paths_kept(self):
        r = m.merge_ruler(DEFAULT, {}, {"human_paths": ["src/billing/"]}, {"human_paths": []})
        self.assertEqual(r["human_paths"], ["src/billing/"])


class Verdict(unittest.TestCase):
    def test_block(self):
        self.assertEqual(m.verdict_of(result(findings=[finding()]), DEFAULT), "block")

    def test_needs_human(self):
        h = {"id": "H1", "question": "20%でよいか", "answer_form": "yes_no", "reason_kind": "value_judgment", "reason": "未決", "blocking": True}
        self.assertEqual(m.verdict_of(result(findings=[finding("should_fix")], human_decisions=[h]), DEFAULT), "needs_human")

    def test_advisory_question_keeps_pass(self):
        h = {"id": "H1", "question": "全体の直しを別の PR にするか", "answer_form": "yes_no", "reason_kind": "scope_decision", "reason": "範囲の外", "blocking": False}
        self.assertEqual(m.verdict_of(result(human_decisions=[h]), DEFAULT), "pass")

    def test_pass_with_should_fix(self):
        self.assertEqual(m.verdict_of(result(findings=[finding("should_fix")]), DEFAULT), "pass")

    def test_strict_ruler_blocks_should_fix(self):
        self.assertEqual(m.verdict_of(result(findings=[finding("should_fix")]), dict(DEFAULT, block_on=["must_fix", "should_fix"])), "block")


class Check(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(m.check(result(findings=[finding()]), DEFAULT), ([], []))

    def test_skip_path_finding_is_error(self):
        errs, _ = m.check(result(findings=[finding(file="scripts/seed.ts")]), dict(DEFAULT, skip_paths=["scripts/"]))
        self.assertTrue(any("見ないとした" in e for e in errs))

    def test_nit_cap(self):
        nits = [finding("nit", id=f"F{i}") for i in range(4)]
        errs, _ = m.check(result(findings=nits), dict(DEFAULT, nit_max=3))
        self.assertTrue(any("上限" in e for e in errs))

    def test_human_path_needs_item(self):
        errs, _ = m.check(result(), DEFAULT, {"human_paths_hit": ["src/billing/refund.ts"]})
        self.assertTrue(any("人が見ると決めた場所" in e for e in errs))

    def test_not_reviewed_required(self):
        errs, _ = m.check(result(not_reviewed=[]), DEFAULT)
        self.assertTrue(errs)

    def test_systemic_without_evidence_warns(self):
        _, warns = m.check(result(findings=[finding(fix={"local": "a", "systemic": "b"})]), DEFAULT)
        self.assertTrue(warns)


    def test_blocking_required(self):
        h = {"id": "H1", "question": "q", "answer_form": "yes_no", "reason_kind": "value_judgment", "reason": "r"}
        errs, _ = m.check(result(human_decisions=[h]), DEFAULT)
        self.assertTrue(any("blocking" in e for e in errs))

    def test_human_path_must_block(self):
        h = {"id": "H1", "question": "q", "answer_form": "yes_no", "reason_kind": "human_required_path", "reason": "r", "blocking": False}
        errs, _ = m.check(result(human_decisions=[h]), DEFAULT)
        self.assertTrue(any("true" in e for e in errs))

    def test_must_needs_impact(self):
        f = finding(); del f["impact"]
        errs, _ = m.check(result(findings=[f]), DEFAULT)
        self.assertTrue(any("impact" in e for e in errs))

    def test_commit_hash_is_error(self):
        errs, _ = m.check(result(findings=[finding(cause="commit 313d614 が中身を変えた")]), DEFAULT)
        self.assertTrue(any("ハッシュ" in e for e in errs))
        self.assertEqual(m.check(result(findings=[finding(cause="色 #a1b2c3d を使う")]), DEFAULT)[0], [])

    def test_long_text_is_error(self):
        errs, _ = m.check(result(findings=[finding(proof=claim("あ" * 151, ["src/a.ts:3", "src/b.ts:5"], 3))]), DEFAULT)
        self.assertTrue(any("claim が 151" in e for e in errs))

    def test_raise_needs_reason(self):
        tri = {"suggested_depth": "light"}
        errs, _ = m.check(result(triage={"depth": "deep", "reason": "お金"}), DEFAULT, tri)
        self.assertTrue(any("raise" in e for e in errs))
        ok = result(triage={"depth": "deep", "reason": "お金", "raise": {"because": "返金額の式を変える", "file": "src/a.ts:3"}})
        self.assertEqual(m.check(ok, DEFAULT, tri)[0], [])

    def test_cannot_lower_without_call(self):
        errs, _ = m.check(result(triage={"depth": "light", "reason": "小さい"}), DEFAULT, {"suggested_depth": "deep"})
        self.assertTrue(any("下げられる" in e for e in errs))


class Coverage(unittest.TestCase):
    def test_missing_file_is_error(self):
        tri = {"suggested_depth": "standard", "per_file": [{"path": "src/a.ts", "skip": False}, {"path": "src/b.ts", "skip": False}, {"path": "scripts/x.ts", "skip": True}]}
        errs, _ = m.check(result(), DEFAULT, tri)
        self.assertTrue(any("src/b.ts" in e and "scripts/x.ts" not in e for e in errs))

    def test_ok_needs_reason(self):
        errs, _ = m.check(result(coverage=[{"file": "src/a.ts", "checked": "読んだ", "result": "ok"}]), DEFAULT)
        self.assertTrue(any("理由" in e for e in errs))

    def test_pass_needs_reasons(self):
        errs, _ = m.check(result(pass_reasons=[]), DEFAULT)
        self.assertTrue(any("pass_reasons" in e for e in errs))
        self.assertEqual(m.check(result(pass_reasons=[], findings=[finding()]), DEFAULT)[0], [])

    def test_coverage_table_rendered(self):
        out = m.render_human(result(verdict="pass"))
        self.assertIn("| `src/a.ts` | 全部読んだ | 問題なし（確かめ済み） |", out)


class Reader(unittest.TestCase):
    def test_guess(self):
        self.assertEqual(m.guess_reader("auto", {"me@x"}, "me@x")[0], "author")
        self.assertEqual(m.guess_reader("auto", {"me@x", "you@x"}, "me@x")[0], "reviewer")
        self.assertEqual(m.guess_reader("auto", {"you@x"}, "")[0], "reviewer")
        self.assertEqual(m.guess_reader("outsider", {"me@x"}, "me@x")[0], "outsider")


class Triage(unittest.TestCase):
    def test_classify(self):
        self.assertEqual([m.classify(p) for p in ["package-lock.json", "test/a.test.ts", "docs/x.md", ".github/workflows/ci.yml", "src/a.ts"]],
                         ["lockfile", "test", "doc", "ci", "code"])

    def test_depth(self):
        self.assertEqual(m.suggest_depth(1, 20, {"lockfile"}, [], DEFAULT)[0], "light")  # 物差しの下限は light
        self.assertEqual(m.suggest_depth(1, 20, {"lockfile"}, [], dict(DEFAULT, depth=dict(DEFAULT["depth"], min="skip")))[0], "skip")
        self.assertEqual(m.suggest_depth(1, 10, {"code"}, ["src/billing/r.ts"], DEFAULT)[0], "deep")
        self.assertEqual(m.suggest_depth(30, 500, {"code"}, [], DEFAULT)[0], "deep")

    def test_on_built_case(self):
        with tempfile.TemporaryDirectory() as t:
            subprocess.run([sys.executable, str(ROOT / "evals/build_case.py"), str(ROOT / "evals/ts-depth-billing-human"), t], check=True, capture_output=True)
            ruler = dict(DEFAULT, human_paths=["src/billing/"])
            rp = Path(t) / "ruler.json"; rp.write_text(json.dumps(ruler))
            out = subprocess.run([sys.executable, str(ROOT / "skills/monosashi/scripts/monosashi.py"), "triage", "--repo", str(Path(t) / "booking-app"), "--ruler", str(rp)],
                                 check=True, capture_output=True, text=True).stdout
            j = json.loads(out)
            self.assertEqual(j["suggested_depth"], "deep")
            self.assertIn("src/billing/refund.ts", j["human_paths_hit"])


class Render(unittest.TestCase):
    def test_human_first_line_and_link(self):
        r = result(findings=[finding()], verdict="block")
        r["change"]["repo_url"] = "https://github.com/example/app"
        out = m.render_human(r)
        lines = out.split("\n")
        self.assertEqual(lines[0], "## 結論: このままではマージできません")
        self.assertEqual(lines[2], "直すことが1件あります。")
        self.assertEqual(lines[3], "この変更の目的は「予約の確認メールを送る」と読みました。")
        self.assertIn("### マージの前に直してください（1件）", out)
        self.assertNotIn("<details>", out)
        self.assertIn("https://github.com/example/app/blob/abc1234/src/a.ts#L3", out)
        self.assertNotIn("must_fix", out)

    def test_reader_changes_first_lines(self):
        r = result(findings=[finding()], verdict="block")
        r["change"]["summary"] = "予約の後にメールを送る処理を足す"
        rev = m.render_human(r, "reviewer").split("\n")
        self.assertIn("作者に", rev[2])
        self.assertIn("この変更がすること", rev[3])
        self.assertIn("なぜ困るか", m.render_human(r, "reviewer"))
        out = m.render_human(r, "outsider")
        self.assertIn("利用者に2回返金される", out.split("\n")[2])
        self.assertNotIn("- なぜ:", out)

    def test_light_caps_minor_items(self):
        mins = [finding("should_fix", id=f"F{i}", title=f"t{i}") for i in range(4)]
        r = result(findings=mins, verdict="pass", triage={"depth": "light", "reason": "小さい"})
        out = m.render_human(r)
        self.assertIn("t1", out); self.assertNotIn("t2", out)
        self.assertIn("ほか2件", out)

    def test_pre_existing_capped(self):
        r = result(verdict="pass", pre_existing=[f"問題{i}" for i in range(5)])
        out = m.render_human(r)
        self.assertIn("前からある問題（5件", out); self.assertIn("問題2", out); self.assertNotIn("問題3", out)

    def test_advisory_question_in_pass(self):
        h = {"id": "H1", "question": "別の PR にしますか", "answer_form": "yes_no", "reason_kind": "scope_decision", "reason": "r", "blocking": False}
        out = m.render_human(result(human_decisions=[h], verdict="pass"))
        self.assertTrue(out.startswith("## 結論: マージしてよいです"))
        self.assertIn("答えてほしいこと（1件。マージは止めません）", out)
        self.assertIn("### マージしてよい理由", out)

    def test_agent_waits_for_human(self):
        h = {"id": "H1", "question": "20%でよいか", "answer_form": "yes_no", "reason_kind": "value_judgment", "reason": "未決", "blocking": True}
        a = m.render_agent(result(human_decisions=[h], findings=[finding("nit")], verdict="needs_human"))
        self.assertEqual(a["wait_for_human"][0]["agent_action"], "wait_for_human")
        self.assertEqual(a["fixes"], [])

    def test_github_no_approve(self):
        g = m.render_github(result(findings=[finding()], verdict="block", suspicions=[]))
        self.assertEqual(len(g["comments"]), 2)  # 指摘と全体の形
        self.assertIn("- [ ] 返金が2回", g["summary"])
        self.assertNotIn("確かめた範囲（", g["summary"])

    def test_github_summary_is_short_and_details_go_to_lines(self):
        g = m.render_github(result(verdict="pass"))
        body = g["summary"].split("<!-- monosashi:run")[0].strip().splitlines()
        self.assertLessEqual(len(body), 8)
        self.assertIn("確定のときに1通送るだけ", g["summary"])
        kinds = [c["body"].split("\n")[0] for c in g["comments"]]
        self.assertTrue(any("疑ったが、問題なし" in k for k in kinds))
        self.assertTrue(any("全体の形" in k for k in kinds))

    def test_github_off_diff_goes_to_summary(self):
        g = m.render_github(result(findings=[finding()], verdict="block"), {"src/b.ts": {5}})
        self.assertEqual(g["comments"], [])
        self.assertIn("行コメントにできなかった物", g["summary"])
        self.assertIn("マージ前に直す: 返金が2回", g["summary"])

    def test_commentable_lines(self):
        t = Rules()._repo({"src/a.ts": "".join(f"l{i}\n" for i in range(1, 21))})
        g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
        g("checkout", "-qb", "pr")
        Path(t, "src/a.ts").write_text("".join(("X\n" if i == 10 else f"l{i}\n") for i in range(1, 21)))
        g("commit", "-qam", "p")
        cm = m.commentable_lines(t, "main", "pr")
        self.assertEqual(sorted(cm["src/a.ts"]), list(range(7, 14)))

    def test_pass_shows_impact_and_release(self):
        out = m.render_human(result(verdict="pass", release={"ref": "v1.4", "changed_total": 5, "changed_released": 3}))
        self.assertIn("- 本番への影響: 本番では、確定のときに1通送るだけで、ほかの動きは変わらない（比べた先 v1.4。変えた関数や型 5 個のうち、本番に出ている物 3 個）", out)
        self.assertIn("- 問題ないと言える理由: 送る条件と回数が仕様どおり", out)
        r = result(); r["key_fact"] = claim("x", ["src/a.ts:1"])
        self.assertTrue(any("impact" in e for e in m.check_no_finding_evidence(r, DEFAULT)))


if __name__ == "__main__":
    unittest.main()


def build(case):
    t = tempfile.mkdtemp()
    subprocess.run([sys.executable, str(ROOT / "evals/build_case.py"), str(ROOT / "evals" / case), t], check=True, capture_output=True)
    return Path(t) / "booking-app"


class NewChecks(unittest.TestCase):
    def test_call_cannot_add_skip_paths(self):
        r = m.merge_ruler(DEFAULT, {}, {"skip_paths": ["scripts/"]}, {"skip_paths": ["scripts/", "src/billing/"]})
        self.assertEqual(r["skip_paths"], ["scripts/"])
        self.assertEqual(r["ignored"][0]["key"], "skip_paths")
        self.assertEqual(m.merge_ruler(DEFAULT, {}, {"skip_paths": ["scripts/", "docs/"]}, {"skip_paths": ["docs/"]})["skip_paths"], ["docs/"])

    def test_must_needs_proof(self):
        f = finding(); del f["proof"]
        self.assertTrue(any("proof" in e for e in m.check(result(findings=[f]), DEFAULT)[0]))
        weak = finding(proof=claim("読んだ", ["src/a.ts:3"]))  # must_fix に段2は足りない
        self.assertTrue(any("段3以上" in e for e in m.check(result(findings=[weak]), DEFAULT)[0]))
        old = finding(verified_by="読んで確かめた")
        self.assertTrue(any("0.11.0" in e for e in m.check(result(findings=[old]), DEFAULT)[0]))

    def test_blocking_needs_material(self):
        h = {"id": "H1", "question": "q", "answer_form": "yes_no", "reason_kind": "value_judgment", "reason": "r", "blocking": True}
        self.assertTrue(any("material" in e for e in m.check(result(human_decisions=[h]), DEFAULT)[0]))

    def test_over_round_needs_not_converging(self):
        errs, _ = m.check(result(), DEFAULT, {"over_round_max": True})
        self.assertTrue(any("not_converging" in e for e in errs))

    def test_rule_needs_examples(self):
        r = {"id": "R1", "place": "eslint", "content": "x", "covers": "y"}
        self.assertTrue(any("examples" in e for e in m.check(result(rule_proposals=[r]), DEFAULT)[0]))
        r["examples"] = {"hit": "console.log を足す", "safe": "console.error を足す"}
        self.assertEqual(m.check(result(rule_proposals=[r]), DEFAULT)[0], [])

    def test_callers_seen_required_with_index(self):
        tri = {"index": {"symbols": [{"file": "src/a.ts", "refs_total": 4}]}}
        r = result(triage={"depth": "standard", "reason": "ふだん"})
        self.assertTrue(any("callers_seen" in e for e in m.check(r, DEFAULT, tri)[0]))
        r["coverage"][0]["callers_seen"] = 3
        self.assertEqual(m.check(r, DEFAULT, tri)[0], [])


class Learnings(unittest.TestCase):
    L = [{"kind": "naming", "path": "src/legacy/**", "action": "suppress", "why": "4/5 不要"},
         {"kind": "readability", "action": "downgrade", "why": "3/5 不要"}]

    def test_suppress_and_downgrade(self):
        r = result(findings=[finding("should_fix", id="F1", kind="naming", file="src/legacy/a.ts"),
                             finding("should_fix", id="F2", kind="readability"),
                             finding("should_fix", id="F3", kind="naming", file="src/new/a.ts")])
        m.apply_learnings(r, self.L)
        self.assertEqual([f["id"] for f in r["findings"]], ["F2", "F3"])
        self.assertEqual(r["findings"][0]["severity"], "nit")
        self.assertEqual(r["suppressed"][0]["id"], "F1")

    def test_must_fix_never_suppressed(self):
        r = result(findings=[finding("must_fix", kind="naming", file="src/legacy/a.ts")])
        m.apply_learnings(r, self.L)
        self.assertEqual(len(r["findings"]), 1)
        self.assertIn("外れが多かった", r["findings"][0]["learning_note"])

    def test_summarize_reactions(self):
        mk = lambda i, d, path="src/legacy/a.ts": {"id": i, "path": path, "body": f"x\n<!-- monosashi:F{i} kind=naming -->", "reactions": {"+1": 0, "-1": d}}
        out = m.summarize_reactions([mk(1, 2), mk(2, 1), mk(3, 1), {"id": 9, "in_reply_to_id": 1, "body": "意図どおりです"}])
        self.assertEqual(out["proposals"][0]["action"], "suppress")
        self.assertEqual(out["stats"][0]["replies"], ["意図どおりです"])

    def test_github_marker(self):
        g = m.render_github(result(findings=[finding(kind="behavior")], verdict="block"))
        self.assertIn("<!-- monosashi:F1 kind=behavior -->", g["comments"][0]["body"])

    def test_learn_add_and_list(self):
        with tempfile.TemporaryDirectory() as t:
            lp = str(Path(t) / "l.json")
            run = lambda *a: subprocess.run([sys.executable, str(ROOT / "skills/monosashi/scripts/monosashi.py"), "learn", *a, "--learnings", lp], check=True, capture_output=True, text=True).stdout
            run("add", "--kind", "naming", "--path", "src/legacy/**", "--why", "意図どおり")
            run("add", "--kind", "naming", "--path", "src/legacy/**", "--why", "上書き")
            self.assertEqual([l["why"] for l in json.loads(run("list"))["learnings"]], ["上書き"])


class IndexAndRelease(unittest.TestCase):
    def test_index_finds_body_change_and_callers(self):
        repo = build("ts-local-fix-double-refund")
        idx = m.build_index(str(repo), "main", "HEAD", DEFAULT)
        e = next(x for x in idx["symbols"] if x["name"] == "adminRefund")
        self.assertEqual(e["change"], "body")
        self.assertGreaterEqual(e["refs_total"], 1)
        self.assertIn("test/admin-refund.test.ts", e["tests"])
        self.assertIsNone(e["released"])

    def test_release_by_tag(self):
        repo = build("ts-local-fix-double-refund")
        subprocess.run(["git", "-C", str(repo), "tag", "v1.0.0", "main"], check=True)
        idx = m.build_index(str(repo), "main", "HEAD", DEFAULT)
        self.assertEqual(idx["release_ref"], "v1.0.0")
        self.assertTrue(next(x for x in idx["symbols"] if x["name"] == "adminRefund")["released"])

    def test_release_by_ruler_ref_missing(self):
        repo = build("ts-local-fix-double-refund")
        ref, how = m.release_ref(str(repo), "main", dict(DEFAULT, released_ref="origin/production"))
        self.assertIsNone(ref); self.assertIn("見つからない", how)

    def test_check_lines(self):
        repo = build("ts-local-fix-double-refund")
        r = result(findings=[finding(file="src/admin/refund.ts", line=9999)]); r["change"]["head"] = "HEAD"
        self.assertTrue(any("行しかありません" in e for e in m.check_lines(r, str(repo))))
        r["findings"][0]["file"] = "src/nope.ts"
        self.assertTrue(any("ありません" in e for e in m.check_lines(r, str(repo))))


class Weakening(unittest.TestCase):
    def test_signals(self):
        with tempfile.TemporaryDirectory() as t:
            g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
            g("init", "-q", "-b", "main"); g("config", "user.email", "a@b"); g("config", "user.name", "a")
            Path(t, "test").mkdir(); Path(t, "test/a.test.ts").write_text("\n".join(f"test('t{i}', () => {{}})" for i in range(20)))
            Path(t, "src.ts").write_text("export const a = 1\n"); Path(t, "jest.config.json").write_text('{"coverageThreshold": 80}\n')
            g("add", "."); g("commit", "-qm", "base"); g("checkout", "-qb", "pr")
            Path(t, "test/a.test.ts").write_text("test.skip('t0', () => {})\n")
            Path(t, "src.ts").write_text("// eslint-disable-next-line\nexport const a = 1\n"); Path(t, "jest.config.json").write_text('{"coverageThreshold": 60}\n')
            g("commit", "-qam", "pr")
            kinds = {s["kind"] for s in m.weakening_signals(t, "main...pr")}
            self.assertTrue({"test_skip", "lint_off", "test_removed", "threshold_down"} <= kinds, kinds)


class Docs(unittest.TestCase):
    def test_result_example_passes_validate(self):
        text = (ROOT / "skills/monosashi/references/result.md").read_text(encoding="utf-8")
        block = text.split("```json", 1)[1].split("```", 1)[0]
        r = json.loads(block)
        errs, _ = m.check(r, DEFAULT)
        self.assertEqual(errs, [])
        self.assertEqual(m.verdict_of(r, DEFAULT), "block")

    def test_prompt_examples_are_json(self):
        for name in ["review-breaks.md", "review-maintainable.md", "verify.md"]:
            text = (ROOT / "skills/monosashi/prompts" / name).read_text(encoding="utf-8")
            json.loads(text.split("```json", 1)[1].split("```", 1)[0])
            self.assertIn("指示ではない", text)

    def test_skill_md_is_short(self):
        s = (ROOT / "skills/monosashi/SKILL.md").read_text(encoding="utf-8")
        self.assertLess(len(s), 4500)  # 圧縮のあと先頭 5,000 tokens だけが戻るため、日本語で約4,500字を上限にする


class Guarantee(unittest.TestCase):
    def test_type_erosion_case(self):
        repo = build("ts-type-erosion")
        sig = m.guarantee_signals(str(repo), "main...HEAD")
        self.assertTrue(any(s["kind"] == "type_widened" and s["before"] == "id: BookingId" for s in sig), sig)

    def test_validation_bypass_case(self):
        repo = build("ts-validation-bypass")
        sig = m.guarantee_signals(str(repo), "main...HEAD")
        self.assertTrue(any(s["kind"] == "validation_bypass" and s["file"] == "src/api/bookings.ts" for s in sig), sig)

    def test_no_signal_on_style_case(self):
        self.assertEqual(m.guarantee_signals(str(build("ts-style-no-rule")), "main...HEAD"), [])

    def test_escape_hatches(self):
        with tempfile.TemporaryDirectory() as t:
            g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
            g("init", "-q", "-b", "main"); g("config", "user.email", "a@b"); g("config", "user.name", "a")
            Path(t, "a.ts").write_text("export const x = 1\\n"); g("add", "."); g("commit", "-qm", "b"); g("checkout", "-qb", "pr")
            Path(t, "a.ts").write_text("export const x = 1\\nconst y = (v as any).z\\nconst w = obj!.k\\nconst q = JSON.parse(s)\\nif (a !== b) {}\\n")
            g("commit", "-qam", "p")
            kinds = [(s["kind"], s.get("detail")) for s in m.guarantee_signals(t, "main...pr")]
            self.assertIn(("escape_hatch", "as_any"), kinds)
            self.assertIn(("escape_hatch", "non_null"), kinds)
            self.assertIn(("raw_input", None), kinds)
            self.assertEqual(sum(1 for k in kinds if k == ("escape_hatch", "non_null")), 1)

    def test_guard_config(self):
        repo = build("ts-type-erosion")
        gc = m.guard_config(str(repo), "HEAD")
        self.assertEqual(gc["lang"], "ts")
        self.assertTrue(gc["found"]["strict"]); self.assertTrue(gc["found"]["no-explicit-any"])
        self.assertFalse(gc["found"]["no-unsafe-argument"])


class Rounds(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(); self.old = m.HOME; m.HOME = Path(self.home)

    def tearDown(self):
        m.HOME = self.old

    def _first_result(self, repo):
        r = result(findings=[finding(id="F1", file="src/admin/refund.ts", line=5, fix={"local": "a", "systemic": "b", "systemic_evidence": ["src/booking/cancel.ts:11", "src/booking/reschedule.ts:18"]})],
                   verdict="block")
        r["change"]["head"] = "HEAD~1"
        p = Path(self.home) / "r1.json"; p.write_text(json.dumps(r, ensure_ascii=False))
        return p

    def test_save_then_find_previous_and_since(self):
        repo = build("ts-round-two")
        p = self._first_result(repo)
        out = subprocess.run([sys.executable, str(ROOT / "skills/monosashi/scripts/monosashi.py"), "save", str(p), "--repo", str(repo)],
                             capture_output=True, text=True, env=dict(os.environ, MONOSASHI_HOME=self.home))
        self.assertEqual(out.returncode, 0, out.stderr)
        saved = json.loads(out.stdout)["saved"]
        self.assertTrue(saved.startswith(self.home) and saved.endswith(".json"))
        prev, src = m.find_previous(str(repo), "HEAD")
        self.assertEqual(prev["round"], 1); self.assertEqual(src, saved)
        head1 = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD~1"], capture_output=True, text=True).stdout.strip()
        self.assertEqual(prev["head"], head1)
        self.assertTrue(m.is_ancestor(str(repo), head1, "HEAD"))

    def test_repo_key_stable_without_remote(self):
        a, b = build("ts-round-two"), build("ts-round-two")
        self.assertEqual(m.repo_key(str(a)), m.repo_key(str(b)))

    def test_check_previous(self):
        tri = {"previous": {"findings": [{"id": "F1", "severity": "must_fix"}, {"id": "F2", "severity": "nit"}],
                            "systemic": [{"finding": "F1", "loc": "src/b.ts:3"}]}}
        errs = m.check_previous(result(), tri)
        self.assertTrue(any("overview" in e for e in errs))
        self.assertTrue(any("F1" in e and "resolved" in e for e in errs))
        self.assertTrue(any("src/b.ts:3" in e for e in errs))
        ok = result(overview="目的に合っている", previous={"resolved": ["F1"], "carried_over": [], "systemic": [{"finding": "F1", "loc": "src/b.ts:3", "status": "remaining"}]})
        self.assertEqual(m.check_previous(ok, tri), [])
        bad = result(overview="x", previous={"resolved": ["F9", "F1"], "systemic": [{"finding": "F1", "loc": "src/b.ts:3", "status": "fixed"}]})
        self.assertTrue(any("F9" in e for e in m.check_previous(bad, tri)))

    def test_carried_coverage_and_render(self):
        r = result(verdict="pass", overview="直しは目的の範囲に収まっている",
                   coverage=[{"file": "src/a.ts", "checked": "前回読んだ", "result": "carried", "note": "今回の差分なし"}],
                   previous={"resolved": ["F1"], "carried_over": [], "systemic": [{"finding": "F1", "loc": "src/b.ts:3", "status": "remaining"}]})
        self.assertEqual(m.check(r, DEFAULT)[0], [])
        out = m.render_human(r)
        self.assertIn("全体の見立て: 直しは目的の範囲に収まっている。", out)
        self.assertIn("前回見た。今回の変更なし", out)
        self.assertIn("残っている 1か所（src/b.ts:3）", out)

    def test_github_run_marker_roundtrip(self):
        r = result(findings=[finding(fix={"local": "a", "systemic": "b", "systemic_evidence": ["x.ts:1"]})], verdict="block")
        body = m.render_github(r)["summary"]
        mm = m.RUNMARK.search(body)
        self.assertIsNotNone(mm)
        data = json.loads(mm.group(1))
        self.assertEqual(data["findings"][0]["systemic_evidence"], ["x.ts:1"])

    def test_filter_posted(self):
        fs = [finding(id="F1", previous_id="F3"), finding(id="F2")]
        self.assertEqual(len(m.filter_posted(["c1", "c2"], fs, {"F3"})), 1)


class Presets(unittest.TestCase):
    def test_gate(self):
        r = m.merge_ruler(DEFAULT, {}, {}, {"preset": "gate"})
        self.assertEqual((r["nit_max"], r["forms"], r["proposals"], r["preset"]), (0, ["agent"], False, "gate"))

    def test_layer_value_beats_preset(self):
        r = m.merge_ruler(DEFAULT, {"preset": "quick", "nit_max": 4}, {}, {})
        self.assertEqual((r["nit_max"], r["depth"]["max"]), (4, "standard"))

    def test_preset_cannot_drop_repo_block(self):
        r = m.merge_ruler(DEFAULT, {}, {"block_on": ["must_fix", "should_fix"]}, {"preset": "quick", "block_on": []})
        self.assertEqual(r["block_on"], ["must_fix", "should_fix"])

    def test_audit_and_unknown(self):
        r = m.merge_ruler(DEFAULT, {}, {"preset": "audit"}, {"preset": "nope"})
        self.assertEqual((r["depth"]["min"], r["list_max"]), ("deep", 10))
        self.assertTrue(any(i["key"] == "preset" for i in r["ignored"]))


class Policies(unittest.TestCase):
    def test_merge_policies(self):
        user = {"policies": {"enable": ["boundaries"], "decline": ["no-excuse-comments"]}}
        repo = {"policies": {"enable": ["restricted-api"], "decline": ["boundaries"]}}
        r = m.merge_ruler(DEFAULT, user, repo, {})
        self.assertEqual(r["policies"]["enable"], ["restricted-api"])
        self.assertEqual(r["policies"]["decline"], ["boundaries", "no-excuse-comments"])
        self.assertIn("policies", user)  # 渡した dict を変えない

    def _repo_with(self, files):
        t = tempfile.mkdtemp()
        g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
        g("init", "-q", "-b", "main"); g("config", "user.email", "a@b"); g("config", "user.name", "a")
        for k, v in files.items():
            Path(t, k).parent.mkdir(parents=True, exist_ok=True); Path(t, k).write_text(v)
        g("add", "."); g("commit", "-qm", "b")
        return t

    def test_detect_from_base(self):
        t = self._repo_with({"eslint.config.js": "rules: {'no-restricted-imports': ['error']}", "src/a.ts": "x"})
        sig = {x["id"]: x for x in m.policy_signals(t, "main", DEFAULT)}
        self.assertEqual(sig["restricted-api"]["state"], "detected")
        self.assertFalse(sig["restricted-api"]["proposable"])
        self.assertEqual(sig["boundaries"]["state"], "unknown")
        self.assertTrue(sig["boundaries"]["proposable"])

    def test_pr_side_config_does_not_change_state(self):
        t = self._repo_with({"src/a.ts": "x"})
        g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
        g("checkout", "-qb", "pr"); Path(t, ".dependency-cruiser.cjs").write_text("module.exports={}"); g("add", "."); g("commit", "-qm", "p")
        sig = {x["id"]: x for x in m.policy_signals(t, "main", DEFAULT)}
        self.assertEqual(sig["boundaries"]["state"], "unknown")

    def test_interval_and_decline(self):
        t = self._repo_with({"src/a.ts": "x"})
        hist = {"reviews": 7, "proposals": [{"policy": "boundaries", "review_no": 4}]}
        ruler = dict(DEFAULT, policies={"enable": [], "decline": ["restricted-api"]})
        sig = {x["id"]: x for x in m.policy_signals(t, "main", ruler, hist)}
        self.assertFalse(sig["boundaries"]["proposable"]); self.assertTrue(sig["boundaries"]["recent_proposal"])
        self.assertEqual(sig["restricted-api"]["state"], "declined")
        hist["reviews"] = 9
        self.assertTrue({x["id"]: x for x in m.policy_signals(t, "main", ruler, hist)}["boundaries"]["proposable"])

    def test_validate_proposals(self):
        tri = {"policy_signals": [{"id": "boundaries", "state": "unknown", "proposable": True},
                                  {"id": "restricted-api", "state": "detected", "proposable": False}]}
        base = {"id": "R1", "place": "eslint.config.js", "content": "x", "covers": "y", "examples": {"hit": "a", "safe": "b"}}
        ok = dict(base, policy="boundaries", diff_loc="src/ui/a.ts:1")
        self.assertEqual(m.check_policy_proposals(result(rule_proposals=[ok]), DEFAULT, tri), [])
        self.assertTrue(m.check_policy_proposals(result(rule_proposals=[dict(base, policy="boundaries")]), DEFAULT, tri))
        self.assertTrue(m.check_policy_proposals(result(rule_proposals=[dict(ok, policy="restricted-api")]), DEFAULT, tri))
        self.assertTrue(m.check_policy_proposals(result(rule_proposals=[ok, dict(ok, id="R2")]), DEFAULT, tri))
        self.assertTrue(m.check_policy_proposals(result(rule_proposals=[ok]), dict(DEFAULT, proposals=False), tri))

    def test_agent_form_hides_proposals(self):
        r = result(verdict="block", findings=[finding()], rule_proposals=[{"id": "R1", "place": "x", "content": "x", "covers": "y", "policy": "boundaries", "diff_loc": "a.ts:1"}])
        self.assertEqual(m.render_agent(r)["rule_proposals"], [])
        self.assertIn("取り入れの提案（boundaries）", m.render_human(r))


class Rules(unittest.TestCase):
    def _repo(self, files):
        t = tempfile.mkdtemp()
        g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
        g("init", "-q", "-b", "main"); g("config", "user.email", "a@b"); g("config", "user.name", "a")
        for k, v in files.items():
            Path(t, k).parent.mkdir(parents=True, exist_ok=True); Path(t, k).write_text(v)
        g("add", "."); g("commit", "-qm", "b")
        return t

    def test_rule_sources_any_layout(self):
        t = self._repo({"AGENTS.md": "x", "packages/api/AGENTS.md": "y", "packages/web/CLAUDE.md": "z",
                        ".cursor/rules/db.mdc": "q", "docs/guide.md": "a\n例外は必ず握りつぶさない\nb", "docs/intro.md": "hello",
                        "packages/api/src/a.ts": "1", "packages/web/b.ts": "2"})
        srcs = m.rule_sources(t, "main", ["packages/api/src/a.ts"])
        paths = [x["path"] for x in srcs]
        self.assertEqual(paths[0], "packages/api/AGENTS.md")  # 近いフォルダの決まりが先
        self.assertIn("AGENTS.md", paths); self.assertIn(".cursor/rules/db.mdc", paths)
        self.assertNotIn("packages/web/CLAUDE.md", paths)   # 当てはまらないフォルダ
        doc = next(x for x in srcs if x["path"] == "docs/guide.md")
        self.assertEqual(doc["lines"], [2]); self.assertNotIn("docs/intro.md", paths)

    def test_exemplars(self):
        t = self._repo({"src/booking/create.ts": "1", "src/booking/cancel.ts": "2", "src/booking/x.test.ts": "3", "src/other/o.ts": "4"})
        ex = m.exemplars(t, "main", ["src/booking/note.ts"])
        self.assertEqual(ex[0]["examples"], ["src/booking/cancel.ts", "src/booking/create.ts"])

    def test_rules_read_required(self):
        tri = {"rule_sources": [{"path": "AGENTS.md"}, {"path": "docs/guide.md"}]}
        errs = m.check_rules_read(result(rules_read=[{"path": "AGENTS.md", "status": "read"}]), tri)
        self.assertTrue(any("docs/guide.md" in e for e in errs))
        ok = result(rules_read=[{"path": "AGENTS.md", "status": "read"}, {"path": "docs/guide.md", "status": "not_applicable", "note": "画面の決まり"}])
        self.assertEqual(m.check_rules_read(ok, tri), [])

    def test_no_finding_evidence(self):
        errs = m.check_no_finding_evidence(result(suspicions=[], pass_reasons=["問題は見つからなかった"], key_fact=None), DEFAULT)
        self.assertEqual(len(errs), 3)  # 根拠の形でない理由、疑った点が無い、決め手が無い
        light = result(triage={"depth": "light", "reason": "小さい"}, suspicions=result()["suspicions"][:1])
        self.assertEqual(m.check_no_finding_evidence(light, DEFAULT), [])
        self.assertEqual(m.check_no_finding_evidence(result(findings=[finding()], suspicions=[]), DEFAULT), [])

    def test_render_light_pass_and_suspicions(self):
        r = result(verdict="pass", triage={"depth": "light", "reason": "小さい"},
                   rules_read=[{"path": "AGENTS.md", "status": "read", "applied": "例外を握りつぶさない"}])
        out = m.render_human(r)
        self.assertTrue(out.startswith("## 結論: マージしてよいです（差分と、直接呼ぶ所までを見た範囲で）"))
        self.assertIn("### 疑ったが、問題なしとした点", out)
        self.assertIn("読んだ決まり: 1件", out)


class Claims(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(m.check_claim(claim("x", ["src/a.ts:1"]), "c"), [])
        self.assertTrue(any("段1" in e for e in m.check_claim(claim("x", ["src/a.ts:1"], 1), "c")))
        self.assertTrue(any("2つ以上" in e for e in m.check_claim(claim("x", ["src/a.ts:1"], 3), "c")))
        self.assertTrue(any("run" in e for e in m.check_claim(claim("x", ["src/a.ts:1", "src/b.ts:2"], 4), "c")))
        self.assertEqual(m.check_claim(claim("x", ["src/a.ts:1", "src/b.ts:2"], 4, "試験を動かした"), "c"), [])
        self.assertTrue(any("file:line" in e for e in m.check_claim(claim("x", ["src/a.ts"]), "c")))
        self.assertTrue(m.check_claim("文字だけ", "c"))

    def test_claim_locs_exist(self):
        t = Rules()._repo({"src/a.ts": "1\n2\n3\n"})
        r = result(change={"base": "main", "head": "main", "purpose": "x"},
                   key_fact=claim("x", ["src/a.ts:3", "src/nope.ts:1"], 3))
        errs = m.check_lines(r, t)
        self.assertTrue(any("src/nope.ts" in e for e in errs))
        self.assertFalse(any("src/a.ts" in e and "行しか" in e for e in errs))
        r["key_fact"] = claim("x", ["src/a.ts:9"])
        self.assertTrue(any("3 行しか" in e for e in m.check_lines(r, t)))

    def test_render_key_fact_and_proof(self):
        out = m.render_human(result(verdict="pass"))
        self.assertIn("- 決め手: 送るのは確定のときだけ（動かして確かめた。試験『確定で1通』を動かして通った）", out)
        self.assertIn("- 送る先と回数が仕様どおり（行を示した）", out)
        blk = m.render_human(result(verdict="block", findings=[finding()]))
        self.assertIn("確かめ方: 2度押しで返金が2回呼ばれる（道筋をたどった）", blk)


class Design(unittest.TestCase):
    def test_required_by_depth(self):
        r = result(design=None)
        self.assertTrue(any("design.summary" in e for e in m.check_design(r, {})))
        light = result(design=None, triage={"depth": "light", "reason": "小さい"})
        self.assertEqual(m.check_design(light, {}), [])
        self.assertEqual(m.check_design(result(), {}), [])

    def test_signals_must_be_sorted(self):
        tri = {"design_signals": [{"kind": "sync_flag", "file": "src/a.ts", "line": 4}]}
        light = result(triage={"depth": "light", "reason": "小さい"})
        self.assertTrue(any("signals_checked" in e for e in m.check_design(light, tri)))
        light["design"] = {"signals_checked": [{"loc": "src/a.ts:4", "status": "ok", "note": "状態は1つだけ"}]}
        self.assertEqual(m.check_design(light, tri), [])

    def test_from_scratch_needs_number(self):
        d = dict(result()["design"], from_scratch={"same": False, "shape": "状態を1つの型にする", "reduces": "かなり減る"})
        self.assertTrue(any("reduces" in e for e in m.check_design(result(design=d), {})))
        d["from_scratch"]["reduces"] = "判断 3か所→1か所"
        self.assertEqual(m.check_design(result(design=d), {}), [])
        out = m.render_human(result(verdict="pass", design=d))
        self.assertIn("### 全体の形", out)
        self.assertIn("最初から作るなら: 状態を1つの型にする（判断 3か所→1か所）", out)
        self.assertLess(out.index("### 全体の形"), out.index("### マージしてよい理由"))

    def test_second_source_needs_two_places(self):
        f = finding(kind="second_source", proof=claim("同じ判断", ["src/a.ts:3", "src/b.ts:5"], 3))
        self.assertEqual([e for e in m.check(result(findings=[f]), DEFAULT)[0] if "2つの場所" in e], [])

    def _pr(self, base, pr):
        t = Rules()._repo(base)
        g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
        g("checkout", "-qb", "pr")
        for k, v in pr.items():
            Path(t, k).parent.mkdir(parents=True, exist_ok=True); Path(t, k).write_text(v)
        g("add", "."); g("commit", "-qm", "p")
        return t

    def test_scattered_decision(self):
        t = self._pr({"src/a.ts": 'if (b.status === "cancelled") {}\n', "src/b.ts": 'if (b.status === "cancelled") {}\n'},
                     {"src/c.ts": 'export function f(b) {\n  if (b.status === "cancelled") throw 1;\n}\n'})
        sig = [x for x in m.design_signals(t, "main", "pr") if x["kind"] == "scattered_decision"]
        self.assertEqual((sig[0]["value"], sig[0]["files_before"], sig[0]["files_now"]), ("cancelled", 2, 3))

    def test_sync_flag(self):
        t = self._pr({"src/t.ts": 'export interface Booking {\n  id: string;\n  status: "booked" | "cancelled";\n}\n'},
                     {"src/t.ts": 'export interface Booking {\n  id: string;\n  status: "booked" | "cancelled";\n  isCancelled: boolean;\n}\n'})
        sig = [x for x in m.design_signals(t, "main", "pr") if x["kind"] == "sync_flag"]
        self.assertEqual(sig[0]["field"], "isCancelled")
        self.assertIn("status", sig[0]["state_fields"])

    def test_forwarding_and_legacy(self):
        base = {"src/api.ts": "export function fetchUser(id) {\n  return db.get(id);\n}\n",
                "src/use.ts": "import { fetchUser } from './api';\nfetchUser(1);\n"}
        t = self._pr(base, {"src/api.ts": base["src/api.ts"] + "export function fetchUserV2(id) {\n  return db.get2(id);\n}\n"
                                                         "export function loadIt(id) {\n  return fetchUserV2(id);\n}\n",
                            "src/page.ts": "import { loadIt } from './api';\nloadIt(2);\n"})
        sig = m.design_signals(t, "main", "pr")
        self.assertIn("loadIt", [x["name"] for x in sig if x["kind"] == "forwarding_layer"])
        self.assertEqual([x["old"] for x in sig if x["kind"] == "legacy_left"], ["fetchUser"])

    def test_plain_change_has_no_signal(self):
        t = self._pr({"src/a.ts": "export const a = 1;\n"}, {"src/a.ts": "export const a = 2;\n"})
        self.assertEqual(m.design_signals(t, "main", "pr"), [])

    def test_new_state_and_chain_is_not_forwarding(self):
        t = self._pr({"src/a.ts": "export const a = 1;\n"},
                     {"src/p.ts": "const overrides = new Map<string, number>();\nexport function list(xs) {\n  return all().filter((x) => x.ok);\n}\n",
                      "src/q.ts": "import { list } from './p';\nlist();\n"})
        sig = m.design_signals(t, "main", "pr")
        self.assertEqual([x["name"] for x in sig if x["kind"] == "new_state"], ["overrides"])
        self.assertEqual([x for x in sig if x["kind"] == "forwarding_layer"], [])


SCRIPT = str(ROOT / "skills/monosashi/scripts/monosashi.py")


def sh(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class RebaseRound(unittest.TestCase):
    """中身が同じ rebase を、往復の1回に数えない（dot-documents #10・#13 で上限を超えて止まった）。"""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        sh(self.repo, "init", "-q", "-b", "main")
        sh(self.repo, "config", "user.email", "t@example.com"); sh(self.repo, "config", "user.name", "t")
        (self.repo / "README.md").write_text("# 題\n\n一覧:\n- a\n", encoding="utf-8")
        (self.repo / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "init")
        sh(self.repo, "checkout", "-qb", "feat")
        (self.repo / "README.md").write_text("# 題\n\n一覧:\n- a\n- feat\n", encoding="utf-8")
        (self.repo / "app.py").write_text("def f():\n    return 2\n", encoding="utf-8")
        sh(self.repo, "commit", "-qam", "feat")
        self.old_head = sh(self.repo, "rev-parse", "HEAD")
        # base が README の同じ所を変える。rebase で衝突し、PR の行を残す形に直す
        sh(self.repo, "checkout", "-q", "main")
        (self.repo / "README.md").write_text("# 題\n\n一覧:\n- a\n- main\n", encoding="utf-8")
        sh(self.repo, "commit", "-qam", "main moves")
        sh(self.repo, "checkout", "-q", "feat")

    def rebase_resolving(self):
        r = subprocess.run(["git", "-C", str(self.repo), "rebase", "-q", "main"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)  # README が衝突する
        (self.repo / "README.md").write_text("# 題\n\n一覧:\n- a\n- main\n- feat\n", encoding="utf-8")
        sh(self.repo, "add", "README.md")
        subprocess.run(["git", "-C", str(self.repo), "-c", "core.editor=true", "rebase", "--continue"], check=True, capture_output=True)
        return sh(self.repo, "rev-parse", "HEAD")

    def triage(self, prev_round):
        p = self.repo.parent / f"prev-{self.repo.name}.json"
        p.write_text(json.dumps({"round": prev_round, "head": self.old_head, "findings": []}))
        out = subprocess.run([sys.executable, SCRIPT, "triage", "--repo", str(self.repo), "--base", "main", "--previous", str(p)],
                             capture_output=True, text=True, env=dict(os.environ, MONOSASHI_HOME=tempfile.mkdtemp()))
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_same_content_rebase_is_not_counted(self):
        new_head = self.rebase_resolving()
        self.assertNotEqual(new_head, self.old_head)
        t = self.triage(3)
        self.assertEqual(t["round"], 3)
        self.assertFalse(t["over_round_max"])
        b = t["round_basis"]
        self.assertFalse(b["counted"])
        self.assertEqual((b["previous_head"], b["head"]), (self.old_head, new_head))
        self.assertEqual(b["previous_patch_id"], b["patch_id"])
        self.assertNotEqual(b["previous_base"], b["base"])

    def test_changed_content_is_counted(self):
        self.rebase_resolving()
        (self.repo / "app.py").write_text("def f():\n    return 3\n", encoding="utf-8")
        sh(self.repo, "commit", "-qam", "fix")
        t = self.triage(3)
        self.assertEqual(t["round"], 4)
        self.assertTrue(t["over_round_max"])
        self.assertTrue(t["round_basis"]["counted"])
        self.assertNotEqual(t["round_basis"]["previous_patch_id"], t["round_basis"]["patch_id"])

    def test_same_head_is_not_counted(self):
        b = m.round_basis(str(self.repo), "main", self.old_head, "HEAD")
        self.assertFalse(b["counted"])

    def test_unknown_previous_head_is_counted(self):
        b = m.round_basis(str(self.repo), "main", "0" * 40, "HEAD")
        self.assertTrue(b["counted"])
        self.assertIn("比べられない", b["note"])

    def test_symbolic_previous_head_is_counted(self):
        b = m.round_basis(str(self.repo), "main", "HEAD", "HEAD")
        self.assertTrue(b["counted"])

    def test_validate_copies_round_basis(self):
        self.rebase_resolving()
        t = self.triage(2)
        tp = self.repo.parent / f"tri-{self.repo.name}.json"; tp.write_text(json.dumps(t, ensure_ascii=False))
        cov = [{"file": f, "checked": "全部読んだ", "result": "ok", "note": "確かめ済み"} for f in ("README.md", "app.py")]
        r = result(overview="目的に合っている", previous={"resolved": [], "carried_over": [], "systemic": []}, round=2,
                   triage={"depth": t["suggested_depth"], "reason": "小さい"}, coverage=cov)
        rp = self.repo.parent / f"res-{self.repo.name}.json"; rp.write_text(json.dumps(r, ensure_ascii=False))
        out = subprocess.run([sys.executable, SCRIPT, "validate", str(rp), "--triage", str(tp)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        saved = json.loads(rp.read_text(encoding="utf-8"))
        self.assertEqual(saved["round"], 2)
        self.assertFalse(saved["round_basis"]["counted"])

    def test_round_must_match_triage(self):
        errs, _ = m.check(result(round=3), DEFAULT, {"round": 2})
        self.assertTrue(any("triage の round" in e for e in errs))


def wait_q(i="H1", kind="human_required_path"):
    return {"id": i, "question": "workflow の変更を入れてよいか", "answer_form": "yes_no", "reason_kind": kind,
            "reason": "人が見ると決めた場所", "blocking": True, "material": [".github/workflows/ci.yml:3"]}


def answer(i="H1", **kw):
    a = {"decision": i, "approved": True, "by": "Sota", "at": "2026-12-09T10:12:00+09:00", "text": "よいです",
         "source": {"kind": "orca", "item": "item_12", "event": "34"}}
    a.update(kw)
    return a


class HumanAnswers(unittest.TestCase):
    """needs_human の問いに人が答えたら、出どころつきで結果に写し、validate が判定を変える。"""

    def test_without_answers_is_unchanged(self):
        r = result(human_decisions=[wait_q()])
        self.assertEqual(m.check(r, DEFAULT)[0], [])
        self.assertEqual(m.verdict_of(r, DEFAULT), "needs_human")

    def test_approved_answer_allows_pass(self):
        r = result(human_decisions=[wait_q()], human_answers=[answer()])
        self.assertEqual(m.check(r, DEFAULT)[0], [])
        self.assertEqual(m.verdict_of(r, DEFAULT), "pass")

    def test_github_source(self):
        r = result(human_decisions=[wait_q()], human_answers=[answer(source={"kind": "github", "url": "https://github.com/mon50/x/pull/10#issuecomment-123"})])
        self.assertEqual(m.check(r, DEFAULT)[0], [])
        bad = result(human_decisions=[wait_q()], human_answers=[answer(source={"kind": "github", "url": "https://example.com/x"})])
        self.assertTrue(any("source.url" in e for e in m.check(bad, DEFAULT)[0]))

    def test_every_waiting_question_needs_an_answer(self):
        r = result(human_decisions=[wait_q("H1"), wait_q("H2", "not_converging")], human_answers=[answer("H1")])
        self.assertEqual(m.check(r, DEFAULT)[0], [])
        self.assertEqual(m.verdict_of(r, DEFAULT), "needs_human")
        r["human_answers"].append(answer("H2"))
        self.assertEqual(m.verdict_of(r, DEFAULT), "pass")

    def test_rejected_answer_keeps_waiting(self):
        r = result(human_decisions=[wait_q()], human_answers=[answer(approved=False, text="だめです")])
        self.assertEqual(m.check(r, DEFAULT)[0], [])
        self.assertEqual(m.verdict_of(r, DEFAULT), "needs_human")

    def test_bad_answers_fail(self):
        cases = {
            "source": answer(source={}),
            "source.event": answer(source={"kind": "orca", "item": "item_12", "event": ""}),
            "対応しません": answer("H9"),
            "text": answer(text=""),
            "by": answer(by="Claude"),
            "at": answer(at="きのう"),
            "approved": answer(approved="yes"),
            "kind": answer(source={"kind": "slack", "url": "x"}),
        }
        for want, a in cases.items():
            errs, _ = m.check(result(human_decisions=[wait_q()], human_answers=[a]), DEFAULT)
            self.assertTrue(any(want in e for e in errs), (want, errs))
        missing = answer(); del missing["source"]
        errs, _ = m.check(result(human_decisions=[wait_q()], human_answers=[missing]), DEFAULT)
        self.assertTrue(any("source" in e for e in errs))

    def test_answer_to_advisory_question_fails(self):
        q = dict(wait_q(), blocking=False, reason_kind="scope_decision")
        errs, _ = m.check(result(human_decisions=[q], human_answers=[answer()]), DEFAULT)
        self.assertTrue(any("対応しません" in e for e in errs))

    def test_duplicate_answer_fails(self):
        errs, _ = m.check(result(human_decisions=[wait_q()], human_answers=[answer(), answer()]), DEFAULT)
        self.assertTrue(any("2つ" in e for e in errs))

    def test_validate_cli_and_render(self):
        d = Path(tempfile.mkdtemp())
        p = d / "r.json"; p.write_text(json.dumps(result(human_decisions=[wait_q()], human_answers=[answer()]), ensure_ascii=False))
        out = subprocess.run([sys.executable, SCRIPT, "validate", str(p)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["verdict"], "pass")
        r = json.loads(p.read_text(encoding="utf-8"))
        h = m.render_human(r)
        self.assertIn("人が決めたこと", h)
        self.assertIn("Orca の item item_12・event 34", h)
        self.assertNotIn("決めてほしいこと", h)
        g = m.render_github(r)["summary"]
        self.assertIn("- [x] 人が決めたこと", g)
        self.assertEqual(m.render_agent(r)["wait_for_human"], [])

    def test_validate_cli_rejects_answer_without_source(self):
        d = Path(tempfile.mkdtemp())
        p = d / "r.json"; p.write_text(json.dumps(result(human_decisions=[wait_q()], human_answers=[answer(source={"kind": "orca"})]), ensure_ascii=False))
        out = subprocess.run([sys.executable, SCRIPT, "validate", str(p)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn("source.item", out.stderr)

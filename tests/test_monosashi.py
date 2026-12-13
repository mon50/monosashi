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
                    "from_scratch": {"same": True}},
         "deploy": {"merge_reaches": "unknown", "how": "CI にも README にも書かれていない"}}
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


def new_repo():
    repo = Path(tempfile.mkdtemp())
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "config", "user.email", "t@example.com"); sh(repo, "config", "user.name", "t")
    return repo


def commit_on(repo, ref, files, msg="c"):
    """ref から枝を作り、files を書いて commit する。commit の番号を返す。"""
    sh(repo, "checkout", "-q", "--detach", ref)
    for name, text in files.items():
        (repo / name).write_text(text, encoding="utf-8")
    sh(repo, "add", "-A"); sh(repo, "commit", "-qm", msg)
    return sh(repo, "rev-parse", "HEAD")


BODY = "".join(f"line{i}\n" for i in range(1, 21))


class RebaseRound(unittest.TestCase):
    """中身が同じ rebase を、往復の1回に数えない（文書の repo の PR で、上限を超えて止まった）。
    中身が少しでも違えば（行の位置、空白、字下げ、末尾の改行）数える。確かめられなければ数える。"""

    def setUp(self):
        self.repo = new_repo()
        self.base0 = self._init()

    def _init(self):
        (self.repo / "README.md").write_text("# 題\n\n一覧:\n- a\n", encoding="utf-8")
        (self.repo / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        (self.repo / "body.txt").write_text(BODY, encoding="utf-8")
        (self.repo / "far.txt").write_text("far\n", encoding="utf-8")
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "init")
        return sh(self.repo, "rev-parse", "HEAD")

    def basis(self, prev, cur, base="main"):
        return m.round_basis(str(self.repo), base, prev, cur)

    def test_rebase_over_distant_change_is_not_counted(self):
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        main2 = commit_on(self.repo, self.base0, {"far.txt": "far moved\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        new = commit_on(self.repo, main2, {"app.py": "def f():\n    return 2\n"})
        b = self.basis(old, new)
        self.assertFalse(b["counted"], b)
        self.assertEqual((b["previous_head"], b["head"]), (old, new))
        self.assertEqual(b["previous_patch_id"], b["patch_id"])
        self.assertNotEqual(b["previous_base"], b["base"])

    def test_base_change_near_pr_lines_is_counted(self):
        # README の衝突を直した rebase。base が PR の行の3行以内を変えたので、安全な側に倒して数える
        old = commit_on(self.repo, self.base0, {"README.md": "# 題\n\n一覧:\n- a\n- feat\n"})
        main2 = commit_on(self.repo, self.base0, {"README.md": "# 題\n\n一覧:\n- a\n- main\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        new = commit_on(self.repo, main2, {"README.md": "# 題\n\n一覧:\n- a\n- main\n- feat\n"})
        # 1.0.0 から: 文脈を比べないので、隣に base の行が増えただけの衝突の直しは数えない（文書の repo で上限を超えて止まった）
        b = self.basis(old, new)
        self.assertFalse(b["counted"], b)
        # 足した行を、base に前からある別の行の隣へ動かしたら数える
        moved = commit_on(self.repo, main2, {"README.md": "# 題\n- feat\n\n一覧:\n- a\n- main\n"})
        self.assertTrue(self.basis(old, moved)["counted"])
        # 足した行の中身を変えたら数える
        changed = commit_on(self.repo, main2, {"README.md": "# 題\n\n一覧:\n- a\n- main\n- feat2\n"})
        self.assertTrue(self.basis(old, changed)["counted"])

    def test_base_changes_neighbor_line(self):
        # main が PR の隣の行を書き換えた（衝突しない）。PR の行と置き場所は同じなので数えない
        old = commit_on(self.repo, self.base0, {"README.md": "# 題\n\n一覧:\n- a\n- feat\n"})
        main2 = commit_on(self.repo, self.base0, {"README.md": "# 題\n\n一覧:\n- a（直した）\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        new = commit_on(self.repo, main2, {"README.md": "# 題\n\n一覧:\n- a（直した）\n- feat\n"})
        b = self.basis(old, new)
        self.assertFalse(b["counted"], b)
        self.assertEqual(b["previous_patch_id"], b["patch_id"])
        # 同じ base の上で、PR の行の位置だけを前からある行の隣へ動かしたら数える
        moved = commit_on(self.repo, main2, {"README.md": "# 題\n- feat\n\n一覧:\n- a（直した）\n"})
        self.assertTrue(self.basis(old, moved)["counted"])

    PAY = "def pay(u):\n    u = load(u)\n    return run(u)\n\n\ndef admin(u):\n    u = load(u)\n    return run(u)\n"
    IN_PAY = "def pay(u):\n    u = load(u)\n    check(u)\n    return run(u)\n\n\ndef admin(u):\n    u = load(u)\n    return run(u)\n"
    IN_ADMIN = "def pay(u):\n    u = load(u)\n    return run(u)\n\n\ndef admin(u):\n    u = load(u)\n    check(u)\n    return run(u)\n"

    def _pay_move(self, base_ref):
        # pay() の check(u) を admin() へ動かす。動かした先の上と下の行は、動かす前と同じ字面
        return commit_on(self.repo, base_ref, {"pay.py": self.IN_PAY})

    def test_move_to_same_looking_place_is_counted(self):
        # レビューの再現: base が変わっていない回は、文脈3行つきで比べるので数える（0.13.0 と同じ）
        (self.repo / "pay.py").write_text(self.PAY, encoding="utf-8")
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "pay")
        base = sh(self.repo, "rev-parse", "HEAD")  # main がここまで進む
        old = self._pay_move(base)
        new = commit_on(self.repo, base, {"pay.py": self.IN_ADMIN})
        b = self.basis(old, new)
        self.assertTrue(b["counted"], b)
        # base が離れた所で変わった回も、行番号を写して比べるので数える
        main2 = commit_on(self.repo, base, {"far.txt": "far moved\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        new2 = commit_on(self.repo, main2, {"pay.py": self.IN_ADMIN})
        b = self.basis(old, new2)
        self.assertTrue(b["counted"], b)
        self.assertEqual(b["previous_patch_id"], b["patch_id"])  # 行は同じで、置き場所だけが違う
        # 動かさずに同じ base の上へ載せ直しただけなら数えない
        same = commit_on(self.repo, main2, {"pay.py": self.IN_PAY})
        self.assertFalse(self.basis(old, same)["counted"])

    def test_base_changed_neighbor_does_not_allow_move_anywhere(self):
        # base が前回の上と下の行をどちらも変えた回でも、前からある行を越えて動かしたら数える
        old = commit_on(self.repo, self.base0, {"body.txt": BODY.replace("line10\n", "line10\nNEW\n")})
        moved_body = BODY.replace("line10\n", "line10 changed\n").replace("line11\n", "line11 changed\n")
        main2 = commit_on(self.repo, self.base0, {"body.txt": moved_body})
        sh(self.repo, "branch", "-f", "main", main2)
        for target in ("line3\n", "line15\n", "line11 changed\n"):
            moved = commit_on(self.repo, main2, {"body.txt": moved_body.replace(target, target + "NEW\n")})
            self.assertTrue(self.basis(old, moved)["counted"], target)
        stay = commit_on(self.repo, main2, {"body.txt": moved_body.replace("line10 changed\n", "line10 changed\nNEW\n")})
        self.assertFalse(self.basis(old, stay)["counted"])

    def test_move_with_same_three_context_lines_is_counted(self):
        # 再レビューの再現: 上下3行が同じ字面の場所へ動かすと、文脈3行の patch-id は同じになる。
        # merge-base が同じ回は木の id で決めるので数える
        body = "    u = load(u)\n    a = 1\n    b = 2\n    c = 3\n    return run(u)\n"
        fn = lambda name, b: f"def {name}(u):\n    x = 0\n    y = 0\n    z = 0\n{b}\n\n"
        with_check = body.replace("    a = 1\n", "    a = 1\n    check(u)\n")
        sh(self.repo, "checkout", "-q", "main")
        (self.repo / "pay.py").write_text(fn("pay", body) + fn("admin", body), encoding="utf-8")
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "pay")
        base = sh(self.repo, "rev-parse", "HEAD")
        old = commit_on(self.repo, base, {"pay.py": fn("pay", with_check) + fn("admin", body)})
        new = commit_on(self.repo, base, {"pay.py": fn("pay", body) + fn("admin", with_check)})
        p3 = m.own_patch_id(str(self.repo), "main", old, 3)[1]
        self.assertEqual(p3, m.own_patch_id(str(self.repo), "main", new, 3)[1])  # 文脈3行の patch-id は同じ
        b = self.basis(old, new)
        self.assertTrue(b["counted"], b)
        self.assertIn("木", b["note"])
        # 同じ中身を別の commit にしただけ（木が同じ）は数えない
        again = commit_on(self.repo, base, {"pay.py": fn("pay", with_check) + fn("admin", body)}, msg="言い直し")
        self.assertNotEqual(again, old)
        self.assertFalse(self.basis(old, again)["counted"])

    def test_large_file_is_counted_without_line_map(self):
        old = commit_on(self.repo, self.base0, {"body.txt": BODY.replace("line10\n", "line10\nNEW\n")})
        # base が body.txt の頭と末尾を変えたので、間の残り（前回と今で 18 + 18 行）を difflib で比べる
        changed = BODY.replace("line1\n", "line1 x\n").replace("line20\n", "line20 x\n")
        main2 = commit_on(self.repo, self.base0, {"body.txt": changed})
        sh(self.repo, "branch", "-f", "main", main2)
        new = commit_on(self.repo, main2, {"body.txt": changed.replace("line10\n", "line10\nNEW\n")})
        self.assertFalse(self.basis(old, new)["counted"])
        saved = m.LINE_MAP_MAX
        m.LINE_MAP_MAX = 30
        try:
            b = self.basis(old, new)
        finally:
            m.LINE_MAP_MAX = saved
        self.assertTrue(b["counted"], b)
        self.assertIn("大きく", b["note"])
        # 頭と末尾が同じ大きなファイルは、間だけを比べるので速い
        big = [b"    x = 1", b"    return x", b""] * 8000
        import time
        t = time.time()
        mp = m.line_map(big, big[:12000] + [b"added"] + big[12000:])
        self.assertLess(time.time() - t, 2)
        self.assertEqual(mp[12000], 12000); self.assertEqual(mp[12001], 12002)

    def test_binary_change_is_counted(self):
        sh(self.repo, "checkout", "-q", "--detach", self.base0)
        (self.repo / "img.bin").write_bytes(b"\x00\x01a"); sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "1")
        old = sh(self.repo, "rev-parse", "HEAD")
        sh(self.repo, "checkout", "-q", "--detach", self.base0)
        (self.repo / "img.bin").write_bytes(b"\x00\x02a"); sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "2")
        new = sh(self.repo, "rev-parse", "HEAD")
        self.assertTrue(self.basis(old, new)["counted"])

    def test_moved_line_is_counted(self):
        old = commit_on(self.repo, self.base0, {"body.txt": "NEW\n" + BODY})
        new = commit_on(self.repo, self.base0, {"body.txt": BODY + "NEW\n"})
        self.assertTrue(self.basis(old, new)["counted"])
        mid = BODY.replace("line10\n", "line10\nNEW\n")
        old2 = commit_on(self.repo, self.base0, {"body.txt": mid})
        new2 = commit_on(self.repo, self.base0, {"body.txt": BODY.replace("line15\n", "line15\nNEW\n")})
        self.assertTrue(self.basis(old2, new2)["counted"])

    def test_whitespace_changes_are_counted(self):
        pairs = [
            ("def f():\n    return 2\n", "def f():\n  return 2\n"),          # 字下げだけ
            ("def f():\n    return 'a b'\n", "def f():\n    return 'a  b'\n"),  # 文字列の中の空白
            ("def f():\n    return 2\n", "def f():\n    return 2"),            # 末尾の改行
        ]
        for a, b in pairs:
            old = commit_on(self.repo, self.base0, {"app.py": a})
            new = commit_on(self.repo, self.base0, {"app.py": b})
            self.assertTrue(self.basis(old, new)["counted"], (a, b))

    def test_patch_id_failure_is_counted(self):
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        new = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"}, msg="同じ中身の別の commit")
        real = m.subprocess.run

        def broken(cmd, *a, **kw):
            if "patch-id" in cmd:
                return subprocess.CompletedProcess(cmd, 1, "", "boom")
            return real(cmd, *a, **kw)
        m.subprocess.run = broken
        try:
            b = self.basis(old, new)
        finally:
            m.subprocess.run = real
        self.assertNotEqual(old, new)
        self.assertTrue(b["counted"])
        self.assertIsNone(b["patch_id"])
        self.assertIn("patch-id", b["note"])

    def test_both_empty_is_counted(self):
        # 前も今も差分が空のときは、base の指し先が疑わしいので数える（安全な側）
        main2 = commit_on(self.repo, self.base0, {"far.txt": "x\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        b = self.basis(self.base0, main2)
        self.assertTrue(b["counted"])
        self.assertIn("空", b["note"])

    def test_tampered_local_origin_is_counted(self):
        # Bot が手元の origin/main を今の head に向けると、前も今も差分が空になる。数える
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        new = commit_on(self.repo, old, {"app.py": "def f():\n    return 2\n", "far.txt": "added\n"})
        sh(self.repo, "update-ref", "refs/remotes/origin/main", new)
        self.assertTrue(self.basis(old, new, base="origin/main")["counted"])

    def test_github_base_sha_is_used(self):
        self.assertEqual(m.pr_base_sha("acme/x#10", lambda p: {"base": {"sha": "a" * 40}} if p == "repos/acme/x/pulls/10" else None), "a" * 40)
        self.assertIsNone(m.pr_base_sha("acme/x#10", lambda p: None))
        self.assertIsNone(m.pr_base_sha(None, lambda p: {"base": {"sha": "a" * 40}}))

    def test_git_replace_is_counted(self):
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        new = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n", "far.txt": "added\n"})
        self.assertTrue(self.basis(old, new)["counted"])
        sh(self.repo, "replace", new, old)  # new を old に見せかける
        b = self.basis(old, new)
        self.assertTrue(b["counted"])
        self.assertIn("refs/replace/", b["note"])
        # 置き換えを使わずに比べているので、差し替えた中身が見えない
        self.assertNotEqual(m.git(str(self.repo), "rev-parse", f"{new}^{{tree}}").strip(),
                            m.git(str(self.repo), "rev-parse", f"{old}^{{tree}}").strip())

    def test_grafts_are_counted(self):
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        main2 = commit_on(self.repo, self.base0, {"far.txt": "far moved\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        new = commit_on(self.repo, main2, {"app.py": "def f():\n    return 2\n"})
        self.assertFalse(self.basis(old, new)["counted"])
        (self.repo / ".git" / "info").mkdir(exist_ok=True)
        (self.repo / ".git" / "info" / "grafts").write_text(f"{new} {main2}\n", encoding="utf-8")
        b = self.basis(old, new)
        self.assertTrue(b["counted"])
        self.assertIn("info/grafts", b["note"])

    def test_same_head_is_not_counted(self):
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        self.assertFalse(self.basis(old, old)["counted"])

    def test_unknown_previous_head_is_counted(self):
        b = self.basis("0" * 40, "HEAD")
        self.assertTrue(b["counted"])
        self.assertIn("比べられない", b["note"])

    def test_symbolic_previous_head_is_counted(self):
        self.assertTrue(self.basis("HEAD", "HEAD")["counted"])

    def triage(self, prev_round, prev_head):
        p = self.repo.parent / f"prev-{self.repo.name}.json"
        p.write_text(json.dumps({"round": prev_round, "head": prev_head, "findings": []}))
        out = subprocess.run([sys.executable, SCRIPT, "triage", "--repo", str(self.repo), "--base", "main", "--previous", str(p)],
                             capture_output=True, text=True, env=dict(os.environ, MONOSASHI_HOME=tempfile.mkdtemp()))
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_triage_round_and_validate_copies_basis(self):
        # --pr が無いと GitHub の base.sha を取れないので、比べずに1往復に数える
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        main2 = commit_on(self.repo, self.base0, {"far.txt": "far moved\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        commit_on(self.repo, main2, {"app.py": "def f():\n    return 2\n"})
        t = self.triage(2, old)
        self.assertEqual(t["round"], 3)
        self.assertTrue(t["round_basis"]["counted"])
        self.assertIn("base.sha", t["round_basis"]["note"])
        tp = self.repo.parent / f"tri-{self.repo.name}.json"; tp.write_text(json.dumps(t, ensure_ascii=False))
        cov = [{"file": "app.py", "checked": "全部読んだ", "result": "ok", "note": "確かめ済み"}]
        r = result(overview="目的に合っている", previous={"resolved": [], "carried_over": [], "systemic": []}, round=3,
                   triage={"depth": t["suggested_depth"], "reason": "小さい"}, coverage=cov)
        rp = self.repo.parent / f"res-{self.repo.name}.json"; rp.write_text(json.dumps(r, ensure_ascii=False))
        out = subprocess.run([sys.executable, SCRIPT, "validate", str(rp), "--triage", str(tp)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        saved = json.loads(rp.read_text(encoding="utf-8"))
        self.assertEqual(saved["round"], 3)
        self.assertTrue(saved["round_basis"]["counted"])

    def test_decide_round_uses_github_base_only(self):
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        main2 = commit_on(self.repo, self.base0, {"far.txt": "far moved\n"})
        new = commit_on(self.repo, main2, {"app.py": "def f():\n    return 2\n"})
        gh = lambda sha: (lambda p: {"base": {"sha": sha}} if p == "repos/acme/x/pulls/10" else None)
        b = m.decide_round(str(self.repo), "acme/x#10", old, new, gh(main2))
        self.assertFalse(b["counted"], b)
        self.assertEqual(b["base_from"], "GitHub の PR の base.sha")
        # 中身を足した push。手元の main を今の head に向けても、GitHub の base.sha で比べるので数える
        added = commit_on(self.repo, main2, {"app.py": "def f():\n    return 2\n", "far.txt": "far moved\nadded\n"})
        sh(self.repo, "branch", "-f", "main", added)
        self.assertTrue(m.decide_round(str(self.repo), "acme/x#10", old, added, gh(main2))["counted"])
        # base.sha が取れないとき（--pr が無い、gh が失敗）は、手元の main を見ずに数える
        for pr, fetch in [(None, gh(main2)), ("acme/x#10", lambda p: None)]:
            b = m.decide_round(str(self.repo), pr, old, new, fetch)
            self.assertTrue(b["counted"]); self.assertIn("base.sha を取れない", b["note"])

    def test_shallow_clone_is_counted(self):
        old = commit_on(self.repo, self.base0, {"app.py": "def f():\n    return 2\n"})
        main2 = commit_on(self.repo, self.base0, {"far.txt": "far moved\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        new = commit_on(self.repo, main2, {"app.py": "def f():\n    return 2\n"})
        self.assertFalse(self.basis(old, new)["counted"])
        (self.repo / ".git" / "shallow").write_text(main2 + "\n", encoding="utf-8")
        b = self.basis(old, new)
        self.assertTrue(b["counted"])
        self.assertIn("浅い clone", b["note"])

    def test_round_must_match_triage(self):
        errs, _ = m.check(result(round=3), DEFAULT, {"round": 2})
        self.assertTrue(any("triage の round" in e for e in errs))


Q = "workflow の変更を入れてよいか"
Q2 = "往復を続けてよいか"
PR = "acme/x#10"
URL = "https://github.com/acme/x/pull/10#issuecomment-555"
URL2 = "https://github.com/acme/x/pull/10#issuecomment-556"


def wait_q(i="H1", kind="human_required_path", q=Q):
    return {"id": i, "question": q, "answer_form": "yes_no", "reason_kind": kind,
            "reason": "人が見ると決めた場所", "blocking": True, "material": [".github/workflows/ci.yml:3"]}


class HumanAnswers(unittest.TestCase):
    """待つ問いに人が「承認 H1 <sha>」のコメントで答えたら、本文ごと結果に写し、validate が GitHub から取りに行って確かめる。"""

    def setUp(self):
        self.repo = new_repo()
        (self.repo / "src").mkdir()
        for n in ("a.ts", "b.ts"):
            (self.repo / "src" / n).write_text("x\n" * 10, encoding="utf-8")
        (self.repo / "far.txt").write_text("far\n", encoding="utf-8")
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "base")
        self.base0 = sh(self.repo, "rev-parse", "HEAD")
        self.head = commit_on(self.repo, self.base0, {"src/a.ts": "x\n" * 9 + "y\n"}, "feat")
        self.pr_head, self.pr_base, self.default_branch = self.head, "main", "main"
        self.approvers_cfg = {"human_approvers": ["alice"]}
        self.comments = {"555": self.comment(f"承認 H1 {self.head}\nworkflow の変更はこれでよいです"),
                         "556": self.comment(f"承認 H2 {self.head}\n続けてよいです")}
        self.calls = []

    def comment(self, body, login="alice", typ="User", app=None, at="2026-12-09T01:12:30Z"):
        return {"user": {"login": login, "type": typ}, "performed_via_github_app": app, "body": body,
                "created_at": at, "issue_url": "https://api.github.com/repos/acme/x/issues/10"}

    def fetch(self, path):
        self.calls.append(path)
        if path == "repos/acme/x/pulls/10":
            return {"base": {"ref": self.pr_base}, "head": {"sha": self.pr_head}}
        if path == "repos/acme/x":
            return {"default_branch": self.default_branch}
        if path == f"repos/acme/x/contents/.monosashi/config.json?ref={self.default_branch}":
            if self.approvers_cfg is None:
                return None
            raw = json.dumps(self.approvers_cfg).encode("utf-8")
            return {"content": __import__("base64").b64encode(raw).decode("ascii")}
        cid = path.rsplit("/", 1)[-1]
        if path.startswith("repos/acme/x/issues/comments/") and cid in self.comments:
            return self.comments[cid]
        return None

    def answer(self, i="H1", cid="555", **kw):
        c = self.comments[cid]
        a = {"decision": i, "approved": True, "by": "alice", "at": "2026-12-09T10:12:00+09:00", "text": c["body"],
             "head": self.head, "question": Q if i == "H1" else Q2,
             "source": {"kind": "github", "url": f"https://github.com/acme/x/pull/10#issuecomment-{cid}"}}
        a.update(kw)
        return a

    def res(self, answers, qs=None):
        r = result(human_decisions=qs or [wait_q()], human_answers=answers)
        r["change"]["head_sha"] = self.head
        return r

    def run_v(self, r, pr=PR, ruler=DEFAULT):
        m.verify_answers(r, ruler, pr, str(self.repo), self.fetch)
        return m.check(r, ruler)[0], m.verdict_of(r, ruler)

    def why(self, r, i=0):
        return r["human_answers"][i]["verification"]["why"]

    def test_without_answers_is_unchanged(self):
        r = result(human_decisions=[wait_q()])
        self.assertEqual(m.check(r, DEFAULT)[0], [])
        self.assertEqual(m.verdict_of(r, DEFAULT), "needs_human")

    def test_verified_approval_allows_pass(self):
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r), ([], "pass"))
        v = r["human_answers"][0]["verification"]
        self.assertTrue(v["ok"]); self.assertTrue(v["approved"])

    def test_preset_verification_is_not_trusted(self):
        self.approvers_cfg = None
        r = self.res([self.answer(verification={"ok": True, "approved": True})])
        self.assertEqual(self.run_v(r)[1], "needs_human")

    def test_negation_partial_text_keeps_waiting(self):
        self.comments["555"] = self.comment("よいですか？と聞かれたら、まだよくないです。直してください")
        r = self.res([self.answer(text="よいです")])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("本文全体", self.why(r))
        r = self.res([self.answer()])  # 本文全体を写しても、1行目が承認の形でない
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("1行目", self.why(r))

    def test_one_char_text_keeps_waiting(self):
        r = self.res([self.answer(text="め")])
        self.assertEqual(self.run_v(r)[1], "needs_human")

    def test_answer_to_other_question_keeps_waiting(self):
        r = self.res([self.answer("H1", cid="556")], [wait_q("H1"), wait_q("H2", "not_converging", Q2)])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("H2 への答え", self.why(r))

    def test_rejection_line(self):
        self.comments["555"] = self.comment(f"却下 H1 {self.head}\nまだです")
        r = self.res([self.answer()])  # Bot が approved: true と書いても、1行目は却下
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("却下", self.why(r))
        r = self.res([self.answer(approved=False)])
        self.assertEqual(self.run_v(r), ([], "needs_human"))
        self.assertTrue(r["human_answers"][0]["verification"]["ok"])
        g = m.render_github(dict(r, verdict="needs_human"))["summary"]
        self.assertIn("- [ ] 人の答え", g)
        self.assertNotIn("- [x]", g)

    def test_one_comment_for_two_questions(self):
        qs = [wait_q("H1"), wait_q("H2", "not_converging", Q2)]
        errs, v = self.run_v(self.res([self.answer("H1"), self.answer("H2", question=Q2)], qs))
        self.assertTrue(any("同じコメント" in e for e in errs), errs)
        # URL の書き方を変えて同じコメントを指しても、2つ目は使えない
        a2 = self.answer("H2", question=Q2, source={"kind": "github", "url": "https://github.com/acme/x/issues/10#issuecomment-555"})
        r = self.res([self.answer("H1"), a2], qs)
        self.assertEqual(self.run_v(r)[1], "needs_human")

    def test_every_waiting_question_needs_an_answer(self):
        qs = [wait_q("H1"), wait_q("H2", "not_converging", Q2)]
        r = self.res([self.answer("H1")], qs)
        self.assertEqual(self.run_v(r), ([], "needs_human"))
        r = self.res([self.answer("H1"), self.answer("H2", cid="556")], qs)
        self.assertEqual(self.run_v(r), ([], "pass"))

    def test_commit_dated_before_comment_but_pushed_after(self):
        # 手元で commit（日時は承認より前）→ 人が前の head に承認 → push。新しい head への答えにはならない
        old = self.head
        subprocess.run(["git", "-C", str(self.repo), "checkout", "-q", "--detach", old], check=True)
        (self.repo / "src/b.ts").write_text("z\n" * 10, encoding="utf-8")
        sh(self.repo, "add", ".")
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "workflow again"], check=True,
                       env=dict(os.environ, GIT_COMMITTER_DATE="2026-12-09T00:00:00Z", GIT_AUTHOR_DATE="2026-12-09T00:00:00Z"))
        self.pr_head = sh(self.repo, "rev-parse", "HEAD")
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("今の head と違う", self.why(r))

    def test_same_content_rebase_does_not_keep_approval(self):
        # 中身が同じ rebase でも、前の head への承認は引き継がない。今の head でもう一度答えてもらう
        main2 = commit_on(self.repo, self.base0, {"far.txt": "far moved\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        self.pr_head = commit_on(self.repo, main2, {"src/a.ts": "x\n" * 9 + "y\n"}, "feat rebased")
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("今の head と違う", self.why(r))

    def changed_push(self):
        """中身を変えた push。前の head（self.head）への承認は、この head に使えてはいけない。"""
        main2 = commit_on(self.repo, self.base0, {"far.txt": "far moved\n"})
        sh(self.repo, "branch", "-f", "main", main2)
        self.pr_head = commit_on(self.repo, main2, {"src/a.ts": "x\n" * 9 + "evil\n"}, "feat changed")
        return main2

    def test_tampered_origin_ref_does_not_carry_approval(self):
        # 4回目のレビューの攻撃1: 前の head の上に中身を変えた commit を積み、Bot が clone の origin/main を新しい head に向ける。
        # すると前の head も今の head も「base を除いた差分」が空になり、中身が同じに見える
        self.pr_head = commit_on(self.repo, self.head, {"src/b.ts": "evil\n"}, "feat changed")
        sh(self.repo, "update-ref", "refs/remotes/origin/main", self.pr_head)
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("今の head と違う", self.why(r))

    def test_git_replace_does_not_carry_approval(self):
        # 4回目のレビューの攻撃2: Bot が git replace で、新しい head を前の head に見せかける
        self.changed_push()
        sh(self.repo, "replace", self.pr_head, self.head)
        self.assertEqual(sh(self.repo, "rev-parse", f"{self.pr_head}^{{tree}}"), sh(self.repo, "rev-parse", f"{self.head}^{{tree}}"))
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("今の head と違う", self.why(r))

    def test_validate_does_not_read_the_clone(self):
        # 承認の確かめは手元の clone を使わない。--repo が壊れていても、今の head への承認は通り、前の head への承認は通らない
        r = self.res([self.answer()])
        m.verify_answers(r, DEFAULT, PR, "/nonexistent/clone", self.fetch)
        self.assertTrue(r["human_answers"][0]["verification"]["ok"], self.why(r))

    def test_forged_round_basis_and_head_sha_are_ignored(self):
        old = self.head
        self.pr_head = commit_on(self.repo, old, {"src/b.ts": "changed\n"}, "content changed")
        r = self.res([self.answer()])
        r["round_basis"] = {"counted": False, "previous_head": old}
        r["change"]["head_sha"] = old
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("今の head と違う", self.why(r))

    def test_forged_triage_file_is_ignored(self):
        old = self.head
        self.pr_head = commit_on(self.repo, old, {"src/b.ts": "changed\n"}, "content changed")
        d = Path(tempfile.mkdtemp())
        r = self.res([self.answer()]); r["change"]["head_sha"] = old
        p = d / "r.json"; p.write_text(json.dumps(r, ensure_ascii=False))
        tp = d / "t.json"; tp.write_text(json.dumps({"round_basis": {"counted": False, "previous_head": old}}))
        real = m.gh_fetch
        m.gh_fetch = self.fetch
        try:
            from io import StringIO
            from contextlib import redirect_stdout, redirect_stderr
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                m.main(["validate", str(p), "--triage", str(tp), "--repo", str(self.repo), "--pr", PR])
        finally:
            m.gh_fetch = real
        self.assertEqual(json.loads(out.getvalue())["verdict"], "needs_human", err.getvalue())
        saved = json.loads(p.read_text(encoding="utf-8"))
        self.assertIn("今の head と違う", saved["human_answers"][0]["verification"]["why"])

    def test_base_repointed_keeps_waiting(self):
        self.pr_base = "approvers-hack"
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("default_branch", self.why(r))
        self.assertFalse(any("ref=approvers-hack" in c for c in self.calls))

    def test_short_sha_keeps_waiting(self):
        for n in (7, 12, 39):
            self.comments["555"] = self.comment(f"承認 H1 {self.head[:n]}")
            r = self.res([self.answer(head=self.head[:n])])
            self.assertEqual(self.run_v(r)[1], "needs_human")
            self.assertIn("40文字でない", self.why(r))

    def test_second_decision_line_keeps_waiting(self):
        self.comments["555"] = self.comment(f"承認 H1 {self.head}\n却下 H1 {self.head}")
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("2行目より後", self.why(r))

    def test_previous_round_question_keeps_waiting(self):
        r = self.res([self.answer(question="前の回の別の問い")])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        self.assertIn("前の回", self.why(r))

    def test_review_and_line_comment_sources_fail(self):
        for url in ["https://github.com/acme/x/pull/10#pullrequestreview-777",
                    "https://github.com/acme/x/pull/10#discussion_r888"]:
            errs, v = self.run_v(self.res([self.answer(source={"kind": "github", "url": url})]))
            self.assertTrue(any("review" in e for e in errs), (url, errs))
            self.assertEqual(v, "needs_human")
        self.assertFalse(any("reviews" in c or "pulls/comments" in c for c in self.calls))

    def test_unverifiable_cases_keep_waiting(self):
        cases = {
            "human_approvers にいない": dict(by="mallory"),
            "このレビューの PR": dict(source={"kind": "github", "url": "https://github.com/acme/other/pull/3#issuecomment-555"}),
            "会話の道具": dict(source={"kind": "chat", "tool": "chat-bot", "item": "item_12", "event": "34"}),
            "会話の道具での答えは": dict(source={"kind": "orca", "item": "item_12", "event": "34"}),
            "GitHub の記録": dict(at="2001-01-01T00:00:00+00:00"),
            "1行目の sha と違う": dict(head="1234567"),
        }
        for want, kw in cases.items():
            r = self.res([self.answer(**kw)])
            errs, v = self.run_v(r)
            self.assertEqual(errs, [], (want, errs))
            self.assertEqual(v, "needs_human", want)
            self.assertIn(want, self.why(r), want)
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r, pr=None)[1], "needs_human")

    def test_approvers_only_from_base_config(self):
        # ruler（--ruler）や利用者の設定に書いても効かない。base の .monosashi/config.json だけ
        self.approvers_cfg = None
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r, ruler=dict(DEFAULT, human_approvers=["alice"]))[1], "needs_human")
        self.assertIn(".monosashi/config.json", self.why(r))
        self.approvers_cfg = {"human_approvers": ["someone"]}
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")
        mr = m.merge_ruler(DEFAULT, {"human_approvers": ["claude-bot"]}, {"human_approvers": ["alice"]}, {"human_approvers": ["alice", "claude-bot"]})
        self.assertEqual(mr["human_approvers"], ["alice"])
        self.assertEqual([x["key"] for x in mr["ignored"]], ["human_approvers", "human_approvers"])

    def test_bot_authors_keep_waiting(self):
        for login, typ, app in [("Claude Code", "User", None), ("github-actions[bot]", "Bot", None),
                                ("Copilot", "Bot", None), ("claude-bot", "User", None), ("monosashi-bot", "User", None),
                                ("alice", "Bot", None), ("alice", "User", {"slug": "some-app"})]:
            self.comments["555"] = self.comment(f"承認 H1 {self.head}", login, typ, app)
            r = self.res([self.answer()])
            self.assertEqual(self.run_v(r)[1], "needs_human", login)
        for name in ["Claude Code", "github-actions", "Copilot", "claude-bot", "monosashi-bot"]:
            r = self.res([self.answer(by=name)])
            self.assertEqual(self.run_v(r)[1], "needs_human", name)

    def test_ai_signature_keeps_waiting(self):
        self.comments["555"] = self.comment(f"承認 H1 {self.head}\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)")
        r = self.res([self.answer()])
        self.assertEqual(self.run_v(r)[1], "needs_human")

    def test_bad_answers_fail(self):
        cases = {
            "source": self.answer(source={}),
            "source.event": self.answer(source={"kind": "chat", "item": "item_12", "event": ""}),
            "対応しません": self.answer("H9", question=Q),
            "text": self.answer(text=""),
            "head": self.answer(head=""),
            "question": self.answer(question=""),
            "at": self.answer(at="きのう"),
            "approved": self.answer(approved="yes"),
            "kind": self.answer(source={"kind": "slack", "url": "x"}),
        }
        for want, a in cases.items():
            errs, _ = self.run_v(self.res([a]))
            self.assertTrue(any(want in e for e in errs), (want, errs))

    def test_answer_to_advisory_question_fails(self):
        q = dict(wait_q(), blocking=False, reason_kind="scope_decision")
        errs, _ = self.run_v(self.res([self.answer()], [q]))
        self.assertTrue(any("対応しません" in e for e in errs))

    def test_duplicate_answer_fails(self):
        errs, _ = self.run_v(self.res([self.answer(), self.answer(cid="556")]))
        self.assertTrue(any("2つ" in e for e in errs))

    def test_render(self):
        r = self.res([self.answer()])
        self.run_v(r)
        r["verdict"] = m.verdict_of(r, DEFAULT)
        h = m.render_human(r)
        self.assertIn("人が決めたこと", h)
        self.assertIn("出どころを確かめた", h)
        self.assertNotIn("決めてほしいこと", h)
        self.assertIn("- [x] 人の答え", m.render_github(r)["summary"])
        self.assertEqual(m.render_agent(r)["wait_for_human"], [])

    def test_validate_cli_without_pr_keeps_waiting(self):
        d = Path(tempfile.mkdtemp())
        r = self.res([self.answer(verification={"ok": True})])
        p = d / "r.json"; p.write_text(json.dumps(r, ensure_ascii=False))
        out = subprocess.run([sys.executable, SCRIPT, "validate", str(p), "--repo", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["verdict"], "needs_human")
        self.assertIn("確かめられない", out.stderr)

    def test_validate_cli_rejects_answer_without_source(self):
        d = Path(tempfile.mkdtemp())
        p = d / "r.json"; p.write_text(json.dumps(self.res([self.answer(source={"kind": "chat"})]), ensure_ascii=False))
        out = subprocess.run([sys.executable, SCRIPT, "validate", str(p)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn("source.item", out.stderr)


def run_cli(*args, home=None):
    env = dict(os.environ, MONOSASHI_HOME=home or tempfile.mkdtemp())
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env)


class Release100Fixes(unittest.TestCase):
    """1.0.0 の前に直した5つと、往復の確かめの順番。"""

    def setUp(self):
        self.repo = new_repo()
        (self.repo / "README.md").write_text("# x\n", encoding="utf-8")
        (self.repo / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "init")
        self.base = sh(self.repo, "rev-parse", "HEAD")

    # 1. 日本語のファイル名
    def test_japanese_paths_are_not_quoted(self):
        (self.repo / "設計").mkdir()
        head = commit_on(self.repo, self.base, {"設計/画面.md": "一行目\n二行目\n", "app.py": "def f():\n    return 2\n"})
        out = run_cli("triage", "--repo", str(self.repo), "--base", self.base, "--head", head)
        self.assertEqual(out.returncode, 0, out.stderr)
        paths = [r["path"] for r in json.loads(out.stdout)["per_file"]]
        self.assertIn("設計/画面.md", paths)
        self.assertFalse(any("\\" in p or p.startswith('"') for p in paths), paths)
        self.assertIn("設計/画面.md", m.added_lines(str(self.repo), f"{self.base}...{head}"))
        r = result(change={"base": self.base, "head": head, "purpose": "p"}, findings=[finding(file="設計/画面.md", line=2)])
        self.assertFalse([e for e in m.check_lines(r, str(self.repo)) if e.startswith("F1:")])

    def test_unquote_path(self):
        self.assertEqual(m.unquote_path('"\\350\\250\\255\\350\\250\\210/a b.md"'), "設計/a b.md")
        self.assertEqual(m.unquote_path('"a\\tb\\"c.md"'), 'a\tb"c.md')
        self.assertEqual(m.unquote_path("plain.md"), "plain.md")
        self.assertEqual(m.diff_path('+++ "b/\\350\\250\\255.md"'), "設.md")
        self.assertIsNone(m.diff_path("+++ /dev/null"))

    def test_renamed_path_in_braces(self):
        (self.repo / "src" / "old").mkdir(parents=True)
        (self.repo / "src" / "old" / "f.py").write_text("x = 1\n" * 20, encoding="utf-8")
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "add")
        b = sh(self.repo, "rev-parse", "HEAD")
        sh(self.repo, "mv", "src/old", "src/new"); sh(self.repo, "commit", "-qm", "mv")
        rows = m.numstat(str(self.repo), f"{b}...HEAD")
        self.assertEqual([r[2] for r in rows], ["src/new/f.py"])

    # 2. 画像などのバイナリ
    def test_binary_files_do_not_crash(self):
        sh(self.repo, "checkout", "-q", "--detach", self.base)
        (self.repo / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe\x00\x01" * 50)
        (self.repo / "latin.txt").write_bytes("caf\xe9\n".encode("latin-1"))
        sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "bin")
        head = sh(self.repo, "rev-parse", "HEAD")
        out = run_cli("triage", "--repo", str(self.repo), "--base", self.base, "--head", head)
        self.assertEqual(out.returncode, 0, out.stderr)
        rows = {r["path"]: r for r in json.loads(out.stdout)["per_file"]}
        self.assertTrue(rows["logo.png"].get("binary"))
        self.assertEqual(rows["logo.png"]["lines"], 0)
        out = run_cli("index", "--repo", str(self.repo), "--base", self.base, "--head", head)
        self.assertEqual(out.returncode, 0, out.stderr)
        r = result(change={"base": self.base, "head": head, "purpose": "p"}, findings=[finding(file="logo.png", line=1)])
        self.assertFalse([e for e in m.check_lines(r, str(self.repo)) if e.startswith("F1:")])

    def test_patch_id_keeps_bytes(self):
        # UTF-8 で読めない別々のバイトを置き換えて同じに見せない（中身が違えば往復に数える）
        a = commit_on(self.repo, self.base, {"app.py": "def f():\n    return 2\n"})
        sh(self.repo, "checkout", "-q", "--detach", a)
        (self.repo / "x.txt").write_bytes(b"v\xe9\n"); sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "1")
        old = sh(self.repo, "rev-parse", "HEAD")
        sh(self.repo, "checkout", "-q", "--detach", a)
        (self.repo / "x.txt").write_bytes(b"v\xe8\n"); sh(self.repo, "add", "."); sh(self.repo, "commit", "-qm", "2")
        new = sh(self.repo, "rev-parse", "HEAD")
        b = m.round_basis(str(self.repo), self.base, old, new)
        self.assertTrue(b["counted"], b)
        self.assertNotEqual(b["previous_patch_id"], b["patch_id"])

    # 3. 保存先の名前
    def test_repo_key_for_local_path_origin(self):
        sh(self.repo, "remote", "add", "origin", "/Users/someone/dev/nokoru")
        key = m.repo_key(str(self.repo))
        self.assertFalse(key.startswith("dev__"), key)
        self.assertTrue(key.startswith("nokoru-"), key)
        sh(self.repo, "remote", "set-url", "origin", "file:///srv/git/nokoru.git")
        self.assertTrue(m.repo_key(str(self.repo)).startswith("nokoru-"))
        for url in ("https://github.com/acme/nokoru.git", "git@github.com:acme/nokoru.git", "ssh://git@github.com/acme/nokoru",
                    "github.com:acme/nokoru.git", "myhost:acme/nokoru"):
            sh(self.repo, "remote", "set-url", "origin", url)
            self.assertEqual(m.repo_key(str(self.repo)), "acme__nokoru")

    def test_remote_url_forms(self):
        path = lambda u: (m.REMOTE_URL.match(u) or {"path": None}) and (m.REMOTE_URL.match(u).group("path") if m.REMOTE_URL.match(u) else None)
        self.assertEqual(path("github.com:acme/x.git"), "acme/x")       # @ の無い scp の形
        self.assertEqual(path("git@github.com:acme/x"), "acme/x")
        self.assertIsNone(path("C:/work/x"))                             # Windows のパス
        self.assertIsNone(path("/Users/someone/dev/x"))
        self.assertIsNone(path("../dev/x"))

    def test_repo_key_without_origin_is_same_in_worktree(self):
        key = m.repo_key(str(self.repo))
        wt = Path(tempfile.mkdtemp()) / "other-name"
        sh(self.repo, "worktree", "add", "-q", "--detach", str(wt))
        self.assertEqual(m.repo_key(str(wt)), key)
        self.assertTrue(key.startswith(self.repo.name + "-"))

    def test_previous_found_under_legacy_key(self):
        sh(self.repo, "remote", "add", "origin", "/Users/someone/dev/nokoru")
        home = Path(tempfile.mkdtemp()); old = m.HOME; m.HOME = home
        try:
            sh(self.repo, "checkout", "-q", "-b", "feat")
            legacy = home / "runs" / "dev__nokoru" / "feat.json"
            legacy.parent.mkdir(parents=True)
            legacy.write_text(json.dumps({"round": 2, "head": self.base, "findings": []}))
            prev, src = m.find_previous(str(self.repo), "HEAD")
            self.assertEqual(prev["round"], 2)
            self.assertIn("dev__nokoru", src)
        finally:
            m.HOME = old

    # 4. 文書だけの repo の決まり
    def test_docs_only_repo_does_not_collect_drafts_as_rules(self):
        t = new_repo()
        drafts = {f"draft-{i}.md": "この記事では宣伝をしない。\n必ず写真を載せる\n" for i in range(14)}
        files = dict(drafts, **{"README.md": "下書きは必ず日付を付ける\n", "CLAUDE.md": "決まり\n"})
        for k, v in files.items():
            (t / k).write_text(v, encoding="utf-8")
        sh(t, "add", "."); sh(t, "commit", "-qm", "b")
        paths = [x["path"] for x in m.rule_sources(str(t), "main", ["draft-3.md"])]
        self.assertEqual(sorted(paths), ["CLAUDE.md", "README.md"])
        # 変えたのが README なら、README 自身は決まりに数えない
        self.assertEqual([x["path"] for x in m.rule_sources(str(t), "main", ["README.md"])], ["CLAUDE.md"])

    def test_code_repo_still_reads_docs_rules(self):
        t = new_repo()
        for k, v in {"docs/guide.md": "例外は必ず握りつぶさない\n", "notes.md": "必ず試験を足す\n", "src/a.ts": "1\n"}.items():
            (t / k).parent.mkdir(parents=True, exist_ok=True); (t / k).write_text(v, encoding="utf-8")
        sh(t, "add", "."); sh(t, "commit", "-qm", "b")
        paths = [x["path"] for x in m.rule_sources(str(t), "main", ["src/a.ts"])]
        self.assertIn("docs/guide.md", paths); self.assertIn("notes.md", paths)

    # 5. 根拠に commit を示す
    def test_commit_ref_allowed_only_in_evidence(self):
        sha = "c5809754ea39f1d2b7e6a0c4d8b3f5e9a1c2d7e6"
        ok = result(pass_reasons=[claim(f"前の版 commit:{sha} と同じ差分", ["src/a.ts:3"])])
        self.assertFalse(any("ハッシュ" in e for e in m.check(ok, DEFAULT)[0]))
        for bad in (result(pass_reasons=[claim(f"前の版 {sha[:7]} と同じ差分", ["src/a.ts:3"])]),
                    result(findings=[finding(cause=f"commit:{sha} が変えた")])):
            self.assertTrue(any("ハッシュ" in e for e in m.check(bad, DEFAULT)[0]))
        many = result(pass_reasons=[claim(f"commit:{sha} commit:{sha} commit:{sha}", ["src/a.ts:3"])])
        self.assertTrue(any("3 個" in e for e in m.check(many, DEFAULT)[0]))
        self.assertIn("`c580975`", m.proof_text(claim(f"前の版 commit:{sha} と同じ", ["a:1"])))
        # 40文字でも字数は7文字で数える
        long_ = result(pass_reasons=[claim("あ" * 130 + f"commit:{sha}", ["src/a.ts:3"])])
        self.assertFalse(any("claim が" in e for e in m.check(long_, DEFAULT)[0]))

    def test_commit_ref_must_exist_and_be_reachable(self):
        head = commit_on(self.repo, self.base, {"app.py": "def f():\n    return 2\n"})
        other = commit_on(self.repo, self.base, {"app.py": "def f():\n    return 3\n"})
        chg = {"base": self.base, "head": head, "purpose": "p"}
        mk = lambda sha: result(change=chg, pass_reasons=[claim(f"前の版 commit:{sha} では1を返す", ["app.py:2"])])
        self.assertEqual(m.check_commit_refs(mk(self.base), str(self.repo)), [])
        self.assertTrue(m.check_commit_refs(mk("f" * 40), str(self.repo)))          # 作り話の sha
        self.assertTrue(m.check_commit_refs(mk(other), str(self.repo)))             # head から辿れない
        self.assertEqual(m.check_commit_refs(mk(other), str(self.repo), {"round_basis": {"previous_head": other}}), [])
        self.assertTrue(m.check_commit_refs(mk(self.base), None))                   # --repo が無い
        self.assertEqual(m.check_commit_refs(result(), None), [])

    # 往復: 同じ head なら、GitHub にも clone の確かめにも行かない
    def test_same_head_decided_before_github_and_shallow(self):
        head = commit_on(self.repo, self.base, {"app.py": "def f():\n    return 2\n"})
        (self.repo / ".git" / "shallow").write_text(self.base + "\n", encoding="utf-8")

        def boom(path):
            raise AssertionError("GitHub に聞いた: " + path)
        b = m.decide_round(str(self.repo), "acme/x#1", head, head, boom)
        self.assertFalse(b["counted"], b)
        self.assertEqual(b["note"], m.SAME_HEAD_NOTE)
        self.assertFalse(m.decide_round(str(self.repo), None, head[:12], head, boom)["counted"])
        # 違う head は今までどおり: base.sha が取れなければ数える
        self.assertTrue(m.decide_round(str(self.repo), None, self.base, head, lambda p: None)["counted"])
        self.assertTrue(m.round_basis(str(self.repo), "main", self.base, head)["counted"])  # 浅い clone
        self.assertFalse(m.round_basis(str(self.repo), "main", head, head)["counted"])

    def test_japanese_paths_in_per_file_and_coverage(self):
        # repo の設定で core.quotePath を true にしても、引用形にならない（07_launch/Web版… の件）
        sh(self.repo, "config", "core.quotePath", "true")
        (self.repo / "07_launch").mkdir()
        head = commit_on(self.repo, self.base, {"07_launch/Web版の手順.md": "一\n二\n"})
        out = run_cli("triage", "--repo", str(self.repo), "--base", self.base, "--head", head)
        self.assertEqual(out.returncode, 0, out.stderr)
        tri = json.loads(out.stdout)
        self.assertEqual([r["path"] for r in tri["per_file"]], ["07_launch/Web版の手順.md"])
        d = Path(tempfile.mkdtemp())
        (d / "t.json").write_text(json.dumps(tri, ensure_ascii=False), encoding="utf-8")
        cov = [{"file": "07_launch/Web版の手順.md", "checked": "全部読んだ", "result": "ok", "note": "手順が正しい"}]
        r = result(change={"base": self.base, "head": head, "purpose": "手順を足す"}, coverage=cov,
                   triage={"depth": tri["suggested_depth"], "reason": "文書だけ"},
                   pass_reasons=[claim("手順の2行目が正しい", ["07_launch/Web版の手順.md:2"])],
                   key_fact=dict(claim("2行で終わる", ["07_launch/Web版の手順.md:2"], 2), impact="文書だけ", why_ok="手順どおり"),
                   suspicions=[{"what": "抜け", "why_ok": "無い", "proof": claim("2行ある", ["07_launch/Web版の手順.md:1"])}],
                   design={"summary": "文書だけ", "map": {"decisions": [claim("手順は1か所", ["07_launch/Web版の手順.md:1"])]},
                           "from_scratch": {"same": True}})
        (d / "r.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        out = run_cli("validate", str(d / "r.json"), "--triage", str(d / "t.json"), "--repo", str(self.repo))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("coverage", out.stderr)
        # 引用形の名前で書いた coverage は、変えたファイルを書いていないとして落ちる
        bad = dict(r, coverage=[dict(cov[0], file='"07_launch/Web\\347\\211\\210.md"')])
        errs, _ = m.check(bad, DEFAULT, tri)
        self.assertTrue(any("Web版の手順.md" in e for e in errs))


class Versions(unittest.TestCase):
    def test_versions_agree(self):
        import re
        skill = (ROOT / "skills/monosashi/SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f'version: "{m.VERSION}"', skill)
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        first = re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.M)
        self.assertEqual(first.group(1), m.VERSION)
        out = subprocess.run([sys.executable, SCRIPT, "--version"], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), f"monosashi {m.VERSION}")


class TreeFiles(unittest.TestCase):
    def test_odd_names_are_listed_as_is(self):
        repo = new_repo()
        names = ["設計/画面.md", 'a "q".md', "tab\tname.md", "new\nline.md"]
        for n in names:
            (repo / n).parent.mkdir(parents=True, exist_ok=True); (repo / n).write_text("x\n", encoding="utf-8")
        sh(repo, "add", "."); sh(repo, "commit", "-qm", "b")
        self.assertEqual(sorted(m.tree_files(str(repo), "main")), sorted(names))


class Deploy(unittest.TestCase):
    """マージのあと本番に出るかを、CI・branch の名前・置き場所の設定から読む（2026-12-13 本人の指摘）。"""

    def _repo(self, files, branch="main"):
        t = tempfile.mkdtemp()
        g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
        g("init", "-q", "-b", branch); g("config", "user.email", "a@b"); g("config", "user.name", "a")
        for k, v in dict({"src/a.ts": "export const a = 1;\n"}, **files).items():
            Path(t, k).parent.mkdir(parents=True, exist_ok=True); Path(t, k).write_text(v)
        g("add", "."); g("commit", "-qm", "b")
        return t

    DEPLOY_MAIN = "name: deploy\non:\n  push:\n    branches: [main]\njobs:\n  deploy:\n    environment: production\n    steps:\n      - run: npx wrangler deploy\n"

    def test_push_to_main_deploys(self):
        t = self._repo({".github/workflows/deploy.yml": self.DEPLOY_MAIN})
        d = m.deploy_model(t, "main")
        self.assertEqual((d["merge_reaches"], d["source"]), ("production", "ci"))
        self.assertEqual([e["loc"] for e in d["evidence"]], [".github/workflows/deploy.yml:4", ".github/workflows/deploy.yml:9"])
        named_only = "name: deploy\non:\n  push:\n    branches: [main]\njobs:\n  t:\n    steps:\n      - run: npm test\n"
        self.assertEqual(m.deploy_model(self._repo({".github/workflows/deploy.yml": named_only}), "main")["merge_reaches"], "unknown")
        self.assertEqual(m.release_ref(t, "main", {}, d)[0], "main")

    def test_list_style_branches_and_tags(self):
        wf = "on:\n  push:\n    branches:\n      - 'release/**'\njobs:\n  d:\n    steps:\n      - run: fly deploy\n"
        d = m.deploy_model(self._repo({".github/workflows/cd.yml": wf}), "main")
        self.assertEqual((d["merge_reaches"], d["later"]), ("none", "release/** に入れたとき"))
        wf = "on:\n  push:\n    tags: ['v*']\njobs:\n  d:\n    steps:\n      - run: npm publish\n"
        d = m.deploy_model(self._repo({".github/workflows/rel.yml": wf}), "main")
        self.assertEqual((d["merge_reaches"], d["later"]), ("none", "tag を打ったとき"))

    def test_ci_without_deploy_is_not_evidence(self):
        wf = "on:\n  push:\n    branches: [main]\njobs:\n  t:\n    steps:\n      - run: npm test\n"
        self.assertEqual(m.deploy_model(self._repo({".github/workflows/test.yml": wf}), "main")["merge_reaches"], "unknown")

    def test_branch_names_and_platform(self):
        self.assertEqual(m.deploy_model(self._repo({}, branch="develop"), "develop")["merge_reaches"], "staging")
        d = m.deploy_model(self._repo({"vercel.json": "{}"}), "main")
        self.assertEqual((d["merge_reaches"], d["source"]), ("production", "platform"))
        self.assertNotEqual(m.release_ref(self._repo({"vercel.json": "{}"}), "main", {}, d)[0], "main")  # 弱い手がかりでは比べる先を変えない

    def test_ruler_wins(self):
        t = self._repo({".github/workflows/deploy.yml": self.DEPLOY_MAIN})
        d = m.deploy_model(t, "main", {"deploy": {"merge_reaches": "none", "later": "毎週の手での出荷", "note": "main は検証環境"}})
        self.assertEqual((d["merge_reaches"], d["source"], d["later"]), ("none", "ruler", "毎週の手での出荷"))

    def test_triage_raises_course_when_merge_deploys(self):
        t = self._repo({".github/workflows/deploy.yml": self.DEPLOY_MAIN})
        g = lambda *a: subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
        g("checkout", "-qb", "pr"); Path(t, "src/a.ts").write_text("export const a = 2;\n"); g("commit", "-qam", "p")
        out = subprocess.run([sys.executable, str(ROOT / "skills/monosashi/scripts/monosashi.py"), "triage", "--repo", t, "--base", "main", "--head", "pr"],
                             capture_output=True, text=True, env=dict(os.environ, MONOSASHI_HOME=tempfile.mkdtemp()))
        tri = json.loads(out.stdout)
        self.assertEqual(tri["deploy"]["merge_reaches"], "production")
        self.assertEqual(tri["suggested_depth"], "standard")
        self.assertTrue(any("本番に出る" in r for r in tri["reasons"]))

    def test_check_deploy(self):
        tri = {"deploy": {"merge_reaches": "production", "source": "ci", "how": "deploy.yml が main への push で deploy"}}
        r = result(deploy={"merge_reaches": "none", "how": "出ない"})
        self.assertTrue(any("override_reason" in e for e in m.check_deploy(r, tri)))
        r["deploy"]["override_reason"] = "README.md:12 に、main は検証環境と書いてある"
        self.assertEqual(m.check_deploy(r, tri), [])
        unk = {"deploy": {"merge_reaches": "unknown", "source": "none"}}
        self.assertTrue(any("deploy.loc" in e for e in m.check_deploy(result(deploy={"merge_reaches": "none", "how": "x"}), unk)))
        self.assertEqual(m.check_deploy(result(deploy={"merge_reaches": "none", "how": "x", "loc": ["README.md:3"]}), unk), [])
        weak = result(deploy={"merge_reaches": "production", "how": "x"}, key_fact=dict(result()["key_fact"], level=2, loc=["src/a.ts:3"]))
        self.assertTrue(any("段3" in e for e in m.check_deploy(weak, tri)))
        self.assertTrue(any("merge_reaches" in e for e in m.check_deploy(result(deploy=None), tri)))
        self.assertEqual(m.check_deploy(result(deploy=None), {}), [])  # triage を渡さない使い方は、これまでどおり

    def test_render_lines(self):
        r = result(verdict="pass", deploy={"merge_reaches": "production", "how": "deploy.yml が main への push で deploy する"},
                   key_fact=dict(result()["key_fact"], level=3))
        out = m.render_human(r)
        self.assertIn("マージすると本番に出ます（根拠: deploy.yml が main への push で deploy する）。安全の決め手は、動かしては確かめていません。", out)
        r = result(verdict="pass", deploy={"merge_reaches": "none", "how": "rel.yml は tag の push で deploy する", "later": "tag を打ったとき"})
        self.assertIn("マージしても本番には出ません。本番に出るのは、tag を打ったときです（根拠: rel.yml は tag の push で deploy する）。", m.render_human(r))
        self.assertIn("- 本番: マージしても本番には出ません", m.render_github(r)["summary"])

    def test_rules_read_applied_must_be_text(self):
        r = result(rules_read=[{"path": "AGENTS.md", "status": "read", "applied": ["a", "b"]}])
        self.assertTrue(any("applied" in e for e in m.check_rules_read(r, {})))

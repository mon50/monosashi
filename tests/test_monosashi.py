import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "monosashi" / "scripts"))
import monosashi as m  # noqa: E402

DEFAULT = json.loads((ROOT / "skills/monosashi/assets/config.default.json").read_text())


def result(**kw):
    r = {"version": "1", "change": {"base": "main", "head": "abc1234", "purpose": "予約の確認メールを送る"},
         "triage": {"depth": "standard", "reason": "ふだんの大きさ"}, "findings": [], "human_decisions": [],
         "rule_proposals": [], "not_reviewed": ["実機での動き"]}
    r.update(kw)
    return r


def finding(sev="must_fix", file="src/a.ts", line=3, **kw):
    f = {"id": "F1", "question": "breaks", "severity": sev, "file": file, "line": line, "title": "返金が2回",
         "symptom": "返金が2回行われる", "cause": "確かめていない", "condition": "2度押し", "fix": {"local": "確かめる"}}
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
        h = {"id": "H1", "question": "20%でよいか", "answer_form": "yes_no", "reason_kind": "value_judgment", "reason": "未決"}
        self.assertEqual(m.verdict_of(result(findings=[finding("should_fix")], human_decisions=[h]), DEFAULT), "needs_human")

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
        self.assertTrue(out.startswith("**まず、「返金が2回」を直してください。**"))
        self.assertIn("https://github.com/example/app/blob/abc1234/src/a.ts#L3", out)
        self.assertNotIn("must_fix", out)

    def test_agent_waits_for_human(self):
        h = {"id": "H1", "question": "20%でよいか", "answer_form": "yes_no", "reason_kind": "value_judgment", "reason": "未決"}
        a = m.render_agent(result(human_decisions=[h], findings=[finding("nit")], verdict="needs_human"))
        self.assertEqual(a["wait_for_human"][0]["agent_action"], "wait_for_human")
        self.assertEqual(a["fixes"], [])

    def test_github_no_approve(self):
        g = m.render_github(result(findings=[finding()], verdict="block"))
        self.assertEqual(len(g["comments"]), 1)
        self.assertIn("マージ前に直すこと", g["summary"])


if __name__ == "__main__":
    unittest.main()

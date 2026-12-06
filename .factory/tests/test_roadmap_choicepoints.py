"""ROAD-1: `[?]` choice points in BACKLOG, Roadmap and --print. Offline."""
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
import dashboard  # noqa: E402
from obs import theme  # noqa: E402

BL = """# Backlog
## Milestone: M1 - First
- [x] AAA-1 Done (S)
- [ ] AAA-2 Agreed open (S)
- [?] AAA-3 Proposed one (M) - why next: unlocks AAA-2
- [?] AAA-4 Proposed two (S) - why next: follow-up
## Milestone: M2 - Only proposals
- [?] BBB-1 Lonely idea (S) - why next: because
"""
CP = "choice point - needs your yes"


def rm_html(text=BL):
    ms = dashboard.parse_backlog(text)
    return dashboard.render_roadmap(dashboard.roadmap(ms, [])), ms


class T(unittest.TestCase):
    def test_ac1_parse_proposed(self):
        ms = dashboard.parse_backlog(BL)
        st = [i["state"] for i in ms[0]["items"]]
        self.assertEqual(st, ["done", "todo", "proposed", "proposed"])
        other = dashboard.parse_backlog("## Milestone: M\n- [~] A-1 a\n- [!] A-2 b\n- [-] A-3 c\n")[0]["items"]
        self.assertEqual([i["state"] for i in other], ["doing", "blocked", "dropped"])

    def test_ac2_label_and_cue(self):
        html, _ = rm_html()
        self.assertEqual(html.count(CP), 3)
        self.assertIn("&#9670;", html)  # non-colour cue (icon)
        self.assertIn('class="rm-card proposed"', html)
        self.assertIn(".rm-card.proposed", theme.css())
        self.assertIn("dashed", re.search(r"\.rm-card\.proposed \{[^}]*\}", theme.css()).group(0))
        agreed = re.search(r'<li class="rm-card todo">.*?</li>', html).group(0)
        self.assertNotIn("choice point", agreed)
        plain, _ = rm_html("## Milestone: M1\n- [ ] AAA-2 Agreed open (S)\n")
        self.assertNotIn("choice point", plain)

    def test_ac3_theme_tokens_only(self):
        rule = " ".join(re.findall(r"[^\n]*(?:proposed|cp-label|rm-legend)[^\n]*", theme.css()))
        self.assertTrue(rule)
        self.assertNotRegex(rule, r"#[0-9a-fA-F]{3,6}\b|rgb\(")
        self.assertIn("var(--tag-blue-bg)", rule)
        self.assertIn("var(--tag-blue-text)", rule)
        html, _ = rm_html()
        self.assertNotRegex(html, r'style="[^"]*#[0-9a-fA-F]{3,6}')

    def test_ac4_legend(self):
        html, _ = rm_html()
        self.assertIn("rm-legend", html)
        legend = re.search(r'<p class="rm-legend.*?</p>', html).group(0)
        self.assertIn("choice point", legend)
        self.assertIn("agreed", legend)
        none, _ = rm_html("## Milestone: M1\n- [ ] AAA-2 Agreed open (S)\n")
        self.assertNotIn('class="rm-legend', none)

    def test_ac5_print_count(self):
        d = dashboard.collect()
        self.assertIn("proposed", d["backlog"]["counts"])
        d["backlog"]["counts"]["proposed"] = 3
        self.assertRegex(dashboard.summary(d), r"Choice points \| 3 proposed")
        d["backlog"]["counts"]["proposed"] = 0
        self.assertNotIn("Choice points", dashboard.summary(d))

    def test_ac6_pm_text(self):
        pm = open(os.path.join(ROOT, ".claude/agents/product-manager.md")).read()
        self.assertIn("[?]", pm)
        self.assertIn("why next", pm)
        self.assertIn("build order", pm.lower().replace("backlog order", "build order"))
        self.assertIn("PRD", pm)

    def test_ac7_promotion_and_totals(self):
        ms = dashboard.parse_backlog(BL)
        self.assertEqual((ms[0]["total"], ms[0]["done"], ms[0]["pct"]), (2, 1, 50))
        self.assertEqual(ms[1]["total"], 0)
        promoted = dashboard.parse_backlog(BL.replace("[?] AAA-3", "[ ] AAA-3"))
        self.assertEqual((promoted[0]["total"], promoted[0]["pct"]), (3, 33))
        html, _ = rm_html(BL.replace("[?] AAA-3", "[ ] AAA-3"))
        self.assertEqual(html.count(CP), 2)
        pol = open(os.path.join(ROOT, "docs/policies/prd-approval.md")).read()
        self.assertIn("`[?]`", pol)
        self.assertIn("`[ ]`", pol)

    def test_ac7_not_approval(self):
        import _prd
        import tempfile
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "docs/specs"))
        open(os.path.join(d, "docs/BACKLOG.md"), "w").write("## Milestone: M\n- [?] AAA-3 x (docs/specs/x.md)\n")
        open(os.path.join(d, "docs/specs/x.md"), "w").write("# PRD: x\n> Status: approved - 2026-01-01 - by user in chat\n")
        self.assertEqual(_prd.in_progress_approved(d), [])
        open(os.path.join(d, "docs/BACKLOG.md"), "w").write("## Milestone: M\n- [~] AAA-3 x (docs/specs/x.md)\n")
        self.assertEqual(_prd.in_progress_approved(d), ["x"])


    def _base(self):
        ms = dashboard.parse_backlog("## Milestone: M1 - Build\n- [?] AAA-3 Idea (S) - why next: x\n- [ ] AAA-2 Real (S)\n")
        return {"progress": {"milestones": ms}}

    def test_ac7_gates_flow_trace_ignore_proposed(self):
        import tempfile
        from obs import tab_gates, tab_flow, trace
        root = tempfile.mkdtemp()
        base = self._base()
        ids = [i["id"] for i in tab_gates.collect(root, base)["items"]]
        self.assertEqual(ids, ["AAA-2"])
        fl = tab_flow.collect(root, base)
        self.assertEqual([i["id"] for i in fl["items"]], ["AAA-2"])
        raw = base["progress"]["milestones"][0]["items"][0]
        self.assertEqual(raw["state"], "proposed")
        self.assertEqual(trace._item(raw, {"slug": "x"}, [], [], [])["broken"], [])

    def test_ac7_hooks_and_runner_ignore_proposed(self):
        import tempfile
        import _mission
        import _prd
        self.assertIsNone(_mission.ITEM_RE.match("- [?] AAA-3 Idea - why next: x"))
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "docs/specs"))
        line = "- [?] AAA-3 Idea (docs/specs/x.md)\n"
        open(os.path.join(d, "docs/BACKLOG.md"), "w").write("## Milestone: M1 - Build\n" + line)
        open(os.path.join(d, "docs/specs/x.md"), "w").write("# PRD: x\n> Status: approved - 2026-01-01 - by user in chat\n")
        self.assertEqual(_mission.items(d, {"milestone": "M1 - Build"}), [])
        self.assertEqual(_prd.backlog_items(d), [])
        self.assertEqual(_prd.approving_slug(d, "AAA-3"), "")
        self.assertEqual(_prd.in_progress_approved(d), [])
        if os.path.isfile(os.path.join(ROOT, "scripts", "runner_pick.py")):  # absent in light packs
            import runner_pick
            open(os.path.join(d, "docs/specs/x.md"), "w").write(
                "# PRD: x\n> Status: approved - 2026-01-01 - by user in chat - Backlog: AAA-3\n")
            self.assertEqual(runner_pick.in_progress_slugs(d), set())
            open(os.path.join(d, "docs/BACKLOG.md"), "w").write("## Milestone: M1 - Build\n" + line.replace("[?]", "[~]"))
            self.assertEqual(runner_pick.in_progress_slugs(d), {"x"})  # control: same item as [~] counts

if __name__ == "__main__":
    unittest.main()

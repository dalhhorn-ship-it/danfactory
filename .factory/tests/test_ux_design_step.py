"""UX-1: UX/UI design step and mock gate (docs/specs/ux-design-step.md). Offline structure checks."""
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class UxDesignStep(unittest.TestCase):
    def test_ac1_designer_agent(self):
        text = read(".claude/agents/ux-ui-designer.md")
        head = text.split("---")[1]
        meta = dict(l.split(":", 1) for l in head.strip().splitlines() if ":" in l)
        self.assertEqual(meta["name"].strip(), "ux-ui-designer")
        self.assertEqual(meta["tools"].strip(), "Read, Grep, Glob, Write, Edit")
        self.assertEqual(meta["model"].strip(), "sonnet")
        self.assertIn("software-architect", text)
        self.assertNotIn("architect agent", text)
        self.assertIn("docs/design/<feature-slug>/", text)

    def test_ac2_template_field(self):
        self.assertIn("UI impact: none | minor | major", read("docs/specs/_TEMPLATE.md"))
        self.assertIn("UI impact", read(".claude/agents/product-manager.md"))

    def test_ac3_routing_row_between_prd_and_software_design(self):
        rows = [l for l in read("docs/operating-model/AGENT-ROUTING.md").splitlines() if l.startswith("| ")]

        def idx(prefix):
            return next(i for i, l in enumerate(rows) if l.startswith("| " + prefix))

        self.assertLess(idx("PRD (gate)"), idx("Design (UX/UI)"))
        self.assertLess(idx("Design (UX/UI)"), idx("Design (software)"))
        self.assertIn("`ux-ui-designer`", rows[idx("Design (UX/UI)")])
        for path in ("software-product", "adopt-existing"):
            self.assertIn("ux-ui-designer", rows[idx(path + " |")])
        self.assertIn("ux-ui-designer", read("docs/operating-model/DECISION-TREE.md"))

    def test_ac4_policy_and_design_layout(self):
        p = read("docs/policies/mock-approval.md")
        self.assertLessEqual(len(p.splitlines()), 40)
        for needle in ("Mock: approved", "docs/design/<slug>/README.md", "Stop and wait"):
            self.assertIn(needle, p)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs/design/_TEMPLATE/README.md")))
        self.assertIn("mock-approval.md", read("docs/policies/prd-approval.md"))
        self.assertIn("mock approval needed", read("docs/policies/mission.md"))
        self.assertIn("mock-approval.md", read("docs/INDEX.md"))

    def test_ac5_developer_refuses_without_mock(self):
        d = read(".claude/agents/developer.md")
        self.assertIn("BLOCKED — no approved mock", d)
        self.assertIn("UI impact: major", d)

    def test_ac7_tester_compares_against_mock(self):
        t = read(".claude/agents/ui-comprehensive-tester.md")
        self.assertIn("Mock: approved", t)
        self.assertIn("handoff spec", t)

    def test_template_has_no_approval_token(self):
        self.assertNotIn("Mock: approved", read("docs/design/_TEMPLATE/README.md"))

    def test_designer_never_self_approves(self):
        self.assertIn("Never write the `Mock: approved` line", read(".claude/agents/ux-ui-designer.md"))


if __name__ == "__main__":
    unittest.main()

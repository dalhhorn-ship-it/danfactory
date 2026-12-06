"""NAME-1: working project name and the dashboard fallback chain. Offline."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import dashboard  # noqa: E402


def repo(goal=None, prd=None, folder="my-cool_app"):
    base = tempfile.mkdtemp()
    root = os.path.join(base, folder)
    os.makedirs(os.path.join(root, "docs", "specs"))
    if goal:
        open(os.path.join(root, "docs", "GOAL.md"), "w").write(goal)
    if prd:
        open(os.path.join(root, "docs", "specs", "a.md"), "w").write(prd)
    return root


def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as fh:
        return fh.read()


class NameChain(unittest.TestCase):
    def test_ac1_goal_h1(self):
        r = repo(goal="# Recipe Box\n", prd="# PRD: Other\n> Status: approved\n")
        self.assertEqual(dashboard.resolve_name({}, False, root=r), "Recipe Box")

    def test_ac2_approved_prd(self):
        r = repo(goal="# Goal\n", prd="# PRD: Pantry sync\n> Status: approved · x\n")
        self.assertEqual(dashboard.resolve_name({}, False, root=r), "Pantry sync")
        r = repo(prd="# PRD: Draft one\n> Status: draft\n")
        self.assertNotEqual(dashboard.resolve_name({}, False, root=r), "Draft one")

    def test_ac3_folder_name(self):
        n = dashboard.resolve_name({}, False, root=repo(goal="# Goal\n"))
        self.assertEqual(n, "My Cool App")
        d = dashboard.collect()
        d["project"]["name"] = ""
        self.assertNotIn("Untitled project", dashboard.render(d))

    def test_ac4_template(self):
        self.assertEqual(dashboard.resolve_name({}, True, "danfactory", root=repo()), "danfactory (template)")

    def test_ac5_set_name_wins(self):
        r = repo(goal="# Recipe Box\n")
        self.assertEqual(dashboard.resolve_name({"name": "Mine"}, True, root=r), "Mine")

    def test_ac6_titles(self):
        d = dashboard.collect()
        d["project"]["name"] = "Zed"
        page = dashboard.render(d)
        self.assertIn("<title>Zed status</title>", page)
        self.assertNotIn("Untitled project", page)

    def test_ac7_ac8_instructions_and_schema(self):
        self.assertIn("name_status", json.loads(read("factory.json"))["project"])
        for p in (".claude/skills/brainstorm/SKILL.md", ".claude/agents/product-manager.md"):
            t = read(p)
            self.assertIn("name_status: working", t)
            self.assertIn("Never overwrite a non-empty name", t)
        self.assertIn("name_status: confirmed", read(".claude/skills/brainstorm/SKILL.md"))


if __name__ == "__main__":
    unittest.main()

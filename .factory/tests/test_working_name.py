"""NAME-1: working project name and the dashboard fallback chain. Offline."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import dashboard  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_template import copy_repo  # noqa: E402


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

    def test_prd_status_anchored(self):
        r = repo(prd="# PRD: Quoter\n> Status: draft\nNote: the line Status: approved is quoted here\n")
        self.assertEqual(dashboard.resolve_name({}, False, root=r), "My Cool App")

    def test_ac3_folder_name(self):
        n = dashboard.resolve_name({}, False, root=repo(goal="# Goal\n"))
        self.assertEqual(n, "My Cool App")
        d = dashboard.collect()
        d["template_mode"] = False
        d["project"]["name"] = n
        page = dashboard.render(d)
        self.assertIn("<title>My Cool App status</title>", page)
        self.assertNotIn("Untitled project", page)

    def test_ac4_template(self):
        self.assertEqual(dashboard.resolve_name({}, True, "danfactory", root=repo()), "danfactory (template)")

    def test_ac5_set_name_wins(self):
        r = repo(goal="# Recipe Box\n")
        self.assertEqual(dashboard.resolve_name({"name": "Mine"}, True, root=r), "Mine")

    def test_ac6_titles(self):
        d = dashboard.collect()
        d["template_mode"] = False
        d["project"]["name"] = dashboard.resolve_name({}, False, root=repo(goal="# Recipe Box\n"))
        page = dashboard.render(d)
        self.assertIn("<title>Recipe Box status</title>", page)
        self.assertIn("<h1>Recipe Box</h1>", page)
        self.assertNotIn("Untitled project", page)

    def test_bootstrap_name_status(self):
        """No positional name: project.name and name_status stay empty; a passed name is confirmed."""
        for args, want in (([], ("", "")), (["demo"], ("demo", "confirmed"))):
            d = os.path.join(tempfile.mkdtemp(), "proj")
            copy_repo(d)
            if subprocess.run(["git", "-C", d, "config", "--get", "remote.origin.url"], capture_output=True).returncode == 0:
                subprocess.run(["git", "-C", d, "remote", "remove", "origin"], check=True)  # bootstrap refuses the template origin
            r = subprocess.run(["bash", "scripts/bootstrap.sh"] + args, cwd=d, capture_output=True, text=True,
                               env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url.%s.insteadOf" % os.path.join(d, "nowhere"),
                                        GIT_CONFIG_VALUE_0="https://github.com/dalhhorn-ship-it/danfactory"))
            self.assertEqual(r.returncode, 0, r.stderr)
            p = json.loads(open(os.path.join(d, "factory.json")).read())["project"]
            self.assertEqual((p["name"], p["name_status"]), want)

    def test_ac7_ac8_instructions_and_schema(self):
        self.assertIn("name_status", json.loads(read("factory.json"))["project"])
        for p in (".claude/skills/brainstorm/SKILL.md", ".claude/agents/product-manager.md"):
            t = read(p)
            self.assertIn("name_status: working", t)
            self.assertIn("Never overwrite a non-empty name", t)
        self.assertIn("name_status: confirmed", read(".claude/skills/brainstorm/SKILL.md"))


if __name__ == "__main__":
    unittest.main()

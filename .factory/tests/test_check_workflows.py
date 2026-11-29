"""Workflow files must parse (docs/specs/homebrain-learnings.md, part G, criteria 14-15): scripts/check_workflows.py."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_workflows  # noqa: E402

GOOD = '''name: ci
on: [push]
jobs:
  ci:
    permissions:  # job level: a comment with a colon
      contents: read
    steps:
      - name: "Smoke (copy: check.sh)"
        with: { fetch-depth: 0 }
        run: |
          echo "a: b"
          echo done
      - name: Plain name
        run: BASE=${{ github.sha }} python3 x.py
'''
BAD = GOOD.replace('"Smoke (copy: check.sh)"', 'Smoke (copy: check.sh)')


class CheckWorkflows(unittest.TestCase):
    def proj(self, text):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, ".github", "workflows"))
        with open(os.path.join(d, ".github", "workflows", "ci.yml"), "w", encoding="utf-8") as fh:
            fh.write(text)
        return d

    def test_c14_good_file_and_this_repo_parse(self):
        self.assertEqual(check_workflows.check(self.proj(GOOD)), [])
        self.assertEqual(check_workflows.check(ROOT), [])

    def test_c15_unquoted_colon_fails_with_file_and_line(self):
        d = self.proj(BAD)
        self.assertEqual([(p[0], p[1]) for p in check_workflows.check(d)], [(os.path.join(".github", "workflows", "ci.yml"), 8)])
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_workflows.py"), d], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ci.yml:8:", r.stderr)

    def test_c15_stdlib_check_alone_catches_it(self):
        self.assertEqual([n for n, _ in check_workflows.stdlib_check(os.path.join(self.proj(BAD), ".github", "workflows", "ci.yml"))], [8])
        self.assertEqual(check_workflows.stdlib_check(os.path.join(self.proj(GOOD), ".github", "workflows", "ci.yml")), [])


if __name__ == "__main__":
    unittest.main()

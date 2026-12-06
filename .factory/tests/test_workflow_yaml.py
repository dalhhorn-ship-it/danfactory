"""Workflow files must stay valid YAML (a plain `name:` value holding ": " made ci.yml invalid, so every run
failed before any job started). Stdlib only: a targeted check for unquoted plain scalars with ": " or " #"."""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEY = re.compile(r"^\s*(?:-\s+)?(name|run|if):\s+(.*)$")


def bad_lines(text):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        m = KEY.match(line)
        if not m:
            continue
        val = m.group(2).strip()
        if not val or val[0] in "\"'|>[{" or val.startswith("${{"):
            continue
        if ": " in val.split(" #")[0]:
            out.append("%d: %s" % (n, line.strip()))
    return out


class WorkflowYaml(unittest.TestCase):
    def test_no_plain_scalar_with_colon_space(self):
        files = glob.glob(os.path.join(ROOT, ".github", "workflows", "*.y*ml"))
        self.assertTrue(files)
        for f in files:
            with open(f, encoding="utf-8") as fh:
                self.assertEqual(bad_lines(fh.read()), [], f)

    def test_detector_catches_the_old_bug(self):
        self.assertTrue(bad_lines("      - name: smoke (a temp copy: check.sh)\n"))
        self.assertFalse(bad_lines('      - name: "smoke (a temp copy: check.sh)"\n'))
        self.assertFalse(bad_lines("        run: python3 x.py  # note: fine\n"))


if __name__ == "__main__":
    unittest.main()

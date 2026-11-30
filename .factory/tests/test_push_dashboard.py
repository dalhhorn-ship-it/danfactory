"""PUSH-1 push-time dashboard hook (docs/specs/push-dashboard-and-debt-nudge.md, ACs 1-5, 7-9).
The real hook as a subprocess in a temp project dir; the dashboard build is stubbed. No network."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOOK = os.path.join(ROOT, ".claude", "hooks", "push_dashboard.py")
URL = "https://example.test/artifact/abc"
MISSION = ("# Mission: demo\n\n<!-- mission:start -->\nslug: demo\nstatus: active\ngo: \"go\"\n"
           "date: 2026-01-01\nstarted_at: 2026-01-01T00:00:00Z\nbranch: mission/demo\nmilestone: M5\n"
           "scope_in: x\nscope_out: y\n<!-- mission:end -->\n")


class T(unittest.TestCase):
    def proj(self, url=URL, mission=False):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "factory.json"), "w") as fh:
            json.dump({"integrations": {"dashboard_url": url}}, fh)
        if mission:
            os.makedirs(os.path.join(d, "docs", "missions"))
            with open(os.path.join(d, "docs", "missions", "demo.md"), "w") as fh:
                fh.write(MISSION)
        return d

    def run_hook(self, cmd, resp=None, root=None, build="true", tool="Bash"):
        root = root or self.proj()
        marker = os.path.join(root, "built")
        stub = build if build != "true" else "touch " + marker
        env = dict(os.environ, CLAUDE_PROJECT_DIR=root, PUSH_DASHBOARD_BUILD_CMD=stub)
        ev = {"tool_name": tool, "tool_input": {"command": cmd},
              "tool_response": resp if resp is not None else {"stdout": "", "stderr": "To origin\n   a..b  x -> x", "interrupted": False}}
        t = time.time()
        p = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(ev), capture_output=True, text=True, env=env, cwd=root)
        self.elapsed = time.time() - t
        self.assertEqual(p.returncode, 0)
        out = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout.strip() else ""
        return out, os.path.exists(marker)

    def test_hit_rebuilds_and_injects(self):  # AC1, 8, 9
        out, built = self.run_hook("git push")
        self.assertTrue(built)
        self.assertIn(URL, out)
        self.assertIn("link in one line", out)
        self.assertIn("none", out)
        self.assertIn("TECH-DEBT", out)
        self.assertIn("Artifact", out)
        self.assertLessEqual(len(out), 450)
        self.assertLess(self.elapsed, 2)

    def test_failed_push_is_silent(self):  # AC2
        for resp in ({"stdout": "", "stderr": "", "exit_code": 1},
                     {"stdout": "", "stderr": "! [rejected] main -> main (fetch first)\nerror: failed to push some refs"},
                     {"stdout": "", "stderr": "", "interrupted": True},
                     {"stdout": "", "stderr": "remote: error: hook declined to update"}):
            out, built = self.run_hook("git push", resp)
            self.assertEqual((out, built), ("", False), resp)

    def test_non_push_is_silent(self):  # AC3
        for cmd in ("git commit -m x", "git status", "git pushx", 'echo "git push"', "echo git push", "git log --grep push",
                    "git commit -m 'git push later'", "ls", "cat > f <<EOF\ngit push\nEOF",
                    "cat <<'EOF' > notes.md\nthen git push\nEOF\ngit status", 'git commit -m "x\ngit push"'):
            out, built = self.run_hook(cmd)
            self.assertEqual((out, built), ("", False), cmd)
        self.assertEqual(self.run_hook("git push", tool="Edit"), ("", False))

    def test_variants_detected(self):  # AC4
        for cmd in ("git push -u origin x", "cd d && git push", "git -C dir push", "git add . ; git commit -m x && git push origin main",
                    "FOO=1 git push", "(git push)", "git -c a=b push --force-with-lease",
                    "git status\ngit push", "git add .\ngit commit -m x\ngit push origin main",
                    'git commit -m "a\n\nb" && git push'):
            out, built = self.run_hook(cmd)
            self.assertTrue(built and out, cmd)

    def test_success_output_with_failure_words_still_fires(self):  # AC1 (no false misses)
        for resp in ({"stdout": "", "stderr": " * [new branch]      rejected-fix -> rejected-fix"},
                     {"stdout": "error: 0\ntest_failed_push ok", "stderr": "To origin\n   a..b  x -> x"}):
            out, built = self.run_hook("git push && echo 'error: 0'", resp)
            self.assertTrue(built and out, resp)

    def test_build_failure_and_no_url(self):  # AC5
        out, built = self.run_hook("git push", build="false")
        self.assertIn("rebuild failed", out)
        self.assertNotIn(URL, out)
        out, built = self.run_hook("git push", root=self.proj(url=""))
        self.assertTrue(built)
        self.assertIn("integrations.dashboard_url is empty", out)
        self.assertIn("file path", out)
        self.assertLessEqual(len(out), 450)

    def test_mission_adds_no_question(self):  # AC7
        out, _ = self.run_hook("git push", root=self.proj(mission=True))
        self.assertIn("morning report", out)
        self.assertIn("ask nothing", out)
        self.assertLessEqual(len(out), 450)

    def test_no_artifact_tool_wording(self):  # AC6
        out, _ = self.run_hook("git push")
        self.assertIn("file path only", out)
        self.assertIn("No Artifact tool: report the file path instead", out)

    def test_slow_build_and_bad_input_fail_open(self):  # AC8
        out, _ = self.run_hook("git push", build="sleep 5")
        self.assertIn("failed", out)
        self.assertLess(self.elapsed, 2.5)
        p = subprocess.run([sys.executable, "-B", HOOK], input="not json", capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        p = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps({"tool_input": {"command": 5}}),
                           capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()

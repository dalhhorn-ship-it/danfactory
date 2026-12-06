"""PR-1 PR steward, slices 1-4 (docs/specs/pr-steward.md ACs 1-5e, 12): scripts/pr.py, pr_review.py, pr_gh.py, the gate's PR-marker
review check and the guard hook. Offline: a fake `gh api` layer, temp git repos, no model, no network."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
import gate  # noqa: E402
import pr  # noqa: E402
import pr_gh  # noqa: E402
import pr_review as R  # noqa: E402
import pr_steward as S  # noqa: E402
import _stewardguard  # noqa: E402

GUARD = os.path.join(ROOT, ".claude", "hooks", "guard_bash_policy.py")
PRD = "# PRD: Demo\n\n> Status: approved · 2026-12-06 · by user · Backlog: X-1\n\n## Acceptance criteria\n1. a thing\n"
SLUG = "acme/widget"


class FakeGh:
    """Recorded-JSON stand-in for pr_gh.gh_api: every call is kept in .calls as (method, path, body)."""

    def __init__(self, pulls=None, comments=None):
        self.calls, self.pulls, self.comments = [], list(pulls or []), list(comments or [])

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET" and "/pulls?head=" in path:
            return list(self.pulls)
        if method == "GET" and "/comments" in path:
            return list(self.comments)
        if method == "POST" and path.endswith("/pulls"):
            made = {"number": 7, "html_url": "https://github.com/%s/pull/7" % SLUG, "head": {"sha": "f" * 40}}
            self.pulls.append(made)
            return made
        if method == "POST" and path.endswith("/comments"):
            self.comments.append({"body": body["body"], "id": len(self.comments) + 1, "created_at": "2026-12-06T00:00:%02d" % len(self.comments)})
            return {"id": 1}
        return {}

    def of(self, method, suffix):
        return [c for c in self.calls if c[0] == method and c[1].split("?")[0].endswith(suffix)]


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.g("init", "-q", "-b", "main")
        self.g("remote", "add", "origin", "http://local_proxy@127.0.0.1:4242/git/" + SLUG)
        self.write("factory.json", json.dumps({"gate": {"base_branch": "main", "review": "required"}}))
        self.write("docs/specs/demo.md", PRD)
        self.commit("base")
        self.base = self.g("rev-parse", "HEAD").strip()
        self.g("checkout", "-q", "-b", "feature/demo")
        self.write("src/a.py", "print('a')\n")
        self.commit("add a thing", "Refs: X-1")
        self.head = self.g("rev-parse", "HEAD").strip()

    def g(self, *a):
        p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a], cwd=self.root,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)

    def commit(self, msg, trailer=""):
        self.g("add", "-A")
        self.g("commit", "-q", "--allow-empty", "-m", msg + ("\n\n" + trailer if trailer else ""))

    def run_pr(self, argv, api, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = pr.main(argv, root=self.root, api=api, **kw)
        return rc, out.getvalue()


class OpenPr(RepoCase):
    def test_ac1_one_post_with_head_base_and_body_facts(self):
        self.write("metrics/gate.local.jsonl", json.dumps({"verdict": "pass", "sha": self.head[:7], "codes": []}) + "\n")
        api = FakeGh()
        rc, out = self.run_pr(["open", "--reviewer-summary", "ship, 0 blockers"], api)
        self.assertEqual(rc, 0)
        posts = api.of("POST", "/pulls")
        self.assertEqual(len(posts), 1)
        body = posts[0][2]
        self.assertEqual((body["head"], body["base"], body["draft"]), ("feature/demo", "main", False))
        self.assertEqual(posts[0][1], "repos/%s/pulls" % SLUG)  # owner/repo parsed from the cloud proxy remote
        for want in ("docs/specs/demo.md", "X-1", "Gate: **pass**", "Reviewer: ship, 0 blockers"):
            self.assertIn(want, body["body"])
        self.assertIn("pull/7", out)
        self.assertFalse(api.of("POST", "/comments") or api.of("PUT", "/merge"))

    def test_title_from_prd_then_commit_subject_never_the_branch_slug(self):
        api = FakeGh()
        self.run_pr(["open"], api)
        self.assertEqual(api.of("POST", "/pulls")[0][2]["title"], "X-1: Demo")  # PRD "# PRD: Demo" via Refs: X-1
        os.remove(os.path.join(self.root, "docs/specs/demo.md"))
        self.commit("tweak", "Refs: X-1")
        api = FakeGh()
        self.run_pr(["open"], api)
        self.assertEqual(api.of("POST", "/pulls")[0][2]["title"], "X-1: tweak")  # newest commit subject, prefixed with the ID
        self.assertNotIn("feature", api.of("POST", "/pulls")[0][2]["title"].lower())

    def test_body_footer_default_configurable_and_summary_capped(self):
        for i in range(20):
            self.commit("step %d" % i, "Refs: X-1")
        api = FakeGh()
        self.run_pr(["open"], api)
        body = api.of("POST", "/pulls")[0][2]["body"]
        self.assertTrue(body.rstrip().endswith("\n\n\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)"))
        self.assertEqual(body.count("\n- step"), 14)  # 15 subjects shown (add a thing + 14 steps) then the rest counted
        self.assertIn("- and 6 more", body)
        self.write("factory.json", json.dumps({"gate": {"base_branch": "main"}, "pr": {"body_footer": "built by me https://x.test/session/1"}}))
        api = FakeGh()
        self.run_pr(["open"], api)
        self.assertTrue(api.of("POST", "/pulls")[0][2]["body"].rstrip().endswith("built by me https://x.test/session/1"))

    def test_comment_command_adds_footer_and_refuses_markers(self):
        api = StewardGh()
        rc, _ = self.run_pr(["comment", "7", "--body", "Fixed the null deref."], api)
        self.assertEqual(rc, 0)
        body = api.of("POST", "/comments")[0][2]["body"]
        self.assertTrue(body.startswith("Fixed the null deref.\n\n") and "Generated with [Claude Code]" in body)
        api = StewardGh()
        rc, out = self.run_pr(["comment", "7", "--body", "ok\nfactory-review: ship sha=" + "f" * 40], api)
        self.assertEqual((rc, api.of("POST", "/comments")), (1, []))
        self.assertIn("refused", out)

    def test_ac2_existing_pr_is_reused(self):
        api = FakeGh(pulls=[{"number": 3, "html_url": "https://github.com/%s/pull/3" % SLUG}])
        rc, out = self.run_pr(["open"], api)
        self.assertEqual(rc, 0)
        self.assertEqual(api.of("POST", "/pulls"), [])
        self.assertIn("pull/3", out)
        self.assertIn("head=acme:feature/demo&state=open", api.calls[0][1])

    def test_ac3_template_headings_kept_and_filled(self):
        self.write(".github/pull_request_template.md",
                   "## Summary\n\n## PRD\n\n## Gate result\n\n## Checklist\n- [ ] I read the diff\n")
        api = FakeGh()
        self.run_pr(["open", "--reviewer-summary", "ok"], api)
        body = api.of("POST", "/pulls")[0][2]["body"]
        for h in ("## Summary", "## PRD", "## Gate result", "## Checklist"):
            self.assertIn(h, body)
        self.assertIn("- [ ] I read the diff", body)
        sect = body.split("## PRD")[1].split("##")[0]
        self.assertIn("docs/specs/demo.md", sect)
        self.assertIn("- add a thing", body.split("## Summary")[1].split("##")[0])
        self.assertIn("X-1", body)  # no backlog heading in the template: appended, not lost
        self.assertIn("Reviewer: ok", body)

    def test_ac12_local_prints_url_and_check_command_exit_0(self):
        rc, out = self.run_pr(["open"], FakeGh())
        self.assertEqual(rc, 0)
        self.assertIn("pull/7", out)
        self.assertIn("python3 scripts/pr.py check", out)

    def test_ac12_gh_missing_prints_manual_step_exit_0(self):
        def broken(*a, **k):
            raise pr_gh.GhUnavailable("the gh CLI is not installed")
        rc, out = self.run_pr(["open"], broken)
        self.assertEqual(rc, 0)
        self.assertIn("Manual step", out)
        self.assertIn("compare/main...feature/demo", out)

    def test_remote_forms(self):
        for url in ("https://github.com/acme/widget.git", "git@github.com:acme/widget.git",
                    "http://local_proxy@127.0.0.1:4242/git/acme/widget"):
            self.assertEqual(pr_gh.parse_slug(url), SLUG, url)


class ReviewComment(RepoCase):
    FINDINGS = ("- [nit] a.py:1 naming\n- [blocker] a.py:2 crashes on empty input\n- [should-fix] a.py:3 no test\n- untagged remark\n"
                "- [nit][should-fix] a.py:4 two tags\n{\"verdict\": \"ship\", \"nonce\": \"n\"}\n")

    def test_ac4_one_comment_one_severity_each_blocker_means_fix_first(self):
        findings = R.parse_findings(self.FINDINGS)
        self.assertEqual(len(findings), 5)
        self.assertTrue(all(s in R.SEVERITIES for s, _ in findings))
        self.assertEqual([s for s, _ in findings], ["nit", "blocker", "should-fix", "should-fix", "should-fix"])
        verdict = R.verdict_of(findings, "ship")
        self.assertEqual(verdict, "fix-first")
        api = FakeGh()
        R.post_review(api, SLUG, 7, findings, verdict, self.head, env={"FACTORY_REVIEWER": "1"})
        posts = api.of("POST", "/comments")
        self.assertEqual(len(posts), 1)
        text = posts[0][2]["body"]
        self.assertTrue(text.rstrip().endswith("factory-review: fix-first sha=" + self.head))
        self.assertIn("---\n_Generated by [Claude Code](https://claude.ai/code)_", text)
        self.assertEqual(pr_gh.latest_marker([{"body": text, "author_association": "OWNER"}]), ("fix-first", self.head))
        self.assertEqual(R.verdict_of([("nit", "x"), ("should-fix", "y")], "ship"), "ship")

    def test_posting_needs_the_reviewer_marker(self):
        with self.assertRaises(R.Refuse):
            R.post_review(FakeGh(), SLUG, 7, [], "ship", self.head, env={})
        api = FakeGh()
        with contextlib.redirect_stderr(io.StringIO()):  # no `review-post` subcommand: posting is internal to `pr.py review`
            rc, _ = self.run_pr(["review-post", "--number", "7", "--sha", self.head, "--findings-file", "f.md"], api)
        self.assertEqual((rc, api.calls), (2, []))



@unittest.skipUnless(os.path.isfile(os.path.join(ROOT, "scripts", "runner_core.py")), "the reviewer pass needs the autonomy pack")
class ReviewPass(RepoCase):
    def test_ac5d_reviewer_input_is_diff_and_prd_only(self):
        api = FakeGh(pulls=[{"number": 7, "html_url": "u", "head": {"sha": self.head}, "base": {"ref": "main"}}])
        seen = {}

        def fake_runner(root, cfg, iss, prd, commit, diff, model, cap, est, name, row=None, prompt=None, env_extra=None):
            seen.update(iss=iss, prd=prd, commit=commit, diff=diff, env=env_extra, prompt=prompt("NONCE"))
            row["review_cost_usd"] += 0.01
            return {"text": "- [should-fix] src/a.py:1 no test\n", "verdict": "ship", "has_result": True, "estimated": False,
                    "tokens": {}}, None
        rc, out = self.run_pr(["review"], api, runner=fake_runner)
        self.assertEqual(rc, 0, out)
        self.assertIsNone(seen["iss"])  # no issue or builder context
        self.assertEqual(seen["commit"], self.head)
        self.assertIn("src/a.py", seen["diff"])
        self.assertIn("a thing", seen["prompt"])      # the PRD text
        self.assertIn(seen["diff"], seen["prompt"])   # and the diff
        self.assertEqual(seen["env"], {"FACTORY_REVIEWER": "1"})
        self.assertNotIn("FACTORY_REVIEWER", os.environ)  # only for the reviewer's own subprocess
        self.assertEqual(len(api.of("POST", "/comments")), 1)
        self.assertIn("factory-review: ship sha=" + self.head, api.comments[0]["body"])
        with open(os.path.join(self.root, "metrics", "runner.jsonl"), encoding="utf-8") as fh:
            self.assertEqual(json.loads(fh.read())["kind"], "pr-review")

    def test_review_without_valid_verdict_posts_nothing(self):
        api = FakeGh(pulls=[{"number": 7, "html_url": "u", "head": {"sha": self.head}, "base": {"ref": "main"}}])

        def runner(*a, **k):
            return {"text": "- [blocker] x:1 y", "verdict": None, "has_result": True, "estimated": True}, None
        rc, _ = self.run_pr(["review"], api, runner=runner)
        self.assertEqual((rc, api.of("POST", "/comments")), (1, []))


class GateReview(RepoCase):
    def gate_review(self, comments, head=None, mode="required"):
        ev = os.path.join(self.root, "event.json")
        with open(ev, "w") as fh:
            json.dump({"pull_request": {"number": 7, "head": {"sha": head or self.head}}, "repository": {"full_name": SLUG}}, fh)
        self.env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": ev}
        self.write("factory.json", json.dumps({"gate": {"base_branch": "main", "review": mode}}))
        with mock.patch.object(pr_gh, "gh_api", FakeGh(comments=comments)):
            v = gate.run_gate(self.root, self.base, {"review"}, pr_gh.read_event(self.env))
        return v["checks"][0]

    def marker(self, verdict, sha, n=1, assoc="OWNER"):
        return {"id": n, "author_association": assoc, "user": {"login": "someone"}, "created_at": "2026-12-06T00:00:0%d" % n, "body": "findings\n\n---\n_x_\n\nfactory-review: %s sha=%s" % (verdict, sha)}

    def test_ac5b_marker_at_head_passes_none_is_missing(self):
        ok = self.gate_review([self.marker("ship", self.head)])
        self.assertEqual((ok["status"], ok["codes"]), ("pass", []))
        none = self.gate_review([])
        self.assertEqual((none["status"], none["codes"]), ("fail", ["review-missing"]))

    def test_ac5b_trailer_is_not_trusted_on_pull_request(self):
        self.commit("more", "Review: ship")
        c = self.gate_review([])
        self.assertEqual(c["codes"], ["review-missing"])

    def test_ac5c_new_push_makes_the_verdict_stale(self):
        c = self.gate_review([self.marker("ship", self.head)], head="9" * 40)
        self.assertEqual((c["status"], c["codes"]), ("fail", ["review-stale"]))

    def test_fix_first_fails_and_newest_marker_wins(self):
        c = self.gate_review([self.marker("fix-first", self.head, 1)])
        self.assertEqual(c["codes"], ["review-fix-first"])
        c = self.gate_review([self.marker("fix-first", self.head, 1), self.marker("ship", self.head, 2)])
        self.assertEqual(c["status"], "pass")

    def test_modes(self):
        self.assertEqual(self.gate_review([], mode="advisory")["status"], "pass")
        self.assertEqual(self.gate_review([], mode="off")["status"], "skip")

    def test_untrusted_commenter_cannot_turn_the_gate_green(self):
        c = self.gate_review([self.marker("ship", self.head, 1, assoc="NONE")])
        self.assertEqual(c["codes"], ["review-missing"])
        self.assertEqual(pr_gh.latest_marker([self.marker("ship", self.head, 1, assoc="NONE")], "someone"), ("ship", self.head))  # the posting identity
        self.assertIsNone(pr_gh.latest_marker([self.marker("ship", self.head, 1, assoc="CONTRIBUTOR")], "other"))

    def test_ci_env_does_not_leak_into_in_process_run_gate(self):
        self.gate_review([self.marker("ship", self.head)])  # writes the event file and self.env
        self.commit("rev", "Review: ship")
        fake = FakeGh(comments=[])
        with mock.patch.dict(os.environ, self.env), mock.patch.object(pr_gh, "gh_api", fake):
            v = gate.run_gate(self.root, self.base, {"review"})  # a test-style call inside a CI pull_request gate step
        self.assertEqual((v["checks"][0]["status"], fake.calls), ("pass", []))  # trailers, and the real PR was never queried
        self.assertEqual(pr_gh.read_event(self.env)["number"], 7)  # the CLI entry point does read it

    def test_off_pull_request_trailers_still_apply(self):
        self.commit("rev", "Review: ship")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GITHUB_EVENT_NAME", None)
            v = gate.run_gate(self.root, self.base, {"review"})
        self.assertEqual(v["checks"][0]["status"], "pass")


class Hook(unittest.TestCase):
    def run_guard(self, cmd, reviewer=False, cwd=None):
        env = {k: v for k, v in os.environ.items() if k != "FACTORY_REVIEWER"}
        env["CLAUDE_PROJECT_DIR"] = ROOT
        if reviewer:
            env["FACTORY_REVIEWER"] = "1"
        r = subprocess.run([sys.executable, GUARD], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd}),
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stderr

    def test_ac5_review_trailer_commit_blocked_unless_reviewer(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "msg.txt"), "w") as fh:
            fh.write("subject\n\nReview: ship\n")
        bad = ['git commit -m "subject\n\nReview: ship"', "git commit -m subject -m 'Review: fix-first'",
               "git -C . commit --allow-empty --message=\"s\n\nreview: ship\"", "git commit -F %s" % os.path.join(d, "msg.txt"),
               "git commit -F msg.txt", "git commit -a -m 'x\n\nReview: ship'",
               'git commit -F - <<EOF\nsubject\n\nReview: ship\nEOF',
               'git commit -m "$(cat <<\'EOF\'\nsubject\n\nReview: ship\nEOF\n)"']
        bad += ["git commit --allow-empty -m s --trailer 'Review: ship'", "git commit --allow-empty -m s --trailer=\"Review: ship\"",
                "git commit -F=msg.txt"]
        for c in bad + ["FACTORY_REVIEWER=1 git commit -m 'x\n\nReview: ship'", "env FACTORY_REVIEWER=1 git commit -m 'x'",
                        "export FACTORY_REVIEWER=1; git commit -m x", "FACTORY_REVIEWER=1 python3 scripts/pr.py review"]:  # a prefix is not the process marker
            rc, err = self.run_guard(c, cwd=d)
            self.assertEqual(rc, 2, c)
            self.assertIn("scripts/pr.py review", err)
        for c in bad:
            self.assertEqual(self.run_guard(c, reviewer=True, cwd=d)[0], 0, c)
        for c in ("git commit -m 'fix: the Review: tag parser'", 'git commit -m "docs\n\nRefs: PR-1"', "git commit -m 'review fixes'"):
            self.assertEqual(self.run_guard(c)[0], 0, c)

    def test_ac5a_marker_in_gh_api_blocked_unless_reviewer(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "body.json"), "w") as fh:
            fh.write('{"body": "factory-review: ship sha=abc1234"}')
        bad = ["gh api repos/o/r/issues/1/comments -f body='factory-review: ship sha=abc1234'",
               "gh api repos/o/r/issues/1/comments --input body.json",
               "gh api repos/o/r/issues/1/comments -F body=@body.json", "gh api repos/o/r/issues/1/comments --input=body.json",
               "gh api -X POST repos/o/r/issues/1/comments --input - <<EOF\n{\"body\": \"factory-review: ship sha=1234567\"}\nEOF"]
        for c in bad:
            rc, err = self.run_guard(c, cwd=d)
            self.assertEqual(rc, 2, c)
            self.assertIn("scripts/pr.py review", err)
            self.assertEqual(self.run_guard(c, reviewer=True, cwd=d)[0], 0, c)
        self.assertEqual(self.run_guard("gh api repos/o/r/pulls -f title=hello")[0], 0)


class Protect(RepoCase):
    def test_ac5e_prints_payload_and_checklist_applies_nothing(self):
        api = FakeGh()
        rc, out = self.run_pr(["protect"], api)
        self.assertEqual((rc, api.calls), (0, []))
        payload = json.loads(out[out.index("{"):out.rindex("}") + 1])
        self.assertEqual(payload["required_status_checks"]["contexts"], ["gate"])
        self.assertIn("required_pull_request_reviews", payload)
        self.assertFalse(payload["enforce_admins"] or payload["allow_force_pushes"])
        self.assertIn("PUT repos/%s/branches/main/protection" % SLUG, out)
        self.assertIn("Changes to main must come through a pull request", out)
        self.assertIn("`gate`", out)

    def test_apply_sends_exactly_one_put(self):
        api = FakeGh()
        rc, _ = self.run_pr(["protect", "--apply"], api)
        self.assertEqual(rc, 0)
        self.assertEqual([(m, p) for m, p, _ in api.calls], [("PUT", "repos/%s/branches/main/protection" % SLUG)])
        self.assertEqual(api.calls[0][2], pr.protection_payload())


class NoMergeNoApprove(RepoCase):
    def test_no_command_ever_merges_or_approves(self):
        api = FakeGh()
        self.run_pr(["open"], api)
        self.run_pr(["check"], api)
        self.run_pr(["protect"], api)
        for _m, path, _b in api.calls:
            self.assertNotRegex(path, r"/merge|/reviews|/approve")


class StewardGh(FakeGh):
    """FakeGh that also answers pulls/N (state, mergeable_state) and the gate check-run."""

    def __init__(self, gate="failure", state="open", merged=False, mergeable="clean", comments=None):
        pull = {"number": 7, "html_url": "https://github.com/%s/pull/7" % SLUG, "head": {"sha": "f" * 40}}
        super().__init__(pulls=[pull], comments=comments)
        self.gate, self.detail = gate, {"head": {"sha": "f" * 40}, "state": state, "merged": merged, "mergeable_state": mergeable}

    gate_output = None

    def __call__(self, method, path, body=None):
        if method == "GET" and path.endswith("/pulls/7"):
            self.calls.append((method, path, body))
            return dict(self.detail)
        if method == "GET" and "/check-runs" in path:
            self.calls.append((method, path, body))
            return {"check_runs": [{"name": "gate", "conclusion": self.gate, "output": self.gate_output}] if self.gate else []}
        return super().__call__(method, path, body)


def review_comment(findings, verdict, sha="f" * 40):
    return {"body": R.format_comment(findings, verdict, sha), "id": 50, "created_at": "2026-12-06T01:00:00", "author_association": "OWNER"}


class Steward(RepoCase):
    def check(self, api, *extra):
        rc, out = self.run_pr(["check", "--number", "7"] + list(extra), api)
        self.assertEqual(rc, 0)
        return out

    def test_ac6_gate_failed_recommends_fix_and_attempts_count(self):
        out = self.check(StewardGh(gate="failure"))
        self.assertIn("action=fix (gate-failed)", out)
        self.assertIn("0/3", out)
        rc, out = self.run_pr(["steward-state", "7", "--record", "gate-failed"], StewardGh())
        self.assertIn("1/3", out)
        self.assertEqual(S.attempts(self.root, 7), 1)
        self.assertIn("action=fix", self.check(StewardGh(gate="failure")))

    def test_ac6_conflict_and_blocker_are_fixed_nits_are_not(self):
        self.assertIn("action=fix (conflict)", self.check(StewardGh(gate="success", mergeable="dirty")))
        blocker = review_comment([("blocker", "null deref")], "fix-first")
        self.assertIn("action=fix (blocker)", self.check(StewardGh(gate="success", comments=[blocker])))
        nits = review_comment([("should-fix", "rename"), ("nit", "typo")], "ship")
        self.assertIn("action=ignore", self.check(StewardGh(gate="success", comments=[nits])))

    def test_ac7_cap_parks_on_the_next_failure_and_cap_is_configurable(self):
        for _ in range(3):
            S.record_attempt(self.root, 7, "gate-failed", "a" * 7, "feature/demo")
        out = self.check(StewardGh(gate="failure"))
        self.assertIn("action=park (gate-failed)", out)
        self.assertIn("3/3", out)
        self.write("factory.json", json.dumps({"gate": {"base_branch": "main"}, "pr": {"steward_max_attempts": 5}}))
        self.assertIn("action=fix", self.check(StewardGh(gate="failure")))
        self.assertEqual(S.cap_of(self.root, 2), 2)

    def test_ac7_park_posts_one_note_with_footer_once_per_head(self):
        api = StewardGh()
        rc, out = self.run_pr(["park", "7", "--reason", "gate still red after 3 fixes"], api)
        self.assertEqual(rc, 0)
        posts = api.of("POST", "/comments")
        self.assertEqual(len(posts), 1)
        body = posts[0][2]["body"]
        self.assertTrue(body.startswith("Parked at fffffff: gate still red after 3 fixes; needs you"))
        self.assertTrue(body.rstrip().endswith("_Generated by [Claude Code](https://claude.ai/code)_"))
        self.run_pr(["park", "7", "--reason", "gate still red after 3 fixes"], api)
        self.run_pr(["park", "7", "--reason", "another wording"], api)
        self.assertEqual(len(api.of("POST", "/comments")), 1)
        self.assertEqual(api.of("PUT", ""), [])

    def test_park_dedupe_is_per_head_sha_and_survives_a_lost_state_file(self):
        api = StewardGh()
        self.run_pr(["park", "7", "--reason", "red"], api)
        os.remove(S.state_path(self.root))  # dedupe falls back to the posted note for THIS sha
        self.run_pr(["park", "7", "--reason", "red again"], api)
        self.assertEqual(len(api.of("POST", "/comments")), 1)
        api.detail["head"] = {"sha": "e" * 40}  # a new head after a fix push: a new note is allowed
        self.run_pr(["park", "7", "--reason", "red"], api)
        posts = api.of("POST", "/comments")
        self.assertEqual(len(posts), 2)
        self.assertTrue(posts[1][2]["body"].startswith("Parked at eeeeeee:"))

    def test_park_without_repo_slug_fails_cleanly(self):
        self.g("remote", "remove", "origin")
        api = StewardGh()
        rc, out = self.run_pr(["park", "7", "--reason", "red"], api)
        self.assertEqual((rc, api.calls), (1, []))
        self.assertIn("no GitHub origin", out)

    def test_reset_clears_attempts_so_try_again_works(self):
        for _ in range(3):
            S.record_attempt(self.root, 7, "gate-failed", "a" * 7, "feature/demo")
        self.assertIn("action=park", self.check(StewardGh(gate="failure")))
        rc, out = self.run_pr(["steward-state", "7", "--reset"], StewardGh())
        self.assertIn("0/3", out)
        self.assertIn("action=fix (gate-failed)", self.check(StewardGh(gate="failure")))
        self.assertEqual(S.active_branches(self.root), {"feature/demo"})

    def test_cap_flag_is_gone_factory_json_is_the_only_source(self):
        rc, _ = self.run_pr(["steward-state", "7", "--cap", "1"], StewardGh())
        self.assertEqual(rc, 2)

    def test_review_only_gate_failure_means_run_review_not_an_attempt(self):
        def gate_out(rows):
            return {"summary": "| check | status | codes | seconds |\n|---|---|---|---|\n" + rows}
        api = StewardGh(gate="failure")
        api.gate_output = gate_out("| review | fail | review-stale | 0.1 |\n| tests | pass | - | 3.0 |")
        out = self.check(api)
        self.assertIn("action=review", out)
        self.assertIn("pr.py review", out)
        self.assertEqual(S.attempts(self.root, 7), 0)
        api.gate_output = gate_out("| review | fail | review-missing | 0.1 |\n| tests | fail | tests-failed | 3.0 |")
        self.assertIn("action=fix (gate-failed)", self.check(api))
        api.gate_output = None  # indeterminable: treated as a plain gate failure
        self.assertIn("action=fix (gate-failed)", self.check(api))
        api.gate_output = gate_out("| review | fail | review-stale | 0.1 |")
        api.detail["mergeable_state"] = "dirty"
        self.assertIn("action=fix (conflict)", self.check(api))

    def test_ac8_scope_comment_means_reply_not_code(self):
        out = self.check(StewardGh(gate="failure"), "--comment", "Nice. Can you also add support for CSV export?")
        self.assertIn("action=reply-scope", out)
        self.assertEqual(S.attempts(self.root, 7), 0)
        self.assertIn("action=fix", self.check(StewardGh(gate="failure"), "--comment", "this test fails on line 4"))

    def test_scope_regex_is_narrow_and_ambiguous_comments_do_not_block_fixes(self):
        for text in ("The scope of this test is too wide", "Does this have support for Windows paths? It fails there", "scope"):
            self.assertIn("action=fix", self.check(StewardGh(gate="failure"), "--comment", text), text)
        self.assertIn("action=ignore", self.check(StewardGh(gate="success"), "--comment", "The scope of this looks fine"))
        for text in ("This is out of scope for the PRD", "Could you also add a CSV exporter?", "please change the scope to include X"):
            self.assertIn("action=reply-scope", self.check(StewardGh(gate="failure"), "--comment", text), text)
        # weak phrase: reply only when nothing needs fixing
        self.assertIn("action=fix", self.check(StewardGh(gate="failure"), "--comment", "add support for utf-8 in parse(): it crashes"))
        self.assertIn("action=reply-scope", self.check(StewardGh(gate="success"), "--comment", "add support for CSV"))

    def test_ac9_no_approve_or_merge_anywhere(self):
        api = StewardGh()
        for argv in (["check", "--number", "7"], ["steward-state", "7", "--record", "blocker"], ["park", "7", "--reason", "x"],
                     ["steward-state", "7", "--stop"]):
            self.run_pr(argv, api)
        self.assertTrue(api.calls)
        for m, path, _b in api.calls:
            self.assertNotRegex(path, r"/merge|/reviews|/approve")
            self.assertIn(m, ("GET", "POST"))
        api2 = StewardGh(gate="success", comments=[review_comment([], "ship")])
        for argv in (["open"], ["comment", "7", "--body", "done"]):
            self.run_pr(argv, api2)
        for m, path, b in api.calls + api2.calls:
            self.assertNotRegex(path, r"/merge|/reviews|/approve")
            self.assertNotIn("APPROVE", json.dumps(b or ""))

    def test_ac10_merged_or_closed_stops_and_loop_is_inactive(self):
        self.assertIn("action=stop (merged)", self.check(StewardGh(state="closed", merged=True)))
        self.assertIn("action=stop (closed)", self.check(StewardGh(state="closed")))
        S.record_attempt(self.root, 7, "blocker", "", "feature/demo")
        self.assertEqual(S.active_branches(self.root), {"feature/demo"})
        self.run_pr(["steward-state", "7", "--stop"], StewardGh())
        self.assertEqual(S.active_branches(self.root), set())

    def test_force_push_blocked_only_while_loop_active_on_this_branch(self):
        self.assertEqual(_stewardguard.check_push(["--force"], self.root, self.root), "")
        S.record_attempt(self.root, 7, "gate-failed", "", "feature/demo")
        for bad in (["--force"], ["-f"], ["--force-with-lease"], ["origin", "+feature/demo"], ["--force-with-lease=x", "origin"], ["-fu", "origin"],
                    ["--force-w", "origin"], ["--for", "origin"], ["--force-if", "origin"], ["--forc"], ["--delete", "origin", "x"], ["--prune", "origin"],
                    ["--mirror"], ["origin", ":other"], ["origin", "--", "+x"]):
            self.assertTrue(_stewardguard.check_push(bad, self.root, self.root), bad)
        for ok in (["origin", "HEAD"], ["-u", "origin", "feature/demo"], ["-o", "-f", "origin", "HEAD"], ["--push-option=-f", "origin"],
                   ["--push-option", "--force", "origin"], ["-uo", "-f", "origin"], ["--follow-tags", "origin"], ["--set-upstream", "origin", "HEAD"],
                   ["--dry-run", "origin"], ["--no-verify"], ["--tags"]):
            self.assertEqual(_stewardguard.check_push(ok, self.root, self.root), "", ok)
        self.g("checkout", "-q", "main")
        self.assertEqual(_stewardguard.check_push(["--force"], self.root, self.root), "")

    def test_force_push_to_an_active_branch_from_another_checkout_state(self):
        S.record_attempt(self.root, 7, "gate-failed", "", "feature/demo")
        self.g("checkout", "-q", "main")
        for bad in (["--force", "origin", "main:feature/demo"], ["-f", "origin", "HEAD:refs/heads/feature/demo"], ["origin", "+main:feature/demo"]):
            self.assertTrue(_stewardguard.check_push(bad, self.root, self.root), bad)
        self.assertEqual(_stewardguard.check_push(["--force", "origin", "main:other"], self.root, self.root), "")
        self.g("checkout", "-q", "--detach")
        self.assertTrue(_stewardguard.check_push(["--force", "origin", "HEAD:x"], self.root, self.root))  # detached: target unknowable
        self.assertEqual(_stewardguard.check_push(["origin", "HEAD:x"], self.root, self.root), "")

    def test_guard_fails_open(self):
        S.record_attempt(self.root, 7, "gate-failed", "", "feature/demo")
        with mock.patch("_stewardguard.subprocess.run", side_effect=FileNotFoundError("git")):
            self.assertEqual(_stewardguard.check_push(["--force"], self.root, self.root), "")
        self.assertEqual(_stewardguard.check_push(["--force"], os.path.join(self.root, "nope"), self.root), "")  # git fails: no change
        self.write("metrics/pr-steward.json", "{not json")
        self.assertEqual(_stewardguard.check_push(["--force"], self.root, self.root), "")

    def test_stale_active_entries_expire_and_check_stops_finished_prs(self):
        S.record_attempt(self.root, 7, "blocker", "", "feature/demo")
        st = S.load(self.root)
        st["7"]["updated"] = st["7"]["attempts"][0]["ts"] = "2020-01-01T00:00:00Z"
        S.save(self.root, st)
        self.assertEqual(S.active_branches(self.root), set())
        self.assertEqual(_stewardguard.check_push(["--force"], self.root, self.root), "")
        S.record_attempt(self.root, 7, "blocker", "", "feature/demo")
        self.assertEqual(S.active_branches(self.root), {"feature/demo"})
        self.check(StewardGh(state="closed", merged=True))
        self.assertEqual(S.active_branches(self.root), set())


class StewardHook(RepoCase):
    """The guard through guard_bash_policy.py itself (stdin event, CLAUDE_PROJECT_DIR = the temp repo)."""

    def hook(self, cmd, cwd=None):
        env = {k: v for k, v in os.environ.items() if k != pr_gh.REVIEWER_ENV}
        env["CLAUDE_PROJECT_DIR"] = self.root
        r = subprocess.run([sys.executable, GUARD], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd or self.root}),
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stderr

    def test_blocks_forced_pushes_with_a_helpful_message_only_while_active(self):
        self.assertEqual(self.hook("git push -f origin feature/demo")[0], 0)
        S.record_attempt(self.root, 7, "gate-failed", "", "feature/demo")
        for cmd in ("git push -f", "git push --force-with-lease origin HEAD", "git push --force-w origin HEAD", "git -C %s push -f" % self.root,
                    "git push origin +feature/demo", "git push --delete origin feature/demo", "cd /tmp && git push -f"):
            rc, err = self.hook(cmd)
            self.assertEqual(rc, 2, cmd)
            self.assertIn("steward loop is active", err)
            self.assertIn("normal `git push`", err)

    def test_dash_c_and_cwd_decide_which_branch_is_checked(self):
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, True)
        subprocess.run(["git", "init", "-q", "-b", "elsewhere", other], check=True)
        S.record_attempt(self.root, 7, "gate-failed", "", "feature/demo")
        self.assertEqual(self.hook("git push -f", cwd=other)[0], 0)  # cwd on an inactive branch
        self.assertEqual(self.hook("git -C %s push -f" % self.root, cwd=other)[0], 2)  # -C points at the active checkout
        self.assertEqual(self.hook("git -C %s push -f" % other, cwd=self.root)[0], 0)
        rel = os.path.relpath(self.root, other)
        self.assertEqual(self.hook("git -C %s push -f" % rel, cwd=other)[0], 2)  # relative -C resolves against cwd

    def test_false_positives_pass(self):
        S.record_attempt(self.root, 7, "gate-failed", "", "feature/demo")
        for cmd in ("git push", "git push origin HEAD", "git push -u origin feature/demo", "git push -o -f origin HEAD",
                    "git push --push-option=-f origin HEAD", "git push -o ci.skip origin HEAD", "git log --force", "git commit -m 'git push -f'"):
            self.assertEqual(self.hook(cmd)[0], 0, cmd)


if __name__ == "__main__":
    unittest.main()

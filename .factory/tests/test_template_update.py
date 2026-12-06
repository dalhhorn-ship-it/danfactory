"""Template changelog, version and update command (UPD-1, docs/specs/template-update.md), acceptance criteria 1 to 9.
Offline: a local git repo stands in for the template (two commits), projects are small temp repos made from the first one."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
import gate  # noqa: E402
import update  # noqa: E402

IDENT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.invalid", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t.invalid",
         "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
CHECK_SH = 'echo check >> "$UPD_MARK"\n'


def g(cwd, *a):
    p = subprocess.run(["git", "-c", "commit.gpgsign=false"] + list(a), cwd=cwd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


def put(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)


def slurp(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as fh:
        return fh.read()


def tree_bytes(root):
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


LOG1 = "# Changelog\n\n## [1.0.0] - 2026-11-30\n\n### Added\n- **Old thing (OLD-1).** Was there before.\n"
LOG2 = "# Changelog\n\n## [1.1.0] - 2026-12-06\n\n### Added\n- **New thing (NEW-9).** Brand new capability.\n\n" + LOG1.split("\n", 2)[2]
BODY = "line1\nline2\nline3\nline4\nline5\nline6\nline7\n"


def factory(version, **extra):
    return json.dumps(dict({"template": {"name": "danfactory", "source_repo": "x", "version": version}, "packs": {"autonomy": False},
                            "agents": {"roster": []}}, **extra), indent=2) + "\n"


class Env(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = {k: os.environ.get(k) for k in IDENT}
        os.environ.update(IDENT)
        cls.tmp = tempfile.mkdtemp(prefix="upd-test-")
        cls.up = os.path.join(cls.tmp, "upstream")
        os.makedirs(cls.up)
        g(cls.up, "init", "-q")
        g(cls.up, "config", "uploadpack.allowAnySHA1InWant", "true")
        files1 = {"factory.json": factory("1.0.0"), "CHANGELOG.md": LOG1, "README.md": "template readme v1\n",
                  "scripts/a.txt": "a v1\n", "scripts/b.txt": BODY, "scripts/gone.txt": "gone\n", "scripts/check.sh": CHECK_SH,
                  "docs/GOAL.md": "template goal v1\n", "docs/BACKLOG.md": "template backlog v1\n",
                  "docs/specs/_TEMPLATE.md": "spec template v1\n", "docs/specs/theirs.md": "template spec\n",
                  "packs/autonomy.json": json.dumps({"files": ["autonomy/x.py"], "tests": []}),
                  "autonomy/x.py": "x = 1\n", ".factory/tests/test_t.py": "t = 1\n"}
        for k, v in files1.items():
            put(cls.up, k, v)
        put(cls.up, "scripts/run.sh", "echo run\n")
        os.chmod(os.path.join(cls.up, "scripts/run.sh"), 0o755)
        g(cls.up, "add", "-A")
        g(cls.up, "commit", "-q", "-m", "c1")
        cls.c1 = g(cls.up, "rev-parse", "HEAD")
        put(cls.up, "factory.json", factory("1.1.0", newkey={"on": True}))
        put(cls.up, "CHANGELOG.md", LOG2)
        put(cls.up, "README.md", "template readme v2\n")
        put(cls.up, "scripts/a.txt", "a v2\n")
        put(cls.up, "scripts/b.txt", BODY.replace("line4", "line4 UPSTREAM"))
        put(cls.up, "scripts/c.txt", "c new\n")
        put(cls.up, "scripts/migrations/1.1.0.py",
            "import os, sys\nif os.environ.get('UPD_FAIL_MIG'):\n    sys.exit(3)\nif not os.path.exists('mig.txt'):\n    open('mig.txt', 'w').write('migrated\\n')\n")
        put(cls.up, "docs/GOAL.md", "template goal v2\n")
        put(cls.up, "docs/BACKLOG.md", "template backlog v2\n")
        put(cls.up, "docs/specs/_TEMPLATE.md", "spec template v2\n")
        put(cls.up, "autonomy/x.py", "x = 2\n")
        put(cls.up, "autonomy/new.py", "n = 1\n")
        put(cls.up, "packs/autonomy.json", json.dumps({"files": ["autonomy/x.py", "autonomy/new.py"], "tests": []}))
        os.remove(os.path.join(cls.up, "scripts/gone.txt"))
        g(cls.up, "add", "-A")
        g(cls.up, "commit", "-q", "-m", "c2")
        cls.c2 = g(cls.up, "rev-parse", "HEAD")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        for k, v in cls.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def setUp(self):
        self.proj = os.path.join(self.tmp, "proj-%d" % time.monotonic_ns())
        os.makedirs(self.proj)
        g(self.proj, "init", "-q")
        self.mark = os.path.join(self.tmp, "mark-%d" % time.monotonic_ns())
        os.environ["UPD_MARK"] = self.mark
        f = json.loads(factory("1.0.0", commands={"test": 'echo test >> "$UPD_MARK"'}))
        f["template"].update(source_repo=self.up, ref=self.c1)
        f["packs"] = {"autonomy": True}
        put(self.proj, "factory.json", json.dumps(f, indent=2) + "\n")
        for rel, txt in {"scripts/a.txt": "a v1\n", "scripts/b.txt": BODY.replace("line4", "line4 LOCAL"), "scripts/gone.txt": "gone\n",
                         "scripts/check.sh": CHECK_SH, "scripts/run.sh": "echo run\n", "docs/GOAL.md": "my goal\n", "docs/BACKLOG.md": "my backlog\n",
                         "docs/specs/mine.md": "my spec\n", "docs/TEMPLATE-GUIDE.md": "template readme v1\n", "README.md": "my readme\n",
                         "autonomy/x.py": "x = 1\n", "packs/autonomy.json": json.dumps({"files": ["autonomy/x.py"], "tests": []}, indent=1) + "\n",
                         "docs/specs/_TEMPLATE.md": "spec template v1\n"}.items():
            put(self.proj, rel, txt)
        # hashes as bootstrap recorded them: only the unedited template files
        update.tplfiles.write(self.proj, {p: update.tplfiles.blob_hash(os.path.join(self.proj, p)) for p in
                                          ("scripts/a.txt", "scripts/gone.txt", "scripts/check.sh", "scripts/run.sh", "autonomy/x.py", "docs/TEMPLATE-GUIDE.md",
                                           "docs/specs/_TEMPLATE.md")})
        g(self.proj, "add", "-A")
        g(self.proj, "commit", "-q", "-m", "project")
        self.base = g(self.proj, "rev-parse", "HEAD")

    def run_cmd(self, *args):
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = update.main(list(args), root=self.proj, out=out.append)
        return rc, "\n".join(out), err.getvalue()

    def factory(self):
        with open(os.path.join(self.proj, "factory.json")) as fh:
            return json.load(fh)

    def save_factory(self, f):
        put(self.proj, "factory.json", json.dumps(f, indent=2) + "\n")


class Ac1ChangelogCheck(unittest.TestCase):
    def repo(self, mode=None):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        f = {"template": {"source_repo": "owner/repo"}, "commands": {}}
        if mode:
            f["gate"] = {"changelog": mode}
        put(root, "factory.json", json.dumps(f))
        put(root, "CHANGELOG.md", "# Changelog\n")
        with open(os.path.join(ROOT, ".claude", "hooks", "_common.py")) as fh:
            put(root, ".claude/hooks/_common.py", fh.read())
        g(root, "init", "-q")
        g(root, "remote", "add", "origin", "https://github.com/owner/repo")
        g(root, "add", "-A")
        g(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
        return root, g(root, "rev-parse", "HEAD")

    def check(self, root, base):
        g(root, "add", "-A")
        g(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "change")
        return {c["id"]: c for c in gate.run_gate(root, base, {"changelog"})["checks"]}["changelog"]

    def test_ac1_product_change_without_entry_fails_and_names_it(self):
        root, base = self.repo("required")
        put(root, "scripts/new_tool.py", "print(1)\n")
        c = self.check(root, base)
        self.assertEqual((c["status"], c["codes"]), ("fail", ["changelog-missing"]))
        self.assertIn("CHANGELOG.md", c["detail"])
        self.assertIn("scripts/new_tool.py", c["detail"])

    def test_ac1_advisory_by_default_warns(self):
        root, base = self.repo()
        put(root, "scripts/new_tool.py", "print(1)\n")
        self.assertEqual(self.check(root, base)["status"], "warn")

    def test_ac1_with_an_entry_or_docs_only_it_passes(self):
        root, base = self.repo("required")
        put(root, "scripts/new_tool.py", "print(1)\n")
        put(root, "CHANGELOG.md", "# Changelog\n- new tool\n")
        self.assertEqual(self.check(root, base)["status"], "pass")
        root, base = self.repo("required")
        put(root, "docs/notes.md", "notes\n")
        put(root, ".factory/tests/test_x.py", "x = 1\n")
        self.assertEqual(self.check(root, base)["status"], "pass")

    def test_ac1_skipped_in_a_project(self):
        root, base = self.repo("required")
        g(root, "remote", "set-url", "origin", "https://github.com/someone/else")
        put(root, "scripts/new_tool.py", "print(1)\n")
        self.assertEqual(self.check(root, base)["status"], "skip")

    def test_ac1_the_templates_own_version_has_a_changelog_entry(self):
        with open(os.path.join(ROOT, "factory.json")) as fh:
            ver = json.load(fh)["template"]["version"]
        self.assertRegex(ver, r"^\d+\.\d+\.\d+$")
        log = [p for p in ("CHANGELOG.md", "docs/TEMPLATE-CHANGELOG.md") if os.path.isfile(os.path.join(ROOT, p))]  # a project keeps the second
        with open(os.path.join(ROOT, "docs/TEMPLATE-CHANGELOG.md" if "docs/TEMPLATE-CHANGELOG.md" in log else "CHANGELOG.md")) as fh:
            self.assertEqual(update.parse_changelog(fh.read())[0][0], ver)


class Status(Env):
    def test_ac2_status_prints_current_latest_and_only_newer_entries(self):
        rc, out, _ = self.run_cmd("status")
        self.assertEqual(rc, 0)
        self.assertIn("v1.0.0", out)
        self.assertIn("v1.1.0", out)
        self.assertIn("New thing (NEW-9)", out)
        self.assertNotIn("Old thing", out)
        self.assertIn("1 new capability", out)

    def test_status_up_to_date_is_one_line(self):
        rc, out, _ = self.run_cmd("status", "--ref", self.c2, "--to", self.c2)
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("up to date", out)

    def test_ac8_offline_status_says_so_and_changes_nothing(self):
        f = self.factory()
        f["template"]["source_repo"] = os.path.join(self.tmp, "nowhere")
        self.save_factory(f)
        before = tree_bytes(self.proj)
        rc, out, _ = self.run_cmd("status")
        self.assertEqual(rc, 0)
        self.assertIn("offline", out)
        self.assertEqual(tree_bytes(self.proj), before)

    def test_ac8_session_hint_is_silent_offline_and_never_breaks(self):
        f = self.factory()
        f["template"]["source_repo"] = os.path.join(self.tmp, "nowhere")
        self.save_factory(f)
        self.assertEqual(update.session_hint(self.proj), "")
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        p = subprocess.run([sys.executable, os.path.join(ROOT, ".claude", "hooks", "session_start.py")], input="{}", env=env,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("template update available", p.stdout)

    def test_session_hint_shows_once_a_day_from_the_cache(self):
        line = update.session_hint(self.proj)
        self.assertEqual(line, "template update available: v1.0.0 -> v1.1.0, run the update skill")
        self.assertEqual(update.session_hint(self.proj), "")  # shown today
        with open(os.path.join(self.proj, update.CACHE)) as fh:
            cache = json.load(fh)
        self.assertEqual(cache["latest"], "1.1.0")
        cache["shown"] = "2000-01-01"
        put(self.proj, update.CACHE, json.dumps(cache))
        f = self.factory()
        f["template"]["source_repo"] = os.path.join(self.tmp, "nowhere")  # checked today already: no network needed
        self.save_factory(f)
        self.assertIn("v1.0.0 -> v1.1.0", update.session_hint(self.proj))

    def test_session_hint_silent_when_current(self):
        f = self.factory()
        f["template"]["version"] = "1.1.0"
        self.save_factory(f)
        self.assertEqual(update.session_hint(self.proj), "")

    def test_template_repo_itself_does_nothing(self):
        g(self.proj, "remote", "add", "origin", "https://github.com/owner/repo")
        f = self.factory()
        f["template"]["source_repo"] = "owner/repo"
        self.save_factory(f)
        g(self.proj, "commit", "-q", "-am", "x")
        for cmd in ("status", "plan", "apply"):
            rc, out, _ = self.run_cmd(cmd)
            self.assertEqual(rc, 0)
            self.assertIn("template repo itself", out)
        self.assertEqual(update.session_hint(self.proj), "")


class Plan(Env):
    def rows(self, out):
        return {l.split()[1]: l.split()[0] for l in out.splitlines() if re.match(r"^(update|conflict|add|propose-delete|untouched) ", l)}

    def test_ac3_plan_lists_each_kind_and_changes_nothing(self):
        before = tree_bytes(self.proj)
        rc, out, _ = self.run_cmd("plan")
        self.assertEqual(rc, 0)
        r = self.rows(out)
        self.assertEqual(r["scripts/a.txt"], "update")
        self.assertEqual(r["scripts/b.txt"], "conflict")
        self.assertEqual(r["scripts/c.txt"], "add")
        self.assertEqual(r["scripts/gone.txt"], "propose-delete")
        self.assertEqual(r["docs/GOAL.md"], "untouched")
        self.assertNotIn("docs/specs/theirs.md", r)  # project-owned, upstream did not change it
        self.assertEqual(r["docs/TEMPLATE-GUIDE.md"], "update")  # the template README lives here in a bootstrapped project
        self.assertNotIn("README.md", r)
        self.assertIn("merge proposal", out)
        self.assertIn("next step", out)
        self.assertEqual(tree_bytes(self.proj), before)
        self.assertEqual(g(self.proj, "status", "--porcelain"), "")

    def test_plan_diff_flag_prints_the_diff(self):
        _, out, _ = self.run_cmd("plan", "--diff")
        self.assertIn("-line4 LOCAL", out)
        self.assertIn("+line4 UPSTREAM", out)

    def test_plan_with_ref_flag_when_the_recorded_ref_is_empty(self):
        f = self.factory()
        f["template"]["ref"] = ""
        self.save_factory(f)
        g(self.proj, "commit", "-q", "-am", "noref")
        rc, out, _ = self.run_cmd("plan", "--ref", self.c1)
        self.assertEqual(self.rows(out)["scripts/b.txt"], "conflict")

    def test_empty_ref_is_resolved_and_used_as_the_base(self):
        f = self.factory()
        f["template"]["ref"] = ""
        self.save_factory(f)
        update.tplfiles.write(self.proj, {p: update.tplfiles.blob_hash(os.path.join(self.proj, p)) for p in
                                          ("scripts/a.txt", "scripts/gone.txt", "scripts/check.sh", "autonomy/x.py")})
        g(self.proj, "commit", "-q", "-am", "noref")
        rc, out, _ = self.run_cmd("plan")
        self.assertIn("template.ref was empty; resolved to %s" % self.c1, out)
        self.assertEqual(self.rows(out)["scripts/b.txt"], "conflict")
        self.assertIn("merge proposal", out)
        self.assertNotIn("no base version", out)
        self.assertIn("apply --ref %s --to %s" % (self.c1, self.c2), out)

    def test_empty_ref_with_no_matching_commit_is_not_taken_as_the_base(self):
        f = self.factory()
        f["template"]["ref"] = ""
        self.save_factory(f)
        update.tplfiles.write(self.proj, {"scripts/a.txt": "0" * 40})  # matches no upstream commit
        g(self.proj, "commit", "-q", "-am", "noref")
        rc, out, err = self.run_cmd("plan", "--to", self.c1)  # target = what a fallback would guess
        self.assertNotIn("resolved to", out)
        self.assertNotIn("up to date", out + err)
        self.assertIn("could not find your starting template commit", out + err)
        update.tplfiles.write(self.proj, {})
        g(self.proj, "commit", "-q", "-am", "nolist")
        rc, out, err = self.run_cmd("plan", "--to", self.c1)
        self.assertNotIn("up to date", out + err)
        self.assertIn("both empty", out + err)

    def test_hint_keeps_ref_and_source_options(self):
        _, out, _ = self.run_cmd("plan")
        self.assertIn("update.py apply --to %s" % self.c2, out)  # ref came from factory.json
        self.assertNotIn("--ref", out.splitlines()[-1])
        _, out, _ = self.run_cmd("plan", "--source", self.up, "--ref", self.c1, "--to", self.c2)
        self.assertIn("apply --source %s --ref %s --to %s" % (self.up, self.c1, self.c2), out)

    def test_no_factory_json_refuses_for_every_command(self):
        os.remove(os.path.join(self.proj, "factory.json"))
        for cmd in ("status", "plan", "apply"):
            rc, out, err = self.run_cmd(cmd)
            self.assertNotEqual(rc, 0)
            self.assertIn("not a danfactory project (no factory.json)", err)
            self.assertIn("adopt-existing", err)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "factory.json")))

    def test_untouched_list_skips_files_absent_locally(self):
        _, out, _ = self.run_cmd("plan")
        r = self.rows(out)
        self.assertEqual(r["docs/GOAL.md"], "untouched")  # exists here
        os.remove(os.path.join(self.proj, "docs/BACKLOG.md"))
        _, out, _ = self.run_cmd("plan")
        self.assertNotIn("docs/BACKLOG.md", self.rows(out))

    def test_unknown_version_reads_the_same_in_status_and_plan(self):
        f = self.factory()
        f["template"]["version"] = ""
        self.save_factory(f)
        _, st, _ = self.run_cmd("status")
        _, pl, _ = self.run_cmd("plan")
        self.assertIn("you have unknown", st)
        self.assertIn("plan: unknown ->", pl)
        for o in (st, pl):
            self.assertNotIn("vunknown", o)
            self.assertNotIn("v?", o)

    def test_pack_files_of_an_uninstalled_pack_are_not_added(self):
        f = self.factory()
        f["packs"] = {"autonomy": False}
        self.save_factory(f)
        os.remove(os.path.join(self.proj, "autonomy/x.py"))
        _, out, _ = self.run_cmd("plan")
        self.assertNotIn("autonomy/", out)


class Apply(Env):
    def apply(self):
        rc, out, err = self.run_cmd("apply")
        self.assertIn(rc, (0, 1), err)
        return rc, out

    def test_ac4_apply_branch_updates_markers_hashes_and_runs_checks(self):
        rc, out = self.apply()
        self.assertEqual(rc, 1, out)  # one conflict: the exit code says someone has to look
        self.assertEqual(g(self.proj, "rev-parse", "--abbrev-ref", "HEAD"), "template-update-1.1.0")
        self.assertEqual(slurp(self.proj, "scripts/a.txt"), "a v2\n")
        self.assertEqual(slurp(self.proj, "scripts/c.txt"), "c new\n")
        b = slurp(self.proj, "scripts/b.txt")
        self.assertIn("<<<<<<< local", b)
        self.assertIn("line4 LOCAL", b)
        self.assertIn("line4 UPSTREAM", b)
        self.assertIn("CONFLICT scripts/b.txt", out)
        self.assertTrue(os.path.exists(os.path.join(self.proj, "scripts/gone.txt")))  # only proposed
        listed = update.tplfiles.read(self.proj)
        self.assertEqual(listed["scripts/a.txt"], update.tplfiles.blob_hash(os.path.join(self.proj, "scripts/a.txt")))
        self.assertIn("scripts/c.txt", listed)
        self.assertNotIn("scripts/b.txt", listed)  # now the project's file
        f = self.factory()
        self.assertEqual((f["template"]["ref"], f["template"]["version"]), (self.c2, "1.1.0"))
        self.assertEqual(f["newkey"], {"on": True})  # a new upstream key comes with its default
        self.assertEqual(f["commands"]["test"], 'echo test >> "$UPD_MARK"')
        with open(self.mark) as fh:
            self.assertEqual(fh.read().split(), ["test", "check"])  # tests, then check.sh
        self.assertEqual(g(self.proj, "status", "--porcelain"), "")  # committed
        self.assertIn("template update to v1.1.0", g(self.proj, "log", "-1", "--format=%B"))
        self.assertEqual(g(self.proj, "rev-parse", self.base), self.base)

    def test_ac5_project_owned_files_are_byte_identical(self):
        put(self.proj, "docs/specs/mine.md", "my spec edited\n")
        g(self.proj, "commit", "-qam", "edit")
        keep = ("docs/GOAL.md", "docs/BACKLOG.md", "docs/specs/mine.md", "README.md")
        before = {k: slurp(self.proj, k) for k in keep}
        self.apply()
        for k in keep:
            self.assertEqual(slurp(self.proj, k), before[k], k)
        self.assertEqual(slurp(self.proj, "docs/specs/_TEMPLATE.md"), "spec template v2\n")  # the spec template itself still updates
        self.assertEqual(slurp(self.proj, "docs/TEMPLATE-GUIDE.md"), "template readme v2\n")

    def test_ac6_installed_pack_files_follow_the_same_rules(self):
        self.apply()
        self.assertEqual(slurp(self.proj, "autonomy/x.py"), "x = 2\n")
        self.assertEqual(slurp(self.proj, "autonomy/new.py"), "n = 1\n")

    def test_ac6_pack_not_installed_stays_out(self):
        f = self.factory()
        f["packs"] = {"autonomy": False}
        self.save_factory(f)
        shutil.rmtree(os.path.join(self.proj, "autonomy"))
        g(self.proj, "add", "-A")
        g(self.proj, "commit", "-qm", "no pack")
        self.apply()
        self.assertFalse(os.path.exists(os.path.join(self.proj, "autonomy")))

    def test_ac7_migration_runs_once_and_second_apply_does_nothing(self):
        self.apply()
        self.assertEqual(slurp(self.proj, "mig.txt"), "migrated\n")
        self.assertEqual(self.factory()["template"]["migrated"], ["1.1.0"])
        head = g(self.proj, "rev-parse", "HEAD")
        rc, out, _ = self.run_cmd("apply")
        self.assertEqual(rc, 0)
        self.assertIn("up to date", out)
        self.assertEqual(g(self.proj, "rev-parse", "HEAD"), head)
        self.assertEqual(g(self.proj, "branch", "--list", "template-update-*").split(), ["*", "template-update-1.1.0"])
        self.assertEqual(slurp(self.proj, "mig.txt"), "migrated\n")

    def test_ac7_a_recorded_migration_is_not_run_again(self):
        f = self.factory()
        f["template"]["migrated"] = ["1.1.0"]
        self.save_factory(f)
        g(self.proj, "commit", "-qam", "migrated already")
        self.apply()
        self.assertFalse(os.path.exists(os.path.join(self.proj, "mig.txt")))

    def test_ac9_dirty_tree_is_refused(self):
        put(self.proj, "scripts/a.txt", "dirty\n")
        rc, out, err = self.run_cmd("apply")
        self.assertEqual(rc, 1)
        self.assertIn("uncommitted changes", err)
        self.assertEqual(g(self.proj, "branch", "--list", "template-update-*"), "")
        self.assertEqual(slurp(self.proj, "scripts/a.txt"), "dirty\n")

    def test_prune_deletes_unedited_removed_files_only_when_asked(self):
        self.run_cmd("apply", "--prune")
        self.assertFalse(os.path.exists(os.path.join(self.proj, "scripts/gone.txt")))
        self.assertNotIn("scripts/gone.txt", update.tplfiles.read(self.proj))

    def test_failed_tests_are_reported_and_exit_nonzero(self):
        f = self.factory()
        f["commands"]["test"] = "false"
        self.save_factory(f)
        g(self.proj, "commit", "-qam", "failing tests")
        rc, out = self.apply()
        self.assertEqual(rc, 1)
        self.assertIn("tests: FAILED", out)
        self.assertEqual(g(self.proj, "rev-parse", "--abbrev-ref", "HEAD"), "template-update-1.1.0")  # on its own branch, never pushed


class Review(Env):
    def commit_all(self, msg="x"):
        g(self.proj, "add", "-A")
        g(self.proj, "commit", "-q", "-m", msg)

    def test_commit_hook_rejection_is_never_bypassed(self):
        put(self.proj, "hooks/pre-commit", "#!/bin/sh\necho HOOK-SAYS-NO >&2\nexit 1\n")
        os.chmod(os.path.join(self.proj, "hooks/pre-commit"), 0o755)
        self.commit_all("hook")
        g(self.proj, "config", "core.hooksPath", "hooks")
        head = g(self.proj, "rev-parse", "HEAD")
        rc, out, err = self.run_cmd("apply")
        self.assertEqual(rc, 1)
        self.assertIn("HOOK-SAYS-NO", out)
        self.assertIn("commit failed: fix and commit yourself", out)
        self.assertEqual(g(self.proj, "rev-parse", "HEAD"), head)  # nothing committed
        self.assertEqual(g(self.proj, "rev-parse", "--abbrev-ref", "HEAD"), "template-update-1.1.0")
        self.assertIn("scripts/a.txt", g(self.proj, "diff", "--cached", "--name-only"))  # staged for the user

    def test_session_hint_makes_only_the_cheap_calls_and_caches_failure(self):
        calls = []
        real = update.git

        def spy(args, cwd, **kw):
            calls.append(args)
            return real(args, cwd, **kw)

        update.git = spy
        try:
            update.session_hint(self.proj)
            names = [c[0] for c in calls]
            self.assertLessEqual(len(calls), 6)
            self.assertTrue(set(names) <= {"ls-remote", "init", "remote", "fetch", "cat-file"}, names)
            self.assertIn("--filter=blob:none", next(c for c in calls if c[0] == "fetch"))
            self.assertNotIn("ls-tree", names)
            f = self.factory()
            f["template"]["source_repo"] = os.path.join(self.tmp, "nowhere")
            self.save_factory(f)
            os.remove(os.path.join(self.proj, update.CACHE))
            calls.clear()
            self.assertEqual(update.session_hint(self.proj), "")
            self.assertEqual([c[0] for c in calls], ["ls-remote"])  # one failed try, then
            calls.clear()
            self.assertEqual(update.session_hint(self.proj), "")
            self.assertEqual(calls, [])  # no retry until tomorrow
        finally:
            update.git = real

    def test_unsafe_upstream_paths_are_rejected(self):
        for bad in ("/etc/passwd", "../x", "a/../x", "a//b", "./a", ".git/config", "a/.GIT/x", "a/.Git", "", "a\\b"):
            self.assertFalse(update.safe_upstream_path(bad), bad)
        for ok in ("a", "scripts/a.txt", ".github/ci.yml", ".githooks/x", "a/.gitignore"):
            self.assertTrue(update.safe_upstream_path(ok), ok)

    def test_a_symlinked_directory_cannot_redirect_a_write_and_apply_recovers(self):
        outside = os.path.join(self.tmp, "outside-%d" % time.monotonic_ns())
        os.makedirs(outside)
        shutil.rmtree(os.path.join(self.proj, "autonomy"))
        os.symlink(outside, os.path.join(self.proj, "autonomy"))
        self.commit_all("symlink")
        orig = g(self.proj, "rev-parse", "--abbrev-ref", "HEAD")
        head = g(self.proj, "rev-parse", "HEAD")
        rc, out, err = self.run_cmd("apply")
        self.assertEqual(rc, 1)
        self.assertIn("symlink", err)
        self.assertEqual(os.listdir(outside), [])
        self.assertIn("nothing was committed", out)  # recovery: back on the original branch, new branch gone
        self.assertEqual(g(self.proj, "rev-parse", "--abbrev-ref", "HEAD"), orig)
        self.assertEqual(g(self.proj, "rev-parse", "HEAD"), head)
        self.assertEqual(g(self.proj, "branch", "--list", "template-update-*"), "")
        self.assertEqual(g(self.proj, "status", "--porcelain"), "")
        self.assertEqual(slurp(self.proj, "scripts/a.txt"), "a v1\n")

    def test_failed_migration_keeps_the_old_version_and_is_selected_again(self):
        os.environ["UPD_FAIL_MIG"] = "1"
        try:
            rc, out, _ = self.run_cmd("apply")
        finally:
            del os.environ["UPD_FAIL_MIG"]
        self.assertEqual(rc, 1)
        self.assertIn("MIGRATION FAILED 1.1.0", out)
        f = self.factory()
        self.assertEqual((f["template"]["version"], f["template"]["ref"]), ("1.0.0", self.c1))
        self.assertNotIn("migrated", f["template"])
        g(self.proj, "checkout", "-q", "-")
        g(self.proj, "branch", "-D", "template-update-1.1.0")
        rc, out, _ = self.run_cmd("plan")
        self.assertIn("migrations that apply will run: 1.1.0", out)
        self.run_cmd("apply")
        self.assertEqual(slurp(self.proj, "mig.txt"), "migrated\n")
        self.assertEqual(self.factory()["template"]["version"], "1.1.0")

    def test_a_source_starting_with_a_dash_is_refused(self):
        f = self.factory()
        f["template"]["source_repo"] = "--upload-pack=touch-evil"
        self.save_factory(f)
        rc, out, err = self.run_cmd("status")
        self.assertEqual(rc, 1)
        self.assertIn("starts with '-'", err)

    def test_plan_prints_the_full_target_sha_and_the_apply_line(self):
        _, out, _ = self.run_cmd("plan")
        self.assertIn(self.c2, out)
        self.assertIn("apply --to " + self.c2, out)
        self.assertIn("migrations that apply will run: 1.1.0", out)
        rc, out, err = self.run_cmd("apply", "--to", self.c2)
        self.assertEqual(self.factory()["template"]["ref"], self.c2)

    def test_executable_bit_is_applied_even_when_content_is_identical(self):
        self.assertFalse(os.access(os.path.join(self.proj, "scripts/run.sh"), os.X_OK))
        self.run_cmd("apply")
        self.assertTrue(os.access(os.path.join(self.proj, "scripts/run.sh"), os.X_OK))


class Wiring(unittest.TestCase):
    def test_session_start_hook_and_skill_are_wired(self):
        with open(os.path.join(ROOT, ".claude", "hooks", "session_start.py")) as fh:
            self.assertIn("session_hint", fh.read())
        with open(os.path.join(ROOT, ".claude", "skills", "update", "SKILL.md")) as fh:
            skill = fh.read()
        for word in ("update.py status", "update.py plan", "update.py apply", "pr.py open"):
            self.assertIn(word, skill)

    def test_cache_is_git_ignored(self):
        with open(os.path.join(ROOT, ".gitignore")) as fh:
            self.assertIn("metrics/template-update.json", fh.read())


if __name__ == "__main__":
    unittest.main()

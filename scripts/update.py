#!/usr/bin/env python3
"""Bring a project up to the latest danfactory template (UPD-1, docs/specs/template-update.md). Stdlib only; needs git.

  python3 scripts/update.py status [opts]   current vs latest version, and the changelog entries since yours
  python3 scripts/update.py plan   [opts]   dry run: per file update / conflict / add / propose-delete / untouched; changes nothing
  python3 scripts/update.py apply  [opts]   on a new branch template-update-<version>: apply, migrate, test, commit. Never pushes.
opts: --source <path|owner/repo|url> (default factory.json template.source_repo), --ref <sha> (the template commit you
are on, when template.ref is empty), --to <sha> (target, default the upstream HEAD), --diff (plan: print full diffs).

Rules: a file is "template-owned" while it equals the template version you came from (hash in .factory/template-files.txt, or
the blob at template.ref). Unedited -> updated. Edited locally -> conflict: a 3-way merge (git merge-file; base = your old
template version) is written with markers and listed. Project-owned files (GOAL, BACKLOG, specs, decisions, missions, design,
issues, metrics, OPERATING-MODEL, .factory state, ...) are never touched. Files an upstream removed are only proposed for
deletion (`apply --prune` deletes the unedited ones). Installed packs are included; packs you did not install are not.
Offline: status says so and exits 0. In the template repo itself this does nothing.
"""
import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "obs"))
from _common import template_mode  # noqa: E402
import template_ref  # noqa: E402
import tplfiles  # noqa: E402

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
VER_RE = re.compile(r"^\d+\.\d+\.\d+$")
HEAD_RE = re.compile(r"^## \[?(\d+\.\d+\.\d+)\]?(?:\s*[-(]\s*([\d-]+))?", re.M)
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0")
# upstream path -> where a bootstrapped project keeps it (bootstrap.sh moves them so the project's own README/CHANGELOG stay its own)
MAPPED = {"README.md": "docs/TEMPLATE-GUIDE.md", "CHANGELOG.md": "docs/TEMPLATE-CHANGELOG.md"}
TEMPLATE_ONLY = {".factory/tests/test_new_project_smoke.py"}  # bootstrap deletes it
OWNED_EXACT = {"factory.json", "docs/GOAL.md", "docs/BACKLOG.md", "docs/TECH-DEBT.md", "docs/OPERATING-MODEL.md", "docs/INDEX.md",
               "docs/knowledge-graph.json", "docs/architecture.json", "docs/operating-model/LEARNINGS.md", "README.md", "CHANGELOG.md",
               "LICENSE"}
OWNED_PREFIX = ("docs/specs/", "docs/decisions/", "docs/missions/", "docs/design/", "docs/issues/", "issues/", "metrics/", "tests/")
CACHE = os.path.join("metrics", "template-update.json")
ACTIONS = ("update", "conflict", "add", "propose-delete", "untouched")


class UpdateError(Exception):
    pass


class Offline(UpdateError):
    pass


# ---------------------------------------------------------------- helpers

def git(args, cwd, timeout=120, data=None):
    try:
        return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, timeout=timeout, env=ENV, check=False, input=data)
    except (OSError, subprocess.SubprocessError) as ex:
        return subprocess.CompletedProcess(args, 255, b"", str(ex).encode())


def txt(p):
    return p.stdout.decode("utf-8", "replace").strip()


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_factory(root, f):
    with open(os.path.join(root, "factory.json"), "w", encoding="utf-8") as fh:
        json.dump(f, fh, indent=2)
        fh.write("\n")


def vname(v):
    return "v" + v if v else "unknown"


def vkey(v):
    return tuple(int(x) for x in v.split(".")) if VER_RE.match(v or "") else (0, 0, 0)


def is_owned(local):
    """Project-owned path: never read as template, never written."""
    if local in OWNED_EXACT or local.startswith(OWNED_PREFIX):
        return not any("_TEMPLATE" in part or part == "0000-template.md" for part in local.split("/"))
    return local.startswith(".factory/") and not local.startswith(".factory/tests/")


def safe_upstream_path(p):
    """True for a plain relative path: no absolute path, empty/./.. component or .git component (any case, any depth)."""
    if not p or p.startswith("/") or "\\" in p or "\0" in p:
        return False
    return all(c not in ("", ".", "..") and c.lower() != ".git" for c in p.split("/"))


def check_dest(root, dest):
    """Refuse a write or delete that would leave the repo: dest or any existing parent that is a symlink, or a realpath outside root."""
    rroot = os.path.realpath(root)
    rel = os.path.relpath(dest, root)
    cur = root
    for part in rel.split(os.sep):
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            raise UpdateError("refusing to write through the symlink %s" % os.path.relpath(cur, root))
    real = os.path.realpath(dest)
    if real != rroot and not real.startswith(rroot + os.sep):
        raise UpdateError("refusing to write outside the project: %s" % rel)


def local_of(up):
    return MAPPED.get(up, up)


def parse_changelog(text):
    """[(version, date, [bullet lines])] newest first as written."""
    marks = list(HEAD_RE.finditer(text or ""))
    out = []
    for i, m in enumerate(marks):
        body = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        bullets = [l.strip()[2:] for l in body.splitlines() if l.startswith("- ")]
        out.append((m.group(1), m.group(2) or "", bullets))
    return out


def entries_since(text, current):
    return [e for e in parse_changelog(text) if vkey(e[0]) > vkey(current)]


# ---------------------------------------------------------------- upstream

class Upstream:
    """A throwaway repo holding the target commit (and the one the project is on, when reachable)."""

    def __init__(self, url, new, old="", timeout=300):
        self.url, self.new, self.old = url, new, old
        self.dir = tempfile.mkdtemp(prefix="tplupd-")
        git(["init", "--quiet"], self.dir)
        git(["remote", "add", "origin", url], self.dir)
        if git(["fetch", "--quiet", "--depth", "1", "origin", new], self.dir, timeout=timeout).returncode:
            self.close()
            raise Offline("could not fetch %s from %s" % (new[:10], url))
        self.old_ok = bool(old) and git(["fetch", "--quiet", "--depth", "1", "origin", old], self.dir, timeout=timeout).returncode == 0
        try:
            self.tree = self._tree(new)
            self.old_tree = self._tree(old) if self.old_ok else {}
        except UpdateError:
            self.close()
            raise

    def _tree(self, commit):
        out = {}
        p = git(["ls-tree", "-r", "-z", commit], self.dir)
        for rec in p.stdout.decode("utf-8", "replace").split("\0"):
            meta, _, path = rec.partition("\t")
            parts = meta.split()
            if len(parts) == 3 and parts[1] == "blob" and parts[0] in ("100644", "100755") and path:
                if not safe_upstream_path(path):
                    raise UpdateError("the template holds an unsafe path %r; not applying anything from it" % path)
                out[path] = (parts[2], parts[0] == "100755")
        return out

    def blob(self, sha):
        p = git(["cat-file", "blob", sha], self.dir)
        if p.returncode:
            raise UpdateError("cannot read blob %s from the template" % sha[:10])
        return p.stdout

    def text_of(self, path):
        return self.blob(self.tree[path][0]).decode("utf-8", "replace") if path in self.tree else ""

    def version(self):
        f = parse_json_text(self.text_of("factory.json"))
        return str((f.get("template") or {}).get("version") or "")

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def parse_json_text(t):
    try:
        v = json.loads(t)
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def latest_head(url):
    p = git(["ls-remote", "--", url, "HEAD"], ROOT, timeout=40)
    out = txt(p)
    if p.returncode or not out or not SHA_RE.match(out.split()[0]):
        raise Offline("could not reach %s" % url)
    return out.split()[0]


class Ctx:
    def __init__(self, root, opts):
        self.root = root
        self.factory = read_json(os.path.join(root, "factory.json"), {}) or {}
        t = self.factory.get("template") or {}
        self.source = opts.get("source") or t.get("source_repo") or ""
        self.version = str(t.get("version") or "")
        self.ref = opts.get("ref") or str(t.get("ref") or "")
        self.to = opts.get("to") or ""
        self.note = ""
        self.resolved = ""
        self.given_ref = opts.get("ref") or ""
        if not self.source:
            raise UpdateError("factory.json template.source_repo is empty; pass --source")
        try:
            self.url = template_ref.source_url(self.source)
        except ValueError as ex:
            raise UpdateError(str(ex))
        if self.url.startswith("-"):
            raise UpdateError("the template source %r starts with '-'; refusing" % self.source)
        if self.ref and not SHA_RE.match(self.ref):
            raise UpdateError("--ref / template.ref must be a full 40-hex commit SHA")

    def target(self):
        return self.to or latest_head(self.url)

    def find_ref(self):
        """The template commit the project is on: recorded, else found from template-files.txt (network), else ''."""
        if self.ref:
            return self.ref
        listed = tplfiles.read(self.root)
        if not listed:  # nothing to match against: resolve could only fall back to the main head ("up to date" would lie)
            self.note = "template.ref and .factory/template-files.txt are both empty"
            ref, note = "", ""
        else:
            ref, note = template_ref.resolve(self.root, self.source, wanted=listed, exact=False, head="")
        if SHA_RE.match(ref or "") and not note:  # a note means a fallback guess (main head), not a match: never use it as the base
            self.ref = ref
            self.resolved = "template.ref was empty; resolved to %s (the upstream commit whose files match your copy's template files)" % ref
        elif note:
            self.note = "could not find your starting template commit (%s)" % note
        if not self.ref:
            self.note = self.note or ("template.ref is empty: merge proposals use only the hashes in .factory/template-files.txt. "
                                      "Pass the commit you started from with --ref <sha> for a full plan.")
        return self.ref


# ---------------------------------------------------------------- plan

def pack_excluded(up, factory):
    """Files of packs the project did not install (the upstream manifests decide)."""
    out = set()
    for path in up.tree:
        if re.fullmatch(r"packs/[a-z][a-z0-9-]*\.json", path):
            name = path[6:-5]
            if not (factory.get("packs") or {}).get(name):
                man = parse_json_text(up.text_of(path))
                out |= {x for x in man.get("files", []) if isinstance(x, str)}
    return out


def same_json(a, b):
    try:
        return json.loads(a) == json.loads(b)
    except ValueError:
        return False


def merge3(base, ours, theirs):
    """(merged bytes, conflicts). base None -> a whole-file conflict. conflicts -1: could not merge (binary)."""
    if b"\0" in ours + theirs or base is None:
        if ours == theirs:
            return ours, 0
        if b"\0" in ours + theirs:
            return ours, -1
        return b"<<<<<<< local\n" + ours + (b"" if ours.endswith(b"\n") else b"\n") + b"=======\n" + theirs + \
            (b"" if theirs.endswith(b"\n") else b"\n") + b">>>>>>> upstream\n", 1
    d = tempfile.mkdtemp(prefix="tplmerge-")
    try:
        paths = []
        for n, data in (("ours", ours), ("base", base), ("theirs", theirs)):
            paths.append(os.path.join(d, n))
            with open(paths[-1], "wb") as fh:
                fh.write(data)
        p = git(["merge-file", "-p", "-L", "local", "-L", "template (yours before)", "-L", "upstream"] + paths, d)
        if p.returncode < 0 or p.returncode > 127:
            return ours, -1
        return p.stdout, p.returncode
    finally:
        shutil.rmtree(d, ignore_errors=True)


def make_plan(ctx, up):
    root, listed = ctx.root, tplfiles.read(ctx.root)
    skip = pack_excluded(up, ctx.factory)
    rows = []
    paths = {}
    for u in up.tree:
        if u not in skip and u not in TEMPLATE_ONLY:
            paths[local_of(u)] = u
    old_paths = {local_of(u): u for u in up.old_tree}
    for loc in list(listed) + list(old_paths):
        paths.setdefault(loc, None)
    for loc in sorted(paths):
        u = paths[loc]
        row = {"path": loc, "upstream": u, "action": "current", "note": ""}
        if is_owned(loc) or loc in TEMPLATE_ONLY:
            if u and loc not in TEMPLATE_ONLY and os.path.isfile(os.path.join(root, loc)) and up.old_tree.get(u, ("",))[0] != up.tree[u][0]:
                row.update(action="untouched", note="project-owned file, upstream changed it")
                rows.append(row)
            continue
        local_p = os.path.join(root, loc)
        have = os.path.isfile(local_p)
        lh = tplfiles.blob_hash(local_p) if have else None
        old_sha = listed.get(loc) or (up.old_tree.get(old_paths.get(loc, ""), ("",))[0] or None)
        old_bytes = None
        if old_sha and up.old_ok and old_paths.get(loc) and up.old_tree[old_paths[loc]][0] == old_sha:
            old_bytes = up.blob(old_sha)
        elif old_sha and old_sha == lh:
            old_bytes = open(local_p, "rb").read()
        new_sha = up.tree[u][0] if u else None
        row["new_sha"], row["exe"] = new_sha, bool(u and up.tree[u][1])
        local_bytes = open(local_p, "rb").read() if have else None
        unedited = have and (lh == old_sha or (old_bytes is not None and loc.endswith(".json") and same_json(local_bytes, old_bytes)))
        if u is None:  # removed upstream
            if have and unedited:
                row.update(action="propose-delete", note="removed upstream, unedited here")
            elif have:
                row.update(action="untouched", note="removed upstream but edited here: kept")
            else:
                continue
        elif not have:
            if old_sha and old_sha == new_sha:
                continue  # unchanged upstream, absent here
            if loc in listed:
                row.update(action="untouched", note="deleted in this project, upstream changed it: kept deleted")
            else:
                row.update(action="add", note="new upstream file")
        elif lh == new_sha:
            row["action"] = "current"
        elif old_sha and old_sha == new_sha and not unedited:
            continue  # upstream did not change it; the project's edit stays
        elif unedited:
            row.update(action="update", note="unedited here")
        else:
            merged, n = merge3(old_bytes, local_bytes, up.blob(new_sha))
            new_bytes = up.blob(new_sha)
            diff = "" if b"\0" in local_bytes + new_bytes else "".join(difflib.unified_diff(
                local_bytes.decode("utf-8", "replace").splitlines(True), new_bytes.decode("utf-8", "replace").splitlines(True),
                "yours/" + loc, "upstream/" + loc))
            plus = sum(1 for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
            minus = sum(1 for l in diff.splitlines() if l.startswith("-") and not l.startswith("---"))
            how = "no base version: whole-file markers" if old_bytes is None else (
                "binary: kept yours" if n < 0 else "merge proposal clean" if n == 0 else "merge proposal has %d conflict(s)" % n)
            row.update(action="conflict", note="edited here and upstream (+%d -%d); %s" % (plus, minus, how), diff=diff, merged=merged, n=n)
        rows.append(row)
    return rows


def print_plan(rows, out, diff=False):
    act = [r for r in rows if r["action"] != "current"]
    cur = len(rows) - len(act)
    if not act:
        out("no file changes (%d already current)" % cur)
        return
    w = max(len(r["path"]) for r in act)
    for a in ACTIONS:
        for r in (r for r in act if r["action"] == a):
            out("%-14s %-*s  %s" % (a, w, r["path"], r["note"]))
            if diff and r.get("diff"):
                out("".join("    " + l for l in r["diff"].splitlines(True)).rstrip("\n"))
    out("%s; %d already current" % (", ".join("%d %s" % (sum(r["action"] == a for r in act), a) for a in ACTIONS
                                              if any(r["action"] == a for r in act)), cur))
    if any(r["action"] == "conflict" for r in act):
        out("next step: `apply` writes merge markers for the conflicts and lists them; resolve them on the branch before the PR "
            "(plan --diff shows each diff).")


# ---------------------------------------------------------------- commands

def guard(root, out):
    if template_mode(root=root):
        out("this is the danfactory template repo itself; update.py is for projects made from it (nothing to do)")
        return False
    if not os.path.isfile(os.path.join(root, "factory.json")):
        raise UpdateError("not a danfactory project (no factory.json): use the adopt-existing path, "
                          "docs/operating-model/paths/adopt-existing.md")
    return True


def cmd_status(root, opts, out=print):
    if not guard(root, out):
        return 0
    ctx = Ctx(root, opts)
    try:
        new = ctx.target()
        up = Upstream(ctx.url, new)
    except Offline as ex:
        out("template update check: offline (%s); nothing changed" % ex)
        return 0
    try:
        latest = up.version()
        log = up.text_of("CHANGELOG.md")
    finally:
        up.close()
    entries = entries_since(log, ctx.version)
    if new == ctx.ref or (latest and ctx.version and vkey(latest) <= vkey(ctx.version) and not opts.get("ref")):
        out("template is up to date: %s%s" % (vname(ctx.version), " (%s)" % new[:10] if new == ctx.ref else ""))
        return 0
    out("template: you have %s, latest is %s (%s -> %s)" % (vname(ctx.version), vname(latest), (ctx.ref or "no ref")[:10], new[:10]))
    count = sum(len(e[2]) for e in entries)
    out("%d new capabilit%s since your version:" % (count, "y" if count == 1 else "ies"))
    for v, date, bullets in entries:
        out("  %s (%s)" % (v, date))
        for b in bullets:
            out("    - " + (b if len(b) <= 140 else b[:137] + "..."))
    out("next step: python3 scripts/update.py plan   (or the `update` skill)")
    return 0


def prepare(root, opts):
    ctx = Ctx(root, opts)
    new = ctx.target()
    ref = ctx.find_ref()
    return ctx, new, Upstream(ctx.url, new, ref)


def cmd_plan(root, opts, out=print):
    if not guard(root, out):
        return 0
    try:
        ctx, new, up = prepare(root, opts)
    except Offline as ex:
        out("plan: offline (%s); nothing changed" % ex)
        return 0
    try:
        out("plan: %s -> %s (%s -> %s); nothing is changed by `plan`" % (vname(ctx.version), vname(up.version()), (ctx.ref or "no ref")[:10], new))
        if ctx.resolved:
            out(ctx.resolved)
        if ctx.note:
            out("note: " + ctx.note)
        print_plan(make_plan(ctx, up), out, diff=bool(opts.get("diff")))
        mig = migrations(up, ctx.version, up.version(), list((ctx.factory.get("template") or {}).get("migrated") or []))
        if mig:
            out("migrations that apply will run: " + ", ".join(mig))
        cmd = "python3 scripts/update.py apply"
        if opts.get("source"):
            cmd += " --source " + shlex.quote(opts["source"])
        if ctx.given_ref or (ctx.ref and ctx.ref != str((ctx.factory.get("template") or {}).get("ref") or "")):
            cmd += " --ref " + ctx.ref
        out("apply exactly this plan with: %s --to %s" % (cmd, new))
    finally:
        up.close()
    return 0


def run_shell(cmd, root):
    t0 = time.monotonic()
    p = subprocess.run(cmd, cwd=root, shell=isinstance(cmd, str), capture_output=True, text=True, check=False)
    return p.returncode, round(time.monotonic() - t0), ((p.stdout or "") + (p.stderr or ""))[-600:]


def add_missing_keys(have, want, skip=()):
    """Add keys that upstream's factory.json has and the project lacks (never overwrite). Returns dotted names added."""
    added = []
    for k, v in want.items():
        if k in skip:
            continue
        if k not in have:
            have[k] = v
            added.append(k)
        elif isinstance(v, dict) and isinstance(have[k], dict):
            added += [k + "." + a for a in add_missing_keys(have[k], v)]
    return added


def migrations(up, cur, target, done):
    out = []
    for path in up.tree:
        m = re.fullmatch(r"scripts/migrations/(\d+\.\d+\.\d+)\.py", path)
        if m and vkey(cur) < vkey(m.group(1)) <= vkey(target) and m.group(1) not in done:
            out.append(m.group(1))
    return sorted(out, key=vkey)


def cmd_apply(root, opts, out=print):
    if not guard(root, out):
        return 0
    dirty = git(["status", "--porcelain"], root)
    if dirty.returncode:
        raise UpdateError("not a git repository (apply works on a branch)")
    if txt(dirty):
        raise UpdateError("the working tree has uncommitted changes; commit or stash them first, apply starts a clean branch")
    try:
        ctx, new, up = prepare(root, opts)
    except Offline as ex:
        out("apply: offline (%s); nothing changed" % ex)
        return 0
    try:
        if new == ctx.ref:
            out("template is up to date: %s (%s); nothing to apply" % (vname(ctx.version), new[:10]))
            return 0
        version = up.version()
        branch = "template-update-" + (version if VER_RE.match(version) else new[:10])
        if git(["rev-parse", "--verify", "--quiet", "refs/heads/" + branch], root).returncode == 0:
            raise UpdateError("branch %s already exists; delete it or finish that update first" % branch)
        rows = make_plan(ctx, up)
        orig = txt(git(["rev-parse", "--abbrev-ref", "HEAD"], root))
        start = txt(git(["rev-parse", "HEAD"], root))
        if orig == "HEAD":
            orig = start
        if git(["checkout", "-q", "-b", branch], root).returncode:
            raise UpdateError("could not create branch " + branch)
        out("apply: branch %s, %s -> %s" % (branch, vname(ctx.version), vname(version)))
        if ctx.resolved:
            out(ctx.resolved)
        if ctx.note:
            out("note: " + ctx.note)
        try:
            return finish_apply(ctx, up, rows, new, version, branch, bool(opts.get("prune")), out)
        except BaseException as ex:  # noqa: BLE001 - leave the project as it was when nothing was committed
            if txt(git(["rev-parse", "HEAD"], root)) == start:
                git(["reset", "-q", "--hard"], root)
                git(["clean", "-fdq"], root)
                git(["checkout", "-q", orig], root)
                git(["branch", "-D", branch], root)
                out("apply failed (%s); nothing was committed: the working tree is back on %s and branch %s is deleted. "
                    "Fix the cause and run apply again." % (ex, orig[:12], branch))
            else:
                out("apply failed after the commit (%s): you are on %s; review `git log -1` and fix by hand, or `git checkout %s` and "
                    "`git branch -D %s` to drop it." % (ex, branch, orig[:12], branch))
            raise
    finally:
        up.close()


def finish_apply(ctx, up, rows, new, version, branch, prune, out):
    root = ctx.root
    hashes = tplfiles.read(root)
    conflicts, merged_clean, deleted = [], [], []
    for r in rows:
        loc, a = r["path"], r["action"]
        dest = os.path.join(root, loc)
        if a in ("update", "add", "conflict", "propose-delete") and (a != "propose-delete" or prune):
            check_dest(root, dest)
        if a in ("update", "add"):
            os.makedirs(os.path.dirname(dest) or root, exist_ok=True)
            check_dest(root, dest)
            with open(dest, "wb") as fh:
                fh.write(up.blob(r["new_sha"]))
            if r["exe"]:
                os.chmod(dest, 0o755)
            hashes[loc] = r["new_sha"]
        elif a == "current" and r.get("new_sha"):
            hashes[loc] = r["new_sha"]
            if r.get("exe") and os.path.isfile(dest) and not os.access(dest, os.X_OK):
                check_dest(root, dest)
                os.chmod(dest, 0o755)
        elif a == "conflict":
            if r["n"] >= 0:
                with open(dest, "wb") as fh:
                    fh.write(r["merged"])
            hashes.pop(loc, None)  # now the project's file
            (merged_clean if r["n"] == 0 else conflicts).append(loc)
        elif a == "propose-delete" and prune:
            os.remove(dest)
            hashes.pop(loc, None)
            deleted.append(loc)
    tplfiles.write(root, hashes)
    f = read_json(os.path.join(root, "factory.json"), {}) or {}
    t = f.setdefault("template", {})
    cur = str(t.get("version") or "")
    added_keys = add_missing_keys(f, parse_json_text(up.text_of("factory.json")), skip=("template", "packs", "project", "phase", "paths", "agents", "adopted"))
    ran, failed = [], []
    done = list(t.get("migrated") or [])
    for v in migrations(up, cur, version, done):
        mp = os.path.join(root, "scripts", "migrations", v + ".py")
        write_factory(root, f)  # the migration sees the keys added so far, and may edit factory.json itself
        p = subprocess.run([sys.executable, mp], cwd=root, capture_output=True, text=True, check=False)
        f = read_json(os.path.join(root, "factory.json"), {}) or {}
        t = f.setdefault("template", {})
        if p.returncode:
            failed.append("%s: %s" % (v, (p.stderr or p.stdout).strip()[-200:]))
        else:
            ran.append(v)
            done.append(v)
    t = f.setdefault("template", {})
    if not failed:  # a failed migration keeps the old version and ref, so a later apply selects it again
        t["ref"] = new
        if version:
            t["version"] = version
    if done:
        t["migrated"] = done
    write_factory(root, f)
    if os.path.isfile(os.path.join(root, "scripts", "docs_index.py")):
        subprocess.run([sys.executable, os.path.join(root, "scripts", "docs_index.py")], cwd=root, capture_output=True, check=False)
    counts = {a: sum(r["action"] == a for r in rows) for a in ACTIONS}
    out("applied: %d updated, %d added, %d merge conflict(s), %d merged cleanly, %d untouched, %d to delete%s" % (
        counts["update"], counts["add"], len(conflicts), len(merged_clean), counts["untouched"], counts["propose-delete"],
        " (deleted %d)" % len(deleted) if deleted else " (run with --prune to delete the unedited ones)" if counts["propose-delete"] else ""))
    if added_keys:
        out("factory.json: added default keys " + ", ".join(added_keys))
    for v in ran:
        out("migration %s ran" % v)
    for m in failed:
        out("MIGRATION FAILED " + m)
    tests = (f.get("commands") or {}).get("test") or "python3 scripts/metrics.py test"
    checks = [("tests", tests)]
    if os.path.isfile(os.path.join(root, "scripts", "check.sh")):
        checks.append(("check.sh", "bash scripts/check.sh"))
    bad = list(failed)
    for name, cmd in checks:
        rc, secs, tail = run_shell(cmd, root)
        out("%s: %s (%ds)" % (name, "ok" if rc == 0 else "FAILED", secs))
        if rc:
            bad.append(name)
            out("  " + tail.strip().replace("\n", "\n  "))
    msg = "template update to v%s (from v%s)\n\nTemplate %s -> %s. %d updated, %d added, conflicts: %s.\n\nPRD-Exempt: template update by scripts/update.py, run on the project owner's go (.claude/skills/update)\n" % (
        version or new[:10], cur or "?", (ctx.ref or "?")[:10], new[:10], counts["update"], counts["add"], ", ".join(conflicts) or "none")
    git(["add", "-A"], root)
    ident = ["-c", "user.name=" + (txt(git(["config", "user.name"], root)) or "template-update"),
             "-c", "user.email=" + (txt(git(["config", "user.email"], root)) or "template-update@localhost.invalid")]
    c = git(ident + ["commit", "-q", "-m", msg], root)
    if c.returncode:  # a project hook (lint, tests) objected, e.g. to merge markers: never bypass it; the changes stay staged
        out("commit failed: a git hook or git itself refused it:\n" + (c.stderr.decode("utf-8", "replace") + c.stdout.decode("utf-8", "replace")).strip()[-800:])
        out("commit failed: fix and commit yourself (the update is staged on %s; never pushed)" % branch)
        for loc in conflicts:
            out("CONFLICT %s" % loc)
        return 1
    out("committed on %s (never pushed)" % branch)
    for loc in conflicts:
        out("CONFLICT %s (markers <<<<<<< local / ======= / >>>>>>> upstream)" % loc)
    for loc in merged_clean:
        out("merged   %s (edited here and upstream, merged without conflict: review it)" % loc)
    if conflicts or bad:
        out("next step: resolve the conflicts%s on %s, run the tests, then open the PR (python3 scripts/pr.py open). Restart the session afterwards (hooks may have changed)." % (
            " and fix " + ", ".join(bad) if bad else "", branch))
        return 1
    out("next step: review the diff, then open the PR (python3 scripts/pr.py open). Restart the session afterwards (hooks may have changed).")
    return 0


# ---------------------------------------------------------------- session hint

def session_hint(root, now=None, timeout=3):
    """The SessionStart hint line (scripts/update_hint.py), "" when there is nothing to say. Never raises."""
    try:
        import update_hint
        return update_hint.session_hint(root, now, timeout)
    except Exception:  # noqa: BLE001
        return ""


def main(argv=None, root=ROOT, out=print):
    a = list(sys.argv[1:] if argv is None else argv)
    opts, cmd, i = {}, "", 0
    while i < len(a):
        x = a[i]
        if x in ("--source", "--ref", "--to") and i + 1 < len(a):
            opts[x[2:]] = a[i + 1]
            i += 2
        elif x in ("--diff", "--prune"):
            opts[x[2:]] = True
            i += 1
        elif not cmd and not x.startswith("-"):
            cmd = x
            i += 1
        else:
            cmd = "?"
            break
    fn = {"status": cmd_status, "plan": cmd_plan, "apply": cmd_apply}.get(cmd)
    if not fn:
        print(__doc__.strip().split("\n\n")[0], file=sys.stderr)
        return 2
    try:
        return fn(root, opts, out)
    except UpdateError as ex:
        print("update: %s" % ex, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

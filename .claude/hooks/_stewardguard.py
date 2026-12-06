"""PR-1 steward guardrail (docs/policies/pr-steward.md, ADR 0013): while a steward loop is active (metrics/pr-steward.json, written
by `pr.py steward-state`), `git push` must be a normal push.
- Forcing (-f, --force*, +refspec) is blocked when the current branch or any pushed target is an active loop's branch, and on a
  detached HEAD (the target is unknowable).
- Destructive pushes (--delete, :ref delete refspec, --mirror, --prune) are blocked while any loop is active.
Long options may be abbreviated the way git allows (`--force-w`, `--for`); option values (`-o X`, `--push-option=X`, `--repo X`)
are not mistaken for flags. Entries not touched for EXPIRE_DAYS no longer count (a merged PR with no session left would
otherwise block forever). Fails open (no state, unreadable state, no git, any git error: no change). Stdlib only."""
import datetime
import json
import os
import subprocess

FORCE_LONG = ("force", "force-with-lease", "force-if-includes")
DESTRUCTIVE_LONG = ("mirror", "delete", "prune")
VALUE_LONG = ("push-option", "repo", "receive-pack", "exec")
EXPIRE_DAYS = 14


def _stamp(e):
    ts = e.get("updated") or ((e.get("attempts") or [{}])[-1].get("ts") if e.get("attempts") else "")
    try:
        return datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def active_branches(root, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    try:
        with open(os.path.join(root, "metrics", "pr-steward.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        out = set()
        for e in data.values():
            if not (isinstance(e, dict) and e.get("active") and e.get("branch")):
                continue
            t = _stamp(e)
            if t is None or now - t <= datetime.timedelta(days=EXPIRE_DAYS):
                out.add(e["branch"])
        return out
    except (OSError, ValueError, AttributeError, TypeError):
        return set()


def _is_prefix(name, full):
    return len(name) >= 1 and any(f.startswith(name) for f in full)


def parse_push(args):
    """(force, destructive, targets) from `git push` arguments (after the word push)."""
    force = destructive = False
    pos, i, dashdash = [], 0, False
    while i < len(args):
        a = args[i]
        i += 1
        if dashdash or not a.startswith("-") or a == "-":
            pos.append(a)
        elif a == "--":
            dashdash = True
        elif a.startswith("--"):
            name, has_val = a[2:].split("=", 1)[0], "=" in a
            if _is_prefix(name, FORCE_LONG):
                force = True
            if _is_prefix(name, DESTRUCTIVE_LONG):
                destructive = True
            if not has_val and len(name) >= 4 and any(v.startswith(name) for v in VALUE_LONG):
                i += 1
        else:
            for k, ch in enumerate(a[1:], 1):
                if ch == "f":
                    force = True
                elif ch == "d":
                    destructive = True
                elif ch == "o":
                    if k == len(a) - 1:
                        i += 1
                    break
    refspecs = pos[1:]
    targets = []
    for r in refspecs:
        if r.startswith("+"):
            force = True
            r = r[1:]
        src, _, dst = r.partition(":")
        if ":" in r and not src:
            destructive = True
        targets.append((dst if ":" in r else src) or "")
    return force, destructive, targets


def _short(ref):
    for p in ("refs/heads/", "heads/"):
        if ref.startswith(p):
            return ref[len(p):]
    return ref


def _current_branch(cwd):
    try:
        p = subprocess.run(["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, check=False, timeout=10)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return p.stdout.strip() if p.returncode == 0 else None


def check_push(args, cwd, root):
    """Reason string for a push the active steward loop forbids, else ''."""
    act = active_branches(root)
    if not act:
        return ""
    force, destructive, targets = parse_push(args)
    if destructive:
        return "A steward loop is active (%s): no --delete, `:ref`, --mirror or --prune pushes; use a normal `git push` (docs/policies/pr-steward.md)." % ", ".join(sorted(act))
    if not force:
        return ""
    branch = _current_branch(cwd or root)
    if branch is None:
        return ""
    tgt = {_short(t) for t in targets if t}
    tgt = {branch if t == "HEAD" else t for t in tgt}
    if branch == "HEAD" or branch in act or tgt & act:  # detached HEAD: target unknown, so refuse while a loop is active
        hit = sorted((tgt & act) or ({branch} if branch in act else act))
        return "A steward loop is active on `%s`: fixes are pushed with a normal `git push`, never forced (docs/policies/pr-steward.md)." % ", ".join(hit)
    return ""

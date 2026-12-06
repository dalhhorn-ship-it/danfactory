"""PR-1 steward guardrail (docs/policies/pr-steward.md, ADR 0013): while a steward loop is active for the current branch
(metrics/pr-steward.json, written by `pr.py steward-state`), `git push` must be a normal push: no --force, -f, --force-with-lease,
--mirror, --delete or +refspec. Fails open (no state, unreadable state, no git: no change). Stdlib only."""
import json
import os
import subprocess

FORCE_LONG = ("--force", "--force-with-lease", "--force-if-includes", "--mirror", "--delete")


def active_branches(root):
    try:
        with open(os.path.join(root, "metrics", "pr-steward.json"), encoding="utf-8") as fh:
            return {e.get("branch") for e in json.load(fh).values() if isinstance(e, dict) and e.get("active") and e.get("branch")}
    except (OSError, ValueError, AttributeError):
        return set()


def is_force(args):
    for a in args:
        if a == "--":
            continue
        if a.startswith("--"):
            if any(a == f or a.startswith(f + "=") for f in FORCE_LONG):
                return True
        elif a.startswith("-") and len(a) > 1:
            if set(a[1:]) & set("fd"):
                return True
        elif a.startswith("+"):
            return True
    return False


def check_push(args, cwd, root):
    """Reason string for a forced push while a steward loop is active on the current branch, else ''."""
    act = active_branches(root)
    if not act or not is_force(args):
        return ""
    p = subprocess.run(["git", "-C", cwd or root, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, check=False)
    branch = p.stdout.strip() if p.returncode == 0 else ""
    if branch in act:
        return "A steward loop is active on `%s`: fixes are pushed with a normal `git push`, never forced (docs/policies/pr-steward.md)." % branch
    return ""

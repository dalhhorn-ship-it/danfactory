#!/usr/bin/env python3
"""Fail when a GitHub workflow file cannot be parsed (docs/specs/homebrain-learnings.md, part G). Stdlib only.

An unparsable workflow makes every Actions run fail at once with no jobs, which is easy to miss. With PyYAML installed every
.github/workflows/*.yml (and .yaml) is parsed fully. Without it a stdlib check catches the common mistake: a plain (unquoted)
value containing `: ` or ending in `:`, e.g. `- name: Smoke (copy: check.sh)`. Prints `path:line: reason` per problem.

  python3 scripts/check_workflows.py [ROOT]     # exit 0 ok, 1 a file does not parse
"""
import glob
import os
import re
import sys

KEY_RE = re.compile(r"^\s*(?:-\s+)?[\w.-]+:\s+(.*)$")


def plain_value_problem(value):
    """A reason when an unquoted block value would not parse as one YAML scalar, else None."""
    v = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()  # drop a trailing comment
    if not v or v[0] in "#\"'{[|>&*!%@`":
        return None
    if ": " in v or v.endswith(":"):
        return "unquoted ': ' in a plain value; quote the whole value"
    return None


def stdlib_check(path):
    out = []
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    block = None  # indent of a `|` / `>` block scalar we are inside
    for n, ln in enumerate(lines, 1):
        indent = len(ln) - len(ln.lstrip(" "))
        if block is not None:
            if not ln.strip() or indent > block:
                continue
            block = None
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if "\t" in ln[:indent + 1]:
            out.append((n, "tab in indentation"))
            continue
        m = KEY_RE.match(ln)
        if not m:
            continue
        val = m.group(1)
        if re.match(r"^[|>][-+0-9]*\s*(#.*)?$", val):
            block = indent
            continue
        why = plain_value_problem(val)
        if why:
            out.append((n, why))
    return out


def yaml_check(path):
    try:
        import yaml
    except ImportError:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            yaml.safe_load(fh)
    except yaml.YAMLError as ex:
        mark = getattr(ex, "problem_mark", None)
        return [((mark.line + 1) if mark else 0, str(getattr(ex, "problem", None) or ex).splitlines()[0])]
    return []


def check(root):
    probs = []
    files = sorted(glob.glob(os.path.join(root, ".github", "workflows", "*.yml")) + glob.glob(os.path.join(root, ".github", "workflows", "*.yaml")))
    for f in files:
        rel = os.path.relpath(f, root)
        found = yaml_check(f)
        for n, why in (found if found is not None else []) + stdlib_check(f):
            if (rel, n) not in {(p[0], p[1]) for p in probs}:
                probs.append((rel, n, why))
    return probs


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    root = os.path.abspath(argv[0] if argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    probs = check(root)
    for rel, n, why in probs:
        print("%s:%d: %s" % (rel, n, why), file=sys.stderr)
    if probs:
        print("check_workflows: %d problem(s); GitHub cannot run an unparsable workflow" % len(probs), file=sys.stderr)
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())

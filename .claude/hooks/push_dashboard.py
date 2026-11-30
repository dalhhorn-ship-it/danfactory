#!/usr/bin/env python3
"""PostToolUse (Bash): after a successful `git push`, rebuild the dashboard and tell the agent to republish it, give the
link and state the tech debt of this push (PUSH-1, docs/specs/push-dashboard-and-debt-nudge.md). Nudge only: never blocks,
no network, any unexpected error exits 0 silently. Test hook: env PUSH_DASHBOARD_BUILD_CMD replaces the build command."""
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ROOT, load_factory, read_event  # noqa: E402

SEPS = {"&&", "||", ";", "|", "&", "(", ")"}
OPT_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
# Failure markers, matched per line (not as loose substrings: a branch named rejected-fix or a chained
# `git push && pytest` printing "error:" must not hide a successful push).
BAD_LINE = re.compile(r"^\s*!\s*\[(remote )?rejected\]|^\s*fatal: |^\s*error: failed to push|^\s*(remote: )?error: .*hook declined")
HEREDOC = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?")


def flatten(cmd):
    """Drop heredoc bodies, then turn line breaks into `;` so each physical line is its own segment.
    A break inside quotes stays inside the quoted token, so quoted text never becomes a command."""
    out, delim = [], None
    for line in cmd.split("\n"):
        if delim is not None:
            if line.strip() == delim:
                delim = None
            continue
        out.append(line)
        m = HEREDOC.search(line)
        if m:
            delim = m.group(1)
    return " ; ".join(out)


def is_push(cmd):
    """True when some command segment is `git [opts] push ...` (not pushx, not quoted text)."""
    lex = shlex.shlex(flatten(cmd), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    segs, cur = [], []
    for t in lex:
        if t in SEPS:
            segs.append(cur)
            cur = []
        else:
            cur.append(t)
    segs.append(cur)
    for seg in segs:
        i = 0
        while i < len(seg) and "=" in seg[i] and not seg[i].startswith("-"):
            i += 1  # leading VAR=value
        if i >= len(seg) or seg[i] != "git":
            continue
        i += 1
        while i < len(seg) and seg[i].startswith("-"):
            i += 2 if seg[i] in OPT_ARG else 1
        if i < len(seg) and seg[i] == "push":
            return True
    return False


def succeeded(resp):
    if not isinstance(resp, dict):
        return False
    if resp.get("interrupted"):
        return False
    for k in ("exit_code", "exitCode", "returncode"):
        if k in resp and resp[k] not in (0, "0", None):
            return False
    text = "%s\n%s" % (resp.get("stdout", "") or "", resp.get("stderr", "") or "")
    return not any(BAD_LINE.search(line) for line in text.splitlines())


def mission_active():
    try:
        import _mission
        return _mission.active(ROOT) is not None
    except Exception:  # noqa: BLE001
        return False


def build():
    cmd = os.environ.get("PUSH_DASHBOARD_BUILD_CMD")
    argv = shlex.split(cmd) if cmd else [sys.executable, os.path.join(ROOT, "scripts", "dashboard.py")]
    try:
        p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=1.5, check=False)
        return p.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def message(ok, url, mission):
    if not ok:
        head = "Dashboard rebuild failed after this push; skip publishing."
    elif not url:
        head = "Dashboard rebuilt, but integrations.dashboard_url is empty; report the file path dashboard/index.html only."
    else:
        head = ("Dashboard rebuilt. Republish dashboard/index.html to %s with the Artifact tool (file path only; if "
                "refused as unviewed, publish once more, the page is generated). No Artifact tool: report the file "
                "path instead. Give the user the link in one line." % url)
    if mission:
        tail = ('Mission: ask nothing. Log deliberate shortcuts of this push in docs/TECH-DEBT.md, and put '
                'a "Debt:" line (TD ids or "none") in the morning report.')
    else:
        tail = ('Then one line "Debt:" with the TECH-DEBT ids you added for deliberate shortcuts in this push, '
                'or "none".')
    return head + " " + tail


def main():
    ev = read_event()
    if ev.get("tool_name", "Bash") != "Bash":
        return
    cmd = (ev.get("tool_input") or {}).get("command", "")
    if not isinstance(cmd, str) or "push" not in cmd or not is_push(cmd):
        return
    if not succeeded(ev.get("tool_response")):
        return
    url = str((load_factory().get("integrations") or {}).get("dashboard_url") or "").strip()
    text = message(build(), url, mission_active())
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - fail open, silent
        pass
    sys.exit(0)

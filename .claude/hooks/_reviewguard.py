"""PR-1 separation of duties (docs/policies/pr-steward.md, ADR 0013): a builder or steward session must not write its own review verdict.
Blocks `git commit` whose message carries a `Review:` trailer line and `gh api` calls whose body carries a `factory-review:` marker,
unless the process is the independent reviewer (env FACTORY_REVIEWER=1, set by scripts/pr.py for its own subprocesses only).
Honest limit: the marker is visible, not unforgeable. Whoever controls the environment or the hooks can set it; the user's merge
click and branch protection stay the final control. Only literal text is seen (-m, -F file, --input file, heredocs in the command).
Stdlib only, Python 3.8+."""
import os
import re

REVIEW_LINE = re.compile(r"^[ \t]*review:[ \t]*\S", re.I | re.M)  # case-insensitive on purpose: gate.trailers() lowercases keys
REVIEWER_VAR = re.compile(r"FACTORY_REVIEWER")
MARKER = re.compile(r"factory-review:", re.I)
GIT_COMMIT = re.compile(r"\bgit\b[^\n;|&]*\bcommit\b")
GH_API = re.compile(r"\bgh\b[^\n;|&]*\bapi\b")
FILE_LIMIT = 256 * 1024
HOW = "(A read-only `gh api ... --jq` that merely contains the marker text trips this too: drop the text or use the Grep tool.) Run `python3 scripts/pr.py review` (an independent, fresh-context reviewer posts the verdict); the builder never writes its own."


def is_reviewer(env=None):
    return (os.environ if env is None else env).get("FACTORY_REVIEWER") == "1"


def _read(path, cwd):
    try:
        p = path if os.path.isabs(path) else os.path.join(cwd or os.getcwd(), path)
        with open(p, encoding="utf-8", errors="replace") as fh:
            return fh.read(FILE_LIMIT)
    except OSError:
        return ""


def commit_messages(args, cwd):
    """Literal message texts of a `git commit` argv: -m/--message values and -F/--file contents (not `-F -`: that is stdin)."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            break
        val = None
        if a == "--trailer":
            val, i, kind = (args[i + 1] if i + 1 < len(args) else ""), i + 1, "m"
        elif a.startswith("--trailer="):
            kind, val = "m", a.split("=", 1)[1]
        elif a in ("-m", "--message", "-F", "--file"):
            val, i = (args[i + 1] if i + 1 < len(args) else ""), i + 1
            kind = "m" if a in ("-m", "--message") else "F"
        elif a.startswith(("--message=", "--file=")):
            kind, val = ("m" if a.startswith("--message") else "F"), a.split("=", 1)[1]
        elif a.startswith("-") and not a.startswith("--"):
            for j, ch in enumerate(a[1:], 1):
                if ch in "mF":
                    kind, val = ch, a[j + 1:]
                    if ch == "F" and val.startswith("="):
                        val = val[1:]
                    if not val and i + 1 < len(args):
                        val, i = args[i + 1], i + 1
                    break
                if ch in "cCtu":
                    break
        if val is not None:
            out.append(val if kind == "m" else (_read(val, cwd) if val != "-" else ""))
        i += 1
    return out


def check_tokens(prog, args, cwd=None, env=None):
    """Reason string when this argv writes a review verdict outside the reviewer process, else ''."""
    if is_reviewer(env):
        return ""
    if prog == "git":
        rest = list(args)
        while rest and rest[0].startswith("-"):  # global flags before the subcommand (-C dir, -c k=v)
            rest = rest[2:] if rest[0] in ("-C", "-c", "--git-dir", "--work-tree") else rest[1:]
        if rest[:1] == ["commit"] and any(REVIEW_LINE.search(m) for m in commit_messages(rest[1:], cwd)):
            return "A `Review:` trailer is the reviewer's verdict; a builder or steward session must not write one. " + HOW
    if prog == "gh" and "api" in args:
        texts, i = [" ".join(args)], 0
        while i < len(args):  # --input FILE and -F/--field name=@FILE read a body from a file
            a = args[i]
            if a == "--input" and i + 1 < len(args):
                texts.append(_read(args[i + 1], cwd))
            if a.startswith("--input="):
                texts.append(_read(a.split("=", 1)[1], cwd))
            m = re.match(r"^(?:-[fF]|--(?:raw-)?field)$", a)
            if m and i + 1 < len(args) and "=@" in args[i + 1]:
                texts.append(_read(args[i + 1].split("=@", 1)[1], cwd))
            i += 1
        if any(MARKER.search(t) for t in texts):
            return "A `factory-review:` marker is the reviewer's verdict; only the independent reviewer process may post it. " + HOW
    return ""


HEREDOC_OPEN = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1")


def check_text(cmd, env=None):
    """Heredoc bodies the tokenizer drops (`git commit -F - <<EOF`, `$(cat <<EOF ...)` messages, `gh api --input - <<EOF`): scanned
    only when the heredoc is opened on a line that is itself a `git commit` or `gh api` command, so docs or scripts that merely
    mention the words are not blocked."""
    if is_reviewer(env):
        return ""
    if REVIEWER_VAR.search(cmd):
        return ("Setting or mentioning FACTORY_REVIEWER in a command is blocked: it is the independent reviewer's process marker, set only by "
                "scripts/pr.py for its own subprocess. " + HOW)
    for m in HEREDOC_OPEN.finditer(cmd):
        line = cmd[cmd.rfind("\n", 0, m.start()) + 1:m.start()]
        end = re.search(r"^[ \t]*%s[ \t]*$" % re.escape(m.group(2)), cmd[m.end():], re.M)
        body = cmd[m.end():m.end() + end.start()] if end else cmd[m.end():]
        if GIT_COMMIT.search(line) and REVIEW_LINE.search(body):
            return "A `Review:` trailer line in a `git commit` message is the reviewer's verdict; a builder or steward session must not write one. " + HOW
        if GH_API.search(line) and MARKER.search(body):
            return "A `factory-review:` marker in a `gh api` call is the reviewer's verdict; only the independent reviewer process may post it. " + HOW
    return ""

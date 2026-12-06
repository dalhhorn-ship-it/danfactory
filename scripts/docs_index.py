#!/usr/bin/env python3
"""Generate docs/INDEX.md (quick-reference table) and docs/knowledge-graph.json.

Agents read INDEX.md first, then jump to `file:line` with a targeted Read (offset/limit)
instead of reading whole documents.

  python3 scripts/docs_index.py           # regenerate
  python3 scripts/docs_index.py --check   # exit 1 if stale (CI)

The block between <!-- curated:start --> and <!-- curated:end --> in INDEX.md is
hand/agent maintained and preserved across regenerations.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
INDEX = os.path.join(ROOT, "docs", "INDEX.md")
GRAPH = os.path.join(ROOT, "docs", "knowledge-graph.json")
# Agents and skills are omitted: Claude Code already puts their descriptions in context.
SOURCES = ["CLAUDE.md", "docs/**/*.md"]
PRD_JUMPS = ("Scope", "Acceptance", "Decisions", "Open questions")  # PRD sections worth a line number
SECTIONS_TOKENS = 1500  # default for factory.json budgets.size.doc_tokens_sections (chars / 4)
CURATED_RE = re.compile(r"<!-- curated:start -->\n(.*?)<!-- curated:end -->", re.S)
DEFAULT_CURATED = """| Question | Go to |
|---|---|
| What are we building and why? | docs/GOAL.md |
| How do we work on this project? | docs/OPERATING-MODEL.md |
| Which path fits a new goal? | docs/operating-model/DECISION-TREE.md |
| How do I save tokens? | docs/policies/token-economy.md |
| What are the test/deploy budgets? | factory.json -> budgets |
"""
LINK_RE = re.compile(r"\]\(([^)#\s]+\.md)(#[^)]*)?\)|`((?:docs|\.claude)/[^`\s]+\.md)`"
                     r"|(?<![\w./\[-])((?:\.\.?/)?[\w-][\w.-]*(?:/[\w.-]+)*\.md)\b")  # bare paths count when the file exists
HEAD_RE = re.compile(r"^(#{1,3})\s+(.*?)\s*#*\s*$")


def sections_threshold():
    """Docs over this many tokens get their sections listed with start lines (factory.json budgets.size)."""
    try:
        with open(os.path.join(ROOT, "factory.json"), encoding="utf-8") as fh:
            v = ((json.load(fh).get("budgets") or {}).get("size") or {}).get("doc_tokens_sections")
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else SECTIONS_TOKENS
    except (OSError, ValueError, AttributeError):
        return SECTIONS_TOKENS


_IGNORED = None


def is_doc_target(path):
    """A link target counts only when the file exists and git does not ignore it: generated, ignored files
    (e.g. dashboard/SUMMARY.md) exist on one machine and not in a clean checkout, which made the index
    differ between a laptop and CI (lpdan main, 2026-11-14)."""
    global _IGNORED
    if not os.path.isfile(path):
        return False
    if _IGNORED is None:
        try:
            out = subprocess.run(["git", "-C", ROOT, "ls-files", "--others", "--ignored", "--exclude-standard", "-z"],
                                 capture_output=True, text=True, timeout=30).stdout
            _IGNORED = {os.path.normpath(os.path.join(ROOT, x)) for x in out.split("\0") if x}
        except (OSError, subprocess.SubprocessError):
            _IGNORED = set()
    return os.path.normpath(path) not in _IGNORED


def rel(p):
    return os.path.relpath(p, ROOT).replace(os.sep, "/")


def collect():
    files = set()
    for pat in SOURCES:
        files.update(glob.glob(os.path.join(ROOT, pat), recursive=True))
    files.discard(INDEX)
    try:  # skip git-ignored files (e.g. on-demand skills) so the index is machine-independent
        out = subprocess.run(["git", "check-ignore", "--stdin"], cwd=ROOT, capture_output=True, text=True,
                             input="\n".join(rel(f) for f in files), check=False).stdout
        ignored = {os.path.join(ROOT, l) for l in out.splitlines() if l}
        files -= {f for f in files if f in ignored}
    except OSError:
        pass
    return sorted(files, key=rel)


def parse(path):
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    title, summary, heads, links = rel(path), "", [], set()
    in_code = in_front = False
    for i, line in enumerate(lines, 1):
        if i == 1 and line.strip() == "---":
            in_front = True
            continue
        if in_front:
            if line.strip() == "---":
                in_front = False
            elif line.startswith("name:") and title == rel(path):
                title = line.split(":", 1)[1].strip()
            elif line.startswith("description:") and not summary:
                summary = line.split(":", 1)[1].strip().strip('"')
            continue
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = HEAD_RE.match(line)
        if m:
            level, text = len(m.group(1)), m.group(2)
            if level == 1 and not heads:
                title = text
            else:
                heads.append((i, level, text))
        elif line.startswith("> ") and not summary:
            summary = line[2:].strip()
        for lm in LINK_RE.finditer(line):
            target = lm.group(1) or lm.group(3) or lm.group(4)
            if target.startswith("http"):
                continue
            base = ROOT if lm.group(3) or target.startswith(("docs/", ".claude/")) else os.path.dirname(path)
            full = os.path.normpath(os.path.join(base, target))
            if lm.group(4) and not is_doc_target(full):  # bare path: try repo-root relative, then docs/
                full = next((c for c in (os.path.join(ROOT, target), os.path.join(ROOT, "docs", target))
                             if is_doc_target(c) or os.path.normpath(c) == INDEX), full)  # INDEX: as below
            if (is_doc_target(full) or full == INDEX) and full != path:  # INDEX may not exist yet on a first run
                links.add(rel(full))
    return {"file": rel(path), "title": title, "summary": summary, "lines": len(lines),
            "tokens": sum(len(x) + 1 for x in lines) // 4,
            "headings": heads, "links": sorted(links)}


def cell(s, width=None):
    if width and len(s) > width:
        s = s[: width - 1].rsplit(" ", 1)[0] + "…"
    return s.replace("|", "\\|")


def render(docs, curated):
    out = [
        "# Docs index (generated)",
        "",
        "> Read this first, then jump to the doc (or `file:line` for long docs) with a targeted Read. "
        "Regenerated by `scripts/docs_index.py`; edit only the curated block. Doc links: docs/knowledge-graph.json.",
        "",
        "## Quick answers (curated)",
        "",
        "<!-- curated:start -->",
        curated.rstrip("\n"),
        "<!-- curated:end -->",
        "",
        "## Documents",
        "",
        "| File | Lines | Summary |",
        "|---|---:|---|",
    ]
    limit = sections_threshold()
    for d in docs:
        text = d["summary"] or d["title"]
        if text.startswith("Status:") and d["title"]:  # spec/ADR status lines say little; the title says what it is
            text = d["title"]
        summary = cell(text, 48)  # DOCS-1: the index must stay under the doc budget as docs grow
        if d["tokens"] > limit:
            # PRDs all share the same headings: index only the ones agents jump to (keeps the index under the doc budget)
            keep = PRD_JUMPS if (d["title"] or "").startswith("PRD:") else ()
            secs = ", ".join("%s:%d" % (cell(t, 22), n) for n, lvl, t in d["headings"] if lvl == 2 and (not keep or t.startswith(keep)))
            summary += " — sections: " + secs
        out.append("| %s | %d | %s |" % (d["file"], d["lines"], summary))
    return "\n".join(out) + "\n"


def graph(docs):
    """Compact JSON (one node/edge per line) so it stays small and grep-able."""
    nodes = [json.dumps({"id": d["file"], "title": d["title"], "lines": d["lines"],
                         "summary": cell(d["summary"] or d["title"], 90)}) for d in docs]
    edges = [json.dumps({"from": d["file"], "to": t}) for d in docs for t in d["links"]]
    def block(items):
        return "[\n  " + ",\n  ".join(items) + "\n ]" if items else "[]"
    return ('{"generated_by": "scripts/docs_index.py", "code_graph": "codegraph (docs/CODEMAP.md)",\n "nodes": '
            + block(nodes) + ',\n "edges": ' + block(edges) + "\n}\n")


def related(g, doc):
    """Docs linked to or from `doc` in a knowledge graph: [(direction, id, summary)] sorted, or None if unknown."""
    nodes = {n["id"]: n for n in g.get("nodes", [])}
    if doc not in nodes:
        return None
    out = {(("to" if e["from"] == doc else "from"), e["to"] if e["from"] == doc else e["from"])
           for e in g.get("edges", []) if doc in (e["from"], e["to"]) and e["from"] != e["to"]}
    def about(i):
        n = nodes.get(i) or {}
        return n.get("summary") or n.get("title") or ("(generated index)" if i == rel(INDEX) else "")
    return sorted((way, other, about(other)) for way, other in out)


def cmd_related(doc):
    try:
        with open(GRAPH, encoding="utf-8") as fh:
            old = fh.read()
        g = json.loads(old)
    except (OSError, ValueError):
        print("no docs/knowledge-graph.json: run python3 scripts/docs_index.py")
        return 2
    doc = rel(os.path.abspath(doc)) if os.path.exists(doc) else doc.lstrip("./")
    rows = related(g, doc)
    if rows is None:
        print("%s is not a doc in docs/knowledge-graph.json (paths are repo-relative, e.g. docs/GOAL.md)" % doc)
        return 2
    if graph([parse(p) for p in collect()]) != old:
        print("warning: docs/knowledge-graph.json is stale; run python3 scripts/docs_index.py")
    if not rows:
        print("no related docs for %s" % doc)
    for way, other, summary in rows:
        print("%s %s  %s" % ("->" if way == "to" else "<-", other, summary))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--related", metavar="DOC", help="list docs linked to (<-) or from (->) DOC, with summaries")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    if a.related:
        return cmd_related(a.related)
    curated = DEFAULT_CURATED
    old_index = old_graph = ""
    if os.path.isfile(INDEX):
        old_index = open(INDEX, encoding="utf-8").read()
        m = CURATED_RE.search(old_index)
        if m:
            curated = m.group(1)
    if os.path.isfile(GRAPH):
        old_graph = open(GRAPH, encoding="utf-8").read()
    docs = [parse(p) for p in collect()]
    new_index, new_graph = render(docs, curated), graph(docs)
    if a.check:
        stale = new_index != old_index or new_graph != old_graph
        if stale:
            print("docs/INDEX.md or docs/knowledge-graph.json is stale: run python3 scripts/docs_index.py")
        return 1 if stale else 0
    for path, content, old in ((INDEX, new_index, old_index), (GRAPH, new_graph, old_graph)):
        if content != old:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
    if not a.quiet:
        print("indexed %d docs" % len(docs))
    return 0


if __name__ == "__main__":
    sys.exit(main())

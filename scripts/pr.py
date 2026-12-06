#!/usr/bin/env python3
"""PR steward CLI (PR-1, docs/policies/pr-steward.md, ADR 0013). Stdlib only. Never merges, never approves, never force-pushes.

  python3 scripts/pr.py open [--base B] [--reviewer-summary TEXT]   open the PR for this branch (idempotent), print the URL
  python3 scripts/pr.py review [--number N]                         independent reviewer pass (diff + PRD only), posts ONE comment
  python3 scripts/pr.py check                                       one-shot status + recommended steward action [--number N] [--comment T]
  python3 scripts/pr.py steward-state N [--record REASON] [--stop] [--reset]   fix-attempt count for the steward loop (local file)
  python3 scripts/pr.py park N --reason TEXT                        ONE "Parked at <sha7>: ...; needs you" comment per head sha
  python3 scripts/pr.py comment N --body TEXT                       the steward's one reply (footer added; never a review marker)
  python3 scripts/pr.py protect [--apply]                           print the branch-protection payload; --apply sends it

Every GitHub call goes through pr_gh.gh_api (REST via `gh api`); tests inject a fake. Without gh or a login, `open` prints the manual
step and exits 0: a missing PR never fails a ship."""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import pr_gh  # noqa: E402
import pr_review as R  # noqa: E402
import pr_steward as S  # noqa: E402

TEMPLATES = (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md", "pull_request_template.md",
             "PULL_REQUEST_TEMPLATE.md", "docs/pull_request_template.md", "docs/PULL_REQUEST_TEMPLATE.md")
DEFAULT_FOOTER = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"
MAX_SUMMARY = 15
CHECK_CMD = "python3 scripts/pr.py check"
KEYS = (("prd", ("prd", "spec")), ("backlog", ("backlog", "item", "ticket", "issue")), ("gate", ("gate", "test", "check", "verification")),
        ("review", ("review",)), ("summary", ("summary", "description", "what", "change", "overview")))


def git(root, *args):
    p = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 else ""


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def footer_of(root):
    """PR body/comment footer: factory.json `pr.body_footer` (add a session link there), else the default line."""
    v = ((read_json(os.path.join(root, "factory.json")) or {}).get("pr") or {}).get("body_footer")
    return v.strip() if isinstance(v, str) and v.strip() else DEFAULT_FOOTER


def default_branch(root):
    head = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head.startswith("origin/"):
        return head[len("origin/"):]
    return ((read_json(os.path.join(root, "factory.json")) or {}).get("gate") or {}).get("base_branch") or "main"


def base_ref(root, base):
    return "origin/" + base if git(root, "rev-parse", "--verify", "--quiet", "origin/" + base) else base


def branch_facts(root, base, head="HEAD"):
    """(subjects oldest first, backlog ids from `Refs:` lines in the branch commits)."""
    rng = "%s..%s" % (base_ref(root, base), head)
    subjects = git(root, "log", "--reverse", "--no-merges", "--format=%s", rng).splitlines()
    msgs = git(root, "log", "--no-merges", "--format=%B%x00", rng).split("\0")
    refs = []
    for m in msgs:
        refs += re.findall(r"^Refs:[ \t]*(\S.*?)\s*$", m, re.M)
    return subjects, list(dict.fromkeys(r for v in refs for r in re.split(r"[,\s]+", v) if r))


def find_prd(root, refs):
    """Relative path of the approved PRD for the backlog ids/slugs, else None: docs/specs/<ref>.md, or a spec whose header names the id."""
    specs = sorted(glob.glob(os.path.join(root, "docs", "specs", "*.md")))
    for r in refs:
        p = os.path.join(root, "docs", "specs", r + ".md")
        if os.path.isfile(p):
            return os.path.relpath(p, root)
    for p in specs:
        with open(p, encoding="utf-8", errors="replace") as fh:
            head = "".join(fh.readline() for _ in range(6))
        if "Status: approved" in head and any(re.search(r"Backlog:.*(?<![\w-])%s(?![\w-])" % re.escape(r), head) for r in refs):
            return os.path.relpath(p, root)
    return None


def gate_line(root, sha):
    last = None
    try:
        with open(os.path.join(root, "metrics", "gate.local.jsonl"), encoding="utf-8") as fh:
            for ln in fh:
                if ln.strip():
                    last = json.loads(ln)
    except (OSError, ValueError):
        pass
    if last and pr_gh.same_sha(last.get("sha"), sha):
        codes = " (codes: %s)" % ", ".join(last.get("codes") or []) if last.get("codes") else ""
        return "Gate: **%s** at %s%s" % (last.get("verdict", "?"), (last.get("sha") or sha)[:7], codes)
    return "Gate: not recorded for %s; CI runs it on this PR (locally: `python3 scripts/gate.py`)" % sha[:7]


def reviewer_line(root, sha, given=None):
    if given:
        return "Reviewer: " + given
    last = read_json(os.path.join(root, "metrics", "pr-review.last.json"))
    if last and pr_gh.same_sha(last.get("sha"), sha):
        c = last.get("counts") or {}
        return "Reviewer: **%s** (%s) at %s" % (last.get("verdict"), ", ".join("%d %s" % (c.get(k, 0), k) for k in R.SEVERITIES), sha[:7])
    return "Reviewer: pending; the independent review is posted on this PR as a comment (`python3 scripts/pr.py review`)"


def template_text(root):
    for rel in TEMPLATES:
        p = os.path.join(root, rel)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                return fh.read()
    return None


def fill_template(tpl, facts):
    """Keep every template heading and its text; put each fact under the first heading that names it; facts no heading names
    are appended under one extra heading so nothing is lost."""
    parts, used = re.split(r"(?m)^(?=#{1,6}\s)", tpl), set()
    out = []
    for part in parts:
        m = re.match(r"#{1,6}\s+(.*)", part)
        title = m.group(1).lower() if m else ""
        key = next((k for k, words in KEYS if k not in used and any(w in title for w in words)), None) if m else None
        if key:
            used.add(key)
            head, _, rest = part.partition("\n")
            part = head + "\n" + facts[key] + "\n" + ("\n" + rest.strip("\n") + "\n" if rest.strip() else "") + "\n"
        out.append(part)
    left = [k for k, _ in KEYS if k not in used and k != "summary"]
    text = "".join(out).rstrip("\n") + "\n"
    if left:
        text += "\n## Details\n" + "\n".join(facts[k] for k in left) + "\n"
    return text


def build_body(root, slug, branch, base, subjects, refs, sha, reviewer=None):
    prd = find_prd(root, refs)
    shown = ["- " + s for s in subjects[:MAX_SUMMARY]] + (["- and %d more" % (len(subjects) - MAX_SUMMARY)] if len(subjects) > MAX_SUMMARY else [])
    facts = {"summary": "\n".join(shown) or "- (no commits ahead of %s)" % base,
             "prd": ("PRD: [%s](https://github.com/%s/blob/%s/%s)" % (prd, slug, branch, prd)) if prd else "PRD: none found for this branch",
             "backlog": "Backlog: " + (", ".join(refs) if refs else "none (no `Refs:` trailer on the branch commits)"),
             "gate": gate_line(root, sha), "review": reviewer_line(root, sha, reviewer)}
    tpl = template_text(root)
    foot = "\n\n" + footer_of(root) + "\n"
    if tpl:
        return fill_template(tpl, facts).rstrip("\n") + foot
    return "## Summary\n%s\n\n## Traceability\n%s\n%s\n\n## Verification\n%s\n%s" % (
        facts["summary"], facts["prd"], facts["backlog"], facts["gate"], facts["review"]) + foot


def prd_title(root, refs):
    """Title from the first line of the linked PRD (`# PRD: Title` or `# Title`), else ''."""
    prd = find_prd(root, refs)
    if not prd:
        return ""
    with open(os.path.join(root, prd), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = re.match(r"#\s+(?:PRD\s*[:\-]\s*)?(.+?)\s*$", line)
            if m:
                return m.group(1)
    return ""


def title_for(root, branch, subjects, refs):
    """PR title: the PRD title (prefixed with the backlog ID), else the newest commit subject; the branch name only as a last resort."""
    t = prd_title(root, refs)
    if t:
        return ("%s: %s" % (refs[0], t)) if refs and refs[0].lower() not in t.lower() else t
    if subjects:
        t = subjects[-1]
        return t if not refs or refs[0].lower() in t.lower() else "%s: %s" % (refs[0], t)
    return re.sub(r"[-_/]+", " ", branch).strip().capitalize()


def context(a, root):
    slug = getattr(a, "repo", None) or pr_gh.repo_slug(root)
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    return slug, branch, getattr(a, "base", None) or default_branch(root)


def head_owner(root, branch, slug):
    """Owner of the repo the branch is pushed to (a fork's owner for fork PRs), else the base repo's owner."""
    remote = git(root, "config", "--get", "branch.%s.pushRemote" % branch) or git(root, "config", "--get", "branch.%s.remote" % branch)
    got = pr_gh.parse_slug(git(root, "remote", "get-url", remote)) if remote and remote != "." else ""
    return (got or slug).split("/")[0]


def existing_pr(api, slug, branch, owner=None):
    found = api("GET", "repos/%s/pulls?head=%s:%s&state=open" % (slug, owner or slug.split("/")[0], urllib.parse.quote(branch, safe="/"))) or []
    return found[0] if found else None


def manual_step(slug, branch, base, why):
    where = "https://github.com/%s/compare/%s...%s?expand=1" % (slug, base, urllib.parse.quote(branch, safe="/")) if slug else "your GitHub repo"
    print("pr: could not open the PR (%s).\n  Manual step: push the branch (`git push -u origin HEAD`), then open %s" % (why, where))


def cmd_open(a, root, api):
    slug, branch, base = context(a, root)
    if not slug or branch in ("", "HEAD", base):
        print("pr: nothing to open (%s)." % ("no GitHub origin remote" if not slug else "on %s; switch to a feature branch" % (branch or "no branch")))
        return 0
    try:
        pr = existing_pr(api, slug, branch, head_owner(root, branch, slug))
        if pr:
            print("PR (already open, reused): %s" % pr.get("html_url"))
        else:
            subjects, refs = branch_facts(root, base)
            sha = git(root, "rev-parse", "HEAD")
            pr = api("POST", "repos/%s/pulls" % slug, {"title": title_for(root, branch, subjects, refs), "head": branch, "base": base,
                     "body": build_body(root, slug, branch, base, subjects, refs, sha, a.reviewer_summary), "draft": False}) or {}
            print("PR opened: %s" % pr.get("html_url"))
    except (pr_gh.GhUnavailable, pr_gh.GhError) as ex:
        manual_step(slug, branch, base, str(ex))
        return 0
    print("Next: independent review `python3 scripts/pr.py review`; check the PR now: `%s`" % CHECK_CMD)
    return 0


def review_body_at(comments, login, head):
    """Body of the newest trusted comment carrying a factory-review marker for `head`, else ''."""
    for c in sorted(comments, key=lambda c: (c.get("created_at") or "", c.get("id") or 0), reverse=True):
        if pr_gh.trusted(c, login):
            for m in pr_gh.MARKER_RE.finditer(c.get("body") or ""):
                if pr_gh.same_sha(m.group(2), head):
                    return c.get("body") or ""
    return ""


def pr_facts(slug, pr, api):
    """Refresh a pull dict from pulls/{n} (mergeable_state, merged) and read its gate, comments and review marker."""
    pr = dict(pr, **(api("GET", "repos/%s/pulls/%s" % (slug, pr["number"])) or {}))
    head = pr["head"]["sha"]
    comments = pr_gh.list_comments(slug, pr["number"], api)
    login = pr_gh.whoami(api)
    runs = (api("GET", "repos/%s/commits/%s/check-runs" % (slug, head)) or {}).get("check_runs", [])
    gate = next((r for r in runs if r.get("name") == "gate"), None)
    return pr, head, comments, login, gate, pr_gh.latest_marker(comments, login)


def cmd_check(a, root, api):
    slug, branch, base = context(a, root)
    try:
        if slug and a.number:
            pr = {"number": a.number, "head": {"sha": ""}}
            pr = dict(pr, **(api("GET", "repos/%s/pulls/%s" % (slug, a.number)) or {}))
        else:
            pr = existing_pr(api, slug, branch, head_owner(root, branch, slug)) if slug else None
        if not pr:
            print("pr: no open PR for %s; run `python3 scripts/pr.py open`" % (branch or "this branch"))
            return 0
        pr, head, comments, login, gate, mark = pr_facts(slug, pr, api)
        if pr.get("state") == "closed" or pr.get("merged") or pr.get("merged_at"):
            S.stop(root, pr["number"])  # a finished PR no longer arms the push guard
        rev = "none yet" if not mark else "%s%s" % (mark[0], "" if pr_gh.same_sha(mark[1], head) else " (stale: pushed since)")
        gate_s = (gate or {}).get("conclusion") or (gate or {}).get("status") or "not reported"
        cap, n = S.cap_of(root), S.attempts(root, pr["number"])
        action, why = S.decide(pr, (gate or {}).get("conclusion") or "", pr.get("mergeable_state") or "", review_body_at(comments, login, head),
                               a.comment, n, cap, S.gate_codes_from(gate))
        print("PR #%s %s: %s\n  gate: %s\n  review: %s\n  steward: action=%s (%s); fix attempts %d/%d" % (
            pr["number"], pr.get("state"), pr.get("html_url"), gate_s, rev, action, why, n, cap))
    except (pr_gh.GhUnavailable, pr_gh.GhError) as ex:
        print("pr: cannot read the PR (%s); open it in the browser" % ex)
    return 0


def cmd_steward_state(a, root, api):
    """Local attempt bookkeeping for the steward loop (no GitHub calls)."""
    n = a.number
    if a.record:
        sha = git(root, "rev-parse", "HEAD")
        S.record_attempt(root, n, a.record, sha, git(root, "rev-parse", "--abbrev-ref", "HEAD"))
    if a.stop:
        S.stop(root, n)
    if a.reset:
        S.reset(root, n)
    cap, c = S.cap_of(root), S.attempts(root, n)
    print("PR #%s: fix attempts %d/%d; %s" % (n, c, cap, "next failure parks" if c >= cap else "fixing allowed"))
    return 0


def cmd_park(a, root, api):
    """ONE park note per PR head sha: 'Parked at <sha7>: <reason>; needs you' + footer. Never merges, approves or pushes."""
    slug, _, _ = context(a, root)
    if not slug:
        print("pr park: no GitHub origin remote. Tell the user: %s" % a.reason)
        return 1
    try:
        pr = api("GET", "repos/%s/pulls/%s" % (slug, a.number)) or {}
        sha = (pr.get("head") or {}).get("sha") or "unknown"
        lead = "Parked at %s:" % sha[:7]
        body = "%s %s; needs you\n\n%s\n" % (lead, " ".join(a.reason.split()), pr_gh.FOOTER)
        if S.parked_for(root, a.number, sha) or any((c.get("body") or "").startswith(lead) for c in pr_gh.list_comments(slug, a.number, api)):
            print("PR #%s already parked at %s; nothing posted" % (a.number, sha[:7]))
            return 0
        api("POST", "repos/%s/issues/%s/comments" % (slug, a.number), {"body": body})
    except (pr_gh.GhUnavailable, pr_gh.GhError) as ex:
        print("pr park: could not post (%s). Tell the user: %s" % (ex, a.reason))
        return 1
    S.mark_parked(root, a.number, sha)
    print("parked PR #%s: %s" % (a.number, a.reason))
    return 0


def cmd_comment(a, root, api):
    """The steward's one reply on the PR: the text plus the configured footer. Refuses review-marker text (separation of duties)."""
    slug, _, _ = context(a, root)
    if not slug:
        print("pr comment: no GitHub origin remote")
        return 1
    if "factory-review:" in a.body.lower() or pr_gh.MARKER_RE.search(a.body):
        print("pr comment: refused, the text holds a factory-review marker; only `pr.py review` posts verdicts")
        return 1
    try:
        api("POST", "repos/%s/issues/%s/comments" % (slug, a.number), {"body": "%s\n\n%s\n" % (a.body.strip(), footer_of(root))})
    except (pr_gh.GhUnavailable, pr_gh.GhError) as ex:
        print("pr comment: could not post (%s)" % ex)
        return 1
    print("commented on PR #%s" % a.number)
    return 0


def cmd_review(a, root, api, runner=None):
    slug, branch, base = context(a, root)
    try:
        pr = existing_pr(api, slug, branch, head_owner(root, branch, slug)) if slug else None
    except (pr_gh.GhUnavailable, pr_gh.GhError) as ex:
        print("pr review: %s" % ex)
        return 1
    if not pr:
        print("pr review: no open PR for %s; run `python3 scripts/pr.py open` first" % branch)
        return 1
    try:
        from runner_core import settings
    except ImportError:
        print("pr review: the reviewer pass lives in the autonomy pack: python3 scripts/pack.py add autonomy")
        return 1
    head, number = pr["head"]["sha"], pr["number"]
    if not git(root, "rev-parse", "--verify", "--quiet", head + "^{commit}"):
        print("pr review: the PR head %s is not in this clone; git fetch/pull first" % head[:7])
        return 1
    diff = git(root, "diff", "%s...%s" % (base_ref(root, (pr.get("base") or {}).get("ref") or base), head))
    if not diff.strip() or len(diff) > a.max_diff:
        print("pr review: %s" % ("the diff is empty" if not diff.strip() else "the diff is too large to review whole (%d bytes, limit %d): split the PR" % (len(diff), a.max_diff)))
        return 1
    _, refs = branch_facts(root, base, head)
    prd = find_prd(root, refs)
    prd_text = ""
    if prd:
        with open(os.path.join(root, prd), encoding="utf-8") as fh:
            prd_text = fh.read()
    findings, mv, cost, bad, rv = R.run_review_pass(root, settings(root), os.path.basename(prd or "")[:-3] or None, prd_text, head, diff, runner)
    R.book_cost(root, head, settings(root)["review_model"], rv, cost)
    if bad or mv is None:
        print("pr review: %s; nothing posted" % ("the reviewer changed its checkout (%s)" % bad if bad else "the reviewer gave no valid verdict line"))
        return 1
    verdict = R.verdict_of(findings, mv)
    os.environ[pr_gh.REVIEWER_ENV] = "1"  # this process is now the reviewer's poster; the guard hook never sees this call
    try:
        R.post_review(api, slug, number, findings, verdict, head)
    except (pr_gh.GhUnavailable, pr_gh.GhError) as ex:
        print("pr review: could not post (%s). Verdict %s; findings: %d" % (ex, verdict, len(findings)))
        return 1
    finally:
        os.environ.pop(pr_gh.REVIEWER_ENV, None)
    R.save_last(root, head, verdict, findings)
    print("review posted on PR #%s: %s (%d finding(s), $%.2f)" % (number, verdict, len(findings), cost))
    return 0


CHECKLIST = """Branch protection for {branch} (nothing is applied yet). In plain words:
  1. Changes to {branch} must come through a pull request (no direct pushes of unreviewed work).
  2. The CI check named `gate` must be green before the merge button works.
  3. Nobody can force-push {branch} or delete it.
  4. Admins are NOT forced to follow these rules (you can still override in an emergency).
  5. No approving review is required: you merge your own PRs after reading the review comment.
To apply: tell me to run `python3 scripts/pr.py protect --apply` (needs admin rights on the repo), or set the same in
GitHub > Settings > Branches > Add rule. Undo any time in the same screen."""


def protection_payload():
    return {"required_status_checks": {"strict": False, "contexts": ["gate"]}, "enforce_admins": False,
            "required_pull_request_reviews": {"required_approving_review_count": 0}, "restrictions": None,
            "allow_force_pushes": False, "allow_deletions": False}


def cmd_protect(a, root, api):
    slug, _, base = context(a, root)
    path = "repos/%s/branches/%s/protection" % (slug or "{owner}/{repo}", base)
    payload = protection_payload()
    if not a.apply:
        print("PUT %s\n%s\n\n%s" % (path, json.dumps(payload, indent=2), CHECKLIST.format(branch=base)))
        return 0
    if not slug:
        print("pr protect: no GitHub origin remote")
        return 1
    try:
        api("PUT", path, payload)
    except (pr_gh.GhUnavailable, pr_gh.GhError) as ex:
        print("pr protect: not applied (%s). Set it by hand in GitHub > Settings > Branches." % ex)
        return 1
    print("branch protection applied to %s on %s" % (base, slug))
    return 0


def main(argv=None, root=ROOT, api=None, runner=None):
    ap = argparse.ArgumentParser(prog="pr.py", description="PR steward: open, review, protect (docs/policies/pr-steward.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("open", "review", "check", "protect", "steward-state", "park", "comment"):
        p = sub.add_parser(name)
        p.add_argument("--repo", help="owner/repo (default: from the origin remote)")
        p.add_argument("--base", help="base branch (default: origin's default branch)")
        if name == "check":
            p.add_argument("--number", type=int, help="PR number (default: the PR of this branch); needed to see a merged or closed PR")
            p.add_argument("--comment", help="text of the incoming comment, to classify (new scope -> reply-scope)")
        if name in ("steward-state", "park", "comment"):
            p.add_argument("number", type=int)
        if name == "comment":
            p.add_argument("--body", required=True, help="the reply text (footer is added)")
        if name == "steward-state":
            p.add_argument("--record", choices=S.REASONS, help="count one fix attempt for this reason")
            p.add_argument("--stop", action="store_true", help="mark the loop finished (merged/closed/parked)")
            p.add_argument("--reset", action="store_true", help='zero the attempts after a park ("try again"); the cap is factory.json pr.steward_max_attempts (default 3)')
        if name == "park":
            p.add_argument("--reason", required=True, help="one line: what failed")
        if name == "open":
            p.add_argument("--reviewer-summary", help="text for the PR body's reviewer line")
        if name == "review":
            p.add_argument("--max-diff", type=int, default=40000, help="refuse to review a diff larger than this many bytes")
        if name == "protect":
            p.add_argument("--apply", action="store_true", help="send the payload (otherwise only print it)")
    try:
        a = ap.parse_args(argv)
    except SystemExit as ex:
        return 0 if ex.code in (0, None) else 2
    api = api or pr_gh.gh_api
    fn = {"open": cmd_open, "check": cmd_check, "protect": cmd_protect, "steward-state": cmd_steward_state, "park": cmd_park, "comment": cmd_comment}.get(a.cmd)
    if fn:
        return fn(a, root, api)
    return cmd_review(a, root, api, runner)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

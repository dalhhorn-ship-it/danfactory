"""PR steward loop helpers (PR-1 slice 4, docs/policies/pr-steward.md, ADR 0013): attempt state and the next-action decision.
Stdlib only, no GitHub write calls here (parking posts through pr_gh's wrapper from pr.py). The loop itself is agent behaviour
(.claude/skills/pr-steward/SKILL.md); this module keeps the counting and classification deterministic.

State: metrics/pr-steward.json (git-ignored), keyed by PR number:
  {"7": {"branch": "...", "active": true, "attempts": [{"reason": "gate-failed", "sha": "...", "ts": "..."}], "parked": ["<head sha>"]}}

Entries carry "updated"; an active entry untouched for EXPIRE_DAYS (14) no longer counts as active (the push guard applies the same rule),
and `check` marks a merged/closed PR inactive. `steward-state N --reset` clears attempts and parked heads ("try again").

Actions (decide): fix | park | review | reply-scope | ignore | stop.
  stop         PR merged or closed: unsubscribe and finish.
  reply-scope  a human comment asks for new scope (SCOPE_RE): no code, reply "PRD revision needed" (prd-approval.md).
  review       the gate fails ONLY with review-stale / review-missing (right after a fix push): run `pr.py review`, no attempt counted.
               Reason codes are read from the gate check-run output (the gate's summary table); if they cannot be determined it is gate-failed.
  fix          gate failed, merge conflict (mergeable_state dirty) or a blocker in the reviewer's newest comment, attempts < cap.
  park         one of those, but attempts >= cap: post ONE park note and stop pushing.
  ignore       only should-fix / nit findings or nothing wrong: list them for the user, no code.
Order: stop, strong reply-scope, then fix/park by reason (gate-failed, conflict, blocker), then review, then weak reply-scope."""
import datetime
import json
import os
import re
import sys

DEFAULT_CAP = 3
REASONS = ("gate-failed", "blocker", "conflict")
STATE_REL = os.path.join("metrics", "pr-steward.json")
# Deliberately crude, two tiers. STRONG phrases always mean "new scope: reply, no code". WEAK ones are ambiguous ("add support for X"
# can be a fix): they only win when there is nothing to fix (no failing gate, conflict or blocker).
STRONG_SCOPE_RE = re.compile(r"\b(new feature|another feature|(can|could|would) you (also|additionally) add|please also add|out of scope|"
                             r"change (the|this) scope|scope (change|creep)|expand the scope|while you'?re at it|let'?s also)\b", re.I)
WEAK_SCOPE_RE = re.compile(r"\b(also add|please add|can you add|could you add|add support for|in addition|extend (this|it) to)\b", re.I)
REVIEW_CODES = ("review-stale", "review-missing")
EXPIRE_DAYS = 14


def state_path(root):
    return os.path.join(root, STATE_REL)


def load(root):
    try:
        with open(state_path(root), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(root, st):
    p = state_path(root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(st, fh, indent=1, sort_keys=True)


def cap_of(root, override=None):
    if override is not None:
        return max(1, int(override))
    try:
        with open(os.path.join(root, "factory.json"), encoding="utf-8") as fh:
            v = ((json.load(fh).get("pr") or {}).get("steward_max_attempts"))
        return max(1, int(v)) if v is not None else DEFAULT_CAP
    except (OSError, ValueError, TypeError, AttributeError):
        return DEFAULT_CAP


def now_ts():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def entry(st, number):
    return st.setdefault(str(number), {"branch": "", "active": True, "attempts": [], "parked": []})


def attempts(root, number):
    return len((load(root).get(str(number)) or {}).get("attempts") or [])


def record_attempt(root, number, reason, sha="", branch=""):
    if reason not in REASONS:
        raise ValueError("reason must be one of: " + ", ".join(REASONS))
    st = load(root)
    e = entry(st, number)
    e["active"] = True
    e["updated"] = now_ts()
    e["branch"] = branch or e.get("branch", "")
    e["attempts"].append({"reason": reason, "sha": sha, "ts": e["updated"]})
    save(root, st)
    return len(e["attempts"])


def stop(root, number):
    st = load(root)
    if str(number) in st:
        st[str(number)]["active"] = False
        save(root, st)


def reset(root, number):
    """User said "try again" after a park: zero the attempts and forget parked heads, loop active again."""
    st = load(root)
    if str(number) in st:
        e = st[str(number)]
        e["attempts"], e["parked"], e["active"], e["updated"] = [], [], True, now_ts()
        save(root, st)


def active_branches(root):
    """Branches of loops marked active and touched within EXPIRE_DAYS (same rule as .claude/hooks/_stewardguard.py)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".claude", "hooks"))
    import _stewardguard
    return _stewardguard.active_branches(root)


def parked_for(root, number, sha):
    return any(sha and (sha.startswith(s) or s.startswith(sha)) for s in (load(root).get(str(number)) or {}).get("parked") or [])


def mark_parked(root, number, sha):
    st = load(root)
    e = entry(st, number)
    if sha not in e["parked"]:
        e["parked"].append(sha)
    save(root, st)


def blockers_in(body):
    """Number of findings under the `**blocker**` heading of a pr_review comment body."""
    n, on = 0, False
    for line in (body or "").splitlines():
        s = line.strip()
        if re.fullmatch(r"\*\*[a-z-]+\*\*", s):
            on = s == "**blocker**"
        elif on and s.startswith("- "):
            n += 1
        elif s.startswith("---"):
            on = False
    return n


def wants_scope(comment, strong_only=False):
    return bool(comment and (STRONG_SCOPE_RE.search(comment) or (not strong_only and WEAK_SCOPE_RE.search(comment))))


def gate_codes_from(run):
    """Reason codes of the failing checks in a gate check-run's output (title/summary/text: the gate's `| id | fail | codes |` table
    rows); None when they cannot be determined (no output, no table), which the caller treats as a plain gate failure."""
    out = (run or {}).get("output") or {}
    text = "\n".join(str(out.get(k) or "") for k in ("title", "summary", "text"))
    codes, seen = [], False
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[1] in ("fail", "warn"):
            seen = True
            if cells[1] == "fail":
                codes += [c.strip() for c in cells[2].split(",") if c.strip() and c.strip() != "-"]
    return codes if seen and codes else None


def decide(pr, gate, mergeable_state, review_body, comment, n_attempts, cap, gate_codes=None):
    """(action, reason) for the current PR facts. `pr` is the REST pull dict; `gate` the check-run conclusion/status or '';
    review_body the newest trusted review comment at the PR head ('' if none or stale); gate_codes the failing check codes
    (gate_codes_from) or None when unknown."""
    if pr.get("merged") or pr.get("merged_at") or pr.get("state") == "closed":
        return "stop", "merged" if (pr.get("merged") or pr.get("merged_at")) else "closed"
    if wants_scope(comment, strong_only=True):
        return "reply-scope", "comment asks for new scope"
    reason, review_only = "", False
    if gate in ("failure", "timed_out", "cancelled", "action_required"):
        review_only = bool(gate_codes) and all(c in REVIEW_CODES for c in gate_codes)
        reason = "" if review_only else "gate-failed"
    if not reason and mergeable_state == "dirty":
        reason = "conflict"
    elif not reason and blockers_in(review_body):
        reason = "blocker"
    if not reason:
        if review_only:
            return "review", "the gate only waits for the independent review of this head: run `python3 scripts/pr.py review` (no attempt counted)"
        if wants_scope(comment):
            return "reply-scope", "comment asks for new scope"
        return "ignore", "nothing to fix (should-fix and nit findings are for you to read)"
    return ("park", reason) if n_attempts >= cap else ("fix", reason)

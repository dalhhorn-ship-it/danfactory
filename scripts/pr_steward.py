"""PR steward loop helpers (PR-1 slice 4, docs/policies/pr-steward.md, ADR 0013): attempt state and the next-action decision.
Stdlib only, no GitHub write calls here (parking posts through pr_gh's wrapper from pr.py). The loop itself is agent behaviour
(.claude/skills/pr-steward/SKILL.md); this module keeps the counting and classification deterministic.

State: metrics/pr-steward.json (git-ignored), keyed by PR number:
  {"7": {"branch": "...", "active": true, "attempts": [{"reason": "gate-failed", "sha": "...", "ts": "..."}], "parked": ["<head sha>"]}}

Actions (decide): fix | park | reply-scope | ignore | stop.
  stop         PR merged or closed: unsubscribe and finish.
  reply-scope  a human comment asks for new scope (SCOPE_RE): no code, reply "PRD revision needed" (prd-approval.md).
  fix          gate failed, merge conflict (mergeable_state dirty) or a blocker in the reviewer's newest comment, attempts < cap.
  park         one of those, but attempts >= cap: post ONE park note and stop pushing.
  ignore       only should-fix / nit findings or nothing wrong: list them for the user, no code.
Order: stop, reply-scope, then fix/park by reason (gate-failed, conflict, blocker)."""
import datetime
import json
import os
import re

DEFAULT_CAP = 3
REASONS = ("gate-failed", "blocker", "conflict")
STATE_REL = os.path.join("metrics", "pr-steward.json")
# Deliberately crude: asks for something new rather than a fix. When unsure the steward replies instead of coding.
SCOPE_RE = re.compile(r"\b(also add|please add|can you add|could you add|add support|support for|new feature|in addition|while you'?re at it|"
                      r"extend (this|it) to|out of scope|scope|another feature|let'?s also)\b", re.I)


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
    e["branch"] = branch or e.get("branch", "")
    e["attempts"].append({"reason": reason, "sha": sha, "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    save(root, st)
    return len(e["attempts"])


def stop(root, number):
    st = load(root)
    if str(number) in st:
        st[str(number)]["active"] = False
        save(root, st)


def active_branches(root):
    return {e.get("branch") for e in load(root).values() if e.get("active") and e.get("branch")}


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


def wants_scope(comment):
    return bool(comment and SCOPE_RE.search(comment))


def decide(pr, gate, mergeable_state, review_body, comment, n_attempts, cap):
    """(action, reason) for the current PR facts. `pr` is the REST pull dict; `gate` the check-run conclusion/status or '';
    review_body the newest trusted review comment at the PR head ('' if none or stale)."""
    if pr.get("merged") or pr.get("merged_at") or pr.get("state") == "closed":
        return "stop", "merged" if (pr.get("merged") or pr.get("merged_at")) else "closed"
    if wants_scope(comment):
        return "reply-scope", "comment asks for new scope"
    reason = ""
    if gate in ("failure", "timed_out", "cancelled", "action_required"):
        reason = "gate-failed"
    elif mergeable_state == "dirty":
        reason = "conflict"
    elif blockers_in(review_body):
        reason = "blocker"
    if not reason:
        return "ignore", "nothing to fix (should-fix and nit findings are for you to read)"
    return ("park", reason) if n_attempts >= cap else ("fix", reason)

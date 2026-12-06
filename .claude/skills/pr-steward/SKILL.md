---
name: pr-steward
description: Babysit an open pull request until the user merges it. Use after `pr.py open` in a Claude Code cloud session, or when the user says "watch/babysit this PR". Subscribes to PR activity, then on every comment, review or CI result runs `pr.py check` and follows the recommended action (fix a failed gate or blocker on the same branch, park after the cap, reply to scope requests, stop when merged or closed). Never merges, approves, force-pushes or skips tests.
---

# PR steward: keep the PR green, hand the merge to the user

Policy and limits: docs/policies/pr-steward.md, ADR 0013, PRD docs/specs/pr-steward.md. Deterministic helpers: `scripts/pr.py` (`check`, `steward-state`, `park`, `comment`).

## Start
- Cloud session: after `python3 scripts/pr.py open` (and `pr.py review`), call the `subscribe_pr_activity` tool for the PR. Events then arrive as new turns; never poll or sleep.
- Local session (no subscription): run `python3 scripts/pr.py check` when the user asks "check the PR now"; follow the same action table once, then report.

## On each event
1. Run `python3 scripts/pr.py check --number N` (add `--comment "<text>"` when the event is a human comment). It prints the PR state, gate, review and one line `steward: action=<a> (<why>); fix attempts k/cap`.
2. Follow the action:
   - **fix** (gate-failed, conflict, blocker): `python3 scripts/pr.py steward-state N --record <reason>` first, then fix on the PR's own branch. Read failures through `test-runner`, write or fix tests, run `python3 scripts/metrics.py test --affected`. Conflict: merge the base branch in (no rebase, no force). Commit with the `Refs:` trailer and push with a plain `git push` (a hook blocks forced pushes while a loop is active). Reply with ONE short PR comment: `python3 scripts/pr.py comment N --body "<what changed>"` (adds the footer; refuses review markers). After the push run `python3 scripts/pr.py review` so the verdict matches the new head.
   - **review** (the gate only waits for the review of this head, e.g. right after your fix push): run `python3 scripts/pr.py review`. No attempt, no code.
   - **park** (cap reached, default 3, `factory.json` `pr.steward_max_attempts`): make no push. Run `python3 scripts/pr.py park N --reason "<one line: what still fails>"` (posts one note per head sha), tell the user in chat, and stay quiet until they answer. When the user later says "try again", run `python3 scripts/pr.py steward-state N --reset` first, then continue with `check`.
   - **reply-scope** (a comment asks for something new): write no code. Reply once (`pr.py comment N --body ...`) that a PRD revision is needed (docs/policies/prd-approval.md) and offer to run `product-manager`. Tell the user in chat.
   - **ignore** (only should-fix / nit, or nothing wrong): no code. List the should-fix and nit findings for the user in chat; they decide.
   - **stop** (merged or closed): `python3 scripts/pr.py steward-state N --stop`, call `unsubscribe_pr_activity`, report in one line, finish.
3. A park, a scope reply or a stop also ends fixing for that event: do not retry in the same turn.

## Never
Merge, approve, force-push (`-f`, `--force`, `--force-with-lease`, `+ref`), skip, disable or weaken tests, edit `tests/acceptance/`, write a `Review:` line or `factory-review:` marker yourself (the independent `pr.py review` does), or change scope without an approved PRD. Merging is the user's click.

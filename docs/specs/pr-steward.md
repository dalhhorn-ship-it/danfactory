# PRD: PR steward (open the PR, review it, keep it green)

> Status: approved · 2026-12-06 · by user in chat · Owner: product-manager · Backlog: Unplanned / PR-1

## Problem
danfactory work stops at "branch pushed". Nothing opens a PR, watches it, or reacts to failed CI or review comments, so the user (a PM, not an infra person) must do that by hand. The `ship` skill says "full tests run on the PR" and "make gate the required check", but nothing creates the PR. Mission mode forbids push/merge to main, so a PR is the natural finish line. Anthropic's "Claude Ship" would cover this but needs Team/Enterprise; the user is on Claude Max, so we borrow the ideas. Reviewer verdicts today live only in a self-asserted `Review:` commit trailer (TD-012) with no fixed severity scale.

## Goal and success measure
Every finished branch ends as a PR that is reviewed and green, with the user doing one thing: click merge. Traces to the template's purpose (autonomous delivery under gates; GOAL.md is still the template placeholder, so no numbered criterion to cite). Success after 10 PRs: at least 8 reach green with no user typing; zero agent merges or approvals.

## Users and user stories
- As the user, I want a PR opened for me with a filled body so that I only review and click merge.
- As the user, I want an independent review on the PR in fixed severity levels so that I know what matters.
- As the user, I want failing CI, review comments and conflicts fixed on the branch so that I don't babysit.
- As the user, I want a "would approve / needs human" hint so that I can learn which changes I can wave through.

## Scope
Slices in build order (each shippable alone):
1. **Open PR (S).** After push, `ship` opens a PR to the default branch (REST via `gh api`). Body: PRD link, backlog item, gate verdict, reviewer summary; repo PR template if present. Idempotent (an existing PR for the branch is reused). Local use: open the PR, print the URL and next step.
2. **Review on the PR (S).** Reviewer agent runs fresh and posts one PR review comment: findings tagged blocker / should-fix / nit, a footer, and a verdict (ship / fix-first). Blocker present means fix-first.
3. **Separation of duties (S-M).** The builder/steward never writes or approves its own verdict; a separate reviewer decides, and GitHub branch rules plus the user's merge click decide what merges.
   - A hook (extending `guard_bash_policy` / `_gitmission`) blocks `git commit` messages carrying `Review:` unless run by the independent reviewer process. That process reuses the runner's AUTO-4 reviewer pass (`scripts/runner.py`) for interactive PRs: a fresh sandboxed `claude -p` that sees the diff and PRD, not the builder's context.
   - The verdict lives on the PR as a reviewer comment with a marker line `factory-review: <verdict> sha=<sha>`. In CI, the gate `review` check reads it for `pull_request` events instead of trusting trailers. Any new push changes the head sha, so the verdict becomes `review-stale`.
   - The same hook blocks `gh api` bodies containing the marker outside the reviewer process.
   - One-time setup: the agent prepares the branch-protection call (`gh api repos/{o}/{r}/branches/main/protection`, REST) requiring a PR and the `gate` check; the user confirms via a plain-language checklist. To verify: whether the user's token has admin rights to set it.
   - Outcome: TD-012 is resolved for the PR flow when shipped (update the TD-012 note then).
4. **Steward loop, cloud only (M).** Subscribe to the PR (`subscribe_pr_activity`). On failed `gate`, review comment, or merge conflict: fix on the same branch, push, reply in one comment. Unsubscribe on merge/close. Local fallback: a one-shot "check PR now" that reports status and does the same single pass.
5. **Approval hint, observe-only (M).** A policy file (`.factory/approvals.yml`) lists change classes: protected paths (`.claude/`, hooks, deploy, security) always need a human; others are "mergeable after green gate". The steward writes "would approve / needs human" into the PR and records it next to what the user did. Never enforces.
6. **Metrics (S).** Dashboard line: PRs opened, fix loops, time-to-green, hint agreement rate. Minimal.

Suggested order: 1, 2, 3, 4, then 5 and 6 together. Slices 5-6 are the first to cut if effort bites: they only pay off after many PRs, and a user who merges everything gets little from a hint.

## Non-goals
- Auto-merge or approving PRs. Merging stays the user's click, always (also keeps `_gitmission.py` blocking `gh pr merge`).
- A GitHub App or Actions-based reviewer bot (needs infra and secrets; not available on this plan).
- Non-GitHub hosts.
- Enforcing the approval policy (observe-only until we have data).
- A second GitHub identity (bot account, GitHub App) or a CI reviewer with an API key. Listed as a future option for true independence; costs extra outside Max.
- Polling loops; cloud uses subscriptions, local gets a one-shot command.

## Acceptance criteria
All testable offline with a fake `gh api` layer (recorded JSON, no network).
1. Given a pushed branch with no PR, when `ship` runs, then exactly one POST to `pulls` is made with head, base=default branch, and a body containing the PRD link, backlog ID, gate verdict and reviewer summary.
2. Given a PR already exists for the branch, when `ship` runs again, then no second PR is created and the existing URL is printed.
3. Given a repo PR template, when the PR is opened, then the body keeps the template's headings and fills them.
4. Given reviewer findings, when the review is posted, then it is one comment, every finding has exactly one of blocker / should-fix / nit, and any blocker yields verdict fix-first.
5. Given a builder or steward session, when it runs `git commit` with `Review:` in the message, then the hook blocks it; the same commit from the independent reviewer process is allowed.
5a. Given a builder or steward session, when it runs `gh api` with a body containing `factory-review:`, then the hook blocks it; the reviewer process may post it.
5b. Given a PR with a reviewer comment `factory-review: ship sha=<head>`, when the gate `review` check runs on `pull_request`, then it passes; with no marker it fails as review-missing.
5c. Given a new push after that verdict, when the gate runs, then it reports review-stale (sha mismatch) and fails until a fresh review is posted.
5d. Given the reviewer process, then its input is the diff and PRD only (no builder transcript), asserted by the fake layer.
5e. Given the setup step, when run, then it prints the protection payload (PR required, `gate` required) and a plain-language checklist, and applies nothing until the user confirms.
6. Given a failed `gate` event, when the steward handles it, then it pushes a new commit to the same branch (no force-push, no skipped or disabled tests) and replies once.
7. Given 3 failed fix attempts on one PR, when a 4th failure arrives, then the steward makes no push and posts a one-line park note naming the failure; cap is configurable.
8. Given a comment asking for new scope, when handled, then no code changes; the steward replies that a PRD revision is needed (prd-approval.md).
9. Given any steward path, then no call to approve a review or merge is ever made (fake layer asserts absence).
10. Given a merged or closed event, then the steward unsubscribes and stops.
11. Given a changed file under a protected path, when the hint is written, then it says "needs human"; given only unprotected files and green gate, "would approve". Hint and user action are recorded; agreement rate is computed.
12. Given no PR subscription (local CLI), when `ship` finishes, then it prints the PR URL and the "check PR now" command, and exits 0.

## UX / behaviour notes
- The user sees at most: PR URL, one review comment, one hint, and park notes in one plain line ("Parked: gate failed 3 times on lint; needs you").
- Steward comments carry a footer marking them as agent-written.
- Empty/error states: gh unavailable or unauthenticated means print the exact manual step, never fail the ship.

## Risks and assumptions
- Riskiest: cloud `subscribe_pr_activity` delivers CI results reliably and `gh api` REST is enough for all calls. Test first with slice 1 plus a manual subscribe on a throwaway PR before building slice 3.
- Fix loops could burn tokens; the attempt cap and the park note bound it.
- Self-review bias: the same model reviews its own work. Mitigation: fresh-context reviewer, fixed severities, human merge.
- Steward edits could touch protected paths; assumption: it may, but the hint then says "needs human".
- Mission mode: opening a PR is allowed (no push to main); assumed to need no mission-policy change, only a note in docs/policies/mission.md.

## Honest limits
The builder, steward and reviewer share one GitHub identity and one machine. Hooks and branch rules make bypass hard and visible, not impossible: a determined session could edit hooks or call the API another way. True independence needs a second identity or a CI reviewer with a paid API key (non-goal above). The user's merge click remains the final control.

## Effort and sequencing
Technical foundation plus value. 1: S, 2: S, 3: S-M, 4: M, 5: M, 6: S; total about L. Depends on `ship` and reviewer agent; slice 3 depends on 1. Needs an ADR for the steward's limits (no merge/approve/force-push).

## Open questions
1. Is a cap of 3 fix attempts per PR right, or do you prefer 2 (cheaper) or 5?
2. Should slices 5-6 (hint and metrics) be built now, or deferred until you have merged about 10 PRs? Recommendation: defer.
3. Should the steward also fix `should-fix` review items on its own, or only blockers and failed gate? Recommendation: blockers and gate only; should-fix and nit are listed for you.
4. Draft PRs or ready-for-review PRs by default? Recommendation: ready, since the gate must pass before ship.
5. Run the reviewer pass locally via `claude -p` (covered by Max) or in CI (needs a paid API key)? Recommendation: locally.

## Decisions (user, 2026-12-06)
Approved with "approve" in chat; the open questions were not answered separately, so the recommendations stand as defaults (changeable later):
1. Fix-attempt cap: 3 (configurable).
2. Slices 5-6 (approval hint, metrics) deferred until about 10 merged PRs; this build covers slices 1-4.
3. The steward fixes blockers and a failed gate only; should-fix and nit are listed for the user.
4. PRs open ready for review.
5. The independent reviewer pass runs locally via `claude -p` (covered by Max), not in CI.
Checked: the session's GitHub token has admin on the repo, so the setup step can apply branch protection once the user confirms (AC 5e).


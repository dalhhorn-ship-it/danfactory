# 0013 — PR steward: limits and separation of duties

> Status: accepted · Date: 2026-12-06

## Context
Work stopped at "branch pushed": nothing opened a PR, watched it, or fixed failing checks and review comments, and the building agent wrote its own `Review:` trailer (TD-012). Anthropic's Claude Ship (Code Review, PR Steward, Claude Approvals) solves this but needs a Team or Enterprise plan; the user is on Max personal. PRD: docs/specs/pr-steward.md.

## Options
1. Use Claude Ship — not available on this plan.
2. GitHub App or CI reviewer with an API key — real second identity, but extra infra, secrets and cost outside Max.
3. Build a small steward in the template, with hooks enforcing separation of duties on one identity — cheap, works on Max; independence is enforced by hooks and branch rules, not identity.

## Decision
Option 3. The steward may open a PR, reply, and push fix commits to the PR's own branch. It never approves, never merges, never force-pushes, never skips or disables tests, and stops after 3 failed fix attempts per PR with a one-line park note. A scope-change comment gets "PRD revision needed", not code. Only the independent reviewer process (fresh `claude -p`, sees the diff and PRD only) may write a `Review:` trailer or post the `factory-review: <verdict> sha=<sha>` marker; hooks block both elsewhere. The gate's `review` check reads that marker on pull_request events; a new push makes it stale. Branch protection (PR required, `gate` required) is applied only after the user confirms. Merging stays the user's click.

## Consequences
- Self-approval becomes hard and visible, not impossible (same GitHub identity and machine; a session could edit hooks). The user's merge click is the final control.
- Steward loop works in cloud sessions only (`subscribe_pr_activity`); local sessions get a one-shot "check PR now".
- Measure later (slices 5-6, deferred): fix loops, time-to-green, approval-hint agreement.

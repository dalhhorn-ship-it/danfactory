# Handoff — 2026-12-06 — PR-1 PR steward PRD awaiting approval (branch claude/sleepy-bardeen-3khrl7)

## Task
User (PM, Max personal plan) asked to compare danfactory with Anthropic's Claude Ship (PR Code Review, PR Steward, Claude Approvals; Team/Enterprise only, so not available). Agreed direction: build our own PR steward in danfactory, plus independent approval (TD-012 for the PR flow).

## State
- PRD docs/specs/pr-steward.md, Status: draft. Backlog PR-1 under Unplanned. Commits 8752d34, e17ac9e, plus numbering fix. Pushed.
- Slices: 1 open PR, 2 review on PR (blocker/should-fix/nit), 3 separation of duties (hook blocks `Review:` trailer and `factory-review:` marker outside the independent reviewer process; gate reads the PR marker tied to head sha; branch protection set up by the user via a checklist), 4 steward loop (cloud subscribe_pr_activity), 5 approval hint observe-only, 6 metrics.
- PRD presented in chat with 5 open questions. WAITING for explicit approval: no code before it.

## Next steps
1. On approval: set Status approved, PR-1 `[~]`, ADR for steward limits, test-writer acceptance tests (L2+), then build slice 1 → 2 → 3 → 4.
2. Spike first: subscribe_pr_activity on a throwaway PR delivers CI results; check whether the token can set branch protection (needs admin).
3. Older: MISSION-1..5 (claude/friendly-mccarthy-41do0k) and PUSH-1 (claude/friendly-euler-6cksk8) still wait for the user's go to promote to main.

## Watch out
- Only `gh api` REST works in cloud sessions (no gh pr, no GraphQL).
- Never move main without a gate PASS and the user's go.

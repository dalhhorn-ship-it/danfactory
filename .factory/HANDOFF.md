# Handoff — 2026-12-06 — five template features (NAME-1 merged) (branch claude/sleepy-bardeen-3khrl7)

## Task
User (PM, Max personal plan; plain language, one recommendation) compared danfactory with Anthropic's Claude Ship (not available on Max) and asked for four template features. All go through the PRD gate.

## State
- PR-1 PR steward: slices 1-3 committed (0c48771, e6cef0e). Review was fix-first (test_gate env leak blocker, hook gaps --trailer/--input=, FACTORY_REVIEWER bypass via pr.py review-post, marker accepted from any commenter); the developer is fixing in the main checkout; its TDs renumber to TD-030+. Slice 4 next; 5-6 deferred.
- UX-1 UX design step: built (b2fd803, branch ux-1-design-step, worktree .claude/worktrees/agent-a35ce6cad0c85c21c), review ship; developer is fixing 4 should-fix items + making test_size deterministic. Then merge (regenerate INDEX on conflict; keep its TD-027).
- NAME-1 project working name: DONE, reviewed, merged (6ad8255), pushed; dashboard artifact retitled "danfactory (template) status".
- ROAD-1 roadmap choice points and UPD-1 template update/changelog: PRD drafts presented, WAITING for approval.

## Next steps
1. When each developer reports: `reviewer` on its diff, metrics test + check.sh, merge the worktree branches into the integration branch (expect conflicts in docs/INDEX.md, knowledge-graph.json, AGENT-ROUTING.md, product-manager.md: regenerate the index, merge the text by hand), push, republish the dashboard.
2. PR-1 slice 4, then the live spike: subscribe_pr_activity on a real PR. Branch protection `pr.py protect --apply` only after the user says yes (the token has admin).
3. Older branches (MISSION-1..5, PUSH-1) still wait for the user's go to promote to main.

## Watch out
- Only `gh api` REST works in cloud. Never move main without a gate PASS and the user's go.
- The new hook blocks `Review:` trailers in commit messages outside the reviewer process.

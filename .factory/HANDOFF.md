# Handoff — 2026-12-06 — four template features in flight (branch claude/sleepy-bardeen-3khrl7)

## Task
User (PM, Max personal plan; plain language, one recommendation) compared danfactory with Anthropic's Claude Ship (not available on Max) and asked for four template features. All go through the PRD gate.

## State
- PR-1 PR steward: PRD approved (docs/specs/pr-steward.md, ADR 0013). A `developer` builds slices 1-3 directly in the main checkout (uncommitted files: scripts/pr*.py, _reviewguard.py, gate.py, guard_bash_policy.py, ci.yml, ...). Do not commit its half-done files. Slice 4 (steward loop) next; slices 5-6 deferred.
- UX-1 UX design step: PRD approved (docs/specs/ux-design-step.md). A `developer` builds it in a worktree (branch ux-1-design-step), from 384b31f.
- NAME-1 project working name: PRD approved (docs/specs/project-working-name.md). A `developer` builds it in a worktree (branch name-1-working-name), from 755ae5d.
- ROAD-1 roadmap choice points: PRD draft (docs/specs/roadmap-choicepoints.md), presented, WAITING for approval.

## Next steps
1. When each developer reports: `reviewer` on its diff, metrics test + check.sh, merge the worktree branches into the integration branch (expect conflicts in docs/INDEX.md, knowledge-graph.json, AGENT-ROUTING.md, product-manager.md: regenerate the index, merge the text by hand), push, republish the dashboard.
2. PR-1 slice 4, then the live spike: subscribe_pr_activity on a real PR. Branch protection `pr.py protect --apply` only after the user says yes (the token has admin).
3. Older branches (MISSION-1..5, PUSH-1) still wait for the user's go to promote to main.

## Watch out
- Only `gh api` REST works in cloud. Never move main without a gate PASS and the user's go.
- The new hook blocks `Review:` trailers in commit messages outside the reviewer process.

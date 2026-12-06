# Handoff — 2026-12-06 — PR #3 green; UPD-1 fixes in flight (branch claude/sleepy-bardeen-3khrl7)

## Task
User (PM, Max personal plan; plain language, one recommendation) asked for template features after comparing danfactory with Anthropic's Claude Ship. Five PRDs approved: PR-1 PR steward, UX-1 design step, NAME-1 working name, ROAD-1 roadmap choice points, UPD-1 template update + changelog.

## State
- Merged and pushed on the branch: NAME-1, UX-1 (slice 5 deferred TD-027), PR-1 slices 1-4 + review fixes (8311ca7, TD-033 open), ROAD-1 (bbc55ee). Suite green, check ok.
- CI was broken since NEW-3 (also on main): a step name with ": " made ci.yml invalid. Fixed in 7763111 + .factory/tests/test_workflow_yaml.py. main stays broken until PR #3 merges.
- LIVE PR https://github.com/dalhhorn-ship-it/danfactory/pull/3 (approved by the user as a test; never merge it ourselves). Subscribed. CI green at bbc55ee, mergeable clean. `pr.py review` (independent reviewer via claude -p) was started for it.
- UPD-1: built on branch upd-1-template-update (worktree .claude/worktrees/agent-aaaac2a3cc4e47bb9). Review ship with should-fix items (remove --no-verify retry, cheap session hint, path sanitising, failed migrations, recovery on crash) — the developer is fixing. Then merge (regenerate INDEX on conflict), test, push. UPD-1 stays [~] until a dry-run `plan` against lpdan/productxmachina/minespel (TD-041).
- The user did NOT approve branch protection on main yet.
- A safety check-in (send_later) fires ~07:27Z for PR #3.

## Next steps
1. UPD-1 fixes → merge → push → PR #3 CI.
2. Act on the PR #3 review comment per the pr-steward skill (fix only blockers/failed gate; cap 3).
3. Ask the user about branch protection once the steward has proven itself; offer the downstream dry-run.

## Watch out
- Only `gh api` REST works. Never merge PR #3 or push main.
- Hooks block: `Review:` lines in commit messages; Bash commands mentioning the reviewer env variable (use Read/Grep); forced pushes while a steward loop is active.

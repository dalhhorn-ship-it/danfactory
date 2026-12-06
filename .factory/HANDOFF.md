# Handoff — 2026-12-06 — live PR #3 open; ROAD-1, UPD-1, PR-1 fixes in flight (branch claude/sleepy-bardeen-3khrl7)

## Task
User (PM, Max personal plan; plain language, one recommendation) asked for template features after comparing danfactory with Anthropic's Claude Ship. All five PRDs are approved: PR-1 PR steward, UX-1 design step, NAME-1 working name, ROAD-1 roadmap choice points, UPD-1 template update + changelog.

## State
- Merged on the branch: NAME-1 (done), UX-1 (slices 1-4,6; slice 5 deferred TD-027), PR-1 slices 1-4 (79a27f9). Suite green at 9af0e7b.
- LIVE TEST: real PR https://github.com/dalhhorn-ship-it/danfactory/pull/3 (branch → main), approved by the user as a test, NOT to be merged by us. This session subscribed to its activity. Title/body fixed by hand (pr.py open used the branch slug and no attribution footer).
- In flight:
  - developer (main checkout): PR-1 slice 4 review fixes + live findings (title, footer, attempts reset, park per sha, review-stale not counted as gate failure, force-push guard targets/abbrevs, SCOPE_RE, `pr.py comment`).
  - developer (worktree, branch road-1-choicepoints from 9af0e7b): ROAD-1.
  - developer (worktree, branch upd-1-template-update from 9af0e7b): UPD-1 slices 1-3 (apply stays unproven until a dry-run `plan` against real downstream repos).
- User did NOT approve branch protection on main (ask again later, after the steward is proven).

## Next steps
1. Each report → `reviewer` → fix → merge into the branch (regenerate docs/INDEX.md on conflict; TD ids: check for collisions) → tests + check.sh → push (PR #3 updates; follow the pr-steward skill on PR events: `pr.py check`, fix only gate failures/blockers, cap 3, never merge).
2. After pushes: `python3 scripts/pr.py review` for the independent review on PR #3 (costs a little from the Max plan via claude -p).
3. UPD-1: dry-run `update.py plan` against lpdan / productxmachina / minespel (add_repo read) before trusting apply.
4. Older branches (MISSION-1..5, PUSH-1) still wait for the user's go.

## Watch out
- Only `gh api` REST works. Never merge PR #3 or push main.
- Hooks block: `Review:` lines in commit messages; any Bash command mentioning the reviewer env variable (use Read/Grep tools); forced pushes while a steward loop is active.

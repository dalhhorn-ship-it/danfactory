# Handoff — 2026-11-30 — PUSH-1 push-time dashboard + debt nudge (branch claude/friendly-euler-6cksk8)

## Task
User (PM, not technical on infra: plain Dutch, one recommendation) noticed agents don't consistently log tech debt or republish the dashboard. Agreed fix: PostToolUse hook on successful `git push` → rebuild dashboard, tell agent to republish to `integrations.dashboard_url`, give the link in one line, and a "Debt:" line (TD ids or none).
PRD docs/specs/push-dashboard-and-debt-nudge.md approved 2026-11-30 ("ok approved"); backlog PUSH-1 `[~]`.

## State
- Commits: caa963f (draft PRD), b9cb5a1 (approval + spike result).
- Spike done: fresh-session first republish is refused but live source is saved to a file, not context (~500 tokens). Cadence = every push.
- `developer` agent building the hook + tests (.factory/tests/test_push_dashboard.py) + docs; commits but does not push.

## Next steps
1. Review the developer's commit (reviewer agent), run metrics test + check.sh, push the branch.
2. After the push: republish dashboard, give link + Debt line (dogfood the hook).
3. Earlier work (MISSION-1..5 on claude/friendly-mccarthy-41do0k) still waits for the user's go to promote to main.

## Watch out
- Only move main after a gate PASS on that sha and the user's go. Tests copy repos via tracked files (never cp -r).
- Never bulk-delete /tmp. After test runs: `git remote -v` shows origin; `git checkout HEAD -- metrics/history.jsonl` before commits.

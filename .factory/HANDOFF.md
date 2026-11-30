# Handoff — 2026-11-30 — PUSH-1 done, on main (branch claude/friendly-euler-6cksk8)

## Task
User (PM, not technical on infra: plain Dutch, one recommendation) noticed agents don't consistently log tech debt or republish the dashboard. Agreed fix: PostToolUse hook on successful `git push` → rebuild dashboard, tell agent to republish to `integrations.dashboard_url`, give the link in one line, and a "Debt:" line (TD ids or none).
PRD docs/specs/push-dashboard-and-debt-nudge.md approved 2026-11-30 ("ok approved"); backlog PUSH-1 `[~]`.

## State
- Commits:## State
- main = b94564b (gate PASS, user said "push to main"). PUSH-1 `[x]`: hook .claude/hooks/push_dashboard.py, tests .factory/tests/test_push_dashboard.py, review fixes in b94564b.
- Open debt: TD-023, TD-024, TD-025, TD-026 (push hook 1.5 s build timeout). Gate warns size-growth (product code +30% in 16 days).

## Next steps
1. Nothing in flight. Watch whether agents follow the push nudge (link + Debt line); if not, consider an eval rule.

 move main after a gate PASS on that sha and the user's go. Tests copy repos via tracked files (never cp -r).
- Never bulk-delete /tmp. After test runs: `git remote -v` shows origin; `git checkout HEAD -- metrics/history.jsonl` before commits.

# Policy: PR steward (open the PR, independent review, separation of duties)

> PRD: docs/specs/pr-steward.md. Limits and reasons: docs/decisions/0013-pr-steward-limits.md. Built so far: slices 1-4. The approval hint (5) and metrics (6) are not built.

## Commands (`python3 scripts/pr.py`, stdlib, all GitHub calls are REST via `gh api` through one wrapper in `scripts/pr_gh.py`)
- `open`: after the push. Reuses an open PR for the branch, else one POST to `pulls` (ready for review, not draft). Body: PRD link, backlog ID (`Refs:` trailers), last recorded gate verdict for HEAD, reviewer line; a repo PR template keeps its headings and gets them filled. No gh or no login: prints the manual step, exit 0.
- `review`: the independent pass. It reuses the runner's reviewer (`runner_attempt.run_review`: fresh detached checkout, read-only tools, `claude -p`, nonce verdict line) with a PR prompt holding only the PRD and the diff `base...head`. The cost goes to `metrics/runner.jsonl` (shared daily budget). It posts ONE PR comment: findings tagged `blocker` / `should-fix` / `nit` (exactly one each), verdict `ship` or `fix-first` (any blocker means fix-first), the footer, and the marker line `factory-review: <verdict> sha=<head sha>`. No valid verdict from the model: nothing is posted.
- `check [--number N] [--comment TEXT]`: one-shot report of the PR's gate and review state plus one line `steward: action=<a> (<why>); fix attempts k/cap`. Report only; `--number` is needed to see a merged or closed PR, `--comment` classifies an incoming comment.
- `steward-state N [--record gate-failed|blocker|conflict] [--stop] [--cap C]`: local fix-attempt count in `metrics/pr-steward.json` (git-ignored). `park N --reason TEXT`: ONE `Parked: <reason>; needs you` comment (plus footer) per PR head sha.
- `protect [--apply]`: prints the branch-protection payload for the base branch (PR required, `gate` required, no force-push or deletion, admins not enforced, no approving review needed) and a plain-language checklist. `--apply` sends the PUT; run it only after the user confirms.

## Steward loop (slice 4; skill `.claude/skills/pr-steward/SKILL.md`)
In cloud sessions the agent calls `subscribe_pr_activity` after `pr open`; comments, reviews and CI results arrive as turns (no polling). The loop is agent behaviour; `scripts/pr_steward.py` keeps it deterministic. On each event `pr check` recommends one action:
- `fix`: the `gate` check-run failed, the PR is conflicted (`mergeable_state` dirty), or the reviewer's newest comment at the head has a `blocker`, and attempts < cap. Fix on the same branch with tests, plain `git push`, one reply. Should-fix and nit findings are NOT fixed: they are listed for the user (`ignore`).
- `park`: same triggers at attempts >= cap (`factory.json` `pr.steward_max_attempts`, default 3, ADR 0013): no push, one park note.
- `reply-scope`: a comment matching the scope keywords (`pr_steward.SCOPE_RE`, crude on purpose) gets no code, a "PRD revision needed" reply.
- `stop`: merged or closed: `unsubscribe_pr_activity`, `steward-state --stop`.
Guardrails in code: `.claude/hooks/_stewardguard.py` (called from `guard_bash_policy.py`) blocks forced pushes (`--force`, `-f`, `--force-with-lease`, `--mirror`, `--delete`, `+refspec`) while the state file marks a loop active on the current branch; `pr_gh` has no approve or merge call (a test asserts it). Limit: the force-push guard only knows loops started with `steward-state --record`.

## Separation of duties
- Builder and steward never write their own verdict. `.claude/hooks/_reviewguard.py` (called from `guard_bash_policy.py`) blocks `git commit` messages with a `Review:` line (-m, -F file, heredoc) and `gh api` calls whose body holds `factory-review:` (inline, `--input`/`-F @file`, heredoc), unless the process has `FACTORY_REVIEWER=1`, and blocks any command that mentions that variable (there is no `review-post` subcommand: posting is internal to `pr.py review`). Also covered: `--trailer`, `--input=` and `-F=` forms. `pr.py` sets it only for its own reviewer subprocess (`env_extra` of `call_claude`) and for the posting call.
- Gate: on `pull_request` events the `review` check ignores trailers and reads the newest `factory-review:` PR comment from the posting identity or an OWNER/MEMBER (`scripts/pr_gh.py`; only the CLI entry point reads the CI event and passes it to `run_gate`): ship at the PR head sha passes, none is `review-missing`, another sha is `review-stale`, fix-first is `review-fix-first`. Mode follows `factory.json gate.review` (the template stays advisory: missing and stale only warn). See docs/policies/merge-gate.md.

In CI the job token cannot see the posting identity, so only OWNER/MEMBER markers count there: the reviewer must post as the repo owner or an org member, not an outside collaborator or bot. Because the hook blocks any Bash command that mentions the reviewer variable, read files that name it with the Read/Grep tools, not `grep`/`cat` in Bash.

## Honest limits
One GitHub identity, one machine. The env marker is visible, not unforgeable: a session that edits hooks, sets the variable for a child process, or posts through code the hook cannot read (a script it wrote) can still forge a verdict, and the same identity can post a marker line (TD-031). PRs from forks: the head owner comes from the branch's remote, else a fork PR may not be found. Hooks and branch rules make that hard and visible; the user's merge click is the final control. True independence needs a second identity or a CI reviewer with a paid key (non-goal, ADR 0013). No hook-block counter exists yet (TD-030).

## Never
Merge, approve, force-push, or skip tests. `_gitmission.py` keeps blocking `gh pr merge` during a mission.

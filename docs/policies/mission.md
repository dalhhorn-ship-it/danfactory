# Policy: Mission autopilot

> One approved brief lets the agent build several features without asking again, inside a fenced scope, until it is done or a cap is hit. Design: docs/decisions/0012-mission-autopilot.md. PRD: docs/specs/mission-autopilot.md.

## What a mission changes
Normal work needs the user's approval of every PRD (docs/policies/prd-approval.md). A mission replaces that, for in-scope PRDs only, with one approval of a brief: the user's quoted "go". Pushing or merging to main or production stays the user's alone. With no mission, or after it ends, nothing differs from normal work.

## The brief
The main agent posts it in chat, then stops and waits. Plain words, short:
1. **Request**: one or two lines.
2. **Plan of attack**, as phases with the agent that does each: PM writes PRDs, architect designs, test-writer writes acceptance tests, developers build in parallel slices, reviewer and gate on each merge, karen and jenny at the end, morning report.
3. **Scope in** and **scope out**: what may and may not be built.
4. **Feature cap**: at most N features (default 5). "PM decides features" is fine inside the scope. N counts new PRDs **and carried-over ones**: approval "by mission <old>" ends with that mission, so unfinished work from it needs a `<newslug>-*` PRD that uses a slot. List carry-overs by name in the brief.
5. **Caps**: budget in USD, hours, continuations (defaults 15, 10, 40). The agent never raises them.
6. Last line: `Reply go to start.`

Only a clear yes to the brief starts it ("go", "ok", "yes", "approve", "build it"; not "looks good"). Then run `python3 scripts/mission.py start <slug> --go "<user words>" ...` and commit the file.

The go must be typed by the user **in the session that runs `mission.py start`**. A handoff note (.factory/HANDOFF.md) may carry the brief, never the go: a go copied from a note is unverified approval, and `start` is rightly blocked. If the brief was approved in an earlier session, re-post it and wait for a fresh go.

## Rules
- The mission file `docs/missions/<slug>.md` records the go, date, scope, caps and milestone. Its header is frozen from the first commit, except `status`. To change scope or caps, start a new mission with a new go.
- The work list is the backlog milestone named in the header. PRDs are named `<slug>-<feature>`, linked from an item in that milestone, and marked `Status: approved · <date> · by mission <slug>`. Only the first N (feature cap) count.
- A PRD outside scope is not approved. Mark its item `[!] ... parked: out of scope` and carry on.
- Never stop to ask. Write each assumption in the PRD and in the mission's Decision log. Park blocked items `[!]` with a note.
- The user ends a mission any time by setting `status: stopped`.
- A mission also ends when a cap is hit or when every item is `[x]`, `[!]` or `[-]`.
- **Before it stops, leave no pending acceptance tests.** Every test under `tests/acceptance/` that is not admitted fails the next mission's every `slices.py land` with `test-not-admitted`. Admit each one (`acceptance.py admit <slug>`) or retire it (delete it, with an `Acceptance-Change:` commit), and list any leftovers in the morning report. Check with `python3 scripts/acceptance.py run --json` (ids missing from `admitted`).
- **Wait in the foreground, not by ending the turn.** Each ended turn spends a continuation even when nothing happened (homebrain: ~15 of 60 went on no-op waits). To wait for a subagent or a landing, use one bounded loop on a git or file condition, e.g. `timeout 570 bash -c 'until git rev-parse -q --verify refs/heads/slice/x >/dev/null; do sleep 15; done'`, then carry on.

## Checks
`python3 scripts/mission.py status` shows validity, caps used, the next item and parked items. The write guard and the gate check `prd` use the same rules (`.claude/hooks/_mission.py`); the gate judges a commit against the mission as it was at the commit time.

An invalid mission (header changed since the first commit, no real go, no `started_at`, not committed) is treated as stopped: the Stop hook lets the agent stop and says why. Caps always come from the first-commit header. `slices.py land` refuses protected `--into` branches (main, master, production, base) while a mission is active, and always without `--allow-protected`; `--gate-cmd` only works with `SLICES_TEST_GATE=1`.

## Honest limits
- `slices.py land --gate-cmd` needs `SLICES_TEST_GATE=1`, which an agent can set itself: a speed bump, not a lock. The real gate still runs on the promotion PR in CI.
- The go quote is written and committed by the agent. Validation proves the header is frozen after the first commit, not that the user said it. Check the go words in the morning report against the chat.
- Commit times can be set by the committer, so the gate's historical window check makes misuse visible, not impossible.
- `.factory/mission-state.json` is tracked and editable. The counters are monotonic only against the committed copy (HEAD): lowering a value in the working copy does not help, but a committed reset, or values never committed, are not seen.
- Branch safety reads command text only. `git symbolic-ref` and `update-ref` are blocked by name only; scripts, aliases and `gh api` are not seen. The real protection is GitHub branch protection plus credential scoping.

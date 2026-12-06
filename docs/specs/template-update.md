# PRD: Template update and changelog

> Status: approved · 2026-12-06 · by user in chat · Owner: product-manager · Backlog: Unplanned / UPD-1

## Problem
Downstream projects (lpdan, productxmachina, minespel) are made from this template and then drift. When the template gains a capability (packs, gates, mission mode) there is no overview of what is new and no safe way to pull it in. The only precedent is a manual port (docs/specs/upstream-from-lpdan-2026-11.md). The user asked (2026-12-06) for a change log plus an easy "run an update".

## Goal and success measure
Any downstream project can see what is new upstream in plain language and adopt it in one reviewed branch, without losing its own files. Traces to GOAL.md reuse of the template across projects. Measure: a project made from an older template ref reaches the latest in one `update apply` plus one PR, with zero overwritten project edits.

## Users and user stories
- As the template owner, I want a changelog entry per capability so that I can see and tell what changed.
- As a project owner, I want to know "N new capabilities since your version" so that I decide when to update.
- As a project owner, I want a dry-run plan so that I see conflicts before anything changes.
- As a project owner, I want the update on its own branch with tests run so that main is never at risk.

## Scope
Slices, smallest valuable first. Reuse: factory.json `template`, scripts/template_ref.py, scripts/obs/tplfiles.py and .factory/template-files.txt (hash unchanged = upstream's, edited = project's), and the fetch logic in scripts/pack.py (`fetch_files`, `cmd_add`).

1. **Changelog + version (S).** CHANGELOG.md at the template root, Keep a Changelog style, plain language, one entry per capability with backlog ID / PRD / ADR links and an "Upgrade notes" line when a project must act. One semver in `factory.json` `template.version` (recommended over a VERSION file: one place, already read by tooling), bumped on release. In template mode a `check.sh`/gate check fails when a product change has no changelog entry (docs-only and test-only exempt).
2. **`python3 scripts/update.py` (M-L).**
   - `status`: current ref/version vs latest upstream, plus the changelog entries since then.
   - `plan` (dry run), per file: unchanged template file -> update; locally edited -> conflict with diff and 3-way merge proposal; new upstream file -> add; removed upstream -> propose delete. Project-owned files are never touched; GOAL, BACKLOG, specs and project docs are never overwritten. Installed packs' files are included.
   - `apply`: on new branch `template-update-<version>`; applies safe updates; writes conflicts as merge markers plus a list; refreshes template-files.txt hashes and template.ref/version; runs optional per-version migrations (e.g. new factory.json keys with defaults); runs tests and check.sh; commits. Never pushes or merges to main.
3. **`update` skill + SessionStart hint (S).** Skill walks status -> plan -> apply with the user. The hint "template update available: vX -> vY, run the update skill" shows at most once a day, from cached state, silent offline. No CLAUDE.md addition (paid every turn).
4. **Dashboard line (S, deferred).** "Template: vX (latest vY, N new capabilities)".

## Non-goals
- Updating without a branch; pushing or merging.
- Auto-merging customisations when ambiguous (conflicts are listed for the user/agent).
- Updating non-danfactory repos.
- Rewriting history or changing how packs are chosen.

## Acceptance criteria
Offline, using a local stand-in remote as in test_new_project_smoke / test_pack.
1. Given a template change that adds a product file, when the check runs in template mode without a CHANGELOG.md entry, then it fails and names the missing entry; with an entry, or for a docs-only change, it passes.
2. Given CHANGELOG.md, when `status` runs in a project at an older version, then it prints current vs latest and only the entries newer than the project's version.
3. Given a project with one unedited, one edited, one project-owned file, and upstream added one and removed one, when `plan` runs, then it lists update, conflict, untouched, add and propose-delete respectively, and changes no file.
4. Given the same project, when `apply` runs, then it is on branch `template-update-<version>`, safe files are updated, the conflict is marked and listed, template-files.txt hashes and template.ref/version are updated, and tests and check.sh were run.
5. Given GOAL.md, BACKLOG.md and docs/specs edited locally, when `apply` runs, then they are byte-identical afterwards.
6. Given an installed pack, when `apply` runs, then the pack's upstream files are updated under the same rules.
7. Given a migration for the target version, when `apply` runs, then it runs once; a second `apply` does nothing (idempotent).
8. Given the remote is unreachable, when `status` runs or a session starts, then it reports "offline" or stays silent, and nothing breaks.
9. Given a dirty working tree, when `apply` runs, then it refuses with a clear message.

## UX / behaviour notes
Output is one line when nothing is to do, and a short table otherwise. Conflicts end with a "next step" line. Hooks are updated as files like any other; the skill tells the user to restart the session after applying (hooks changed mid-session). A project with an empty `template.ref` (e.g. this repo's own) is told to pass `--ref`, see template_ref.py.

## Risks and assumptions
- Riskiest: heavily customised files (CLAUDE.md, settings.json, AGENT-ROUTING) conflict on every update. Test early by running `plan` against the three real downstream repos before building `apply`; if conflicts dominate, add section-level merge for those files as a later slice.
- Network in cloud sessions: git fetch of the public repo may be blocked; fall back to `--source <path>`.
- Assumption: blob hashes in template-files.txt are recorded at creation; older projects without it fall back to comparing against the recorded ref.
- Hooks changing mid-session: mitigated by the restart note.

## Effort and sequencing
S (1) -> M-L (2) -> S (3) -> S (4). Slice 1 first: it makes the history exist and is useful alone. Slice 2 is the riskiest and carries the value; ship `status` and `plan` before `apply`. Lane: value, with slice 1 a technical foundation.

## Open questions
1. Version home: `factory.json template.version` (recommended) or a VERSION file?
2. Hint frequency and source: once a day from a cached `git ls-remote` (recommended) or only when the user runs `status`?
3. Retroactive entries: write the changelog from the git history back to the first release (recommended, coarse, one entry per milestone) or start from today?

## Decisions (user, 2026-12-06)
Approved via the question dialog in chat. Open questions not answered separately, so the recommendations stand as defaults:
1. The template version lives in `factory.json` `template.version`.
2. The update hint uses a cached `git ls-remote`, at most once a day, offline-safe.
3. The changelog is written retroactively, coarse, one entry per milestone from git history.

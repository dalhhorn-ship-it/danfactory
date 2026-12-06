# Policy: template maintenance

> How a checkout is recognised as the template itself, and how learnings flow back from projects into it.

## Template mode

A checkout whose git `origin` is `template.source_repo` in factory.json (`dalhhorn-ship-it/danfactory`) is the template itself. There the session-start hook says "TEMPLATE repo" instead of suggesting brainstorm, the dashboard shows "Template maintenance" (open tech debt, then open Unplanned backlog items) instead of phase and progress, and `python3 scripts/metrics.py test` runs `.factory/tests` (`commands.test` stays empty so projects are unaffected). Any other origin, no remote or no git means project mode. Detection reads local git config only (helper `template_mode()` in .claude/hooks/_common.py). If you rename or move the template repo, update `template.source_repo`. A plain `git clone` of the template keeps its origin and so counts as the template until you change the remote.

## Feeding learnings back

`retro` tags learnings that apply to every project with `[upstream]`. From the project, run `python3 scripts/upstream_learnings.py --template ../danfactory`: it appends unsent entries to the template's LEARNINGS.md, marks them `[upstreamed]`, and lists which shared docs (tree, routing, paths) differ, for you to port. Then open a PR in the template and bump the tree version. New projects then start from the improved tree.

## Releasing: version and changelog (UPD-1)

PRD: docs/specs/template-update.md. The template version is one semver in `factory.json` `template.version`; CHANGELOG.md (Keep a Changelog style, plain user-facing language) says what changed.
- **Every product change** (anything the `prd` gate counts as product: scripts, hooks, agents, skills, settings, CLAUDE.md) adds an entry under `## [Unreleased]`: one line per capability, bold title with the backlog ID, links to the PRD or ADR, and an "Upgrade notes" sentence when a project must act. Docs-only and test-only changes need none. The gate check `changelog` (template repo only) warns with `changelog-missing`; set `gate.changelog` to `required` to make it fail.
- **Release:** rename `[Unreleased]` to `[X.Y.Z] - date`, add a new empty `[Unreleased]`, bump `template.version` in the same commit. New capability: minor. Fix: patch. A change projects must act on (rename, removed behaviour): major.
- **Migrations:** if a version needs more than file updates (a renamed factory.json key, a moved file), add `scripts/migrations/X.Y.Z.py` (stdlib, runs with the project root as cwd, must be idempotent). `update.py apply` runs it once for projects crossing that version and records it in `template.migrated`. New factory.json keys need no migration: `apply` adds missing keys with the template's defaults (never overwrites).
- **Downstream:** `python3 scripts/update.py status|plan|apply` and the `update` skill; a session hint says once a day when a newer version exists (cache `metrics/template-update.json`, git-ignored). `bootstrap.sh` keeps the template's changelog as `docs/TEMPLATE-CHANGELOG.md`.

# Changelog

All notable changes to the danfactory template. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [semver](https://semver.org/): a new capability bumps the minor number, a fix the patch number, a change that makes projects act (rename, removed behaviour) the major number.

Each entry is one capability in plain words, with its backlog ID and links. "Upgrade notes" say when a project must do something. A project pulls these in with the `update` skill (`python3 scripts/update.py status`). How to release: [docs/policies/template-maintenance.md](docs/policies/template-maintenance.md). Versions up to 1.0.0 were written afterwards from the git history, one entry per milestone or feature group, so they are coarse.

## [Unreleased]

### Fixed
- **Template update, found by a real dry run (UPD-1).** When `template.ref` is empty the update now finds the starting template commit itself instead of reporting every file as a conflict; the command it prints for `apply` keeps `--ref`/`--source`; a folder without `factory.json` is refused with a pointer to the adopt-existing path; the list of project-owned files no longer shows files you do not have; a missing version reads "unknown" everywhere.

## [1.1.0] - 2026-12-06

### Added
- **Template changelog, version and update command (UPD-1).** This file, a single version in `factory.json` (`template.version`), and `python3 scripts/update.py status|plan|apply` that brings a project up to the latest template on its own branch without touching its own files. The `update` skill walks you through it and a once-a-day session hint says when a newer version exists. [PRD](docs/specs/template-update.md). Upgrade notes: after the first update, restart the session (hooks changed); set `template.ref` first if it is empty (`update.py status --ref <sha>`).
- **Working project name (NAME-1).** The dashboard and agents use a working name taken from your first answer or the PRD; the dashboard never says "Untitled". [PRD](docs/specs/project-working-name.md).
- **UX/UI design step (UX-1).** A `ux-ui-designer` agent, a `UI impact` field in every PRD, a clickable mock kept as a private artifact, and a mock approval gate for major UI changes. [PRD](docs/specs/ux-design-step.md), [policy](docs/policies/mock-approval.md).
- **PR steward (PR-1, slices 1 to 4).** `python3 scripts/pr.py` opens the pull request after a push, posts a severity-tagged independent review, and a steward loop fixes failing gates, comments and conflicts on the branch. It never merges or approves. [PRD](docs/specs/pr-steward.md), [ADR 0013](docs/decisions/0013-pr-steward-limits.md), [policy](docs/policies/pr-steward.md). The approval hint and metrics (slices 5 and 6) are not built yet.
- **Roadmap choice points (ROAD-1).** The product manager always proposes a sequenced list of next builds as `[?]` items that the roadmap marks "needs your yes". [PRD](docs/specs/roadmap-choicepoints.md).

### Fixed
- **CI runs again.** A step name in `.github/workflows/ci.yml` made the file invalid YAML, so every CI run since NEW-3 failed before any job started. Upgrade notes: projects made since NEW-3 should take this fix (the `update` command brings it). A test now guards workflow YAML.

## [1.0.0] - 2026-11-30

The state of the template when the changelog started: everything below was already in use by the first projects.

### Added
- **Project set-up (M0, SET-1 to SET-3).** Brainstorm, choose-path and build phases, the decision tree, the agent roster and routing, `factory.json` as the single configuration, token economy rules and short contexts. [Operating model](docs/OPERATING-MODEL.md).
- **PRD approval gate (ADR 0002).** No feature code without a PRD that you approved in chat. [Policy](docs/policies/prd-approval.md).
- **Dashboard observability (M1, OBS-0 to OBS-3).** Architecture, Traceability, Decisions, Gates, Docs health, Flow, Cost and Hotspots tabs. [PRD](docs/specs/dashboard-observability-tabs.md), [ADR 0004](docs/decisions/0004-dashboard-observability-design.md).
- **Dashboard roadmap, delivery and look (DASH-1 to DASH-4).** Global roadmap sequence and Next up, CI pass rate and release cadence, the IBM Carbon look, and timeline, Gantt and release views. [PRDs](docs/specs/dashboard-roadmap-v2.md).
- **Agent evals (M2, EVAL-1, EVAL-2, EVAL-4, EVAL-5).** A headless eval runner with deterministic graders, baselines, a budget cap, and eval views on the dashboard. [PRD](docs/specs/agent-eval-harness.md), [ADR 0006](docs/decisions/0006-agent-eval-harness.md), [policy](docs/policies/evals.md).
- **Gated autonomy (M3, AUTO-1 to AUTO-8).** One merge gate with reason codes (`python3 scripts/gate.py`), a locked acceptance suite, an issue ledger and finder, a fixer loop with rework caps, a release train, parallel fixers and learning from gate rejections. [PRD](docs/specs/gated-autonomy.md), [ADRs 0007 to 0010](docs/decisions/0007-merge-gate-and-acceptance-suite.md). Autonomy is an optional pack since 1.0.0 (see SIZE-2).
- **Mission autopilot (M4, MISSION-1 to MISSION-5).** One approved brief lets the agent build overnight with budget and time caps, branch safety (no push to main), a morning report, and parallel build slices. [PRD](docs/specs/mission-autopilot.md), [ADR 0012](docs/decisions/0012-mission-autopilot.md), [policy](docs/policies/mission.md).
- **Security hardening (SEC-1 to SEC-7, GRD-1, GRD-2).** Deploy credential scoping, secret file denial, pinned skills and tools, a PRD write guard for product code, and fewer ways to bypass it. [PRD](docs/specs/security-hardening-audit-1.md), [policy](docs/policies/security.md).
- **Auto-compact handoff loop (PROC-1) and push-time dashboard (PUSH-1).** Handoff, compaction and continue without `/clear`; the dashboard is rebuilt on a successful push with a tech debt nudge. [PRD](docs/specs/auto-compact-handoff-loop.md), [PRD](docs/specs/push-dashboard-and-debt-nudge.md).
- **Template mode and new-project readiness (TPL-1, NEW-1 to NEW-3, UPS-1).** The template recognises itself, new projects record which template commit they came from, template-owned files are not project noise, and CI runs a new-project smoke test. [PRD](docs/specs/template-mode.md), [PRD](docs/specs/new-project-readiness.md).
- **Size and docs discipline (SIZE-1 to SIZE-3, DOCS-1, FAST-1, FAST-2, GATE-2).** Size budgets and alerts, autonomy as an optional pack (`python3 scripts/pack.py add autonomy`), an index-first docs layout, faster and steadier checks, and a quieter gate. [PRD](docs/specs/size-monitoring.md), [ADR 0011](docs/decisions/0011-autonomy-pack-and-file-splits.md), [PRD](docs/specs/docs-index-first.md).

### Upgrade notes
- Projects created before 1.0.0 have no `template.version`: `update.py` treats them as older than every release.

# Operating model

> How this project is built: chosen path(s), rigor, agents, practices, gates, budgets. Written by the `choose-path` skill; revised by `retro`.

## Path and rigor
_Primary path, secondary paths, rigor level (L0–L3) and why — link the ADR._

## Agents and skills
_Roster and verification ladder from docs/operating-model/AGENT-ROUTING.md; list overrides here._

| When | Use |
|---|---|
| _e.g. reading >350-line files_ | _bulk-reader subagent_ |

## Design system
Design system: docs/design-system/ | <other path or URL> | none  _(default docs/design-system/; empty or missing counts as none)_

## Practices and habits
- _e.g. TDD for domain logic; one vertical slice per PR; docs-sync at end of each task_
- After every completed slice, before the dashboard refresh: `product-manager` re-proposes the build sequence (reorders open items in docs/BACKLOG.md, updates the milestone's `> Sequence:` line), then `python3 scripts/dashboard.py` and republish the dashboard to the same URL. Default on; remove this line to opt out.

## Policies
_Which of docs/policies/* apply and any project-specific overrides._

## Commands
_Mirror of factory.json commands with notes (test, test_affected, coverage, lint, build, deploy)._

## Quality gates
- [ ] _gate_

## Deploy
_None, or: provider, product, git route (A dashboard Git integration / B GitHub Actions), production branch, URL, rollback._

## Budgets
_Overrides of factory.json budgets and why._

## Deviations from path defaults
_What we changed from the path playbook and why._

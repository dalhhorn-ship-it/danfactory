---
name: update
description: Bring this project up to the latest danfactory template (new agents, hooks, gates, policies) safely. Use when the user says "update the template", "what is new upstream", "run the update", or after the session start line "template update available". Walks status, plan, then apply on its own branch only after the user's yes, then opens a PR. Never pushes or merges.
---

# Update: pull the latest template into this project

Tool: `scripts/update.py` (PRD docs/specs/template-update.md, rules in docs/policies/template-maintenance.md). Project-owned files (GOAL, BACKLOG, specs, decisions, missions, design, issues, metrics, OPERATING-MODEL, factory.json) are never overwritten. In the template repo itself it does nothing.

## Steps
1. **Status.** Run `python3 scripts/update.py status`. Tell the user in plain words: your version, the latest, and the new capabilities since (the changelog lines it prints). "offline" means the template is unreachable: say so and stop (a local checkout works too: `--source <path>`). If `template.ref` is empty, `plan` and `apply` look the commit up themselves and print "template.ref was empty; resolved to <sha> (<how>)"; check that line looks right, or pass `--ref <sha>` to override. No `factory.json` means this is not a danfactory project: stop and use the adopt-existing path.
2. **Plan.** Run `python3 scripts/update.py plan` (a dry run; changes nothing). Note the full target sha it prints and any migrations it lists (scripts that will run once). Summarise for the user: how many files update cleanly, which new files arrive, which files they edited that upstream also changed (conflicts, with the merge proposal result), and which were removed upstream. Use `plan --diff` to show a conflict. Many conflicts in CLAUDE.md, settings.json or AGENT-ROUTING are normal for a customised project.
3. **Ask.** Show that summary and ask: "Apply this on a new branch `template-update-<version>`?" Stop and wait. No yes, no apply.
4. **Apply.** On a clean working tree run the `python3 scripts/update.py apply ...` command the plan prints at its end (it carries `--ref`, `--source` and `--to`) so exactly the plan you showed is applied (add `--prune` only if the user wants unedited, upstream-removed files deleted). It creates the branch, applies safe updates, writes merge markers for conflicts, refreshes `.factory/template-files.txt`, `template.ref` and `template.version`, runs migrations, the tests and `scripts/check.sh`, and commits. A dirty tree is refused: commit or park the work first.
5. **Conflicts.** Resolve each listed `CONFLICT` file on the branch (keep the project's intent, take upstream's new behaviour), re-run `python3 scripts/metrics.py test`, commit.
6. **PR.** Push the branch (the user's go) and run `python3 scripts/pr.py open`. Tell the user to restart the session afterwards: hooks and settings may have changed mid-session.

## Never
Apply without the user's yes, push or merge to main, overwrite a project-owned file by hand, delete the conflict markers without reading them, or skip the tests.

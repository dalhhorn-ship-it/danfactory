# PRD: Template tooling fixes from homebrain

> Status: approved · 2026-11-29 · by user in chat · Owner: product-manager · Backlog: Unplanned / UPS-2

## Problem
Homebrain (a real project built with this template, ref a071ccff) hit five tooling gaps. Projects whose tests run on Vitest or another JUnit runner cannot admit acceptance tests, so every slice landing fails with `test-not-admitted`. Leftover unadmitted tests from one mission failed every landing in the next (about 20 min lost). When an approved PRD changes behaviour, there is no clean way to retire a locked test. A failing land shows only the last 8 gate lines. Cross-cutting work with no slice row has no landing path. Landing also reruns the 110–150 s template self-test suite every time.

## Goal and success measure
Serves the GOAL.md quality-gate outcome: a project on any test runner lands slices without manual workarounds. Success: a replay of the homebrain flow needs no hand edits to the manifest and no ad-hoc landing.

## Users and user stories
- As a project owner on Vitest, I want admit to see my tests so that landings pass the gate.
- As a PM, I want leftover pending tests shown at mission end so the next mission doesn't start broken.
- As the main agent, I want a sanctioned landing path for work with no slice row.

## Scope
Features A to E and G to I, each its own slice (below). F is a non-goal.

**G (urgent, a bug fix).** `.github/workflows/ci.yml` line 25 has an unquoted `: ` in a step name, so GitHub can't parse the file and every Actions run fails at once with no jobs. That restores the CI from NEW-3, so it could go ahead as a bug fix before the rest of this PRD.

## Non-goals
- F (landing fast path in project mode, homebrain TD-019): needs design first (which smoke subset, how CI covers the rest, how to avoid hiding template breakage). Proposed as a separate later item after a short design note.
- Changing mission approval rules.
- Changes under `.claude/hooks` beyond what A to E need.
- `--reference-dir` for non-Python runners: stays a documented pattern (docs/policies/merge-gate.md).

## Acceptance criteria
**A. Admit/map read JUnit runners**
1. Given `acceptance.command` is set and the runner emits JUnit, when `admit` runs, then test ids under `<slug>/` from the JUnit output are admitted, not "nothing to admit".
2. Given test names `c3: x`, `c3_x`, `test_c3_x`, or `a > b > c3: x`, when mapped, then each resolves to criterion 3 (describe prefix stripped).
3. Given admit, when it runs, then the suite runs once (the "before" run is reused).
4. Given no `acceptance.command`, when scanning, then the static Python scan behaves exactly as today.

**B. `supersede`**
5. Given an admitted id and an existing PRD, when `supersede <id> --prd <slug> --reason T` runs, then the id leaves `admitted`, `superseded[id]` holds `{prd, reason, date, sha, was}`, and the id is gone from `metrics/acceptance-baseline.json`.
6. Given an unknown id, a missing PRD, or an empty reason, when run, then it exits non-zero and changes nothing.
7. Given success, then the output tells the user to commit with `Acceptance-Change: <slug>`.

**C. Pending tests at mission end**
8. Given tests exist in the suite but are not admitted, when `mission_report.py` or `mission.py status` runs, then a "Pending acceptance tests" section lists their ids.
9. Given none are pending, then the section is absent or says "none".

**D. Land failure output**
10. Given the gate fails, when `slices.py land` reports, then it prints every verdict line whose check failed, with its reason code, not only the last 8 lines.

**E. `land --main-agent`**
11. Given no slice row, when `land --main-agent` runs, then the ownership check is skipped and rebase, index regen, gate and ff-only merge still run.
12. Given `--into` is a protected branch, when run with `--main-agent`, then it refuses.
13. Given a successful land, then the output includes `Landed-By: main-agent`.

**H. Trailers read from the whole body** (homebrain HC-21, its ADR 0006)
16. Given a commit with `Review: ship` or `Acceptance-Change: <slug>` on a body line, followed by a blank line and a final Co-Authored-By/Claude-Session paragraph, when gate.py runs, then the trailer counts (no `review-missing` / `protected-path`). The subject line never counts.
17. Given `Review: ship` in the body and `Review: fix-first` in the final trailer paragraph, then the final paragraph wins (fix-first).
18. Given a sha listed in factory.json `gate.protected_allow`, then only the protected-path check treats that commit as allowed.

**I. Bootstrapped CI runs only files that exist**
19. Given a project made with scripts/bootstrap.sh (which deletes .factory/tests/test_new_project_smoke.py, bootstrap.sh:79), when its CI runs, then the "New-project smoke" step is gone or skipped (e.g. `if: hashFiles('.factory/tests/test_new_project_smoke.py') != ''`), not a ModuleNotFoundError after the gate passes.
20. Given a bootstrapped copy, then a test checks that every file its workflow steps run exists.

**G. Workflows parse**
14. Given the step name on `.github/workflows/ci.yml` line 25 is quoted, when the file is parsed as YAML, then it loads, and GitHub runs the `ci` jobs.
15. Given any `.github/workflows/*.yml` that does not parse, when `bash scripts/check.sh` runs, then it fails and names the file and line. The check needs no PyYAML: use the standard library, or skip it with a note when PyYAML is missing.

## UX / behaviour notes
Output is plain text, as for the existing commands. `--main-agent` without a slice row is the escape hatch. Adding a row to the slice table (AGENT-ROUTING.md Parallel build step 6) stays the preferred path.

## Risks and assumptions
- Riskiest: JUnit name formats differ by runner. Assumption: the `cN` naming rule is enough; test with a Vitest fixture first.
- `--main-agent` could bypass review habits. Mitigation: it skips only ownership and is recorded.

## Effort and sequencing
Technical foundation, all in scripts/. Order: G and I first (XS each, CI is broken today in the template and in every new project), then A (M, unblocks everything), D (S), B (S), C (S), E (S). F is a later item (M or L, needs design).

## Open questions
1. Should `supersede` also delete the test file, or leave it for the PRD's slice?
2. Should `--main-agent` be refused while a mission is active?
3. Should pending tests (C) also block mission close, or only warn?
4. Is F a later backlog item (new ID), or dropped?

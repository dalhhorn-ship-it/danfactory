# PRD: Working project name, never "Untitled"

> Status: approved · 2026-12-06 · by user in chat · Owner: product-manager · Backlog: Unplanned / NAME-1

## Problem
The dashboard shows "Untitled project" (title "Untitled project status") whenever `project.name` is empty. The brainstorm skill fills it only at its last step (step 7), so it stays empty during brainstorm and whenever brainstorm is skipped (adopt-existing, mission, PRD written first). Seen on the user's own dashboard, 2026-12-06.

## Goal and success measure
Every project, template included, always has a sensible display name, set at the earliest moment. Success: no dashboard, summary or published artifact title contains "Untitled" in any phase.

## Users and user stories
- As a user starting a project, I want it named from my first answer or PRD so that the dashboard looks like mine at once.
- As a user, I want to rename it any time without being asked mid-build.

## Scope
1. Earliest naming: brainstorm (first answer) and product-manager (first PRD or GOAL.md) set `project.name` if empty and set `project.name_status: working`. The agent picks it; no question to the user.
2. Brainstorm's final step confirms or replaces the name with the user and sets `name_status: confirmed`.
3. Dashboard fallback chain, first hit wins: `project.name`, GOAL.md H1 (unless the template placeholder), first approved PRD title, prettified repo folder name. Template mode shows "danfactory (template)".
4. The artifact and page title follow the resolved name (`<name> status`; today built from `name` at dashboard.py:294 and the `<title>` at :356, so no separate change expected).
5. Offline tests for the chain.

## Non-goals
- Renaming the repo or folders.
- Asking the user for a name mid-build.
- Branding, logos, domain names.

## Acceptance criteria
1. Given empty `project.name` and a real GOAL.md H1, when the dashboard renders, then the name is that H1.
2. Given no usable H1 and an approved PRD, when it renders, then the name is the first approved PRD title.
3. Given none of those, when it renders, then the name is the prettified repo folder name, and "Untitled" appears nowhere in the output.
4. Given the template repo itself, when it renders, then it shows "danfactory (template)".
5. Given `project.name` is set, when it renders, then it wins over every fallback.
6. Given a resolved name N, when the page and artifact title are built, then both read "N status".
7. Given a new PRD or brainstorm answer and empty `project.name`, when the agent finishes that step, then `project.name` is set and `name_status` is `working`; a non-empty name is never overwritten without the user.
8. Given brainstorm ends, when the user confirms or changes the name, then `name_status` is `confirmed`.
9. All of the above are covered by offline tests that pass in `python3 scripts/metrics.py test`.

## UX / behaviour notes
Working names are short (1-3 words) and descriptive. A working name is shown plainly, with no "(working)" suffix on the dashboard. Whether the repo is the template is decided by existing template-mode detection.

## Risks and assumptions
- Riskiest: agents forget to set the name. The dashboard fallback chain is the safety net, so the user never sees "Untitled" even then.
- Assumption: the GOAL.md template placeholder H1 is detectable by a fixed string.

## Effort and sequencing
S. One slice: fallback chain and tests, then the skill and agent instruction edits. No dependencies.

## Open questions
- Should the working name be echoed once in chat when set ("Working name: X, change any time")? Recommendation: yes, one line, no question.

## Decisions (user, 2026-12-06)
Approved with "approved" in chat. Open question default: the agent mentions the working name once in chat, as one line, not a question.


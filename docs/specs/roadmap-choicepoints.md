# PRD: Proposed roadmap as choice points

> Status: approved · 2026-12-06 · by user in chat · Owner: product-manager · Backlog: Unplanned / ROAD-1

## Problem
The Roadmap tab already shows a build sequence (BACKLOG order, render_roadmap, dashboard-roadmap-v2). But the PM only writes the PRD's own slices; nothing makes it also propose the logical next builds, and proposed-but-undecided items look identical to agreed ones. The user cannot see what the factory suggests next versus what they have said yes to.

## Goal and success measure
The user sees at a glance the agreed plan and the PM's proposed follow-ups, and can say yes to each. Traces to GOAL.md visibility and human-gate outcomes. Success: after any PRD, the Roadmap shows at least the PRD's slices plus proposed next items, each visibly "needs your yes".

## Users and user stories
- As the user, I want the PM to always propose a sequenced list of next builds so I can steer without inventing the list.
- As the user, I want proposed items coloured as choice points so I never mistake a suggestion for a commitment.
- As the user, I want a proposed item to become agreed when I approve its PRD (or say so) so the roadmap stays truthful.

## Scope
1. Marker: checkbox state `[?]` = proposed. It is readable in markdown and ITEM_RE already captures any character; STATES gains `"?": "proposed"`. Each proposed item carries a one-line "why next" after a dash.
2. PM agent rule: whenever it writes or revises a PRD, and after brainstorm/GOAL, it also writes or updates the proposed items in BACKLOG order (PRD slices, then logical next features), within the right milestone.
3. Dashboard Roadmap: proposed items get a distinct colour plus the text label "choice point - needs your yes" and an icon or dashed border (not colour alone), legible in the Carbon theme (scripts/obs/theme.py). Agreed items keep their current style. A legend explains both.
4. Promotion: when a PRD is approved, or the user says so in chat, the `?` becomes a space (agreed). The approval policy and PM rule say so.
5. `dashboard.py --print` shows the count of choice points.
6. Offline tests.

## Non-goals
- Auto-approving anything; a `[?]` never counts as approval of its PRD.
- A separate roadmap file (BACKLOG.md stays the single source).
- Timelines, dates or estimates beyond existing S/M/L.
- Reordering logic beyond the existing BACKLOG order.

## Acceptance criteria
1. Given a BACKLOG item `- [?] X-1 Title - why next`, when parse_backlog runs, then its state is `proposed` and the other states are unchanged.
2. Given proposed and agreed items, when the Roadmap renders, then proposed items show the label "choice point - needs your yes" and a distinct non-colour cue, and agreed items render exactly as before.
3. Given the Carbon theme, when the Roadmap renders, then the proposed style uses theme tokens and keeps readable contrast (a test asserts no hard-coded colour outside the theme).
4. Given a legend, when the Roadmap renders with at least one proposed item, then the legend names "choice point" and "agreed".
5. Given proposed items exist, when `dashboard.py --print` runs, then the summary includes the choice-point count (and omits or shows 0 when none).
6. Given the PM writes or revises a PRD, when its instructions are followed, then BACKLOG gains or updates `[?]` items with a "why next" line in build order (checked by a docs/agent-text test).
7. Given a PRD is approved, when the item is promoted, then the `[?]` is replaced by `[ ]` and the card shows as agreed; proposed items do not count toward milestone progress percentages as done or as live scope. A test covers this.
8. All of the above pass offline via `python3 scripts/metrics.py test`.

## UX / behaviour notes
- Proposed items keep their PRD badge (draft) if one exists; most will have none yet.
- Empty state: no proposed items means no legend entry and no count line.
- The Roadmap tab text should stay short; no new tab.

## Risks and assumptions
- Riskiest: the PM will propose noisy, long lists. Mitigation: cap at about 5 proposed items per milestone, each with a "why next". Test by reading the first real output.
- Other parsers (evals_flow.parse_backlog, check.sh, board counts) may mishandle `[?]`; AC1 and 7 plus a grep of consumers cover this.
- Assumption: `[?]` is clearer than a `proposed` tag because the state is visible in the checkbox.

## Effort and sequencing
M. Slices: (a) marker and parser, plus the count in --print (S); (b) Roadmap colour, label, legend, Carbon (S); (c) PM agent rule and approval-policy promotion step (S). No dependencies beyond dashboard-roadmap-v2 (approved).

## Open questions
1. Should proposed items count in milestone totals? Recommendation: no, exclude until agreed, so progress stays honest.
2. Should the user be able to say yes to a choice point in the dashboard? Recommendation: no, chat only for now (the dashboard is read-only).

## Decisions (user, 2026-12-06)
Approved via the question dialog in chat. Open questions not answered separately, so the recommendations stand as defaults:
1. Proposed `[?]` items do not count in milestone totals until agreed.
2. Choice points are agreed in chat only; the dashboard stays read-only.

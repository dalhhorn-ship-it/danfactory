# PRD: ux-ui-designer agent (optional design step after the PRD, before architect/developer)

> Status: approved · 2026-12-01 · by user in chat · Owner: product-manager · Backlog: proposed UX-1 (Unplanned, until the user picks a milestone)

## Problem
For large, user-facing changes the factory goes PRD -> software-architect -> developer. Nobody owns flows, screen states, copy, accessibility or the visual layer, so the developer guesses and the UI is reworked after build. The user wrote a complete `ux-ui-designer` agent and wants it as an optional but recommended step for large changes. Today it cannot slot in: the agent text assumes it can call the architect directly (subagents cannot call each other), asks questions mid-flow (mission mode forbids stopping), and nothing in routing, the PRD template or the operating model knows the step exists.

## Goal and success measure
Make design a visible, recommended, skippable step for large UI changes, so the handoff spec reaches the architect and developer before build. Traces to GOAL.md's outcome of building the right thing with fewer rework loops (confirm the exact line at approval). Success: on the next large UI feature, the PRD links a design handoff and the developer asks no UI questions.

## Users and user stories
- As a factory user starting a large UI feature, I want a designer pass between PRD approval and architecture so that screens, states and accessibility are decided before code.
- As the coordinator (main agent), I want a clear rule for when design is needed and how to record a skip so that I don't re-litigate it each time.
- As a project owner, I want to record my design system once so that the designer finds it.
- As a mission owner, I want the designer to run unattended, with assumptions written down.

## Scope
1. **Agent file** `.claude/agents/ux-ui-designer.md`: the user's body verbatim, with these adaptations only:
   - frontmatter adds `tools: Read, Grep, Glob, Write, Edit` and `model: sonnet` (same as product-manager; design is judgment work, not Opus-level; no Bash needed). The description stays under 400 chars (test limit).
   - adds the required `**Finding things:**` index-first line (checked by test_docs_first).
   - replaces step 4 and step 7 "check with / send to the architect agent" with the coordinator relay (item 2). Phase 1 questions and "share each phase's output" become the coordinator protocol (item 2). Everything else (principles, platform rules, checklist) untouched.
2. **Coordinator protocol** (written in the agent file and in AGENT-ROUTING):
   - The designer runs in short rounds and returns at each checkpoint: (a) restated brief plus at most five questions, (b) design brief + flows, (c) wireframes + UI direction, (d) handoff spec. The coordinator resumes it for the next round.
   - Normal mode: the coordinator relays the questions to the user and presents (a) and (c) in chat; (b) and (d) are summarised with file paths. The user may correct direction at each.
   - Architect alignment: after (b) the coordinator asks `software-architect` (Q&A only, no design note) for wireframe output format and technical constraints and passes the answer to the designer. After (c) the coordinator sends the full design to the architect for a feasibility review and relays findings back. Unresolved trade-offs are recorded in the handoff as "open decisions for the PM" and surfaced to the user.
   - Mission mode: no stopping. Questions become written assumptions (in the design brief and the mission Decision log). If the architect round cannot run, the designer states the format and assumptions and flags them, as its own text already allows.
3. **Output location**: `docs/design/<slug>/` (does not exist yet; created by the agent), `<slug>` matching the PRD slug. Files: `brief.md`, `flows.md`, `wireframes.md` (or the architect-chosen format), `handoff.md`. The PRD links to `docs/design/<slug>/handoff.md` in its UX section. Design files are records, not auto-loaded; the generated INDEX picks them up on the next `docs_index.py` run.
4. **Routing** in docs/operating-model/AGENT-ROUTING.md: new moment row "Design (UX/UI)": trigger "after PRD approval, before software-architect/developer, for a large change with user-facing UI (definition below); optional, recommended"; agent `ux-ui-designer`; model sonnet. Add to rosters: software-product, adopt-existing and prototype-spike (the paths with UI work; in a spike the designer is light: brief, flows and rough wireframes, no full handoff). Not added to library-cli, infra-ops, data-spreadsheet, documents-content, research-analysis, automation-script (no or rare UI; a project can still add it to its own `agents.roster`). Add a tie-breaker row "Design: UX or architecture?" and a changelog entry (1.5.0, 21 agents). Update the Mission row's phase list to mention design.
5. **"Large change" definition (checkable)**: design is *needed* when the PRD's acceptance criteria add or change user-facing UI AND at least one holds: a new screen or flow; changes to two or more existing screens; a new user-facing feature at rigor L2+. Otherwise design is *skipped*.
6. **Who decides and how a skip is recorded**: the product-manager proposes in the PRD; the user confirms at PRD approval (the existing gate, no extra gate). A skip is one line in the PRD: `Design: skipped (<reason>)`. Needed is `Design: needed` and, once done, `Design: done -> docs/design/<slug>/handoff.md`. In mission mode the PM decides and logs it.
7. **PRD template** `docs/specs/_TEMPLATE.md`: add one header line `> Design: needed | skipped (reason) | n/a (no user-facing UI)` under Status, and one pointer line in "UX / behaviour notes".
8. **Design system input**: a fixed home in the repo, `docs/design-system/` (the user adds tokens, components and guidelines there, e.g. via Claude chat), plus one line in docs/OPERATING-MODEL.md (and in the template `choose-path` writes from): `Design system: docs/design-system/ | <other path or URL> | none`, default `docs/design-system/`. The designer reads everything in that folder; an empty or missing folder counts as `none`. choose-path asks for it when the path is software-product, adopt-existing or prototype-spike and the answer is recorded; the coordinator passes it to the designer in the brief. If `none`, the agent's own "propose minimal foundations" rule applies. No `factory.json` key (keeps config minimal).
9. **Other doc touch points**: README line 54 ("20 agents" -> 21) and the Plan & design row (line 58); `factory.json` `budgets.size.agents_max` 20 -> 21 (else the dashboard Size block warns); choose-path skill step 10 (mention the design step and the design-system question); docs/operating-model/paths/software-product.md and adopt-existing.md playbook (one line each for the step); `plugin/skills/adopt/SKILL.md` only if it lists the roster (not found; no change expected). CLAUDE.md untouched (cost every turn). docs/knowledge-graph.json is regenerated, not edited. Existing tests need no change: `test_agents_are_consistent_with_routing` already enforces frontmatter name/model, description under 400 chars, and presence in AGENT-ROUTING and rosters.

## Non-goals
- No hard gate, hook, merge-gate check or write-guard that enforces the design step; it is advisory.
- No Figma, image or design-tool integration; output is text (markdown/HTML/SVG, as the architect asks).
- No changes to the agent's design principles or platform rules.
- No automatic design review by `ui-comprehensive-tester` (existing "UI changed" row stays).
- No new factory.json schema.

## Acceptance criteria
1. Given the repo, when `.claude/agents/ux-ui-designer.md` is read, then its frontmatter has `name: ux-ui-designer`, `tools: Read, Grep, Glob, Write, Edit`, `model: sonnet`, a description under 400 chars, and a `**Finding things:**` line; and the body outside steps 1, 4 and 7 plus the added protocol section matches the user's supplied text.
2. Given that file, when steps 4 and 7 are read, then they say the coordinator relays to and from software-architect and no longer tell the designer to contact the architect directly; and they describe the return-at-checkpoint rounds and the five-question limit via the coordinator.
3. Given mission mode, when the agent file and AGENT-ROUTING are read, then both say questions become written assumptions in the design brief and Decision log, with no stopping.
4. Given AGENT-ROUTING.md, when read, then it has a "Design (UX/UI)" moment row (trigger, `ux-ui-designer`, sonnet), the roster rows for software-product, adopt-existing and prototype-spike list it, other rows do not, and a changelog line records 21 agents.
5. Given AGENT-ROUTING.md, when read, then it states the large-change definition (new screen or flow; two or more screens; new user-facing feature at L2+), that the user confirms at PRD approval, and the three header values for the PRD `Design:` line.
6. Given `docs/specs/_TEMPLATE.md`, when read, then it contains the `Design:` header line with the three values and a pointer to `docs/design/<slug>/handoff.md`.
7. Given docs/OPERATING-MODEL.md and the choose-path skill, when read, then a `Design system:` line exists and choose-path asks for it on software-product, adopt-existing and prototype-spike, and the default points at `docs/design-system/`.
8. Given the agent file, when read, then it names `docs/design/<slug>/` and its four files as the output location and says the PRD must link the handoff.
9. Given `python3 scripts/metrics.py test` and `bash scripts/check.sh`, when run, then both pass, and the dashboard Size block shows no "more than N agents" warning (`agents_max` 21).
10. Given README.md, when read, then it says 21 agents and lists the designer under Plan & design.

## UX / behaviour notes
Flow: PRD drafted (PM sets `Design: needed|skipped`) -> user approves PRD (confirms the design line) -> coordinator runs designer rounds with the user -> architect Q&A and review via coordinator -> handoff linked from PRD -> software-architect designs with the handoff as input -> test-writer / developer build. If the designer finds the PRD itself would give a poor UX, it says so and the coordinator takes that back to the user as a PRD revision (existing scope-drift rule), not a silent change. Design changes that alter acceptance criteria go back through the PRD gate.

## Risks and assumptions
- Riskiest: the multi-round relay is heavy for the coordinator and the user, and people will skip the step. Test cheaply by running it on one real UI feature and keeping the recorded skip path one line.
- Assumption: sonnet is adequate; Opus stays reserved for architecture (AGENT-ROUTING principle 2).
- Assumption: the 20-agent size budget is a soft warning, so raising it to 21 is acceptable.
- Assumption: designer resumption across rounds works with the coordinator re-passing prior output files (agent context may not persist), so each round reads the previous round's files in `docs/design/<slug>/`.

## Effort and sequencing
M. Mostly docs and one agent file; no code. Swimlane: value (process). No dependencies. One slice: agent file + routing + template + operating-model/choose-path/README/factory.json/playbooks, tests unchanged. Proposed backlog id: UX-1 (prefix unused; next free), size M, tag #process.

## Open questions
Resolved by the user in chat, 2026-12-01:
1. Rosters: software-product, adopt-existing **and prototype-spike**.
2. Model: sonnet.
3. Large-change trigger: as written.
4. Design system: left to us. Chosen: fixed folder `docs/design-system/` plus the `Design system:` line in OPERATING-MODEL.md; no factory.json key.

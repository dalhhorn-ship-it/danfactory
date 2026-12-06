# PRD: UX design step and mock approval gate

> Status: approved · 2026-12-06 · by user in chat · Owner: product-manager · Backlog: Unplanned / UX-1

## Problem
Between an approved PRD and the build there is no design step. For UI work the developer guesses layout, flows and states, and the user only sees the result after code exists. A wrong design experience is found late, when changing it costs the most. (docs/GOAL.md is still the blank template here, so this traces to the template's purpose: less waste per feature, through gates that catch wrong turns before code. Same logic as docs/policies/prd-approval.md.)

## Goal and success measure
UI work gets a design the user has seen and approved before any code. Success: for every major-UI feature built, a clickable mock was approved in chat first, and rework after "that is not what I meant" drops. Check at the next retro.

## Users and user stories
- As the owner, I want to click through a low-fidelity mock on my iPad or desktop and comment on it before code starts, so that I do not pay for the wrong screens.
- As the product-manager, I want to flag UI impact in the PRD, so that the design step is chosen early and not discovered mid-build.
- As the developer and ui-comprehensive-tester, I want an approved design spec to build and test against, so that nobody guesses.

## Scope
Slices in build order:
1. **Agent** (S): add `.claude/agents/ux-ui-designer.md` from the user's definition. Changes only: "architect agent" becomes `software-architect`; output goes to `docs/design/<feature-slug>/`; mock phase added (see 3); no third-party Source line (user-supplied, not from ClaudeCodeAgents).
2. **PRD field and routing** (S): `UI impact: none | minor | major` in docs/specs/_TEMPLATE.md, set by the PM. Routing rows, DECISION-TREE and path rosters (software-product, adopt-existing) add the designer. New moment "Design (UX)" after PRD, before software-architect, when UI impact is minor or major. Minor: designer optional. None: skipped.
3. **Mock** (M): for UI impact `major` (new screens, new flows, large redesigns, effort M or L) the designer produces a clickable low-fidelity HTML page, published by the main agent as a private Claude artifact link, plus the markdown handoff spec (`docs/design/<slug>/README.md`: flows, states, component inventory, accessibility, open questions, the artifact link, a copy of the HTML source). The designer has no publish tool, so the coordinator publishes and relays comments.
4. **Mock gate** (M): the main agent posts the link and a summary, then stops (same pattern as the PRD gate). Approval is recorded as `Mock: approved · YYYY-MM-DD · by user in chat` in `docs/design/<slug>/README.md`. Changes loop back to the designer. Docs: new "Mock approval" section in docs/policies/prd-approval.md (or a sibling policy).
5. **Enforcement** (S-M): `developer` replies `BLOCKED — no approved mock` for a PRD with `UI impact: major` lacking the approved line. Plus one lightweight check, the write guard or gate `prd`, reading the PRD field and the README line. Offline tests for it.
6. **Tester link** (S): `ui-comprehensive-tester` tests against the approved mock and handoff spec.

## Non-goals
- High-fidelity visual design, Figma integration, pixel specs.
- A design system for the template itself. The project supplies one; if none exists the designer proposes minimal foundations and gets them agreed (per its text).
- Design for backend, scripts, docs or data work.
- Automatic publishing of artifacts by a hook.

## Acceptance criteria
1. Given the template, when `.claude/agents/` is listed, then `ux-ui-designer.md` exists with tools Read, Grep, Glob, Write, Edit, model sonnet, and refers to `software-architect`, not "architect agent".
2. Given docs/specs/_TEMPLATE.md, when a PM writes a PRD, then it has a `UI impact: none | minor | major` field.
3. Given a PRD with UI impact minor or major, when routing is followed, then the designer step sits between product-manager and software-architect, and is skipped for none; for minor it is optional.
4. Given a major-UI PRD, when the designer finishes, then `docs/design/<slug>/README.md` holds the handoff spec and the artifact link, and the main agent has presented the link and stopped.
5. Given no `Mock: approved` line, when `developer` is asked to build a major-UI PRD, then it replies `BLOCKED — no approved mock`.
6. Given a major-UI PRD without the approved line, when the check runs on a product-path change, then it blocks (guard) or reports a reason code (gate). Given UI impact none or minor, it does not fire. Offline tests cover both.
7. Given a UI change with an approved mock, when `ui-comprehensive-tester` runs, then it compares against the handoff spec.
8. Given the docs, when `bash scripts/check.sh` runs, then docs, INDEX and rosters are consistent and green.

## UX / behaviour notes
Flow: PRD approved, then designer (brief, flows, check with software-architect via "For the architect" section, mock, handoff), then software-architect reviews feasibility, then the user approves the mock, then acceptance tests and build. Approval order: PRD first, mock second. A mock-driven change to acceptance criteria goes back to a PRD revision (existing scope-drift rule). Exemptions: the PRD exemptions apply; a user waiver must name the mock.

## Risks and assumptions
- Riskiest: the user will actually open and comment on a mock link per major feature. Test cheaply: run slices 1-4 on one real UI feature before building enforcement (5).
- Artifact publishing may be unavailable (offline, other tooling). Fallback: the HTML file in docs/design/<slug>/ opened locally, same approval line.
- The guard checking a PRD field is more machinery. Mitigation: the developer refusal is the base; the check is a single read, and is dropped if retro shows the refusal suffices.
- Mock drift: code diverges from the mock. Mitigated by the tester step, not enforced.

## Effort and sequencing
Total M-L; slices S, S, M, M, S-M, S as above. Technical foundation for the first UI feature. Order: 1, 2, 3, 4, then 6, then 5 after the first real run.

## Open questions
1. **Missions:** one go cannot see mocks. Recommend: a mission may include mock approval in the brief only if the user attaches or pre-approves mocks; otherwise major-UI items are parked `[!] parked: mock approval needed` and listed in the morning report. Non-UI items continue.
2. **Design system pointer:** add `integrations.design_system` in factory.json? Recommend no for now: pass the path in the designer prompt and name it in the README. Revisit if two projects need it.
3. **Where approval lives:** README line (recommended, next to the mock) versus the PRD. A PRD line would reopen an approved PRD, so README.
4. **Enforcement strength:** developer refusal only, or also a check? Recommend refusal now, the check (slice 5) after one real run.

## Decisions (user, 2026-12-06)
Approved with "approve" in chat. Earlier answers (question dialog): designer required between PM and architect when UI changes; mock approval gate for major UI (new screens, new flows, large redesigns); mock format is a clickable low-fi HTML page as a private Claude artifact link. The open questions were not answered separately, so the recommendations stand as defaults:
1. Missions: major-UI items park as `[!] parked: mock approval needed` and are listed in the morning report; other items continue.
2. No `integrations.design_system` field for now; the design-system path goes in the designer's brief and the design README.
3. Mock approval is recorded in docs/design/<slug>/README.md.
4. Enforcement: developer refusal first; the guard or gate check (slice 5) only after one real run.


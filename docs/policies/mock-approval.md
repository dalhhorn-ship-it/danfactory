# Policy: mock before build (major UI)

> For major UI work the user clicks through and approves a low-fidelity mock in chat before any code. Same pattern as the PRD gate (docs/policies/prd-approval.md): present, stop, wait. PRD: docs/specs/ux-design-step.md.

## When it applies
The approved PRD says `UI impact: major` (new screens, new flows, large redesigns). `minor` (small UI tweaks): `ux-ui-designer` is optional, no mock gate. `none`: no design step.

Exempt (say so in chat): the exemptions of prd-approval.md apply, and a user waiver must name the mock ("skip the mock for X").

## Flow
1. PRD approved (PRD first, mock second). Delegate to `ux-ui-designer` with the PRD path and the design-system path (if any). It writes `docs/design/<slug>/` (layout: docs/design/README.md): `mock.html` (self-contained, clickable, real copy, all states, iPad and desktop widths) and the handoff spec `README.md`. Its "For the architect" questions go to `software-architect`, which reviews feasibility.
2. The designer cannot publish. The coordinator publishes `mock.html` as a private Claude artifact and posts the link with a short summary (flows, states, open questions, what the architect raised). Fallback if publishing is unavailable: the local HTML file path.
3. **Stop and wait.** End the turn. Silence or "looks interesting" is not approval.
4. Changes requested: the coordinator relays them, the designer revises, re-present. A change to acceptance criteria or scope goes back to a PRD revision.
5. Approved (explicit "approve", "go", "build it"): the coordinator records `Mock: approved · YYYY-MM-DD · by user in chat · <artifact link>` in `docs/design/<slug>/README.md`, then acceptance tests and build.

## Enforcement
- The approval is a line starting with `Mock: approved` at column 0 of `docs/design/<slug>/README.md`, outside any comment. The template carries no such token.
- `developer` replies `BLOCKED — no approved mock` for a major-UI PRD whose README has no `Mock: approved` line.
- The designer never writes the approval line.
- `ui-comprehensive-tester` tests the built UI against the approved mock and handoff spec and reports deviations.
- Automated check (guard or gate `prd` reading the PRD field and README line): deferred until one real run (TD in docs/TECH-DEBT.md).

## Missions
One go cannot see mocks. Major-UI items park as `[!] parked: mock approval needed`, are listed in the morning report, and other items continue (docs/policies/mission.md). A mission may include them only if the user attaches or pre-approves mocks in the brief.

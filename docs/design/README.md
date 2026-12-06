# Design artefacts

> One folder per UI feature, written by `ux-ui-designer` (docs/policies/mock-approval.md). Copy `_TEMPLATE/README.md` to `docs/design/<feature-slug>/README.md`, where the slug matches the PRD in docs/specs/.

## Layout
- `README.md`: the handoff spec (flows, states, component inventory, accessibility, open questions, design-system path, artifact link, the `Mock:` line).
- `mock.html`: the self-contained clickable low-fidelity mock (inline CSS and JS, no external assets), the source of the published private artifact.

Only `UI impact: major` features need an approved mock; `minor` may have a handoff spec without one.

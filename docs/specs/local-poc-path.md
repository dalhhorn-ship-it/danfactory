# PRD: Local POC path (`poc-local`)

> Status: draft · Owner: product-manager · Backlog: Unplanned / POC-1

## Problem
Dan (PM, not an infra person) wants to build a proof of concept, try it, tweak it, and repeat, without deployment trouble. Today `prototype-spike` is a throwaway, L0, under a week, ends in a findings note, and suggests `ship` preview deploys to show it. That adds Cloudflare, credentials and CI to what should be a quick loop.

## Goal and success measure
Let a user iterate on a POC with the agent, served only on localhost, with zero deploy steps. Success: from a fresh session, one command starts the POC and the user can try it in under 5 minutes. Each tuning round is recorded. Ending is explicit: promote or kill. (Traces to GOAL.md "learn fast, ship safely". Check wording at approval.)

## Users and user stories
- As Dan, I want one command to start my POC so that I can try it without any deploy setup.
- As Dan, I want to ask for tweaks and see them quickly so that I can tune the POC over many rounds.
- As Dan, I want a clear end (promote or kill) so that a POC never silently becomes production.

## Decision: new path, not a mode of prototype-spike
Recommend a **new path `poc-local`**. Reasons: the spike is throwaway and time-boxed to a findings note, while a POC is iterated with the user and may be promoted. Different loop, different gates, and a hard "no deploy" guard. Folding it in as a mode would make the spike file carry two sets of rules. `prototype-spike` stays as is, minus the preview-deploy hint pointing to `poc-local` for "show it to someone locally".

## Scope
- New `docs/operating-model/paths/poc-local.md`: rigor L0/L1, steps, gates, anti-patterns.
- Decision tree: new question (Q1b, after the spike question): "Do you want to iterate on a POC with me, viewed locally, with no deploy?" Yes routes to `poc-local`. Add a row to the path table (~line 71). Bump the tree version 1.3.0 to 1.4.0. Update the `choose-path` skill to match.
- One start command: `commands.dev` in factory.json, wrapped by `scripts/poc.sh`. It prints the URL.
- Light rigor: one smoke test that the POC starts and answers on its port. No acceptance suite, no coverage budget.
- Feedback loop doc: `docs/poc/LOG.md`. Each round is 2-3 lines: date, what the user tried, what they said, what changed. The agent appends it after each round.
- Guard: while `poc-local` is active (factory.json `path`), `ship`, `wrangler deploy`, `git push` to deploy branches and CI deploy steps are refused with a message pointing to promotion.
- Ending: **promote** runs `choose-path` for `software-product`. POC code is reused only after `reviewer` signs off and the missing tests and docs are added. **Kill** writes a 5-line note in docs/decisions/ and archives the POC.

## Non-goals
Hosting, auth, production data or real secrets, CI deploys, public tunnels, multi-user access. A POC is not a product.

## Acceptance criteria
1. Given the decision tree, when Q1b is answered yes, then `choose-path` selects `poc-local` and writes it to docs/OPERATING-MODEL.md.
2. Given the tree file, then its version reads 1.4.0 and the path table has a `poc-local` row.
3. Given a POC project, when `scripts/poc.sh` runs, then the server starts and the URL and port are printed.
4. Given the POC is running, when the smoke test runs, then it gets an HTTP 200 on the port and exits 0. If the POC is down, it exits non-zero.
5. Given `poc-local` is active, when `ship` or `wrangler deploy` is attempted, then it is blocked with a message that names the promote step.
6. Given a tuning round finishes, then a dated entry exists in docs/poc/LOG.md.
7. Given a POC is promoted, then `choose-path` is re-run for `software-product` and the guard is lifted only after that.
8. Given a POC is killed, then a decision note exists and no deploy config was added.
9. Given a fresh clone with the POC running, then no Cloudflare or deploy credentials are read or needed.

## UX / behaviour notes
Dan only ever sees: "run this command, open this address, tell me what to change". If the port is busy, the script says so and tries the next port. Failure messages use plain words.

## Risks and assumptions
- **Riskiest: localhost is not on Dan's machine** when the session is a cloud container. See open question 1.
- A POC that lingers and gets treated as production. Mitigation: LOG.md review date, promote-only exit, deploy guard.
- Assumption: the POC stack is chosen per POC (Node or Python). The path does not prescribe it.

## Effort and sequencing
Size **M**, no dependencies. Slices:
1. (S) Path doc, tree row, version bump, `choose-path` update.
2. (S) `scripts/poc.sh`, `commands.dev`, smoke test.
3. (S) LOG.md template and promote/kill steps.
4. (S) Deploy guard while the path is active.

## Open questions
1. **Where does "localhost" run?** Options:
   - (a) Dan runs the one command on his own computer (needs git clone and a runtime).
   - (b) The session attaches to Dan's computer via Remote Control and runs it there.
   - (c) In a cloud session, the agent screenshots the POC with the pre-installed Playwright and shares the images.
   - (d) A temporary tunnel. This is deploy-like exposure, so it is a non-goal.

   **Recommend (a) as the default** for real hands-on tuning: it is the only option where Dan really uses the POC. **Fallback (c)** when he is in a cloud session without a local checkout. Use (b) if Remote Control is already set up. Which do you prefer?
2. Should the POC log be one shared file or one per POC?
3. Is a review date (for example 4 weeks) wanted on every POC?

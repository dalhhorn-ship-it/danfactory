# PRD: Push-time dashboard republish and tech-debt nudge

> Status: approved · 2026-11-30 · by user in chat ("ok approved") · Owner: product-manager · Backlog: Unplanned → PUSH-1

## Problem
Two habits depend on agents remembering, and they skip them: (a) logging deliberate shortcuts in docs/TECH-DEBT.md, and (b) rebuilding and republishing the dashboard and handing over the link. Today (b) is only an instruction in `.claude/skills/dashboard/SKILL.md` ("Refresh rhythm"). The user, a PM who does not manage infra, ends up with a stale dashboard and unrecorded debt.

## Goal and success measure
Traceability: no agreed docs/GOAL.md yet (phase `brainstorm`); stand-in is the same as dashboard-roadmap-v2 (delivery state visible without chat; async-delivery policy; "deliberate shortcuts logged" in the definition of done in CLAUDE.md). Success: after every successful `git push` the dashboard is rebuilt, the link is given in one line right away, and the agent has either logged each shortcut in this push or said "none".

## Users and user stories
- As the product owner, I want the dashboard link after every push so that I can see the state without asking.
- As the product owner, I want shortcuts stated at push time so that debt is not hidden.
- As an unattended mission, I want this to add no questions and no blocking, so that the run continues.

## Scope
1. A Claude Code PostToolUse hook on Bash (config in `.claude/settings.json`, script in `.claude/hooks/`) that detects a successful `git push`.
2. On a hit, it runs `python3 scripts/dashboard.py` (offline, ~0.55 s, no tokens) and injects a short instruction (about 50-100 tokens): republish to `integrations.dashboard_url`, give the link in one line, and state the deliberate shortcuts in this push, logging each in docs/TECH-DEBT.md or saying "none".
3. Without the Artifact tool (local CLI) the text says where `dashboard/index.html` is and skips publishing.
4. Spike (first): measure the first republish in a fresh session (see Risks).
5. Docs: update the dashboard skill "Refresh rhythm" and the hook list; tests under `.factory/tests` in the style of the existing hook tests.

## Non-goals
- Automatic detection of tech debt beyond the prompt.
- Publishing from CI or from the git pre-push hook (it cannot call the Artifact tool).
- Any change to dashboard content or to `dashboard.py` output.
- Blocking, delaying or failing a push for any reason.
- Nudging on commits, failed pushes or other git commands.

## Acceptance criteria
1. Given a Bash call `git push` that exits 0, when the hook runs, then the dashboard is rebuilt and the injected text appears once, containing the dashboard URL, "link in one line" and the TECH-DEBT or "none" instruction.
2. Given a push that fails (non-zero exit, rejected, or hook-blocked), when the hook runs, then nothing is rebuilt and nothing is injected.
3. Given `git commit`, `git status`, `git pushx` or `echo "git push"`, then the hook does nothing.
4. Given `git push` chained or with flags (`git push -u origin x`, `cd d && git push`), then it is detected.
5. Given the dashboard build fails or `integrations.dashboard_url` is empty, then the hook still exits 0 and the text says so briefly (build failed, or no URL, so file path only); the push is unaffected.
6. Given no Artifact tool is available, then the instruction says to report the file path and skip publishing; given it is available, then it asks for a publish with the file path only.
7. Given an active mission (docs/policies/mission.md), then the text adds no question to the user: it says to log shortcuts or write "none" in the morning report, and the Stop hook behaviour is unchanged.
8. Given any run, then the hook finishes in under 2 s, makes no network call, and an unexpected error exits 0 silently.
9. Given the injected text, then it is at most about 100 tokens (about 400 characters).
10. Given the suite, then `python3 scripts/metrics.py test` passes with tests for ACs 1-5 and 8; `bash scripts/check.sh` passes.

## UX / behaviour notes
- The agent's reply after a push ends with one link line and one debt line ("Debt: none" or the TD ids added).
- The wording is fixed in the script, not generated, so it is cheap and the same every time.
- The hook only nudges. Whether the agent obeys is observed, not enforced (see Risks).

## Risks and assumptions
- Riskiest, untested: in a fresh session the first republish may be refused until the live version is read; if that puts the full page in context it costs about 45k tokens once per session. Spike: do a fresh-session republish and count tokens. If costly, options are to publish only every N pushes or once per session, or skip the first push, and the user chooses.
- An injected instruction can still be ignored. Mitigation: the text is short, imperative and tied to the push; the eval harness could later check it.
- A repo's `git push` wrappers or aliases may not match the detector; accept misses over false hits.
- Assumption: ~300-500 tokens per publish is acceptable on every push. A push-heavy mission may want a cap (open question 2).
- Hook must fail open: guard script errors never block.

## Effort and sequencing
- Overall S to M: spike S, hook plus tests plus docs S. Swimlane: technical foundation. No dependencies. Spike first, then build.

## Open questions
Plain-language, with my recommendation:
1. Should every successful push give you the link and a debt line? Recommend yes.
2. If republishing turns out to be costly or very frequent (many pushes in a mission), should it publish only once per session or every few pushes? Recommend decide after the spike measurement.
3. In an unattended mission, is "log debt or say none in the morning report" enough? Recommend yes.

## Decisions (user, 2026-11-30)
Approved with the recommendations: (1) yes, link and debt line after every successful push; (2) cadence decided after the spike measurement; (3) in a mission, "log debt or say none in the morning report" is enough.

## Spike result (2026-11-30)
Fresh-session republish to `integrations.dashboard_url`: the first publish is refused and the live source (≈289 KB) is saved to a file, not put in context. Cost ≈ 300-500 tokens for the refusal plus one retry; then normal publishes at ≈ 300-500 tokens. No 45k risk, so cadence stays "every successful push" (open question 2 settled). The injected text should say: if the publish is refused as unviewed, rebuild and publish once more (the page is generated; nothing to merge).

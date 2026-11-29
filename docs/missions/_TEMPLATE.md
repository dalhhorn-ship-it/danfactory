# Mission: <title>

> Copy to docs/missions/<slug>.md with `python3 scripts/mission.py start`. Policy: docs/policies/mission.md. The header is frozen at the first commit except `status`; a change of scope or caps needs a new mission and a new go.

<!-- mission:start -->
slug: <slug>
status: active
go: "<the user's own words: a clear yes to the brief (go, ok, yes, approve)>"
date: YYYY-MM-DD
started_at: YYYY-MM-DDTHH:MM:SSZ
branch: mission/<slug>
milestone: M5
features: 5
caps: usd=15 hours=10 continuations=40
scope_in: <what the mission may build>
scope_out: <what it must not touch>
<!-- mission:end -->

## Brief
<the brief as posted in chat: request, plan of attack (phases and agents), scope in and out, feature cap (new + carried-over PRDs), caps; it ends "Reply go to start.">

Carry-over PRDs (unfinished work from an earlier mission, renamed `<slug>-*`; each uses a feature slot): <none | list>

## Decision log
<!-- one line each: `- YYYY-MM-DD Assumption: ...` or `- YYYY-MM-DD Parked: ...` -->

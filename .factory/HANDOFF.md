# Handoff — 2026-12-06 — PR #3 merged; first real template update open on productxmachina

## Task
User (PM, Max personal plan; plain language, one recommendation) had five template features built after comparing danfactory with Claude Ship: PR-1 steward, UX-1 design step, NAME-1 working name, ROAD-1 roadmap choice points, UPD-1 template update + changelog.

## State
- danfactory PR #3 MERGED by the user (main bf3f52c). Branch claude/sleepy-bardeen-3khrl7 restarted from main; d0036f4 extends TD-041 with the apply findings.
- User said "do 1 not 2": run the real update on productxmachina; NOT branch protection (still not approved).
- productxmachina (/home/user/productxmachina, attached with push): branch template-update-1.1.0 (0308464 apply via danfactory's update.py with `main(root=...)` runner in scratchpad, ref b94564b; a1d4930 adds factory.json keys project.name_status + agents_max 22). PR https://github.com/dalhhorn-ship-it/productxmachina/pull/1, subscribed.
- Its gate fails only on test_template.Bootstrap.test_flag_anywhere_and_readme_swap: pre-existing on its main (never bootstrapped copy). One PR comment explains it. Fix = bootstrap the project (user's call) or make that template test run only in the template repo (danfactory change, needs PRD/backlog).
- Check-in for productxmachina#1 armed ~19:27Z (send_later).

## Next steps
1. On PR events or check-in: re-check; nothing to push unless something new fails.
2. Candidate danfactory fixes (need user go/PRD): update.py merges all missing upstream default keys into factory.json (TD-041); template-only test guard for test_template Bootstrap.
3. lpdan update still open (2 hand merges: ci.yml, dashboard.py). minespel = adopt-existing path.

## Watch out
- Only `gh api` REST works. Never merge or push main (either repo).
- Hooks block `Review:` lines in commits and Bash naming the reviewer env var. Forced pushes are denied by auto mode: use fast-forward pushes.

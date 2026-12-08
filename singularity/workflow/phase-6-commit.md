---
type: reference
title: "Phase 6 — Commit"
tags: [workflow, phase, singularity]
created: 2026-07-03
status: active
---

# Phase 6 — Commit

Parent: `_router.md`.

- [ ] `git status` — the stage holds exactly what belongs to the task (no rubbish, nothing forgotten).
- [ ] The branch is the right one (not somebody else's, not an accidental master in somebody else's repo); the commit is made by the user, or by the assistant on an explicit request.
- [ ] The message says what and why (not "fix" but the substance); a link to the task if there is one.
- [ ] Commit hooks are not bypassed (--no-verify is forbidden without an explicit instruction from the user).
- [ ] **A behaviour ticket at T-lite / T-full is not committed until its check ticket is done** (the lead has accepted the tester's report; the board does not enforce it: `team-lead` §2, spec §9.3). T0 has no check ticket: the lead's own run stands.
- [ ] Every finding the route sent to "accept with record" or "new ticket" (`tester.md`, Severity and route) has its ticket before the commit. The tester's green tests join the commit only if the check ticket had `owns: tests/<zone>/**`; tests left in its copy get a transfer ticket (SING-51 feed 12:02, SSD-196).
- [ ] Parallel tickets in one tree: one accepted ticket, one commit; the next tester's `BASE_SHA` is the HEAD after it (owner decision for the pilot epic, SING-51 feed 10:50).
- [ ] The lead's feed labels are parsed, so they are written literally as `team-lead` §6 gives them: the return label with its cause at every return of a ticket, the source label in a bug ticket for a defect missed in another ticket, the acceptance start and end labels around the lead's own check. A ticket committed with a return or an acceptance pair unlabelled is a defect of this phase.

**Exit:** committed → `phase-7-docs-selflearn.md`.

---
type: reference
title: "Phase 3 — Implementation"
tags: [workflow, phase, singularity]
created: 2026-07-03
status: active
---

# Phase 3 — Implementation

Parent: `_router.md`.

- [ ] Who edits: this phase is a ticket for an executor (skill `team-lead`), never the lead's own work; the checklist below is the executor's.
- [ ] Entry: a ticket in ready. A T-lite / T-full one is refined (phase 2.5): its Requirements, Acceptance criteria and Scenarios are what the code must do.
- [ ] Load the repository's rules (its CLAUDE.md / conventions) and [[Core Discipline - Checkbox Gates]]; write in the idiom of the surrounding code.
- [ ] Read-before-edit: the file is read before it is edited; the edit is minimal within the plan's scope.
- [ ] Not one silent change to business logic beyond the plan — noticed that one is needed → stop and record the decision.
- [ ] Verification-after-edit (§17): after "done" — `git diff --stat`, read with your eyes: did exactly the planned thing change?
- [ ] Destructive operations (sed -i, overwriting) only with a backup or through a tmp swap.
- [ ] Cross-platform gates for the code (for Singularity's own code): [[05_Cross_Platform_Strategy]] §4.
- [ ] A ticket with a check ticket (T-lite / T-full): unit tests next to the code; no mutations or plants in the shared tree (the tester checks test strength in its own copy and whether your tests are fitted to the code: take each expectation from the criterion); with parallel tickets in one tree report test counts from a run over your own `owns` paths (brief rules: `team-lead` §5 item 15, spec §10.4 R1–R2; pilot SSD-172, SSD-173, SSD-174, SSD-176).
- [ ] Style self-check before Exit: take every rule of the code style file and every written style rule of the project through your own diff, new files included, one rule at a time; a break you added or made worse is fixed here.
- [ ] Auto-append: what changed (file:line), deviations from the plan and why.

**Exit:** the diff matches the plan → `phase-4-review.md`. With a check ticket the coder's ticket stays in-progress (it holds `owns`) while the tester checks AFTER the coder, in a private copy outside the repository built from the brief's DIFF (`team-lead` §5 item 14, `tester.md`); your report is its unverified input, and its verdict feeds phases 4 and 5.

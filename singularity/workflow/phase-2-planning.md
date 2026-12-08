---
type: reference
title: "Phase 2 — Planning"
tags: [workflow, phase, singularity]
created: 2026-07-03
status: active
---

# Phase 2 — Planning

Parent: `_router.md`. For S-sized tasks, `[➖]`.

- [ ] Decompose into steps, each with a checkable result (for XL, a full breakdown with dependencies).
- [ ] Risks: find at least 1 gap in your own plan (the ported "try to find at least one gap") — what breaks first? which edge case is uncovered?
- [ ] **Automating something a person does today?** Walk its source (skill, runbook, prose) by the IMPERATIVE VERBS and ask of each: *who does this when nobody is there?* "The assistant, in passing" means the step exists in no task — and the two that hide best are hands ("copy it across", "write it into the file") and eyes ("look at the sheet"). Each such line is an unplanned task with an owner to name, not a detail: three of them were found this way in one pipeline, after it had been decomposed and estimated.
- [ ] Does it touch business logic or behaviour? → an explicit decision with the owner (Never Decide Alone); a refactor preserves behaviour bit for bit.
- [ ] For architectural decisions, a note of type=decision: alternatives, the choice, why, owner + source.
- [ ] **Verification level, per behaviour ticket** (one that changes what the program does): T0 / T-lite / T-full by the signs of spec §2.5 (short form in `team-lead` §6; T-full signs outrank T-lite, in doubt the higher). T0 — documents, configs, a byte-identical refactor — skips the tester explicitly (`[➖]`; the lead checks by its own run). Write the level and its signs into the ticket; the brief repeats them.
- [ ] T-lite / T-full: open the CHECK ticket together with the coder's ticket (`team-lead` §2: kind `review`, or `task` with `owns: tests/<zone>/**`; cross-link the two feeds). It takes a WIP slot of its own (the pilot raised the limit to 8: SING-51 feed 11:27). The criteria you write are an oracle the tester checks too (SSD-181, SING-51 feed 10:45).
- [ ] Pre-code plan — optional, T-full only, the lead's choice (spec §9.2): before the ticket goes to the coder, the tester derives observable scenarios from the criteria and the lead turns them into checkable criteria (DoR). The coder is shown only the observable criteria, never the scenarios or the plants (spec Q15). The SING-51 feed records none being run.
- [ ] The plan is approved (by the user — or, in autonomous mode, marked `ASSUMED plan from investigation`).
- [ ] Auto-append: the plan plus the risks into the learnings.

**Exit:** a plan with risks → `phase-3-implementation.md`.

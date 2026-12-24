---
type: reference
title: "Phase 2.5 — Refinement"
tags: [workflow, phase, singularity]
created: 2026-12-24
status: active
---

# Phase 2.5 — Refinement (a draft ticket becomes a ready one, before any code)

Parent: `_router.md`. Who runs it, on which model, the briefs and what the lead reads before `refine`: skill `team-lead` §3, §5, §6. The method: `analyst.md` (gaps, requirements, the REFINE file), `tester.md` Design mode (the attack, the scenarios).

The form follows the ticket's level, and the level is the only way past this phase:

- **T0** — `[➖]`, with the level's recorded reason.
- **check** (a check ticket or a tests-only ticket) — `[➖]`, no refinement, with the level's recorded reason.
- **T-lite, light form** — the lead is the analyst; ONE tester run in design mode.
- **T-full, full form** — `analyst` and `tester` in design mode, two short turns each, one ticket per run.

Steps:

- [ ] 0. Draft, in backlog (the lead): goal, draft criteria, `owns`, level. The agent IDs and the path of the REFINE file go to the ticket's feed at once. No `mb board start`: refinement runs on the ticket itself. Waiting for the owner → `blocked`.
- [ ] 1. Gaps and logic: the analyst (T-lite: the lead writes the numbered draft rules `FR-n` into the REFINE file, format in `analyst.md`).
- [ ] 2. Attack: the tester.
- [ ] 3. Resolution: evidence closes what it can, the lead decides design, business questions go to the owner in ONE batched question with a recommendation. At most 2 rounds; what is left is an owner question, never a silent choice.
- [ ] 4. Scenarios: the tester, only when no gap is open.
- [ ] 5. Layout, AFTER the scenarios: the analyst (T-lite: the lead) finalises the FR, adds NFR and acceptance criteria. A new FR here → one more short tester turn, at most one.
- [ ] 6. The lead reads the REFINE file, applies it with `mb board refine ID --from FILE --tester <agent ID>` (T-full: also `--analyst <agent ID>`) and moves the ticket to ready. The board refuses an unrefined T-lite / T-full ticket (`not_refined`).
- [ ] Auto-append: the form, the gaps by who closed them, what was left to the owner.

**Exit:** the ticket is in ready → `phase-3-implementation.md`.

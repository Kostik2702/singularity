---
type: reference
title: "Phase 5 — Verify"
tags: [workflow, phase, singularity]
created: 2026-07-03
status: active
---

# Phase 5 — Verify (actually run it)

Parent: `_router.md`. Evidence before assertions: "it works" only after the working was observed.

- [ ] Tests were run (unit/contract) — the output is attached, not retold.
- [ ] The change was run END-TO-END through the real flow (not only tests): the CLI command was invoked, the hook was fed a real event, the search was performed with a real query. (The `/verify` skill, where applicable.)
- [ ] A new gate is proven by a planted violation using the project's plant mechanism. Prefer a plant that is part of the suite: it keeps the gate honest in every ordinary run. In this engine that is a case in `tests/plants.json` that turns `pytest tests/test_plants.py` red, so an emptied gate fails the ordinary run even when its own test file is green. For ticketed work verified by a tester: the tester's plant table in its private copy.
- [ ] The negative scenario: break the input or the environment — the behaviour degrades predictably (a fallback or a clear error), never silently.
- [ ] A ticket with a check ticket: the tester's run in its private copy is the verification run and its report is the evidence. Inputs: the final line (verdict words in `tester.md`, Report) and the Run scope and Plants lines of its reply. Read no verdict before the REPORT file exists (SSD-191, SSD-192; spec §10.4 R4); then re-run 1–2 commands of the report and compare exit codes and counts, and check that every criterion and every scenario of the ticket has a case with a result or a NOT CHECKED line, and that report section 5 covers every test file of the DIFF with "coder's tests alone" (`team-lead` §6).
- [ ] At T-full add ONE plant of your own, absent from the tester's table, through `plant_swap` / `plant_run` in the tester's copy with `ACC_S` = the tester's S (another one is refused, exit 9; never in the shared tree; `tools/acceptance/README.md`, `team-lead` §8). Green → the check ticket goes back to the tester (pilot: 0 of 6 T-full tickets stayed green after an accept, SING-36 feed 12:34, M1). For this engine `ACC_PROJECT_CONF` is `tools/acceptance/engine.conf.sh` (pytest in the copy, no browser stand).
- [ ] INVALID, a STOP, a guard refusal or an exit 126/127/99 is NOT a red test and NOT a pass: that run did not happen, rebuild the copy from a fresh DIFF (`tester.md` Steps 0 and 6). A neighbour's commit in the shared tree is a line in the report, not INVALID (pilot M8: 0 invalid runs counted as results).
- [ ] Fail → back to `phase-3-implementation.md` with systematic debugging; do NOT report success on a partial pass. A returned check: the check ticket goes to blocked, the coder reworks, then the re-check (`team-lead` §2; the return label, `team-lead` §6).
- [ ] Auto-append: what was run, the results (numbers, outputs), the scenarios left open.

**Exit:** it observably works → `phase-6-commit.md`.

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
- [ ] Fail → back to `phase-3-implementation.md` with systematic debugging; do NOT report success on a partial pass.
- [ ] Auto-append: what was run, the results (numbers, outputs), the scenarios left open.

**Exit:** it observably works → `phase-6-commit.md`.

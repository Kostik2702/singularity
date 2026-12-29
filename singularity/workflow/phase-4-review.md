---
type: reference
title: "Phase 4 — Review"
tags: [workflow, phase, singularity]
created: 2026-07-03
status: active
---

# Phase 4 — Review (self-review, 3 passes)

Parent: `_router.md`. The QA protocol: 3 full passes over the diff.

- [ ] Pass 1 — **correctness**: logic, error paths, null and empty inputs, conformance to the plan.
- [ ] Pass 2 — **patterns**: the repository's idioms, duplication (could something existing be reused?), naming, superfluous complexity.
- [ ] Pass 3 — **edge cases and gaps**: concurrency, encodings and paths (Win/macOS/Linux!), large inputs, "what if the file / network / process is unavailable". Find at least 1 gap — if "everything is perfect", you did not look hard enough.
- [ ] **Code style**: go through EVERY rule (the code style file and the project's written style rules) over the diff, new files included; a break in new or changed code is fixed before phase 5.
- [ ] For anything non-trivial, `/code-review` or the reviewer agent; findings are not accepted without verification (disproval-first).
- [ ] A ticket with a check ticket: the tester's report is an input to this review, not a substitute for it. Review reads code and patterns; mutation adequacy and scenarios are the tester's (`reviewer.md`: reading-level coverage only, no waiting for the tester's report). Its findings carry a class S1–S4 or Q and follow the route in `tester.md` (Severity and route); the lead confirms or changes each class (`team-lead` §6). At T-full an independent opus review runs in parallel when the brief says so (spec §2.5, `REVIEW_PARALLEL`).
- [ ] Auto-append: the review findings plus what was fixed.

**Exit:** findings closed and no style break left → `phase-5-verify.md`.

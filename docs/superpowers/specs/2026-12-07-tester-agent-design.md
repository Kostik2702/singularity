# Design — the `tester` agent: independent testing within a ticket's flow

**Date:** 2026-12-07 (rev. 2 — after the SING-41 critique)
**Status:** proposal for the owner's decision (SING-40, epic SING-36)
**Decision owner:** the project owner
**Components:** `singularity/agents/tester.md` (the agent text lives only there, §12), the `team-lead` rubric, `brief-common`, `AGENT_SHARED_PREAMBLE.md` §8, `coder.md`, `reviewer.md`, the `workflow/phase-2/5` phases
**Basis:** the experience of epic SSD-1 (project sys-design-app: 163 tickets, 18 lead sessions, 180 subagents)

## Summary for the owner

1. **What is proposed.** A new `tester` agent on sonnet. It checks the coder's work and takes nothing on trust:
   - positive and negative scenarios per criterion;
   - re-verification of the coder's report;
   - "red before the fix" for the right reason;
   - plants only in its own copy outside the repository.

   The coder writes code and unit tests.
2. **Levels by risk.** The lead picks the level in the brief from explicit signs (§2.5):
   - **T0** — no tester: documentation, configs, refactoring with byte-for-byte identical behaviour;
   - **T-lite** — scenarios and no more than 3 plants;
   - **T-full** — fs, permissions, Rust, data loss, security, concurrency: plants from the table, an exploratory charter, an opus review in parallel.
3. **The tester replaces the lead's heavy acceptance; it is not added on top of it.** After the tester the lead does a light check (§2.4): re-running 1–2 commands by exit codes, reconciling the criteria trace, and one plant of their own on T-full only.
4. **Cost (§1.4).** The tester costs roughly 1.5–3 coder runs per ticket, plus about 5 board calls for the lead. The saving on the lead's acceptance is a pilot hypothesis, not a promise: nobody measured its baseline in the facts.
5. **"Do not run the whole suite".** The facts do not confirm this pain yet: e2e takes about 1.5 min, CI 10 min. Cheap suites are always run in full. The affected-areas analysis decides what to write and where to put plants, as well as everything expensive: plants × suites, repeats, the window self-check, platform builds (§5).
6. **The board.** The coder's ticket keeps `owns` and its WIP in in-progress until the tester's verdict. The check is a separate ticket (§9.3). The board does not enforce some of the rules; the lead's discipline holds them — this is stated plainly.
7. **What to decide:** 17 questions in §11. The main ones:
   - levels instead of "a tester on every ticket" (Q1);
   - plants in the tester's copy (Q2);
   - the tester holds 2 WIP slots per feature (Q5);
   - the ticket source for the pilot and the shadow mode (Q13–Q14);
   - whether to enable the code graph globally (Q9).
8. The §11 questions were closed by the owner's decision on 2026-12-07 (all as recommended); rollout — tickets SING-43..51, SSD-164.
9. The pilot (SING-51) ended with the owner's decision on 2026-12-08: ACCEPT, T-full on opus · high; T-lite takes its model from Jev at effort medium. Where §8, §9.5 and §11 (Q8, Q10) still read "sonnet" or "sonnet + reviewer", the 2026-12-08 decision outranks them (§8, §10.4).

## How to read references

Every rule rests on a fact or is marked **[external practice]**.

- `[K §x]` — SING-37, the SSD ticket corpus.
- `[T §x]` — SING-38, transcripts. A session is `<uuid8> HH:MM` (UTC).
- `[M §x]` — SING-39, the mechanism.
- `[C Kx/Qx]` — SING-41, the critique of the first edition. Its primary sources: `singularity/knowledge/board.py`, `singularity/config.py`, the SSD tickets. (The critique itself labels its findings, questions and cost items with Russian letters; here they are `K`, `Q` and `M`.)
- `SSD-N` — a sys-design-app ticket; `file:line` — the primary source.

The fact files live in the memory vault, in the `reference/` folder. A reference letter maps to a note (the note names are literal and contain Cyrillic):

| Reference | Vault note (`<vault>/reference/`) |
|---|---|
| `[K]` | `Факты спеки тестера SING-36_ tickets.md` |
| `[T]` | `Факты спеки тестера SING-36_ transcripts.md` |
| `[M]` | `Факты спеки тестера SING-36_ mechanism.md` |
| `[C]` | `Факты спеки тестера SING-36_ critique.md` |

Their conclusions are duplicated in the Verdicts of tickets SING-37..39 and SING-41.

## Contents

1. Problem, goals, economics
2. The `tester` role, boundaries, the lead's light check, levels T0/T-lite/T-full
3. Testing paradigm
4. Protocol of distrust
5. Affected areas and decisions on expensive runs
6. Inputs (the "Environment" section of the brief) and outputs
7. Environment and hygiene
8. Model, effort, maxTurns, tools
9. Integration into the workflow and the board, lifecycle, rule changes, rollout plan
10. Metrics and the pilot
11. Questions for the owner and decisions
12. Appendix: where the `tester.md` text lives

---

## 1. Problem, goals, economics

### 1.1 What happened in SSD-1

| Fact | Number | Source |
|---|---|---|
| Returns review → in-progress | 32 across 28 tickets, 17.6% of 159. This is a **lower bound**: returns made before the review status (SSD-21, SSD-27) are not recorded as a transition | [K §8], [C Q1] |
| Returns because the executor's tests did not catch the lead's plant | 11 tickets: SSD-26, 27, 33, 47, 81, 84, 115, 131, 141, 145, 153 | [K §1.1], [T §2.3], [C Q1] |
| Tests green while the criterion is unmet; found by the lead's browser scenario | SSD-127, 78, 8, 93, 81; a P0 data loss in SSD-21 | [K §1.2], [T §2.1] |
| Tests that pass under a consistent breakage or under any behaviour | `--passWithNoTests` (SSD-52) and a condition-based self-skip — under any behaviour; an expectation taken from the code under test (SSD-47, SSD-119) — under a consistent breakage | [K §1.5] |
| Plants in the lead's verdicts | 121 of 159; "clean copy" — 123 | [K §8] |
| Plants per acceptance | 4–9 at the start of the corpus, 15–34 later | [K §5], [T §4] |
| Who wrote the tests | all unit tests — the coder (105 runs). The "tester" role — the same `coder` with a note in the Goal, about 19 tickets, sonnet medium | [K §4] |
| The tester (a coder in the tester role) found product defects | SSD-41 (34 red, `constructor`/`__proto__`), SSD-42 (D1: file and manifest out of sync, 4 red → return), SSD-43 (Tab trap), SSD-44, SSD-46; audits → SSD-72, 92, 119 | [K §2], [K §4] |
| The opus review found what the tests and plants did not cover | the `.PERSISTED-SCOPE` case (SSD-132), `ſ` (SSD-138), 8.3 `SINGUL~1` (SSD-160), `PERSIS~1` (SSD-162). For SSD-153 the lead's acceptance with plants passed green, but K1 was not covered by the plants; three iterations | [K §1.4], [T §3.5] |
| Green locally, red on CI | SSD-118 (absolute time thresholds) | [T §2.7] |
| False conclusions of the acceptance itself (all by the lead) | a port taken by a neighbour (SSD-44); a plant that did not apply (141-m); a non-equivalent plant (SSD-45 Q6); `false && a` (SSD-153); `EXIT=127`; machine sleep; a shared tmp between two acceptances | [T §2.8–2.9] |

### 1.2 The contradiction in the lead's role today

- The rubric forbids the lead any work ("no code", `team-lead/SKILL.md:10`) but in the same place hands them the plants (`:101`).
- `docs/process.md` §1 forbids the lead to write tests.
- In fact the lead wrote `scnNN.mjs` scenarios, `lead*.spec.ts` and 7–34 plants per acceptance [T §6.6].

The spec **narrows this contradiction, it does not remove it**: on T-full the lead keeps one plant of their own (§2.4). Removing it entirely is question Q4.

### 1.3 Goals

1. **The coder does not check themselves.** The correctness and completeness of the tests is proven by a separate agent that takes nothing on trust. This is the owner's request [T §1.1, §1.9].
2. **Replace the lead's heavy acceptance on behavioural tickets.** Scenarios, mass plants, regression and audit go to the tester. The lead keeps the light check (§2.4).
3. **Two separate check results.** Product correctness (scenarios) and test completeness (plants, audit): plants measure the tests, while scenarios find the defects [T "Observations" 2].
4. **Cost proportional to risk** — levels T0/T-lite/T-full [C K4].
5. **Every run passes a validity check** (§7.2) [T "Observations" 3].

**Non-goals:** code and security review (`reviewer`), document reconciliation (`validator`), root cause (`investigator`), fixing product code.

### 1.4 Economics: now and with the tester

The units differ and cannot be added. The executor's output is output tokens per run. The lead's cost is the number of their requests × about 450 thousand context tokens each (`team-lead/SKILL.md:127`). Board commands make up 14–25% of the lead's requests (same place) [C M4].

| Item | Now (SSD-1) | With the tester | Source / status |
|---|---|---|---|
| Coder | ≈ 48 thousand output tokens per run (5.07 million / 105), median 4 min | unchanged; the coder no longer writes tests above the unit level | [T §4] |
| Tester per ticket | none (11 tester tickets: ≈ 75 thousand, median 9 min, sonnet medium) | T-lite: ≈ 50–100 thousand (≈ 1–2 coder runs), a hypothesis from the 11 past runs. T-full: ≈ 100–200 thousand (≈ 2–4 coder runs) — **measure in the pilot** | [T §4], [C K1] |
| Opus review | 4 runs, ≈ 75 thousand, median 7 min; risk class only | unchanged: T-full only, in parallel with the tester | [T §4] |
| The lead's acceptance on a behavioural ticket | clean copy, 2–3 background commands, 4–34 plants, own scenarios, regression, full e2e. The number of requests per acceptance is **not measured** | light check: reading the report by ranges, re-running 1–2 commands, reconciling the trace, one plant on T-full. Estimate 5–12 requests — **measure in the pilot** | [T §4]; baseline — §10 |
| The board for the lead | ≈ 4–5 calls per ticket (start, jev, assign, accept) | +≈ 5 per check ticket (new, start, assign, move, accept) | [C K1], [C Q5] |
| Errors of the acceptance itself | 9+ episodes of false conclusions by the lead, each cost re-runs | pass to the tester; the lead catches them with the light check | [T §2.9] |
| Limit interruptions | acceptances were cut off mid-way (SSD-43, 78, 141) | the tester has a handoff, the lead works shorter | [K §6], [T §4] |

**Conclusion.** If a tester with the full protocol is put on every behavioural ticket, then on ~100 such tickets of the epic it will cost more than all the coders together [C K1]. Hence the levels, and T0 stays without a tester. The saving on the lead's side is a hypothesis, and the pilot tests it (M7). If M7 is not confirmed, the price of the tester remains quality (M1–M3), and the owner decides.

---

## 2. The `tester` role

### 2.1 What it does

1. **A test plan from the criteria and the specification.** Every case traces to a criterion (`docs/process.md:14`, `:74`). Real independence from the implementation exists only for a plan made before the code (pre-code plan, §9.2 — superseded there on 2026-12-24). In T1 the brief already carries the diff, so "plan before reading the code" is a discipline, not a verifiable fact [C Q4 item 8].
2. **Tests above the unit level** — in its own copy. Those in `tests/**` are carried over in a single step at the end (§4.5) if the check ticket has `owns` [C Q2].
3. **Scenarios + and −** on the real flow: browser, `?storage=session`, the window self-check. Only this caught SSD-21, 90, 127, 78, 81 [T §3.4].
4. **Re-verification of the coder's claims** (§4.1).
5. **Plants only in its own copy** (§4.3).
6. **Audit of the unit tests:** once per stage (`docs/process.md:77`), plus targeted on T-full over the changed test files (§4.4). The "T-full only" part is superseded by the owner's decision of 2026-12-24: on T-lite and T-full the tester checks every test the coder added or changed for being fitted to the code (`tester.md` Step 3). The hardenings SSD-72, 92, 119 grew out of the stage audits [K §4], [C K4].
7. **Affected-areas analysis** for decisions on expensive runs — with a record (§5).
8. **Defects are ticket candidates.** The witness test stays in the copy and in the report (§4.5).
9. **`НЕ ПРОВЕРЕНО`** (NOT VERIFIED) for platforms, GUI and manual steps [K §6].

### 2.2 What it does not do

- Does not edit `src/**`, `src-tauri/**` or the product configs (`docs/process.md:10`). If a `data-testid` or an observability hook is needed, the tester writes a request to the feed and a question to the lead, and the lead passes it to the coder [C Q4 item 6].
- Does not commit and does not touch git except to read (`brief-common.md` item 3). Does not change the ticket status.
- Does not plant in the shared tree — a rule after SSD-108 [T §5.3].
- Does not decide business logic: the node order in SSD-41 was decided by the lead [T §6.3].
- Does not assess tests that became obsolete by the owner's decision (self-linking in SSD-44/89) [T §1.8].

### 2.3 Boundaries

| Role | What belongs to it | How it touches the tester |
|---|---|---|
| **coder** | Code in `owns`, unit tests alongside, "red before the fix" for their own unit tests (`brief-common.md` item 13) | Does not write tests above the unit level. Currently `coder.md:55` contradicts `process.md:10` [M "Gaps" 10] — the fix is in §9.5 |
| **reviewer** (opus) | Reading code: correctness, security, platforms. Found all four fs holes [K "Observations" 6] | **Independent of the tester.** Neither waits for the tester's report nor quotes it; does not assess mutation completeness. The lead merges both reports [C Q2] |
| **validator** | Reconciling documents with code (SSD-143) | Documents belong to the validator; whether the checklist steps are executable belongs to the tester |
| **critic** | Attack on the plan before the code (`critic.md:72`) | The pre-code plan is an input to the critic on T-full |
| **investigator** | Root cause | The tester localises a defect to a minimal reproduction and a level |
| **lead** | Criteria, check level, decisions, the light check, the verdict, the commit, the full run at the wave boundary | §2.4 |

### 2.4 The lead's light check: the tester is not trusted either

The tester's report is an executor's report: "A retelling of the report is not a check" (`team-lead/SKILL.md:82`). Anyone who plants makes mistakes: all the examples of false conclusions in SSD-1 are the lead's [T §2.8–2.9] [C Q1]. The light check:

1. **Re-run 1–2 commands from the report.** The lead compares exit codes and numbers. The run happens in the tester's copy after checking the sha of its inputs against the brief (§7.2); there is no need to build their own copy.
2. **Reconcile the trace.** Every criterion has a test case with a result or `НЕ ПРОВЕРЕНО` plus a reason. The "what was not run" section has been read.
3. **On T-full only: one plant of their own.** Using `plant_swap`/`plant_run` from the acceptance library (`tools/acceptance/acc-lib.sh`) in the tester's copy with `ACC_S` = the tester's S from the brief (another `ACC_S` is refused, exit 9), with their own line that is not in its table. The target is a number from the criterion or an `a || b` branch. If the plant stays green, the check ticket goes back to the tester; this is metric M1 [K "Observations" 1–2].

On T0 the lead checks as now: with their own run and their own numbers (`team-lead/SKILL.md:82`).

### 2.5 Check levels

> Superseded by the owner's decision of 2026-12-24 (`2026-12-24-refinement-phase-design.md`) in part: the level is written in the ticket's frontmatter, there is a fourth value `check`, and every T-lite / T-full ticket is refined before code (phase 2.5).

The lead picks the level in the brief from explicit signs. The T-full signs outrank the T-lite signs.

| | **T0 — no tester** | **T-lite** | **T-full** |
|---|---|---|---|
| Signs | only documents or configs without behaviour; a refactoring where behaviour is byte-for-byte the same (snapshots or outputs before and after are equal) | UI and logic behaviour without T-full signs: layout, texts, small fixes (example SSD-93) | data and data loss, fs, permissions and capabilities, Rust, security, concurrency and races, window closing, P0/P1 with state |
| Tester | none; the lead checks themselves, documents — the validator | scenarios + and − for every criterion, re-verification of the coder's claims, "red before the fix" | everything from T-lite + plants from the P4 table + an exploratory charter + a targeted audit + repeats for races |
| Plants | — | 0–3: on the numbers and branches of the criterion | from the P4 table (§4.3) |
| Suites | — | cheap suites in full (§5.1) | cheap in full + expensive by the §5.3 decision |
| Unit-test audit | per stage | per stage + the coder's added and changed tests (2026-12-24) | per stage + the coder's added and changed tests + the 13 items of §4.4 |
| Opus review | — | — | in parallel, independent |
| effort / call budget | — | medium / ≤ 40 | high / ≤ 60, then handoff |
| Lead after the tester | — | §2.4 items 1–2 | §2.4 items 1–3 |

A wrong choice of level is a miss. So in case of doubt the higher level is taken, and the level is recorded in the brief and in the Verdict.

---

## 3. Testing paradigm

### 3.1 The project's pyramid and level choice

| Level | Where | What it sees | Limit |
|---|---|---|---|
| Unit (vitest) | `src/**/*.test.ts(x)` | logic, numbers, branches | does not see StrictMode, focus, layout, closure freshness (SSD-81, 127, 78, 115) |
| Integration and contract | `tests/format`, `tests/storage`, `tests/export` | the format by a second means (Ajv against Zod), storage on a real FS | no window |
| E2E (Playwright, web build, in-memory storage) | `tests/e2e/**`, 240 tests, about 1.5 min | the user flow, focus, keyboard, layout, `?storage=session` | not a real window and not a real disk (`test-plan.md:16–17`) |
| Rust `#[test]` | `src-tauri/src/*.rs`, 90 | file writing, permissions, paths | not run in CI [M "Gaps" 5] |
| Window self-check | `SSD_FS_SELFCHECK`, debug build (the self-check function in `src-tauri/src/lib.rs`), modes `denied/grant/persisted` | the real `plugin:fs` commands | can itself be false (SSD-152 C2) |
| Manual checklists | `tests/manual/*.md` | the window, Dock, Cmd+Q, installation, Windows | the owner's results are not recorded [T §1.10] |
| CI | `ci.yml`, ubuntu | another machine | snapshots are skipped, no `cargo test` |

**Level-choice rules:**

- **R1.** A test goes on the lowest level where the oracle sees what the criterion names. If the criterion sounds like interface behaviour, unit tests alone are not enough (SSD-127) [K §1.2].
- **R2.** Code with state and races gets 3–4 scenarios on the real flow before the plants (b223fe11 14:34, SSD-21) [T §2.1].
- **R3.** A defect from a high level gets a regression on the lowest level that reproduces it. The scenario stays if the low test did not go red on the original defect (SSD-115) [K §1.1].
- **R4.** The format is checked by a second mechanism; the references are written by hand (`test-plan.md:23–24`).
- **R5.** OS, FS and permissions: a Rust test + self-check + opus review. A branch for a foreign OS is not caught on macOS (w7, SSD-153 → SSD-163) — `НЕ ПРОВЕРЕНО` [K §5].
- **R6.** A snapshot needs an explicit threshold: 0.2 YIQ missed a hue change, `threshold: 0` is needed (SSD-145). Snapshots — darwin only (SSD-43) [K §6].
- **R7.** Time: no absolute thresholds — calibration per machine, acceptance after CI (SSD-118 → 130; 8cfff387 10:39) [T §2.7].

### 3.2 Test design techniques

| Technique | Rule | Basis |
|---|---|---|
| Equivalence classes | List classes, not examples. Paths: case, NFD, `ſ`, 8.3, symlink, slash. Keys: `constructor`, `toString`, `__proto__` | SSD-138, 144, 153, 41 |
| Boundaries | A number in the criterion — a test on both sides and a plant on the number itself (5000 → 50000) | SSD-131, SSD-47 [K "Observations" 2] |
| Decision table | A row per combination of conditions; for `a \|\| b` — a plant on the whole condition, then on each branch | SSD-92, 45, 153 [T §2.8] |
| State transitions | Allowed and disallowed transitions, including interruption (undo during a write, Cmd+Q) | `test-plan.md` §4; SSD-21, 50 |
| Pairwise | If the axes (theme × language × width × storage) do not fit the budget — pairwise coverage, with the dropped ones recorded | [external practice]; axes of SSD-78, 145 |
| Scenarios + | The criterion's path to an observable result, including a reload | SSD-90 [T §3.4] |
| Scenarios − | Cancel, write error, repeated input, a modal on top, loss of focus, invalid input. At least one − for each + | SSD-26, 127; `process.md:75` |
| Exploratory testing (T-full) | A charter "Explore <area> with <means> to learn <risk>" — up to 10 calls, notes go into the report | [external practice: session-based testing]; an analogue — the lead's scenarios (SSD-21/90/127) |
| Error guessing | A pass through the §3.3 catalogue: "applicable / not" | [K §2], [T §5.8] |

**Scenario template** (from SSD-21 [C "Gaps"]): precondition → steps → oracle (what is visible and where) → what is on disk or in storage after a reload → repeats.

### 3.3 The error-guessing catalogue

The catalogue came from the history of SSD-1. At rollout it must be moved into the project's `docs/test-plan.md` (§9.6). Until then it is passed in the brief.

1. StrictMode: double initialisation, the test hook misses (SSD-81).
2. A stale closure or ref (SSD-115).
3. Radix: `aria-hidden` on `#root`, the focus trap, RadioGroup needs `press(key,{delay:80})` (SSD-8, 43).
4. Keyboard layout: `KeyS` versus Latin (SSD-45 Q6).
5. Prototype keys (SSD-41).
6. Case, Unicode and 8.3 in paths (SSD-132, 138, 160, 162).
7. The order of lines around a flag on write (SSD-21).
8. Text truncation and `min-w-0` (SSD-78).
9. An invisible element with `data-testid` (SSD-33).
10. Time thresholds and the probability of a false red (SSD-118, SSD-72).
11. A test's dependence on order — checked with `-t` one at a time (SSD-92).

### 3.4 Manual and automatic

- **M1.** Everything with a mechanical oracle is automated. By hand — where there is no driver (the Tauri window, `test-plan.md:17`), where an assessment against the mockup is needed (SSD-26, 93), and installation.
- **M2.** The window without a human: `CGWindowListCopyWindowInfo` + `screencapture -l <id>` + the self-check (26133b6d 11:00). With a locked screen such a check is invalid [T §3.4, §5.5].
- **M3.** A manual checklist: the tester walks the automatable steps. The rest it hands over as a **list of steps for a human**: step, expected result, an empty result field. A step not walked is `НЕ ПРОВЕРЕНО`, not "accepted" (SSD-106) [T "Observations" 10].

### 3.5 The tester's reasoning

- **O1. The oracle is independent of the code.** The expectation comes from the specification, from a number worked out by hand, from a second implementation, from the HEAD reference (SSD-114 sha256). An expectation taken from the same code checks nothing (SSD-47, SSD-119) [K "Observations" 3].
- **O2. Observability.** First name what the test sees. If there is nothing to see with, that is a contract request through the lead, not a guess. The hook is also checked: SSD-81 missed in 3 runs out of 4 [T §2.12].
- **O3. "What would break this test".** Every test has a named breakage verified by a plant (`process.md:78`; `AGENT_SHARED_PREAMBLE.md` §2).
- **O4. Green ≠ execution.** The path must be called from the composition root (`AGENT_SHARED_PREAMBLE.md` §7).
- **O5. Absence — with a control** (`AGENT_SHARED_PREAMBLE.md` §2).
- **O6. Stability.** New tests — `--repeat-each=3`, race scenarios — 4–6 times [K §3], [T §2.12].

---

## 4. Protocol of distrust

### 4.1 The coder's report — unverified claims

A table: claim → how re-verified → whether it matched.

- Exit codes and numbers — by re-running in the copy.
- "The test checks X" — open `file:line`. The SSD-89 tester claimed a check of a class that is not in the tests [T §2.4].
- "Red before the fix" — reproduce it yourself (§4.2).
- If the coder named a gap themselves (SSD-114, SSD-110), that is a hint about where to look, not a closed question [T §6.1].

### 4.2 "Red before the fix" — for the right reason

- A new check runs on a copy of HEAD without the fix and goes red **on the oracle assertion** — with the expected message or assert. A missing element, a selector timeout or an import error do not count. The report quotes the failure line (`brief-common.md` item 13; SSD-127, 43, 98) [C Q4 item 4].
- A test for unchanged behaviour is labelled "regression, green before the fix"; red is not required of it.
- For a bug, the defect is first reproduced on HEAD with a scenario.
- If the new command does not exist on HEAD, write "did not exist before the fix" and put in a plant that brings the vulnerability back (SSD-153 pa) [M §D].

### 4.3 Plants

**Where.** Only in the tester's copy: `git archive <BASE_SHA>` + the fix files **by the DIFF file** (`lead_diff`: `git diff --name-status` plus the coder's untracked files as `A`; the coder may not `git add`, so a hand-written `git diff` would lose his new files and a rename made without git would be a lone D), where D — delete in the copy, R — rename [C Q4 item 5]. The folder is not a git repository and is not inside the repository. A bash script on the engine's acceptance library `tools/acceptance/acc-lib.sh`: the copy is built by `copy_from_base`, plants go through `plant_swap`/`plant_restore` or the whole cycle `plant_run`, and the run is closed by `copy_inputs_intact` and `src_untouched` [M §B]. zsh does not fit: the list does not split, and plants went into the repository (71eeb543 15:09) [T §3.2]. Nobody plants in the shared tree [T §5.3].

- **P1. The plant applied** — `plant_swap` checks it (it returns 1 if the file did not change or already differed from `inputs.sha`), and `plant_run` returns 1 in that case; otherwise the plant does not count (141-m).
- **P2. Name = action.** Before concluding "does not catch", the tester reads the place of the plant and the paths around it (c9c2a30f 19:44).
- **P3. Each branch separately:** first the whole condition, then each branch (SSD-153) [T §2.8].
- **P4. The T-full table:**
  - every number and limit of the criterion;
  - every failure branch;
  - a deleted function body;
  - "expectation from the same code";
  - a degenerate return (`&[]`, `count:0`, `pid 0`);
  - a disabled side effect (`fsync`, `addEventListener`) (SSD-131, 47, 141, 26, 109, 33).
- **P5. Your own scenarios go under a plant too** (cc65ce71 12:34) [T §2.10].
- **P6. An equivalent mutant** is recorded with a reference to the code and does not count as a miss (SSD-78, 112, 131, 139) [K "Observations" 10].
- **P7. Exit codes.** `EXIT` 1 or 101 — red. 126/127/99 — invalid: the library marks such a run `INVALID` and returns 99 (`run`, `plant_run`; 3251913b 17:50).
- **P8. Portions.** No more than 7 e2e plants in one background command, a separate tmp for each acceptance [T §2.9, §5.3].
- **P9. Total** "caught N of M"; for each green one — "add a test" or "accept with a note + a P3 ticket" (SSD-109 → 141) [T §3.7].

### 4.4 Audit of the unit tests (once per stage; the coder's tests on every check; the 13 items on T-full)

The earlier scope (targeted on T-full only) is superseded by the owner's decision of 2026-12-24: the coder keeps the unit tests, the tester does not trust them either. On T-lite and T-full it derives each expected value itself, verifies changed and deleted assertions against the base and runs a plant on the coder's tests alone (`tester.md` Step 3). The list below is the wider sweep of T-full and of the stage audit.

For each item: "found (`file:line`)" or "not found + a control".

1. The expectation is computed by the code under test (`test-plan.md:28`; SSD-47, 119).
2. Only the call of a mock is checked (`test-plan.md:26`).
3. There is no negative case.
4. The test passes with the function body deleted.
5. `expect(` became fewer — counted per file (SSD-99, 72).
6. `skip`, `only`, `fixme`, `test.fail` without a ticket, `waitForTimeout`, a conditional `return`, an `src` import in e2e (SSD-46, 72, 123).
7. `--passWithNoTests` (SSD-52).
8. Absolute time thresholds (SSD-118/130).
9. Randomness without a calculated probability of a false red (SSD-72).
10. Dependence on order (SSD-92).
11. A default snapshot threshold or a snapshot without assertions (SSD-145; `test-plan.md:25`).
12. "Translated", verified with a single key (SSD-72).
13. A self-skip when the target is missing; growth of `skipped` (`AGENT_SHARED_PREAMBLE.md` §2).

### 4.5 Where the tester's tests live

- The tester writes and runs tests **in the copy**. If the check ticket has `owns` (`tests/<area>/**`), the green tests are carried over into the shared tree in a single step at the end, after the verdict. Until then the shared tree does not change: the SSD-43 tester's unfinished files broke neighbours' typecheck [C Q2].
- **A witness test of a product defect** (red) lives only in the copy and in the report: path, steps, expectation and fact, EXIT, the failure line. It reaches the shared tree only after the lead's bug ticket — with `test.fail('SSD-M')` or together with the fix. A red test in the tree would break the review (`reviewer.md:20`), the neighbours' runs and the commit [C Q2].

---

## 5. Affected areas and decisions on expensive runs

### 5.1 An honest frame

- **Cheap suites are always run in full.** Full e2e takes about 1.5–1.6 min for 194–240 tests, CI 10 min 12 s [T §4]. The time of the full vitest run (2511) was not measured; the pilot will take it. The "huge suite" premise is not yet confirmed by the facts [C Q3].
- **e2e do not import `src`.** In `tests/e2e` an import was found in one file (`live-harness.js`); the control is 15 files in `tests/format` and `tests/storage`. So neither the code graph nor `--only-changed` will link a change in `src` to the e2e specs [C Q3].
- **The code graph is off globally:** `code_graph_enabled: False` (`singularity/config.py:238`), `mb code impact` answers EXIT=2. Also outside the graph: Rust, CSS tokens, locale JSON and capabilities. Whether to enable the graph is question Q9.
- **What the affected-areas analysis is for, then:** (a) what to write and where to put scenarios; (b) where to put plants and exploration; (c) decisions about the expensive (§5.3).

### 5.2 How the tester builds the affected area

1. The DIFF file (`lead_diff`: `git diff --name-status <BASE_SHA>` plus the untracked files) + the ticket's `owns` and `contracts`.
2. Importers by the layer map (`process.md` §2). `model` is the bottom: everything imports it. `app` is the composition root: it imports everything, and a change in it touches the whole build. `editor` is imported by `canvas` and `features`. As an aid — `depcruise --affected <rev>` (dependency-cruiser 18.9.0 is in the project) [C Q3]. `mb code impact` — only if the graph is enabled (Q9), and with a record of freshness and `unresolved_candidates`.
3. Links that imports do not see. This is the **"Impact map" — a section of `docs/test-plan.md`, created at rollout** (§9.6). Until it exists the list goes in the brief:
   - `*.gallery.tsx`, `src/ui` → the gallery's pixel references, darwin only (SSD-68, 93 → 98/134);
   - Radix Dialog/Select → the export and settings windows (SSD-8, 31/93);
   - sheet/editor → the 6 sheet regression scenarios [T §4];
   - tokens and themes → colour snapshots with `threshold: 0` (SSD-145);
   - `src/i18n` → the locale tests;
   - `src/storage` → the save e2e, the contract suite, the self-check;
   - `src-tauri/**`, capabilities → `cargo test`, the self-check, the opus review;
   - test configs, `package.json`, fixtures → everything (SSD-52);
   - time thresholds → CI (SSD-130).
4. If there is no map and the link is unclear, the decision leans toward the wide: more scenarios and plants, not fewer.

### 5.3 Decisions on the expensive

| Expensive | When yes | When no — with a record |
|---|---|---|
| Plants × suite | T-full — per the P4 table; T-lite — up to 3. Each plant runs the narrowest suite that must catch it: the module's unit file, an e2e folder from the map | on T0 there are no plants |
| Repeats (`--repeat-each=3`, races 4–6) | new tests; code with races | changes without state |
| Window self-check, 3 modes | `src-tauri/**`, capabilities, on-disk storage | a web-only change, verified by `cmp` |
| `cargo test --locked` | any `src-tauri/**` (outside the graph) | Rust did not change byte for byte |
| Platform builds and rc tags | release tickets (SSD-109, 141) | others |
| Waiting for CI | time thresholds, machine-dependent tests (SSD-130) | — |

**A selective run of a cheap suite** is allowed under one condition only: the product code (`src/**`, `src-tauri/**`, build and test configs) is **byte-for-byte unchanged** relative to the accepted full run. This is verified by `cmp`/sha. An example is SSD-84: only a unit test changed [K §5], [C Q3].

**The full run at a wave boundary or before a push** is done by the lead. It was the lead who caught regressions between tickets: SSD-68, 93, 74 [K §5], [T §4].

### 5.4 Recording the decision

```
## 0. Объём прогона
Level: <T-lite|T-full>. Base: <sha>. Changed: <N> (D/R: <list>).
Cheap suites: in full | selective — product code byte-for-byte the same (cmp: <files>).
| Expensive | Doing it? | How much | Why (area/map/rule) |
Not doing and why: <lines>. Risk of the choice: <what it may miss>.
```

---

## 6. Inputs and outputs

### 6.1 The tester's brief

**The "Environment" section** is mandatory: the agent knows no paths except those in the brief [C Q4 item 1].

| Field | Example |
|---|---|
| `TICKET`, `CHECK_TICKET` | `SSD-170`, `SSD-171` |
| `LEVEL` | `T-lite` / `T-full` |
| `REPO` | `<path to the product repository>` |
| `BASE_SHA` | the HEAD sha the coder worked from |
| `DIFF` | the path to the name-status file, written by the lead at the moment of the coder's verdict with `lead_diff <ACC_REPO> <BASE_SHA> <out>` (`<out>` a new file inside `S`): `git diff --name-status <BASE_SHA>` plus the files git does not track as `A` lines (the coder may not `git add`; a rename without git is D + A). A second take gets a new name |
| `DIFF_SHA` | the path to the sha file of the DIFF files, made by the lead from the same DIFF file with `diff_sha <ACC_REPO> <DIFF> <out>` (`<out>` inside `S`). The tester checks the copy against it with `src_matches_brief <COPY> <DIFF_SHA>` right after `copy_from_base` (a mismatch: `INVALID`, return 99, stop and report); `src_untouched <COPY>` at the close catches a later drift of the shared tree |
| `ACC_PROJECT_CONF` | the path to the project's acceptance config (`ACC_S`, `ACC_REPO`, the dependency links, the stand); the tester reads it, never edits it |
| `S`, `COPY` | the tester's folder in the scratchpad and the copy's path inside it |
| `ACC_LIB` | the path to the acceptance library (`tools/acceptance/acc-lib.sh` in the engine repository; a stable location — Q11) |
| `ACC_PORT` | one of 1461–1468. 1420 is forbidden by `brief-common.md` item 8 after the owner's complaint, 1451 belongs to the lead [T §5.1] |
| `COMMANDS` | unit, integration, e2e (with a config on `ACC_PORT`), cargo, self-check — as strings |
| `KNOWN_FAILURES` | known failures with ticket IDs (SSD-134 and the like) |
| `CODER_REPORT` | the path, marked "UNVERIFIED" |
| `IMPACT_MAP`, `DEFECT_CATALOG` | the path to the sections of `test-plan.md` or "none — see the brief" |
| `BUDGET` | calls (40 / 60) and the walls of expensive runs |
| `REVIEW_PARALLEL` | yes/no (T-full) |
| `REPORT` | `$S/reports/<CHECK_TICKET>.md` |
| `NEIGHBOURS` | ticket and agent IDs |

Besides the environment, the brief contains: the criteria and the specification (the only source of expectations), the contracts (`data-testid` per `test-plan.md` §4), the check ticket's `owns` (or "none — copy only"), and the pre-code plan if there was one.

### 6.2 The report `$S/reports/<CHECK_TICKET>.md`

0. Run scope (`Объём прогона`, §5.4).
1. The test plan marked "before the code", "after the code" or "from the pre-code plan".
2. Trace: `| Criterion | Cases | File:line (copy) | Level | Result (EXIT) |` — no empty rows.
3. Scenarios + / − / exploration per the §3.2 template.
4. The coder's claims.
5. Audit — always the check of the coder's tests; the 13 items on T-full and the stage audit (2026-12-24, replaces "T-full and the stage audit only").
6. Plants (`Подсадки`): `| id | File:line | Action | Target | Applied | Result | EXIT |`, "caught N of M", equivalent mutants. The "Applied" column holds the library's applied-check result (`plant_swap` returned 0).
7. Commands: EXIT, duration, validity (§7.2), failure lines for "red before the fix".
8. Candidate defects: steps, expectation and fact, level, class (`S1`–`S4` or `Q`, §6.3), the signs behind it, the path to the witness test in the copy.
9. Observability requests to the coder (through the lead).
10. Steps for a human (checklists).
11. `НЕ ПРОВЕРЕНО` and residual risks.
12. Questions.
13. Background processes and the port.

**The final line:** `ПРИНЯТЬ` / `ВЕРНУТЬ КОДЕРУ` + ": <what>" / `ПРИНЯТЬ С ЗАПИСЬЮ` + ": <gap → ticket>" + the confidence Summary Line.

**The reply to the lead** (the return hook reads only the reply text, never the report file) opens with two lines, the section titles written literally:

```
Объём прогона: <level, base, what ran / did not run>
Подсадки: поймано N из M (<equivalent mutants>)
```

then the report path and a summary of up to 15 lines (as in `singularity/agents/tester.md`, Report). Every finding line of the summary starts with its class.

### 6.3 Severity and route: the reasons

The scale, its signs, the route and the S→P table are defined once, in `singularity/agents/tester.md` (Severity and route, §12); this section gives the reasons and does not copy them.

- **Why a fixed scale.** In the pilot (SING-51) the lead already used S levels ad hoc and chose the route by hand: SSD-174 D1 = S2 → a return; SSD-202 F1 = S3 → a new ticket SSD-205 (outside the zone, present on BASE); SSD-176 F1 = S3 → a return; S4 remarks → the Verdict. Now two things fix the route: the class and whether the finding is inside the ticket's criteria zone.
- **Criterion or gate failure returns (lead decision 2026-12-08, SING-68).** An in-zone finding that contradicts an acceptance criterion, or fails a DoD gate (tests, typecheck, lint, build), always goes back to the coder, whatever its S; a ticket whose criterion fails cannot be accepted with record. Accept with record applies only to in-zone S3–S4 findings that break no criterion and no gate. This is why SSD-176 F1 (S3, `npm run typecheck` EXIT=2) was returned.
- **Why Q is a separate class.** A divergence of look or a decision outside the criteria (SSD-201, SSD-200) is not a defect and not the coder's to fix; mixing it into S levels sends the coder to guess a business decision, which §2 of the preamble forbids. A contradiction of a written criterion is a defect, so it can never be Q.
- **Why the lead confirms S.** The tester sees the code; the lead holds the owner's decisions and the priorities. S1 on a rare input (an edge id `constructor`) and S3 on a narrow race (SSD-205) are exactly the calls where frequency matters, so the reason of a change is written in the Verdict (`team-lead/SKILL.md` §6) and stays auditable.
- **Priority.** The S→P mapping is a table in `tester.md`, so a ticket's priority follows from the confirmed S and not from the mood of the session; `Q` has no priority, it goes to the owner.
- **Label.** A new ticket for an outside-zone finding carries `ИСТОЧНИК: <ID>`, the ticket in which the tester found it (SSD-198, SSD-200 did so in the pilot). It counts as M3 (§10.2) only when the finding is in that ticket's own area.

---

## 7. Environment and hygiene

### 7.1 Preflight

1. The copy is built by `copy_from_base` from `BASE_SHA` + `DIFF` (D/R accounted for). The guard passed. **The shas of the copy's inputs are recorded** by the library in `<copy>.inputs.sha` (and the shared-tree shas of the DIFF files in `<copy>.src.sha`).
2. `ACC_PORT` is free (`lsof -nP -iTCP:$ACC_PORT -sTCP:LISTEN` is empty; the library's `port_free` does the same); Playwright with `reuseExistingServer:false`, configs outside the repository (`brief-common.md` item 9). A port taken by a neighbour sends Playwright to someone else's server (7db561d7 18:53).
3. Runs longer than 10 min go under `caffeinate -s -t <sec>` [T §2.5].
4. Rust: `. $HOME/.cargo/env`, your own `target` folder [T §2.6].
5. Only your own processes, by PID (0da9fe12 13:03). Environments with other people's services are not started without a brief (the owner's OrbStack and postgres, SSD-86) [T §1.7].
6. GUI steps are not performed with a locked screen [T §5.5].

### 7.2 Run validity

A run is **invalid** if:

- `EXIT ∈ {126, 127, 99}` (the library prints `INVALID` and returns 99);
- the log contains `already in use`;
- the duration is implausible [T §2.5]; a build is suspiciously fast (SSD-157) [T §2.6];
- `pmset -g log` shows Sleep inside the run;
- a plant did not apply;
- **the copy's inputs changed:** `copy_inputs_intact` reports a mismatch of the shas from `inputs.sha` at the closing check, or `src_untouched` reports that the fix files in the shared tree changed against the shas from `DIFF` — meaning the coder or a neighbour edited them during the check (the library's `INVALID` marker);
- the copy became a git repository or ended up inside a repository.

Neighbours' changes in the rest of the tree are a line in the report, not an invalidity [C K3]. An invalid run counts as neither red nor green.

### 7.3 Stale artefacts and platforms

- A known failure is cited with the ticket ID from `KNOWN_FAILURES`, otherwise it counts as new (SSD-84/109 and the gallery references) [K §6].
- Windows and Linux were not run, there is no `cargo test` in CI → `НЕ ПРОВЕРЕНО` [K §6], [M "Gaps" 5].
- Time thresholds — "accept after CI". Without green CI there is no merge (b929e97f 19:48); `gh run list --commit` needs the full SHA [T §5.6].

---

## 8. Model, effort, maxTurns, tools

| Parameter | Value | Rationale |
|---|---|---|
| model | **T-full — opus; T-lite — the model from Jev, else sonnet** (the frontmatter default stays `sonnet`; the lead names the model at the spawn, `team-lead/SKILL.md` §3) | Decision of the owner, 2026-12-08, after the pilot. T-full: sonnet · high took 58, 82 and 93 calls against the norm of 60 (2 of 3 over), opus · high took 39–53 at the same depth. T-lite: opus · medium 33–41 calls (+6–8 for a re-check), sonnet · medium 16–25; both inside the norm of 40. Source: SING-36 feed, 2026-12-08 12:34 (M6). Before the pilot: all findings of the SSD-1 testers came on sonnet medium [K §4] |
| effort | **T-lite — medium; T-full — high** | The level fixes the effort, and at T-full the model too; only at T-lite does Jev give the model, never the effort. medium is confirmed by the facts and by the pilot (M6). high for T-full was a hypothesis and is now confirmed by the pilot: the lead's own plant was green after the tester's ACCEPT in 0 of 6 T-full tickets (M1, SING-36 feed 12:34) |
| maxTurns | **100** in the frontmatter — a hard ceiling | The working budget is set by the brief: T-lite ≤ 40 calls, T-full ≤ 60, then a handoff (`AGENT_SHARED_PREAMBLE.md` §6). Basis: the SSD-45 tester without plants and re-verifications took 42 calls [T §4]. A ceiling of 100 leaves room to finish writing the handoff. SSD-43 was stopped by the **account limit**, not by maxTurns — it is not used as an argument [C Q1] |
| Time | T-lite ≈ 10 min (the median of past testers is 9); T-full ≈ 20–40 min — a hypothesis | The §5.3 budgets are counted in calls, not minutes, except for the walls of expensive runs |
| tools | Read, Edit, Write, Bash, Grep, Glob, Skill, ToolSearch, SendMessage, Monitor, TaskStop | Write/Edit — the copy, the report, carrying tests over. Monitor/TaskStop — background runs. The `src/**` ban is an agent rule, there is no mechanical ban (Q12) |
| background | true | `team-lead/SKILL.md` §8 |

The subagent's Bash permissions for `caffeinate`, `pmset`, `lsof`, `rsync` were not checked [C "Unresolved"]. Check when creating the agent.

---

## 9. Integration into the workflow and the board

### 9.1 Which tickets get a tester

By the level from §2.5. In addition:

- a "tests only" ticket (like SSD-41..47) is done by the tester itself as the executor, and the lead checks it per §2.4 at the T-full level;
- review and spike — without a tester.

### 9.2 The flow

> Superseded by the owner's decision of 2026-12-24 (`2026-12-24-refinement-phase-design.md`): the optional pre-code plan below is replaced by phase 2.5, obligatory for every T-lite / T-full ticket; the coder sees the ticket's scenarios.

```
ready ─► coder (code + unit) ─► report            [coder's ticket: in-progress]
            [pre-code plan, optional: a plan from the criteria before handing to the coder]
                                   ▼
              check ticket ─► tester T-lite / T-full ─► report
              [T-full: reviewer opus in parallel, independent]
                                   ▼
              lead merges the reports ─► light check §2.4
                ├─ ПРИНЯТЬ ─► check → done; coder → review → done
                └─ ВЕРНУТЬ ─► check → blocked; the coder reworks
```

**Pre-code plan** — at the lead's choice on T-full. The tester derives observable scenarios from the criteria, and the lead turns them into verifiable criteria before handing over to the coder (DoR, `process.md` §3 item 2). Basis: SSD-127, and SSD-31/93 — "check for executability BEFORE handing over" [K §7], [T §3.4]. Only the pre-code plan gives real independence from the implementation.

### 9.3 Lifecycle on the board

1. **The coder reported.** The coder's ticket **stays in-progress**: it holds `owns` and the WIP slot. The board checks overlaps only for in-progress (`board.py:163–167`, `:204–216`) [C K2]. The lead takes the shas of the fix files into the brief (`DIFF`).
2. **The check ticket.**
   - `mb note new ticket "Check SSD-N: <topic>" --kind review --parent <epic>` if the tester writes only into the copy (a review does not require `owns`).
   - Or `--kind task --owns tests/<area>/**` if its tests are carried over into the repository.
   - Then `start`, `jev pick`, spawn, `assign`. Cross-links go into the feed of both tickets.
   - **WIP:** for the duration of the check one feature occupies 2 slots out of 4 (`board.py:204–206`). This is the honest price of holding the area; the lead accounts for it when handing out work (Q5).
3. **`ВЕРНУТЬ КОДЕРУ`.**
   - The check ticket → `mb board move ID blocked`: the slot is released, the context stays in the feed.
   - The remark goes to the coder: the same one if its run is < 60 calls, otherwise a fresh one (`team-lead/SKILL.md` §6).
   - The coder's ticket stays in-progress.
4. **Re-check.**
   - The check ticket → in-progress.
   - The same tester via `SendMessage` if its run is < 60 calls. A short run: the changed files (`cmp`), earlier green plants, affected scenarios, cheap suites in full.
   - Otherwise — a fresh tester with the previous report and a new `DIFF`.
5. **`ПРИНЯТЬ`.**
   - The lead merges the tester's report and, on T-full, the review report.
   - Does the light check. `mb board accept` for the check ticket, then the coder's ticket → review → `accept` with a Verdict.
   - Accept is made by separate calls after the check (`team-lead/SKILL.md:84`).
6. **A defect outside the scope.** The lead writes a bug ticket. The witness test is carried over per §4.5.

**The coder ticket's Verdict contains:**

- the level and the check ID;
- the tester's final line;
- "caught N/M";
- the EXIT of the lead's re-run;
- on T-full — their own plant and the review's conclusion;
- "not run: …" and `НЕ ПРОВЕРЕНО` with its reasons.

**What the board checks and what the rule holds:**

| The board checks | The lead's rule (the board does not check) |
|---|---|
| overlap of `owns` and WIP for in-progress (`board.py:204–216`) | the coder's ticket does not go to review before the tester's verdict |
| `blocked_by` on the move to in-progress (`board.py:198–201`) | the coder's ticket does not go to done before the check ticket is done (without `blocked_by`: the coder is not in done) [C Q5] |
| the presence of criteria at ready | the tester does not write into the shared tree before the carry-over; does not touch `src/**` |

### 9.4 Link to the workflow phases

- Phase 2 — the pre-code plan.
- Phase 3 — the coder with unit tests.
- Phase 4 — reviewer, on T-full in parallel with the tester.
- Phase 5 — executed by the tester, the lead accepts with the light check.

`phase-5-verify.md:15–18` refers to `tests/plants.json` and pytest: this mechanism is from another project and is absent in sys-design-app [M "Gaps" 11]. The generalisation is in §9.5.

### 9.5 Rule changes (text to be entered by separate tickets)

**`team-lead/SKILL.md`:**

1. §8, line 101. Kept literally: "A run that swaps files in the repository (plants, mutation) is done only by you, when nobody works in the repository." Appended: "In the shared tree nobody else ever plants. The tester plants only in its private copy outside the repository (not a git repository, guard-checked, built from the DIFF whose sha file the brief carries as DIFF_SHA); at T-full your own single plant goes through `plant_swap`/`plant_run` from `tools/acceptance/acc-lib.sh` in that copy with `ACC_S` = the tester's S (run from a bash script, never by hand-editing)." Applied as in `team-lead/SKILL.md` §8 (the sentence ends there with "Executors run the tests without plants.").
2. §3, the table.
   - The row `code and tests from an explained plan` is replaced with `code and its unit tests from an explained plan | coder | sonnet · medium`.
   - Rows are added:
     - `verification of a behaviour ticket, T-lite (scenarios, claims re-check, ≤3 plants) | tester | model from Jev, else sonnet · medium`;
     - `verification, T-full (plant table, charter, spot audit) | tester | opus · high` (rows as set by the 2026-12-08 decision, §8; the original rows read `sonnet · medium` and `sonnet · high`).
3. §6, after "INDEPENDENT check": "For a ticket verified by a tester (level T-lite or T-full) the independent check is light: re-run 1–2 commands of the tester's report and compare exit codes and counts; check that every criterion has a test case with a result or a NOT CHECKED line; at T-full add one plant of your own, absent from the tester's table, in the tester's copy with `ACC_S` = the tester's S from the brief (another `ACC_S` is refused, exit 9). A plant of yours that stays green returns the CHECK ticket to the tester. T0 tickets are checked by your own run, as before."
4. §2, lifecycle: "A behaviour ticket stays in-progress until the tester's verdict; then it goes to review. The check ticket is `review` (no `owns`) or `task` with `owns: tests/<zone>/**`; on RETURN it goes to blocked, back to in-progress for the re-check. The coder's ticket is accepted only after its check ticket is done — the board does not enforce this, you do."
5. §5, item 14: "A tester's brief carries the Environment section (the field list is in `tester.md`, Role), the DIFF file you write by `lead_diff <ACC_REPO> <BASE_SHA> <out>` and the sha file you make from it by `diff_sha <ACC_REPO> <DIFF> <out>` (`tools/acceptance/acc-lib.sh`; both `<out>` are new files; the tester checks the copy against the sha file with `src_matches_brief`), and the level T-lite/T-full with the signs that set it." (applied in `team-lead/SKILL.md` item 14, shortened as there). Pilot additions, 2026-12-08 (SING-70, rules in §10.4): the lead narrows the `lead_diff` output to the ticket's `owns` before `diff_sha` when tickets run in parallel in one tree; the brief tells the tester to mark every catalog item and to write REPORT before replying; a new item 15 gives the coder's brief its two rules.
6. §6, after the feed labels: the lead confirms or changes each finding's S and writes the reason of a change in the Verdict; the scale itself is not copied there (§6.3; applied in `team-lead/SKILL.md` §6).

**`brief-common.md`.** The file used to lie only in the scratchpad (`/private/tmp/claude-501/s/265743707918/scratchpad/brief-common.md`) and would vanish on cleanup. It first needed a stable place (Q11); the place is now `tools/acceptance/brief-common.md` in the engine repository. Then:

1. item 6 → "`tests/**` is the tester's zone; the coder writes unit tests next to the code".
2. item 6a → "Tester role: `~/.claude/agents/tester.md`; all paths and ports come from the brief's Environment section".
3. item 10a → "A run longer than 10 min — `caffeinate -s -t`; EXIT 126/127/99, `already in use`, sleep — invalid".

**`AGENT_SHARED_PREAMBLE.md` §8:**

- the lines `tester | product-code fixes → coder; root cause → investigator; security reading → reviewer` and `coder | tests above the unit level → tester`;
- tester is added to the list of agents;
- the profile of the return hook for tester: the preamble was read; the report carries the `Объём прогона` and `Подсадки` sections. The hook code was not opened — check at rollout [C "Unresolved"].

**`coder.md:55`:** "Update/add **unit** tests next to the changed code (happy path, edge cases, at least one negative); tests above the unit level belong to the tester when the project has one."

**`reviewer.md`**, section 8: "Reading-level coverage only. When a tester verifies the ticket, do not assess mutation adequacy and do not wait for the tester's report — the lead consolidates both."

**`phase-5-verify.md:15–18`:** "A new gate is proven by a planted violation using the project's plant mechanism (for ticketed work: the tester's plant table in a private copy)." The text keeps the engine's own example as `phase-5-verify.md:15` has it ("In this engine that is a case in `tests/plants.json` …"): `tests/plants.json` is an example of a project's plant mechanism, not a rule for every project.

### 9.6 Rollout plan (what does not exist yet)

1. Create `singularity/agents/tester.md` (done); check the Bash permissions (`caffeinate`, `pmset`, `lsof`, `rsync`) and the profile of the return hook.
2. A stable place for the acceptance library and `brief-common.md` (Q11) — done: `tools/acceptance/` in the engine repository. The library `acc-lib.sh` was rewritten there: `copy_from_base` builds the copy from the base with D/R and records `<copy>.inputs.sha`; the plant functions `plant_swap`/`plant_restore`/`plant_run` and the closing checks `copy_inputs_intact`/`src_untouched` replace the old `mkcopy`/`plant`/`pplant` (see `tools/acceptance/README.md`).
3. In sys-design-app's `docs/test-plan.md` add the sections "Impact map" (§5.2 item 3), "Error catalogue" (§3.3), "Window self-check", "Rust tests", "Levels T0/T-lite/T-full" [M "Gaps" 5–6].
4. Enter the §9.5 changes.
5. Introduce the feed conventions for the metrics (§10.2).
6. The code graph — only by the Q9 decision.
7. Study prior experience in the vault: `01_Genevra_Analysis/agents/agent_manual-local-tester.md` (not studied in SING-37..39) [C M7].

---

## 10. Metrics and the pilot

### 10.1 The baseline and its limits

- Returns are 17.6%, and this is a lower bound (§1.1).
- The lead's plants caused returns in 11 tickets, the lead's browser scenarios in 5.
- After done, defects were found by: CI — SSD-118; the opus review — 4 findings in fs.
- The reason for a return is not written in the feed (`lead: status review -> in-progress`), and the cost of the lead's acceptance was not measured [C Q6].

### 10.2 Metrics taken from the board

Measurability is provided by feed conventions (introduced at rollout). The markers are parsed literally and stay in Russian:

- `ВОЗВРАТ: причина=<tester|lead-check|review|ci|owner|style>` — on every return (the value after `причина=` is the reason);
- `ИСТОЧНИК: SSD-N` — in a bug ticket for a defect missed in SSD-N (the value is the source ticket);
- `ПРИЁМКА: начало` / `ПРИЁМКА: конец, вызовов=<n>` — the lead marks the start and the end of their check, with the number of requests.

| # | Metric | How to take it | Guideline (hypothesis) |
|---|---|---|---|
| M1 | The lead's plant on T-full stayed green after the tester's `ПРИНЯТЬ` | Verdict | 0 out of the number of pilot T-full tickets; each case is analysed |
| M2 | Returns after the tester's `ПРИНЯТЬ`, by reason | `ВОЗВРАТ:` | only a qualitative comparison with 17.6% (see §10.3) |
| M3 | A defect in the ticket's area found after done | `ИСТОЧНИК:`; observation window — until the end of the next wave | 0; each case — a rule into the map or the catalogue |
| M4 | Product defects and weak tests found by the tester and confirmed by the lead, counted by S1–S4 and Q (the S the lead confirmed, §6.3) | report section 8 + Verdict | > 0 on T-full |
| M5 | Regressions after done that were not in the "Impact map" | `ИСТОЧНИК:` + comparison with the map | each one — an addition to the map |
| M6 | The tester's cost by level | the subagent's transcript: calls, output tokens, minutes | T-lite ≤ 40 calls; T-full ≤ 60 |
| M7 | The lead's requests for acceptance | `ПРИЁМКА:` | hypothesis: noticeably fewer than before; baseline — the first pilot tickets (the lead the old way) |
| M8 | Invalid runs counted as a result | selectively during the light check (the tester's self-report) | 0 |

### 10.3 The pilot

- **Sample size — honestly.** On 8–12 tickets 17.6% and 10% cannot be told apart: with a true 17.6%, the probability of getting no more than 1 return out of 10 is about 0.45 [C Q6]. The pilot serves to find gross failures (M1, M3, M8), to take the cost (M6, M7) and to tune the levels, not as a statistical proof.
- **The ticket source is the owner's decision (Q13).** In SSD only SSD-1, 10, 136, 163 are open [C Q6]. Options: the next sys-design-app epic or engine tickets. An agent with ports, Playwright and Rust from the brief, on the Python engine, checks only the portability of the "Environment" section; a separate engine ticket for "portability" is not added.
- **Shadow mode (Q14).** Only on 2–3 T-full tickets, or without it. The lead does the former full acceptance blind, before reading the tester's report. This doubles the cost of these tickets, and the lead's choice of tickets is biased.
- **Course of the pilot.** Rollout (§9.6) → pilot → a note in SING-36 → the owner's decision: accept, tune the levels or effort, reject.
- **Outcome.** The pilot ran on epic SSD-169 (11 tickets and 2 follow-ups, 13 checks by the tester, 2 at T0); the table M1–M8 is in the SING-36 feed of 2026-12-08 12:34. The owner accepted it on 2026-12-08 (SING-36 Verdict): levels T0/T-lite/T-full stay as in §2.5, T-full runs on opus · high, T-lite takes the model from Jev at effort medium (§8). The brief rules the pilot produced are in §10.4.
- **Stop condition:** two M3 cases in a row in an area the tester checked. Then the lead returns to the former acceptance until analysed.

### 10.4 Brief rules from the pilot (SING-70)

Each rule follows an observation of the pilot; the rule text is in `team-lead/SKILL.md` §5 and §6 and in `tester.md` (Step 1, Report). The observations are in the SING-51 feed (time of the entry) and in the SSD tickets.

| # | Rule | Where it lives | Pilot observation |
|---|---|---|---|
| R1 | The coder's brief: no mutations or plants in the shared tree; the tester checks test strength in its private copy | `team-lead/SKILL.md` §5 item 15 | 2 of 4 coders (SSD-172, SSD-173) made mutations and plants in the shared tree to check their own tests; the brief did not forbid it (SING-51 feed 10:54) |
| R2 | With parallel tickets in one tree the coder reports test counts separately, from a run over its own `owns` paths | `team-lead/SKILL.md` §5 item 15 | Coders working in parallel named the test counts of the shared tree, three times in the pilot (SING-36 feed 12:34); e.g. SSD-174 reported 85 tests in 2444 against 84 in 2035 of its own paths, SSD-176 2393 against 1991, and three re-checks were wasted on the gap |
| R3 | The tester marks EVERY item of DEFECT_CATALOG applicable or not applicable, with a reason; an unmarked item is a gap | `tester.md` Step 1; `team-lead/SKILL.md` §5 item 14 | The T-lite tester of SSD-181 never marked the item "prototype keys"; the defect SSD-187 (id `constructor`) reached done and was found by the tester of SSD-185 on a neighbouring ticket; it is the one M3 case of the pilot (SING-51 feed 11:07). `tester.md` already said "mark each applicable or not", and it was skipped, so the rule is now stated as non-skippable |
| R4 | The tester writes REPORT with Write BEFORE replying; the lead checks that the REPORT file exists before reading the verdict | `tester.md` Report; `team-lead/SKILL.md` §5 item 14 and §6 | SSD-191 (T-full) and SSD-192 (T-lite) replied without a report file; SSD-191 wrote it only after a reminder and left a background task running (SING-51 feed 11:31, 11:42) |
| R5 | With parallel tickets in one tree the lead narrows the `lead_diff` output to the ticket's `owns` before `diff_sha` | `team-lead/SKILL.md` §5 item 14 | `lead_diff` does not filter by `owns`; with two parallel tickets in one tree each DIFF would carry the neighbour's files, so the lead cuts the `lead_diff` output to the ticket's `owns` (a grep over the output) and only then makes the sha (SING-51 feed 10:41) |

R5 is a workaround for a tool limit, not a change of the tool: changing `tools/acceptance/acc-lib.sh` is outside the ticket.

---

## 11. Questions for the owner and decisions

"Recommendation" is the lead's proposal, where there is one.

Owner, 2026-12-07: all Q1–Q17 accepted as the lead recommended.

| # | Question | Options | Recommendation | Decision (2026-12-07) |
|---|---|---|---|---|
| Q1 | A tester on every behavioural ticket or by risk | (a) on every one; (b) levels T0/T-lite/T-full, chosen by the lead in the brief | (b) | (b) |
| Q2 | Plants for the executor (the tester) | (a) only the lead, as now; (b) the tester in its own copy, nobody in the shared tree | (b), with the rubric change §9.5 item 1 | (b), with the rubric change §9.5 item 1 |
| Q3 | The check ticket | (a) separate: a review without `owns` or a task with `owns: tests/**`; (b) a stage in the coder's ticket; (c) a new ticket kind in the `mb board` engine | (a) now; (c) after the pilot | (a) now; (c) after the pilot |
| Q4 | The lead's own plant on T-full (the remainder of the contradiction "the lead does not write tests") | (a) one plant through the tester's script; (b) the lead only re-runs; (c) the lead's full check on every Nth ticket | (a) | (a) |
| Q5 | The coder's ticket in-progress until the tester's verdict: 2 WIP slots per feature | (a) yes, WIP 4 as is; (b) yes + raise WIP; (c) review, the area is held by the rule | (a) | (a) |
| Q6 | The witness test of a defect | (a) in the copy and in the report until the bug ticket; (b) straight into the tree with `test.fail` | (a) | (a) |
| Q7 | Audit of the unit tests | (a) on every ticket; (b) once per stage (`process.md:77`) + targeted on T-full | (b) |(b); superseded by the owner's decision of 2026-12-24: the coder's added and changed tests are checked on every T-lite and T-full ticket; the stage audit and the 13 items on T-full stay |
| Q8 | effort | (a) medium everywhere; (b) medium T-lite, high T-full; (c) high everywhere | (b), high is tested in the pilot | (b), high is tested in the pilot; confirmed after the pilot, 2026-12-08 (§8) |
| Q9 | The code graph (`code_graph_enabled`, global) | (a) enable; (b) do not enable: e2e are not linked to `src`, depcruise and the map suffice | (b) until the pilot; revisit if M5 shows misses | (b) until the pilot; revisit if M5 shows misses |
| Q10 | The model for T-full | (a) sonnet + reviewer opus in parallel; (b) opus | (a) | (a); changed after the pilot, 2026-12-08: (b) opus · high (§8) |
| Q11 | A stable place for `acc-lib.sh` and `brief-common.md` | (a) the engine (`tools/acceptance/`, the common part) + a project config; (b) the project repository; (c) the scratchpad | (a) | (a); the place is `tools/acceptance/` in the root of the singularity repository |
| Q12 | A mechanical ban on `src/**` | (a) an agent rule; (b) a hook on Edit/Write outside `owns` | (a); (b) — at the first violation | (a); (b) — at the first violation |
| Q13 | The pilot's ticket source | the next sys-design-app epic / engine tickets / a mix | the next sys-design-app epic | the next sys-design-app epic |
| Q14 | Shadow mode | (a) 2–3 T-full tickets; (b) without it | (a), if the budget allows | (a), if the budget allows |
| Q15 | The pre-code plan: show it to the coder? | (a) in full; (b) only the observable criteria; (c) do not do the pre-code plan | (b) on T-full | (b) on T-full. Superseded by the owner's decision of 2026-12-24 (`2026-12-24-refinement-phase-design.md`): the coder sees the ticket's scenarios and writes no tests for them; the tester's extra cases, plants and charter stay hidden |
| Q16 | Windows/Linux | (a) a CI matrix of `cargo test` and e2e (SSD-163) as a condition of T-full; (b) your machine for manual steps; (c) `НЕ ПРОВЕРЕНО` | raise SSD-163; until then — (c) | raise SSD-163; until then — (c) |
| Q17 | The agent is general or per-project; who commits the tests; the owner's defect channel | general + project data in `test-plan.md` / per project; commit — lead / tester; the owner's defect → a bug ticket → a tester scenario | general; commit — lead; a bug ticket with reproduction by the tester | general; commit — lead; a bug ticket with reproduction by the tester |

---

## 12. Appendix: where the `tester.md` text lives

The single source of the agent text is `singularity/agents/tester.md` in the engine repository. The draft that this section used to hold is removed: it fell behind the file and two copies disagree sooner or later. Read and change the rules there; this spec states the reasons, not the text. The severity scale (S1–S4, Q), its route and the S→P table are likewise only in `tester.md`.

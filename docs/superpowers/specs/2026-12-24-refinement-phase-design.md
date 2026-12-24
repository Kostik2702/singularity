# Design — phase 2.5 Refinement: analyst + tester turn a draft ticket into a ready one

**Date:** 2026-12-24 · **Status:** accepted by the owner (SING-77) · **Critique:** SING-78

## Why (measured on the board, 2026-12-24)
- 101 return labels on 77 tickets; on 38 tickets the return line itself carries a lead/owner decision or a revised criterion, i.e. the ticket did not say it. 59 tickets mention a revised criterion.
- SSD-701/702: 3 returns in a row, all holes of the ticket (repeated names; a literal "Ack (1)" next to a generated number; names differing only by whitespace). Each cost a coder rework plus a fresh tester.
- The same work was once done by hand (SSD-447 requirements/Gherkin, SSD-451 slicing) with a general-purpose agent: there is no role, no step and no gate for it.

## Owner decisions
- Every behaviour ticket: gaps are found and solved (right by business logic, then simple, then transparent), then the tester re-reads and writes Gherkin (base, negative, corner, bottleneck), then the analyst lays the ticket out as functional / non-functional requirements and acceptance criteria.
- 2026-12-24 (final, replaces an earlier word of the same day and Q15 of the tester spec): the coder SEES the ticket's scenarios — they say how the code must behave. The coder does not write tests for them: scenario tests are the tester's; unit tests next to the code stay the coder's (ASSUMED reading, coder.md as is). The tester runs the scenarios AND looks beyond them for what the coder could have broken; those extra cases, the plants and the charter are not shown to the coder.

## Options
| | Variant | For | Against |
|---|---|---|---|
| A | More checkboxes in phase 2 | cheapest | phase 2 is the lead's; no independent eye, no gate, the file swells; the optional pre-code plan already lived there and was never run once |
| B | Separate Planning Workflow with its own router | clear name | duplicates SB/1/1.5/2; two chains to keep in step; "mandatory before" is only a promise |
| C | **Phase 2.5 in the one chain + entry route `plan` + board gate** | one set of phase files, two entries (plan only / whole chain); the gate makes it mandatory; no conflict by construction | code change in the board |
| D | One agent does gaps and scenarios | one spawn | the author checks himself: the hole he did not see is not in his scenarios either |
| E | planning-council per ticket | deep | 4 agents x rounds, owner command only |

Chosen: C with two roles (not D).

## Forms (by the ticket's level; reviewed in SING-78)
- **T0** (documents, configs, byte-identical refactor): `[➖]`, the reason is mandatory. **check** (a check ticket or a tests-only ticket): no refinement, the reason is mandatory.
- **T-lite - light form**: the lead is the analyst; ONE tester run in design mode attacks the draft and writes scenarios for what is settled, <= 25 calls. Up to 3 T-lite tickets of one zone may share a run, <= 45 calls in all.
- **T-full - full form**: `analyst` + `tester` in design mode, two short turns each, one ticket per run, <= 45 calls per agent in all.

## Flow
0. **Lead - draft** in backlog: goal, draft criteria, owns, level. Agent IDs and the path of the REFINE file go to the ticket's feed at once. The ticket stays in backlog (no `mb board start`: refinement runs on the ticket itself, that is the ticket the executor rule asks for). Waiting for the owner -> `blocked`.
1. **Analyst - gaps and logic.** Business logic in plain words; gap list; every gap has options, a choice and a reason weighed in this order: right by business logic -> simple -> transparent. Closed by: `evidence` (file:line) / `lead` / `owner`.
2. **Tester (MODE=DESIGN) - attack.** Reads ticket and code and writes its OWN gaps BEFORE opening the analyst's list; then merges: new gaps, disputed choices, statements that cannot be observed. Re-reads the file:line behind every closed gap that claims something about the code (SSD-701 feed 15:13: a gap seen before the check was closed on a false premise).
3. **Resolution.** The analyst closes what evidence closes; the lead decides design; business questions go to the owner in ONE batched question with a recommendation. At most 2 rounds; what is left is an owner question, never a silent choice. The settled logic is written as numbered draft rules `FR-n`. Ids are frozen: a new one takes the next number, a dropped one is never reused.
4. **Tester - scenarios.** Only when no gap is open. Re-reads the logic, writes Gherkin tagged @FR-n: base, negative, corner, bottleneck. A behaviour no rule states -> a new gap back to step 3, never a silent requirement.
5. **Analyst - layout, AFTER the scenarios.** Final FR wording, NFR, acceptance criteria. A new FR here -> one more short tester turn (at most one).
6. **Lead** reads it (the lint checks the trace only; quality is this reading), `mb board refine ID --from FILE --tester <agent ID>`, moves to ready.
Later the coder works from Requirements, criteria and Scenarios; the check ticket goes to a FRESH tester (not the author of the scenarios), for whom the scenarios are the floor: it runs them AND derives its own cases for what the coder could have broken.

## Attack list (for every rule with unique / same / all / every / only / always, and every input)
equal inputs - a generated value equal to a literal one - equal after normalisation (spaces, case, Unicode) - empty / one / many / limit +-1 - repeated trigger - order and concurrency - failure or absence of a neighbour - old data and state after reload - who else reads or writes the same thing. Each item: a gap, a scenario, or "n/a: reason".

## Ticket format (order in the note)
Goal, Requirements, Acceptance criteria, Scenarios, Feed, Verdict. The two new sections appear only when refined; `mb note new ticket` still renders four; old tickets stay valid byte for byte.

```
## Requirements
<business logic in plain words, any prose>
- G-1 [closed: evidence] question -> decision (reason, file:line)
- G-2 [closed: owner] ...                         | no gaps: `Gaps: none - <what was tried>`
- FR-1 The system ...
- NFR-1 ... (a number or a named check)           | `NFR: none - <reason>`
## Acceptance criteria
- [ ] AC-1 (FR-1, NFR-1) observable result
- [ ] DoD: gate, document or decision (tests EXIT 0, docs updated)
## Scenarios
@S-1 @positive @FR-1
Scenario: title
  Given ...
  When ...
  Then ...
```
Types: `@positive`, `@negative`, `@edge`, `@risk` (bottleneck: race, volume, latency, failing neighbour). A type that does not apply: `No @risk: <reason>`. Keywords and tags are English (parsed); the text is in the ticket's language.

## Mechanics - ticket A (board)
A1. frontmatter `level`: `T0 | T-lite | T-full | check`; new tickets are rendered with `level: null`. `mb note new ticket --level L [--level-reason TEXT]`, `mb board edit ID --level L [--level-reason TEXT]`. T0 or check without a reason is refused; the reason goes to the feed.
A2. `knowledge/refinement.py`: pure `lint(sections) -> list[str]`:
 - Requirements: >=1 `- FR-n`; NFR lines or `NFR: none - reason`; gap lines or `Gaps: none - reason`; any LINE THAT BEGINS (after list marks, `•`, `–`, `—` among them, / bold) with `G-<n>` and is not exactly `- G-n [closed: evidence|lead|owner] ...` is a problem (fail closed); ids unique.
 - Criteria: each item is `AC-n (refs)` or `DoD: ...`; >=1 AC; ids unique; refs known; every FR and NFR is named by >=1 AC.
 - Scenarios: `Scenario:` or `Scenario Outline:` + `Examples:`; tag line with one @S-n (unique), exactly one type, >=1 known @FR-n / @NFR-n; >=1 Given, >=1 When, >=1 Then; And/But allowed anywhere; a surrounding code fence and comments allowed; a scenario with no tag line is a problem. Fail closed outside doc strings: a line that BEGINS (after heading marks, list marks, emphasis; any letter case) with `Scenario`, `Scenario Outline`, `Scenario Template`, `Example` or `Background` and a colon, and is not exactly `Scenario:` / `Scenario Outline:`, is a problem naming the line and the right form (Background: put its Given into each scenario); the steps after it count for no scenario.
 - Every FR has >=1 scenario; each of the four types is present or waived.
 - A reason (waiver, none) has >=3 words.
 Messages name the id and what to do.
A3. `mb board refine ID --from FILE [--check] [--tester AGENT_ID] [--analyst AGENT_ID] [--by X]`. FILE has exactly the three `## ` headings, each once; any other `## ` line is refused (it would corrupt the ticket). `--check` lints FILE only, writes nothing, needs no tester: the agents run it. Without it: `--tester` is required; `--analyst` defaults to `lead`; the two must differ, letter case aside; status must be backlog, ready or blocked; level must be T-lite or T-full; then the three sections are written in one locked update, inserting the new ones in their place, with a feed line: analyst, tester, counts, and what was replaced, verbatim on that one line (nothing the lead or owner wrote is lost): every non-blank old Requirements line the new section lacks, the draft criteria, every old scenario block (tags, title, steps, Examples) not present unchanged and every old line outside a block that disappeared; nothing replaced -> "unchanged" per section, an empty or absent old section is not mentioned. A note with a `## <name>` heading twice is refused (here and in `mb board edit`), to be merged by hand. Any refusal leaves the file byte-identical.
A4. Gate `not_refined` in `check_move`, only on backlog -> ready and ready -> in-progress, for `OWNS_KINDS`, only if the frontmatter HAS the key `level`: null -> "choose the level"; T-lite / T-full -> lint of the live sections is clean; T0 / check -> pass. Returns (blocked/review -> in-progress) are NOT gated. No key (older ticket) -> exempt; setting a level opts it in. `board check` reports it for status ready only. Force-able.
A5. The feed line of a forced move names the forced codes besides the reason.
A6. `mb board show` prints the new sections; `_row` and `--json` carry `level`.
A7. README board section; module docstrings; tests; a plant for the gate in tests/plants.json.

## Texts - ticket B
B1. `agents/analyst.md` (new; opus, high, maxTurns 60; contract preamble + memory_search) with register_agents, agent_contract, test lists (add analyst, and tester where it is missing).
B2. `agents/tester.md`: section "Design mode (MODE=DESIGN)" - next to LEVEL, not instead of it; replaces the pre-code-plan mentions; the attack list; in design mode the two report lines the return hook wants say that nothing was run and 0 plants. Check mode: the ticket's scenarios are the floor, own cases on top; the coder's tests are checked for being fitted to the code, on T-lite too.
B3. `workflow/phase-2-5-refinement.md` (new). Phase 0, 1 (exits), 2 (S line, pre-code-plan line, level in frontmatter, exit -> 2.5), 3 (entry: ready ticket), 5; `_router.md`; `workflow-helper`. 2.5 is skippable only by level T0 / check with its reason.
B4. `team-lead`: sections 2, 3 (rows: refinement by analyst opus high; design mode of the tester opus high), 4, 5 (coder's brief points at the ticket's sections instead of copying them), 6 (the line "show the coder only the observable criteria" is replaced; returns add `--add-criterion "AC-n (FR-n) ..."`; the shared T-lite run and second turn as named exceptions). Still 13 sections.
B5. `coder.md`: walk every scenario through the code before reporting; write no scenario tests (unit tests next to the code stay, their expectations from the criterion, re-checked by the tester); unstated behaviour -> a question.
B6. preamble: agent list, section 6 exception, section 8 row for analyst.
B7. `routing.py`: dev chain gains `2.5 Refinement`; new class `plan` (SB, 1, 1.5, 2, 2.5; ends with tickets in ready; a ready ticket then enters dev at phase 3); `resolve_phase`: the exact phase wins (`1` -> investigation, `2` -> planning; today `1` returns grill).
B8. tester spec: Q15, 9.2, 2.5 marked superseded by the owner's 2026-12-24 decision. This design goes to `docs/superpowers/specs/2026-12-24-refinement-phase-design.md`.
B9. One test that the superseded phrases are gone, and delivery rows / markers for the new rules.

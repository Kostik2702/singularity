"""Is a ticket refined: the lint over its refined sections (workflow phase 2.5).

The lint checks the FORM of the trace (requirement -> criterion -> scenario),
never whether the requirements are right: that is the lead's reading. Text in,
problems out, nothing is read or written here; `mb board refine` and the
`not_refined` gate of `mb board move` call the same `lint`.

Public API:

    SECTIONS                      the three sections a refinement file carries
    lint(sections)  -> [str]      `sections` as `tickets.parse_ticket` gives them
    split_file(text) -> (sections, [str])
                                  a refinement file cut into its sections, plus
                                  what makes it unfit to go into a ticket
    counts(sections) -> {name: n} FR, NFR, gaps, AC and scenarios, for the Feed
    dropped_lines(old, new)     -> [str]   non-blank lines of `old` that `new` lacks
    dropped_scenarios(old, new) -> [str]   lines of the scenario blocks of `old` that
                                           `new` does not have unchanged, plus lines
                                           outside any block that it lacks
"""
from __future__ import annotations

import re
from typing import Any

from . import tickets as tk

SECTIONS = (tk.SECTION_REQUIREMENTS, tk.SECTION_CRITERIA, tk.SECTION_SCENARIOS)
TYPES = ("positive", "negative", "edge", "risk")
MIN_REASON_WORDS = 3

_COMMENT = re.compile(r"<!--.*?-->", re.S)
# a line that BEGINS with an id, whatever list marks or emphasis precede it: such
# a line has to have the exact form, or a gap or a requirement drops out unseen
_ID_LINE = re.compile(r"^[\s\-*+>|#_~`\u2022\u2013\u2014]*(?:\d+[.)][\s*_]*)?(?:\[[ xX]?\][\s*_]*)?(G|FR|NFR)-(\d+)", re.I)
_GAP = re.compile(r"^- G-(\d+) \[closed: (?:evidence|lead|owner)\] \S")
_REQUIREMENT = re.compile(r"^- (FR|NFR)-(\d+):?\s+\S")
_NONE = re.compile(r"^(?:[-*+]\s+)?(Gaps|NFR):\s*none\b[\s:\u2013\u2014-]*(.*)$", re.I)
_AC = re.compile(r"^-\s+(?:\[[ xX]\]\s+)?AC-(\d+)\s*\(([^)]*)\)\s*\S")
_DOD = re.compile(r"^-\s+(?:\[[ xX]\]\s+)?DoD:\s*\S")
_INDENTED_CHECKBOX = re.compile(r"^\s+[-*+]\s+\[[ xX]?\]")
_REF = re.compile(r"(FR|NFR)-(\d+)")
_SCENARIO = re.compile(r"^(Scenario Outline|Scenario):\s*(.*)$")
# a line that BEGINS like a scenario heading, whatever marks precede it: unless it
# is exactly `Scenario:` / `Scenario Outline:`, it would be skipped unseen and its
# steps credited to the scenario above (`Examples:` does not match)
_HEADING_LIKE = re.compile(
    r"^(?:[\s#>\-*+_~`\u2022\u2013\u2014]|\d+[.)]|\[[ xX]?\])*"
    r"(Scenario(?:\s+(?:Outline|Template))?|Example|Background)[\s*_~`]*:", re.I)
_STEP = re.compile(r"^(Given|When|Then)\s+\S")
_WAIVER = re.compile(r"^(?:[-*+]\s+)?No @(positive|negative|edge|risk)\b:?(.*)$")


def _lines(text: str) -> list[str]:
    return _COMMENT.sub("", text or "").splitlines()


def _short_reason(reason: str) -> bool:
    return sum(any(c.isalnum() for c in word) for word in reason.split()) < MIN_REASON_WORDS


def _requirements(text: str) -> tuple[dict[str, list[int]], set[str], list[str]]:
    """(ids by kind, which of Gaps / NFR are declared none, problems)."""
    ids: dict[str, list[int]] = {"G": [], "FR": [], "NFR": []}
    declared: set[str] = set()
    problems: list[str] = []
    for line in _lines(text):
        line = line.rstrip()
        none = _NONE.match(line)
        if none:
            what = "gaps" if none.group(1).lower() == "gaps" else "NFR"
            declared.add(what)
            if _short_reason(none.group(2)):
                problems.append(f"Requirements: `{line}` needs a reason of at least "
                                f"{MIN_REASON_WORDS} words")
            continue
        like = _ID_LINE.match(line)
        if not like:
            continue
        kind, number = like.group(1).upper(), int(like.group(2))
        name = f"{kind}-{number}"
        exact = _GAP.match(line) if kind == "G" else _REQUIREMENT.match(line)
        if not exact or (kind != "G" and exact.group(1) != kind):
            form = f"- {name} [closed: evidence|lead|owner] question -> decision (reason)" \
                if kind == "G" else f"- {name} <statement>"
            problems.append(f"Requirements: {name} is not in the form `{form}`: rewrite the line "
                            "(or do not begin a line of prose with an id)")
            continue
        if number in ids[kind]:
            problems.append(f"Requirements: {name} is used twice: give the new one the next number")
            continue
        ids[kind].append(number)
    if not ids["FR"]:
        problems.append("Requirements: no `- FR-n` line: state at least one functional requirement")
    if not ids["NFR"] and "NFR" not in declared:
        problems.append("Requirements: no `- NFR-n` line: add one or write `NFR: none - <reason>`")
    if not ids["G"] and "gaps" not in declared:
        problems.append("Requirements: no `- G-n` line: list the gaps or write "
                        "`Gaps: none - <what was tried>`")
    return ids, declared, problems


def _criteria(text: str, known: set[str]) -> tuple[list[int], set[str], list[str]]:
    """(AC ids, requirement ids some AC names, problems)."""
    ids: list[int] = []
    named: set[str] = set()
    problems: list[str] = []
    for line in _lines(text):
        line = line.rstrip()
        if not line or (line[0].isspace() and not _INDENTED_CHECKBOX.match(line)):
            continue                                      # blank, or an item's continuation
        item = _AC.match(line)
        if not item:
            if not _DOD.match(line):
                problems.append(f"Acceptance criteria: `{line}` is neither `- [ ] AC-n (FR-n) ...` "
                                "nor `- [ ] DoD: ...`: rewrite it")
            continue
        number = int(item.group(1))
        if number in ids:
            problems.append(f"Acceptance criteria: AC-{number} is used twice: renumber one")
        ids.append(number)
        refs = [r for r in re.split(r"[,\s]+", item.group(2)) if r]
        if not refs:
            problems.append(f"Acceptance criteria: AC-{number} names no requirement: "
                            "put FR-n or NFR-n in the brackets")
        for ref in refs:
            found = _REF.fullmatch(ref)
            name = f"{found.group(1)}-{int(found.group(2))}" if found else ref
            if name in known:
                named.add(name)
            else:
                problems.append(f"Acceptance criteria: AC-{number} names {name}, which Requirements "
                                "do not state: fix the reference or add the requirement")
    if not ids:
        problems.append("Acceptance criteria: no `AC-n` item: add at least one "
                        "(`DoD:` items do not count)")
    return ids, named, problems


def _parse_scenarios(text: str) -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    """(scenarios, waived types with their reasons, problems of the layout)."""
    scenarios: list[dict[str, Any]] = []
    waivers: dict[str, str] = {}
    problems: list[str] = []
    tags: list[str] = []
    docstring = False
    current: dict[str, Any] | None = None             # who the next step belongs to

    def orphan() -> None:
        if tags:
            problems.append(f"Scenarios: the tag line `{' '.join(tags)}` is not followed by "
                            "`Scenario:`: put the keyword under it")
            tags.clear()

    for line in (ln.strip() for ln in _lines(text)):
        if line.startswith('"""'):
            docstring = not (docstring or (len(line) > 3 and line.endswith('"""')))
            continue
        if docstring or not line:
            continue
        head = _SCENARIO.match(line)
        like = None if head else _HEADING_LIKE.match(line)
        if like:
            fix = ("put its Given into each scenario" if like.group(1).lower() == "background"
                   else "write `Scenario:` or `Scenario Outline:`")
            problems.append(f"Scenarios: `{line}` is not read as a scenario: {fix}")
            current = None
            tags.clear()
            continue
        if line.startswith(("#", "```", "~~~", "|")):
            continue
        if line.startswith("@"):
            tags += [w for w in line.split() if w.startswith("@")]
            continue
        if head:
            current = {"tags": list(tags), "title": head.group(2),
                       "outline": head.group(1) != "Scenario",
                       "examples": False, "steps": set()}
            scenarios.append(current)
            tags.clear()
            continue
        if line.startswith("Examples:"):
            tags.clear()
            if current:
                current["examples"] = True
            continue
        orphan()
        waiver = _WAIVER.match(line)
        if waiver:
            waivers[waiver.group(1)] = waiver.group(2)
            continue
        step = _STEP.match(line)
        if step and current:
            current["steps"].add(step.group(1))
    orphan()
    return scenarios, waivers, problems


def _scenarios(text: str, known: set[str]) -> tuple[list[dict[str, Any]], set[str], list[str]]:
    """(scenarios, requirement ids they tag, problems)."""
    scenarios, waivers, problems = _parse_scenarios(text)
    seen: set[int] = set()
    covered: set[str] = set()
    types: set[str] = set()
    for sc in scenarios:
        ids = [int(t[3:]) for t in sc["tags"] if re.fullmatch(r"@S-\d+", t)]
        name = f"S-{ids[0]}" if ids else f"'{sc['title']}'"
        if not sc["tags"]:
            problems.append(f"Scenarios: scenario {name} has no tag line: put "
                            "`@S-n @<type> @FR-n` above it")
        else:
            if len(ids) != 1:
                problems.append(f"Scenarios: scenario {name} needs exactly one @S-n tag")
            for n in ids:
                if n in seen:
                    problems.append(f"Scenarios: S-{n} is used twice: renumber one")
                seen.add(n)
            kinds = [t[1:] for t in sc["tags"] if t[1:] in TYPES]
            if len(kinds) != 1:
                problems.append(f"Scenarios: scenario {name} needs exactly one type tag "
                                f"({', '.join('@' + t for t in TYPES)})")
            types.update(kinds)
            refs = [f"{m.group(1)}-{int(m.group(2))}" for t in sc["tags"]
                    if (m := re.fullmatch(r"@(FR|NFR)-(\d+)", t))]
            if not any(r in known for r in refs):
                problems.append(f"Scenarios: scenario {name} tags no stated requirement: "
                                "add @FR-n or @NFR-n")
            for ref in refs:
                if ref not in known:
                    problems.append(f"Scenarios: scenario {name} tags {ref}, which Requirements "
                                    "do not state: fix the tag or add the requirement")
            covered.update(refs)
        for word in ("Given", "When", "Then"):
            if word not in sc["steps"]:
                problems.append(f"Scenarios: scenario {name} has no `{word}` step: add one")
        if sc["outline"] and not sc["examples"]:
            problems.append(f"Scenarios: outline {name} has no `Examples:`: add the table")
    for kind in TYPES:
        if kind in waivers and _short_reason(waivers[kind]):
            problems.append(f"Scenarios: `No @{kind}:` needs a reason of at least "
                            f"{MIN_REASON_WORDS} words")
        elif kind not in waivers and kind not in types:
            problems.append(f"Scenarios: no @{kind} scenario: add one or write "
                            f"`No @{kind}: <reason>`")
    return scenarios, covered, problems


def lint(sections: dict[str, str]) -> list[str]:
    """Every reason these sections are not a refined ticket; empty means clean."""
    ids, _, problems = _requirements(sections.get(tk.SECTION_REQUIREMENTS, ""))
    required = [f"{kind}-{n}" for kind in ("FR", "NFR") for n in ids[kind]]
    _, named, found = _criteria(sections.get(tk.SECTION_CRITERIA, ""), set(required))
    problems += found
    problems += [f"Acceptance criteria: no AC names {r}: add one that checks it"
                 for r in required if r not in named]
    _, covered, found = _scenarios(sections.get(tk.SECTION_SCENARIOS, ""), set(required))
    problems += found
    problems += [f"Scenarios: {r} has no scenario: tag one @{r}"
                 for r in required if r.startswith("FR-") and r not in covered]
    return problems


def counts(sections: dict[str, str]) -> dict[str, int]:
    ids, _, _ = _requirements(sections.get(tk.SECTION_REQUIREMENTS, ""))
    criteria, _, _ = _criteria(sections.get(tk.SECTION_CRITERIA, ""), set())
    scenarios, _, _ = _parse_scenarios(sections.get(tk.SECTION_SCENARIOS, ""))
    return {"FR": len(ids["FR"]), "NFR": len(ids["NFR"]), "gaps": len(ids["G"]),
            "AC": len(criteria), "scenarios": len(scenarios)}


def dropped_lines(old: str, new: str) -> list[str]:
    """Non-blank lines of `old` that are not lines of `new`, indentation aside."""
    kept = {line.strip() for line in new.splitlines()}
    return [s for line in old.splitlines() if (s := line.strip()) and s not in kept]


def _units(text: str) -> list[tuple[bool, list[str]]]:
    """Scenario text in order as (is a block, its non-blank lines). A block is the
    tag lines, the heading and everything up to the next one; comments, fences and
    waivers stand alone, so that adding one beside a block does not change it."""
    units: list[tuple[bool, list[str]]] = []
    block: list[str] | None = None
    tags: list[str] = []
    docstring = False

    def add(*lines: str) -> None:
        for line in lines:
            if block is None:
                units.append((False, [line]))
            else:
                block.append(line)

    for line in (ln.strip() for ln in text.splitlines()):
        if not line:
            continue
        quote = line.startswith('"""')
        head = not (docstring or quote) and (_SCENARIO.match(line) or _HEADING_LIKE.match(line))
        if head:
            block = [*tags, line]
            units.append((True, block))
            tags.clear()
        elif not (docstring or quote) and line.startswith("@"):
            tags.append(line)
        elif not (docstring or quote) and line.startswith(("#", "```", "~~~")):
            units.append((False, [line]))
        else:
            if not docstring and _WAIVER.match(line):
                block = None
            add(*tags, line)
            tags.clear()
            if quote:
                docstring = not (docstring or (len(line) > 3 and line.endswith('"""')))
    add(*tags)
    return units


def dropped_scenarios(old: str, new: str) -> list[str]:
    """What a new Scenarios section no longer carries: every old block it does not
    have unchanged, whole, and every old line outside a block that it lacks."""
    blocks = [lines for is_block, lines in _units(new) if is_block]
    present = {line.strip() for line in new.splitlines()}
    return [line for is_block, lines in _units(old)
            if (lines not in blocks if is_block else lines[0] not in present)
            for line in lines]


def split_file(text: str) -> tuple[dict[str, str], list[str]]:
    """Cut a refinement file at its `## ` headings. It may carry exactly the three
    of SECTIONS, each once: any other `## ` line would end a section of the ticket
    early and take the lines written after it (the Feed among them)."""
    bodies: dict[str, list[str]] = {}
    before: list[str] = []
    current: list[str] = before
    problems: list[str] = []
    wanted = ", ".join(f"## {name}" for name in SECTIONS)
    for number, line in enumerate(text.splitlines(), 1):
        if not line.startswith("## "):
            current.append(line)
            continue
        name = line[3:].rstrip()
        if name not in SECTIONS:
            problems.append(f"file line {number}: `{line.rstrip()}` would break the ticket: the file "
                            f"carries only {wanted} (use `###` inside a section)")
        elif name in bodies:
            problems.append(f"file line {number}: `## {name}` appears twice: keep one")
        else:
            current = bodies[name] = []
    problems += [f"file: no `## {name}` heading: add the section"
                 for name in SECTIONS if name not in bodies]
    if "\n".join(_lines("\n".join(before))).strip():
        problems.append(f"file: text before the first heading would be lost: move it under one of {wanted}")
    return {name: "\n".join(bodies.get(name, [])).strip() for name in SECTIONS}, problems

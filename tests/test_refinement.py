"""Phase 2.5 on the board: the refinement lint, `mb board refine`, `level` and
the `not_refined` gate. Everything runs against a temporary vault."""
import re

import pytest

from singularity import cli
from singularity.config import Config
from singularity.knowledge import refinement as rf
from singularity.knowledge import tickets as tk

# Cyrillic on purpose (ticket text is in the owner's language), written as escapes
# for the engine-language scanner.
RU = "\u0418\u043c\u044f \u0443\u043d\u0438\u043a\u0430\u043b\u044c\u043d\u043e"

REQUIREMENTS = """Names in a list are unique.
<!-- - G-9 a commented-out line is not a gap -->
- G-1 [closed: evidence] may two names match? -> no (the form refuses it, ui.ts:12)
- FR-1 The system refuses a duplicate name.
- NFR-1 The refusal is shown within 100 ms."""
CRITERIA = """- [ ] AC-1 (FR-1, NFR-1) a duplicate is refused at once
  with the reason on screen
- [ ] DoD: tests EXIT 0"""


def scenario(tags, title="t", steps=("Given a list", "When a name is added", "Then it is checked")):
    return "\n".join([tags, f"Scenario: {title}", *(f"  {s}" for s in steps)])


EXTRA = "@S-9 @positive @FR-1"
RISK = scenario("@S-4 @risk @FR-1", "race", ("Given two tabs", "When both save", "Then one is refused"))
SCENARIOS = "\n\n".join([
    "```gherkin\n# the floor for the tester",
    scenario("@S-1 @positive @FR-1", "new name",
             ("Given a list", "And it has a name", "When another is added", "Then it is kept",
              "But the old one stays")),
    scenario("@S-2 @negative @FR-1", "same name"),
    "@S-3 @edge\n@FR-1 @NFR-1\nScenario Outline: spaces\n  Given a name <a>\n  When <b> is added\n"
    "  Then it is refused\n  Examples:\n    | a | b |\n    | x | x  |",
    RISK,
]) + "\n```"


def sections(requirements=REQUIREMENTS, criteria=CRITERIA, scenarios=SCENARIOS):
    return {tk.SECTION_REQUIREMENTS: requirements, tk.SECTION_CRITERIA: criteria,
            tk.SECTION_SCENARIOS: scenarios}


def only(problems, *needles):
    assert len(problems) == 1, problems
    for needle in needles:
        assert needle in problems[0], problems


# --- the lint ----------------------------------------------------------------------

def test_the_clean_sample_has_no_problems_and_is_counted():
    assert rf.lint(sections()) == []
    assert rf.counts(sections()) == {"FR": 1, "NFR": 1, "gaps": 1, "AC": 1, "scenarios": 4}


def test_no_functional_requirement():
    only(rf.lint(sections(
        requirements=REQUIREMENTS.replace("- FR-1 The system refuses a duplicate name.\n", ""),
        criteria=CRITERIA.replace("FR-1, NFR-1", "NFR-1"),
        scenarios=SCENARIOS.replace("@FR-1 @NFR-1", "@NFR-1").replace("@FR-1", "@NFR-1"))), "FR-n")


def _no_nfr(line):
    return sections(requirements=REQUIREMENTS.replace("- NFR-1 The refusal is shown within 100 ms.", line),
                    criteria=CRITERIA.replace(", NFR-1", ""),
                    scenarios=SCENARIOS.replace(" @NFR-1", ""))


def _no_gaps(line):
    return sections(requirements=REQUIREMENTS.replace(
        "- G-1 [closed: evidence] may two names match? -> no (the form refuses it, ui.ts:12)", line))


@pytest.mark.parametrize("make, word", [(_no_nfr, "NFR"), (_no_gaps, "Gaps")])
def test_nfr_and_gaps_are_listed_or_declared_none_with_a_reason(make, word):
    only(rf.lint(make("")), word)
    assert rf.lint(make(f"{word}: none - tried two equal names")) == []
    assert rf.lint(make(f"- {word}: none \u2014 {RU} {RU} {RU}")) == []
    for short in ("", " - n/a", " - not applicable"):
        only(rf.lint(make(f"{word}: none{short}")), "at least 3 words")


@pytest.mark.parametrize("line", [
    "- **G-2** OPEN: what about case?",
    "* G-2 [closed: lead] case -> ignored",
    "- G-2 [open] case",
    "- G-2 [closed: somebody] case -> ignored",
    "  - G-2 [closed: lead] case -> ignored",
    "**G-2**: case",
    "### G-2 case",
    "1. g-2 case",
    "- G-2 [closed: owner]",
    "\u2022 G-2 [open] case",
    "\u2013 G-2 [open] case",
    "\u2014 G-2 [open] case",
])
def test_a_line_beginning_with_a_gap_id_must_have_the_exact_form(line):
    only(rf.lint(sections(requirements=f"{REQUIREMENTS}\n{line}")), "G-2", "closed: evidence|lead|owner")


@pytest.mark.parametrize("line", ["* FR-2 another rule", "- **FR-2** another rule", "- NFR-2"])
def test_a_requirement_written_another_way_is_not_silently_dropped(line):
    only(rf.lint(sections(requirements=f"{REQUIREMENTS}\n{line}")), "is not in the form")


@pytest.mark.parametrize("line, name", [
    ("- FR-1 Said again.", "FR-1"), ("- NFR-01 Said again.", "NFR-1"),
    ("- G-1 [closed: lead] again -> yes", "G-1")])
def test_requirement_and_gap_ids_are_unique(line, name):
    only(rf.lint(sections(requirements=f"{REQUIREMENTS}\n{line}")), f"{name} is used twice")


@pytest.mark.parametrize("line, needle", [
    ("- [ ] it works", "neither"),
    ("AC-2 (FR-1) no list mark", "neither"),
    ("  - [ ] an indented criterion without an id", "neither"),
    ("- [ ] AC-1 (FR-1) again", "AC-1 is used twice"),
    ("- [ ] AC-2 (FR-1, FR-9) more", "names FR-9"),
    ("- [ ] AC-2 () nothing", "names no requirement"),
])
def test_criteria_items_are_checked(line, needle):
    only(rf.lint(sections(criteria=f"{CRITERIA}\n{line}")), needle)


def test_dod_items_alone_are_no_criteria():
    problems = rf.lint(sections(criteria="- [ ] DoD: tests EXIT 0"))
    assert any("no `AC-n` item" in p for p in problems), problems


@pytest.mark.parametrize("refs, missing", [("FR-1", "NFR-1"), ("NFR-1", "FR-1")])
def test_every_requirement_is_named_by_a_criterion(refs, missing):
    only(rf.lint(sections(criteria=CRITERIA.replace("FR-1, NFR-1", refs))), f"no AC names {missing}")


@pytest.mark.parametrize("added, needle", [
    ("Scenario: bare\n  Given a\n  When b\n  Then c", "no tag line"),
    (scenario("@S-1 @positive @FR-1"), "S-1 is used twice"),
    (scenario("@positive @FR-1"), "exactly one @S-n"),
    (scenario("@S-8 @S-9 @positive @FR-1"), "exactly one @S-n"),
    (scenario("@S-9 @FR-1"), "exactly one type"),
    (scenario("@S-9 @positive @edge @FR-1"), "exactly one type"),
    (scenario("@S-9 @positive"), "tags no stated requirement"),
    (scenario("@S-9 @positive @FR-1 @FR-7"), "tags FR-7"),
    (scenario(EXTRA, steps=("When b", "Then c")), "no `Given`"),
    (scenario(EXTRA, steps=("Given a", "Then c")), "no `When`"),
    (scenario(EXTRA, steps=("Given a", "When b")), "no `Then`"),
    (scenario(EXTRA).replace("Scenario:", "Scenario Outline:"), "no `Examples:`"),
    ("@S-9 @positive @FR-1\nScenari: typo", "not followed by `Scenario:`"),
    ("@S-9 @positive @FR-1", "not followed by `Scenario:`"),
])
def test_scenario_layout_is_checked(added, needle):
    only(rf.lint(sections(scenarios=f"{SCENARIOS}\n\n{added}")), needle)


def test_every_functional_requirement_has_a_scenario():
    only(rf.lint(sections(requirements=f"{REQUIREMENTS}\n- FR-2 Another rule.",
                          criteria=f"{CRITERIA}\n- [ ] AC-2 (FR-2) seen")), "FR-2 has no scenario")


def test_each_type_is_present_or_waived_with_a_reason():
    without = SCENARIOS.replace(RISK, "")
    only(rf.lint(sections(scenarios=without)), "no @risk scenario")
    assert rf.lint(sections(scenarios=f"{without}\nNo @risk: one user, one tab")) == []
    only(rf.lint(sections(scenarios=f"{without}\nNo @risk: n/a")), "`No @risk:`", "3 words")


def test_empty_sections_are_not_refined():
    problems = " ".join(rf.lint(sections("", "", "")))
    for needle in ("FR-n", "NFR-n", "G-n", "AC-n", "@positive", "@negative", "@edge", "@risk"):
        assert needle in problems


# --- the refinement file -------------------------------------------------------------

def refine_file(requirements=REQUIREMENTS, criteria=CRITERIA, scenarios=SCENARIOS):
    return (f"## Requirements\n{requirements}\n\n## Acceptance criteria\n{criteria}\n\n"
            f"## Scenarios\n{scenarios}\n")


def test_the_file_is_cut_at_its_three_headings():
    got, problems = rf.split_file("<!-- a note -->\n" + refine_file())
    assert problems == [] and got == sections()


@pytest.mark.parametrize("text, needle", [
    (refine_file(requirements=f"{REQUIREMENTS}\n## Feed\nfake"), "`## Feed` would break"),
    (refine_file(scenarios=f"```\n## Note\n```\n{SCENARIOS}"), "`## Note` would break"),
    (refine_file(requirements=f"{REQUIREMENTS}\u2028## Verdict"), "`## Verdict` would break"),
    (refine_file() + "## Scenarios\n", "appears twice"),
    (refine_file().replace("## Scenarios", "### Scenarios"), "no `## Scenarios`"),
    ("# DD-1 title\n" + refine_file(), "before the first heading"),
])
def test_a_file_that_would_corrupt_the_ticket_is_refused(text, needle):
    problems = rf.split_file(text)[1]
    assert any(needle in p for p in problems), problems


# --- the board ------------------------------------------------------------------------

@pytest.fixture
def cfg(tmp_path):
    return Config(vault=tmp_path / "vault", data={"projects": {
        "p": {"path": str(tmp_path / "p"), "ticket_prefix": "PP"}}})


@pytest.fixture(autouse=True)
def wired(monkeypatch, cfg):
    monkeypatch.setattr(cli, "load_config", lambda vault_arg=None: cfg)


DRAFT = f"- [ ] {RU}\n- [ ] the owner said: keep the old names"


def mk(cfg, *, status="backlog", level="T-lite", kind="task", criteria=DRAFT, owns=None, **kw):
    path = tk.create_ticket(cfg.vault, cfg.data["projects"], "p", "t", kind=kind, level=level,
                            level_reason="docs only" if level in ("T0", "check") else None,
                            criteria=criteria, owns=owns or ["a"], goal=RU, **kw)
    if status != "backlog":
        tk.update_ticket(path, fields={"status": status})
    return path.name.split(" - ")[0]


def without_level_key(cfg, tid):
    path = tk.find_ticket(cfg.vault, tid)
    path.write_text(re.sub(r"^level:.*\n", "", path.read_text(encoding="utf-8"), flags=re.M),
                    encoding="utf-8")
    assert "level" not in tk.parse_ticket(path)["frontmatter"]


def ticket(cfg, tid):
    return tk.parse_ticket(tk.find_ticket(cfg.vault, tid))


def raw(cfg, tid):
    return tk.find_ticket(cfg.vault, tid).read_bytes()


def snapshot(cfg):
    return {p: p.read_bytes() for p in (cfg.vault / "tickets").rglob("*.md")}


def board(*argv):
    return cli.main(["board", *argv])


@pytest.fixture
def src(tmp_path):
    path = tmp_path / "refine.md"
    path.write_text(refine_file(requirements=f"{RU}.\n{REQUIREMENTS}"), encoding="utf-8")
    return path


def refine(tid, src, *extra):
    return board("refine", tid, "--from", str(src), "--tester", "t-1", *extra)


def test_refine_writes_the_three_sections_in_their_places(cfg, src):
    a = mk(cfg)
    assert refine(a, src, "--analyst", "an-1") == 0
    text = raw(cfg, a).decode("utf-8")
    assert [ln[3:] for ln in text.splitlines() if ln.startswith("## ")] == list(tk.SECTIONS)
    got = ticket(cfg, a)["sections"]
    assert got[tk.SECTION_GOAL] == RU
    assert got[tk.SECTION_REQUIREMENTS].startswith(f"{RU}.")
    assert got[tk.SECTION_CRITERIA] == CRITERIA and got[tk.SECTION_SCENARIOS] == SCENARIOS
    feed = got[tk.SECTION_FEED]
    assert "refined: analyst an-1, tester t-1; FR 1, NFR 1, gaps 1, AC 1, scenarios 4" in feed
    assert f"- [ ] {RU} | - [ ] the owner said: keep the old names" in feed
    assert len(feed.splitlines()) == 1


def test_refining_twice_changes_only_the_feed(cfg, src):
    a = mk(cfg)
    assert refine(a, src) == 0
    first = ticket(cfg, a)["sections"]
    assert refine(a, src) == 0
    second = ticket(cfg, a)["sections"]
    feed = second.pop(tk.SECTION_FEED).splitlines()
    assert feed[0] == first.pop(tk.SECTION_FEED) and "analyst lead" in feed[1]
    assert "requirements unchanged; criteria unchanged; scenarios unchanged" in feed[1]
    assert second == first
    assert "requirements" not in feed[0] and "scenarios unchanged" not in feed[0]
    assert raw(cfg, a).decode("utf-8").count("## Requirements") == 1


def test_check_lints_the_file_and_writes_nothing(cfg, src, tmp_path, capsys):
    a = mk(cfg)
    before = snapshot(cfg)
    assert board("refine", a, "--from", str(src), "--check") == 0
    bad = tmp_path / "bad.md"
    bad.write_text(refine_file(criteria=DRAFT), encoding="utf-8")
    assert board("refine", a, "--from", str(bad), "--check") == 1
    assert "AC-n" in capsys.readouterr().err
    assert snapshot(cfg) == before


@pytest.mark.parametrize("extra", [
    (), ("--tester", " "), ("--tester", "x", "--analyst", "x"), ("--tester", "lead"),
    ("--tester", "x", "--analyst", ""), ("--tester", "Ag-1", "--analyst", "aG-1"),
    ("--tester", "LEAD"),
])
def test_refine_needs_two_different_parties(cfg, src, extra):
    a = mk(cfg)
    before = snapshot(cfg)
    assert board("refine", a, "--from", str(src), *extra) == 1
    assert snapshot(cfg) == before


@pytest.mark.parametrize("status, level", [
    ("in-progress", "T-lite"), ("review", "T-full"), ("done", "T-lite"),
    ("backlog", "T0"), ("backlog", "check"), ("backlog", None),
])
def test_refine_refuses_other_statuses_and_levels(cfg, src, status, level):
    a = mk(cfg, status=status, level=level)
    before = snapshot(cfg)
    assert refine(a, src) == 1
    assert snapshot(cfg) == before


@pytest.mark.parametrize("status", ["ready", "blocked"])
def test_refine_takes_ready_and_blocked(cfg, src, status):
    assert refine(mk(cfg, status=status, level="T-full"), src) == 0


def test_refine_refuses_a_ticket_without_the_level_key_and_an_unreadable_file(cfg, src, tmp_path):
    a = mk(cfg)
    assert refine(a, tmp_path / "absent.md") == 1
    binary = tmp_path / "bin.md"
    binary.write_bytes(b"\xff\xfe\x00")
    assert refine(a, binary) == 1
    without_level_key(cfg, a)
    before = snapshot(cfg)
    assert refine(a, src) == 1
    assert snapshot(cfg) == before


def test_an_unclean_file_leaves_the_ticket_byte_identical(cfg, tmp_path, capsys):
    a = mk(cfg)
    bad = tmp_path / "bad.md"
    for text in (refine_file(criteria="- [ ] AC-1 (FR-1) x"),
                 refine_file(requirements=f"{REQUIREMENTS}\n## Feed")):
        bad.write_text(text, encoding="utf-8")
        before = snapshot(cfg)
        capsys.readouterr()
        assert board("refine", a, "--from", str(bad), "--tester", "t", "--json") == 1
        assert '"problems": [' in capsys.readouterr().out
        assert snapshot(cfg) == before


# --- level ------------------------------------------------------------------------------

def new(*extra):
    return cli.main(["note", "new", "ticket", "t", "--project", "p", *extra])


def test_a_new_ticket_has_a_null_level_and_four_sections(cfg):
    assert new() == 0
    got = ticket(cfg, "PP-1")
    assert got["frontmatter"]["level"] is None and "level" in got["frontmatter"]
    assert got["sections"][tk.SECTION_REQUIREMENTS] == got["sections"][tk.SECTION_SCENARIOS] == ""
    text = raw(cfg, "PP-1").decode("utf-8")
    assert [ln[3:] for ln in text.splitlines() if ln.startswith("## ")] == [
        "Goal", "Acceptance criteria", "Feed", "Verdict"]


def test_level_at_creation_round_trips_and_the_reason_reaches_the_feed(cfg):
    assert new("--level", "T0", "--level-reason", "documents only here") == 0
    assert board("note", "PP-1", "later") == 0
    got = ticket(cfg, "PP-1")
    assert got["frontmatter"]["level"] == "T0"
    assert "lead: level T0: documents only here" in got["sections"][tk.SECTION_FEED]
    assert "later" in got["sections"][tk.SECTION_FEED]


@pytest.mark.parametrize("extra", [
    ("--level", "T0"), ("--level", "T0", "--level-reason", "  "), ("--level", "T9"),
    ("--level-reason", "why"), ("--level", "check"), ("--level", "check", "--level-reason", " "),
])
def test_a_bad_level_creates_nothing(cfg, extra):
    assert new(*extra) == 1
    assert not (cfg.vault / "tickets").exists() or snapshot(cfg) == {}


def test_edit_sets_the_level(cfg):
    a = mk(cfg, level=None)
    without_level_key(cfg, a)
    before = snapshot(cfg)
    for bad in (("--level", "T0"), ("--level", "check"), ("--level", "T9"),
                ("--level-reason", "x")):
        assert board("edit", a, *bad) == 1
        assert snapshot(cfg) == before
    assert board("edit", a, "--level", "T0", "--level-reason", "a rename only") == 0
    got = ticket(cfg, a)
    assert got["frontmatter"]["level"] == "T0"
    assert "level T0: a rename only" in got["sections"][tk.SECTION_FEED]
    assert board("edit", a, "--level", "check", "--level-reason", "tests only here") == 0
    assert "level check: tests only here" in ticket(cfg, a)["sections"][tk.SECTION_FEED]
    assert board("edit", a, "--level", "T-full") == 0
    assert ticket(cfg, a)["frontmatter"]["level"] == "T-full"


def test_rows_and_show_carry_level_and_the_new_sections(cfg, src, capsys):
    a = mk(cfg)
    assert refine(a, src) == 0
    capsys.readouterr()
    assert board("--json") == 0
    assert '"level": "T-lite"' in capsys.readouterr().out
    assert board("show", a) == 0
    out = capsys.readouterr().out
    assert "## Requirements" in out and "## Scenarios" in out


# --- the gate ----------------------------------------------------------------------------

def codes(cfg, capsys, tid, status, *extra):
    import json
    capsys.readouterr()
    rc = board("move", tid, status, *extra, "--json")
    out = json.loads(capsys.readouterr().out)
    return rc, [v["code"] for v in out.get("refused", [])]


@pytest.mark.parametrize("status, target", [("backlog", "ready"), ("ready", "in-progress")])
@pytest.mark.parametrize("level", [None, "T-lite", "T-full"])
def test_gate_refuses_unrefined_work(cfg, capsys, status, target, level):
    a = mk(cfg, status=status, level=level)
    before = snapshot(cfg)
    assert codes(cfg, capsys, a, target) == (1, ["not_refined"])
    assert snapshot(cfg) == before


def test_gate_refusal_says_what_to_do(cfg, capsys):
    a, b = mk(cfg, level=None), mk(cfg)
    capsys.readouterr()
    assert board("move", a, "ready") == 1
    assert "choose one" in capsys.readouterr().err
    assert board("move", b, "ready") == 1
    err = capsys.readouterr().err
    assert "mb board refine" in err and "FR-n" in err


def test_gate_passes_a_refined_ticket_until_a_criterion_breaks_the_trace(cfg, src, capsys):
    a = mk(cfg)
    assert refine(a, src) == 0
    assert codes(cfg, capsys, a, "ready") == (0, [])
    assert board("edit", a, "--add-criterion", "something untraced") == 0
    assert codes(cfg, capsys, a, "in-progress") == (1, ["not_refined"])


@pytest.mark.parametrize("kw", [
    {"level": "T0"}, {"level": "check"}, {"level": None, "kind": "spike"}, {"level": None, "kind": "epic"},
])
def test_gate_passes_levels_and_kinds_that_need_no_refinement(cfg, capsys, kw):
    a = mk(cfg, **kw)
    assert codes(cfg, capsys, a, "ready") == (0, [])
    assert codes(cfg, capsys, a, "in-progress") == (0, [])


@pytest.mark.parametrize("kind", ["feature", "bug", "chore"])
def test_gate_covers_every_file_changing_kind(cfg, capsys, kind):
    assert codes(cfg, capsys, mk(cfg, level=None, kind=kind), "ready") == (1, ["not_refined"])


def test_gate_exempts_a_ticket_without_the_level_key(cfg, capsys):
    a = mk(cfg, level=None)
    without_level_key(cfg, a)
    assert codes(cfg, capsys, a, "ready") == (0, [])
    assert codes(cfg, capsys, a, "in-progress") == (0, [])
    assert "level" not in ticket(cfg, a)["frontmatter"]


@pytest.mark.parametrize("status, blocked_from", [("review", None), ("blocked", "in-progress")])
def test_gate_leaves_returns_alone(cfg, capsys, status, blocked_from):
    a = mk(cfg, status=status)
    if blocked_from:
        tk.update_ticket(tk.find_ticket(cfg.vault, a), fields={"blocked_from": blocked_from})
    assert codes(cfg, capsys, a, "in-progress") == (0, [])


def test_board_check_reports_an_unrefined_ticket_only_when_ready(cfg, capsys):
    for status in ("backlog", "in-progress", "review"):
        mk(cfg, status=status, level=None, owns=[status])
    assert board("check") == 0
    ready = mk(cfg, status="ready")
    capsys.readouterr()
    assert board("check") == 1
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and out[0].startswith(f"{ready}: [not_refined]")


def test_a_forced_move_names_what_it_bypassed(cfg, capsys):
    a = mk(cfg, level=None)
    assert board("start", a, "--force-reason", "closed without work") == 0
    feed = ticket(cfg, a)["sections"][tk.SECTION_FEED].splitlines()
    assert feed[0].endswith("backlog -> ready [force: closed without work] (bypassed: not_refined)")
    b = mk(cfg, level=None, status="ready", owns=["b"], criteria="")
    assert codes(cfg, capsys, b, "in-progress", "--force-reason", "r")[0] == 0
    assert "(bypassed: no_criteria, not_refined)" in ticket(cfg, b)["sections"][tk.SECTION_FEED]
    c = mk(cfg, level="check", owns=["c"])
    assert codes(cfg, capsys, c, "ready", "--force-reason", "r")[0] == 0
    assert "bypassed" not in ticket(cfg, c)["sections"][tk.SECTION_FEED]


# --- a heading written another way ----------------------------------------------------

@pytest.mark.parametrize("heading", [
    "### Scenario: B", "**Scenario:** B", "**Scenario**: B", "_Scenario_ : B", "scenario: B",
    "- Scenario: B", "1. SCENARIO OUTLINE: B", "\u2022 Scenario: B", "> Scenario: B",
    "# Scenario: B", "Scenario Template: B", "Scenario  Outline: B", "Example: B", "Background:",
    "## BACKGROUND: B",
])
def test_a_heading_written_another_way_is_refused_and_takes_no_steps(heading):
    text = (f"{SCENARIOS}\n\n@S-9 @positive @FR-1\nScenario: hollow\n  Given a\n\n"
            f"{heading}\n  When b\n  Then c\n  Examples:\n    | a |")
    problems = rf.lint(sections(scenarios=text))
    named = [p for p in problems if f"`{heading}`" in p]
    assert len(named) == 1, problems
    assert ("Given into each scenario" if "ackground" in heading.lower()
            else "write `Scenario:`") in named[0]
    assert any("S-9 has no `When`" in p for p in problems), problems
    assert any("S-9 has no `Then`" in p for p in problems), problems
    assert len(problems) == 3, problems


def test_a_heading_inside_a_doc_string_is_text():
    quoted = scenario(EXTRA, steps=("Given a file", '"""', "Scenario: inside", "Background:",
                                    "example: x", '"""', "When read", "Then it is text"))
    assert rf.lint(sections(scenarios=f"{SCENARIOS}\n\n{quoted}")) == []
    assert rf.counts(sections(scenarios=f"{SCENARIOS}\n\n{quoted}"))["scenarios"] == 5


# --- what a refine replaces --------------------------------------------------------------

def test_dropped_scenarios_are_whole_blocks_and_loose_lines():
    old = ("```gherkin\n# group\n@S-1 @edge\n# why\n@FR-1\nScenario: a\n  Given x\n\n"
           "@S-2\nScenario Outline: b\n  Given <v>\n  @slow\n  Examples:\n    | v |\n    | 1 |\n"
           "No @risk: one user only\n```")
    assert rf.dropped_scenarios(old, old) == []
    assert rf.dropped_scenarios("", old) == []
    # a block added next to the fence or a waiver changes no old block
    assert rf.dropped_scenarios(old, old + "\n\n@S-3\nScenario: c\n  Given y") == []
    assert rf.dropped_scenarios(old, old.replace("| 1 |", "| 2 |")) == [
        "@S-2", "Scenario Outline: b", "Given <v>", "@slow", "Examples:", "| v |", "| 1 |"]
    assert rf.dropped_scenarios(old, old.replace("@edge", "@risk")) == [
        "@S-1 @edge", "@FR-1", "Scenario: a", "Given x"]
    assert rf.dropped_scenarios(old, old.replace("No @risk: one user only\n", "")) == [
        "No @risk: one user only"]
    assert rf.dropped_scenarios("### Scenario: hand\n  Given h", "") == [
        "### Scenario: hand", "Given h"]
    assert rf.dropped_scenarios("free words", "other") == ["free words"]


def test_a_second_refine_keeps_what_it_replaces_verbatim_in_the_feed(cfg, tmp_path):
    a, path = mk(cfg), tmp_path / "r.md"
    spaced = scenario("@S-7 @edge @FR-1", "two  spaces", ('Given "a  b"', "When c", "Then d"))
    waived = SCENARIOS.replace(RISK, "No @risk: one user, one tab")
    path.write_text(refine_file(scenarios=f"{waived}\n\n{spaced}"), encoding="utf-8")
    assert refine(a, path) == 0
    gap = "- G-1 [closed: evidence] may two names match? -> no (the form refuses it, ui.ts:12)"
    path.write_text(refine_file(requirements=REQUIREMENTS.replace(gap, "Gaps: none - tried two names")),
                    encoding="utf-8")
    assert refine(a, path) == 0
    feed = ticket(cfg, a)["sections"][tk.SECTION_FEED].splitlines()
    assert len(feed) == 2
    assert f"replaced requirements: {gap}; criteria unchanged; replaced scenarios: " in feed[1]
    assert ('replaced scenarios: No @risk: one user, one tab | @S-7 @edge @FR-1 | '
            'Scenario: two  spaces | Given "a  b" | When c | Then d') in feed[1]
    assert "same name" not in feed[1]                       # an untouched block is not quoted


def test_hand_written_sections_survive_the_first_refine(cfg, src):
    a = mk(cfg)
    path = tk.find_ticket(cfg.vault, a)
    path.write_text(path.read_text(encoding="utf-8").replace(
        "## Acceptance criteria",
        "## Requirements\n\nOWNERWORD must hold\n\n## Acceptance criteria"), encoding="utf-8")
    assert refine(a, src) == 0
    assert "replaced requirements: OWNERWORD must hold; " in ticket(cfg, a)["sections"][tk.SECTION_FEED]


# --- a repeated heading ---------------------------------------------------------------

@pytest.mark.parametrize("flag, name", [
    ("--criteria", "Acceptance criteria"), ("--goal", "Goal"), ("--verdict", "Verdict")])
def test_a_repeated_heading_is_refused_and_nothing_is_lost(cfg, src, capsys, flag, name):
    a = mk(cfg)
    path = tk.find_ticket(cfg.vault, a)
    path.write_text(path.read_text(encoding="utf-8") + f"\n## {name}\n\nSECONDWORD\n",
                    encoding="utf-8")
    before = snapshot(cfg)
    capsys.readouterr()
    assert board("edit", a, flag, "new text") == 1
    err = capsys.readouterr().err
    assert f"2 '## {name}' headings" in err and "by hand" in err and "Traceback" not in err
    assert snapshot(cfg) == before
    if flag != "--verdict":                                 # refine does not write the Verdict
        assert refine(a, src) == (1 if name == "Acceptance criteria" else 0)
        if name == "Acceptance criteria":
            assert f"## {name}" in capsys.readouterr().err and snapshot(cfg) == before


# --- the rest ---------------------------------------------------------------------------

def test_a_refinement_file_with_a_bom_is_read(cfg, tmp_path):
    a, path = mk(cfg), tmp_path / "bom.md"
    path.write_text(refine_file(), encoding="utf-8-sig")
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert refine(a, path) == 0


def test_gate_refuses_an_unknown_level(cfg, capsys):
    a = mk(cfg)
    tk.update_ticket(tk.find_ticket(cfg.vault, a), fields={"level": "T9"})
    capsys.readouterr()
    assert board("move", a, "ready") == 1
    assert "unknown level 'T9'" in capsys.readouterr().err
    assert ticket(cfg, a)["frontmatter"]["status"] == "backlog"

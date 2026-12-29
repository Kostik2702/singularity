"""The board: a view over tickets plus the rules for moving them.

Pure logic over `knowledge/tickets.py`; the CLI (`commands/board.py`) only
prints. Every rule that can refuse a move lives here so `mb board move` and
`mb board check` cannot disagree.

Refusal codes (stable, they appear in `--json`):

    bad_transition       the status graph has no such edge           (never bypassed)
    done_requires_review `done` is reachable only from `review`      (never bypassed)
    no_owns              in-progress without `owns` on a file-changing kind (force-able)
    blocked_cycle        `blocked_by` loops back to the ticket          (never bypassed)
    no_verdict           moving to `done` with an empty Verdict       (force-able)
    no_style             `move ... done` on a ticket that asks for the code style
                         check, whatever its Verdict says: only `accept` with
                         `--style` closes it                          (force-able)
    unknown_ref          `blocked_by` / `parent` names no ticket      (never bypassed)
    blocked_open         a `blocked_by` ticket is not done            (force-able)
    no_criteria          empty "Acceptance criteria"                  (force-able)
    not_refined          level not chosen, or T-lite / T-full with sections the
                         refinement lint rejects (backlog -> ready and
                         ready -> in-progress only)                    (force-able)
    wip_limit            too many tickets in-progress in the project  (force-able)
    owns_overlap         `owns` collides with an in-progress ticket   (force-able)

Public API:

    Violation(code, message)
    can_force(violations)                  -> bool
    TRANSITIONS                            status -> allowed next statuses
    columns(tickets)                       -> {status: [ticket, ...]} for every status
    next_ready(tickets)                    -> ready tickets with all blockers done, best first
    criteria_filled(text)                  -> bool
    owns_collide(a, b)                     -> [(x, y)]  overlapping entry pairs, as written
    wip_limit(cfg_get, project)            -> int
    asks_style(ticket)                             -> bool  feature, task, bug, chore, or
                                                      any other kind with `owns`, epic never
    style_value(raw)                               -> str   `--style` as one line, or BoardError
    check_move(tickets, ticket, target, limit, style=None)  -> [Violation]
    check_all(tickets, limit_for)          -> [dict]   invariants over the whole board
    move(vault, cfg_get, ticket_id, target, force_reason=None, by=None, style=None) -> dict
    accept(vault, cfg_get, ticket_id, verdict, style=None, by=None)     -> dict
    add_note(vault, ticket_id, text, by=None)      -> dict
    assign(vault, ticket_id, assignee=None, agent=None, by=None) -> dict
    find_cycle(blocked)                 -> list[str] | None   a blocked_by cycle (incl. self-block)
    edit(vault, ticket_id, changes, by=None) -> dict
        `changes` keys: parent, goal, criteria (list, replaces), add_criteria (list), verdict,
        title, priority, kind, level / level_reason, blocked_by / remove_blocked_by,
        owns / remove_owns.
        id, status and project are refused (status moves only through `move`).
    check_refinement(vault, ticket_id, text)       -> dict   lint a refinement file, write nothing
    refine(vault, ticket_id, text, tester, analyst=None, by=None) -> dict
        write Requirements, Acceptance criteria and Scenarios from the file in one
        locked update; what it replaces in the three goes to the Feed line.

Two `owns` entries overlap when some path fits both. A path fits an entry when
it equals it, lies inside it as a directory (entries without a mask only), or
matches it as a mask: `*` and `**` take any characters, `/` included, `**/` is
zero or more directories, `{a,b}` is either variant (`{a}`, unclosed and nested
braces, `?` and `[` are ordinary characters). Against a mask, an entry without
one is a file when its last segment has a dot and no trailing `/`, unless the
mask's constant start (before the first `*`) lies inside it; otherwise it is a
directory.

The gate applies to the kinds of OWNS_KINDS and only to a ticket whose
frontmatter HAS `level`: one created before refinement has none and stays exempt
until a level is set.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import refinement as rf
from . import tickets as tk

DEFAULT_WIP_LIMIT = 4
# kinds whose work changes files: without `owns` they would collide invisibly
OWNS_KINDS = ("feature", "task", "bug", "chore")
# the two ways a `--style` value may begin: checked, or nothing to check
_STYLE_ANSWERS = ("clean", "n/a")
_CRITERIA_FROM = ("ready", "in-progress", "review", "done")
_PLACEHOLDERS = {"tbd", "todo", "-", "- [ ]", "*", "n/a", "..."}
_FORCEABLE = ("blocked_open", "no_criteria", "wip_limit", "owns_overlap", "no_verdict", "no_style",
              "no_owns", "not_refined")
# the moves that start work; a return (from blocked or review) is not refined anew
_REFINEMENT_GATED = (("backlog", "ready"), ("ready", "in-progress"))
_REFINED_LEVELS = ("T-lite", "T-full")
_REFINABLE_STATUSES = ("backlog", "ready", "blocked")

TRANSITIONS: dict[str, tuple[str, ...]] = {
    "backlog": ("ready", "blocked"),
    "ready": ("in-progress", "backlog", "blocked"),
    "in-progress": ("review", "blocked"),
    "review": ("done", "in-progress", "blocked"),
    "blocked": (),          # only back to `blocked_from`, see _allowed
    "done": (),
}


@dataclass(frozen=True)
class Violation:
    code: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


def can_force(violations: list[Violation]) -> bool:
    return all(v.code in _FORCEABLE for v in violations)


def _fm(ticket: dict[str, Any]) -> dict[str, Any]:
    return ticket["frontmatter"]


def _id(ticket: dict[str, Any]) -> str:
    return str(_fm(ticket)["id"])


def columns(tickets: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    cols: dict[str, list[dict[str, Any]]] = {s: [] for s in tk.STATUSES}
    for t in tickets:
        cols.setdefault(str(_fm(t).get("status")), []).append(t)
    return cols


def _by_id(tickets: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {_id(t): t for t in tickets}


def _open_blockers(t: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> list[str]:
    return [b for b in _fm(t).get("blocked_by") or []
            if b not in by_id or _fm(by_id[b]).get("status") != "done"]


def _unknown_refs(t: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> list[str]:
    refs = list(_fm(t).get("blocked_by") or [])
    if _fm(t).get("parent"):
        refs.append(str(_fm(t)["parent"]))
    return [r for r in refs if r not in by_id]


_PRIORITY_RANK = {p: i for i, p in enumerate(tk.PRIORITIES)}


def next_ready(tickets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Non-epic `ready` tickets whose blockers are all `done` (an unknown blocker counts
    as open), ordered P0 to P3 and then by id."""
    by_id = _by_id(tickets)
    ready = [t for t in tickets if _fm(t).get("status") == "ready"
             and not _is_epic(t) and not _open_blockers(t, by_id)]
    return sorted(ready, key=lambda t: (_PRIORITY_RANK.get(str(_fm(t).get("priority")), 99),
                                        tk._id_key(_id(t))))


def criteria_filled(text: str) -> bool:
    """False for empty text, an HTML comment only, or placeholder lines only."""
    stripped = re.sub(r"<!--.*?-->", "", text or "", flags=re.S)
    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
    return any(ln.lower() not in _PLACEHOLDERS for ln in lines)


def _norm_path(p: str) -> str:
    p = p.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


def _expand_braces(entry: str) -> list[str]:
    """The variants of `{a,b}` groups; a group that is unclosed, nested or has no
    comma stays as ordinary characters."""
    opened: list[int] = []
    closed: list[tuple[int, int]] = []
    for i, ch in enumerate(entry):
        if ch == "{":
            opened.append(i)
        elif ch == "}" and opened:
            closed.append((opened.pop(), i))
    variants, done = [""], 0
    for start, end in sorted(closed):
        body = entry[start + 1:end]
        nested = any(s < start and end < e for s, e in closed)
        if nested or "," not in body or "{" in body or "}" in body:
            continue
        variants = [v + entry[done:start] + alt for v in variants for alt in body.split(",")]
        done = end + 1
    return [v + entry[done:] for v in variants]


def _pattern_steps(pattern: str) -> list[list[tuple[str | None, int]]]:
    """A mask as an automaton: state -> [(label, next)]; label None consumes
    nothing, "" consumes any character. The last state accepts."""
    steps: list[list[tuple[str | None, int]]] = [[]]
    i = 0
    while i < len(pattern):
        here = len(steps) - 1
        if pattern.startswith("**/", i):      # nothing, or anything up to a `/`
            inner, after = here + 1, here + 2
            steps[here] += [(None, after), (None, inner)]
            steps += [[("", inner), ("/", after)], []]
            i += 3
            continue
        if pattern[i] == "*":
            steps[here] += [(None, here + 1), ("", here)]
        else:
            steps[here].append((pattern[i], here + 1))
        steps.append([])
        i += 1
    return steps


def _patterns_meet(a: str, b: str) -> bool:
    """True when some string matches both masks. Each pair of positions is
    visited once, so many stars cost len(a) * len(b), not exponential time."""
    sa, sb = _pattern_steps(a), _pattern_steps(b)
    goal = (len(sa) - 1, len(sb) - 1)
    seen = {(0, 0)}
    todo = [(0, 0)]
    while todo:
        i, j = todo.pop()
        if (i, j) == goal:
            return True
        found = [(n, j) for label, n in sa[i] if label is None]
        found += [(i, n) for label, n in sb[j] if label is None]
        found += [(n, m) for x, n in sa[i] for y, m in sb[j]
                  if x is not None and y is not None and (not x or not y or x == y)]
        for state in found:
            if state not in seen:
                seen.add(state)
                todo.append(state)
    return False


def _shapes(entry: str, other: str) -> list[str]:
    """The masks that cover one brace-free entry when compared with `other`."""
    path = _norm_path(entry)
    if "*" in path:
        return [path]
    is_file = ("." in path.rsplit("/", 1)[-1]
               and not entry.strip().replace("\\", "/").endswith("/")
               and not _norm_path(other).partition("*")[0].startswith(path + "/"))
    return [path] if is_file else [path, path + "/*"]


def _variants_collide(a: str, b: str) -> bool:
    x, y = _norm_path(a), _norm_path(b)
    if not x or not y:
        return False
    if "*" not in x and "*" not in y:
        return x == y or x.startswith(y + "/") or y.startswith(x + "/")
    return any(_patterns_meet(p, q) for p in _shapes(a, b) for q in _shapes(b, a))


def owns_collide(a: list[str], b: list[str]) -> list[tuple[str, str]]:
    """Pairs (x, y), as written, with x from a and y from b such that some path
    fits both (the rules are in the module docstring)."""
    return [(x, y) for x in a for y in b
            if any(_variants_collide(v, w) for v in _expand_braces(x) for w in _expand_braces(y))]


def wip_limit(cfg_get: Any, project: str) -> int:
    entry = (cfg_get("projects", {}) or {}).get(project)
    per = entry.get("wip_limit") if isinstance(entry, dict) else None
    if isinstance(per, int) and not isinstance(per, bool) and per >= 1:
        return per
    base = cfg_get("board_wip_limit", DEFAULT_WIP_LIMIT)
    return base if isinstance(base, int) and not isinstance(base, bool) and base >= 1 \
        else DEFAULT_WIP_LIMIT


def _is_epic(t: dict[str, Any]) -> bool:
    return _fm(t).get("kind") == "epic"


def asks_style(ticket: dict[str, Any]) -> bool:
    """Does closing this ticket need the result of the code style check?"""
    fm = _fm(ticket)
    if _is_epic(ticket):
        return False
    return fm.get("kind") in OWNS_KINDS or bool(fm.get("owns"))


def style_value(raw: str | None) -> str:
    """The `--style` answer as the one line the ticket keeps."""
    text = " ".join((raw or "").split())
    answer, colon, detail = text.partition(":")
    if not colon or answer not in _STYLE_ANSWERS or not any(c.isalnum() for c in detail):
        raise BoardError('accept needs the result of the code style check of this diff: '
                         '--style "clean: <who checked what>" or '
                         '--style "n/a: <why there is nothing to check>"')
    return text


def _in_progress(tickets: list[dict[str, Any]], project: str,
                 skip: str | None = None) -> list[dict[str, Any]]:
    return [t for t in tickets if _fm(t).get("project") == project
            and _fm(t).get("status") == "in-progress" and not _is_epic(t)
            and _id(t) != skip]


def _allowed(ticket: dict[str, Any], target: str) -> bool:
    fm = _fm(ticket)
    current = str(fm.get("status"))
    if current == "blocked":
        return target == (fm.get("blocked_from") or "backlog")
    return target in TRANSITIONS.get(current, ())


def _not_refined(ticket: dict[str, Any]) -> Violation | None:
    fm, tid = _fm(ticket), _id(ticket)
    if fm.get("kind") not in OWNS_KINDS or "level" not in fm:
        return None
    level = fm["level"]
    if level not in tk.LEVELS:
        message = (f"{tid} has {'no level' if level is None else f'an unknown level {level!r}'}: "
                   f"choose one (mb board edit {tid} --level {'|'.join(tk.LEVELS)})")
    elif level in _REFINED_LEVELS and (problems := rf.lint(ticket["sections"])):
        message = (f"{tid} is {level} and not refined: {'; '.join(problems)} "
                   f"(mb board refine {tid} --from FILE)")
    else:
        return None
    return Violation("not_refined", message)


def check_move(tickets: list[dict[str, Any]], ticket: dict[str, Any],
               target: str, limit: int, style: str | None = None) -> list[Violation]:
    """Every reason `ticket` may not go to `target`; empty means allowed.
    `style` is the value `accept` has already checked; a bare move has none."""
    fm, tid, by_id = _fm(ticket), _id(ticket), _by_id(tickets)
    current = str(fm.get("status"))
    out: list[Violation] = []
    if target not in tk.STATUSES:
        return [Violation("bad_transition", f"unknown status '{target}'")]
    if target == "done" and current != "review":
        out.append(Violation("done_requires_review",
                             f"{tid} is '{current}': done is reachable only from review"))
    elif target == "done" and not ticket["sections"][tk.SECTION_VERDICT].strip():
        out.append(Violation("no_verdict", f"{tid} has an empty Verdict: write it first "
                                           f"(mb board edit {tid} --verdict ...)"))
    elif not _allowed(ticket, target):
        out.append(Violation("bad_transition", f"{tid}: {current} -> {target} is not an allowed move"))
    # its own `if`, so a forced close over an empty Verdict records both codes
    if target == "done" and style is None and asks_style(ticket):
        out.append(Violation("no_style", f"{tid} is closed only by accept, with the code style "
                                         f"result of the last diff (mb board accept {tid} --verdict ... "
                                         f"--style \"clean: ...\" or \"n/a: ...\")"))
    for ref in _unknown_refs(ticket, by_id):
        out.append(Violation("unknown_ref", f"{tid} refers to {ref}, which is not a ticket"))
    if target in _CRITERIA_FROM and not criteria_filled(ticket["sections"][tk.SECTION_CRITERIA]):
        out.append(Violation("no_criteria", f"{tid} has no acceptance criteria"))
    if (current, target) in _REFINEMENT_GATED and (unrefined := _not_refined(ticket)):
        out.append(unrefined)
    if target == "in-progress":
        open_ = _open_blockers(ticket, by_id)
        if open_:
            out.append(Violation("blocked_open", f"{tid} is blocked by {', '.join(open_)} (not done)"))
        if not _is_epic(ticket):
            project = str(fm.get("project"))
            running = _in_progress(tickets, project, skip=tid)
            if len(running) >= limit:
                out.append(Violation("wip_limit", f"{project} already has {len(running)} in progress "
                                                  f"(limit {limit})"))
            mine = list(fm.get("owns") or [])
            if fm.get("kind") in OWNS_KINDS and not mine:
                out.append(Violation("no_owns", f"{tid} is a {fm.get('kind')} without `owns`: name the "
                                                f"files or areas it may change (mb board edit {tid} --owns ...)"))
            for other in running:
                clash = owns_collide(mine, list(_fm(other).get("owns") or []))
                if clash:
                    out.append(Violation("owns_overlap", f"{tid} owns {clash[0][0]}, which "
                                                         f"{_id(other)} (in progress) owns as {clash[0][1]}"))
    return out


def find_cycle(blocked: dict[str, list[str]]) -> list[str] | None:
    """A cycle in the `blocked_by` graph as [a, b, ..., a], or None. A ticket
    blocked by itself is the one-element cycle [a, a]."""
    state: dict[str, int] = {}

    def walk(node: str, trail: list[str]) -> list[str] | None:
        state[node] = 1
        for nxt in blocked.get(node, []):
            if state.get(nxt) == 1:
                return trail[trail.index(nxt):] + [nxt] if nxt in trail else [nxt, nxt]
            if nxt in blocked and state.get(nxt) is None:
                found = walk(nxt, trail + [nxt])
                if found:
                    return found
        state[node] = 2
        return None

    for start in sorted(blocked):
        if state.get(start) is None:
            found = walk(start, [start])
            if found:
                return found
    return None


def check_all(tickets: list[dict[str, Any]], limit_for: Any) -> list[dict[str, str]]:
    """Invariants of the whole board as [{"id", "code", "message"}]."""
    by_id, found = _by_id(tickets), []

    def add(t: dict[str, Any], v: Violation) -> None:
        found.append({"id": _id(t), **v.as_dict()})

    for t in tickets:
        fm, status = _fm(t), str(_fm(t).get("status"))
        if status not in tk.STATUSES:
            add(t, Violation("bad_transition", f"unknown status '{status}'"))
        for ref in _unknown_refs(t, by_id):
            add(t, Violation("unknown_ref", f"refers to {ref}, which is not a ticket"))
        if status in _CRITERIA_FROM and not criteria_filled(t["sections"][tk.SECTION_CRITERIA]):
            add(t, Violation("no_criteria", f"is '{status}' without acceptance criteria"))
        if status == "ready" and (unrefined := _not_refined(t)):
            add(t, unrefined)
        if status in ("in-progress", "review", "done"):
            open_ = _open_blockers(t, by_id)
            if open_ and status == "in-progress":
                add(t, Violation("blocked_open", f"is in progress while {', '.join(open_)} is not done"))
        if status == "done" and not t["sections"][tk.SECTION_VERDICT].strip():
            add(t, Violation("no_verdict", "is done with an empty Verdict"))
        if not t["path"].name.startswith(f"{fm.get('id')} - "):
            add(t, Violation("id_mismatch", f"file name {t['path'].name} does not start with its id"))
    cycle = find_cycle({_id(t): list(_fm(t).get("blocked_by") or []) for t in tickets})
    if cycle:
        add(by_id[cycle[0]], Violation("blocked_cycle", "blocked_by loops: " + " -> ".join(cycle)))
    for project in sorted({str(_fm(t).get("project")) for t in tickets}):
        running = _in_progress(tickets, project)
        limit = limit_for(project)
        if len(running) > limit:
            add(running[0], Violation("wip_limit", f"{project} has {len(running)} in progress "
                                                   f"(limit {limit})"))
        for a in running:
            if _fm(a).get("kind") in OWNS_KINDS and not _fm(a).get("owns"):
                add(a, Violation("no_owns", "is in progress without `owns`"))
        for i, a in enumerate(running):
            for b in running[i + 1:]:
                clash = owns_collide(list(_fm(a).get("owns") or []), list(_fm(b).get("owns") or []))
                if clash:
                    add(a, Violation("owns_overlap", f"owns {clash[0][0]}, also owned by in-progress "
                                                     f"{_id(b)} ({clash[0][1]})"))
    return found


class BoardError(Exception):
    """Unknown ticket or other usage error (not a rule refusal)."""


def _need(vault: Path, ticket_id: str) -> Path:
    if not tk._ID_RE.fullmatch(ticket_id):
        raise BoardError(f"'{ticket_id}' is not a ticket id like DD-12")
    path = tk.find_ticket(vault, ticket_id)
    if path is None:
        raise BoardError(f"no ticket {ticket_id}")
    return path


class Refused(Exception):
    def __init__(self, violations: list[Violation]):
        super().__init__("; ".join(v.message for v in violations))
        self.violations = violations


def move(vault: Path, cfg_get: Any, ticket_id: str, target: str,
         force_reason: str | None = None, by: str | None = None,
         style: str | None = None) -> dict[str, Any]:
    """Move a ticket; raise `Refused` (file untouched) when a rule says no.
    `force_reason` bypasses only the force-able codes and is written to the
    Feed. The rules are evaluated under the ticket's lock, on current content.
    `style` comes from `accept` only and is written to the Feed line."""
    path = _need(vault, ticket_id)
    state: dict[str, Any] = {}

    def gate(parsed: dict[str, Any]) -> None:
        everyone = [parsed if _id(t) == ticket_id else t for t in tk.iter_tickets(vault)]
        project = str(_fm(parsed).get("project"))
        violations = check_move(everyone, parsed, target, wip_limit(cfg_get, project), style)
        if violations:
            if not (force_reason and can_force(violations)):
                raise Refused(violations)
            state["forced"] = violations
        state["from"] = str(_fm(parsed).get("status"))

    def fields(parsed: dict[str, Any]) -> dict[str, Any]:
        was = str(_fm(parsed).get("status"))
        out: dict[str, Any] = {"status": target}
        if target == "blocked":
            out["blocked_from"] = was
        elif was == "blocked":
            out["blocked_from"] = None
        return out

    def feed_for(parsed: dict[str, Any]) -> str:
        line = f"status {_fm(parsed).get('status')} -> {target}"
        if style is not None:
            line += f"; Style: {style}"
        if force_reason:
            line += f" [force: {force_reason}]"
        if state.get("forced"):
            line += f" (bypassed: {', '.join(dict.fromkeys(v.code for v in state['forced']))})"
        return line

    result = tk.update_ticket(path, fields=fields, feed=feed_for, by=by, check=gate)
    return {"id": ticket_id, "from": state["from"], "to": target,
            "forced": [v.code for v in state.get("forced", [])], "path": str(result["path"])}


def add_note(vault: Path, ticket_id: str, text: str, by: str | None = None) -> dict[str, Any]:
    if not text.strip():
        raise BoardError("empty note")
    path = _need(vault, ticket_id)
    tk.update_ticket(path, feed=text, by=by)
    return {"id": ticket_id, "path": str(path)}


class NotRefined(BoardError):
    """A refinement file the lint rejects; `problems` lists every reason."""

    def __init__(self, ticket_id: str, problems: list[str]):
        super().__init__(f"{ticket_id}: the refinement file is not clean:\n  " + "\n  ".join(problems))
        self.problems = problems


def _refinement_sections(ticket_id: str, text: str) -> dict[str, str]:
    sections, problems = rf.split_file(text)
    problems = problems or rf.lint(sections)
    if problems:
        raise NotRefined(ticket_id, problems)
    return sections


def check_refinement(vault: Path, ticket_id: str, text: str) -> dict[str, Any]:
    """Lint a refinement file for an existing ticket; nothing is written."""
    _need(vault, ticket_id)
    return {"id": ticket_id, "counts": rf.counts(_refinement_sections(ticket_id, text))}


def refine(vault: Path, ticket_id: str, text: str, tester: str | None,
           analyst: str | None = None, by: str | None = None) -> dict[str, Any]:
    """Write the three refined sections of a backlog, ready or blocked T-lite /
    T-full ticket. Any refusal leaves the file untouched."""
    tester = (tester or "").strip()
    analyst = "lead" if analyst is None else analyst.strip()
    if not tester or not analyst:
        raise BoardError("refine needs --tester <agent id> (and a non-empty --analyst, if given)")
    if tester.casefold() == analyst.casefold():
        raise BoardError(f"analyst and tester are both '{tester}': the author cannot check himself")
    path = _need(vault, ticket_id)
    new = _refinement_sections(ticket_id, text)
    counts = rf.counts(new)

    def gate(parsed: dict[str, Any]) -> None:
        fm = _fm(parsed)
        if fm.get("status") not in _REFINABLE_STATUSES:
            raise BoardError(f"{ticket_id} is '{fm.get('status')}': refine takes a ticket in "
                             f"{', '.join(_REFINABLE_STATUSES)}")
        if fm.get("level") not in _REFINED_LEVELS:
            raise BoardError(f"{ticket_id} has level {fm.get('level') or 'none'}: refine takes "
                             f"{' or '.join(_REFINED_LEVELS)} (mb board edit {ticket_id} --level ...)")

    def rewrite(note: str, parsed: dict[str, Any]) -> str:
        previous = tk.SECTION_GOAL
        for name in rf.SECTIONS:
            note = tk.put_section(note, name, new[name], after=previous)
            previous = name
        return note

    def feed(parsed: dict[str, Any]) -> str:
        old = parsed["sections"]
        draft = old[tk.SECTION_CRITERIA]
        if draft == new[tk.SECTION_CRITERIA]:
            criteria = "criteria unchanged"
        else:
            kept = " | ".join(ln.strip() for ln in draft.splitlines() if ln.strip())
            criteria = f"replaced draft criteria: {kept}" if kept else "there were no draft criteria"
        replaced = [criteria]
        for name, label, dropped, where in (
                (tk.SECTION_REQUIREMENTS, "requirements", rf.dropped_lines, 0),
                (tk.SECTION_SCENARIOS, "scenarios", rf.dropped_scenarios, 2)):
            if old[name]:                         # nothing to say about an empty one
                lost = " | ".join(dropped(old[name], new[name]))
                replaced.insert(where, f"replaced {label}: {lost}" if lost else f"{label} unchanged")
        summary = ", ".join(f"{name} {n}" for name, n in counts.items())
        return f"refined: analyst {analyst}, tester {tester}; {summary}; {'; '.join(replaced)}"

    tk.update_ticket(path, check=gate, rewrite=rewrite, feed=feed, by=by, verbatim=True)
    return {"id": ticket_id, "analyst": analyst, "tester": tester, "counts": counts,
            "path": str(path)}


def assign(vault: Path, ticket_id: str, assignee: str | None = None,
           agent: str | None = None, by: str | None = None) -> dict[str, Any]:
    if assignee is None and agent is None:
        raise BoardError("nothing to assign: give --assignee and/or --agent")
    path = _need(vault, ticket_id)
    fields: dict[str, Any] = {}
    parts = []
    if assignee is not None:
        fields["assignee"] = assignee
        parts.append(f"assignee={assignee}")
    if agent is not None:
        fields["agent"] = agent
        parts.append(f"agent={agent}")
    tk.update_ticket(path, fields=fields, feed="assigned " + " ".join(parts), by=by)
    return {"id": ticket_id, "path": str(path), "assignee": assignee, "agent": agent}


def start(vault: Path, cfg_get: Any, ticket_id: str, assignee: str | None = None,
          force_reason: str | None = None, by: str | None = None) -> dict[str, Any]:
    """Take a backlog or ready ticket to in-progress through the ordinary moves,
    so every rule and Feed line is the same as two manual `move` calls. A
    refusal on the second move leaves the ticket at ready and propagates."""
    status = str(_fm(tk.parse_ticket(_need(vault, ticket_id))).get("status"))
    if status not in ("backlog", "ready", "in-progress"):
        raise BoardError(f"{ticket_id} is '{status}': start takes a backlog or ready ticket")
    forced: list[str] = []
    if status == "backlog":
        forced += move(vault, cfg_get, ticket_id, "ready", force_reason=force_reason, by=by)["forced"]
    if status != "in-progress":
        forced += move(vault, cfg_get, ticket_id, "in-progress",
                       force_reason=force_reason, by=by)["forced"]
    if assignee is not None:
        assign(vault, ticket_id, assignee=assignee, by=by)
    return {"id": ticket_id, "from": status, "to": "in-progress", "forced": forced,
            "assignee": assignee}


def accept(vault: Path, cfg_get: Any, ticket_id: str, verdict: str,
           style: str | None = None, by: str | None = None) -> dict[str, Any]:
    """Write the lead's verdict and close the ticket. No force: a forced close
    stays a deliberate, separate `move ID done --force-reason`. The status
    and the style result are checked before the verdict is written, so a wrong
    ticket or answer leaves the file untouched."""
    if not verdict.strip():
        raise BoardError("accept needs a verdict: what was run and the numbers")
    ticket = tk.parse_ticket(_need(vault, ticket_id))
    status = str(_fm(ticket).get("status"))
    if status not in ("in-progress", "review"):
        raise BoardError(f"{ticket_id} is '{status}': accept takes a ticket in progress or in review")
    # given where nothing asks for it, the answer is held to the same form
    if style is not None or asks_style(ticket):
        style = style_value(style)
        verdict = f"{verdict.strip()}\n\nStyle: {style}"
    edit(vault, ticket_id, {"verdict": verdict}, by=by)
    if status == "in-progress":
        move(vault, cfg_get, ticket_id, "review", by=by)
    move(vault, cfg_get, ticket_id, "done", by=by, style=style)
    return {"id": ticket_id, "from": status, "to": "done"}


EDITABLE_FM = ("priority", "kind", "level")
_CHOICES = {"priority": tk.PRIORITIES, "kind": tk.KINDS, "level": tk.LEVELS}
_LOCKED = ("id", "status", "project")
_TEXT_KEYS = ("goal", "verdict", "title", "criteria", "add_criteria", "parent", "level_reason")
_LIST_KEYS = ("blocked_by", "remove_blocked_by", "owns", "remove_owns")


def _checklist(items: list[str]) -> str:
    return "\n".join(f"- [ ] {i.strip()}" for i in items if i.strip())


def _merge(current: list[str], add: list[str] | None, remove: list[str] | None) -> list[str]:
    out = [x for x in current if x not in set(remove or [])]
    return out + [x for x in (add or []) if x not in out]


def edit(vault: Path, ticket_id: str, changes: dict[str, Any], by: str | None = None) -> dict[str, Any]:
    """Edit a ticket's body and descriptive fields atomically under its lock.
    Raises BoardError for a locked or unknown field and `Refused` (file
    untouched) when the new `blocked_by` names no ticket or the new `owns`
    collides with another in-progress ticket of the project."""
    changes = {k: v for k, v in changes.items() if v is not None and v != []}
    for key in changes:
        if key not in EDITABLE_FM + _TEXT_KEYS + _LIST_KEYS:
            if key in _LOCKED:
                hint = "use `mb board move`" if key == "status" else "it is fixed at creation"
                raise BoardError(f"'{key}' cannot be edited: {hint}")
            raise BoardError(f"unknown field '{key}'")
    if not changes:
        raise BoardError("nothing to edit")
    for key, allowed in _CHOICES.items():
        if key in changes and changes[key] not in allowed:
            raise BoardError(f"{key} '{changes[key]}' is not one of: {', '.join(allowed)}")
    level, reason = changes.get("level"), changes.get("level_reason")
    tk.check_level(level, reason)
    path = _need(vault, ticket_id)

    def prospective(parsed: dict[str, Any]) -> dict[str, Any]:
        fm = dict(_fm(parsed))
        for key in EDITABLE_FM:
            if key in changes:
                fm[key] = changes[key]
        if "blocked_by" in changes or "remove_blocked_by" in changes:
            fm["blocked_by"] = _merge(list(fm.get("blocked_by") or []),
                                      changes.get("blocked_by"), changes.get("remove_blocked_by"))
        if "owns" in changes or "remove_owns" in changes:
            fm["owns"] = _merge(list(fm.get("owns") or []),
                                changes.get("owns"), changes.get("remove_owns"))
        if "title" in changes:
            fm["title"] = f"{ticket_id} {changes['title'].strip()}"
        if "parent" in changes:
            fm["parent"] = changes["parent"]
        return fm

    def gate(parsed: dict[str, Any]) -> None:
        for ref in [*(changes.get("blocked_by") or []), *([changes["parent"]] if "parent" in changes else [])]:
            if not tk._ID_RE.fullmatch(ref):
                raise BoardError(f"'{ref}' is not a ticket id like DD-12")
        everyone = tk.iter_tickets(vault)
        known = _by_id(everyone)
        found = [Violation("unknown_ref", f"{ref} is not a ticket")
                 for ref in [*(changes.get("blocked_by") or []),
                             *([changes["parent"]] if "parent" in changes else [])]
                 if ref not in known]
        fm = prospective(parsed)
        if changes.get("parent") == ticket_id:
            found.append(Violation("unknown_ref", f"{ticket_id} cannot be its own parent"))
        graph = {_id(t): list(_fm(t).get("blocked_by") or []) for t in everyone}
        graph[ticket_id] = list(fm.get("blocked_by") or [])
        cycle = find_cycle(graph)
        if cycle and ticket_id in cycle and ("blocked_by" in changes or "remove_blocked_by" in changes):
            found.append(Violation("blocked_cycle", "blocked_by would loop: " + " -> ".join(cycle)))
        if fm.get("status") == "in-progress" and fm.get("kind") != "epic" and (
                "owns" in changes or "kind" in changes):
            for other in _in_progress(everyone, str(fm.get("project")), skip=ticket_id):
                clash = owns_collide(list(fm.get("owns") or []),
                                     list(_fm(other).get("owns") or []))
                if clash:
                    found.append(Violation("owns_overlap", f"{ticket_id} would own {clash[0][0]}, "
                                           f"which {_id(other)} (in progress) owns as {clash[0][1]}"))
        if found:
            raise Refused(found)

    def fields(parsed: dict[str, Any]) -> dict[str, Any]:
        fm, old = prospective(parsed), _fm(parsed)
        return {k: fm[k] for k in (*EDITABLE_FM, "blocked_by", "owns", "title", "parent")
                if fm.get(k) != old.get(k)}

    def rewrite(text: str, parsed: dict[str, Any]) -> str:
        if "goal" in changes:
            text = tk.replace_section(text, tk.SECTION_GOAL, changes["goal"])
        if "verdict" in changes:
            text = tk.replace_section(text, tk.SECTION_VERDICT, changes["verdict"])
        if "criteria" in changes or "add_criteria" in changes:
            have = (_checklist(changes["criteria"]) if "criteria" in changes
                    else parsed["sections"][tk.SECTION_CRITERIA])
            keep = have if criteria_filled(have) else ""
            extra = _checklist(changes.get("add_criteria") or [])
            text = tk.replace_section(text, tk.SECTION_CRITERIA,
                                      "\n".join(x for x in (keep, extra) if x))
        if "title" in changes:
            text = re.sub(r"^# .*$", lambda _m: f"# {ticket_id} {changes['title'].strip()}",
                          text, count=1, flags=re.M)
        return text

    edited = sorted(k for k in changes if k != "level_reason")
    line = f"edited: {', '.join(edited)} by {by or 'lead'}"
    if level:
        line += f"; level {level}" + (f": {reason}" if (reason or "").strip() else "")
    result = tk.update_ticket(path, fields=fields, check=gate, rewrite=rewrite, by=by, feed=line)
    return {"id": ticket_id, "edited": edited, "path": str(result["path"])}

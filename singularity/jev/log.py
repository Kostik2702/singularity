"""The Jev journal: one JSON line per call, the contract the mission-control
tab reads.

Path: `<machine_dir>/jev/log.jsonl` (git-ignored by the vault, machine-local).
Writing, rotating and reading take turns under one OS lock on `log.lock`, a
file that is never deleted. A writer that does not get it in time, or cannot
open the journal, puts its line into a file of its own, `log.late-*.jsonl`,
which reading adds in.

The all-time cost is what the balance is computed from, so it never resets and
counts every recorded line once. Past 5 MiB `log.1.jsonl` is renamed to
`log.fold-<n>.jsonl`, `log.jsonl` becomes `log.1.jsonl`, the cost of the fold
is added to `totals.json` together with `n` (`through`), and the fold is
deleted. A fold numbered above `through` is not counted yet and readers add it
themselves, so a step that is refused or cut off changes nothing. What cannot
be read is never taken for empty.

Writing is best-effort: a journal that cannot be written must never cost the
prompt or the search it describes.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import re
import time
import uuid
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from ..config import atomic_write_json
from ..knowledge.redact import redact
from ..platform.fslock import try_lock, unlock

MAX_BYTES = 5 * 1024 * 1024
HEAD_CHARS = 80
WRITE_WAIT_SECONDS = 0.3       # the router hook has under a second left for the journal
READ_WAIT_SECONDS = 2.0        # then read anyway: an answer matters more than the queue
_POLL_SECONDS = 0.005
SIZES = ("tiny", "small", "medium", "large")
_FOLD = re.compile(r"log\.fold-(\d+)\.jsonl")


class Snapshot(NamedTuple):
    """The journal at one moment."""
    rows: list[dict]           # both generations and the side files, oldest first
    carried: float             # cost of what has been rotated away
    unread: list[str]          # sources that exist and could not be used: the cost is incomplete
    rotation_stopped: bool     # totals.json is unusable


def jev_dir(cfg) -> Path:
    return cfg.machine_dir / "jev"


def path(cfg) -> Path:
    return jev_dir(cfg) / "log.jsonl"


def _number(value) -> float | None:
    """`value` as a finite float; None for anything else (text, list, NaN...)."""
    if type(value) not in (int, float):
        return None
    try:
        return float(value) if math.isfinite(value) else None
    except OverflowError:
        return None


def _price(row: dict) -> float:
    return _number(row.get("cost")) or 0.0


def _bytes_of(file: Path) -> bytes | None:
    """None when the file is not there; OSError when it is and cannot be read."""
    try:
        return file.read_bytes()
    except FileNotFoundError:
        return None


def _grab(file: Path, unread: list[str]) -> bytes | None:
    """`_bytes_of` for a reader: a file that cannot be read is named in `unread`."""
    try:
        return _bytes_of(file)
    except OSError:
        unread.append(file.name)
        return None


def _rows_of(raw: bytes | None) -> list[dict]:
    rows = []
    # on \n only: splitlines() also cuts at U+2028 and friends, which json leaves raw
    # inside a value
    for line in (raw or b"").split(b"\n"):
        try:
            row = json.loads(line.decode("utf-8", errors="replace"))
        except (ValueError, RecursionError):       # torn, or nested too deeply to parse
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _totals(raw: bytes | None) -> tuple[float, int]:
    """`(cost, through)` of totals.json, zeros when there is none. ValueError when
    it is damaged."""
    if raw is None:
        return 0.0, 0
    try:
        data = json.loads(raw)
    except RecursionError:                         # nested too deeply is damaged too
        data = None
    if isinstance(data, dict):
        cost, through = _number(data.get("cost")), data.get("through", 0)
        if cost is not None and type(through) is int and through >= 0:
            return cost, through
    raise ValueError("damaged totals.json")


def _folds(files) -> list[tuple[int, Path]]:
    return sorted((int(m[1]), f) for f in files if (m := _FOLD.fullmatch(f.name)))


def _finish_folds(folder: Path) -> int:
    """Count every uncounted fold into totals.json and delete the folds; the new
    `through`. Raises when an uncounted one cannot be counted, so that no other
    generation is moved aside on top of it."""
    totals = folder / "totals.json"
    cost, through = _totals(_bytes_of(totals))
    # iterdir, not glob: glob answers an unlistable folder with "no folds"
    for n, fold in _folds(folder.iterdir()):
        if n > through:
            cost, through = cost + sum(map(_price, _rows_of(fold.read_bytes()))), n
            atomic_write_json(totals, {"cost": cost, "through": through})
        with contextlib.suppress(OSError):     # counted: readers skip it, the next rotation retries
            fold.unlink()
    return through


def _rotate(target: Path) -> None:
    """Start a new generation. Under the lock; a failed step raises and stops."""
    folder = target.parent
    old = folder / "log.1.jsonl"
    through = _finish_folds(folder)
    # not `if old.exists()`: a refused stat must not lead to overwriting `old`
    with contextlib.suppress(FileNotFoundError):
        os.replace(old, folder / f"log.fold-{through + 1}.jsonl")
    os.replace(target, old)
    _finish_folds(folder)


def _write_log(target: Path, line: str) -> bool | None:
    """Rotate if due and append, under the lock. True: the line is in. None:
    log.jsonl is as it was. False: a piece of the line may be stuck in it."""
    with contextlib.suppress(Exception):       # a half-done rotation never costs the line
        if target.stat().st_size > MAX_BYTES:
            _rotate(target)
    before = None
    try:
        with open(target, "a", encoding="utf-8", errors="replace") as fh:
            before = os.fstat(fh.fileno()).st_size
            fh.write(line)
        return True
    except OSError:
        if before is None:
            return None
        try:
            os.truncate(target, before)
        except OSError:
            return False
        return None


def _write_late(folder: Path, line: str) -> bool:
    """The line in a new file of its own, never over an existing one."""
    while True:
        late = folder / f"log.late-{os.getpid()}-{uuid.uuid4().hex[:8]}.jsonl"
        try:
            fh = open(late, "x", encoding="utf-8", errors="replace")  # noqa: SIM115
        except FileExistsError:
            continue
        except OSError:
            return False
        try:
            with fh:
                fh.write(line)
            return True
        except OSError:
            with contextlib.suppress(OSError):
                late.unlink()
            return False


@contextlib.contextmanager
def _locked(folder: Path, wait: float) -> Iterator[bool]:
    """Yields True while the journal lock is held; False when it was not had in
    `wait` seconds or the lock file cannot be opened."""
    try:
        fd = os.open(folder / "log.lock", os.O_RDWR | os.O_CREAT, 0o666)
    except OSError:
        yield False
        return
    held = False
    try:
        deadline = time.monotonic() + wait
        while not (held := try_lock(fd)) and time.monotonic() < deadline:
            time.sleep(_POLL_SECONDS)
        yield held
    finally:
        # a failed release must not undo what was done under the lock
        if held:
            with contextlib.suppress(OSError):
                unlock(fd)
        with contextlib.suppress(OSError):
            os.close(fd)


def head_of(text: str) -> str:
    """First characters of the text, secrets masked, newlines flattened."""
    return " ".join(redact(text or "").text.split())[:HEAD_CHARS]


def append(cfg, kind: str, *, text: str = "", session: str | None = None,
           size: str | None = None, followup: float | None = None,
           confidence: float | None = None, decided: str | None = None,
           route: str | None = None, cost: float = 0.0, ms: int = 0,
           model: str | None = None, error: str | None = None,
           request_id: str | None = None) -> bool:
    """True when the line landed. `error` is `"<kind>:<status>"`; cost is 0 then."""
    try:
        record = {
            "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "session": session or os.environ.get("CLAUDE_CODE_SESSION_ID") or None,
            "kind": kind,
            "head": head_of(text),
            "chars": len(text or ""),
            "size": size,
            "followup": followup,
            "confidence": confidence,
            "decided": decided,
            "route": route,
            "cost": 0.0 if error else cost,
            "ms": ms,
            "model": model,
            "error": error,
            "request_id": request_id,
            "test": os.environ.get("MB_JEV_TEST") == "1",
        }
        line = json.dumps(record, ensure_ascii=False) + "\n"
        if not cfg.vault.is_dir():
            return False
        target = path(cfg)
        target.parent.mkdir(parents=True, exist_ok=True)
        with _locked(target.parent, WRITE_WAIT_SECONDS) as held:
            landed = _write_log(target, line) if held else None
        return _write_late(target.parent, line) if landed is None else landed
    except Exception:  # noqa: BLE001 - the journal never costs the call it describes
        return False


def _moment(row: dict) -> float | None:
    try:
        return datetime.fromisoformat(row["ts"]).timestamp()
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


def _merge(rows: list[dict], late: list[dict]) -> list[dict]:
    """`late` placed among `rows` by moment; `rows` keep their own order, a late
    line without a readable ts goes last."""
    timed = sorted(((at, i) for i, row in enumerate(late) if (at := _moment(row)) is not None))
    out, done = [], 0
    for row in rows:
        at = _moment(row) if done < len(timed) else None
        while at is not None and done < len(timed) and timed[done][0] < at:
            out.append(late[timed[done][1]])
            done += 1
        out.append(row)
    out += [late[i] for _, i in timed[done:]]
    return out + [row for row in late if _moment(row) is None]


def snapshot(cfg) -> Snapshot:
    """Everything a reader needs, taken at one moment. Creates nothing where
    there is no journal."""
    folder = jev_dir(cfg)
    unread: list[str] = []
    totals_unread: list[str] = []
    # only bytes under the lock, parsing after it: writers wait 0.3 s
    with _locked(folder, READ_WAIT_SECONDS):
        try:
            files = sorted(folder.iterdir())
        except FileNotFoundError:
            files = []
        except OSError:
            files = []
            unread.append(f"the journal folder {folder}")
        totals = _grab(folder / "totals.json", totals_unread)
        folds = []
        for n, file in _folds(files):
            failed: list[str] = []
            folds.append((n, _grab(file, failed), failed))
        old = _grab(folder / "log.1.jsonl", unread)
        new = _grab(folder / "log.jsonl", unread)
        sides = [_grab(f, unread) for f in files
                 if f.name.startswith("log.late-") and f.name.endswith(".jsonl")]
    try:
        if totals_unread:
            raise ValueError("unreadable totals.json")
        carried, through = _totals(totals)
        stopped = False
    except ValueError:
        carried, through, stopped = 0.0, 0, True
        unread.insert(0, "totals.json")
    for n, raw, failed in folds:
        if n > through:
            carried += sum(map(_price, _rows_of(raw)))
            unread += failed
    late = [row for raw in sides for row in _rows_of(raw)]
    return Snapshot(_merge(_rows_of(old) + _rows_of(new), late), carried, unread, stopped)


def carried_cost(cfg) -> float:
    """Cost of every generation that has already been rotated away."""
    return snapshot(cfg).carried


def read(cfg) -> list[dict]:
    """Every parseable line of both generations and the side files, oldest first."""
    return snapshot(cfg).rows


def summarize(snap: Snapshot, session: str | None = None) -> dict:
    """The figures of one snapshot, for all of it or for one session."""
    rows = snap.rows
    if session is not None:
        rows = [r for r in rows if r.get("session") == session]
    by_size = dict.fromkeys(SIZES, 0)
    cost_by_kind: dict[str, float] = {}
    for row in rows:
        size = row.get("size")
        if isinstance(size, str) and size in by_size:     # a list cannot even be looked up
            by_size[size] += 1
        kind = str(row.get("kind"))
        cost_by_kind[kind] = cost_by_kind.get(kind, 0.0) + _price(row)
    return {
        "calls": len(rows),
        "by_size": by_size,
        "decided_self": sum(1 for r in rows if r.get("decided") == "self"),
        "errors": sum(1 for r in rows if r.get("error")),
        "cost_total": sum(cost_by_kind.values()) + (snap.carried if session is None else 0.0),
        "cost_by_kind": cost_by_kind,
        "last_call": next((r["ts"] for r in reversed(rows) if _moment(r) is not None), None),
    }


def stats(cfg, session: str | None = None) -> dict:
    return summarize(snapshot(cfg), session)

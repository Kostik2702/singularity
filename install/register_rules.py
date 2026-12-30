"""Deploy the engine's code style files into ~/.claude/rules.

Claude Code loads a file from there by itself when it touches a file matching the
`paths` of its frontmatter, so `singularity/rules/code-style/<language>.md`
lands as `singularity-code-style-<language>.md`: a symlink back to the source
where the OS allows, else a copy (register_agents._install_file, same as the
agents).

`~/.claude/rules` is the user's folder, several of our files stand in it beside
theirs, so the one-marker-per-directory of vault_token does not fit. A record file
keeps, per file name, what was put there: the link target or the hash of the
copy. What still matches the record is ours to replace or remove; anything else is
the user's and is moved aside at install and kept at uninstall.

A source without `paths` would be loaded into every session whole, so it is not
deployed (and an earlier deployment of it is taken back).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling install/ imports

import register_agents  # noqa: E402  (link-else-copy and timestamped backup)
from singularity.machine import hooks_state  # noqa: E402  (stdlib-only at import)

PREFIX = "singularity-code-style-"
# Not `.md`: Claude Code must not read it as a rule.
RECORD = ".singularity-code-style.json"


def _destination() -> Path:
    return Path.home() / ".claude" / "rules"


def _digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _read_record(dest: Path) -> dict:
    try:
        data = json.loads((dest / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_record(dest: Path, record: dict) -> None:
    if record:
        (dest / RECORD).write_text(json.dumps(record, indent=1), encoding="utf-8")
    else:
        (dest / RECORD).unlink(missing_ok=True)


def _plain(target: str | None) -> str | None:
    """A link target without the prefix Windows' os.readlink leaves on it. Not
    realpath: that follows the whole chain, and a user's link leading to one of
    ours would pass for ours."""
    if target is None:
        return None
    if target.startswith("\\\\?\\UNC\\"):
        return "\\\\" + target[8:]
    return target.removeprefix("\\\\?\\")


def _describe(path: Path) -> dict:
    """What stands at `path` now, in the record's vocabulary."""
    if path.is_symlink():
        return {"link": os.readlink(path)}
    return {"sha256": _digest(path)}


def _is_ours(path: Path, entry: dict) -> bool:
    """A link into this engine's folder (dangling included) or exactly what the
    record says we put there."""
    if path.is_symlink():
        target = _plain(os.readlink(path))
        folder = (path.parent / target).parent.resolve()
        return (folder == hooks_state.CODE_STYLE_DIR.resolve()
                or target == _plain(entry.get("link")))
    return "sha256" in entry and _digest(path) == entry["sha256"]


def _preserve(path: Path, reason: str) -> None:
    backup = register_agents._backup_file(path, reason)
    print(f"[rules] {path.name}: your version preserved as {backup.name}", file=sys.stderr)


def _retire(path: Path, entry: dict) -> None:
    """A file under our prefix that no current source stands behind."""
    if _is_ours(path, entry):
        path.unlink()
        print(f"[rules] {path.name}: removed, the engine no longer ships it")
    elif "sha256" in entry and not path.is_symlink():
        _preserve(path, "edited copy of a code style file the engine no longer ships")


def _place(src: Path, dst: Path, entry: dict) -> str:
    """Make `dst` deliver `src`. Returns register_agents._install_file's words,
    plus 'backed-up' when something of the user's stood there."""
    preserved = False
    if (dst.is_symlink() or dst.exists()) and not register_agents._points_to(dst, src):
        if _is_ours(dst, entry):
            dst.unlink()
        elif dst.is_symlink() or not register_agents._files_equal(src, dst):
            _preserve(dst, "not the file the installer put here")
            preserved = True
    status = register_agents._install_file(src, dst)
    return "backed-up" if preserved else status


def uninstall() -> dict:
    """Remove our files only; the folder and everything else in it stay."""
    dest = _destination()
    record = _read_record(dest)
    result = {"removed": 0, "kept": 0}
    for path in sorted(dest.glob(f"{PREFIX}*.md")):
        if _is_ours(path, record.get(path.name, {})):
            path.unlink()
            result["removed"] += 1
        else:
            result["kept"] += 1
    (dest / RECORD).unlink(missing_ok=True)
    return result


def main() -> int:
    dest = _destination()
    sources = hooks_state.code_style_sources()
    wanted = {PREFIX + s.path.name: s.path for s in sources if not s.problem}
    rejected = [s for s in sources if s.problem]

    record = _read_record(dest)
    if wanted:
        dest.mkdir(parents=True, exist_ok=True)
    for path in sorted(dest.glob(f"{PREFIX}*.md")):
        if path.name not in wanted:
            _retire(path, record.get(path.name, {}))

    statuses = [_place(src, dest / name, record.get(name, {})) for name, src in wanted.items()]
    _write_record(dest, {name: _describe(dest / name) for name in wanted})

    for source in rejected:
        print(f"[rules] NOT installed: {source.path.name} — {source.problem}", file=sys.stderr)
    if not sources:
        print(f"[rules] no rule files in {hooks_state.CODE_STYLE_DIR}", file=sys.stderr)
    print(f"[rules] {len(wanted)} code style file(s) in {dest}: "
          f"{statuses.count('linked')} linked, {statuses.count('ok')} already ok, "
          f"{statuses.count('copied')} copied, {statuses.count('backed-up')} backed up, "
          f"{len(rejected)} rejected")
    return 1 if rejected or not sources else 0


if __name__ == "__main__":
    sys.exit(main())

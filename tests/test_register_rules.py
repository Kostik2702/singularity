"""install/register_rules: the code style files in ~/.claude/rules (SING-126).

Every test runs against a fake home and, unless it is about the shipped files, a
fake source folder: the installer must never see the developer's ~/.claude/rules.
"""
import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ENGINE / "install" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


register_rules = _load("register_rules")
hooks_state = register_rules.hooks_state

NAME = "singularity-code-style-typescript.md"
OLD = "singularity-code-style-old.md"
RULES = '---\npaths:\n  - "**/*.ts"\n---\n# rules\n'


@pytest.fixture
def home(tmp_path, monkeypatch):
    fake = tmp_path / "home"
    fake.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake))
    return fake


@pytest.fixture
def source(tmp_path, monkeypatch):
    folder = tmp_path / "engine" / "code-style"
    folder.mkdir(parents=True)
    (folder / "typescript.md").write_text(RULES, encoding="utf-8")
    monkeypatch.setattr(hooks_state, "CODE_STYLE_DIR", folder)
    return folder


@pytest.fixture
def no_links(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise OSError("no privilege")

    monkeypatch.setattr(register_rules.register_agents.os, "symlink", refuse)


def _rules(home):
    return home / ".claude" / "rules"


def _backups(home):
    return [p for p in _rules(home).glob("*.backup-*") if not p.name.endswith(".manifest.txt")]


def test_install_links_and_a_second_run_changes_nothing(home, source):
    assert register_rules.main() == 0
    assert register_rules.main() == 0

    installed = _rules(home) / NAME
    assert installed.is_symlink() and installed.resolve() == (source / "typescript.md").resolve()
    assert [p.name for p in _rules(home).glob("*.md")] == [NAME]
    assert _backups(home) == []


@pytest.mark.parametrize("kind", ["user file", "foreign link"])
def test_install_preserves_what_is_not_ours(home, source, tmp_path, kind):
    _rules(home).mkdir(parents=True)
    installed = _rules(home) / NAME
    if kind == "user file":
        installed.write_bytes(b"mine\r\n")
    else:
        (tmp_path / "theirs.md").write_bytes(b"mine\r\n")
        installed.symlink_to(tmp_path / "theirs.md")

    assert register_rules.main() == 0

    assert installed.read_text(encoding="utf-8") == RULES
    [backup] = _backups(home)
    assert backup.read_bytes() == b"mine\r\n" and not backup.name.endswith(".md")


def test_a_copy_follows_the_source_without_a_backup(home, source, no_links):
    assert register_rules.main() == 0
    (source / "typescript.md").write_text(RULES + "more\n", encoding="utf-8")

    assert register_rules.main() == 0

    installed = _rules(home) / NAME
    assert not installed.is_symlink()
    assert installed.read_text(encoding="utf-8") == RULES + "more\n"
    assert _backups(home) == []


def test_an_edited_copy_is_preserved_before_the_update(home, source, no_links):
    register_rules.main()
    (_rules(home) / NAME).write_text("edited\n", encoding="utf-8")

    register_rules.main()

    [backup] = _backups(home)
    assert backup.read_text(encoding="utf-8") == "edited\n"
    assert (_rules(home) / NAME).read_text(encoding="utf-8") == RULES


def test_a_link_to_the_previous_engine_folder_is_replaced_silently(home, source, tmp_path,
                                                                   monkeypatch):
    register_rules.main()
    moved = tmp_path / "moved"
    source.rename(moved)
    monkeypatch.setattr(hooks_state, "CODE_STYLE_DIR", moved)

    assert register_rules.main() == 0

    assert (_rules(home) / NAME).resolve() == (moved / "typescript.md").resolve()
    assert _backups(home) == []


def _plant(home, source, kind, name):
    """Put `kind` at `name` in the rules folder, the installer's own work included."""
    path = _rules(home) / name
    _rules(home).mkdir(parents=True, exist_ok=True)
    outside = home / "outside.md"
    outside.write_text("theirs\n", encoding="utf-8")
    if kind in ("copy", "edited copy"):
        path.write_text(RULES, encoding="utf-8")
        record = register_rules._read_record(_rules(home))
        record[name] = register_rules._describe(path)
        register_rules._write_record(_rules(home), record)
        if kind == "edited copy":
            path.write_text("edited\n", encoding="utf-8")
    elif kind == "user file":
        path.write_text("theirs\n", encoding="utf-8")
    elif kind == "dangling link into the engine":
        path.symlink_to(source / "gone.md")
    elif kind == "link to a source":
        path.symlink_to(source / "typescript.md")
    else:
        path.symlink_to(outside)
    return path


@pytest.mark.parametrize("kind, removed", [
    ("link to a source", True),
    ("dangling link into the engine", True),
    ("copy", True),
    ("edited copy", False),
    ("user file", False),
    ("foreign link", False),
])
def test_uninstall_takes_only_what_is_ours(home, source, kind, removed):
    path = _plant(home, source, kind, NAME)
    (_rules(home) / "my-rules.md").write_text("x\n", encoding="utf-8")

    result = register_rules.uninstall()

    assert os.path.lexists(path) is not removed
    assert result == {"removed": int(removed), "kept": int(not removed)}
    assert (_rules(home) / "my-rules.md").exists()
    assert not (_rules(home) / register_rules.RECORD).exists()
    assert (source / "typescript.md").exists()


def _prefixed_readlink(monkeypatch):
    """Answer like Windows does. Only the installer's `os` is replaced: resolve()
    calls os.readlink itself on POSIX and must keep getting real answers.
    A real Windows readlink already carries the prefix, so it is put on only once."""
    real = os.readlink
    monkeypatch.setattr(register_rules, "os",
                        SimpleNamespace(
                            readlink=lambda path: "\\\\?\\" + real(path).removeprefix("\\\\?\\")))


@pytest.mark.parametrize("kind, removed", [
    ("link to a source", True),
    ("dangling link into the engine", True),
    ("foreign link", False),
])
def test_a_prefixed_link_target_is_judged_like_a_plain_one(home, source, monkeypatch,
                                                           kind, removed):
    path = _plant(home, source, kind, NAME)
    _prefixed_readlink(monkeypatch)

    assert register_rules.uninstall() == {"removed": int(removed), "kept": int(not removed)}
    assert os.path.lexists(path) is not removed


@pytest.mark.parametrize("recorded", ["", "\\\\?\\"])
def test_a_recorded_link_is_recognised_with_and_without_the_prefix(home, source, monkeypatch,
                                                                   recorded):
    path = _plant(home, source, "foreign link", NAME)
    target = os.readlink(path).removeprefix("\\\\?\\")  # Windows puts it on by itself
    register_rules._write_record(_rules(home), {NAME: {"link": recorded + target}})
    _prefixed_readlink(monkeypatch)

    assert register_rules.uninstall() == {"removed": 1, "kept": 0}


@pytest.mark.parametrize("raw, plain", [
    ("\\\\?\\C:\\engine\\a.md", "C:\\engine\\a.md"),
    ("\\\\?\\UNC\\server\\share\\a.md", "\\\\server\\share\\a.md"),
    ("../engine/a.md", "../engine/a.md"),
])
def test_the_windows_prefix_is_taken_off_a_link_target(raw, plain):
    assert register_rules._plain(raw) == plain


def test_uninstall_keeps_the_folder_and_is_quiet_without_one(home, source):
    assert register_rules.uninstall() == {"removed": 0, "kept": 0}
    register_rules.main()
    register_rules.uninstall()
    assert _rules(home).is_dir() and list(_rules(home).iterdir()) == []


@pytest.mark.parametrize("kind, stays, backed_up", [
    ("dangling link into the engine", False, 0),
    ("copy", False, 0),
    ("edited copy", False, 1),
    ("user file", True, 0),
    ("foreign link", True, 0),
])
def test_install_retires_only_its_own_obsolete_files(home, source, kind, stays, backed_up):
    path = _plant(home, source, kind, OLD)

    assert register_rules.main() == 0

    assert os.path.lexists(path) is stays
    assert len(_backups(home)) == backed_up
    assert (_rules(home) / NAME).exists()


@pytest.mark.parametrize("name, text", [
    ("README.md", "# no header\n"),
    ("python.md", "---\ndescription: x\n---\n"),
    ("python.md", "---\npaths: []\n---\n"),
    ("python.md", "---\npaths:\n  - **/*.py\n---\n"),
    ("python.md", "---\nwhen: 2026-13-45\npaths:\n  - x\n---\n"),
])
def test_a_source_without_usable_paths_is_named_and_not_installed(home, source, capsys,
                                                                  name, text):
    (source / name).write_text(text, encoding="utf-8")

    assert register_rules.main() == 1

    assert name in capsys.readouterr().err
    assert [p.name for p in _rules(home).glob("*.md")] == [NAME]
    assert name not in hooks_state.code_style_pointer()


def test_a_header_broken_after_install_takes_the_link_back(home, source, capsys):
    register_rules.main()
    (source / "typescript.md").write_text("# header gone\n", encoding="utf-8")

    assert register_rules.main() == 1

    assert not os.path.lexists(_rules(home) / NAME)
    assert "typescript.md" in capsys.readouterr().err


def test_an_empty_folder_is_an_error_and_installs_nothing(home, source, capsys):
    (source / "typescript.md").unlink()

    assert register_rules.main() == 1

    assert not _rules(home).exists()
    assert "no rule files" in capsys.readouterr().err
    assert hooks_state.code_style_pointer() == ""


def test_a_new_language_needs_only_its_file(home, source):
    (source / "python.md").write_text('---\npaths:\n  - "**/*.{py,pyi}"\n---\n', encoding="utf-8")

    assert register_rules.main() == 0

    assert (_rules(home) / "singularity-code-style-python.md").exists()
    assert (_rules(home) / NAME).exists()
    assert "python.md (.py .pyi); typescript.md (.ts)" in hooks_state.code_style_pointer()


# --- the shipped files and the line that names them ----------------------------

def test_every_shipped_file_is_deliverable():
    sources = hooks_state.code_style_sources()
    assert sources, "the engine ships no code style file"
    assert [(s.path.name, s.problem) for s in sources if s.problem] == []


def test_the_typescript_file_covers_eight_extensions_and_fits_a_conversation():
    path = hooks_state.CODE_STYLE_DIR / "typescript.md"
    [shipped] = [s for s in hooks_state.code_style_sources() if s.path == path]
    assert sorted(shipped.patterns) == sorted(
        f"**/*.{ext}" for ext in ("ts", "tsx", "mts", "cts", "js", "jsx", "mjs", "cjs"))
    assert len(path.read_text(encoding="utf-8").splitlines()) <= 280


def test_the_line_names_a_real_path_and_stays_short():
    line = hooks_state.code_style_pointer()
    folder = hooks_state.CODE_STYLE_DIR.as_posix()

    assert "\n" not in line and f"`{folder}/`" in line
    assert "typescript.md (.ts .tsx .mts .cts .js .jsx .mjs .cjs)" in line
    assert len(line.replace(folder, "")) <= 300
    assert "Fix a break in new or changed code before the work ends." in line


@pytest.mark.parametrize("registrar", ["register_codex", "register_gemini", "register_grok"])
def test_each_client_profile_carries_the_line_once(registrar, tmp_path):
    mod = _load(registrar)
    block = mod._profile_body(tmp_path)

    assert block.count(hooks_state.code_style_pointer()) == 1
    assert block.index(mod.BEGIN) < block.index("Code style:") < block.index(mod.END)


@pytest.mark.parametrize("name", ["coder", "tester", "web-implementer", "reviewer"])
def test_a_code_agent_is_sent_to_an_existing_folder(name):
    vault_token = _load("vault_token")
    source_text = (ENGINE / "singularity" / "agents" / f"{name}.md").read_text(encoding="utf-8")

    rendered = vault_token.render_text(source_text, Path("/vault"), Path("/agents"))

    folder = hooks_state.CODE_STYLE_DIR.as_posix()
    assert f"`{folder}/`" in rendered and "{{CODE_STYLE}}" not in rendered
    assert Path(folder).is_dir()
    assert "written project rules, then the code style file, then the neighbouring code" in rendered


def test_a_file_naming_only_the_code_style_token_is_rendered_not_linked(tmp_path):
    source_file = tmp_path / "agent.md"
    source_file.write_text("read `{{CODE_STYLE}}/`\n", encoding="utf-8")

    assert _load("vault_token").file_has_token(source_file)

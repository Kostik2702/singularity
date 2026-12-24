"""SING-83: a mask in `owns` seen through the three callers of the overlap rule
(`move`, `check`, `edit`). The rule itself is covered in test_board.py; S-n are
the scenarios of the ticket."""
import json

import pytest

from singularity import cli
from singularity.config import Config
from singularity.knowledge import tickets as tk


@pytest.fixture
def cfg(tmp_path):
    return Config(vault=tmp_path / "vault", data={"projects": {
        "p": {"path": str(tmp_path / "p"), "ticket_prefix": "PP"},
        "q": {"path": str(tmp_path / "q"), "ticket_prefix": "QQ"}}})


@pytest.fixture(autouse=True)
def wired(monkeypatch, cfg):
    monkeypatch.setattr(cli, "load_config", lambda vault_arg=None: cfg)


def mk(cfg, title, status, *owns, project="p"):
    path = tk.create_ticket(cfg.vault, cfg.data["projects"], project, title, criteria="- [ ] it works",
                            level="check", level_reason="tests only here", owns=list(owns))
    tk.update_ticket(path, fields={"status": status})
    return path.name.split(" - ")[0]


def run(capsys, *argv):
    capsys.readouterr()
    rc = cli.main(["board", *argv, "--json"])
    return rc, json.loads(capsys.readouterr().out)


def fields(cfg, tid):
    return tk.parse_ticket(tk.find_ticket(cfg.vault, tid))["frontmatter"]


def raw(cfg, tid):
    return tk.find_ticket(cfg.vault, tid).read_bytes()


def overlaps(capsys):
    """Exit code of `board check` and its owns_overlap findings as text."""
    rc, out = run(capsys, "check")
    return rc, [json.dumps(v) for v in out["violations"] if v["code"] == "owns_overlap"]


def refusal(out):
    """The message of the only refusal, which must be owns_overlap."""
    assert [v["code"] for v in out.get("refused", [])] == ["owns_overlap"], out
    return out["refused"][0]["message"]


def test_s1_move_refuses_a_path_under_a_running_mask(cfg, capsys):
    a = mk(cfg, "a", "in-progress", "src/a/**")
    b = mk(cfg, "b", "ready", "src/a/b/c.ts")
    before = raw(cfg, b)
    rc, out = run(capsys, "move", b, "in-progress")
    assert a in refusal(out) and rc == 1
    assert raw(cfg, b) == before


def test_s3_move_accepts_a_file_beside_a_test_mask(cfg, capsys):
    mk(cfg, "a", "in-progress", "src/app/*.test.ts")
    b = mk(cfg, "b", "ready", "src/app/main.ts")
    rc, _ = run(capsys, "move", b, "in-progress")
    assert rc == 0 and fields(cfg, b)["status"] == "in-progress"
    assert overlaps(capsys) == (0, [])


def test_s8_check_names_the_running_pair_and_not_the_third_ticket(cfg, capsys):
    a = mk(cfg, "a", "in-progress", "src/a/**")
    b = mk(cfg, "b", "in-progress", "src/a/x.ts")
    c = mk(cfg, "c", "in-progress", "src/c/**")
    rc, found = overlaps(capsys)
    assert len(found) == 1 and rc == 1, found
    assert all(part in found[0] for part in (a, b, "src/a/**", "src/a/x.ts"))
    assert c not in found[0]


def test_s9_edit_refuses_a_mask_over_a_running_ticket_and_writes_nothing(cfg, capsys):
    mk(cfg, "a", "in-progress", "src/a/x.ts")
    b = mk(cfg, "b", "in-progress", "lib")
    before = raw(cfg, b)
    rc, out = run(capsys, "edit", b, "--owns", "src/**")
    assert "src/**" in refusal(out) and rc == 1
    assert raw(cfg, b) == before


def test_s10_narrowing_the_mask_in_one_edit_clears_the_overlap(cfg, capsys):
    mk(cfg, "a", "in-progress", "src/a/x.ts")
    b = mk(cfg, "b", "in-progress", "src/**")
    assert len(overlaps(capsys)[1]) == 1         # there is an overlap to clear
    rc, _ = run(capsys, "edit", b, "--remove-owns", "src/**", "--owns", "src/b/**")
    assert rc == 0 and fields(cfg, b)["owns"] == ["src/b/**"]
    assert overlaps(capsys) == (0, [])


def test_s11_one_start_of_two_overlapping_masks_starts_only_the_first(cfg, capsys):
    a = mk(cfg, "a", "ready", "src/a/**")
    b = mk(cfg, "b", "ready", "src/**/x.ts")
    capsys.readouterr()
    rc = cli.main(["board", "start", a, b])
    text = "".join(capsys.readouterr())
    assert [fields(cfg, t)["status"] for t in (a, b)] == ["in-progress", "ready"]
    assert rc == 1 and "owns_overlap" in text


def test_s12_the_message_shows_the_entries_as_written(cfg, capsys):
    a = mk(cfg, "a", "in-progress", "docs/a.md", "./src/{a,b}/**")
    b = mk(cfg, "b", "ready", "lib/z.ts", r"src\b\*.ts")
    _, out = run(capsys, "move", b, "in-progress")
    message = refusal(out)
    assert all(part in message for part in (a, "./src/{a,b}/**", r"src\b\*.ts")), message


@pytest.mark.parametrize("status, project", [("review", "p"), ("in-progress", "q")])
def test_s13_a_mask_in_review_or_in_another_project_does_not_block(cfg, capsys, status, project):
    mk(cfg, "a", status, "src/**", project=project)
    b = mk(cfg, "b", "ready", "src/a/x.ts")
    rc, _ = run(capsys, "move", b, "in-progress")
    assert rc == 0 and fields(cfg, b)["status"] == "in-progress"
    assert overlaps(capsys)[1] == []

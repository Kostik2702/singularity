"""`mb jev ...`: status from a journal, the key path, on/off, ask, pick, log."""
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from jev_server import KEY, FakeJev, answers_for, reply

from singularity import cli, config
from singularity.config import Config
from singularity.jev import client, log, router
from singularity.platform import fslock, secrets


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_FILE", tmp_path / "singularity.json")
    (tmp_path / "vault" / ".mb").mkdir(parents=True)
    c = Config(vault=tmp_path / "vault", data={})
    monkeypatch.setattr(cli, "load_config", lambda vault_arg=None: c)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv(client.KEY_ENV, raising=False)
    return c


@pytest.fixture
def stored(monkeypatch):
    """The OS keyring replaced by a dict - no test touches the real one."""
    store = {}
    monkeypatch.setattr(secrets, "set_secret",
                        lambda name, value, **kw: store.__setitem__(name, value) or "keyring")
    monkeypatch.setattr(secrets, "get_secret", lambda name: store.get(name))
    monkeypatch.setattr(secrets, "delete_secret", lambda name: store.pop(name, None) is not None)
    monkeypatch.setattr(secrets, "backend", lambda: "keyring")
    return store


def stdin(monkeypatch, text):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


def fixture_journal(cfg):
    log.append(cfg, "router", text="a", session="s1", size="tiny", confidence=0.9, decided="jev", cost=0.001)
    log.append(cfg, "router", text="b", session="s1", size="large", confidence=0.4, decided="self", cost=0.002)
    log.append(cfg, "router", text="c", session="s2", size="tiny", confidence=0.9, decided="jev", cost=0.004)
    log.append(cfg, "search", text="q", session="s2", error="http:401", cost=0.5)


def test_status_json_has_the_fields_the_tab_parses(cfg, stored, capsys, monkeypatch):
    fixture_journal(cfg)
    cfg.data.update({"jev_enabled": True, "jev_budget_usd": 1.0})
    stored[client.SECRET_NAME] = KEY
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s2")
    assert cli.main(["jev", "status", "--json"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert set(data) == {"enabled", "key_found", "key_backend", "model", "journal", "budget_usd",
                         "total_cost", "session_cost", "session", "balance_usd", "by_size",
                         "decided_self", "errors", "calls", "cost_by_kind",
                         "cost_incomplete"}
    assert data["enabled"] is True and data["key_found"] is True and data["key_backend"] == "keyring"
    assert data["model"] == "jev-1.13.0" and data["journal"] == str(log.path(cfg))
    assert data["by_size"] == {"tiny": 2, "small": 0, "medium": 0, "large": 1}
    assert data["decided_self"] == 1 and data["errors"] == 1 and data["calls"] == 4
    assert data["total_cost"] == pytest.approx(0.001 + 0.002 + 0.004)  # the failed call cost 0
    assert data["session"] == "s2" and data["session_cost"] == pytest.approx(0.004)
    assert data["balance_usd"] == pytest.approx(1.0 - 0.007)
    assert data["cost_by_kind"]["router"] == pytest.approx(0.007)
    assert KEY not in out


def test_status_without_budget_or_session(cfg, stored, capsys):
    assert cli.main(["jev", "status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["enabled"] is False and data["key_found"] is False and data["key_backend"] is None
    assert data["balance_usd"] is None and data["session_cost"] is None and data["calls"] == 0
    cli.main(["jev", "status"])
    text = capsys.readouterr().out
    assert "disabled" in text and "unknown (set jev_budget_usd)" in text
    assert not log.jev_dir(cfg).exists()              # reading creates nothing


def test_key_set_reads_stdin_stores_under_the_fixed_name_and_never_echoes(cfg, stored, capsys, monkeypatch):
    stdin(monkeypatch, f"  {KEY}\n")
    assert cli.main(["jev", "key", "set"]) == 0
    captured = capsys.readouterr()
    assert stored == {"jev_api_key": KEY}
    assert captured.out.strip() == "stored in keyring"
    assert KEY not in captured.out + captured.err


@pytest.mark.parametrize("value", ["", "   \n", "two words", "key\nsecond-line"])
def test_key_set_refuses_empty_and_inner_whitespace(cfg, stored, capsys, monkeypatch, value):
    stdin(monkeypatch, value)
    assert cli.main(["jev", "key", "set"]) == 2
    assert stored == {}
    assert value.strip() == "" or value.split()[0] not in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    ["jev", "key", "set", KEY],
    ["jev", "key", "set", "jev_api_key", KEY],
    ["jev", "key", KEY],
    ["jev", KEY],
])
def test_a_pasted_key_is_refused_and_never_echoed(cfg, stored, capsys, argv):
    try:
        rc = cli.main(argv)
    except SystemExit as exc:
        rc = exc.code
    captured = capsys.readouterr()
    assert rc == 2 and stored == {}
    assert KEY not in captured.out + captured.err


def test_key_set_refuses_a_terminal(cfg, stored, monkeypatch):
    class Tty(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setattr("sys.stdin", Tty(KEY))
    assert cli.main(["jev", "key", "set"]) == 2 and stored == {}


def test_key_status_and_delete(cfg, stored, capsys):
    assert cli.main(["jev", "key", "status"]) == 1
    assert "not found" in capsys.readouterr().out
    stored["jev_api_key"] = KEY
    assert cli.main(["jev", "key", "status"]) == 0
    out = capsys.readouterr().out
    assert "found" in out and KEY not in out
    assert cli.main(["jev", "key", "delete"]) == 0 and stored == {}


def test_on_and_off_toggle_the_flag_and_off_leaves_no_line(cfg, stored, capsys):
    assert cli.main(["jev", "on"]) == 0
    assert json.loads((config.CONFIG_FILE).read_text())["jev_enabled"] is True
    assert cli.main(["jev", "off"]) == 0
    assert "jev_enabled" not in json.loads((config.CONFIG_FILE).read_text())


def test_default_config_writes_no_jev_enabled_line(cfg):
    cfg.data["something"] = 1
    cfg.save()
    assert "jev_enabled" not in config.CONFIG_FILE.read_text()
    assert config.validate_config({"jev_enabled": "yes"})["errors"]
    assert config.validate_config({"jev_budget_usd": -1})["errors"]
    assert not config.validate_config({"jev_budget_usd": None, "jev_search": False})["errors"]


def test_ask_prints_answers_and_journals_a_line(cfg, stored, capsys, monkeypatch):
    cfg.data["jev_enabled"] = True
    srv = FakeJev([reply(200, answers_for({"q": {"type": "noul"}}))])
    try:
        monkeypatch.setenv(client.ENDPOINT_ENV, srv.url)
        monkeypatch.setenv(client.KEY_ENV, KEY)
        secret = "sk-ant-api03-" + "C" * 40
        stdin(monkeypatch, json.dumps({"state": f"hello {secret}",
                                       "questions": {"q": {"type": "noul", "instructions": "?"}}}))
        assert cli.main(["jev", "ask"]) == 0
        out = json.loads(capsys.readouterr().out)
        assert set(out) == {"answers", "ms", "cost", "model", "usage"} and out["answers"]["q"]
        assert secret not in srv.sent_text()
        [row] = log.read(cfg)
        assert row["kind"] == "ask" and row["error"] is None
    finally:
        srv.close()


def test_ask_error_is_json_on_stdout_with_exit_1(cfg, stored, capsys, monkeypatch):
    cfg.data["jev_enabled"] = True
    srv = FakeJev([reply(422, {"detail": [{"msg": "Field required"}]})])
    try:
        monkeypatch.setenv(client.ENDPOINT_ENV, srv.url)
        monkeypatch.setenv(client.KEY_ENV, KEY)
        stdin(monkeypatch, json.dumps({"state": "s", "questions": {"q": {"type": "score"}}}))
        assert cli.main(["jev", "ask"]) == 1
        err = json.loads(capsys.readouterr().out)["error"]
        assert err["kind"] == "http" and err["status"] == 422 and "Field required" in err["body"]
        assert log.read(cfg)[0]["error"] == "http:422"
    finally:
        srv.close()


def test_ask_refuses_when_jev_is_off_and_on_bad_stdin(cfg, stored, capsys, monkeypatch):
    stdin(monkeypatch, "{}")
    assert cli.main(["jev", "ask"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["kind"] == "off"
    cfg.data["jev_enabled"] = True
    stdin(monkeypatch, "not json")
    assert cli.main(["jev", "ask"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["kind"] == "bad_json"


@pytest.mark.parametrize("enabled,key,expect", [(False, True, "jev off"), (True, False, "no key")])
def test_pick_says_why_it_cannot_decide_and_exits_zero(cfg, stored, capsys, monkeypatch, enabled, key, expect):
    if enabled:
        cfg.data["jev_enabled"] = True
    if key:
        stored["jev_api_key"] = KEY
    assert cli.main(["jev", "pick", "review", "the", "diff"]) == 0
    assert capsys.readouterr().out.strip() == f"pick: decide yourself ({expect})"


def test_pick_answers_and_respects_the_threshold(cfg, stored, capsys, monkeypatch):
    cfg.data["jev_enabled"] = True
    answer = lambda c: lambda req: answers_for(  # noqa: E731
        req["questions"], tier={"type": "choice", "choice": "opus·high", "confidence": c,
                                "probabilities": {}})
    srv = FakeJev([reply(200, answer(0.74)), reply(200, answer(0.41))])
    try:
        monkeypatch.setenv(client.ENDPOINT_ENV, srv.url)
        monkeypatch.setenv(client.KEY_ENV, KEY)
        assert cli.main(["jev", "pick", "review this"]) == 0
        assert capsys.readouterr().out.strip() == "pick: opus·high (conf 0.74)"
        assert cli.main(["jev", "pick", "review this"]) == 0
        assert capsys.readouterr().out.strip() == "pick: decide yourself (conf 0.41)"
        options = list(srv.requests[0]["body"]["questions"]["tier"]["criteria"])
        assert options == ["haiku·low", "sonnet·medium", "sonnet·high", "opus·high"]
        assert [r["decided"] for r in log.read(cfg)] == ["jev", "self"]
    finally:
        srv.close()


def test_pick_with_an_unreachable_server_decides_yourself(cfg, stored, capsys, monkeypatch):
    cfg.data["jev_enabled"] = True
    monkeypatch.setenv(client.KEY_ENV, KEY)
    monkeypatch.setenv(client.ENDPOINT_ENV, "http://127.0.0.1:9/x")
    assert cli.main(["jev", "pick", "x"]) == 0
    assert capsys.readouterr().out.startswith("pick: decide yourself (error ")


def test_log_tails_and_filters_by_session(cfg, stored, capsys):
    fixture_journal(cfg)
    assert cli.main(["jev", "log", "--tail", "2"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 2
    assert cli.main(["jev", "log", "--session", "s1"]) == 0
    assert {json.loads(x)["session"] for x in capsys.readouterr().out.splitlines()} == {"s1"}


def test_the_journal_rotates_past_5_mib(cfg):
    target = log.path(cfg)
    target.parent.mkdir(parents=True)
    target.write_text("x" * (log.MAX_BYTES + 1))
    assert log.append(cfg, "router", text="after")
    assert (target.parent / "log.1.jsonl").exists()
    assert len(log.read(cfg)) == 1


def test_the_journal_head_is_short_flat_and_redacted(cfg):
    secret = "sk-ant-api03-" + "D" * 40
    log.append(cfg, "router", text=f"line one\nline two {secret} " + "w" * 200)
    row = log.read(cfg)[0]
    assert len(row["head"]) <= 80 and "\n" not in row["head"] and secret not in json.dumps(row)
    assert row["chars"] > 200


def test_status_text_shows_costs_at_six_decimals(cfg, stored, capsys):
    log.append(cfg, "router", text="a", size="tiny", cost=0.0000231)
    cfg.data["jev_budget_usd"] = 1.0
    cli.main(["jev", "status"])
    out = capsys.readouterr().out
    assert "$0.000023 all time" in out and "$0.999977" in out


def test_pick_never_raises(cfg, stored, capsys, monkeypatch):
    cfg.data["jev_enabled"] = True
    stored["jev_api_key"] = KEY

    def boom(*a, **k):
        raise RuntimeError("anything")

    monkeypatch.setattr(client, "ask", boom)
    assert cli.main(["jev", "pick", "x"]) == 0
    assert capsys.readouterr().out.strip() == "pick: decide yourself (error internal)"
    assert log.read(cfg)[0]["error"] == "internal:null"


def test_stats_read_both_generations(cfg):
    log.append(cfg, "router", text="old", size="tiny", cost=1.0)
    target = log.path(cfg)
    target.replace(target.with_name("log.1.jsonl"))
    log.append(cfg, "router", text="new", size="small", cost=2.0)
    stats = log.stats(cfg)
    assert stats["calls"] == 2 and stats["cost_total"] == pytest.approx(3.0)
    assert [r["head"] for r in log.read(cfg)] == ["old", "new"]


def test_the_all_time_cost_survives_two_rotations(cfg, monkeypatch):
    monkeypatch.setattr(log, "MAX_BYTES", 600)
    for i in range(30):
        log.append(cfg, "router", text=f"call {i}", size="tiny", cost=1.0)
    stats = log.stats(cfg)
    assert stats["cost_total"] == pytest.approx(30.0)
    assert stats["calls"] < 30                       # old lines really are gone
    assert log.carried_cost(cfg) > 0


def test_two_writers_rotating_together_lose_no_cost(cfg, monkeypatch):
    monkeypatch.setattr(log, "MAX_BYTES", 4000)

    def writer():
        for _ in range(150):
            log.append(cfg, "router", text="x", size="tiny", cost=1.0)

    threads = [threading.Thread(target=writer) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert log.stats(cfg)["cost_total"] == pytest.approx(600.0)
    # nothing is left held: the next line goes straight into the journal
    before = late_files(cfg)
    assert log.append(cfg, "router", text="after-race", cost=1.0)
    assert "after-race" in log.path(cfg).read_text(encoding="utf-8")
    assert late_files(cfg) == before


# --- the all-time cost: every recorded line counted exactly once ---------------
# Every generation has its own price, so a wrong sum says which one was lost or
# counted twice.

def row(cost, **extra):
    return json.dumps({**extra, "cost": cost}) + "\n"


def put(cfg, name, text):
    log.jev_dir(cfg).mkdir(parents=True, exist_ok=True)
    (log.jev_dir(cfg) / name).write_bytes(text.encode("utf-8"))


def seed(cfg, monkeypatch):
    """1 carried, 2 in the old generation, 4 in a current one past the limit."""
    monkeypatch.setattr(log, "MAX_BYTES", 10)
    put(cfg, "totals.json", json.dumps({"cost": 1, "through": 2}))
    put(cfg, "log.1.jsonl", row(2))
    put(cfg, "log.jsonl", row(4))


def spend(cfg, cost):
    assert log.append(cfg, "router", text="x", cost=cost)


def total(cfg):
    return log.stats(cfg)["cost_total"]


def late_files(cfg):
    return sorted(log.jev_dir(cfg).glob("log.late-*"))


def fold_files(cfg):
    return sorted(log.jev_dir(cfg).glob("log.fold-*"))


def contents(cfg, *names):
    return {name: (log.jev_dir(cfg) / name).read_bytes() for name in names}


def refuse_move(monkeypatch, name, error=PermissionError):
    real = os.replace

    def replace(src, dst, *a, **k):
        if Path(src).name == name:
            raise error(f"refused to move {name}")
        return real(src, dst, *a, **k)

    monkeypatch.setattr(os, "replace", replace)


def unreadable(monkeypatch, *names):
    """Refuse to read `names`; returns the list of the refusals that happened."""
    hits = []
    for attr in ("read_text", "read_bytes"):
        real = getattr(Path, attr)

        def read(self, *a, _real=real, **k):
            if self.name in names:
                hits.append(self.name)
                raise PermissionError(13, "denied", str(self))
            return _real(self, *a, **k)

        monkeypatch.setattr(Path, attr, read)
    return hits


class Killed(BaseException):
    """The process dies here: nothing in the journal may catch it."""


def test_cause_a_a_line_held_open_across_rotations_is_kept(cfg, monkeypatch):
    seed(cfg, monkeypatch)
    paused = []

    def open_then_let_others_write(file, mode="r", *a, **k):
        fh = open(file, mode, *a, **k)  # noqa: SIM115
        if mode == "a" and Path(file).name == "log.jsonl" and not paused:
            paused.append(True)
            others = threading.Thread(target=lambda: [spend(cfg, c) for c in (16.0, 32.0, 64.0)])
            others.start()
            others.join()
        return fh

    monkeypatch.setattr(log, "open", open_then_let_others_write, raising=False)
    spend(cfg, 8.0)
    assert paused and total(cfg) == 127.0


def test_cause_b_a_refused_rotation_is_not_counted_again_each_time(cfg, monkeypatch):
    seed(cfg, monkeypatch)
    with monkeypatch.context() as m:
        refuse_move(m, "log.jsonl")
        spend(cfg, 8.0)
        spend(cfg, 16.0)
        assert total(cfg) == 31.0
    spend(cfg, 32.0)
    assert total(cfg) == 63.0 and fold_files(cfg) == []


def test_cause_c_an_unreadable_old_generation_is_not_overwritten(cfg, monkeypatch):
    seed(cfg, monkeypatch)
    with monkeypatch.context() as m:
        hits = unreadable(m, "log.1.jsonl", "log.fold-3.jsonl")
        spend(cfg, 8.0)
    assert hits
    assert total(cfg) == 15.0


def test_cause_d_an_unreadable_carry_is_not_written_over(cfg, monkeypatch):
    seed(cfg, monkeypatch)
    with monkeypatch.context() as m:
        hits = unreadable(m, "totals.json")
        spend(cfg, 8.0)
    assert hits
    assert total(cfg) == 15.0


def test_cause_e_death_between_the_carry_and_the_move(cfg, monkeypatch):
    seed(cfg, monkeypatch)
    with monkeypatch.context() as m:
        refuse_move(m, "log.jsonl", Killed)
        with pytest.raises(Killed):
            spend(cfg, 8.0)
    spend(cfg, 8.0)
    assert total(cfg) == 15.0 and fold_files(cfg) == []


def test_cause_f_a_rotation_in_the_middle_of_a_read(cfg, monkeypatch):
    seed(cfg, monkeypatch)
    fired = []
    with monkeypatch.context() as m:
        for attr in ("read_text", "read_bytes"):
            real = getattr(Path, attr)

            def read_then_write(self, *a, _real=real, **k):
                data = _real(self, *a, **k)
                if self.name == "log.1.jsonl" and not fired:
                    fired.append(True)
                    writer = threading.Thread(target=spend, args=(cfg, 8.0))
                    writer.start()
                    writer.join()
                return data

            m.setattr(Path, attr, read_then_write)
        seen = total(cfg)
    assert fired and seen in (7.0, 15.0)
    assert total(cfg) == 15.0


def test_a_refused_first_move_stops_the_rotation(cfg, monkeypatch):
    seed(cfg, monkeypatch)
    before = contents(cfg, "log.1.jsonl", "totals.json")
    with monkeypatch.context() as m:
        refuse_move(m, "log.1.jsonl")
        spend(cfg, 8.0)
        assert contents(cfg, "log.1.jsonl", "totals.json") == before and total(cfg) == 15.0
    spend(cfg, 16.0)
    assert total(cfg) == 31.0 and fold_files(cfg) == []


@pytest.mark.parametrize("obstacle", ["totals write refused", "fold unreadable",
                                      "folder unlistable"])
def test_no_new_rotation_while_a_fold_may_be_uncounted(cfg, monkeypatch, obstacle):
    seed(cfg, monkeypatch)
    put(cfg, "log.fold-3.jsonl", row(16))
    kept = ("log.1.jsonl", "totals.json", "log.fold-3.jsonl")
    before = contents(cfg, *kept)
    with monkeypatch.context() as m:
        if obstacle == "totals write refused":
            def refused(*a, **k):
                raise PermissionError(13, "denied")
            m.setattr(log, "atomic_write_json", refused)
        elif obstacle == "fold unreadable":
            unreadable(m, "log.fold-3.jsonl")
        else:
            def unlistable(self):
                raise PermissionError(13, "denied", str(self))
            m.setattr(Path, "iterdir", unlistable)
        spend(cfg, 8.0)
    assert contents(cfg, *kept) == before
    assert total(cfg) == 31.0 and late_files(cfg) == []


def test_a_lone_writer_never_leaves_log_jsonl(cfg, monkeypatch):
    """A lock that is never taken sends every line to a side file."""
    monkeypatch.setattr(log, "MAX_BYTES", 600)
    for _ in range(30):
        spend(cfg, 1.0)
    totals = json.loads((log.jev_dir(cfg) / "totals.json").read_text(encoding="utf-8"))
    assert totals["through"] >= 1            # two rotations at least
    assert total(cfg) == 30.0 and late_files(cfg) == []


def test_a_held_lock_sends_the_line_to_a_side_file(cfg):
    """A lock that stops nobody would let this line into log.jsonl."""
    spend(cfg, 4.0)
    journal = log.path(cfg).read_bytes()
    fd = os.open(log.jev_dir(cfg) / "log.lock", os.O_RDWR | os.O_CREAT)
    try:
        assert fslock.try_lock(fd)
        spend(cfg, 8.0)
        assert log.path(cfg).read_bytes() == journal and len(late_files(cfg)) == 1
        assert total(cfg) == 12.0            # a reader does not give up either
    finally:
        os.close(fd)


class HalfWrite:
    """A file that takes half a line and then fails, as on a full disk."""

    def __init__(self, fh):
        self.fh = fh

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fh.close()

    def fileno(self):
        return self.fh.fileno()

    def write(self, line):
        self.fh.write(line[:len(line) // 2])
        raise OSError(28, "no space left")


@pytest.mark.parametrize("broken,truncates,landed,sides,cost", [
    (("log.jsonl",), True, True, 1, 12.0),
    (("log.jsonl",), False, False, 0, 4.0),
    (("log.jsonl", "late"), True, False, 0, 4.0),
])
def test_a_failed_write_is_never_counted_twice(cfg, monkeypatch, broken, truncates, landed,
                                               sides, cost):
    spend(cfg, 4.0)
    journal = log.path(cfg).read_bytes()
    with monkeypatch.context() as m:
        def half(file, mode="r", *a, **k):
            fh = open(file, mode, *a, **k)  # noqa: SIM115
            name = Path(file).name
            return HalfWrite(fh) if ("late" if ".late-" in name else name) in broken else fh

        def no_truncate(*a):
            raise PermissionError(13, "denied")

        m.setattr(log, "open", half, raising=False)
        if not truncates:
            m.setattr(os, "truncate", no_truncate)
        assert log.append(cfg, "router", text="x", cost=8.0) is landed
    assert (log.path(cfg).read_bytes() == journal) is truncates
    assert len(late_files(cfg)) == sides and total(cfg) == cost


@pytest.mark.parametrize("price", ["abc", "0.5", [1], {"a": 1}, float("nan"), float("inf"),
                                   True, 10**400])
def test_a_price_that_is_not_a_finite_number_is_zero(cfg, monkeypatch, price):
    monkeypatch.setattr(log, "MAX_BYTES", 10)
    put(cfg, "log.1.jsonl", row(2) + row(price))
    put(cfg, "log.jsonl", row(2) + row(price))
    spend(cfg, 8.0)
    assert (log.jev_dir(cfg) / "totals.json").exists() and total(cfg) == 12.0


def test_append_never_raises_and_replaces_what_utf8_cannot_hold(cfg):
    assert log.append(cfg, "router", text="a \ud83d b", session="s\ud83d", cost=8.0)
    assert log.read(cfg)[0]["head"] == "a ? b" and total(cfg) == 8.0
    assert log.append(cfg, "router", text="x", cost=object()) is False
    assert total(cfg) == 8.0


def test_a_session_id_with_a_surrogate_keeps_the_hint(cfg, monkeypatch):
    cfg.data["jev_enabled"] = True
    monkeypatch.setattr(client, "resolve_key", lambda: KEY)
    answers = {"size": {"score": 2.0, "confidence": 0.9}, "followup": {"noul": 0.1}}
    monkeypatch.setattr(client, "ask", lambda *a, **k: {
        "answers": answers, "cost": 8.0, "ms": 1, "model": "m", "request_id": "r"})
    assert "size=medium" in router.route(cfg, "refactor the indexer", "s\ud83d")
    assert total(cfg) == 8.0


def test_a_prompt_with_a_surrogate_can_still_be_sent():
    assert router.state_of("a \ud83d b") == "a ? b"


@pytest.mark.parametrize("totals", ["", '{"cost": NaN}', '{"cost": 1, "through": -1}',
                                    pytest.param("[" * 200_000, id="nested too deeply")])
def test_status_says_the_cost_is_incomplete_when_the_carry_is_damaged(cfg, stored, capsys, totals):
    put(cfg, "totals.json", totals)
    put(cfg, "log.jsonl", row(4))
    put(cfg, "log.fold-1.jsonl", row(16))
    assert cli.main(["jev", "status", "--json"]) == 0
    out, err = capsys.readouterr()
    data = json.loads(out)
    assert data["cost_incomplete"] is True and data["total_cost"] == 20.0
    assert err.count("\n") == 1 and "totals.json" in err and "rotation is stopped" in err


@pytest.mark.parametrize("obstacle,known", [
    ("log.1.jsonl", 28), ("log.late-1-a.jsonl", 22), ("log.fold-1.jsonl", 14),
    ("the journal folder", 6),
])
def test_status_names_what_it_could_not_read(cfg, stored, capsys, monkeypatch, obstacle, known):
    for price, name in enumerate(["log.1.jsonl", "log.jsonl", "log.late-1-a.jsonl",
                                  "log.fold-1.jsonl"], start=1):
        put(cfg, name, row(2 ** price))
    assert cli.main(["jev", "status"]) == 0
    assert capsys.readouterr().err == ""
    if obstacle == "the journal folder":
        def unlistable(self):
            raise PermissionError(13, "denied", str(self))
        monkeypatch.setattr(Path, "iterdir", unlistable)
    else:
        unreadable(monkeypatch, obstacle)
    assert cli.main(["jev", "status"]) == 0
    out, err = capsys.readouterr()
    assert f"${known:.6f} all time" in out
    assert err.count("\n") == 1 and obstacle in err and "rotation" not in err


def test_side_lines_are_placed_by_the_moment_not_the_text(cfg):
    def at(name, ts):
        return row(0, head=name, ts=f"2026-12-24T{ts}" if ts else None)

    put(cfg, "log.jsonl", at("M1", "10:00:00+01:00") + at("M2", "12:00:00+01:00"))
    put(cfg, "log.late-1-a.jsonl", at("L3", None))
    put(cfg, "log.late-1-b.jsonl", at("L2", "11:15:00+00:00"))
    put(cfg, "log.late-1-c.jsonl", at("L1", "11:30:00+03:00"))
    assert [r["head"] for r in log.read(cfg)] == ["L1", "M1", "M2", "L2", "L3"]
    assert log.stats(cfg)["last_call"] == "2026-12-24T11:15:00+00:00"


@pytest.mark.parametrize("mark", ["\u2028", "\u2029", "\x85"])
def test_a_line_break_inside_a_value_does_not_cut_the_row(cfg, mark):
    for field in ("session", "model", "request_id"):
        assert log.append(cfg, "router", cost=8.0, **{field: f"a{mark}b"})
    assert total(cfg) == 24.0


def test_rows_ending_in_crlf_are_read(cfg):
    put(cfg, "log.jsonl", (row(2) + row(4)).replace("\n", "\r\n"))
    assert total(cfg) == 6.0


def test_a_row_json_cannot_parse_or_count_does_not_bring_status_down(cfg, stored, capsys):
    put(cfg, "log.jsonl", "[" * 200_000 + "\n" + row(4, size=["tiny"]))
    assert cli.main(["jev", "status", "--json"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out)["total_cost"] == 4.0 and err == ""


def test_a_counted_fold_left_on_disk_is_never_counted_again(cfg, monkeypatch):
    seed(cfg, monkeypatch)                       # `through` is 2
    put(cfg, "log.fold-2.jsonl", row(16))
    assert total(cfg) == 7.0                     # a reader skips it
    spend(cfg, 8.0)                              # and so does the next rotation
    assert total(cfg) == 15.0 and fold_files(cfg) == []


@pytest.mark.parametrize("under,through", [(0, 2), (1, 3)], ids=["at the limit", "past it"])
def test_rotation_starts_only_past_the_limit(cfg, monkeypatch, under, through):
    seed(cfg, monkeypatch)
    monkeypatch.setattr(log, "MAX_BYTES", log.path(cfg).stat().st_size - under)
    spend(cfg, 8.0)
    totals = json.loads((log.jev_dir(cfg) / "totals.json").read_text(encoding="utf-8"))
    assert totals["through"] == through and total(cfg) == 15.0


def test_status_takes_both_sums_from_one_moment(cfg, stored, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "me")
    assert log.append(cfg, "router", session="other", cost=2.0)
    assert log.append(cfg, "router", session="me", cost=4.0)
    real = log.snapshot

    def then_another_call_lands(c):
        snap = real(c)
        assert log.append(c, "router", session="me", cost=8.0)
        return snap

    monkeypatch.setattr(log, "snapshot", then_another_call_lands)
    assert cli.main(["jev", "status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["total_cost"], data["session_cost"]) in ((6.0, 4.0), (14.0, 12.0))


@pytest.mark.parametrize("act,wait", [
    (lambda c: log.append(c, "router", cost=8.0), 0.3), (log.stats, 2.0),
], ids=["a writer", "a reader"])
def test_how_long_a_busy_lock_is_waited_for(cfg, monkeypatch, act, wait):
    spend(cfg, 4.0)
    clock = [0.0]

    def sleep(seconds):
        clock[0] += seconds
        assert clock[0] < 30, "the wait has no end"

    monkeypatch.setattr(log, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    monkeypatch.setattr(log, "try_lock", lambda fd: False)
    assert act(cfg)
    assert wait <= clock[0] < wait + 0.05


@pytest.mark.parametrize("obstacle", ["lock busy", "journal unopenable"])
def test_a_side_file_takes_the_line_and_overwrites_nothing(cfg, monkeypatch, obstacle):
    taken = f"log.late-{os.getpid()}-{'a' * 8}.jsonl"
    put(cfg, taken, row(2))
    before = contents(cfg, taken)
    names = iter([SimpleNamespace(hex="a" * 32), SimpleNamespace(hex="b" * 32)])
    with monkeypatch.context() as m:
        m.setattr(log.uuid, "uuid4", lambda: next(names))
        if obstacle == "lock busy":
            m.setattr(log, "WRITE_WAIT_SECONDS", 0)
            m.setattr(log, "try_lock", lambda fd: False)
        else:
            def refused(file, mode="r", *a, **k):
                if mode == "a":
                    raise PermissionError(13, "denied")
                return open(file, mode, *a, **k)  # noqa: SIM115
            m.setattr(log, "open", refused, raising=False)
        assert log.append(cfg, "router", text="a \ud83d", cost=8.0)
    assert contents(cfg, taken) == before
    assert len(late_files(cfg)) == 2 and total(cfg) == 10.0


def test_a_refused_unlock_does_not_undo_the_write(cfg, monkeypatch):
    def refused(fd):
        raise OSError(5, "unlock refused")

    monkeypatch.setattr(log, "unlock", refused)
    spend(cfg, 8.0)
    assert late_files(cfg) == [] and total(cfg) == 8.0


@pytest.mark.skipif(sys.platform != "win32",
                    reason="only Windows refuses to rename a file another process holds open")
@pytest.mark.parametrize("held", ["log.1.jsonl", "log.jsonl"])
def test_windows_a_generation_held_open_by_another_process(cfg, monkeypatch, held):
    seed(cfg, monkeypatch)
    reader = subprocess.Popen(
        [sys.executable, "-c",
         "import sys; f = open(sys.argv[1], 'rb'); print('open', flush=True); sys.stdin.read()",
         str(log.jev_dir(cfg) / held)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert reader.stdout.readline().strip() == "open"
        spend(cfg, 8.0)
        assert total(cfg) == 15.0
    finally:
        reader.communicate(timeout=30)
    spend(cfg, 6.0)
    spend(cfg, 10.0)
    assert total(cfg) == 31.0 and fold_files(cfg) == []

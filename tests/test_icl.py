"""icl.py: ICL's replies parsed as they came at the PC (tests/fake_icl.py holds the real bytes)."""
import pytest

from duetta_translator import icl
from fake_icl import FakeIcl, OFFLINE


@pytest.fixture
def fake():
    f = FakeIcl()
    yield f
    f.close()


def _raw(cmd):
    return OFFLINE[cmd].decode()


def test_a_value_then_its_code():
    r = icl.parse("inst_getInstState", _raw("inst_getInstState"))
    assert (r.ok, r.value, r.code, r.errors) == (True, "Unknown", 0, [])


def test_an_error_in_icl_s_words_with_its_number():
    r = icl.parse("inst_status", _raw("inst_status"))
    assert not r.ok and r.code == -102 and r.values == []
    assert r.errors == ["instrument_abstraction::_getInstConfigOrStatus - instrument not initialized!"]


def test_values_before_an_error_are_kept():
    r = icl.parse("lmb_lampStatus", _raw("lmb_lampStatus"))
    assert r.values == ["0", "0"] and r.errors == ["LMB not open!"] and r.code == -203 and not r.ok


def test_a_reply_with_no_code_is_not_ok():
    r = icl.parse("x", "\r\nsomething\r\n")
    assert r.code is None and not r.ok and r.values == ["something"]


def test_an_unknown_command_as_icl_answers_it():
    r = icl.parse("put log_commands 1", "\r\nError: Unknown command\r\n-501\r\n")
    assert not r.ok and r.code == -501 and r.errors == ["Unknown command"] and r.values == []


def test_the_client_reads_the_hello_and_each_reply_to_its_prompt(fake):
    with icl.Client("127.0.0.1", fake.port, timeout_s=2) as c:
        assert "Remote Command Interface server: (ICL)" in c.hello
        assert c.ask("inst_getInstState").value == "Unknown"
        assert c.ask("inst_status").code == -102
    assert fake.seen == ["inst_getInstState", "inst_status"]


def test_replies_arriving_in_pieces_are_put_together():
    f = FakeIcl(split=True)
    try:
        with icl.Client("127.0.0.1", f.port, timeout_s=2) as c:
            assert c.ask("lmb_lampStatus").code == -203
    finally:
        f.close()


def test_one_command_one_line(fake):
    with icl.Client("127.0.0.1", fake.port, timeout_s=2) as c, pytest.raises(ValueError):
        c.ask("inst_getInstState\r\ninst_lampOn")
    assert fake.seen == []


def test_no_icl_says_where_it_comes_from():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with pytest.raises(icl.IclError, match="acquisition interface"):
        icl.Client("127.0.0.1", port, timeout_s=1).open()


def test_get_help_s_code_in_the_middle_and_its_names():
    r = icl.parse("get help", _raw("get help"))
    assert r.ok and r.code == 0 and r.values[0] == "get help | <param_name>"
    assert icl.parameter_names(r) == ["node_id", "node_version", "spg_sn"] + [f"spg_fitParams[{i}]" for i in range(5)] + [
        "lmb_fwVersion", "inst_osXovers[0]", "inst_osXovers[1]"]


def test_a_bare_number_in_a_command_s_reply_is_still_its_value():
    r = icl.parse("inst_isConnected", _raw("inst_isConnected"))
    assert r.values == ["0"] and r.code == 0


def test_a_parameter_s_value_and_an_empty_one(fake):
    with icl.Client("127.0.0.1", fake.port, timeout_s=2) as c:
        v = c.ask("get node_version")
        e = c.ask("get spg_sn")
    assert v.ok and v.value == "1.0.0.0 - Built Apr 21 2023-13:54:32"
    assert e.ok and e.value is None and e.values == []


@pytest.mark.parametrize("cmd", ["inst_getInstState", "get help", "get node_version", "get spg_fitParams[3]",
                                 "set log_commands 1", "set log_commands 0"])
def test_duettat_icl_sends_reads_and_the_log_switch(cmd):
    assert icl.refusal(cmd) is None


@pytest.mark.parametrize("cmd", ["inst_lampOn", "inst_initialize", "inst_acqStart", "inst_acqPrep", "inst_tempOn 25",
                                 "lmb_monoMoveTo 500", "inst_appendAcqSet 1,800", "inst_appendAcqSet 1,800,;inst_lampOn",
                                 "inst_checkAcq x", "kzc", "exit", "lmb_stopAll", "inst_dev_set 2 500",
                                 "set spg_intTime 100", "set log_commands 2", "set log_commands 1 x", "put log_commands 1", "get node_id; inst_lampOn",
                                 "shutdown", "get", "inst_firmwareUpdate", "qnw_setSetPoint 40"])
def test_duettat_icl_refuses_everything_else(cmd):
    assert "is not sent" in icl.refusal(cmd)


def test_one_refused_command_sends_none(fake):
    r = icl.run(["get node_id", "inst_lampOn"], port=fake.port, timeout_s=2)
    assert not r["ok"] and fake.seen == []


def test_duettat_icl_from_the_command_line(fake, capsys):
    import json
    from duetta_translator import cli
    cli.main(["icl", "get node_version", "set log_commands 1", "--port", str(fake.port)])
    out = json.loads(capsys.readouterr().out)
    assert out["replies"][0]["values"] == ["1.0.0.0 - Built Apr 21 2023-13:54:32"]
    assert fake.seen == ["get node_version", "set log_commands 1"]


def test_the_log_switch_as_icl_answered(fake):
    r = icl.run(["set log_commands 1", "get log_commands"], port=fake.port, timeout_s=2)
    assert r["ok"] and r["replies"][0]["values"] == ["log_commands set to: 1"] and r["replies"][0]["code"] == 0


@pytest.mark.parametrize("cmd", ["inst_acqReset", "inst_appendAcqSet 0,0,1,698,15,130,", "inst_checkAcq", "inst_checkAcq 0"])
def test_duettat_icl_sends_the_set_up_that_moves_nothing(cmd):
    assert icl.refusal(cmd) is None


def _icl(state, ok=True):
    from fake_icl import OFFLINE, FakeIcl
    answers = {**OFFLINE, "inst_getInstState": f"\r\n{state}\r\n0\r\n".encode(),
               "inst_acqReset": b"\r\n0\r\n", "inst_checkAcq": b"\r\n0\r\n" if ok else b"\r\n[E]: Error Need at least one acquisition set\r\n-1\r\n"}
    return FakeIcl(answers=answers)


class _Appends(dict):
    def get(self, k, d=None):
        return b"\r\n0\r\n" if k.startswith("inst_appendAcqSet ") else super().get(k, d)


def test_icl_check_loads_the_sets_and_checks_them():
    f = _icl("Idle")
    f.answers = _Appends(f.answers)
    try:
        r = icl.check_absorbance(300, 800, 2, 0.05, 5, port=f.port, timeout_s=2)
    finally:
        f.close()
    assert r["ok"] and r["state_before"] == "Idle"
    sent = [c for c in f.seen if c != "inst_getInstState"]
    assert sent[0] == "inst_acqReset" and sent[-1] == "inst_checkAcq" and len(sent) == 5
    assert sent[2] == "inst_appendAcqSet 0,0,1,698,15,130,17,2,18,50000,19,1,157,0,158,1,159,0,"


def test_icl_check_sends_nothing_unless_icl_is_idle():
    f = _icl("LMB_Running")
    try:
        r = icl.check_absorbance(300, 800, 2, 0.05, 5, port=f.port, timeout_s=2)
    finally:
        f.close()
    assert not r["ok"] and "nothing sent" in r["errors"][0] and f.seen == ["inst_getInstState"]


def test_never_the_binary_channel():
    # one client only: a connection would take EzSpec's data channel (planning.md "The data path")
    with pytest.raises(icl.IclError, match="binary channel"):
        icl.Client(port=icl.BINARY_PORT)


def _state(name):
    return f"\r\n{name}\r\n0\r\n".encode()


def test_init_needs_a_person_and_sends_nothing_without():
    f = FakeIcl()
    try:
        out = icl.initialize(False, port=f.port, ezspec_running=[])
        assert not out["ok"] and "--yes" in out["errors"][0] and f.seen == []
    finally:
        f.close()


def test_init_never_beside_ezspec():
    f = FakeIcl()
    try:
        out = icl.initialize(True, port=f.port, ezspec_running=["developermode.exe"])
        assert not out["ok"] and "EzSpec is open" in out["errors"][0] and f.seen == []
    finally:
        f.close()


def test_init_only_when_not_initialized():
    f = FakeIcl({**OFFLINE, "inst_getInstState": _state("Idle")})
    try:
        out = icl.initialize(True, port=f.port, ezspec_running=[])
        assert not out["ok"] and "inst_initialize" not in f.seen
    finally:
        f.close()


def test_init_follows_the_state_to_idle():
    # R6 (2026-12-16): ICL alone answered "Unknown" and init state 0
    f = FakeIcl({**OFFLINE, "inst_getHdwInitState": [b"\r\n0\r\n0\r\n", b"\r\n2\r\n0\r\n"],
                 "inst_initialize": b"\r\n0\r\n",
                 "inst_getInstState": [_state("Unknown"), _state("Initializing"), _state("Initializing"),
                                       _state("Idle")]})
    try:
        out = icl.initialize(True, poll_s=0.01, port=f.port, ezspec_running=[])
        assert out["ok"] and [x["state"] for x in out["states"]] == ["Initializing", "Idle"]
        assert (out["init_state_before"], out["init_state_after"]) == ("0", "2")    # 2 after a successful init (R7)
        assert f.seen.count("inst_initialize") == 1
    finally:
        f.close()

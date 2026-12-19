"""instrument.Duetta: the Duetta through ICL, read only, against a fake ICL with ICL's own answers (tests/fake_icl)."""
import socket

import pytest

from duetta_translator import api, instrument
from fake_icl import INITIALIZING, READY, FakeIcl


@pytest.fixture
def icl(monkeypatch):
    """A fake ICL with the given answers, and duettat off the simulator reaching it."""
    made = []

    def start(answers):
        f = FakeIcl(answers=answers)
        made.append(f)
        monkeypatch.setenv("DUETTAT_MODE", "instrument")
        monkeypatch.setattr(instrument, "local", lambda: instrument.Duetta(port=f.port, timeout_s=2))
        return f
    yield start
    for f in made:
        f.close()


def test_status_in_icl_s_words(icl):
    f = icl(READY)
    st = instrument.local().status()
    assert st["reachable"] and st["ready"] and st["state"] == "Idle"
    # as EzSpec's Current Status of Duetta showed them (2026-12-16 11:49)
    assert (st["lamp"], st["excitation_wavelength_nm"], st["ex_filter_wheel_1"], st["ex_filter_wheel_2"],
            st["ex_shutter"], st["em_shutter"], st["excitation_band_pass_nm"], st["em_filter_wheel_1"],
            st["em_filter_wheel_2"], st["emission_band_pass_nm"]) == (
        "On", 350.0, "Open", "Open", "Closed", "Closed", 5.0, "Open", "Open", 1.0)
    assert st["sample_tray"] == "Standard Single Cuvette Holder (type 1)" and st["lid"] == "Closed"
    assert st["live"] == {"ref_detector_ua": 0.0, "abs_detector_ua": 0.0, "ccd_temperature_c": 5.09}
    assert "parts" not in st and "icl_parts" not in st and "polarizer" not in str(st)   # C3: EzSpec's names only
    assert set(f.seen) == {"inst_getInstState", "inst_status"}                 # read only


def test_snapshot_adds_the_configuration(icl):
    f = icl(READY)
    snap = instrument.local().snapshot()
    assert snap["icl_parts"]["ex_polarizer"]["position"] == "Open"      # ICL's own names: diagnostics only
    assert snap["configuration"]["ex_lamp"]["total_on_hours"] == "235.9"
    assert snap["configuration"]["ex_filterwheel"]["position_list"] == "Closed,410LP,525LP,Closed,Open"
    assert snap["order_sorting_crossovers_nm"] == [700.0, 440.0] and snap["icl_version"].startswith("1.0.0.0")
    assert all(c.startswith(("inst_get", "inst_status", "inst_configuration", "get ")) for c in f.seen)


def test_initializing_is_not_ready_and_inst_status_is_not_asked(icl):
    f = icl(INITIALIZING)
    st = instrument.local().status()
    assert st["reachable"] and not st["ready"] and "Initializing" in st["why"]
    assert f.seen == ["inst_getInstState"]


def test_ezspec_closed_says_what_to_open(monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    st = instrument.Duetta(port=port, timeout_s=1).status()
    assert not st["reachable"] and "EzSpec" in st["why"] and "click EZ" in st["why"]
    assert "session window" in st["why"]                 # option 2: it starts ICL with EzSpec closed (2026.12.16.21)


def test_a_reading_from_a_request(icl, monkeypatch):
    icl(READY)
    from duetta_translator import profile
    monkeypatch.setattr(profile, "load", lambda: {**profile.DEFAULTS, "reviewed": True})
    r = api.run_studies({"now": {"kind": "reading"}}, wait_s=0, inline=True)
    from conftest import until
    st = until(lambda: (lambda s: s if s["state"] in ("finished", "failed", "refused", "stopped") else None)(
        api.study_status(r["request"])))
    assert st["state"] == "finished", st
    res = st["results"]["now"]
    assert res["lamp"] == "On" and res["excitation_wavelength_nm"] == 350.0 and "icl_parts" not in res


def test_malformed_xml_in_status_and_snapshot_is_caught(icl):
    icl({**READY, "inst_status": b"\r\n<instrument broken\r\n0\r\n"})
    st = instrument.local().status()
    assert st["reachable"] and not st["ready"] and "not valid XML" in st["why"]

    icl({**READY, "inst_configuration": b"\r\n<instrument broken\r\n0\r\n"})
    snap = instrument.local().snapshot()
    assert snap["reachable"] and snap["ready"] and "not valid XML" in snap["configuration"]["error"]
    assert snap["order_sorting_crossovers_nm"] == [700.0, 440.0]


def test_status_and_snapshot_each_use_a_single_tcp_connection(icl, monkeypatch):
    from duetta_translator import icl as icl_mod
    icl(READY)
    opens = []
    orig_open = icl_mod.Client.open
    monkeypatch.setattr(icl_mod.Client, "open", lambda self: (opens.append(1), orig_open(self))[1])
    assert instrument.local().status()["ready"]
    assert len(opens) == 1
    opens.clear()
    snap = instrument.local().snapshot()
    assert snap["ready"] and snap["order_sorting_crossovers_nm"] == [700.0, 440.0]
    assert len(opens) == 1


def test_config_settings_and_winsetup_instrument_checks(tmp_path, monkeypatch):
    from lab_translator import winsetup as W
    from duetta_translator import config, winsetup
    missing_corr = tmp_path / "missing.ezspec_data"
    monkeypatch.delenv("DUETTAT_ICL_EXE", raising=False)
    monkeypatch.setenv("DUETTAT_CORRECTIONS", str(missing_corr))
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    s = config.settings()
    assert s["DUETTAT_ICL_EXE"] is None and s["DUETTAT_CORRECTIONS"] == str(missing_corr)
    log = W.Log()
    winsetup.instrument_checks(tmp_path, log)
    assert len(log.warnings) == 2

    exe = tmp_path / "icl.exe"
    exe.write_bytes(b"MZ")
    missing_corr.write_text("<FelixSessionData/>", encoding="utf-8")
    monkeypatch.setenv("DUETTAT_ICL_EXE", str(exe))
    assert config.settings()["DUETTAT_ICL_EXE"] == str(exe)
    log2 = W.Log()
    winsetup.instrument_checks(tmp_path, log2)
    assert log2.warnings == []

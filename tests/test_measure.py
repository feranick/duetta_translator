"""Measuring: the session window's ICL keeper (iclhost), one phase through ICL (measure.run_phase, on a fake ICL and a
fake record of its binary channel), and the kinds blank and absorbance end to end on the simulator."""
import struct
import threading
import time

import pytest

from conftest import until
from duetta_translator import acq, api, iclhost, instrument, measure, spectra, studies
from fake_icl import READY, FakeIcl, STATUS_XML

# ---------------------------------------------------------------- one phase through ICL


def _state(name):
    return f"\r\n{name}\r\n0\r\n".encode()


class _Appends(dict):
    def get(self, k, d=None):
        return b"\r\n8\r\n0\r\n" if k.startswith("inst_appendAcqSet ") else super().get(k, d)


def _packet(kind, sub, payload):
    return struct.pack("<HHHHIII", 0xAA55, kind, 1, 0, len(payload), sub, 0) + payload


def _phase_bytes(sets):
    """What ICL's binary channel carries for these sets (R8's shapes): a log line, then each point's settings and
    its reading."""
    out, n = _packet(3, 0, b"261216-173059999,[D],ENTER instrument_abstraction::_acqPrep\x00"), 0
    for s in sets:
        for i in range(s["SCAN_COUNT"]):
            nm = s["EXC_MONO"] - i * s["WL_STEP"]
            out += _packet(1, 4, f"0,{n},2,{nm:g},5,Open,8,Open,11,5".encode())
            out += _packet(1, 3, struct.pack("<HfffI", n, 0.5, 0.4, -0.05, n * 90))
            n += 1
    return out


def _icl(states, lid=b"Closed"):
    status = STATUS_XML.replace(b'lidState="Closed"', b'lidState="' + lid + b'"')
    a = {**READY, "inst_getInstState": [_state(s) for s in states], "inst_status": b"\r\n" + status + b"\r\n0\r\n",
         "inst_acqReset": b"\r\n0\r\n", "inst_checkAcq": b"\r\n4779\r\n251\r\n0\r\n0\r\n",
         "inst_acqStart": b"\r\n0\r\n", "inst_acqContinue": b"\r\n0\r\n", "inst_acqStop": b"\r\n0\r\n",
         "inst_initialize": b"\r\n0\r\n"}
    f = FakeIcl()
    f.answers = _Appends(a)
    return f


def _keeper(path, ez=(), fresh=True, alive=True, since=None):
    """A session window keeping ICL: it looks every call (updated now); its channel opened at `since` (default: now,
    as if just taken again)."""
    return lambda: {"fresh": fresh, "ezspec": list(ez), "note": "", "updated": time.time() + 2,
                    "channel": {"file": str(path), "alive": alive, "since": time.time() if since is None else since}
                    if alive is not None else None}


def _feed(f, path, data):
    """Append `data` to the record once inst_acqStart was sent (the session window's channel)."""
    def go():
        until(lambda: "inst_acqStart" in f.seen, timeout=10)
        with open(path, "ab") as fh:
            fh.write(data)
    threading.Thread(target=go, daemon=True).start()


SETS = acq.absorbance_sets(696, 704, 2, 0.05, 5)          # two zones: 704, 702, 700 | 698, 696


def test_a_phase_as_r8_ran_it(tmp_path):
    rec = tmp_path / "binary.bin"
    rec.write_bytes(b"\x01\x02earlier, cut mid-packet")    # the record holds what came before
    f = _icl(["Idle", "Prepping", "Prepped", "LMB_Running", "Stopped", "Idle"])
    _feed(f, rec, _phase_bytes(SETS))
    try:
        out = measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f.port, keeper=_keeper(rec), tail_s=0.05)
    finally:
        f.close()
    assert [p["nm"] for p in out["points"]] == [704, 702, 700, 698, 696]
    assert out["points"][0]["ref_ua"] == pytest.approx(0.5)
    sent = [c for c in f.seen if c.startswith(("inst_acq", "inst_check", "inst_init"))]
    assert sent == ["inst_acqReset", "inst_checkAcq", "inst_acqStart", "inst_acqContinue", "inst_acqContinue"]


def test_initializes_first_when_icl_is_new(tmp_path):
    rec = tmp_path / "binary.bin"
    f = _icl(["Unknown", "Initializing", "Idle", "Idle", "Prepped", "LMB_Running", "Stopped", "Idle"])
    _feed(f, rec, _phase_bytes(SETS))
    try:
        out = measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f.port, keeper=_keeper(rec), tail_s=0.05)
    finally:
        f.close()
    assert "inst_initialize" in f.seen and "initialized_s" in out and len(out["points"]) == 5


@pytest.mark.parametrize("keeper, says", [
    (dict(ez=["developermode.exe"]), "EzSpec is open"),
    (dict(fresh=False), "no session window keeps ICL"),
    (dict(alive=False), "does not hold ICL's data channel"),
])
def test_refusals_before_anything_is_sent(tmp_path, keeper, says):
    f = _icl(["Idle"])
    try:
        with pytest.raises(RuntimeError, match=says):
            measure.run_phase(SETS, lambda: False, port=f.port, keeper=_keeper(tmp_path / "b.bin", **keeper))
    finally:
        f.close()
    assert f.seen == []


def test_the_lid_open_is_refused(tmp_path):
    # R11: ICL itself measures with the lid open
    f = _icl(["Idle"], lid=b"Open")
    try:
        with pytest.raises(RuntimeError, match="lid is open"):
            measure.run_phase(SETS, lambda: False, port=f.port, keeper=_keeper(tmp_path / "b.bin"))
    finally:
        f.close()
    assert "inst_acqStart" not in f.seen


def test_stop_sends_acqstop_and_waits_for_icl(tmp_path):
    f = _icl(["Idle", "Prepped", "LMB_Running", "LMB_Running", "LMB_Stopping", "Idle"])
    stop_after = {"n": 0}

    def stopped():
        stop_after["n"] += 1
        return "inst_acqContinue" in f.seen and stop_after["n"] > 3
    try:
        with pytest.raises(instrument.Stopped, match="ICL stopped"):
            measure.run_phase(SETS, stopped, poll_s=0.01, port=f.port, keeper=_keeper(tmp_path / "b.bin"))
    finally:
        f.close()
    assert "inst_acqStop" in f.seen


# ---------------------------------------------------------------- the session window's keeper


def test_stop_waits_for_a_moving_wheel(tmp_path):
    # F4 (2026-12-18): a STOP mid-scan left the excitation filter wheel "Moving" in the request's after-state
    from duetta_translator import icl
    moving = STATUS_XML.replace(b'<ex_filterwheel uid="8" position="Open"/>', b'<ex_filterwheel uid="8" position="Moving"/>')
    f = _icl(["LMB_Stopping", "Idle", "Idle", "Idle"])
    f.answers["inst_status"] = [b"\r\n" + moving + b"\r\n0\r\n", b"\r\n" + STATUS_XML + b"\r\n0\r\n"]
    try:
        with icl.Client("127.0.0.1", f.port, timeout_s=5) as c:
            assert measure.stop(c, poll_s=0.01) == "Idle"
            assert measure.moving(c) == []
    finally:
        f.close()
    assert f.seen.count("inst_status") >= 2


def test_stop_does_not_wait_long_for_a_wheel_icl_keeps_moving(tmp_path):
    # F5 (2026-12-18): after the stop ICL said Idle and the wheel "Moving" until the next request moved it
    import time as _t
    from duetta_translator import icl
    moving = STATUS_XML.replace(b'<ex_filterwheel uid="8" position="Open"/>', b'<ex_filterwheel uid="8" position="Moving"/>')
    f = _icl(["Idle"])
    f.answers["inst_status"] = [b"\r\n" + moving + b"\r\n0\r\n"]
    try:
        with icl.Client("127.0.0.1", f.port, timeout_s=5) as c:
            t0 = _t.monotonic()
            assert measure.stop(c, poll_s=0.01, moving_s=0.3) == "Idle"
            assert _t.monotonic() - t0 < 3 and measure.moving(c) == ["ex_filterwheel.position"]
    finally:
        f.close()


def test_keeper_starts_icl_only_with_ezspec_closed(monkeypatch, tmp_path):
    started = []
    k = iclhost.Keeper(start=lambda: started.append(1) or None, answers=lambda: None,
                       ezspec=lambda: ["developermode.exe"])
    st = k.tick()
    assert started == [] and "EzSpec is open" in st["note"] and st["channel"] is None
    k._ezspec = lambda: []
    st = k.tick()
    assert started == [1] and st["note"] == "starting ICL"


def test_keeper_holds_the_data_channel_and_records_it(tmp_path):
    import socket
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]

    def serve():
        c, _ = srv.accept()
        c.sendall(b"\x55\xaa" + b"x" * 18)
        time.sleep(1)
        c.close()
    threading.Thread(target=serve, daemon=True).start()
    k = iclhost.Keeper(start=lambda: None, answers=lambda: "Idle", ezspec=lambda: [], port=port)
    try:
        st = k.tick()
        assert st["channel"]["alive"]
        until(lambda: k.channel.bytes == 20, timeout=5)
        assert iclhost.read_state()["fresh"] and open(st["channel"]["file"], "rb").read()[:2] == b"\x55\xaa"
    finally:
        k.close()
        srv.close()
    assert not iclhost.read_state()["fresh"]                 # ended: no window keeps ICL now


# ---------------------------------------------------------------- the kinds, on the simulator


def test_one_cuvette_per_request():
    r = studies.validate({"b": {"kind": "blank", "start_nm": 300, "end_nm": 400},
                          "s": {"kind": "absorbance"}}, __import__("duetta_translator.profile").profile.load())
    assert not r["ok"] and "one measuring study (blank, absorbance, emission or eem) per request" in r["errors"][0]


@pytest.mark.parametrize("study, says", [
    ({"kind": "blank", "end_nm": 400}, "start_nm: required"),
    ({"kind": "blank", "start_nm": 100, "end_nm": 400}, "start_nm: a finite number, 250 to 1000"),
    ({"kind": "blank", "start_nm": 400, "end_nm": 300}, "end_nm above start_nm"),
    ({"kind": "blank", "start_nm": 300, "end_nm": 401, "step_nm": 2}, "not a whole number of steps"),
    ({"kind": "blank", "start_nm": 300, "end_nm": 400, "band_pass_nm": 4}, "band_pass_nm: one of"),
    ({"kind": "absorbance", "blank": 5}, "blank: text"),
])
def test_blank_and_absorbance_refusals(study, says):
    r = api.validate_request({"x": study})
    assert not r["ok"] and any(says in e for e in r["studies"]["x"]["errors"]), r


def _yes(r):
    q = until(lambda: api.study_status(r["request"]).get("awaiting_confirmation"))
    assert api.confirm(r["request"], "yes", q["question_id"])["ok"]
    return until(lambda: (lambda s: s if s["state"] in ("finished", "stopped", "failed", "refused") else None)(
        api.study_status(r["request"])))


def test_a_blank_then_a_sample(chat_answers):
    b = _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 320, "label": "water"}}, wait_s=0,
                             inline=True))
    assert b["state"] == "finished", b
    res = b["results"]["b"]
    assert res["points"] == 11 and res["label"] == "water"
    assert "the blank (water)" in api.study_status(b["request"]).get("go_ahead", {}).get("question", "the blank (water)")
    s = _yes(api.run_studies({"s": {"kind": "absorbance", "label": "A"}}, wait_s=0, inline=True))
    assert s["state"] == "finished", s
    sp = s["results"]["s"]
    assert sp["blank"] == res["blank"] and sp["points"] == 11
    assert all(abs(p["A"]) < 1e-9 for p in sp["spectrum"])          # the same simulated cuvette: A = 0


def test_absorbance_without_a_blank_says_so(chat_answers):
    s = _yes(api.run_studies({"s": {"kind": "absorbance"}}, wait_s=0, inline=True))
    assert s["state"] == "failed" and "no blank measured yet" in s["results"]["s"]["error"]


def test_the_sim_refuses_the_lid_open(chat_answers):
    import this_instrument
    this_instrument.sim(lid="Open")
    b = _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 310}}, wait_s=0, inline=True))
    assert b["state"] == "failed" and "lid is open" in b["results"]["b"]["error"]


def test_a_sample_less_transmitting_gives_positive_absorbance(chat_answers):
    import math
    import this_instrument
    _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 310}}, wait_s=0, inline=True))
    this_instrument.sim(sim_transmission=0.1)
    s = _yes(api.run_studies({"s": {"kind": "absorbance"}}, wait_s=0, inline=True))
    a = [p["A"] for p in s["results"]["s"]["spectrum"]]
    assert all(abs(x - (-math.log10(0.1 * 0.9 / 0.9))) < 0.05 for x in a) or all(x > 0.9 for x in a)


def test_old_records_are_pruned(tmp_path):
    iclhost.folder().mkdir(parents=True, exist_ok=True)
    for i in range(7):
        (iclhost.folder() / f"binary_2026121{i}_000000.bin").write_bytes(b"x")
    iclhost._prune()
    assert sorted(p.name for p in iclhost.folder().glob("binary_*.bin")) == [
        f"binary_2026121{i}_000000.bin" for i in (3, 4, 5, 6)]


def test_after_initializing_waits_for_the_channel_taken_again(tmp_path):
    # M2 (2026-12-17 11:31): ICL dropped its binary connection while it initialized; the session window took it again
    # 4 s later, into a new record; the scan had begun: 13 of 251 points lost, duettat read the old record (0 points)
    old, new = tmp_path / "old.bin", tmp_path / "new.bin"
    t0 = time.time()
    calls = {"n": 0}

    def keeper():
        calls["n"] += 1
        if "inst_initialize" not in f.seen or calls["n"] < 4:     # before, and the first looks after: the old one
            return {"fresh": True, "ezspec": [], "updated": time.time() - 3,
                    "channel": {"file": str(old), "alive": True, "since": t0 - 100}}
        return {"fresh": True, "ezspec": [], "updated": time.time() + 2,
                "channel": {"file": str(new), "alive": True, "since": time.time()}}
    f = _icl(["Unknown", "Idle", "Idle", "Prepped", "LMB_Running", "Stopped", "Idle"])
    _feed(f, new, _phase_bytes(SETS))
    try:
        out = measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f.port, keeper=keeper, tail_s=0.05)
    finally:
        f.close()
    assert len(out["points"]) == 5 and calls["n"] >= 4


def test_a_channel_taken_again_during_the_scan_is_said(tmp_path):
    old, new = tmp_path / "old.bin", tmp_path / "new.bin"
    state = {"file": old}

    def keeper():
        return {"fresh": True, "ezspec": [], "updated": time.time(),
                "channel": {"file": str(state["file"]), "alive": True, "since": time.time()}}
    f = _icl(["Idle", "Prepped", "LMB_Running", "LMB_Running", "LMB_Running", "Stopped", "Idle"])

    def swap():                                          # taken again once the phase is loaded: during the scan
        until(lambda: "inst_acqReset" in f.seen, timeout=10, every=0.001)
        state["file"] = new
    threading.Thread(target=swap, daemon=True).start()
    try:
        with pytest.raises(RuntimeError, match="took ICL's data channel again during the scan"):
            measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f.port, keeper=keeper, tail_s=0.05)
    finally:
        f.close()


# ---------------------------------------------------------------- what the view window draws (viewer.collect)


def test_view_shows_the_newest_spectrum(chat_answers):
    from duetta_translator import viewer
    assert viewer.collect()["series"] == []
    _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 320}}, wait_s=0, inline=True))
    v = viewer.collect()
    assert v["unit"] == "µA" and [s["name"] for s in v["series"]] == ["reference", "absorbance detector"]
    _yes(api.run_studies({"s": {"kind": "absorbance", "label": "A"}}, wait_s=0, inline=True))
    v = viewer.collect()
    assert v["unit"] == "A" and len(v["series"][0]["x"]) == 11 and not v["live"]


def test_view_draws_a_phase_live_from_the_record(tmp_path):
    from duetta_translator import viewer
    rec = tmp_path / "binary.bin"
    rec.write_bytes(b"before" + _phase_bytes(SETS)[:-40])          # a phase partly arrived
    measure.write_live({"kind": "blank", "label": "water", "phase": "scan", "file": str(rec), "offset": 6,
                        "expected": 5, "started": time.time(), "done": False})
    v = viewer.collect()
    assert v["live"] and v["points"] == 4 and v["expected"] == 5 and v["series"][0]["x"] == [704, 702, 700, 698]


def test_the_spectrum_reaches_the_chat_whole(chat_answers):
    _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 400}}, wait_s=0, inline=True))
    r = api.run_studies({"s": {"kind": "absorbance"}}, wait_s=0, inline=True)
    _yes(r)
    from duetta_translator import mcp_server
    st = mcp_server.study_status(r["request"], wait_s=0)
    assert len(st["results"]["s"]["spectrum"]) == 51 and "results.s.spectrum" not in (st.get("compacted") or {})


def test_blank_and_absorbance_write_their_plot_pages(chat_answers):
    # labt 2026.12.17.3: a result's "plot" becomes <study>/plot.html, served to the chat by get_file
    from lab_translator import plotpage
    b = _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 320, "label": "water"}}, wait_s=0,
                             inline=True))
    s = _yes(api.run_studies({"s": {"kind": "absorbance", "label": "A"}}, wait_s=0, inline=True))
    for st, name in ((b, "b"), (s, "s")):
        res = st["results"][name]
        assert res["plot_file"] == f"{name}/plot.html" and "plot" not in res
        f = api.STORE.find(st["request"])
        assert plotpage.problems(f / res["plot_file"]) == []
        got = api.get_file(st["request"], res["plot_file"])
        assert got["ok"]
    assert "absorbance: A" in api.get_file(s["request"], "s/plot.html")["text"]


def test_no_absorbance_where_the_blank_lets_too_little_through():
    # 2026-12-17 14:11: a 250-1000 nm blank at its dark below 290 nm; the sample's A there was noise (-0.08 to 0.60)
    dark = {"ref_ua": 0.008, "abs_ua": 0.0069}
    blank = [{"nm": nm, "ref_ua": r, "abs_ua": a} for nm, r, a in
             ((280, 0.278, 0.0074), (285, 0.328, 0.0085), (290, 0.390, 0.0144), (295, 0.456, 0.0390),
              (300, 0.520, 0.1411), (500, 1.0, 1.9999))]
    assert spectra.low_light(blank, dark) == {280, 285, 290}
    assert spectra._ranges({280, 285, 290}) == [[280, 290]]


def test_view_keeps_the_scan_while_the_dark_is_read(tmp_path):
    from duetta_translator import viewer
    rec = tmp_path / "binary.bin"
    rec.write_bytes(_phase_bytes(SETS))
    measure.write_live({"kind": "blank", "label": "water", "phase": "scan", "file": str(rec), "offset": 0,
                        "expected": 5, "started": time.time(), "done": True})
    measure.write_live({"kind": "blank", "label": "water", "phase": "dark", "file": str(rec), "offset": rec.stat().st_size,
                        "expected": 1, "started": time.time(), "done": False})
    v = viewer.collect()
    assert "the dark" in v["title"] and v["series"][0]["x"] == [704, 702, 700, 698, 696]


def test_dark_blank_reference_point_survives_in_sample_and_live_view(chat_answers, tmp_path):
    from lab_translator import store
    from duetta_translator import viewer
    b = _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 304, "step_nm": 2, "label": "water"}},
                             wait_s=0, inline=True))
    bid = b["results"]["b"]["blank"]
    bpath = spectra.blanks_dir() / f"{bid}.json"
    bdata = store.read_json(bpath)
    # force one point's reference detector equal to the blank's dark (would ZeroDivisionError before 2026.12.19.4)
    bdata["points"][0]["ref_ua"] = bdata["dark"]["ref_ua"]
    store.write_json(bpath, bdata)
    s = _yes(api.run_studies({"s": {"kind": "absorbance", "blank": bid, "label": "A"}}, wait_s=0, inline=True))
    assert s["state"] == "finished", s
    sp = {p["nm"]: p["A"] for p in s["results"]["s"]["spectrum"]}
    assert sp[304.0] is None and sp[302.0] is not None and sp[300.0] is not None
    # live absorbance view still computes A for the good points instead of falling back to raw µA
    measure.write_live({"kind": "absorbance", "label": "A", "phase": "scan", "blank": bid, "points": bdata["points"],
                        "expected": 3, "started": time.time(), "done": False})
    v = viewer.collect()
    assert v["unit"] == "A" and len(v["series"][0]["x"]) == 2


def test_bandpass_booleans_are_refused():
    for study in (
        {"kind": "blank", "start_nm": 300, "end_nm": 400, "band_pass_nm": True},
        {"kind": "emission", "excitation_nm": 520, "em_start_nm": 540, "em_end_nm": 750, "ex_band_pass_nm": True},
        {"kind": "emission", "excitation_nm": 520, "em_start_nm": 540, "em_end_nm": 750, "em_band_pass_nm": False},
        {"kind": "eem", "ex_start_nm": 400, "ex_end_nm": 500, "em_start_nm": 450, "em_end_nm": 700, "ex_band_pass_nm": True},
    ):
        r = api.validate_request({"x": study})
        assert not r["ok"], study
    assert api.validate_request({"x": {"kind": "blank", "start_nm": 300, "end_nm": 400, "band_pass_nm": 5.0}})["ok"]


def test_unreadable_lid_is_not_reported_as_lid_open(tmp_path):
    f = _icl(["Idle"])
    f.answers["inst_status"] = b"\r\n[E]: busy\r\n-127\r\n"
    try:
        with pytest.raises(RuntimeError, match="could not read the sample lid state"):
            measure.run_phase(SETS, lambda: False, port=f.port, keeper=_keeper(tmp_path / "b.bin"))
    finally:
        f.close()
    assert "inst_acqStart" not in f.seen

    f2 = _icl(["Idle", "Prepped", "LMB_Running", "Idle"])
    f2.answers["inst_status"] = [b"\r\n" + STATUS_XML + b"\r\n0\r\n", b"\r\n<instrument broken\r\n0\r\n"]
    try:
        with pytest.raises(RuntimeError, match="could not read the sample lid state"):
            measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f2.port, keeper=_keeper(tmp_path / "b.bin"))
    finally:
        f2.close()
    assert "inst_acqStop" in f2.seen


def test_one_unreadable_lid_answer_is_asked_again(tmp_path, monkeypatch):
    # Nicola, 2026-12-19: one inst_status that cannot be read does not end a measurement; the lid is asked again
    rec = tmp_path / "binary.bin"
    good, bad = b"\r\n" + STATUS_XML + b"\r\n0\r\n", b"\r\n<instrument broken\r\n0\r\n"
    f = _icl(["Idle", "Prepping", "Prepped", "LMB_Running", "LMB_Running", "Stopped", "Idle"])
    f.answers["inst_status"] = [bad, good, good, bad, good]          # before the scan, and during it
    _feed(f, rec, _phase_bytes(SETS))
    try:
        out = measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f.port, keeper=_keeper(rec), tail_s=0.05)
    finally:
        f.close()
    assert len(out["points"]) == 5 and "inst_acqStop" not in f.seen


def test_stop_uses_fresh_client_when_socket_breaks_mid_scan(tmp_path, monkeypatch):
    from duetta_translator import icl
    f = _icl(["Idle", "Prepped", "LMB_Running", "Idle"])
    orig_ask = icl.Client.ask
    broken = {"done": False}

    def flaky_ask(self, command, timeout_s=None):
        if command == "inst_getInstState" and "inst_acqStart" in f.seen and not broken["done"]:
            broken["done"] = True
            raise icl.IclError("timed out mid-scan")
        return orig_ask(self, command, timeout_s)

    monkeypatch.setattr(icl.Client, "ask", flaky_ask)
    try:
        with pytest.raises(icl.IclError, match="timed out mid-scan"):
            measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f.port, keeper=_keeper(tmp_path / "b.bin"))
    finally:
        f.close()
    assert "inst_acqStop" in f.seen


def test_keeper_reconnect_keeps_note_closes_socket_and_avoids_same_second_collision(tmp_path, monkeypatch):
    import socket
    from lab_translator import store
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]
    accepted = []

    def serve():
        for i in range(2):
            try:
                c, _ = srv.accept()
            except OSError:
                return
            accepted.append(c)
            if i == 0:
                c.close()                              # drop the first binary connection right away
            else:
                time.sleep(2)
                c.close()
    threading.Thread(target=serve, daemon=True).start()
    monkeypatch.setattr(iclhost.time, "strftime", lambda fmt, *a: "binary_20261219_000000")
    k = iclhost.Keeper(start=lambda: None, answers=lambda: "Idle", ezspec=lambda: [], port=port)
    try:
        st1 = k.tick()
        first = k.channel
        until(lambda: not first.alive, timeout=5)
        assert first.sock.fileno() == -1               # dead socket closed on thread exit
        st2 = k.tick()
        assert "data channel lost" in st2["note"] and "taken again" in st2["note"]
        assert st2["channel"]["file"] != st1["channel"]["file"] and st2["channel"]["file"].endswith("_02.bin")
        st3 = k.tick()
        assert st3["note"] == ""                       # cleared on the next healthy tick
        writes = []
        orig_write = store.write_json
        monkeypatch.setattr(store, "write_json", lambda p, obj: (writes.append(obj.get("updated")), orig_write(p, obj)))
        k.close()
        assert writes == [0]                           # single write on close
    finally:
        for c in accepted:
            try:
                c.close()
            except OSError:
                pass
        srv.close()


def test_same_second_blanks_and_samples_do_not_collide(chat_answers, monkeypatch):
    monkeypatch.setattr(spectra.time, "strftime", lambda fmt, *a: "20261219_000000")
    b1 = _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 304}}, wait_s=0, inline=True))
    b2 = _yes(api.run_studies({"b": {"kind": "blank", "start_nm": 300, "end_nm": 304}}, wait_s=0, inline=True))
    assert b1["results"]["b"]["blank"] == "20261219_000000" and b2["results"]["b"]["blank"] == "20261219_000000_02"
    assert spectra.find_blank(None)["id"] == "20261219_000000_02"
    s1 = _yes(api.run_studies({"s": {"kind": "absorbance", "label": "A"}}, wait_s=0, inline=True))
    s2 = _yes(api.run_studies({"s": {"kind": "absorbance", "label": "A"}}, wait_s=0, inline=True))
    assert s1["results"]["s"]["file"] != s2["results"]["s"]["file"]


def test_run_phase_exits_promptly_when_complete_and_waits_for_interleaved_nm(tmp_path):
    # Complete packets already present: exits well under tail_s (1.5 s) even without sleeping 2 * 0.75 s
    rec = tmp_path / "fast.bin"
    f = _icl(["Idle", "Prepped", "LMB_Running", "Stopped", "Idle"])
    _feed(f, rec, _phase_bytes(SETS))
    t0 = time.monotonic()
    try:
        out = measure.run_phase(SETS, lambda: False, poll_s=0.01, port=f.port, keeper=_keeper(rec), tail_s=1.5)
    finally:
        f.close()
    assert len(out["points"]) == 5 and time.monotonic() - t0 < 0.8

    # Interleaved packets: reading (sub 3) arrives first, settings/nm (sub 4) arrives slightly later
    rec2 = tmp_path / "late_nm.bin"
    one = acq.absorbance_sets(500, 502, 2, 0.05, 5)
    p_read = (_packet(1, 3, struct.pack("<HfffI", 0, 0.5, 0.4, 0.0, 0))
              + _packet(1, 3, struct.pack("<HfffI", 1, 0.5, 0.4, 0.0, 90)))
    p_set = (_packet(1, 4, b"0,0,2,502,11,5") + _packet(1, 4, b"0,1,2,500,11,5"))
    f2 = _icl(["Idle", "Prepped", "LMB_Running", "Stopped", "Idle"])

    def staggered():
        until(lambda: "inst_acqStart" in f2.seen, timeout=10)
        with open(rec2, "ab") as fh:
            fh.write(p_read)
        time.sleep(0.08)
        with open(rec2, "ab") as fh:
            fh.write(p_set)
    threading.Thread(target=staggered, daemon=True).start()
    try:
        out2 = measure.run_phase(one, lambda: False, poll_s=0.01, port=f2.port, keeper=_keeper(rec2), tail_s=0.5)
    finally:
        f2.close()
    assert [p["nm"] for p in out2["points"]] == [502.0, 500.0]


def test_find_exe_skips_glob_when_default_exists_and_ezspec_running_uses_name_only(tmp_path, monkeypatch):
    import psutil
    exe = tmp_path / "HORIBA Scientific" / "EzSpec" / "icl.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    monkeypatch.delenv("DUETTAT_ICL_EXE", raising=False)
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    monkeypatch.setattr(iclhost.glob, "glob", lambda *a, **k: (_ for _ in ()).throw(AssertionError("glob called")))
    assert iclhost.find_exe() == str(exe)

    seen_attrs = []

    class FakeProc:
        def __init__(self, name):
            self.info = {"name": name}

    def fake_iter(attrs=None):
        seen_attrs.append(list(attrs or []))
        return [FakeProc("python.exe"), FakeProc("DeveloperMode.exe")]

    monkeypatch.setattr(psutil, "process_iter", fake_iter)
    assert iclhost.ezspec_running() == ["DeveloperMode.exe"] and seen_attrs == [["name"]]

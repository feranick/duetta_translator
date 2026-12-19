"""Fluorescence: the sets as EzSpec builds them (its EM and EEM runs, 2026-12-17), the CCD's packets (F1), EzSpec's
formula and pixels, one phase with the CCD through a fake ICL, and the kinds emission and eem on the simulator."""
import struct
import time

import pytest

from conftest import until
from duetta_translator import acq, acquire, api, fluorescence, instrument, measure, studies
from test_measure import _feed, _icl, _keeper, _packet, _yes

# EzSpec.log's sets (Sample A_EM_2026-12-17T15-14-18, Sample A_EEM_2026-12-17T15-20-34), as icl-acquire --from-log
# sends them (each method index 0)
EM_SCAN = ("inst_appendAcqSet 0,0,1,520,2,5,3,5,5,Open,6,Open,9,Open,15,1,16,0,18,50000,19,1,128,1,129,1,130,1,131,0,"
           "132,0,133,0,134,0,135,1,137,5,150,1,151,1,152,50000,153,1,154,1,155,0,156,1,157,0,158,1,159,0,161,0,163,"
           "Auto,164,1,167,0,")
DARK = ("inst_appendAcqSet 0,0,1,180,2,5,3,5,5,Open,6,Open,9,Open,11,Open,12,Closed,15,1,16,0,18,50000,19,2,128,1,"
        "129,1,130,1,131,0,132,0,133,0,134,0,135,1,137,5,150,1,151,1,152,50000,153,1,154,1,155,0,156,1,157,0,158,1,"
        "159,0,161,0,163,Manual,164,1,167,0,")
EEM_SCAN = ("inst_appendAcqSet 0,0,1,600,2,5,3,5,5,Open,6,Open,9,Open,15,17,17,10,18,50000,19,1,128,1,129,1,130,1,"
            "131,0,132,0,133,0,134,0,135,1,137,5,150,1,151,1,152,50000,153,1,154,1,155,0,156,1,157,0,158,1,159,0,161,"
            "0,163,Auto,164,1,167,0,",
            "inst_appendAcqSet 0,0,1,430,15,19,17,10,18,50000,19,2,157,0,158,1,159,0,")


def test_the_sets_are_ezspecs():
    assert [acq.command(s) for s in acq.fluorescence_sets(520, 520, 1, 0.05, 5, 5)] == [EM_SCAN]
    assert [acq.command(s) for s in acq.fluorescence_sets(250, 600, 10, 0.05, 5, 5)] == list(EEM_SCAN)
    assert acq.command(acq.dark_set(0.05, 5, 0, em_bandpass=5)) == DARK
    assert acq.dark_set(0.05, 5)["WL_STEP"] == 1 and "COL_CCD" in acq.dark_set(0.05, 5)   # absorbance's unchanged


# ---------------------------------------------------------------- the CCD's packets (F1)

AXIS = instrument.SIM_CCD_NM                       # ICL's wavelengths: its calibration at pixels 1-2048 (F1)


def _floats(sub, values):
    payload = struct.pack(f"<{len(values)}f", *values)
    return struct.pack("<HHHHIII", 0xAA55, 1, 4, 0, len(values), sub, 0) + payload


def _ccd_phase_bytes(exs, counts=lambda ex: [600.0 + ex] * 2048, ref=0.5):
    """F1's shapes: the axis once, then per point its settings, its reading and its CCD spectrum (two points'
    packets interleaved, as F1 saw)."""
    out = _floats(1, AXIS)
    pend = []
    for n, ex in enumerate(exs):
        pend.append(_packet(1, 4, f"0,{n},2,{ex:g},5,Open,8,Open,11,5".encode())
                    + _packet(1, 3, struct.pack("<HfffI", n, ref, 0.4, -0.05, n * 90)))
        pend.append(_floats(2, counts(ex)))
    return out + b"".join(pend[0::2][:1] + pend[2:3] + pend[1:2] + pend[3:])   # settings/reading 0, 1, CCD 0, ...


def test_frames_reads_the_axis_and_each_points_spectrum():
    data = b"\x00garbage" + _ccd_phase_bytes([600, 590, 580])
    f = acquire.frames(data)
    assert f["nm"][0] == pytest.approx(AXIS[0], abs=1e-3) and len(f["nm"]) == 2048
    assert [fr[0] for fr in f["frames"]] == [1200.0, 1190.0, 1180.0]
    assert [p["nm"] for p in acquire.points(data)] == [600, 590, 580]


def test_ezspecs_pixels_for_its_two_runs():
    p = fluorescence.pixels(AXIS, 400, 750)            # the EEM's: 743 pixels, 399.593-750.223 nm
    assert len(p) == 743 and AXIS[p[0]] == pytest.approx(399.593, abs=1e-3) and AXIS[p[-1]] == pytest.approx(750.223, abs=1e-3)
    assert len(fluorescence.pixels(AXIS, 440, 750)) == 664          # the EM's


def _corrections(path, m=2.0, x=4.0):
    def trace(name, pts):
        return (f"<FelixTrace><Name>{name}</Name><datapoints>"
                + "".join(f"<Pt_D><X>{a}</X><Y>{b}</Y></Pt_D>" for a, b in pts) + "</datapoints></FelixTrace>")
    path.write_text('<?xml version="1.0" encoding="utf-8"?><FelixSessionData><sessions><FelixSession><groups>'
                    "<FelixGroup><traces>" + trace("XCorrect_05nm_O", [(240, x), (1010, x)])
                    + trace("MCorrect_05nm_O", [(245, m), (500, m), (1100, 3 * m)])
                    + "</traces></FelixGroup></groups></FelixSession></sessions></FelixSessionData>", encoding="utf-8")
    return path


def test_ezspecs_formula(tmp_path):
    corr = fluorescence.load(5, 5, _corrections(tmp_path / "c.ezspec_data"))
    assert fluorescence.interp(corr["m"], 800) == pytest.approx(2.0 + 4.0 * 300 / 600)
    pix = fluorescence.pixels(AXIS, 600, 601)
    frame, dark = [1000.0] * 2048, [600.0] * 2048
    frame[pix[0]] = 65535.0
    rows = fluorescence.emission(frame, dark, 0.5, 0.1, 520, AXIS, pix, corr)
    m = fluorescence.interp(corr["m"], rows[1]["nm"])
    assert rows[1]["I"] == pytest.approx(400 * m / (0.4 * 4.0)) and not rows[1]["saturated"]
    assert rows[0]["saturated"] and fluorescence.saturated_ranges(rows) == [[round(rows[0]["nm"], 2)] * 2]


def test_no_corrections_file_says_where(tmp_path):
    with pytest.raises(RuntimeError, match="corrections are not at"):
        fluorescence.load(5, 5, tmp_path / "none.ezspec_data")
    with pytest.raises(RuntimeError, match="no MCorrect_10nm_O"):
        fluorescence.load(5, 10, _corrections(tmp_path / "c.ezspec_data"))


# ---------------------------------------------------------------- one phase with the CCD through ICL


def test_a_phase_with_the_ccd(tmp_path):
    sets = acq.fluorescence_sets(580, 600, 10, 0.05, 5, 5)
    rec = tmp_path / "binary.bin"
    f = _icl(["Idle", "Prepping", "Prepped", "LMB_Running", "Stopped", "Idle"])
    _feed(f, rec, _ccd_phase_bytes([600, 590, 580]))
    try:
        out = measure.run_phase(sets, lambda: False, poll_s=0.01, port=f.port, keeper=_keeper(rec), tail_s=0.05)
    finally:
        f.close()
    assert [p["ccd"][5] for p in out["points"]] == [1200.0, 1190.0, 1180.0] and len(out["ccd_nm"]) == 2048


def test_missing_ccd_spectra_are_said(tmp_path):
    sets = acq.fluorescence_sets(580, 600, 10, 0.05, 5, 5)
    rec = tmp_path / "binary.bin"
    data = _ccd_phase_bytes([600, 590, 580])
    data = data[:data.rfind(b"\x55\xaa\x01\x00\x04\x00")]           # the last CCD spectrum lost
    f = _icl(["Idle", "Prepping", "Prepped", "LMB_Running", "Stopped", "Idle"])
    _feed(f, rec, data)
    try:
        with pytest.raises(RuntimeError, match="2 CCD spectra .* for 3 points"):
            measure.run_phase(sets, lambda: False, poll_s=0.01, port=f.port, keeper=_keeper(rec), tail_s=0.05)
    finally:
        f.close()


# ---------------------------------------------------------------- the kinds on the simulator


@pytest.mark.parametrize("study, says", [
    ({"kind": "emission", "em_start_nm": 540, "em_end_nm": 750}, "excitation_nm: required"),
    ({"kind": "emission", "excitation_nm": 520, "em_start_nm": 750, "em_end_nm": 540}, "em_end_nm above em_start_nm"),
    ({"kind": "emission", "excitation_nm": 520, "em_start_nm": 540, "em_end_nm": 750, "em_band_pass_nm": 4},
     "em_band_pass_nm: one of"),
    ({"kind": "eem", "ex_start_nm": 250, "ex_end_nm": 605, "em_start_nm": 400, "em_end_nm": 750},
     "not a whole number of steps"),
    ({"kind": "eem", "ex_start_nm": 600, "ex_end_nm": 250, "em_start_nm": 400, "em_end_nm": 750},
     "ex_end_nm above ex_start_nm"),
    ({"kind": "eem", "ex_start_nm": 250, "ex_end_nm": 600, "em_start_nm": 400, "em_end_nm": 750, "step_nm": 5},
     "unknown keys step_nm"),
])
def test_fluorescence_refusals(study, says):
    r = api.validate_request({"x": study})
    assert not r["ok"] and any(says in e for e in r["studies"]["x"]["errors"]), r


def test_an_emission_spectrum(chat_answers):
    st = _yes(api.run_studies({"e": {"kind": "emission", "excitation_nm": 520, "em_start_nm": 540, "em_end_nm": 750,
                                     "label": "Sample A"}}, wait_s=0, inline=True))
    assert st["state"] == "finished", st
    r = st["results"]["e"]
    assert r["unit"] == "counts/µA" and r["points"] == len(r["spectrum"]) > 400
    assert 580 < r["peak"]["nm"] < 600 and "saturated_nm" not in r
    assert r["corrections"].startswith("none (simulated") and r["plot_file"] == "e/plot.html"
    from duetta_translator import mcp_server
    full = mcp_server.study_status(st["request"], wait_s=0)
    assert len(full["results"]["e"]["spectrum"]) == r["points"]                      # whole in the chat


def test_an_eem(chat_answers):
    from duetta_translator import viewer
    st = _yes(api.run_studies({"m": {"kind": "eem", "ex_start_nm": 400, "ex_end_nm": 600, "ex_step_nm": 50,
                                     "em_start_nm": 400, "em_end_nm": 750}}, wait_s=0, inline=True))
    assert st["state"] == "finished", st
    r = st["results"]["m"]
    assert r["excitations"] == 5 and r["emission_points"] == 743
    assert r["peak"]["ex_nm"] in (500, 550) and 580 < r["peak"]["em_nm"] < 600     # not the scatter's
    assert set(r["saturated_nm"]) == {"400", "450", "500", "550", "600"}        # each excitation's own scatter
    lines = open(r["file"], encoding="utf-8").read().splitlines()
    assert lines[0] == "em_nm,ex_400,ex_450,ex_500,ex_550,ex_600" and len(lines) == 744
    v = viewer.collect()
    assert v["kind"] == "map" and v["unit"] == "counts/µA" and v["y"] == [400, 450, 500, 550, 600]
    assert len(v["z"]) == 5 and len(v["z"][0]) == 743 and None in v["z"][0]          # the scatter saturated: no value
    from lab_translator import plotpage
    from lab_translator import viewer as lv
    assert lv.problems(v) == []
    page = plotpage.data_of(api.get_file(st["request"], r["plot_file"])["text"])
    assert page["kind"] == "map" and len(page["y"]) == 5


def test_view_draws_the_ccd_live(tmp_path):
    from duetta_translator import viewer
    rec = tmp_path / "binary.bin"
    rec.write_bytes(b"before" + _ccd_phase_bytes([600, 590, 580]))
    measure.write_live({"kind": "emission", "label": "A", "phase": "scan", "file": str(rec), "offset": 6,
                        "expected": 3, "em_nm": [400, 750], "started": time.time(), "done": False})
    v = viewer.collect()                                       # an emission's: the newest spectrum
    assert v["live"] and v["unit"] == "counts" and v["points"] == 3 and v["series"][0]["name"] == "Ex. 580 nm"
    assert 740 <= len(v["series"][0]["x"]) <= 743 and v["series"][0]["y"][0] == 1180.0
    measure.write_live({"kind": "eem", "label": "A", "phase": "scan", "file": str(rec), "offset": 6, "expected": 4,
                        "em_nm": [400, 750], "ex_nm": [600, 590, 580, 570], "started": time.time(), "done": False})
    v = viewer.collect()                                       # an EEM's: the matrix filling up
    assert v["kind"] == "map" and v["y"] == [570, 580, 590, 600] and v["z"][0][0] is None and v["z"][1][0] == 1180.0


def test_precomputed_m_factors_and_cached_curves(tmp_path, monkeypatch):
    import xml.etree.ElementTree as ET
    p = _corrections(tmp_path / "c.ezspec_data")
    parses = []
    orig_parse = ET.parse
    monkeypatch.setattr(ET, "parse", lambda *a, **k: (parses.append(1), orig_parse(*a, **k))[1])
    corr1 = fluorescence.load(5, 5, p)
    corr2 = fluorescence.load(5, 5, p)
    assert len(parses) == 1 and corr1["m"] == corr2["m"]
    _corrections(p, m=3.0, x=4.0)                              # modified file invalidates cache
    corr3 = fluorescence.load(5, 5, p)
    assert len(parses) == 2 and corr3["m"][0][1] == 3.0
    pix = fluorescence.pixels(AXIS, 500, 510)
    frame, dark = [1200.0] * 2048, [600.0] * 2048
    a = fluorescence.emission(frame, dark, 0.5, 0.1, 520, AXIS, pix, corr3)
    b = fluorescence.emission(frame, dark, 0.5, 0.1, 520, AXIS, pix, corr3, factors=fluorescence.m_factors(AXIS, pix, corr3))
    assert a == b

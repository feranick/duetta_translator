"""The view window's data (viewer.collect, the project's own) and `duettat view` (labt's window: lab_translator.viewer,
tested there)."""
import os

import pytest

from lab_translator import viewer as V

from duetta_translator import cli, viewer


def test_collect_follows_the_view_window_s_contract():
    d = viewer.collect()
    assert V.problems(d) == [], V.problems(d)
    assert V.heading(d)                                           # a heading, data or not ("no data yet")


def test_collect_never_calls_the_instrument(monkeypatch):
    """collect() reads files only (the data a request wrote, a record the bridge keeps): the view window must not
    reach EzSpec beside the bridge (as the session window's Panel.view)."""
    from duetta_translator import instrument

    def no(*a, **k):
        raise AssertionError("the view window called the instrument")
    monkeypatch.setattr(instrument, "connect", no)
    monkeypatch.setattr(instrument, "local", no)
    assert V.problems(viewer.collect()) == []


def test_duettat_view_is_a_command():
    assert "view" in cli.__doc__ and "def cmd_view" in open(cli.__file__, encoding="utf-8").read()


@pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="no display")
def test_duettat_view_checks_and_opens(capsys):                 # pragma: no cover - needs a display
    assert cli.main(["view", "--check"]) == 0 and "can run" in capsys.readouterr().out
    assert cli.main(["view", "--close-after", "1"]) == 0


def test_idle_collect_caches_csv_and_tracks_counts_file(tmp_path):
    from duetta_translator import spectra
    sdir = spectra.spectra_dir()
    sdir.mkdir(parents=True, exist_ok=True)
    eem = sdir / "20261219_000000_sample_eem.csv"
    eem.write_text("em_nm,ex_400,ex_500\n500,10.0,20.0\n600,30.0,40.0\n", encoding="utf-8")
    v1 = viewer.collect()
    v2 = viewer.collect()
    assert v1 is v2 and v1["kind"] == "map" and v1["z"] == [[10.0, 30.0], [20.0, 40.0]]
    # When _counts.csv appears afterwards, cache invalidates and masks saturated pixels
    counts = sdir / "20261219_000000_sample_eem_counts.csv"
    counts.write_text("em_nm,ex_400,ex_500\n500,65535,1000\n600,1000,1000\n", encoding="utf-8")
    v3 = viewer.collect()
    assert v3 is not v1 and v3["z"] == [[None, 30.0], [20.0, 40.0]]
    assert viewer.collect() is v3


def test_live_collect_reads_binary_incrementally(tmp_path):
    import struct
    import time
    from duetta_translator import measure
    rec = tmp_path / "binary.bin"
    p0 = (struct.pack("<HHHHIII", 0xAA55, 1, 1, 0, 14, 4, 0) + b"0,0,2,800,11,5"
          + struct.pack("<HHHHIII", 0xAA55, 1, 1, 0, 18, 3, 0) + struct.pack("<HfffI", 0, 0.5, 0.4, 0.0, 0))
    p1 = (struct.pack("<HHHHIII", 0xAA55, 1, 1, 0, 14, 4, 0) + b"0,1,2,798,11,5"
          + struct.pack("<HHHHIII", 0xAA55, 1, 1, 0, 18, 3, 0) + struct.pack("<HfffI", 1, 0.5, 0.4, 0.0, 90))
    t0 = time.time()
    rec.write_bytes(p0 + p1[:10])                               # second point split mid-header
    measure.write_live({"kind": "blank", "label": "w", "phase": "scan", "file": str(rec), "offset": 0,
                        "expected": 2, "started": t0, "done": False})
    v1 = viewer.collect()
    assert v1["points"] == 1 and v1["series"][0]["x"] == [800.0]
    with open(rec, "ab") as fh:
        fh.write(p1[10:])                                       # rest of second point arrives
    v2 = viewer.collect()
    assert v2["points"] == 2 and v2["series"][0]["x"] == [800.0, 798.0]


def test_viewer_starts_without_importing_measure_or_instrument():
    import subprocess
    import sys
    code = ("import sys; import duetta_translator.viewer; "
            "print(sorted(m for m in ('duetta_translator.instrument', 'duetta_translator.measure') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True,
                         encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]", out.stdout

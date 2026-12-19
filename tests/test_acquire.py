"""acquire.py: duettat's first acquisition through ICL run alone (TESTING.md R8), on a fake ICL and binary channel."""
import socket
import struct
import threading

from duetta_translator import acquire
from fake_icl import OFFLINE, FakeIcl


def _state(name):
    return f"\r\n{name}\r\n0\r\n".encode()


class _Appends(dict):
    def get(self, k, d=None):
        return b"\r\n28\r\n0\r\n" if k.startswith("inst_appendAcqSet ") else super().get(k, d)


def _packet(kind, etype, payload: bytes, count):
    return struct.pack("<HHHHIII", 0xAA55, kind, etype, 0, count, 0, 0) + payload


META = _packet(3, 1, b"meta,0,abs", 10)
DATA = _packet(2, 4, struct.pack("<3f", 1.0, 2.0, 3.0), 3)


class FakeBinary:
    """ICL's binary channel: on a connection, the packets given, then open until closed."""

    def __init__(self, data: bytes):
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen()
        self.port = self.srv.getsockname()[1]
        self.connections = 0
        threading.Thread(target=self._serve, args=(data,), daemon=True).start()

    def _serve(self, data):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.connections += 1
            c.sendall(data)

    def close(self):
        self.srv.close()


def _icl(states, ok_start=True):
    a = {**OFFLINE, "inst_getInstState": [_state(s) for s in states], "inst_acqReset": b"\r\n0\r\n",
         "inst_checkAcq": b"\r\n4779\r\n251\r\n0\r\n0\r\n",
         "inst_acqStart": b"\r\n0\r\n" if ok_start else b"\r\n[E]: refused\r\n-1\r\n",
         "inst_acqContinue": b"\r\n0\r\n", "inst_acqStop": b"\r\n0\r\n"}
    f = FakeIcl()
    f.answers = _Appends(a)
    return f


def test_parse_reads_headers_and_text():
    p = acquire.parse(META + DATA)
    assert p["stopped_at"] is None and len(p["packets"]) == 2
    assert (p["packets"][0]["kind"], p["packets"][0]["text"]) == (3, "meta,0,abs")
    assert (p["packets"][1]["kind"], p["packets"][1]["element_type"], p["packets"][1]["count"]) == (2, 4, 3)


def test_parse_stops_at_a_bad_header():
    p = acquire.parse(DATA + b"\x00" * 20)
    assert len(p["packets"]) == 1 and p["stopped_at"] == len(DATA)


def test_needs_a_person_and_ezspec_closed(tmp_path):
    assert "--yes" in acquire.acquire(False, 300, 800, 2, 0.05, 5, tmp_path)["errors"][0]
    r = acquire.acquire(True, 300, 800, 2, 0.05, 5, tmp_path, ezspec_running=["developermode.exe"],
                        keeper_fresh=False)
    assert not r["ok"] and "EzSpec is open" in r["errors"][0]


def test_only_from_idle(tmp_path):
    f = _icl(["Unknown"])
    try:
        r = acquire.acquire(True, 300, 800, 2, 0.05, 5, tmp_path, port=f.port, ezspec_running=[], keeper_fresh=False)
    finally:
        f.close()
    assert not r["ok"] and "icl-init" in r["errors"][0] and "inst_acqStart" not in f.seen


def test_runs_as_ezspec_ran_and_keeps_the_bytes(tmp_path):
    # ICL's states in EzSpec's run (its log, 2026-12-16 10:47-10:51): Prepped, running, Stopped, Idle
    f = _icl(["Idle", "Prepping", "Prepped", "LMB_Running", "LMB_Running", "Stopped", "Idle"])
    b = FakeBinary(META + DATA)
    try:
        r = acquire.acquire(True, 300, 800, 2, 0.05, 5, tmp_path, poll_s=0.01, port=f.port, binary_port=b.port,
                            ezspec_running=[], keeper_fresh=False)
    finally:
        f.close()
        b.close()
    assert r["ok"], r
    sent = [c for c in f.seen if not c.startswith(("inst_getInstState", "inst_appendAcqSet"))]
    assert sent == ["inst_acqReset", "inst_checkAcq", "inst_acqStart", "inst_acqContinue", "inst_acqContinue"]
    assert [s["state"] for s in r["states"]][-1] == "Idle"
    assert (tmp_path / "packets.bin").read_bytes() == META + DATA
    assert r["binary"]["packets"] == 2 and (tmp_path / "result.json").exists()


def test_a_refused_start_stops_the_duetta(tmp_path):
    f = _icl(["Idle"], ok_start=False)
    b = FakeBinary(b"")
    try:
        r = acquire.acquire(True, 300, 800, 2, 0.05, 5, tmp_path, poll_s=0.01, port=f.port, binary_port=b.port,
                            ezspec_running=[], keeper_fresh=False)
    finally:
        f.close()
        b.close()
    assert not r["ok"] and r["stopped"]["command"] == "inst_acqStop" and "inst_acqStop" in f.seen


def test_points_from_r8s_packets():
    # R8's first point (2026-12-16 17:31): the settings, then the readings (EzSpec's Ref 0.24463, Abs 0.27455 at 800 nm)
    settings = b"0,0,2,800,5,Open,6,Open,8,525LP,9,Open,11,5,14,Open,12,1,15,Open,26,0"
    reading = bytes.fromhex("0000d6497b3e3c438a3e00cc4cbd00000000")
    head = lambda sub, n: struct.pack("<HHHHIII", 0xAA55, 1, 1, 0, n, 0x670000 | sub, 0xFFFF0000)  # noqa: E731
    data = head(4, len(settings)) + settings + head(3, len(reading)) + reading
    (p,) = acquire.points(data)
    assert (p["point"], p["nm"], round(p["ref_ua"], 4), round(p["abs_ua"], 4), round(p["aux"], 3), p["ms"]) == (
        0, 800.0, 0.2454, 0.27, -0.05, 0)
    assert p["settings"]["8"] == "525LP"


LOG = """2026-12-17 15:20:34[D] ==== Method Index: 0
2026-12-17 15:20:34[D] "==== Set #0"
2026-12-17 15:20:34[D] "        ACQ_PID_METHOD_INDEX(0x0),0"
2026-12-17 15:20:34[D] "            ACQ_PID_EXC_MONO(0x1),600"
2026-12-17 15:20:34[D] "             ACQ_PID_COL_CCD(0x80),1"
2026-12-17 15:20:34[D] "       ACQ_PID_CCD_INTG_TIME(0x98),50000"
2026-12-17 15:20:34[D] "==== Set #1"
2026-12-17 15:20:34[D] "            ACQ_PID_EXC_MONO(0x1),430"
2026-12-17 15:20:34[D] ==== Method Index: 1
2026-12-17 15:20:34[D] "==== Set #0"
2026-12-17 15:20:34[D] "        ACQ_PID_METHOD_INDEX(0x0),1"
2026-12-17 15:20:34[D] "            ACQ_PID_EXC_MONO(0x1),180"
2026-12-17 15:20:34[D] 261217-152034548,[D],=== Method Index: 0
2026-12-17 15:20:34[D] ==== Method Index: 0
2026-12-17 15:20:34[D] "        ACQ_PID_EXC_MONO(0x1),999"
"""


def test_an_ezspec_run_s_sets_from_its_log():
    # EzSpec's EEM of 2026-12-17 15:20 (shortened): method 0 two sets, method 1 the dark; the second listing ignored
    m = acquire.sets_from_log(LOG)
    assert sorted(m) == [0, 1] and len(m[0]) == 2 and m[0][1] == [(1, "430")]
    assert acquire.log_command(m[0][0]) == "inst_appendAcqSet 0,0,1,600,128,1,152,50000,"
    assert acquire.log_command(m[1][0]) == "inst_appendAcqSet 0,0,1,180,"           # the method index made 0


def test_not_beside_the_session_window(tmp_path):
    r = acquire.acquire(True, 300, 800, 2, 0.05, 5, tmp_path, ezspec_running=[], keeper_fresh=True)
    assert not r["ok"] and "session window keeps ICL" in r["errors"][0]


def test_records_summarise_new_kinds_of_packets():
    ccd = struct.pack("<HHHHIII", 0xAA55, 1, 2, 0, 4, 7, 0) + struct.pack("<4H", 600, 610, 620, 630)
    r = acquire.records(META + DATA + ccd)
    assert {(x["kind"], x["sub"], x["element_type"]) for x in r} == {(3, 0, 1), (2, 0, 4), (1, 7, 2)}


def test_stream_decoder_handles_arbitrary_chunk_boundaries():
    settings = b"0,0,2,520,11,5"
    reading = struct.pack("<HfffI", 0, 0.5, 0.4, -0.05, 90)
    head = lambda etype, count, sub: struct.pack("<HHHHIII", 0xAA55, 1, etype, 0, count, sub, 0)  # noqa: E731
    axis = struct.pack("<4f", 400.0, 500.0, 600.0, 700.0)
    frame = struct.pack("<4f", 10.0, 20.0, 30.0, 40.0)
    blob = (b"\x55junk" + head(4, 4, 1) + axis + head(1, len(settings), 4) + settings
            + head(1, len(reading), 3) + reading + head(4, 4, 2) + frame)
    dec = acquire.StreamDecoder(want_frames=True)
    for step in range(0, len(blob), 7):
        dec.feed(blob[step:step + 7])
    assert dec.points() == acquire.points(blob)
    assert dec.frames() == acquire.frames(blob) and dec.frames()["frames"] == [[10.0, 20.0, 30.0, 40.0]]

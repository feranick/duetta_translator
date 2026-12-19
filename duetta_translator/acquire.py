"""acquire.py: `duettat icl-acquire`, duettat's first acquisition through ICL run alone (option 2; TESTING.md R8).

One absorbance phase (the sample's, method index 0), loaded as EzSpec loads it (`acq.absorbance_sets`), run as
EzSpec's own run went in ICL's log (2026-12-16 10:47-10:51): `inst_acqStart` (ICL prepares: the Duetta moves to
the first set, "Prepped"), `inst_acqContinue` (the scan; "Stopped" at its end), `inst_acqContinue` (back to "Idle").
Meanwhile ICL's binary channel (25001) is read and every byte kept as it came (`packets.bin`), with each packet's
header as `binary.parse` reads it: what the packets hold is still to learn (planning.md "The data path").

Only for a person at the Duetta (`--yes`), EzSpec closed (the binary channel has one client: connecting beside
EzSpec takes EzSpec's data away), ICL "Idle". Any error, timeout or Ctrl+C sends `inst_acqStop`.
"""
from __future__ import annotations

import array
import json
import re
import signal
import socket
import struct
import sys
import threading
import time
from pathlib import Path

from . import icl

MAGIC = 0xAA55
HEADER = 20
SIZE = {1: 1, 2: 2, 3: 4, 4: 4, 5: 8}            # bytes 4-5 of a header: an element's size (ibl.dll's CRClient)
MAX_PAYLOAD = 0x4000


def parse(data: bytes) -> dict:
    """The packets in a recorded stream: each header's fields (bytes 0-1 magic, 2-3 kind, 4-5 element type, 6-7,
    8-11 count, 12-15, 16-19) and its payload's length; a 1-byte payload also as text. Stops at the first header
    that is not one (said in `stopped_at`)."""
    out, i = [], 0
    while i + HEADER <= len(data):
        magic, kind, etype, f6, count, f12, f16 = struct.unpack_from("<HHHHIII", data, i)
        size = SIZE.get(etype)
        if magic != MAGIC or size is None or count * size > MAX_PAYLOAD:
            return {"packets": out, "stopped_at": i, "bytes": len(data),
                    "why": f"not a header at byte {i}: {data[i:i + HEADER].hex()}"}
        n = count * size
        if i + HEADER + n > len(data):
            return {"packets": out, "stopped_at": i, "bytes": len(data), "why": "the last packet is incomplete"}
        p = {"at": i, "kind": kind, "element_type": etype, "f6": f6, "count": count, "f12": f12, "f16": f16,
             "payload_bytes": n}
        payload = data[i + HEADER:i + HEADER + n]
        if etype == 1:
            p["text"] = payload.decode("latin-1")[:400]
        elif n:
            p["first_bytes"] = payload[:32].hex()
        out.append(p)
        i += HEADER + n
    return {"packets": out, "stopped_at": None if i == len(data) else i, "bytes": len(data)}


# What R8 showed (2026-12-16 17:31; planning.md "The data path"): every packet's element type is 1 (bytes). Kind 3:
# ICL's log lines; kind 2: ICL's state changes ("old,new"); kind 1: the data, its sub-kind in bytes 12-13 (14-19
# are not set: other bytes come there): 5 the point template, 4 a point's settings as text
# ("0,<point>,2,<nm>,5,...,8,<Ex. filter wheel 1>,...,11,<Ex. band pass>,..."), 3 a point's readings, 18 bytes:
# u16 point, float32 the reference detector, float32 the absorbance detector, float32 aux, u32 ms from the start.
# The detectors' values equal EzSpec's "Ref" and "Abs" traces for the same sample to within 1-4 % (TESTING.md R8).
POINT = struct.Struct("<HfffI")
_HEADER_STRUCT = struct.Struct("<HHHHIII")
_MAGIC_BYTES = b"\x55\xaa"

# What F1 showed (2026-12-17 16:24, EzSpec's EEM sets replayed: planning.md "The CCD's data"): with the CCD on (a
# fluorescence set's COL_CCD 1), kind 1 also carries element type 4 (float32), count = elements: sub-kind 1 once per
# phase, the CCD's wavelength per pixel (2048, nm, falling: ICL's calibration, EzSpec's emission axis exactly), and
# sub-kind 2 once per point, in the points' order, the CCD's counts per pixel (2048; 65535 is saturated). A point's
# three packets (settings, reading, counts) may interleave with the next point's: each sub-kind keeps its own order.
SATURATED = 65535.0


class StreamDecoder:
    """Single-pass incremental decoder for ICL's binary stream (points and CCD frames).

    Any incomplete trailing packet at the end of a fed chunk is kept until more bytes arrive.
    """

    def __init__(self, want_frames: bool = True):
        self.want_frames = want_frames
        self.readings: dict[int, dict] = {}
        self.settings: dict[int, dict] = {}
        self.ccd_nm: list[float] | None = None
        self.ccd_frames: list[list[float]] = []
        self._tail = bytearray()

    def feed(self, chunk: bytes | bytearray | memoryview) -> None:
        if not chunk:
            return
        if self._tail:
            self._tail.extend(chunk)
            data = bytes(self._tail)
        else:
            data = bytes(chunk)
        n_data = len(data)
        i = 0
        while i + HEADER <= n_data:
            magic, kind, etype, _f6, count, f12, _f16 = _HEADER_STRUCT.unpack_from(data, i)
            size = SIZE.get(etype)
            if magic != MAGIC or size is None or count * size > MAX_PAYLOAD:
                j = data.find(_MAGIC_BYTES, i + 1)     # a record begun mid-packet: on to the next header
                if j < 0:
                    i = n_data - 1 if data[-1:] == b"\x55" else n_data
                    break
                i = j
                continue
            plen = count * size
            end = i + HEADER + plen
            if end > n_data:
                break
            if kind == 1:
                sub = f12 & 0xFFFF
                if sub == 3 and plen == POINT.size:
                    n, ref, ab, aux, ms = POINT.unpack_from(data, i + HEADER)
                    self.readings[n] = {"ref_ua": ref, "abs_ua": ab, "aux": aux, "ms": ms}
                elif sub == 4:
                    f = data[i + HEADER:end].decode("latin-1").rstrip("\x00").split(",")
                    if len(f) > 2 and f[1].isdigit():
                        self.settings[int(f[1])] = dict(zip(f[2::2], f[3::2]))
                elif self.want_frames and etype == 4 and plen == count * 4 and sub in (1, 2):
                    a = array.array("f")
                    a.frombytes(data[i + HEADER:end])
                    if sys.byteorder != "little":
                        a.byteswap()
                    vals = a.tolist()
                    if sub == 1:
                        self.ccd_nm = vals
                    else:
                        self.ccd_frames.append(vals)
            i = end
        self._tail = bytearray(data[i:])

    def points(self) -> list[dict]:
        out = []
        for n in sorted(self.readings):
            st = self.settings.get(n, {})
            try:
                nm = float(st.get("2"))
            except (TypeError, ValueError):
                nm = None
            out.append({"point": n, "nm": nm, **self.readings[n], "settings": st})
        return out

    def frames(self) -> dict:
        return {"nm": self.ccd_nm, "frames": self.ccd_frames}


def decode(data: bytes, want_frames: bool = True) -> tuple[list[dict], dict]:
    """One-pass decode of a recorded binary slice: (points, {"nm": ..., "frames": ...})."""
    dec = StreamDecoder(want_frames=want_frames)
    dec.feed(data)
    return dec.points(), dec.frames()


def points(data: bytes) -> list[dict]:
    """The readings in a recorded stream, one per point, with its settings: nm (the monochromator's position, ICL's
    id 2), ref_ua, abs_ua, aux, ms (from the run's start), and the point's settings as ICL sent them (`settings`)."""
    dec = StreamDecoder(want_frames=False)
    dec.feed(data)
    return dec.points()


def frames(data: bytes) -> dict:
    """The CCD's data in a recorded stream: {"nm": its wavelength per pixel or None, "frames": [counts per pixel],
    one per point in order}."""
    dec = StreamDecoder(want_frames=True)
    dec.feed(data)
    return dec.frames()


class _Reader:
    """ICL's binary channel, read into memory as it comes (a thread), with the time of each chunk."""

    def __init__(self, host: str, port: int):
        self.sock = socket.create_connection((host, port), timeout=5)
        self.sock.settimeout(0.5)
        self.data, self.chunks, self.error = bytearray(), [], None
        self._stop = threading.Event()
        self.t0 = time.monotonic()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                b = self.sock.recv(65536)
            except socket.timeout:
                continue
            except OSError as ex:
                self.error = f"{type(ex).__name__}: {ex}"
                return
            if not b:
                self.error = "ICL closed the binary channel"
                return
            self.chunks.append((round(time.monotonic() - self.t0, 3), len(b)))
            self.data += b

    def close(self, linger_s: float = 1.0):
        time.sleep(linger_s)                      # the last packets after "Stopped"
        self._stop.set()
        self.thread.join(timeout=2)
        try:
            self.sock.close()
        except OSError:
            pass


def _ezspec_running() -> list[str]:
    from . import iclhost
    return iclhost.ezspec_running()


_LOG_PAIR = re.compile(r'ACQ_PID_\w+\(0x([0-9a-fA-F]+)\),([^"\s]*)')


def sets_from_log(text: str) -> dict:
    """An EzSpec run's sets as its EzSpec.log prints them ("==== Method Index: n", "==== Set #k", then
    `ACQ_PID_<NAME>(0x<id>),<value>` lines): {method: [[(id, value), ...] per set]}, the first listing only (EzSpec
    prints them again as ICL loads them). Replayed exactly by `icl-acquire --from-log` (fluorescence, 2026-12-17)."""
    out: dict = {}
    method = cur = None
    for line in text.splitlines():
        if "==== Method Index:" in line and "[D]" in line and ",[D]," not in line:
            method = int(line.rsplit(":", 1)[1].strip())
            if method in out:                                  # the second listing: done
                break
            out[method] = []
            cur = None
        elif "==== Set #" in line and method is not None:
            cur = []
            out[method].append(cur)
        elif cur is not None:
            m = _LOG_PAIR.search(line)
            if m:
                cur.append((int(m.group(1), 16), m.group(2)))
    return {k: v for k, v in out.items() if v}


def log_command(pairs: list) -> str:
    """inst_appendAcqSet for (id, value) pairs, ids ascending (ibl.dll's format), the method index made 0."""
    pairs = sorted((i, "0" if i == 0 else v) for i, v in pairs)
    return "inst_appendAcqSet " + "".join(f"{i},{v}," for i, v in pairs)


def records(data: bytes) -> list[dict]:
    """Every data packet (kind 1) by its sub-kind (bytes 12-13): count, payload sizes, the first one's start (hex)
    and, for text, the text: what a new kind of record looks like (the CCD's, 2026-12-17)."""
    seen: dict = {}
    i = 0
    while i + HEADER <= len(data):
        magic, kind, etype, _f6, count, f12, _f16 = struct.unpack_from("<HHHHIII", data, i)
        size = SIZE.get(etype)
        if magic != MAGIC or size is None or count * size > MAX_PAYLOAD:
            j = data.find(b"\x55\xaa", i + 1)
            if j < 0:
                break
            i = j
            continue
        payload = data[i + HEADER:i + HEADER + count * size]
        i += HEADER + count * size
        key = (kind, f12 & 0xFFFF, etype)
        r = seen.setdefault(key, {"kind": kind, "sub": f12 & 0xFFFF, "element_type": etype, "packets": 0, "sizes": set(),
                                  "first": payload[:48].hex()})
        r["packets"] += 1
        r["sizes"].add(len(payload))
        if etype == 1 and kind == 1 and r["packets"] == 1 and all(32 <= c < 127 for c in payload[:40]):
            r["text"] = payload[:200].decode("latin-1")
    return [{**r, "sizes": sorted(r["sizes"])[:12]} for r in seen.values()]


def acquire(person_present: bool, start: float, end: float, step: float, integration_s: float, bandpass: float,
            folder: Path, timeout_s: float = 300.0, poll_s: float = 0.5, host: str = "127.0.0.1",
            port: int | None = None, binary_port: int = icl.BINARY_PORT, ezspec_running=None,
            from_sets: list | None = None, keeper_fresh: bool | None = None) -> dict:
    """One sample phase, run and recorded (the module's docstring). `folder` gets packets.bin and result.json."""
    from . import acq
    if not person_present:
        return {"ok": False, "errors": ["an acquisition moves the Duetta and opens its shutters: give --yes only with "
                                        "a person at the Duetta, the sample in place and the lid closed"]}
    from . import iclhost
    if keeper_fresh is None:
        keeper_fresh = iclhost.read_state().get("fresh", False)
    if keeper_fresh:
        return {"ok": False, "errors": ["the session window keeps ICL and holds its data channel (one client): close "
                                        "it first (End session), then start ICL as in TESTING.md R6; or measure "
                                        "through a study instead"]}
    running = _ezspec_running() if ezspec_running is None else ezspec_running
    if running:
        return {"ok": False, "errors": [f"EzSpec is open ({', '.join(running)}): ICL's binary channel has one "
                                        "client, so duettat acquires only with ICL run alone (EzSpec closed)"]}
    if from_sets is not None:                         # an EzSpec run's sets, replayed as they were (from_log)
        load = ["inst_acqReset", *[log_command(s) for s in from_sets], "inst_checkAcq"]
        out = {"ok": True, "replayed": [[f"{i:#x},{v}" for i, v in s] for s in from_sets], "replies": [],
               "states": [], "sent": []}
    else:
        sets = acq.absorbance_sets(start, end, step, integration_s, bandpass, 0)
        load = ["inst_acqReset", *[acq.command(s) for s in sets], "inst_checkAcq"]
        out = {"ok": True, "range_nm": [start, end], "step_nm": step, "integration_s": integration_s,
               "band_pass_nm": bandpass, "sets": [acq.ezspec_lines(s) for s in sets], "replies": [], "states": [],
               "sent": []}
    folder.mkdir(parents=True, exist_ok=True)
    reader, t0 = None, time.monotonic()

    last = {"state": None}

    def log_state(state):
        if state != last["state"]:
            out["states"].append({"s": round(time.monotonic() - t0, 2), "state": state})
            last["state"] = state
            print(f"{time.monotonic() - t0:7.1f} s  ICL: {state}", file=sys.stderr, flush=True)   # Ctrl+C stops

    try:
        with icl.Client(host, port or icl.PORT, timeout_s=10.0) as c:
            before = c.ask("inst_getInstState").value
            out["state_before"] = before
            if before != "Idle":
                return _done(out, folder, None, False, [f"ICL's state is {before!r}, not 'Idle': nothing sent "
                                                        "(initialize first: duettat icl-init --yes)"])
            for cmd in load:
                r = c.ask(cmd)
                out["replies"].append({"command": cmd, **r.said()})
                if not r.ok:
                    return _done(out, folder, None, False, [f"{cmd.split()[0]} refused: nothing started"])
            reader = _Reader(host, binary_port)
            t0 = time.monotonic()
            reader.t0 = t0
            stage = "start"
            r = c.ask("inst_acqStart")
            out["sent"].append({"s": 0.0, "command": "inst_acqStart", **r.said()})
            if not r.ok:
                raise RuntimeError("inst_acqStart refused")
            seen_running = False
            continues = 0
            while True:
                state = c.ask("inst_getInstState").value
                log_state(state)
                low = (state or "").lower()
                if "running" in low or "busy" in low:
                    seen_running = True
                if "prepped" in low or "stopped" in low:
                    if continues >= 3:
                        raise RuntimeError(f"still {state!r} after {continues} inst_acqContinue")
                    r = c.ask("inst_acqContinue")
                    continues += 1
                    out["sent"].append({"s": round(time.monotonic() - t0, 2), "command": "inst_acqContinue",
                                        "in_state": state, **r.said()})
                    if not r.ok:
                        raise RuntimeError(f"inst_acqContinue refused in {state!r}")
                    time.sleep(poll_s)
                    continue
                if state == "Idle" and (seen_running or continues):
                    stage = "done"
                    break
                if time.monotonic() - t0 > timeout_s:
                    raise TimeoutError(f"still {state!r} after {timeout_s:g} s")
                time.sleep(poll_s)
            out["stage"] = stage
            return _done(out, folder, reader, True, [])
    except (KeyboardInterrupt, Exception) as ex:  # noqa: BLE001  (stop the Duetta whatever went wrong)
        why = "stopped by Ctrl+C" if isinstance(ex, KeyboardInterrupt) else f"{type(ex).__name__}: {ex}"
        # R9 (2026-12-16 17:51): a second Ctrl+C during the stop killed duettat before its result was written; once
        # stopping, Ctrl+C is ignored until ICL has stopped and the data channel is closed
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            print(f"{why}: stopping the Duetta (inst_acqStop); further Ctrl+C is ignored until ICL has stopped",
                  file=sys.stderr, flush=True)
            out["stopped"] = _stop(host, port)
            return _done(out, folder, reader, False, [why], linger_s=0.5)
        finally:
            signal.signal(signal.SIGINT, previous)


def _stop(host, port, settle_s: float = 15.0, poll_s: float = 0.5) -> dict:
    """`inst_acqStop`, then ICL's state followed until it is no longer preparing or running (at most settle_s): the
    data channel stays open meanwhile (closing it while ICL sends: R9's question)."""
    out = {"command": "inst_acqStop", "states": []}
    try:
        with icl.Client(host, port or icl.PORT, timeout_s=10.0) as c:
            out.update(c.ask("inst_acqStop").said())
            t0, last = time.monotonic(), None
            while True:
                state = c.ask("inst_getInstState").value
                if state != last:
                    out["states"].append({"s": round(time.monotonic() - t0, 2), "state": state})
                    print(f"{time.monotonic() - t0:7.1f} s  ICL: {state} (stopping)", file=sys.stderr, flush=True)
                    last = state
                low = (state or "").lower()
                if not any(w in low for w in ("running", "busy", "prepping", "stopping")) \
                        or time.monotonic() - t0 > settle_s:
                    break
                time.sleep(poll_s)
            out["state_after"] = last
    except icl.IclError as ex:
        out.update({"ok": False, "errors": [str(ex)]})
    return out


def _done(out: dict, folder: Path, reader, ok: bool, errors: list[str], linger_s: float = 1.0) -> dict:
    out["ok"] = ok and out.get("ok", True)
    if errors:
        out.setdefault("errors", []).extend(errors)
    if reader is not None:
        reader.close(linger_s)
        raw = bytes(reader.data)
        (folder / "packets.bin").write_bytes(raw)
        out["binary"] = {"bytes": len(raw), "chunks": len(reader.chunks), "error": reader.error,
                         "first_chunks": reader.chunks[:20], "file": str(folder / "packets.bin")}
        parsed = parse(raw)
        out["binary"]["packets"] = len(parsed["packets"])
        out["binary"]["kinds"] = sorted({(p["kind"], p["element_type"]) for p in parsed["packets"]})
        out["binary"]["stopped_at"] = parsed.get("stopped_at")
        (folder / "packets.json").write_text(json.dumps(parsed, indent=1), encoding="utf-8")
        pts = points(raw)
        out["binary"]["points"] = len(pts)
        out["binary"]["records"] = records(raw)
        if pts:
            lines = ["point,nm,ref_ua,abs_ua,aux,ms"] + [f"{p['point']},{p['nm']},{p['ref_ua']:.6g},{p['abs_ua']:.6g},"
                                                          f"{p['aux']:.6g},{p['ms']}" for p in pts]
            (folder / "points.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "result.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    out["folder"] = str(folder)
    return out

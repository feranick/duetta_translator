"""measure.py: one phase of a measurement through ICL, its data read from the session window's record of the binary
channel (iclhost.py). What `icl-acquire` learnt at the Duetta (TESTING.md R8-R12), as the runner's step:

- ICL must be duettat's (EzSpec closed: R12) and its binary channel held by the session window (R9, R10).
- Not initialized ("Unknown"): `inst_initialize` first (the motors home, about 21 s: R7), under the study's go-ahead.
- The lid must be closed, before and throughout (ICL scans with it open: R11); opened: `inst_acqStop`.
- The phase loaded and checked, `inst_acqStart`, `inst_acqContinue` at Prepped and at Stopped, until Idle (R8).
- STOP: `inst_acqStop`, then ICL followed until it is no longer preparing, running or stopping (R9).
- The data: the bytes the session window recorded after the phase began (`acquire.points`), once Idle; with the CCD
  on (fluorescence), each point's CCD spectrum too and the CCD's wavelengths (`acquire.frames`: F1).
"""
from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from pathlib import Path

from . import acq, acquire, icl, iclhost
from .instrument import Stopped, _xml        # Stopped: the runner's (a study stopped, the request ends "stopped")

BUSY = ("prepping", "running", "busy", "stopping", "initializing")


def lid(c: icl.Client) -> str | None:
    """The sample lid now (inst_status' sample_lid lidState: "Open" or "Closed", or None when unreadable)."""
    r = c.ask("inst_status")
    if not r.ok:
        return None
    try:
        return (_xml(r.values).get("sample_lid") or {}).get("lidState")
    except (ET.ParseError, ValueError):
        return None


def lid_read(c: icl.Client, retries: int = 1, wait_s: float = 0.3) -> str | None:
    """The lid as `lid`, asked again (up to `retries` more times, `wait_s` apart) while ICL's answer cannot be read:
    one unreadable inst_status does not end a measurement (Nicola, 2026-12-19). "Open" is never asked again."""
    state = lid(c)
    for _ in range(retries):
        if state in ("Open", "Closed"):
            break
        time.sleep(wait_s)
        state = lid(c)
    return state


def ready_icl(stopped, keeper=iclhost.read_state) -> dict:
    """Refusals before anything is sent: EzSpec open, no session window keeping ICL, no data channel. The keeper's
    state otherwise."""
    k = keeper()
    if k.get("ezspec"):
        raise RuntimeError(f"EzSpec is open ({', '.join(k['ezspec'])}): duettat measures through an ICL of its own, "
                           "with EzSpec closed (EzSpec's ICL serves EzSpec's data channel). Close EzSpec at the PC.")
    if not k.get("fresh"):
        raise RuntimeError("no session window keeps ICL: open it at the PC (Start > duettat > duettat session), or "
                           "`duettat bridge start` over SSH, with EzSpec closed")
    ch = k.get("channel") or {}
    if not ch.get("alive") or not ch.get("file"):
        raise RuntimeError(f"the session window does not hold ICL's data channel yet ({k.get('note') or 'starting'}):"
                           " wait a few seconds and send the request again")
    return k


def initialize(c: icl.Client, stopped, timeout_s: float = 120.0, poll_s: float = 1.0, say=print) -> dict:
    """inst_initialize when ICL is not initialized ("Unknown"); its state followed to Idle."""
    r = c.ask("inst_initialize")
    if not r.ok:
        raise RuntimeError("ICL refused inst_initialize: " + "; ".join(r.errors or r.values))
    t0 = time.monotonic()
    while True:
        if stopped():
            raise Stopped("STOP while the Duetta initialized (it finishes its initialization by itself)")
        st = c.ask("inst_getInstState").value
        if st == "Idle":
            return {"initialized_s": round(time.monotonic() - t0, 1)}
        if time.monotonic() - t0 > timeout_s:
            raise RuntimeError(f"ICL still {st!r} {timeout_s:g} s after inst_initialize")
        time.sleep(poll_s)


def moving(c: icl.Client) -> list[str]:
    """The parts inst_status says are moving now (a value "Moving")."""
    r = c.ask("inst_status")
    if not r.ok:
        return []
    try:
        parts = _xml(r.values)
    except (ET.ParseError, ValueError):
        return []
    return sorted(f"{part}.{k}" for part, attrs in parts.items() if isinstance(attrs, dict)
                  for k, v in attrs.items() if str(v).strip().lower() == "moving")


def stop(c: icl.Client, settle_s: float = 15.0, poll_s: float = 0.5, moving_s: float = 5.0) -> str | None:
    """inst_acqStop, then ICL followed until it is no longer busy, and for at most moving_s more while a part still
    says "Moving" (F4, 2026-12-18: a STOP mid-scan left the excitation filter wheel "Moving"; ICL kept saying so,
    Idle, until the next request moved it: not waited for longer). ICL's last state."""
    c.ask("inst_acqStop")
    t0, st, idle_at = time.monotonic(), None, None
    while time.monotonic() - t0 < settle_s:
        st = c.ask("inst_getInstState").value
        if not any(w in (st or "").lower() for w in BUSY):
            idle_at = idle_at or time.monotonic()
            if not moving(c) or time.monotonic() - idle_at >= moving_s:
                break
        time.sleep(poll_s)
    return st


def _safe_stop(c: icl.Client | None, host: str, port: int) -> str | None:
    """Stop ICL, opening a fresh connection when the current one failed or may be desynced (timed out). Never raises
    IclError, so the caller's original error or Stopped is preserved."""
    if c is not None:
        try:
            return stop(c)
        except icl.IclError:
            c.close()
    try:
        with icl.Client(host, port, timeout_s=10.0) as fresh:
            return stop(fresh)
    except icl.IclError as ex:
        return f"stop failed: {ex}"


def fresh_channel(init_started: float, idle_at: float, stopped, keeper=iclhost.read_state, wait_s: float = 20.0,
                  poll_s: float = 0.5) -> dict:
    """The keeper's state once it has looked again after the initialization (idle_at, time.time()) and holds a data
    channel opened since the initialization began: ICL drops its binary connection while it initializes (M2,
    2026-12-17 11:31:51, after the initialization's reference reading), and the session window takes it again at its
    next look (every few seconds)."""
    end = time.monotonic() + wait_s
    while True:
        k = keeper()
        ch = k.get("channel") or {}
        if (float(k.get("updated") or 0) > idle_at + 1.0 and ch.get("alive")
                and float(ch.get("since") or 0) > init_started):
            return k
        if stopped():
            raise Stopped("STOP")
        if time.monotonic() > end:
            raise RuntimeError(f"the session window did not take ICL's data channel again within {wait_s:g} s of the "
                               "initialization: send the request again")
        time.sleep(poll_s)


def live_path() -> Path:
    return iclhost.folder() / "live.json"


def write_live(info: dict) -> None:
    """What `duettat view` draws live: the record and where this phase begins in it (or its points, simulated). A
    scan's is also kept as live_scan.json: the view keeps drawing it while the dark's one point is read (Nicola,
    2026-12-17: "the plot was cleared at every start")."""
    from lab_translator import store
    try:
        live_path().parent.mkdir(parents=True, exist_ok=True)
        store.write_json(live_path(), {**info, "updated": time.time()})
        if info.get("phase") == "scan":
            store.write_json(live_path().with_name("live_scan.json"), {**info, "updated": time.time()})
    except OSError:
        pass


def run_phase(sets: list[dict], stopped, timeout_s: float = 600.0, poll_s: float = 0.5, host: str = "127.0.0.1",
              port: int | None = None, keeper=iclhost.read_state, tail_s: float = 1.5, live: dict | None = None) -> dict:
    """One phase (its sets, one method index) run and read: {points, states, seconds, initialized_s?}. live: what
    the phase is (kind, label, phase, blank), for `duettat view`."""
    k = ready_icl(stopped, keeper)
    out: dict = {"states": []}
    with icl.Client(host, port or icl.PORT, timeout_s=10.0) as c:
        state = c.ask("inst_getInstState").value
        if state == "Unknown":
            t_init = time.time()
            out.update(initialize(c, stopped))
            k = fresh_channel(t_init, time.time(), stopped, keeper)
            state = c.ask("inst_getInstState").value
        data = Path(k["channel"]["file"])
        if state != "Idle":
            raise RuntimeError(f"ICL's state is {state!r}, not 'Idle': another acquisition? nothing sent")
        lstate = lid_read(c)
        if lstate == "Open":
            raise RuntimeError("the sample lid is open: close it and send the request again (with the lid open, "
                               "room light reaches the detectors)")
        if lstate != "Closed":
            raise RuntimeError(f"could not read the sample lid state from ICL, twice (got {lstate!r}, not 'Closed'): "
                               "nothing started")
        for cmd in ["inst_acqReset", *[acq.command(s) for s in sets], "inst_checkAcq"]:
            r = c.ask(cmd)
            if not r.ok:
                raise RuntimeError(f"ICL refused {cmd.split()[0]}: " + "; ".join(r.errors or r.values))
        offset = data.stat().st_size if data.exists() else 0
        expected = sum(int(s.get("SCAN_COUNT") or 0) for s in sets)
        info = {**(live or {}), "file": str(data), "offset": offset, "expected": expected, "started": time.time(),
                "done": False}
        write_live(info)
        t0 = time.monotonic()
        r = c.ask("inst_acqStart")
        if not r.ok:
            raise RuntimeError("ICL refused inst_acqStart: " + "; ".join(r.errors or r.values))
        seen, continues, last = False, 0, None
        try:
            while True:
                if stopped():
                    raise Stopped("STOP")
                state = c.ask("inst_getInstState").value
                if state != last:
                    out["states"].append({"s": round(time.monotonic() - t0, 2), "state": state})
                    last = state
                low = (state or "").lower()
                if "running" in low or "busy" in low:
                    seen = True
                    lstate = lid_read(c)
                    if lstate == "Open":
                        raise Stopped("the sample lid was opened")
                    if lstate != "Closed":
                        raise RuntimeError(f"could not read the sample lid state from ICL during the scan, twice "
                                           f"(got {lstate!r}, not 'Closed')")
                if "prepped" in low or "stopped" in low:
                    if continues >= 3:
                        raise RuntimeError(f"ICL still {state!r} after {continues} inst_acqContinue")
                    r = c.ask("inst_acqContinue")
                    continues += 1
                    if not r.ok:
                        raise RuntimeError(f"ICL refused inst_acqContinue in {state!r}")
                elif state == "Idle" and (seen or continues):
                    break
                if time.monotonic() - t0 > timeout_s:
                    raise RuntimeError(f"ICL still {state!r} after {timeout_s:g} s")
                time.sleep(poll_s)
        except Stopped as ex:
            write_live({**info, "done": True, "stopped": str(ex)})
            out["stopped_state"] = _safe_stop(c, host, port or icl.PORT)
            raise Stopped(f"{ex}: ICL stopped ({out['stopped_state']})") from ex
        except Exception as ex:
            write_live({**info, "done": True, "stopped": f"{type(ex).__name__}: {ex}"})
            if isinstance(ex, icl.IclError):
                c.close()
            out["stopped_state"] = _safe_stop(None if isinstance(ex, icl.IclError) else c, host, port or icl.PORT)
            raise
    out["seconds"] = round(time.monotonic() - t0, 1)
    now = (keeper().get("channel") or {}).get("file")
    if now and Path(now) != data:
        raise RuntimeError("the session window took ICL's data channel again during the scan: its data are not whole;"
                           " send the request again")
    want_ccd = any(int(s.get("COL_CCD") or 0) for s in sets)
    dec = acquire.StreamDecoder(want_frames=want_ccd)
    pos, last_size = offset, -1
    step = min(0.15, max(0.01, tail_s / 2))
    deadline = time.monotonic() + max(tail_s * 4, step)
    quiet_until: float | None = None
    while True:                                     # the last packets after Idle (the session window appends them)
        cur_size = data.stat().st_size if data.exists() else 0
        if cur_size > pos:
            with open(data, "rb") as f:
                f.seek(pos)
                chunk = f.read()
            pos += len(chunk)
            dec.feed(chunk)
        pts = dec.points()
        ccd = dec.frames() if want_ccd else None
        if (len(pts) >= expected and all(p["nm"] is not None for p in pts)
                and (not want_ccd or (bool(ccd["nm"]) and len(ccd["frames"]) >= expected))):
            break
        now_t = time.monotonic()
        if cur_size != last_size:
            last_size = cur_size
            quiet_until = now_t + tail_s
        if now_t >= deadline or (quiet_until is not None and now_t >= quiet_until):
            break
        time.sleep(min(step, max(0.0, deadline - now_t)))
    write_live({**info, "done": True})
    if len(pts) != expected:
        raise RuntimeError(f"{len(pts)} points read from ICL's data channel, {expected} expected")
    if want_ccd:
        attach_ccd(out, pts, ccd)
    out["points"] = pts
    return out


def attach_ccd(out: dict, pts: list[dict], ccd: dict) -> None:
    """A fluorescence phase's CCD data: each point's counts per pixel (`ccd`, in the points' order) and the CCD's
    wavelengths (out["ccd_nm"])."""
    if not ccd["nm"] or len(ccd["frames"]) != len(pts):
        raise RuntimeError(f"{len(ccd['frames'])} CCD spectra read from ICL's data channel for {len(pts)} points"
                           f"{'' if ccd['nm'] else ', and no CCD wavelengths'}: send the request again")
    for p, fr in zip(pts, ccd["frames"]):
        p["ccd"] = fr
    out["ccd_nm"] = ccd["nm"]

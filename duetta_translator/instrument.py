"""instrument.py: the Duetta itself, through EzSpec's ICL, and a simulator behind the same verbs.

duettat talks to ICL, the "Instrument Control Server" EzSpec starts with its acquisition window (icl.exe, TCP 25000,
`icl.py`; planning.md section 1). ICL answers from any Windows session, SSH's included (TESTING.md R4), so `connect()`
is `local()`: no bridge in the desktop session. ICL lives only while EzSpec's acquisition window is open (R5): with
it closed, the Duetta is "not reachable", and the reason says what to open (Nicola 2026-12-16: duettat beside EzSpec
first; starting ICL itself later).

`measure()` runs one phase of an absorbance measurement (measure.py: ICL run alone, EzSpec closed, its data
channel held by the session window: iclhost.py; TESTING.md R6-R12). `status()` is ICL's state and `inst_status` (the
instrument's live state, under EzSpec's names: its "Current Status of Duetta" window, 2026-12-16), `snapshot()` adds `inst_configuration` (the parts' lists, the lamp's hours, firmware, the
CCD's coefficients) and ICL's error log.

`Simulated` answers the same verbs with what ICL answered at the PC (2026-12-16, after initializing), from a file:
every finding at the instrument becomes simulator behaviour and a test (GUIDE.md section 6).
"""
from __future__ import annotations

import time
import xml.etree.ElementTree as ET

from lab_translator import store

from . import config

class Stopped(Exception):
    """STOP arrived while the instrument acted."""


class Instrument:
    """The verbs duettat uses, each reading back what it did."""

    VOLATILE = ("time", "live.*", "pc.*", "configuration.ex_lamp.total_on_hours", "icl_parts.*")   # change by themselves: not compared
    #                                  when the runner compares the instrument before and after a request

    def status(self) -> dict:
        """The instrument now: whether it can be reached ({reachable, why}), and what `instrument` shows."""
        raise NotImplementedError

    def snapshot(self) -> dict:
        """Everything readable about the instrument, as its software shows it: every setting and state, read only.
        The runner reads it before a request and again after it, and reports what still differs (a side effect of
        the software's own stop: ftirt's open Collect window, the range a stopped alignment left at 5500); the admin's
        `diagnostics` kind returns it."""
        return self.status()

    def dialogs(self) -> list:
        """The software's open modal dialogs, by their titles ("Smart Accessory Change"): while one is open nothing
        that changes the instrument is sent (the runner refuses to start, the bridge refuses tier 1-2 verbs), since a
        command could go into the dialog. EzSpec's prompts ("Please insert sample.") are not seen through ICL."""
        return []

    def wait(self, seconds: float, stopped) -> dict:
        """The study kind `wait`: time passes, nothing is sent (between studies; STOP ends it)."""
        end = time.monotonic() + float(seconds)
        while time.monotonic() < end:
            if stopped():
                raise Stopped("STOP while waiting")
            time.sleep(min(0.1, max(0.0, end - time.monotonic())))
        return {"waited_s": float(seconds)}

    def measure(self, sets: list[dict], stopped, live: dict | None = None) -> dict:
        """One phase (acq.py's sets) run and read: {points: [{nm, ref_ua, abs_ua, ...}], seconds, states}. The
        Duetta moves, its shutters open: only for studies of GO_AHEAD_KINDS."""
        raise NotImplementedError

    def stop_now(self) -> None:
        """Stop what the instrument is doing at once (STOP), where it can."""

    def restore(self, before: dict) -> dict:
        """Put back the set-up a request changed (the request's last step, however it ended). before: the snapshot
        taken before the request. This version sets nothing: nothing to put back."""
        return {}


# The Duetta's state as ICL's inst_status gave it (2026-12-16 10:38, after initializing): the simulator's start.
SIM_START = {
    "state": "Idle", "acq_status": "Idle", "lamp": "On", "excitation_wavelength_nm": 350.0,
    "ex_filter_wheel_1": "Open", "ex_filter_wheel_2": "Open", "ex_shutter": "Closed", "em_shutter": "Closed",
    "excitation_band_pass_nm": 5.0, "sample_tray": "Standard Single Cuvette Holder (type 1)",
    "em_filter_wheel_1": "Open", "em_filter_wheel_2": "Open", "emission_band_pass_nm": 1.0, "lamp_door": "Closed",
    "lid": "Closed",
}
SIM_LIVE = {"ref_detector_ua": 0.0, "abs_detector_ua": 0.0, "ccd_temperature_c": 5.09}


class Simulated(Instrument):
    """The same verbs, answered from out/sim_instrument.json, in ICL's shapes: any computer, no instrument."""

    def _path(self):
        return config.out_dir() / "sim_instrument.json"

    def _state(self) -> dict:
        return {**SIM_START, **(store.read_json(self._path()) or {})}

    def _write(self, **changes) -> None:
        self._path().parent.mkdir(parents=True, exist_ok=True)
        store.write_json(self._path(), {**(store.read_json(self._path()) or {}), **changes})

    def status(self) -> dict:
        st = {k: v for k, v in self._state().items() if not k.startswith("sim_") and k != "dialogs"}
        return {"reachable": True, "why": "simulated", "simulated": True, "ready": st.get("state") == "Idle", **st,
                "live": dict(SIM_LIVE)}

    def snapshot(self) -> dict:
        return {**self.status(), "time": time.time()}

    def dialogs(self) -> list:
        return list(self._state().get("dialogs") or [])

    def wait(self, seconds: float, stopped) -> dict:
        try:
            return super().wait(seconds, stopped)
        except Stopped:
            leaves = self._state().get("sim_stop_leaves")
            if leaves:                            # what a stop changed besides (a test sets it: ftirt's open Collect)
                self._write(**leaves)
            raise


    def measure(self, sets: list[dict], stopped, live: dict | None = None) -> dict:
        """Points as an ICL phase gives them: the wavelengths the sets scan, detector values from a smooth lamp
        curve (R8's water: about 0.25-1.1 µA), the dark at 180 nm small; sim_measure_s: how long a phase lasts."""
        import math
        st = self._state()
        if st.get("lid") != "Closed":
            raise RuntimeError("the sample lid is open: close it and send the request again (with the lid open, "
                               "room light reaches the detectors)")
        pts, n = [], 0
        for s in sets:
            for i in range(int(s.get("SCAN_COUNT") or 0)):
                nm = float(s["EXC_MONO"]) - i * float(s.get("WL_STEP") or 1)
                lamp = 0.0 if nm < 200 else 0.25 + 0.85 * math.exp(-((nm - 470) / 160) ** 2)
                dark = nm < 200
                ref = 0.008 if dark else lamp
                ab = 0.007 if dark else lamp * (0.9 + 0.05 * math.sin(nm / 37)) * float(st.get("sim_transmission", 1))
                pts.append({"point": n, "nm": nm, "ref_ua": ref, "abs_ua": ab, "aux": -0.05, "ms": n * 90})
                n += 1
        end = time.monotonic() + float(st.get("sim_measure_s", 0.05))
        while time.monotonic() < end:
            if stopped():
                leaves = st.get("sim_stop_leaves")
                if leaves:
                    self._write(**leaves)
                raise Stopped("STOP: ICL stopped (simulated)")
            time.sleep(0.01)
        self._write(excitation_wavelength_nm=pts[-1]["nm"] if pts else st.get("excitation_wavelength_nm"))
        out = {"points": pts, "seconds": float(st.get("sim_measure_s", 0.05)), "states": []}
        if any(int(s.get("COL_CCD") or 0) for s in sets):
            out["ccd_nm"] = SIM_CCD_NM
            for p in pts:
                p["ccd"] = sim_ccd(p["nm"], float(st.get("sim_emission", 1)))
        from .measure import write_live
        write_live({**(live or {}), "points": pts, "expected": len(pts), "started": time.time(), "done": True,
                    **({"ccd_nm": SIM_CCD_NM} if "ccd_nm" in out else {})})
        return out


# The simulated CCD: ICL's wavelengths (its calibration at pixels 1-2048: F1), a dark of about 600 counts, the
# excitation's scatter at its own wavelength (saturated at 65535 near it) and a broad emission band near 590 nm
# excited best near 520 nm (the pink sample's shape, roughly; sim_emission scales it).
SIM_CCD_NM = [1120.83 - 0.328743 * p - 5.87034e-05 * p * p + 2.41194e-09 * p ** 3 for p in range(1, 2049)]


def sim_ccd(ex_nm: float, scale: float = 1.0) -> list[float]:
    import math
    if ex_nm < 200:
        return [600.0] * len(SIM_CCD_NM)
    band = 25000.0 * scale * math.exp(-((ex_nm - 520) / 70) ** 2)
    out = []
    for w in SIM_CCD_NM:
        v = 600.0 + 200000.0 * math.exp(-((w - ex_nm) / 2.5) ** 2)
        if w > ex_nm + 10:
            v += band * math.exp(-((w - 590) / 30) ** 2)
        out.append(min(65535.0, round(v)))
    return out


HOLDERS = {"1": "Standard Single Cuvette Holder", "3": "universal tray"}   # plate_type: EzSpec's name (screen,
#                                                                         2026-12-16), the -UNI tray (the slide runs)
NOT_OPEN = ("ICL does not answer on 127.0.0.1:25000: neither EzSpec's acquisition window nor duettat's session window "
            "runs it now. At the PC: the session window (Start > duettat > duettat session; it starts ICL for duettat "
            "within seconds when EzSpec is closed), or open EzSpec and click EZ (ICL starts with it)")


def _xml(values: list[str]) -> dict:
    """ICL's XML answer (inst_status, inst_configuration) as {part: {attribute: value}}, the uid dropped."""
    text = "\n".join(values)
    root = ET.fromstring(text[text.index("<instrument"):] if "<instrument" in text else text)
    out = {"instrument": {k: v for k, v in root.attrib.items() if k != "uid"}}
    for e in root:
        out[e.tag] = {k: v.strip() for k, v in e.attrib.items() if k != "uid"}
    return out


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return x


def _holder(part: dict) -> str | None:
    if not part:
        return None
    t = part.get("plate_type")
    return f"{HOLDERS.get(t, 'holder')} (type {t})"


class Duetta(Instrument):
    """The Duetta through EzSpec's ICL (icl.Client), read only. Each call its own short connection (ICL takes
    several clients; EzSpec's stays)."""

    def __init__(self, host: str = "127.0.0.1", port: int | None = None, timeout_s: float = 10.0):
        self.host, self.port, self.timeout_s = host, port, timeout_s

    def _client(self):
        from . import icl
        return icl.Client(self.host, self.port or icl.PORT, self.timeout_s)

    def _ask(self, *commands: str) -> dict:
        with self._client() as c:
            return {cmd: c.ask(cmd) for cmd in commands}

    def status(self) -> dict:
        """The reading, under EzSpec's names only: ICL's own part names (its "polarizers", EzSpec's filter wheels 2)
        stay out of it, since a chat reports what it is given (C3, 2026-12-16: "polarizer open" beside the wheels)."""
        return self._status()[0]

    def _status_on(self, c) -> tuple[dict, dict]:
        """(the reading, ICL's inst_status parts: for diagnostics) over an open icl.Client."""
        state = c.ask("inst_getInstState").value
        if state in ("Initializing", "Unknown", None):     # inst_status refused while initializing (-127)
            why = (f"ICL's state is {state!r}: the Duetta is initializing; wait for 'Idle'" if state == "Initializing"
                   else f"ICL's state is {state!r}: the Duetta is not initialized (an ICL just started: EzSpec's "
                        "EZ initializes it, or duettat's first measurement, under its go-ahead)")
            return {"reachable": True, "ready": False, "state": state, "why": why}, {}
        st = c.ask("inst_status")
        if not st.ok:
            return {"reachable": True, "ready": False, "state": state,
                    "why": "ICL's inst_status: " + "; ".join(st.errors or st.values) + f" (code {st.code})"}, {}
        try:
            parts = _xml(st.values)
        except (ET.ParseError, ValueError) as ex:
            return {"reachable": True, "ready": False, "state": state,
                    "why": f"ICL's inst_status was not valid XML: {ex}"}, {}
        g = lambda part, attr="position": (parts.get(part) or {}).get(attr)            # noqa: E731
        # EzSpec's names (its "Current Status of Duetta", 2026-12-16 11:49): ICL's ex_polarizer is EzSpec's
        # "Ex. Filter Wheel2", em_polarizer_1 its "Em.Filter Wheel2"; band passes in nm, the detectors in µA
        return {"reachable": True, "ready": state == "Idle", "state": state,
                "why": None if state == "Idle" else f"ICL's state is {state!r}: busy with an acquisition (a duettat "
                                                   "request's or EzSpec's)",
                "acq_status": g("instrument", "acqStatus"), "lamp": g("ex_lamp"),
                "excitation_wavelength_nm": _f(g("ex_monochromator")), "ex_filter_wheel_1": g("ex_filterwheel"),
                "ex_filter_wheel_2": g("ex_polarizer"), "ex_shutter": g("ex_shutter"), "em_shutter": g("em_shutter_1"),
                "excitation_band_pass_nm": _f(g("ex_bandwidth")), "sample_tray": _holder(parts.get("sample_plate")),
                "em_filter_wheel_1": g("em_filterwheel_1"), "em_filter_wheel_2": g("em_polarizer_1"),
                "emission_band_pass_nm": _f(g("em_bandwidth_1")), "lamp_door": g("ex_lamp", "door"),
                "lid": g("sample_lid", "lidState"),
                "live": {"ref_detector_ua": _f(g("ref")), "abs_detector_ua": _f(g("abs")),
                         "ccd_temperature_c": _f(g("ccd", "temperature"))}}, parts

    def _status(self) -> tuple[dict, dict]:
        """(the reading, ICL's inst_status parts: for diagnostics)."""
        from . import icl
        try:
            with self._client() as c:
                return self._status_on(c)
        except icl.IclError as ex:
            c = ex.__cause__ or ex                              # the system's words once (C4: said twice before)
            return {"reachable": False, "ready": False, "why": f"{NOT_OPEN}. ({type(c).__name__}: {c})"}, {}

    def snapshot(self) -> dict:
        from . import icl
        try:
            with self._client() as c:
                st, parts = self._status_on(c)
                out = {**st, "time": time.time()}
                if parts:
                    out["icl_parts"] = parts                    # ICL's own names, for diagnostics only
                if st.get("state") in ("Initializing", "Unknown", None):
                    return out
                try:
                    r = {cmd: c.ask(cmd) for cmd in ("inst_configuration", "inst_getErrorLog", "get node_version",
                                                     "get inst_osXovers[0]", "get inst_osXovers[1]")}
                except icl.IclError as ex:
                    return {**out, "errors": [str(ex)]}
        except icl.IclError as ex:
            cause = ex.__cause__ or ex
            from . import discovery
            return {"reachable": False, "ready": False, "why": f"{NOT_OPEN}. ({type(cause).__name__}: {cause})",
                    "time": time.time(), "pc": discovery.inventory()}
        cfg = r["inst_configuration"]
        if cfg.ok:
            try:
                out["configuration"] = _xml(cfg.values)
            except (ET.ParseError, ValueError) as ex:
                out["configuration"] = {"error": f"ICL's inst_configuration was not valid XML: {ex}"}
        else:
            out["configuration"] = {"errors": cfg.errors, "code": cfg.code}
        out["error_log"] = r["inst_getErrorLog"].values
        out["icl_version"] = r["get node_version"].value
        out["order_sorting_crossovers_nm"] = [_f(r["get inst_osXovers[0]"].value), _f(r["get inst_osXovers[1]"].value)]
        return out


def _measure(self, sets: list[dict], stopped, live: dict | None = None) -> dict:
    from . import measure
    return measure.run_phase(sets, stopped, live=live)


Duetta.measure = _measure                       # measure.py: ICL's acquisition, the session window's data channel


def local() -> Instrument:
    """The instrument as this process reaches it directly: the Duetta through ICL, or the simulator."""
    if config.simulated():
        return Simulated()
    return Duetta()


def close() -> None:
    """Release what local() holds, once the bridge stopped (labt's Host calls it): a one-client API's connection
    (instront: Bluehill's). duettat keeps no connection to ICL between calls: nothing to close."""


def connect() -> Instrument:
    """The instrument for the CLI, the MCP server and the runner: `local()`, since ICL answers from any session
    (TESTING.md R4)."""
    return local()

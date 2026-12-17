"""session.py: `duettat session`, the session window at the PC (Start > duettat > duettat session, or at log-in).

The bridge (bridge.py) runs in this window, in the desktop session where EzSpec runs (labt's bridge.Host;
dsxt's and ftirt's sessions are the model): a person at the PC sees in one place the bridge (idle, or the verb it
is answering), the Duetta now (`Panel.rows`), the request with its go-ahead question (Yes / No) and STOP, the last
steps, End session (a running request is stopped and puts the set-up back first, then the bridge stops) and Always on
top. One at a time: a second `duettat session` brings the first to the front. `duettat bridge start` over SSH
opens it, minimized, in the account's desktop; the setup's request to end closes it cleanly.

On a facility PC `duettat session` is labt's facility window instead (facility_session.py: pairing, the line and
its QR code), which hosts the same bridge and shows the same `Panel`. Logging off ends the session and its bridge, as
it ends EzSpec: lock the screen or disconnect instead. `duettat bridge` (a console) stays, for tests.
"""
from __future__ import annotations

from lab_translator import goahead
from lab_translator import requests as R
from lab_translator.lock import InstrumentLock

from . import __version__, api, config

WHERE = "the session window at the PC"


def holder() -> dict | None:
    return InstrumentLock(config.lock_path()).holder()


def as_of_note(hb: dict) -> str:
    """How old the shown values are, when the bridge has not read them since its verb began (instront C3: frozen
    values looked live during a request). Empty when they are current."""
    import time as _t
    inst = hb.get("instrument") or {}
    as_of, since = inst.get("as_of"), hb.get("since")
    if hb.get("state") == "busy" and since and (not as_of or as_of < since):
        when = _t.strftime("%H:%M:%S", _t.localtime(as_of)) if as_of else "never"
        return f"as of {when}: not read while the bridge answers {hb.get('verb')}"
    return ""


class Panel:
    """What the session windows (labt.sessionui: single mode and the facility's) show of duettat: view, stop,
    answer, close."""

    def rows(self) -> list:
        """the Duetta now, as [label, text] rows, from the bridge's heartbeat: its `instrument` is what bridge.info
        found. **Never a call to the instrument here** (nor a verb, nor the network): view() runs on the window's
        thread every second, in the process that also serves the bridge; ftirt 2026.12.11.48 asked OMNIC from here and
        slowed the whole desktop, and a verb would wait behind a running one. The Duetta's state comes from the
        bridge's watcher (bridge.watch: ICL's status every few seconds)."""
        from lab_translator.bridge import Client
        c = Client("duettat", config.bridge_dir())
        hb = c.heartbeat()
        if not c.alive(hb)[0]:
            return [["the Duetta", "not known: the bridge is not running"]]
        inst = hb.get("instrument") or {}
        if inst.get("reachable"):
            rows = [["the Duetta", "reachable" + (f" ({inst['why']})" if inst.get("why") else "")]]
        else:
            rows = [["the Duetta", ("not reachable: " if inst.get("reachable") is False else "not checked: ")
                     + str(inst.get("why") or "")]]
        note = as_of_note(hb)
        if note:
            rows[0][1] += f" ({note})"
        for label, key in (("ICL", "state"), ("Lamp", "lamp"), ("Sample lid", "lid"), ("Sample Tray", "sample_tray"),
                           ("Excitation wavelength", "excitation_wavelength_nm")):    # EzSpec's names
            if inst.get(key) not in (None, ""):
                rows.append([label, f"{inst[key]:g} nm" if key.endswith("_nm") and isinstance(inst[key], float)
                             else str(inst[key])])
        k = inst.get("keeper") or {}
        if k:
            ch = k.get("channel") or {}
            who = ("EzSpec's" if k.get("ezspec") else "started by duettat" if k.get("started_by_duettat")
                   else "running")
            note = k.get("note") if k.get("note") and k.get("note") != f"ICL {who}" else ""
            rows.append(["ICL for measuring", f"{who}; data channel {'held' if ch.get('alive') else 'not held'}"
                         + (f" ({note})" if note else "")])
        t = (inst.get("live") or {}).get("ccd_temperature_c")
        if isinstance(t, (int, float)):
            rows.append(["CCD", f"{t:g} °C"])
        for d in inst.get("dialogs") or []:          # nothing that changes the instrument runs while one is open
            rows.append(["EzSpec shows", f"{d!r}: close it to go on"])
        return rows

    def view(self) -> dict:
        """What both windows show, every second, on their thread: files only (labt.sessionui: never wait)."""
        out = {"rows": self.rows(), "warnings": [], "request": {}}
        h = holder()
        f = api.STORE.find(h["request"]) if h and h.get("request") else None
        if f:
            st, q = R.state(f), goahead.pending(f)
            if st.get("state") not in R.FINISHED:
                parts = [str(x) for x in (st.get("state"), st.get("stage"), st.get("study")) if x]
                line = ", ".join(dict.fromkeys(parts))      # "running, running" said once (instront)
                out["request"] = {"request": h["request"], "question": (q or {}).get("text") or "",
                                  "line": f"{h['request']} ({h.get('user') or '?'}): {line}",
                                  "can_answer": bool(q), "can_stop": True}
        return out

    def stop(self, request: str) -> None:
        api.cancel(request, by=WHERE)

    def answer(self, request: str, yes: bool) -> None:
        f = api.STORE.find(request)
        q = goahead.pending(f) if f else None
        if q:
            goahead.answer(f, q["id"], "yes" if yes else "no", "window")

    def close(self) -> None:
        pass


def main(minimized: bool = False, close_after: float | None = None) -> int:
    from lab_translator import sessionui
    from . import bridge
    from .runner import LIFE
    if config.facility_active():                # a facility PC: labt's window (pairing), hosting the same bridge
        from . import facility_session
        return facility_session.main(minimized=minimized, close_after=close_after)
    return sessionui.single_main(bridge.host(), Panel(), "duettat", "the Duetta", __version__, lifecycle=LIFE,
                                 minimized=minimized, close_after=close_after, sim=config.simulated())

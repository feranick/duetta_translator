"""bridge.py: duettat's desktop-session bridge (labt's `lab_translator.bridge`), and how the rest of duettat calls it.

Some instrument software answers only in the desktop session where it runs (UI Automation, DDE, an API that attaches
to the running program): not over SSH, not from a service. Then one process in that session, the bridge, does the
instrument's verbs, and everything else (duettat's CLI, the MCP server, the runner, over SSH too) asks it through
files in its folder (config.bridge_dir()). GUIDE.md, "Finding the control surface". It runs in the session window
(session.py: `host()`), so a person at the PC sees it with the request and STOP, and ending the session ends it.

  duettat session                      the session window with the bridge (Start > duettat > duettat session)
  duettat bridge start | at-logon      the session window opened, minimized, in this account's desktop from
                                     anywhere, SSH too (a scheduled task, "duettat session") | at each of its log-ins
  duettat bridge stop                  the task removed (End session closes an open window)
  duettat bridge status | ping         its heartbeat | one round trip through it
  duettat bridge [--sim]               the bridge alone, in this console: tests and diagnosis

It serves `ping` (a round trip, nothing touched), `status` and `snapshot` (read in the bridge's session, from
`instrument.local()`: never `connect()`, which in a bridge translator is this bridge) from the first day, on the
simulator too, so the installer, the start from SSH and the round trip are tried
before the instrument's own verbs exist. TEMPLATE: when the probes show the instrument's software answers only in its
desktop session, add its verbs to `verbs()` (tier 0 reads, 1 sets, 2 moves; an allowance each) and have
`instrument.py`'s real `Instrument` call them through `Link`; `info()` says how the instrument is, for the heartbeat
(cheap: never a verb). When the probes work over SSH too (an SDK like phnt's), the bridge is not needed: remove this
file, the bridge's rows of the session windows, its CLI command, and its tests (the session window stays: the
request, STOP and the go-ahead at the PC).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from . import __version__, config

TASK = "duettat session"
START_HINT = ("open the session window at the PC, in the account where EzSpec runs (Start > duettat > "
              "duettat session), or from SSH with `duettat bridge start` while that account is logged on")


def verbs() -> dict:
    """What the bridge does. TEMPLATE: the instrument's own verbs join here."""
    from lab_translator import bridge
    from . import instrument

    def ping(ctx):
        return {"pong": time.time(), "version": __version__, "mode": config.mode()}

    def status(ctx):
        st = instrument.local().status()                # local: connect() would call this bridge (instront)
        ctx.publish(st)                                 # the session window has it at once
        return st

    def snapshot(ctx):
        return {"snapshot": instrument.local().snapshot(), "dialogs": instrument.local().dialogs()}

    return {"ping": bridge.Verb(ping, 5, tier=0, doc="a round trip: nothing touched"),
            "status": bridge.Verb(status, 30, tier=0, doc="the instrument now, read in this session"),
            "snapshot": bridge.Verb(snapshot, 60, tier=0, doc="everything readable, and the software's dialogs")}


def dialogs() -> list:
    """The software's open dialogs, for the bridge's refusal of tier 1-2 verbs (labt) and the heartbeat."""
    from . import instrument
    try:
        return instrument.local().dialogs()
    except (RuntimeError, NotImplementedError):          # not connected yet (TEMPLATE): nothing to refuse for
        return []


WATCH_S = 5.0                   # how often the watcher reads the instrument while the bridge is idle


def watch() -> dict:
    """What the session window shows of the instrument, read every WATCH_S by labt's watcher on its own thread,
    only while no verb runs (instront's Watch): the Duetta's state through ICL (instrument.Duetta.status)."""
    from . import instrument
    if not config.simulated():
        from .iclhost import KEEPER
        k = KEEPER.tick()                   # ICL kept for measuring: started when EzSpec is closed, its data held
        st = instrument.local().status()
        st["keeper"] = {x: k.get(x) for x in ("note", "ezspec", "started_by_duettat", "channel")}
        return st
    return instrument.local().status()


def _end() -> None:
    """The session window ends: the data channel let go (ICL stays: it outlives a client closed after Idle, R10),
    then what local() held."""
    from . import instrument
    if not config.simulated():
        from .iclhost import KEEPER
        KEEPER.close()
    instrument.close()


def info() -> dict:
    """How the instrument is, for the heartbeat every few seconds; the session window shows it (session.Panel.rows,
    which never calls the instrument itself). Never a verb: it would wait behind a running one and leave the heartbeat
    stale."""
    if config.simulated():
        return {"reachable": True, "why": "simulated", "dialogs": dialogs()}
    return {"dialogs": dialogs()}         # the watcher's reading (watch(): ICL's status every WATCH_S) says the rest


def make(sim: bool | None = None, kind: str = "console"):
    from lab_translator import bridge
    if sim:
        import os
        os.environ["DUETTAT_MODE"] = "sim"
    folder = config.bridge_dir()
    return bridge.Bridge("duettat", verbs(), folder, version=__version__, info=info, dialogs=dialogs,
                         watch=watch, every_s=WATCH_S, mode="sim" if config.simulated() else "instrument", kind=kind)


def host():
    """The bridge as the session window hosts it (labt's bridge.Host): ending waits for a running request."""
    from lab_translator import bridge
    from lab_translator.lock import InstrumentLock
    from . import instrument
    return bridge.Host(make(kind="session"), holding=lambda: InstrumentLock(config.lock_path()).holder(),
                       on_end=_end)                      # the data channel and what local() held, once it stopped


def serve(sim: bool | None = None, out=print) -> int:
    """`duettat bridge`: serve in this process until Ctrl+C, or the setup's request to end (a running request first
    finishes putting the set-up back: labt's end_when_free)."""
    from lab_translator import bridge
    from lab_translator.lock import InstrumentLock
    from .runner import LIFE
    b = make(sim)
    return bridge.main_serve(b, lifecycle=LIFE, holding=lambda: InstrumentLock(config.lock_path()).holder(),
                             out=out, start_hint="")


def command() -> tuple[str, str]:
    """The session window's command for a scheduled task: pythonw beside this Python (no console) if there is one."""
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe), "-m duetta_translator.cli session --minimized"


class Link:
    """The bridge's verbs from anywhere (any session, over SSH), through its folder."""

    def __init__(self, folder: Path | None = None):
        from lab_translator import bridge
        self.client = bridge.Client("duettat", folder or config.bridge_dir(), start_hint=START_HINT)

    def call(self, verb: str, args: dict | None = None, timeout_s: float = 30.0) -> dict:
        """The verb's result; labt's BridgeError when the bridge is not running, too slow, or answers an error."""
        return self.client.call(verb, args or {}, timeout_s=timeout_s, late_s=10)

    def heartbeat(self) -> dict:
        hb = self.client.heartbeat()
        ok, why = self.client.alive(hb)
        return {"alive": ok, "why": why, **{k: hb.get(k) for k in ("version", "mode", "pid", "state", "verb",
                                                                   "age_s", "instrument")}}

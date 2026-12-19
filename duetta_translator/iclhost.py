"""iclhost.py: ICL kept by the session window, for measuring without EzSpec (option 2; planning.md, Nicola 2026-12-16).

The session window (its bridge's watcher, every few seconds, in the desktop session) calls `KEEPER.tick()`:

- EzSpec open (`launcher.exe` or `developermode.exe`): EzSpec drives its own ICL and ends any other (R12), so the
  keeper lets go of the data channel and starts nothing. Readings still work through EzSpec's ICL.
- EzSpec closed and no ICL answering on 25000: the keeper starts `icl.exe` from EzSpec's folder, with no window
  (text selected in its console froze it: R9's evening, QuickEdit).
- ICL answering and EzSpec closed: the keeper holds ICL's binary channel (25001), the one client it takes, for ICL's
  whole life, and appends every byte it receives to a file (`binary_<time>.bin`); a measurement (any process: the
  runner) notes the file's size before it starts and reads what came after (`instrument.Duetta.measure`). ICL
  closed when its client vanished while stopping (R9) and outlived one closed after Idle (R10): one long-lived client.

What it holds is in `keeper.json` (ICL's folder in DUETTAT_HOME), rewritten at every tick, read by the runner and
the session window. Nothing here sends a command to ICL beyond `inst_getInstState` (to see it answers).
"""
from __future__ import annotations

import glob
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from lab_translator import store

from . import config, icl

FRESH_S = 20.0                  # keeper.json older than this: the session window is not keeping ICL
CREATE_NO_WINDOW = 0x08000000


def folder() -> Path:
    return config.home() / "icl"


def state_path() -> Path:
    return folder() / "keeper.json"


def live_path() -> Path:
    return folder() / "live.json"


def read_state() -> dict:
    """keeper.json, with `fresh` (written within FRESH_S: a session window keeps ICL now)."""
    st = store.read_json(state_path()) or {}
    st["fresh"] = bool(st.get("updated")) and time.time() - float(st["updated"]) <= FRESH_S
    return st


def find_exe() -> str | None:
    """EzSpec's icl.exe (DUETTAT_ICL_EXE, else under Program Files: C:\\Program Files\\HORIBA Scientific\\EzSpec)."""
    env = config.icl_exe()
    if env and Path(env).is_file():
        return env
    roots = [r for r in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), r"C:\Program Files") if r]
    for root in roots:
        direct = Path(root) / "HORIBA Scientific" / "EzSpec" / "icl.exe"
        if direct.is_file():
            return str(direct)
    for root in roots:
        for hit in glob.glob(str(Path(root) / "HORIBA*" / "**" / "icl.exe"), recursive=True):
            if Path(hit).is_file():
                return hit
    return None


def ezspec_running() -> list[str]:
    import psutil
    out = set()
    for p in psutil.process_iter(["name"]):
        name = p.info.get("name") or ""
        if name.lower() in icl.EZSPEC_PROGRAMS:
            out.add(name)
    return sorted(out)


def icl_answers(timeout_s: float = 3.0) -> str | None:
    """ICL's state, or None when nothing answers on 25000."""
    try:
        with icl.Client(timeout_s=timeout_s) as c:
            return c.ask("inst_getInstState").value
    except icl.IclError:
        return None


KEEP_FILES = 5                  # the records kept: a measurement reads only the current one


def _prune(keep: int = KEEP_FILES) -> None:
    """The oldest records removed, the newest `keep` - 1 kept (a new one is about to begin): ICL also sends its log
    lines on the channel, so a record grows while ICL runs."""
    for p in sorted(folder().glob("binary_*.bin"))[:-(keep - 1) or None]:
        try:
            p.unlink()
        except OSError:
            pass


def _unique_path(directory: Path, stem: str, suffix: str) -> Path:
    """`directory / (stem + suffix)`, or with `_02`, `_03`, ... when that file already exists (same-second reconnects)."""
    p = directory / f"{stem}{suffix}"
    if not p.exists():
        return p
    n = 2
    while (p := directory / f"{stem}_{n:02d}{suffix}").exists():
        n += 1
    return p


class _Channel:
    """ICL's binary channel, held: every byte appended to `path` as it comes (a thread)."""

    def __init__(self, path: Path, port: int = icl.BINARY_PORT):
        self.path = path
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.sock.settimeout(0.5)
        self.error: str | None = None
        self.bytes = 0
        self.since = time.time()
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name="duettat-icl-binary")
        self.thread.start()

    def _run(self):
        try:
            with open(self.path, "ab") as f:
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
                    f.write(b)
                    f.flush()
                    self.bytes += len(b)
        finally:
            try:
                self.sock.close()
            except OSError:
                pass

    @property
    def alive(self) -> bool:
        return self.thread.is_alive()

    def close(self):
        self._stop.set()
        self.thread.join(timeout=2)
        try:
            self.sock.close()
        except OSError:
            pass


class Keeper:
    """The session window's ICL: started when EzSpec is closed, its binary channel held and recorded."""

    def __init__(self, start=None, answers=icl_answers, ezspec=ezspec_running, port: int = icl.BINARY_PORT):
        self.channel: _Channel | None = None
        self.proc = None
        self.started_at: float | None = None
        self.note = ""
        self._start = start or self._start_icl
        self._answers, self._ezspec, self._port = answers, ezspec, port
        self._lock = threading.Lock()

    def _start_icl(self):
        exe = find_exe()
        if not exe:
            raise RuntimeError("EzSpec's icl.exe was not found (set DUETTAT_ICL_EXE to its path)")
        flags = CREATE_NO_WINDOW if sys.platform == "win32" else 0
        return subprocess.Popen([exe], cwd=str(Path(exe).parent), creationflags=flags,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def tick(self) -> dict:
        """One look (the watcher's, every few seconds); keeper.json rewritten. Never raises: its note says."""
        with self._lock:
            try:
                self._tick()
            except Exception as ex:  # noqa: BLE001  (the watcher goes on; the note says what failed)
                self.note = f"{type(ex).__name__}: {ex}"[:300]
            return self._write()

    def _tick(self):
        ez = self._ezspec()
        if ez:
            self._drop("EzSpec is open: it drives its own ICL")
            self.note, self.ezspec = f"EzSpec is open ({', '.join(ez)}): its own ICL", ez
            return
        self.ezspec = []
        state = self._answers()
        if state is None:
            self._drop("ICL does not answer")
            if self.proc is not None and self.proc.poll() is None and time.monotonic() - (self.started_at or 0) < 30:
                self.note = "ICL starting"
                return
            self.proc = self._start()
            self.started_at = time.monotonic()
            self.note = "starting ICL"
            return
        self.state = state
        if self.channel is None or not self.channel.alive:
            was_dead = self.channel is not None
            lost = (self.channel.error or "closed") if was_dead else None
            if was_dead:
                self.channel.close()
            folder().mkdir(parents=True, exist_ok=True)
            _prune()
            path = _unique_path(folder(), time.strftime("binary_%Y%m%d_%H%M%S"), ".bin")
            self.channel = _Channel(path, self._port)
            self.note = f"data channel lost ({lost}): taken again" if was_dead else ""
        else:
            self.note = ""

    def _drop(self, why: str):
        if self.channel is not None:
            self.channel.close()
            self.channel = None

    def _write(self, updated: float | None = None) -> dict:
        ch = self.channel
        st = {"updated": time.time() if updated is None else updated, "pid": os.getpid(), "note": self.note,
              "ezspec": getattr(self, "ezspec", []), "icl_state": getattr(self, "state", None),
              "started_by_duettat": self.proc is not None and self.proc.poll() is None,
              "icl_pid": getattr(self.proc, "pid", None),
              "channel": ({"file": str(ch.path), "bytes": ch.bytes, "alive": ch.alive, "error": ch.error,
                           "since": ch.since}
                          if ch is not None else None)}
        try:
            folder().mkdir(parents=True, exist_ok=True)
            store.write_json(state_path(), st)
        except OSError:
            pass
        return st

    def close(self):
        """The session window ends: the data channel let go (ICL itself stays: R10, it outlives a closed client)."""
        with self._lock:
            self._drop("the session window ended")
            self._write(updated=0)


KEEPER = Keeper()

"""icl.py: a client of EzSpec's ICL (icl.exe, HORIBA's "Instrument Control Server"), over TCP, in its own text lines.

What ICL said at the PC (2026-12-15, EzSpec 1.4.3.1 offline, `duettat probe`; planning.md section 1):

    connect          -> "\r\nRemote Command Interface server: (ICL)\r\r\n\ncmd: "
    inst_isConnected -> "\r\n0\r\n0\r\ncmd: "                          a value, then the return code
    inst_getInstState-> "\r\nUnknown\r\n0\r\ncmd: "
    inst_status      -> "\r\n\r\n[E]: instrument_abstraction::_getInstConfigOrStatus - instrument not initialized!\r\n-102\r\ncmd: "
    lmb_lampStatus   -> "\r\n0\r\n0\r\n[E]: LMB not open!\r\n-203\r\ncmd: "

So: a command is one line (CR LF ends it; ICL trims what it reads); ICL answers with lines and ends with its prompt
"cmd: "; the last line before the prompt is the return code (0: done; negative: ICL's error number), lines
"[E]: ..." are its errors in its own words, and the rest are the values. `Reply` keeps all of it, `raw` included, so
nothing ICL said is lost to the parsing.

ICL listens on every interface (0.0.0.0 and ::, ports 25000 and 25001) and takes several clients: EzSpec's and this
one at once. This module only talks; what may be sent is decided by its callers (discovery.READ_ONLY for the probe).
"""
from __future__ import annotations

import re
import socket
import time
from dataclasses import dataclass, field

PORT = 25000
# ICL's binary channel: one client only, a new connection takes it from the one before (icl.exe's
# binaryChannel::incomingConnection; planning.md "The data path"): duettat never connects to it beside EzSpec.
BINARY_PORT = 25001
PROMPT = "cmd: "
_LEVEL = re.compile(r"^\[([A-Z])\]:\s*(.*)$")


class IclError(Exception):
    """ICL could not be reached or did not answer as ICL does."""


@dataclass
class Reply:
    command: str
    values: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)       # ICL's "[E]: ..." lines, its own words
    notes: list[str] = field(default_factory=list)        # other "[X]: ..." lines (warnings, info), as they came
    code: int | None = None                               # the last line, ICL's return code; None if there was none
    raw: str = ""

    @property
    def ok(self) -> bool:
        return self.code == 0 and not self.errors

    @property
    def value(self) -> str | None:
        return self.values[0] if self.values else None

    def said(self) -> dict:
        return {"ok": self.ok, "code": self.code, "values": self.values, "errors": self.errors,
                **({"notes": self.notes} if self.notes else {})}


def parse(command: str, raw: str) -> Reply:
    """ICL's answer (up to, without, its prompt) as a Reply."""
    lines = [ln.strip() for ln in re.split(r"\r\n|\r|\n", raw)]
    lines = [ln for ln in lines if ln]
    r = Reply(command=command, raw=raw)
    if lines and re.fullmatch(r"-?\d+", lines[-1]):
        r.code = int(lines.pop())
    elif command.startswith(("get ", "put ")):
        # the parameter interface prints its code in the middle: "get help | <param_name>", "0", then the list
        # (`get help` at the PC, 2026-12-15): the first bare number is the code, text on both sides values
        for i, ln in enumerate(lines):
            if re.fullmatch(r"-?\d+", ln):
                r.code = int(lines.pop(i))
                break
    for ln in lines:
        m = _LEVEL.match(ln)
        if m and m.group(1) == "E":
            r.errors.append(m.group(2))
        elif ln.startswith("Error:"):                     # the command parser's own: "Error: Unknown command" (-501)
            r.errors.append(ln[len("Error:"):].strip())
        elif m:
            r.notes.append(ln)
        else:
            r.values.append(ln)
    return r


class Client:
    """One connection to ICL: `with Client() as c: c.ask("inst_getInstState")`."""

    def __init__(self, host: str = "127.0.0.1", port: int = PORT, timeout_s: float = 5.0):
        if int(port) == BINARY_PORT:
            raise IclError(f"port {BINARY_PORT} is ICL's binary channel, one client only: connecting takes EzSpec's "
                           "data channel away. duettat's commands go to ICL's command channel, 25000.")
        self.host, self.port, self.timeout_s = host, port, timeout_s
        self.sock: socket.socket | None = None
        self.hello = ""

    def __enter__(self) -> "Client":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def open(self) -> str:
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout_s)
        except OSError as ex:
            raise IclError(f"ICL at {self.host}:{self.port} did not answer ({type(ex).__name__}: {ex}): "
                           "EzSpec starts it on entering its acquisition interface") from ex
        self.hello = self._until_prompt()
        return self.hello

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def ask(self, command: str, timeout_s: float | None = None) -> Reply:
        """Send one command line and return ICL's reply."""
        if self.sock is None:
            raise IclError("not connected to ICL")
        if any(c in command for c in "\r\n"):
            raise ValueError("one command, one line")
        try:
            self.sock.sendall((command + "\r\n").encode("ascii"))
        except OSError as ex:
            raise IclError(f"sending {command!r} to ICL failed: {ex}") from ex
        return parse(command, self._until_prompt(timeout_s))

    def _until_prompt(self, timeout_s: float | None = None) -> str:
        deadline = time.monotonic() + (timeout_s or self.timeout_s)
        buf = b""
        while not buf.endswith(PROMPT.encode()):
            left = deadline - time.monotonic()
            if left <= 0:
                raise IclError(f"ICL did not finish its answer within {timeout_s or self.timeout_s} s "
                               f"(so far: {buf.decode('utf-8', 'replace')[-200:]!r})")
            self.sock.settimeout(left)
            try:
                b = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError as ex:
                raise IclError(f"ICL's connection broke: {ex}") from ex
            if not b:
                raise IclError("ICL closed the connection")
            buf += b
        return buf.decode("utf-8", "replace")[: -len(PROMPT)]


def parameter_names(help_reply: Reply) -> list[str]:
    """The names `get help` lists, a vector's written out: "spg_fitParams[0]...spg_fitParams[4]" is five names."""
    names, on = [], False
    for v in help_reply.values:
        if v.startswith("where <param_name> is one of"):
            on = True
            continue
        if not on:
            continue
        m = re.fullmatch(r"(\w+)\[(\d+)\]\.\.\.\1\[(\d+)\]", v)
        if m:
            names += [f"{m.group(1)}[{i}]" for i in range(int(m.group(2)), int(m.group(3)) + 1)]
        elif re.fullmatch(r"\w+", v):
            names.append(v)
    return names


# What `duettat icl` may send (planning.md section 1): ICL's read-only queries, any parameter read, and ICL's own
# command logging on or off (Nicola, 2026-12-15). Nothing that sets, moves, lights, heats or starts.
READ_QUERIES = ("inst_isConnected", "inst_getHdwInitState", "inst_getInstState", "inst_status", "inst_configuration",
                "inst_busyFlags", "inst_getErrorLog", "lmb_lampStatus", "get help")
_GET = re.compile(r"get \w+(\[\d+\])?")
_LOG = re.compile(r"set log_commands [01]")      # ICL's setter is `set` (ibl.dll: "set inst_forceLmbV %1"); `put`: -501
# Loading and checking acquisition sets moves nothing (ICL's help: inst_checkAcq "Have LMB check acquisition setup";
# motors move at inst_acqPrep, "Prepare/initialize for acquisition", and inst_acqStart): Nicola, 2026-12-16.
SET_UP = ("inst_acqReset",)
_APPEND = re.compile(r"inst_appendAcqSet (\d+,[A-Za-z0-9.\-]+,)+")
_CHECK = re.compile(r"inst_checkAcq( \d+)?")


def refusal(command: str) -> str | None:
    """None if `duettat icl` may send this command; else why not."""
    if (command in READ_QUERIES or command in SET_UP or _GET.fullmatch(command) or _LOG.fullmatch(command)
            or _APPEND.fullmatch(command) or _CHECK.fullmatch(command)):
        return None
    return (f"{command!r} is not sent: `duettat icl` sends only ICL's read-only queries ({', '.join(READ_QUERIES)}), "
            "`get <parameter>`, `set log_commands 0|1`, and the acquisition set-up that moves nothing "
            "(`inst_acqReset`, `inst_appendAcqSet <id,value,...>`, `inst_checkAcq [n]`) (planning.md section 1)")


def run(commands: list[str], host: str = "127.0.0.1", port: int | None = None, timeout_s: float = 5.0) -> dict:
    """`duettat icl`: each command checked first (all refused if one is), then sent in order; the replies parsed."""
    refused = [r for r in (refusal(c) for c in commands) if r]
    if refused:
        return {"ok": False, "errors": refused}
    out = {"ok": True, "address": f"{host}:{port or PORT}", "replies": []}
    try:
        with Client(host, port or PORT, timeout_s) as c:
            out["hello"] = c.hello.strip()
            for cmd in commands:
                r = c.ask(cmd)
                out["replies"].append({"command": cmd, **r.said(), "raw": r.raw})
                out["ok"] = out["ok"] and r.ok
    except IclError as ex:
        return {**out, "ok": False, "errors": [str(ex)]}
    return out


def check_absorbance(start: float, end: float, step: float, integration_s: float, bandpass: float,
                     method_index: int = 0, check_arg: str | None = None, host: str = "127.0.0.1",
                     port: int | None = None, timeout_s: float = 10.0) -> dict:
    """`duettat icl-check`: load one absorbance phase's sets into ICL and have it check them, nothing moved
    (inst_acqReset, inst_appendAcqSet per set, inst_checkAcq). Sent only while ICL says "Idle" (never into a running
    acquisition, EzSpec's included); ICL's state is read again after."""
    from . import acq
    sets = acq.absorbance_sets(start, end, step, integration_s, bandpass, method_index)
    commands = ["inst_acqReset", *[acq.command(s) for s in sets], "inst_checkAcq" + (f" {check_arg}" if check_arg else "")]
    refused = [r for r in (refusal(c) for c in commands) if r]
    if refused:
        return {"ok": False, "errors": refused}
    out = {"ok": True, "address": f"{host}:{port or PORT}", "sets": [acq.ezspec_lines(s) for s in sets], "replies": []}
    try:
        with Client(host, port or PORT, timeout_s) as c:
            state = c.ask("inst_getInstState")
            out["state_before"] = state.value
            if state.value != "Idle":
                return {**out, "ok": False, "errors": [f"ICL's state is {state.value!r}, not 'Idle': nothing sent"]}
            for cmd in commands:
                r = c.ask(cmd)
                out["replies"].append({"command": cmd, **r.said(), "raw": r.raw})
                out["ok"] = out["ok"] and r.ok
                if not r.ok:
                    break                                  # the rest would build on a refused step
            out["state_after"] = c.ask("inst_getInstState").value
    except IclError as ex:
        return {**out, "ok": False, "errors": [str(ex)]}
    return out


EZSPEC_PROGRAMS = ("launcher.exe", "developermode.exe")      # EzSpec's start page and acquisition window


def initialize(person_present: bool, timeout_s: float = 120.0, poll_s: float = 2.0, host: str = "127.0.0.1",
               port: int | None = None, ezspec_running=None) -> dict:
    """`duettat icl-init`: ICL's `inst_initialize`, the Duetta's initialization as EzSpec's EZ does it (the motors
    home: TESTING.md R7), for ICL started alone (option 2). Sent only with a person at the Duetta (`--yes`), EzSpec
    closed (it drives its own ICL: use its EZ there), and ICL not yet initialized ("Unknown"); then ICL's state read
    every poll_s until it leaves "Initializing" (or timeout_s), each change with its time."""
    import time
    if not person_present:
        return {"ok": False, "errors": ["inst_initialize moves the Duetta's motors: give --yes only with a person at "
                                        "the Duetta and the sample lid closed"]}
    if ezspec_running is None:
        from . import discovery
        ezspec_running = [p["name"] for p in discovery.processes(ports=False)
                          if (p.get("name") or "").lower() in EZSPEC_PROGRAMS]
    if ezspec_running:
        return {"ok": False, "errors": [f"EzSpec is open ({', '.join(ezspec_running)}): it initializes the Duetta "
                                        "itself (its EZ); duettat initializes only an ICL it runs alone"]}
    out = {"ok": True, "address": f"{host}:{port or PORT}", "states": []}
    try:
        with Client(host, port or PORT, timeout_s=10.0) as c:
            before = c.ask("inst_getInstState").value
            out["state_before"] = before
            out["init_state_before"] = c.ask("inst_getHdwInitState").value
            if before != "Unknown":
                return {**out, "ok": False, "errors": [f"ICL's state is {before!r}, not 'Unknown' (not initialized): "
                                                       "nothing sent"]}
            r = c.ask("inst_initialize")
            out["reply"] = {**r.said(), "raw": r.raw}
            if not r.ok:
                return {**out, "ok": False}
            t0, last = time.monotonic(), None
            while True:
                state = c.ask("inst_getInstState").value
                if state != last:
                    out["states"].append({"s": round(time.monotonic() - t0, 1), "state": state})
                    last = state
                if state not in ("Initializing", "Unknown"):
                    break
                if time.monotonic() - t0 > timeout_s:
                    out["ok"] = False
                    out.setdefault("errors", []).append(f"still {state!r} after {timeout_s:g} s")
                    break
                time.sleep(poll_s)
            out["init_state_after"] = c.ask("inst_getHdwInitState").value
            out["ok"] = out["ok"] and last == "Idle"
    except IclError as ex:
        return {**out, "ok": False, "errors": [str(ex)]}
    return out

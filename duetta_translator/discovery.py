"""discovery.py: what on the instrument PC could drive the Duetta, read only (planning.md, section 1).

Until the control surface is chosen, `instrument.local()` on the PC is `instrument.Unchosen`, whose snapshot is this
inventory: `duettat probe` (and the admin's `diagnostics`) report it from the first setup, so the first visit to the
PC is "install, run `duettat probe`, paste the output" (NEW_TRANSLATOR.md, step 8).

What it looks for (planning.md, section 1: EzSpec 1.4.3's installer, its icl.exe and ibl.dll, read 2026-12-15):
- EzSpec's install (Program Files, ProgramData: `HORIBA Scientific\\EzSpec\\instrument\\id.txt` beside the backup of
  the instrument's corrections), its `icl.exe`, and ICL's settings (`icl_settings.ini`);
- HORIBA's processes (EzSpec, ICL) and the TCP addresses they listen on (EzSpec's ICL listens on every interface);
- the Duetta's USB devices as Windows lists them ("HORIBA Scientific Duetta", "HORIBA Scientific Compact CCD FL");
- ICL itself: EzSpec starts `icl.exe`, its "Instrument Control Server", and talks to it through `ibl.dll` in text
  lines over TCP port 25000 (binary data on 25001). The probe connects to 25000, keeps what ICL says first (its hello)
  and sends only ICL's read-only `inst_*` queries (READ_ONLY), each answer kept as it came.

Nothing here changes the instrument: only READ_ONLY's queries are sent, never a set, a move, the lamp or a start.
Each part fails on its own (its `error`), the others still reported (GUIDE.md section 9: one bad item sinking a read).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ICL_PORT = 25000                       # icl.exe's command channel (QTcpServer::listen(Any, 25000)); data on 25001
READ_ONLY = ("inst_isConnected", "inst_getHdwInitState", "inst_getInstState", "inst_status", "inst_configuration",
             "inst_busyFlags", "lmb_lampStatus")         # ICL's queries (ibl.dll sends them as is): nothing else is sent
MATCH = re.compile(r"horiba|ezspec|duetta|^icl", re.I)      # folders
PROCESS = re.compile(r"horiba|ezspec|^icl", re.I)          # processes: not "duetta" (duettat itself)
EZSPEC_EXE = re.compile(r"[\\/]ezspec[\\/]launcher\.exe$|ezspec[^\\/]*\.exe$", re.I)   # EzSpec's program: EzSpec\\launcher.exe
DUETTA_USB = "VID_0C9B&PID_0416"                        # "HORIBA Scientific Duetta" (hjycyusb3devs.inf)
MAX_FILES = 300                        # names listed under HORIBA's folders, at most
SHOWN = (".exe", ".dll", ".json", ".xml", ".config", ".ini", ".txt", ".ezspec_method")


def _roots() -> list[Path]:
    keys = ("ProgramFiles", "ProgramFiles(x86)", "ProgramData", "LOCALAPPDATA", "APPDATA")
    return [Path(os.environ[k]) for k in keys if os.environ.get(k)]


def folders(roots: list[Path] | None = None, depth: int = 4) -> dict:
    """HORIBA's folders under the usual roots: their files (names, sizes) down to `depth`; id.txt read whole."""
    found, files, n = [], [], 0
    for root in roots if roots is not None else _roots():
        try:
            tops = [p for p in root.iterdir() if p.is_dir() and MATCH.search(p.name)
                    and not p.name.lower().startswith("duettat")]          # not duettat's own install
        except OSError:
            continue
        for top in tops:
            found.append(str(top))
            for dirpath, dirnames, filenames in os.walk(top):
                rel = Path(dirpath).relative_to(top)
                if len(rel.parts) >= depth:
                    dirnames[:] = []
                for f in filenames:
                    if f.lower().endswith(SHOWN) and n < MAX_FILES:
                        p = Path(dirpath, f)
                        try:
                            files.append({"path": str(p), "bytes": p.stat().st_size})
                        except OSError as ex:
                            files.append({"path": str(p), "error": str(ex)})
                        n += 1
    out = {"folders": found, "files": files, "files_cut": n >= MAX_FILES,
           "ezspec_exe": [f["path"] for f in files if EZSPEC_EXE.search(f["path"])],
           "icl_exe": [f["path"] for f in files if re.search(r"[\\/]icl[^\\/]*\.exe$", f["path"], re.I)]}
    for f in files:
        name = Path(f["path"]).name.lower()
        if name.endswith(".ini") and f.get("bytes", 1 << 20) <= 16384:            # ICL's, the service report's...
            try:
                out.setdefault("settings", {})[f["path"]] = Path(f["path"]).read_text(errors="replace")
            except OSError as ex:
                out.setdefault("settings", {})[f["path"]] = f"error: {ex}"
        if f["path"].lower().endswith(os.sep + "id.txt") and f.get("bytes", 1 << 20) <= 4096:
            try:
                out.setdefault("id_txt", {})[f["path"]] = Path(f["path"]).read_text(errors="replace").strip()
            except OSError as ex:
                out.setdefault("id_txt", {})[f["path"]] = f"error: {ex}"
    return out


def processes(ports: bool = True) -> list[dict]:
    """HORIBA's running processes (EzSpec, ICL...): name, pid, exe, account, session and, with `ports`, the TCP
    ports each listens on."""
    import psutil
    out = []
    for p in psutil.process_iter(["pid", "name", "exe", "username"]):
        name, exe = p.info.get("name") or "", p.info.get("exe") or ""
        if p.info["pid"] == os.getpid() or not (PROCESS.search(name) or re.search(r"horiba|ezspec", exe, re.I)):
            continue
        item = {"name": name, "pid": p.info["pid"], "exe": exe, "user": p.info.get("username")}
        item["session"] = _session(p.info["pid"])
        if ports:
            try:
                conns = [c for c in p.net_connections(kind="inet") if c.status == psutil.CONN_LISTEN]
                item["listens"] = sorted({c.laddr.port for c in conns})
                item["listen_addresses"] = sorted({f"{c.laddr.ip}:{c.laddr.port}" for c in conns})
            except Exception as ex:  # noqa: BLE001  (AccessDenied for another account's process)
                item["listens_error"] = f"{type(ex).__name__}: {ex}"
        out.append(item)
    return out


def _session(pid: int):
    """The Windows desktop session a process runs in (ProcessIdToSessionId; psutil has none), or None."""
    if sys.platform != "win32":
        return None
    import ctypes
    sid = ctypes.c_ulong()
    return sid.value if ctypes.windll.kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)) else None


def usb_devices(timeout_s: float = 30) -> list[dict]:
    """HORIBA's devices Windows knows (HORIBA's USB vendor id 0C9B, or a HORIBA, Jobin Yvon or Duetta name), present
    now or not (`Present`): an absent Duetta with its driver installed is a Duetta switched off or unplugged."""
    if sys.platform != "win32":
        return []
    ps = ("Get-PnpDevice | Where-Object { $_.InstanceId -match 'VID_0C9B' -or $_.FriendlyName -match "
          "'HORIBA|Duetta|Jobin|Compact CCD' -or $_.Manufacturer -match 'HORIBA|Jobin' } | "
          "Select-Object FriendlyName,Manufacturer,Class,Status,Present,InstanceId | ConvertTo-Json -Compress")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                       text=True, timeout=timeout_s, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"powershell exit {r.returncode}")
    data = json.loads(r.stdout) if r.stdout.strip() else []
    return data if isinstance(data, list) else [data]


def icl(port: int | None = None, host: str = "127.0.0.1", queries=READ_ONLY, timeout_s: float = 3.0) -> dict:
    """ICL at host:port, read only: what it says on connecting (its hello), then each of `queries` with its answer,
    as ICL wrote them (text, as they came); or why nothing answered. Lines go out ending in CR LF: ICL trims what it
    reads, so either ending it uses works."""
    import socket
    port = ICL_PORT if port is None else port
    out = {"address": f"{host}:{port}", "answered": False}
    try:
        sock = socket.create_connection((host, port), timeout=timeout_s)
    except OSError as ex:
        return {**out, "error": f"{type(ex).__name__}: {ex}"}
    with sock:
        out["answered"] = True
        out["hello"] = _read(sock, timeout_s)
        out["queries"] = {}
        for q in queries:
            try:
                sock.sendall((q + "\r\n").encode("ascii"))
                out["queries"][q] = _read(sock, timeout_s)
            except OSError as ex:
                out["queries"][q] = f"error: {type(ex).__name__}: {ex}"
                break
    return out


def _read(sock, timeout_s: float, quiet_s: float = 0.3, cap: int = 65536) -> str:
    """What the peer sends until it goes quiet (quiet_s after the first bytes, timeout_s before them)."""
    import socket
    chunks, total = [], 0
    sock.settimeout(timeout_s)
    while total < cap:
        try:
            b = sock.recv(4096)
        except socket.timeout:
            break
        if not b:
            break
        chunks.append(b)
        total += len(b)
        sock.settimeout(quiet_s)
    return b"".join(chunks).decode("utf-8", errors="replace")


def _part(fn, *args):
    try:
        return fn(*args)
    except Exception as ex:  # noqa: BLE001
        return {"error": f"{type(ex).__name__}: {ex}"}


def inventory() -> dict:
    """Everything above, each part on its own."""
    procs = _part(processes)
    ports = sorted({port for p in procs for port in p.get("listens", [])} if isinstance(procs, list) else set())
    usb = _part(usb_devices)
    duetta = ([d for d in usb if DUETTA_USB in (d.get("InstanceId") or "").upper()] if isinstance(usb, list) else [])
    return {"platform": sys.platform, "processes": procs, "install": _part(folders), "usb": usb,
            "duetta_usb": {"known": bool(duetta), "present": any(d.get("Present") for d in duetta)},
            "icl": _part(icl),
            "other_ports": [_part(icl, port, "127.0.0.1", ()) for port in ports if port not in (ICL_PORT, ICL_PORT + 1)]}


def brief() -> dict:
    """A cheap summary for status() (the session window reads it every few seconds): processes only, no ports."""
    procs = _part(processes, False)
    if not isinstance(procs, list):
        return {"processes_error": procs.get("error")}
    return {"ezspec_running": any(EZSPEC_EXE.search(p.get("exe") or "") or re.search(r"ezspec", p["name"], re.I)
                                  for p in procs),
            "icl_running": any(p["name"].lower() == "icl.exe" for p in procs),
            "horiba_processes": sorted({p["name"] for p in procs})}

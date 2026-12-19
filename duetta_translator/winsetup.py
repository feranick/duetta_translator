"""winsetup.py: what the Windows installer does beyond copying files (installer/duettat.nsi calls it).

The installer puts a private Python (python.org's embeddable build, every dependency already in its
Lib/site-packages, tkinter added) in <install>/python and the launchers in <install>/bin, for every account
(C:\\Program Files\\duettat). Then it runs, with that Python:

  python -m duetta_translator.winsetup install [--path] [--compile]
  python -m duetta_translator.winsetup uninstall
  python -m duetta_translator.winsetup check        every import the installed commands need, logged (no change)

install:   every package imports, the MCP server loads ("the MCP server loads": the release workflow looks for it in
           install.log), tkinter works (labt's session window), the instrument's own checks; precompiles (--compile);
           <install>/bin on the machine's PATH (--path: every account, and SSH logins); <install>/connect.txt: how
           the Claude app on another computer starts duettat-mcp here over SSH.
uninstall: removes the PATH entry. Each account's profile and results (~\\duettat, ~\\duettat_runs) and the facility
           folder (C:\\ProgramData\\duettat) are kept.
Exit codes: 0 done, 1 failed, 2 done with warnings (the installer then says so).

`duettat connect` (cli.py): the same entry for this account, printed and written to ~\\duettat\\connect.txt.
The common steps are labt's (lab_translator.winsetup); the instrument's own are `instrument_checks`.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from lab_translator import winsetup as W

MODULES = ["lab_translator", "duetta_translator", "mcp", "cryptography", "segno", "psutil", "filelock"]
NEEDS = ("The session window open at the PC (Start > duettat > duettat session, or `duettat bridge start` over SSH): "
         "it shows the requests, the go-ahead and STOP, and with EzSpec closed it runs ICL for duettat's measurements. "
         "Readings also work through EzSpec's own ICL (EzSpec open in its acquisition window, EZ clicked).")


def check(log: W.Log | None = None) -> bool:
    log = log or W.Log()
    ok = W.check_imports(MODULES, log, also=["duetta_translator.mcp_server"])
    if ok:
        log("the MCP server loads")
    return ok


def instrument_checks(install_dir: Path, log: W.Log) -> None:
    """Checks for EzSpec's ICL and the Duetta's correction curves at install time. A missing piece is a warning
    (log.warn: the installer finishes and says so), never a failure: duettat still runs on the simulator."""
    from . import fluorescence, iclhost
    exe = iclhost.find_exe()
    if exe:
        log(f"EzSpec ICL: {exe}")
    else:
        log.warn("EzSpec's icl.exe not found (install EzSpec or set DUETTAT_ICL_EXE; readings and measurements need it)")
    corr = fluorescence.corrections_path()
    if corr.is_file():
        log(f"Duetta corrections: {corr}")
    else:
        log.warn(f"Duetta corrections not found at {corr} (open EzSpec once with the Duetta on, or set "
                 "DUETTAT_CORRECTIONS; fluorescence measurements need it)")


def connect_text(python: Path, on_path: bool, target: str | None = None) -> str:
    entry = W.connect_entry("duettat", "duetta_translator", python, on_path, target)
    return W.connect_text("duettat", "duetta_translator", entry, python, on_path, needs=NEEDS)


def install(python: Path, bindir: Path, on_path: bool, compile_: bool, log: W.Log) -> int:
    from . import __version__
    log(f"duettat {__version__}: Python {sys.version.split()[0]} at {python}")
    if not check(log):
        log("the installed packages do not load: the installation is incomplete")
        return 1
    W.check_tk(log, without="go-aheads are then `duettat confirm` at the PC")
    instrument_checks(bindir.parent, log)
    if compile_:
        W.precompile(python, log)
    if on_path and not W.add_to_path(bindir, machine=True, log=log) and log.warnings:
        log("PATH: use the Start menu's 'duettat PowerShell' meanwhile")
    W.write_connect(bindir.parent, connect_text(W.console_python(python), on_path), log)
    return 2 if log.warnings else 0


def uninstall(bindir: Path, log: W.Log) -> int:
    W.remove_from_path(bindir, machine=True, log=log)
    log("kept: each account's profile and results (~\\duettat, ~\\duettat_runs) and the facility folder; an account "
        "that ran `duettat bridge at-logon` keeps its scheduled task 'duettat session' until `duettat bridge stop`; "
        "remove the 'duettat' entry from the Claude app on the other computer yourself")
    return 2 if log.warnings else 0


def connect(user: str | None = None, host: str | None = None, on_path: bool | None = None) -> str:
    """`duettat connect`: the entry and its check, printed by the CLI and written to ~/duettat/connect.txt.
    on_path None: `duettat-mcp` when this is the installed setup and its bin is on the PATH (as the installer's
    connect.txt), else this Python's full path (a pip install); True or False to choose (labt 2026.12.16.1)."""
    from . import config
    if on_path is None:
        on_path = W.installed_on_path("duettat")
    target = f"{user or getpass.getuser()}@{host or W.this_host()}"
    text = connect_text(W.console_python(sys.executable), on_path, target)
    W.write_connect(config.home(), text, W.Log())
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="winsetup", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("action", choices=["install", "uninstall", "check"])
    ap.add_argument("--path", action="store_true", help="add the launchers' folder to the machine's PATH")
    ap.add_argument("--compile", action="store_true", help="precompile the packages")
    ap.add_argument("--python", help="the Python duettat runs with (default: this one)")
    ap.add_argument("--bin", help="the launchers' folder (default: <python>/../bin)")
    a = ap.parse_args(argv)
    python = Path(a.python or sys.executable).resolve()
    bindir = Path(a.bin).resolve() if a.bin else python.parent.parent / "bin"
    if a.action == "check":
        log = W.Log()
        return W.exit_code(check(log), log)
    log = W.Log(python.parent.parent / "install.log")
    if os.name != "nt":
        log("winsetup install/uninstall are for Windows")
        return 1
    return install(python, bindir, a.path, a.compile, log) if a.action == "install" else uninstall(bindir, log)


if __name__ == "__main__":
    sys.exit(main())

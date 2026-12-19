"""config.py: settings (environment variables only) and the folders duettat writes to.

| Variable | Meaning | Default |
|---|---|---|
| DUETTAT_MODE | instrument, or sim (the simulated instrument: any computer, no instrument) | instrument |
| DUETTAT_HOME | the profile, the lock (single mode) | ~/duettat |
| DUETTAT_OUT | the request folders; the simulator's state (sim_*) | ~/duettat_runs |
| DUETTAT_PROFILE | the machine profile (a person reviews it) | $HOME/profile.json; on a facility PC, the facility's |
| DUETTAT_FACILITY | the facility folder (labt: policy, usage, the shared profile and lock) | %ProgramData%\\duettat on Windows |
| DUETTAT_ACCESS | `user`: this process is a facility user whatever its account (an admin's test entry; labt reads it) | unset |
| DUETTAT_BRIDGE_DIR | the desktop-session bridge's folder (labt's bridge: commands, answers, heartbeat) | $HOME/bridge; on a facility PC live\\bridge |
| DUETTAT_ICL_EXE | path to EzSpec's `icl.exe` (override for non-standard installs) | searched under Program Files |
| DUETTAT_CORRECTIONS | path to EzSpec's `corrections.ezspec_data` (fluorescence corrections) | `C:\\ProgramData\\HORIBA Scientific\\EzSpec\\instrument\\corrections.ezspec_data` |
"""
from __future__ import annotations

import os
from pathlib import Path

MODES = ("instrument", "sim")
CORRECTIONS = Path(r"C:\ProgramData\HORIBA Scientific\EzSpec\instrument\corrections.ezspec_data")


def _path(var: str, default: Path) -> Path:
    v = os.environ.get(var, "").strip()
    return Path(v).expanduser() if v else default


def mode() -> str:
    m = os.environ.get("DUETTAT_MODE", "instrument").strip().lower() or "instrument"
    if m not in MODES:
        raise ValueError(f"DUETTAT_MODE={m!r}: use one of {', '.join(MODES)}")
    return m


def simulated() -> bool:
    return mode() == "sim"


def home() -> Path:
    return _path("DUETTAT_HOME", Path.home() / "duettat")


def out_dir() -> Path:
    return _path("DUETTAT_OUT", Path.home() / "duettat_runs")


def facility_dir() -> Path | None:
    """The facility folder (labt), whether or not `duettat admin init` has made it."""
    v = os.environ.get("DUETTAT_FACILITY", "").strip()
    if v:
        return Path(v).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "duettat"
    return None


def facility_active() -> bool:
    f = facility_dir()
    return bool(f and (f / "facility.json").exists())


def profile_path() -> Path:
    """The profile: DUETTAT_PROFILE; on a facility PC the facility's (every account reads the one a person
    reviewed; users cannot change it); else this account's."""
    default = (facility_dir() / "profile.json") if facility_active() else (home() / "profile.json")
    return _path("DUETTAT_PROFILE", default)


def lock_path() -> Path:
    """The instrument lock's record (labt's InstrumentLock adds <name>.lock beside it): on a facility PC in live\\,
    shared by every account (one request at a time, whoever's); else this account's home. The simulator's apart."""
    name = ("sim_" if simulated() else "") + "lock.json"
    if facility_active():
        return facility_dir() / "live" / name
    return home() / name


def bridge_dir() -> Path:
    """The desktop-session bridge's folder (labt.bridge; bridge.py): on a facility PC in live\\ (every account's
    runner reaches the one bridge in the instrument software's session); else this account's home. The simulator's
    apart."""
    name = ("sim_" if simulated() else "") + "bridge"
    default = (facility_dir() / "live" / name) if facility_active() else (home() / name)
    return _path("DUETTAT_BRIDGE_DIR", default)


def icl_exe() -> str | None:
    """Override path to EzSpec's icl.exe (DUETTAT_ICL_EXE), or None to search Program Files."""
    return os.environ.get("DUETTAT_ICL_EXE", "").strip() or None


def corrections_path() -> Path:
    """EzSpec's Duetta correction curves (DUETTAT_CORRECTIONS, else EzSpec's ProgramData path)."""
    return _path("DUETTAT_CORRECTIONS", CORRECTIONS)


def settings() -> dict:
    return {"DUETTAT_MODE": mode(), "DUETTAT_HOME": str(home()), "DUETTAT_OUT": str(out_dir()),
            "DUETTAT_PROFILE": str(profile_path()),
            "DUETTAT_FACILITY": str(facility_dir()) if facility_dir() else None, "facility": facility_active(),
            "DUETTAT_BRIDGE_DIR": str(bridge_dir()), "DUETTAT_ICL_EXE": icl_exe(),
            "DUETTAT_CORRECTIONS": str(corrections_path())}

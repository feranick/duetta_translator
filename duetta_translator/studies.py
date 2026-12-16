"""studies.py: the study format: what a chat may ask, how it is checked, how long it takes.

A request is {name: study}; each study has a `kind`. This first version only reads (NEW_TRANSLATOR.md step 10:
the installer, the session window, the facility and the chat tried on the Duetta with nothing able to change it):
`reading` (the Duetta's state through ICL), `wait` (time between studies), and the admin's `diagnostics` (everything
readable, never a facility user's). Kinds that set or measure come with their go-ahead after the reading phases.
"""
from __future__ import annotations

import math
import re

ADMIN_KINDS = ("diagnostics",)              # the instrument admin's only (read only): never a facility user's
KINDS = ("reading", "wait") + ADMIN_KINDS
DEFAULT_KINDS = ("reading", "wait")         # what a facility user may run until an admin allows more
GO_AHEAD_KINDS: tuple = ()                  # none yet: nothing in this version changes the Duetta
# What a chat gets of the results (labt's compact): lists over 30 items cut to 30 evenly spaced ones, unless named here
# (tables: every row counts), by key ("table") or dotted path ("results.*.peaks"); CUT_IN_CHAT "series" cuts only
# lists of numbers, of rows of numbers or of records of numbers, whatever their names (instront 2026.12.12).
WHOLE_IN_CHAT: tuple = ()
CUT_IN_CHAT = "all"
# A line of this instrument's own after labt's reporting note, in every `instrument` and `study_status` answer
# (labt 2026.12.16.1: chats linked values of their own accord despite the instructions; the note travels with them).
REPORTING = ("The names are EzSpec's (its Current Status of Duetta) and the units nm, µA and °C: keep "
             "both. Say a detector's reading alone, never with the shutters' state as its reason.")
# This instrument's own reporting rules, as bullets ("- ..."), put after the template's in the MCP server's instructions
# (its software's names and units, what never to rename): write them here, not in mcp_server.py, so the template's
# own bullets merge at each `copier update` (labt 2026.12.16.2).
REPORTING_RULES = """\
- The reading's names are EzSpec's (its Current Status of Duetta: Ex. and Em. Filter Wheel 1 and 2, the band passes,
  Ref. and Abs. Detector), its units nm, µA, °C, its words ICL's ("Open", "Closed", "Idle"). Do not rename a part.
- Each value by itself holds for a detector's µA beside a closed shutter too: duettat does not know why a value is
  what it is.
- An error may be in ICL's words as well as EzSpec's: give either as returned."""

FORMAT = {
    "kinds": {
        "reading": {"(no keys)": "the Duetta's state now, under EzSpec's names (its Current Status of Duetta): the "
                                 "lamp, the excitation wavelength (nm), the excitation and emission filter wheels 1 and "
                                 "2, the shutters, the band passes (nm), the sample tray, the reference and absorbance "
                                 "detectors (µA), the CCD's temperature (°C), the lid, and ICL's state",
                    "example": {"kind": "reading"}},
        "wait": {"seconds": "how long (0.1 to the profile's study_minutes_max); nothing is sent to the Duetta",
                 "example": {"kind": "wait", "seconds": 2}},
        "diagnostics": {"what": "the admin's only, read only: the reading, ICL's own part names (icl_parts), the "
                                "Duetta's configuration (lamp hours and starts, the wheels' position lists, the "
                                "CCD's coefficients), ICL's version, the order-sorting crossovers (nm), ICL's error "
                                "log; when ICL does not answer, what runs on the PC and its USB devices",
                        "example": {"kind": "diagnostics"}},
    },
    "conventions": ("A request is {name: study}; studies run in `order` (run_studies' list of the names), else in "
                    "the order the names arrive, which on the way from a chat may be sorted alphabetically (ftirt, "
                    "2026-12-11): give order whenever it matters. Units: s, nm, µA, °C."),
}


def _num(v) -> bool:
    """A real, finite number: not a bool, not NaN or Infinity (JSON from a chat can carry them, and every comparison
    with NaN is false, so `s < 0.1` and `s > max` both let it through: instront, ftirt, 2026-12-12)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def describe(kind: str | None = None, allowed_kinds=None) -> dict:
    """FORMAT filtered by facility policy (`allowed_kinds`) and optional `kind` (single or comma-separated)."""
    all_kinds = FORMAT["kinds"]
    avail = [k for k in all_kinds if allowed_kinds is None or k in allowed_kinds]
    extra: dict = {}
    if kind:
        req = [x.strip() for x in re.split(r"[,\s]+", str(kind)) if x.strip()]
        picked = [k for k in req if k in avail]
        unknown = [k for k in req if k not in avail]
        kinds_out = {k: all_kinds[k] for k in picked}
        extra["all_kinds"] = avail
        if unknown:
            extra["unknown_kinds"] = unknown
    else:
        kinds_out = {k: all_kinds[k] for k in avail}
    return {"kinds": kinds_out, **extra, "conventions": FORMAT["conventions"]}


def estimate_s(study: dict) -> float:
    k = study.get("kind")
    if k == "wait":
        return float(study.get("seconds") or 0)
    if k == "reading":
        return 1.0
    if k == "diagnostics":
        return 1.0
    return 0.0


def check(name: str, study, prof: dict) -> list[str]:
    """Every error in one study, each saying the fix."""
    if not isinstance(study, dict):
        return [f"{name}: a study is an object with a kind ({', '.join(KINDS)})"]
    k = study.get("kind")
    if k not in KINDS:
        return [f"{name}: kind {k!r} is not one of {', '.join(KINDS)}"]
    lim = prof["limits"]
    errors = []
    if k == "wait":
        s = study.get("seconds")
        if not _num(s) or s < 0.1:
            errors.append(f"{name}: seconds: a finite number, at least 0.1")
        elif s > lim["study_minutes_max"] * 60:
            errors.append(f"{name}: seconds {s:g} is over the longest study ({lim['study_minutes_max']:g} min): "
                          "split it")
    keys = {"wait": {"kind", "seconds"}, "reading": {"kind"}, "diagnostics": {"kind"}}[k]
    extra = set(study) - keys
    if extra:
        errors.append(f"{name}: unknown keys {', '.join(sorted(extra))} (study_format lists each kind's)")
    return errors


def order_errors(studies: dict, order) -> list:
    """`order`, when given: every study's name once, nothing else (ftirt 2026.12.11.49)."""
    if order is None or order == []:
        return []
    if not isinstance(order, list) or not all(isinstance(n, str) for n in order):
        return ["order: a list of the studies' names"]
    errs = []
    if len(set(order)) != len(order):
        errs.append("order: each name once")
    missing, extra = [n for n in studies if n not in order], [n for n in order if n not in studies]
    if missing:
        errs.append(f"order: missing {', '.join(missing)}")
    if extra:
        errs.append(f"order: no study named {', '.join(extra)}")
    return errs


def validate(studies, prof: dict, order=None) -> dict:
    """{ok, studies: {name: {ok, kind, errors, estimate_s}}, order, minutes, errors}. order: the names in the order
    they run (a chat's {name: study} may reach duettat with its names sorted); else the order they came in."""
    if not isinstance(studies, dict) or not studies:
        return {"ok": False, "studies": {}, "order": [], "minutes": 0, "errors": ["studies: {name: study}, at least one"]}
    oerr = order_errors(studies, order)
    out, total = {}, 0.0
    for name, s in studies.items():
        errs = check(name, s, prof)
        est = estimate_s(s) if isinstance(s, dict) else 0
        total += est
        out[name] = {"ok": not errs, "kind": s.get("kind") if isinstance(s, dict) else None, "errors": errs,
                     "estimate_s": round(est, 1)}
    return {"ok": all(r["ok"] for r in out.values()) and not oerr, "studies": out,
            "order": list(order) if order and not oerr else list(studies),
            "minutes": round(total / 60.0, 2), "errors": oerr}


def question_text(names: list[str], studies: dict) -> str:
    """The go-ahead's question: what will change on the Duetta. No kind needs one in this version."""
    return (f"duettat will change the Duetta ({', '.join(names)}). May it? Answer yes or no.")

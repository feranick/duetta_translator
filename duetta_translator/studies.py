"""studies.py: the study format: what a chat may ask, how it is checked, how long it takes.

A request is {name: study}; each study has a `kind`. This first version only reads (NEW_TRANSLATOR.md step 10:
the installer, the session window, the facility and the chat tried on the Duetta with nothing able to change it):
`reading` (the Duetta's state through ICL), `wait` (time between studies), the admin's `diagnostics` (everything
readable, never a facility user's), and the measurements, each behind the go-ahead: `blank` and `absorbance`, and the
fluorescence kinds `emission` and `eem` (spectra.py: EzSpec closed, ICL kept by the session window; one cuvette per
request, since the go-ahead asks for it).
"""
from __future__ import annotations

import math
import re

ADMIN_KINDS = ("diagnostics",)              # the instrument admin's only (read only): never a facility user's
MEASURE_KINDS = ("blank", "absorbance", "emission", "eem")   # the Duetta moves, its shutters open; one cuvette a request
FLUORESCENCE_KINDS = ("emission", "eem")
KINDS = ("reading", "wait") + MEASURE_KINDS + ADMIN_KINDS
DEFAULT_KINDS = ("reading", "wait")         # what a facility user may run until an admin allows more
GO_AHEAD_KINDS: tuple = MEASURE_KINDS       # a person puts the cuvette in, closes the lid, and allows it
# What a chat gets of the results (labt's compact): lists over 30 items cut to 30 evenly spaced ones, unless named here
# (tables: every row counts), by key ("table") or dotted path ("results.*.peaks"); CUT_IN_CHAT "series" cuts only
# lists of numbers, of rows of numbers or of records of numbers, whatever their names (instront 2026.12.12).
WHOLE_IN_CHAT: tuple = ("results.*.spectrum",)  # an absorbance spectrum whole: the chat can plot it (Nicola, 2026-12-17)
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
- An error may be in ICL's words as well as EzSpec's: give either as returned.
- A blank's or an absorbance result's plot page (plot_file: A, or the two detectors, against nm) is the way to show
  it; its `spectrum` (nm, A) also comes whole, and the CSV named in the result holds every reading.
- An emission or EEM result's intensity is EzSpec's corrected one, in counts/µA (the CCD's counts over the reference
  detector's µA, with the Duetta's correction curves): give it with that unit, never as "a.u." or CPS. Where the CCD
  saturated (saturated_nm) there is no intensity: say so, and that a shorter integration or a narrower band pass
  lowers it. An EEM's plot page is a heat map (excitation against emission; saturated pixels grey, no value); its CSV
  is the whole matrix."""

FORMAT = {
    "kinds": {
        "reading": {"(no keys)": "the Duetta's state now, under EzSpec's names (its Current Status of Duetta): the "
                                 "lamp, the excitation wavelength (nm), the excitation and emission filter wheels 1 and "
                                 "2, the shutters, the band passes (nm), the sample tray, the reference and absorbance "
                                 "detectors (µA), the CCD's temperature (°C), the lid, and ICL's state",
                    "example": {"kind": "reading"}},
        "wait": {"seconds": "how long (0.1 to the profile's study_minutes_max); nothing is sent to the Duetta",
                 "example": {"kind": "wait", "seconds": 2}},
        "blank": {"start_nm": "the range's low end, nm (250 to 1000)",
                  "end_nm": "its high end, nm (above start_nm, up to 1000); scanned downward, as EzSpec",
                  "step_nm": "nm between points (0.5 to 10; default 2)",
                  "integration_s": "s per point (0.01 to 10; default 0.05)",
                  "band_pass_nm": "the excitation band pass, nm: 1, 2, 3, 5, 10 or 20 (default 5)",
                  "label": "what the blank is (optional; e.g. 'water')",
                  "what": "measures the blank in the holder (and the dark) and keeps it for the absorbance studies "
                          "after it: its own request, behind the go-ahead (the person puts the blank in and closes "
                          "the lid). Its result: the blank's id, the readings' file",
                  "example": {"kind": "blank", "start_nm": 300, "end_nm": 800, "label": "water"}},
        "absorbance": {"blank": "the blank's id (optional: default the newest blank); its range, step, integration "
                                "and band pass are used",
                       "label": "what the sample is (optional)",
                       "what": "measures the sample in the holder against the blank: A per nm (EzSpec's formula, "
                               "each run less its own dark). Its own request, behind the go-ahead (the person puts "
                               "the sample in and closes the lid). Its result: the spectrum, the file with every "
                               "reading",
                       "example": {"kind": "absorbance", "label": "Sample A"}},
        "emission": {"excitation_nm": "the excitation wavelength, nm (250 to 1000)",
                     "em_start_nm": "the emission range's low end, nm (250 to 1000; the CCD reads it all at once)",
                     "em_end_nm": "its high end, nm (above em_start_nm, up to 1000)",
                     "integration_s": "the CCD's and the detectors' integration, s (0.01 to 10; default 0.05)",
                     "ex_band_pass_nm": "the excitation band pass, nm: 1, 2, 3, 5, 10 or 20 (default 5)",
                     "em_band_pass_nm": "the emission band pass, nm: 1, 2, 3, 5, 10 or 20 (default 5)",
                     "label": "what the sample is (optional)",
                     "what": "an emission spectrum of the sample in the holder, excited at one wavelength, and the "
                             "dark (EzSpec's Emission Spectra: its formula and the Duetta's corrections; about 0.5 nm "
                             "a point). Its own request, behind the go-ahead (the person puts the sample in and "
                             "closes the lid). Its result: the spectrum (nm, I in counts/µA), its peak, where the CCD "
                             "saturated, the file with every pixel",
                     "example": {"kind": "emission", "excitation_nm": 520, "em_start_nm": 540, "em_end_nm": 750,
                                 "label": "Sample A"}},
        "eem": {"ex_start_nm": "the excitations' low end, nm (250 to 1000)",
                "ex_end_nm": "their high end, nm (above ex_start_nm, up to 1000); scanned downward, as EzSpec",
                "ex_step_nm": "nm between excitations (1 to 50; default 10)",
                "em_start_nm": "the emission range's low end, nm (250 to 1000)",
                "em_end_nm": "its high end, nm (above em_start_nm, up to 1000)",
                "integration_s": "s per excitation (0.01 to 10; default 0.05)",
                "ex_band_pass_nm": "the excitation band pass, nm: 1, 2, 3, 5, 10 or 20 (default 5)",
                "em_band_pass_nm": "the emission band pass, nm: 1, 2, 3, 5, 10 or 20 (default 5)",
                "label": "what the sample is (optional)",
                "what": "an excitation-emission matrix of the sample in the holder: an emission spectrum at each "
                        "excitation, and the dark (EzSpec's EEM: its formula, the Duetta's corrections). Its own "
                        "request, behind the go-ahead. Its result: the peak (ex, em, I in counts/µA), where the CCD "
                        "saturated per excitation, the plot page, the matrix's file (rows emission, columns "
                        "excitation) and the raw counts' file",
                "example": {"kind": "eem", "ex_start_nm": 250, "ex_end_nm": 600, "em_start_nm": 400,
                            "em_end_nm": 750, "label": "Sample A"}},
        "diagnostics": {"what": "the admin's only, read only: the reading, ICL's own part names (icl_parts), the "
                                "Duetta's configuration (lamp hours and starts, the wheels' position lists, the "
                                "CCD's coefficients), ICL's version, the order-sorting crossovers (nm), ICL's error "
                                "log; when ICL does not answer, what runs on the PC and its USB devices",
                        "example": {"kind": "diagnostics"}},
    },
    "conventions": ("A request is {name: study}; studies run in `order` (run_studies' list of the names), else in "
                    "the order the names arrive, which on the way from a chat may be sorted alphabetically (ftirt, "
                    "2026-12-11): give order whenever it matters. Units: s, nm, µA, °C; absorbance A (no unit); "
                    "fluorescence counts/µA. Measuring needs EzSpec closed and the session window open at the PC (it "
                    "keeps ICL); one measuring study (blank, absorbance, emission or eem) per request (the go-ahead "
                    "asks the person for that cuvette)."),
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
        s = study.get("seconds")
        return float(s) if _num(s) and s > 0 else 0.0
    if k == "reading":
        return 1.0
    if k == "diagnostics":
        return 1.0
    if k in FLUORESCENCE_KINDS:
        try:
            from . import spectra
            p = spectra.fl_params(study)
            if not all(_num(p[x]) for x in ("ex_start_nm", "ex_end_nm", "ex_step_nm", "integration_s")) or p["ex_step_nm"] <= 0:
                return 60.0
            n = int(round((p["ex_end_nm"] - p["ex_start_nm"]) / p["ex_step_nm"])) + 1
        except (TypeError, ValueError, KeyError, ZeroDivisionError, OverflowError):
            return 60.0
        # F1 (2026-12-17): 36 excitations at 0.05 s in 12 s, the dark's point about 2 s; an initialization at most
        return 25.0 + 2 * 6.0 + max(1, n) * (p["integration_s"] + 0.3)
    if k in MEASURE_KINDS:
        try:
            from . import spectra
            p = spectra.params(study) if k == "blank" else None
            if p is None:                               # an absorbance study takes its blank's range: about R8's
                return 75.0
            if not all(_num(p[x]) for x in ("start_nm", "end_nm", "step_nm", "integration_s")) or p["step_nm"] <= 0:
                return 75.0
            n = int(round((p["end_nm"] - p["start_nm"]) / p["step_nm"])) + 1
        except (TypeError, ValueError, KeyError, ZeroDivisionError, OverflowError):
            return 75.0
        return 25.0 + 2 * (6.0 + max(1, n) * (p["integration_s"] + 0.06))   # an initialization at most, scan + dark, twice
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
    if k == "blank":
        errors += _blank_errors(name, study, lim)
    if k == "absorbance":
        for key in ("blank", "label"):
            if key in study and not isinstance(study[key], str):
                errors.append(f"{name}: {key}: text")
    if k in ("blank", *FLUORESCENCE_KINDS) and "label" in study and not isinstance(study["label"], str):
        errors.append(f"{name}: label: text")
    if k in FLUORESCENCE_KINDS:
        errors += _fluorescence_errors(name, study, lim)
    keys = {"wait": {"kind", "seconds"}, "reading": {"kind"}, "diagnostics": {"kind"},
            "blank": {"kind", "start_nm", "end_nm", "step_nm", "integration_s", "band_pass_nm", "label"},
            "absorbance": {"kind", "blank", "label"},
            "emission": {"kind", "excitation_nm", "em_start_nm", "em_end_nm", "integration_s", "ex_band_pass_nm",
                         "em_band_pass_nm", "label"},
            "eem": {"kind", "ex_start_nm", "ex_end_nm", "ex_step_nm", "em_start_nm", "em_end_nm", "integration_s",
                    "ex_band_pass_nm", "em_band_pass_nm", "label"}}[k]
    extra = set(study) - keys
    if extra:
        errors.append(f"{name}: unknown keys {', '.join(sorted(extra))} (study_format lists each kind's)")
    return errors


NM = (250.0, 1000.0)            # TEMPLATE-like limit, Nicola's to confirm: the absorbance range duettat allows


def _blank_errors(name: str, study: dict, lim: dict) -> list[str]:
    errs = []
    for key in ("start_nm", "end_nm"):
        if key not in study:
            errs.append(f"{name}: {key}: required, nm ({NM[0]:g} to {NM[1]:g})")
    for key, lo, hi in (("start_nm", *NM), ("end_nm", *NM), ("step_nm", 0.5, 10.0), ("integration_s", 0.01, 10.0)):
        if key in study:
            v = study[key]
            if not _num(v) or v < lo or v > hi:
                errs.append(f"{name}: {key}: a finite number, {lo:g} to {hi:g}")
    if "band_pass_nm" in study:
        v = study["band_pass_nm"]
        if not _num(v) or v not in (1, 2, 3, 5, 10, 20):
            errs.append(f"{name}: band_pass_nm: one of 1, 2, 3, 5, 10, 20")
    if errs:
        return errs
    from . import spectra
    p = spectra.params(study)
    if p["end_nm"] <= p["start_nm"]:
        return [f"{name}: end_nm above start_nm"]
    span = p["end_nm"] - p["start_nm"]
    if abs(span / p["step_nm"] - round(span / p["step_nm"])) > 1e-6:
        errs.append(f"{name}: the range ({span:g} nm) is not a whole number of steps of {p['step_nm']:g} nm")
    est = estimate_s(study)
    if est > lim["study_minutes_max"] * 60:
        errs.append(f"{name}: about {est / 60:.1f} min, over the longest study ({lim['study_minutes_max']:g} min): "
                    "a shorter range, a bigger step or a shorter integration")
    return errs


def _fluorescence_errors(name: str, study: dict, lim: dict) -> list[str]:
    k = study["kind"]
    need = ("excitation_nm", "em_start_nm", "em_end_nm") if k == "emission" else \
        ("ex_start_nm", "ex_end_nm", "em_start_nm", "em_end_nm")
    errs = [f"{name}: {key}: required, nm ({NM[0]:g} to {NM[1]:g})" for key in need if key not in study]
    ranges = [(key, *NM) for key in ("excitation_nm", "ex_start_nm", "ex_end_nm", "em_start_nm", "em_end_nm")]
    ranges += [("ex_step_nm", 1.0, 50.0), ("integration_s", 0.01, 10.0)]
    for key, lo, hi in ranges:
        if key in study:
            v = study[key]
            if not _num(v) or v < lo or v > hi:
                errs.append(f"{name}: {key}: a finite number, {lo:g} to {hi:g}")
    for key in ("ex_band_pass_nm", "em_band_pass_nm"):
        if key in study:
            v = study[key]
            if not _num(v) or v not in (1, 2, 3, 5, 10, 20):
                errs.append(f"{name}: {key}: one of 1, 2, 3, 5, 10, 20")
    if errs:
        return errs
    from . import spectra
    p = spectra.fl_params(study)
    if p["em_end_nm"] <= p["em_start_nm"]:
        errs.append(f"{name}: em_end_nm above em_start_nm")
    if k == "eem":
        if p["ex_end_nm"] <= p["ex_start_nm"]:
            return errs + [f"{name}: ex_end_nm above ex_start_nm"]
        span = p["ex_end_nm"] - p["ex_start_nm"]
        if abs(span / p["ex_step_nm"] - round(span / p["ex_step_nm"])) > 1e-6:
            errs.append(f"{name}: the excitations' range ({span:g} nm) is not a whole number of steps of "
                        f"{p['ex_step_nm']:g} nm")
    est = estimate_s(study)
    if est > lim["study_minutes_max"] * 60:
        errs.append(f"{name}: about {est / 60:.1f} min, over the longest study ({lim['study_minutes_max']:g} min): "
                    "fewer excitations or a shorter integration")
    return errs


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
    cuvettes = [n for n, s in studies.items() if isinstance(s, dict) and s.get("kind") in MEASURE_KINDS]
    if len(cuvettes) > 1:
        oerr = oerr + [f"one measuring study (blank, absorbance, emission or eem) per request ({', '.join(cuvettes)}):"
                       " the go-ahead asks the person for that cuvette; send each as its own request, a blank first"]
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
    """The go-ahead's question: the cuvette the person puts in (EzSpec's "Please insert blank." / "sample."), and
    what then moves."""
    parts = []
    for n in names:
        s = studies[n]
        what = "the blank" if s.get("kind") == "blank" else "the sample"
        if s.get("label"):
            what += f" ({s['label']})"
        parts.append(what)
    return ("Put " + "; ".join(parts) + " in the cuvette holder and close the sample lid. duettat will then move the "
            "Duetta's monochromator and filter wheels, open its shutters and measure (initializing it first if "
            "needed: its motors home). Ready? Answer yes or no.")

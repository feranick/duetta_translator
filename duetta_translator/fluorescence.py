"""fluorescence.py: an emission spectrum or an EEM from the CCD's counts and the reference detector, as EzSpec computes
it (planning.md "Fluorescence").

Found from EzSpec's own runs (`Sample A_EM_2026-12-17T15-14-18`, `Sample A_EEM_2026-12-17T15-20-34`: each run's
`Signals.ezspec_data` against its result; equal to 1e-16 at every point of both), per excitation ex and emission
wavelength em (a CCD pixel):

    I(ex, em) = (CCD_sample - CCD_dark)(em) x MCorrect(em) / ((Ref_sample(ex) - Ref_dark) x XCorrect(ex))

The dark: the run's own (method 1: the excitation at 180 nm, the emission shutter closed). MCorrect (the emission
side, per pixel) and XCorrect (the excitation side), for the run's band passes, are the Duetta's own correction curves
in EzSpec's `corrections.ezspec_data` (XML; copied into every run's folder), interpolated linearly (exact against
both runs). The CCD's wavelengths are ICL's (its sub-kind 1 packet: acquire.frames). EzSpec keeps the pixels of the
emission range plus those within 0.6 nm of its ends (both runs' first and last pixels: 400-750 nm, 743 pixels;
440-750 nm, 664).
"""
from __future__ import annotations

import bisect
import os
import xml.etree.ElementTree as ET
from pathlib import Path

from .acquire import SATURATED

# Where EzSpec keeps the Duetta's corrections at the PC (its EzSpec.log: "copying instrument file from
# C:/ProgramData/HORIBA Scientific/EzSpec/instrument/corrections.ezspec_data"); DUETTAT_CORRECTIONS overrides.
CORRECTIONS = Path(r"C:\ProgramData\HORIBA Scientific\EzSpec\instrument\corrections.ezspec_data")
EDGE_NM = 0.6                   # pixels this far beyond the range's ends are kept (EzSpec's, from its two runs)
UNIT = "counts/µA"             # the CCD's counts over the reference detector's µA, corrected (EzSpec's numbers)


def corrections_path() -> Path:
    return Path(os.environ.get("DUETTAT_CORRECTIONS") or CORRECTIONS)


def read_curves(path: Path) -> dict[str, list[tuple[float, float]]]:
    """Every trace in an EzSpec data file (its FelixTrace elements): {name: [(x, y)], ...} (the first of a name)."""
    out: dict = {}
    for tr in ET.parse(path).getroot().iter("FelixTrace"):
        name = tr.findtext("Name") or ""
        if name in out:
            continue
        out[name] = [(float(p.findtext("X")), float(p.findtext("Y"))) for p in tr.iter("Pt_D")]
    return out


def curve_names(ex_bandpass: float, em_bandpass: float) -> tuple[str, str]:
    """The correction curves for these band passes: (MCorrect_<em>nm_O, XCorrect_<ex>nm_O), as EzSpec names them."""
    return f"MCorrect_{int(em_bandpass):02d}nm_O", f"XCorrect_{int(ex_bandpass):02d}nm_O"


def load(ex_bandpass: float, em_bandpass: float, path: Path | None = None, flat_if_missing: bool = False) -> dict:
    """{"m": [(nm, factor)], "x": [(nm, factor)], "file": path or None}. flat_if_missing (the simulator): factors 1
    when the file is not there."""
    path = path or corrections_path()
    m, x = curve_names(ex_bandpass, em_bandpass)
    if not path.exists():
        if flat_if_missing:
            return {"m": [(0.0, 1.0), (2000.0, 1.0)], "x": [(0.0, 1.0), (2000.0, 1.0)], "file": None}
        raise RuntimeError(f"the Duetta's corrections are not at {path} (EzSpec keeps them there): open EzSpec once "
                           "with the Duetta on, or set DUETTAT_CORRECTIONS to a copy (any EzSpec run's folder has one)")
    curves = read_curves(path)
    missing = [n for n in (m, x) if n not in curves]
    if missing:
        raise RuntimeError(f"no {' or '.join(missing)} in {path}: those band passes have no correction")
    return {"m": curves[m], "x": curves[x], "file": str(path)}


def interp(curve: list[tuple[float, float]], at: float) -> float:
    """The curve at `at`, linear between its points, its end values beyond them (numpy.interp's)."""
    xs = [p[0] for p in curve]
    if at <= xs[0]:
        return curve[0][1]
    if at >= xs[-1]:
        return curve[-1][1]
    j = bisect.bisect_right(xs, at)
    (x0, y0), (x1, y1) = curve[j - 1], curve[j]
    return y0 + (y1 - y0) * (at - x0) / (x1 - x0)


def pixels(axis: list[float], lo: float, hi: float, edge: float = EDGE_NM) -> list[int]:
    """The CCD's pixels for an emission range, by rising wavelength: those in [lo - edge, hi + edge]."""
    return sorted((i for i, w in enumerate(axis) if lo - edge <= w <= hi + edge), key=lambda i: axis[i])


def emission(frame: list[float], dark: list[float], ref_ua: float, dark_ref_ua: float, ex_nm: float,
             axis: list[float], pix: list[int], corr: dict) -> list[dict]:
    """One excitation's emission spectrum: [{nm, I, counts, saturated}] over `pix` (EzSpec's formula)."""
    xc = interp(corr["x"], ex_nm)
    den = (ref_ua - dark_ref_ua) * xc
    out = []
    for i in pix:
        sat = frame[i] >= SATURATED
        val = None if den == 0 else (frame[i] - dark[i]) * interp(corr["m"], axis[i]) / den
        out.append({"nm": axis[i], "I": val, "counts": frame[i], "saturated": sat})
    return out


def saturated_ranges(rows: list[dict]) -> list[list[float]]:
    """The emission ranges (nm, [first, last]) where the CCD saturated."""
    out: list[list[float]] = []
    prev = False
    for r in rows:
        if r["saturated"]:
            if prev:
                out[-1][1] = round(r["nm"], 2)
            else:
                out.append([round(r["nm"], 2), round(r["nm"], 2)])
        prev = r["saturated"]
    return out

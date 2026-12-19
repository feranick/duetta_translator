"""absorbance.py: an absorbance spectrum from the detectors' readings, as EzSpec computes it.

Found from EzSpec's own run (`Sample A_AbsTSpec_2026-12-16T10-47-13`: its `Signals.ezspec_data` against its result,
`Sample A_AbsTSpec.ezspec_data`; equal to 2e-16 at all 251 points): each phase's readings less the dark's (one point,
the excitation at 180 nm, the emission shutter closed), the absorbance detector over the reference detector, the
sample's ratio over the blank's:

    A = -log10( ((abs_s - abs_d) / (ref_s - ref_d)) / ((abs_b - abs_d) / (ref_b - ref_d)) )

EzSpec's correction factors (`XCorrect_*`, one per order-sorting zone) scale its "blankCorrected" trace only: they
cancel in A.
"""
from __future__ import annotations

import math


def ratio(ref: float, ab: float, dark_ref: float, dark_abs: float) -> float:
    """The absorbance detector over the reference detector, each less the dark's."""
    return (ab - dark_abs) / (ref - dark_ref)


def spectrum(sample: list[dict], blank: list[dict], dark: dict, blank_dark: dict | None = None,
             low=(), low_why: str = "", keep_missing: bool = False) -> list[dict]:
    """A per wavelength: `sample` and `blank` are points ({nm, ref_ua, abs_ua}, as `acquire.points` gives them),
    `dark` the sample's dark ({ref_ua, abs_ua}), `blank_dark` the blank's (default: `dark`). When `keep_missing` is
    False, wavelengths in both only; when True, every sample wavelength is kept (missing blank -> A None). Wavelengths
    in `low` get A None with `low_why`; any point whose ratio cannot be taken (a reading at or below the dark's,
    including a dark blank reference reading) gets A None and says why."""
    blanks = {p["nm"]: p for p in blank}
    dr, da = dark["ref_ua"], dark["abs_ua"]
    bd = dark if blank_dark is None else blank_dark
    bdr, bda = bd["ref_ua"], bd["abs_ua"]
    out = []
    for s in sample:
        nm = s["nm"]
        b = blanks.get(nm)
        if b is None and not keep_missing:
            continue
        point: dict = {"nm": nm, "A": None}
        if nm in low:
            point["why"] = low_why or "no absorbance here: the blank lets too little light through"
            out.append(point)
            continue
        if b is None:
            point["why"] = f"no absorbance here: {nm!r} not in blank"
            out.append(point)
            continue
        try:
            t = ratio(s["ref_ua"], s["abs_ua"], dr, da) / ratio(b["ref_ua"], b["abs_ua"], bdr, bda)
            if t <= 0:
                raise ValueError(f"transmittance {t:g}")
            point["A"] = -math.log10(t)
        except (ZeroDivisionError, ValueError) as ex:
            point["why"] = f"no absorbance here: {ex}"
        out.append(point)
    return out

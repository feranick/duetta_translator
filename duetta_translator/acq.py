"""acq.py: an acquisition as EzSpec gives it to ICL: phases ("method indexes") of sets, each set `id,value,` pairs.

From EzSpec's own runs (planning.md section 1): `ibl.dll` sends a set as `inst_appendAcqSet ` followed by
`"%1,%2,"` for each (id, value), the id in decimal (QString::arg base 10), ascending (a QMap), the value as text;
EzSpec.log prints the same pairs as `ACQ_PID_<name>(0x<id>),<value>`. The first set of a phase carries every
parameter, the next ones only what changes. An absorbance spectrum scans **downward** from the range's top, in one
set per order-sorting zone (ICL's `inst_osXovers`: 700 and 440 nm): zone 0 at or above 700 nm, zone 1 from 440 to
below 700, zone 2 below 440 (ICL picks the excitation filter for each: 525LP, 410LP, Open). A fluorescence phase
(an emission spectrum, an EEM) is built the same way with the CCD's parameters (`fluorescence_sets`).

Nothing here talks to ICL: it builds the lines, checked against EzSpec's (tests/test_acq.py).
"""
from __future__ import annotations

PID = {   # ACQ_PID_<name>: id (EzSpec.log)
    "METHOD_INDEX": 0x0, "EXC_MONO": 0x1, "EXC_SLIT": 0x2, "EMI_SLIT_1": 0x3, "EXC_POL": 0x5, "EMI_POL_1": 0x6,
    "EMI_FW_1": 0x9, "EXC_SHUTTER": 0xb, "EMI_SHUTTER_1": 0xc, "SCAN_COUNT": 0xf, "TIME_STEP": 0x10,
    "WL_STEP": 0x11, "INTG_TIME": 0x12, "ORDERSORT_ZONE": 0x13, "COL_CCD": 0x80, "COL_REF": 0x81, "COL_TRANS": 0x82,
    "COL_AUX": 0x83, "COL_TEMP": 0x84, "COL_PROBE": 0x85, "COL_SETPOINT": 0x86, "ENABLE_TRIGIN": 0x87,
    "TEMP_TYPE": 0x89, "CCD_BINSIZE": 0x96, "CCD_BIN2WAVE": 0x97, "CCD_INTG_TIME": 0x98, "CCD_TRIG_MODE": 0x99,
    "ACQ_STARTMODE": 0x9a, "ACQ_AVG_MODE": 0x9b, "ACQ_AVG_COUNT": 0x9c, "REPEAT_TIME": 0x9d, "REPEAT_COUNT": 0x9e,
    "INTERVAL_TIME": 0x9f, "STIRRER_ON": 0xa1, "SHUTTER_MODE": 0xa3, "AUX_MODE": 0xa4, "ENABLE_EVENTS": 0xa7,
}
NAME = {v: k for k, v in PID.items()}
XOVERS = (700.0, 440.0)          # ICL's inst_osXovers[0], [1] (read 2026-12-15/16)
BANDPASSES = (1, 2, 3, 5, 10, 20)


def _zone(wl: float, xovers=XOVERS) -> int:
    return 0 if wl >= xovers[0] else 1 if wl >= xovers[1] else 2


def _num(x: float):
    return int(x) if float(x).is_integer() else x


def _zones(wls: list[float], xovers=XOVERS) -> list[tuple[int, list[float]]]:
    """Wavelengths (downward) grouped in runs of one order-sorting zone each."""
    zones: list[tuple[int, list[float]]] = []
    for wl in wls:
        z = _zone(wl, xovers)
        if zones and zones[-1][0] == z:
            zones[-1][1].append(wl)
        else:
            zones.append((z, [wl]))
    return zones


def _common(method_index: int, us: int, ccd: dict | None) -> dict:
    """What the first set of every phase carries besides the wavelengths (EzSpec's values); `ccd`: the CCD's own
    (fluorescence) or None (absorbance: the CCD off)."""
    s = {"METHOD_INDEX": method_index, "COL_CCD": 1 if ccd else 0, "COL_REF": 1, "COL_TRANS": 1, "COL_AUX": 0,
         "COL_TEMP": 0, "COL_PROBE": 0, "COL_SETPOINT": 0, "ENABLE_TRIGIN": 1, "TEMP_TYPE": 5, "ACQ_STARTMODE": 1,
         "ACQ_AVG_MODE": 0, "ACQ_AVG_COUNT": 1, "REPEAT_TIME": 0, "REPEAT_COUNT": 1, "INTERVAL_TIME": 0,
         "STIRRER_ON": 0, "SHUTTER_MODE": "Auto", "AUX_MODE": 1, "ENABLE_EVENTS": 0, "INTG_TIME": us}
    if ccd:
        s.update(ccd)
    return s


def _ccd(us: int, em_bandpass: float) -> dict:
    """The CCD's parameters in a fluorescence set (EzSpec's EM and EEM runs, 2026-12-17): one pixel a bin, its
    wavelengths from its calibration, triggered by the scan, integrating as long as the detectors."""
    return {"EMI_SLIT_1": _num(em_bandpass), "CCD_BINSIZE": 1, "CCD_BIN2WAVE": 1, "CCD_INTG_TIME": us,
            "CCD_TRIG_MODE": 1}


def _check_bandpass(*bps: float) -> None:
    for bp in bps:
        if isinstance(bp, bool) or bp not in BANDPASSES:
            raise ValueError(f"band pass {bp} nm is not one of {BANDPASSES}")


def absorbance_sets(start: float, end: float, step: float, integration_s: float, bandpass: float,
                    method_index: int = 0, xovers=XOVERS) -> list[dict]:
    """One phase of an absorbance spectrum (sample or blank), as EzSpec builds it: a list of sets, each a dict of
    {PID name: value} in EzSpec's order. start < end (nm), step (nm), integration (s), band pass (nm)."""
    if not (start < end and step > 0):
        raise ValueError("start below end, a positive step")
    _check_bandpass(bandpass)
    n = int(round((end - start) / step)) + 1
    wls = [end - i * step for i in range(n)]                   # downward from the top, as EzSpec
    us = int(round(integration_s * 1e6))
    sets = []
    for i, (z, pts) in enumerate(_zones(wls, xovers)):
        if i == 0:
            s = {"EXC_MONO": _num(pts[0]), "EXC_SLIT": _num(bandpass), "EXC_POL": "Open", "EMI_POL_1": "Open",
                 "EMI_FW_1": "Open", "SCAN_COUNT": len(pts), "WL_STEP": _num(step), "ORDERSORT_ZONE": z,
                 **_common(method_index, us, None)}
        else:
            s = {"METHOD_INDEX": method_index, "EXC_MONO": _num(pts[0]), "SCAN_COUNT": len(pts),
                 "WL_STEP": _num(step), "INTG_TIME": us, "ORDERSORT_ZONE": z, "REPEAT_TIME": 0,
                 "REPEAT_COUNT": 1, "INTERVAL_TIME": 0}
        sets.append(s)
    return sets


def fluorescence_sets(ex_start: float, ex_end: float, ex_step: float, integration_s: float, ex_bandpass: float,
                      em_bandpass: float, method_index: int = 0, xovers=XOVERS) -> list[dict]:
    """One phase of a fluorescence measurement, as EzSpec builds it (its EM and EEM runs of 2026-12-17): the CCD
    takes an emission spectrum at each excitation. ex_start == ex_end: an emission spectrum, one set of one point
    (`TIME_STEP` 0, no `WL_STEP`); else an EEM, the excitation scanned downward from ex_end by ex_step, one set per
    order-sorting zone, as an absorbance scan's."""
    _check_bandpass(ex_bandpass, em_bandpass)
    us = int(round(integration_s * 1e6))
    first = {"EXC_SLIT": _num(ex_bandpass), "EXC_POL": "Open", "EMI_POL_1": "Open", "EMI_FW_1": "Open"}
    if ex_start == ex_end:
        return [{"EXC_MONO": _num(ex_end), **first, "SCAN_COUNT": 1, "TIME_STEP": 0,
                 "ORDERSORT_ZONE": _zone(ex_end, xovers), **_common(method_index, us, _ccd(us, em_bandpass))}]
    if not (ex_start < ex_end and ex_step > 0):
        raise ValueError("ex_start below ex_end, a positive step")
    n = int(round((ex_end - ex_start) / ex_step)) + 1
    wls = [ex_end - i * ex_step for i in range(n)]
    sets = []
    for i, (z, pts) in enumerate(_zones(wls, xovers)):
        if i == 0:
            s = {"EXC_MONO": _num(pts[0]), **first, "SCAN_COUNT": len(pts), "WL_STEP": _num(ex_step),
                 "ORDERSORT_ZONE": z, **_common(method_index, us, _ccd(us, em_bandpass))}
        else:
            s = {"METHOD_INDEX": method_index, "EXC_MONO": _num(pts[0]), "SCAN_COUNT": len(pts),
                 "WL_STEP": _num(ex_step), "INTG_TIME": us, "ORDERSORT_ZONE": z, "REPEAT_TIME": 0,
                 "REPEAT_COUNT": 1, "INTERVAL_TIME": 0}
        sets.append(s)
    return sets


def dark_set(integration_s: float, bandpass: float, method_index: int = 1, em_bandpass: float | None = None) -> dict:
    """The dark phase EzSpec measures with every run: excitation at 180 nm, emission shutter closed, one point. With
    em_bandpass (a fluorescence run's), the CCD reads too and `TIME_STEP` 0 replaces `WL_STEP` 1 (EzSpec's)."""
    _check_bandpass(bandpass, *(() if em_bandpass is None else (em_bandpass,)))
    us = int(round(integration_s * 1e6))
    s = {"EXC_MONO": 180, "EXC_SLIT": _num(bandpass), "EXC_POL": "Open", "EMI_POL_1": "Open", "EMI_FW_1": "Open",
         "EXC_SHUTTER": "Open", "EMI_SHUTTER_1": "Closed", "SCAN_COUNT": 1, "ORDERSORT_ZONE": 2,
         **_common(method_index, us, None if em_bandpass is None else _ccd(us, em_bandpass)),
         "SHUTTER_MODE": "Manual"}
    if em_bandpass is None:
        s["WL_STEP"] = 1
    else:
        s["TIME_STEP"] = 0
    return s


def command(s: dict) -> str:
    """The `inst_appendAcqSet` line for one set: ids ascending, decimal, `id,value,` each (ibl.dll's format)."""
    pairs = sorted((PID[k], v) for k, v in s.items())
    return "inst_appendAcqSet " + "".join(f"{i},{v}," for i, v in pairs)


def ezspec_lines(s: dict) -> list[str]:
    """The set as EzSpec.log prints it (`ACQ_PID_<name>(0x<id>),<value>`): to compare with EzSpec's own runs."""
    return [f"ACQ_PID_{NAME[i]}({hex(i)}),{v}" for i, v in sorted((PID[k], v) for k, v in s.items())]

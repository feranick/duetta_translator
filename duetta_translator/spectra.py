"""spectra.py: the study kinds `blank` and `absorbance` (planning.md section 2; Nicola 2026-12-16 17:40), and the
fluorescence kinds `emission` and `eem` (below; fluorescence.py).

A `blank` study measures the blank in the holder (its phase over the range, then the dark: one point at 180 nm, the
emission shutter closed, as EzSpec's) and keeps it (DUETTAT_HOME/blanks/<id>.json). An `absorbance` study measures
the sample in the holder over the blank's range, with its own dark, and gives A per nm from it and the blank
(`absorbance.spectrum`: EzSpec's formula). One cuvette per request: the go-ahead asks the person to put it in, once
per request (labt's go-ahead), so a blank and each sample are requests of their own, in that order.

The readings go to a CSV beside the blank's file or in DUETTAT_OUT/spectra; the chat gets the spectrum (compacted
when long) and the file's path.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from lab_translator import store

from . import absorbance, acq, config

PARAMS = ("start_nm", "end_nm", "step_nm", "integration_s", "band_pass_nm")
DEFAULTS = {"step_nm": 2.0, "integration_s": 0.05, "band_pass_nm": 5.0}     # EzSpec's run of 2026-12-16 (Nicola's)
# Where the blank's absorbance detector, less its dark, is under this share of its largest, too little light passes
# the blank for an absorbance (2026-12-17 14:11, a 250-1000 nm blank: 250-285 nm at its dark to within 0.0016 µA, the
# sample's A there -0.08 to +0.60; 290 nm 0.4 %, 295 nm 1.6 %, 300 nm 7 %): those points get no A.
LOW_BLANK = 0.01


def low_light(points: list[dict], dark: dict, share: float = LOW_BLANK) -> set:
    """The wavelengths where the blank lets too little light through (its absorbance detector less its dark under
    `share` of its largest)."""
    net = {q["nm"]: q["abs_ua"] - dark["abs_ua"] for q in points}
    top = max(net.values(), default=0.0)
    return {nm for nm, v in net.items() if top <= 0 or v < share * top}


def _ranges(nms) -> list[list[float]]:
    """Sorted wavelengths as [first, last] runs of neighbours."""
    out: list[list[float]] = []
    xs = sorted(nms)
    if not xs:
        return out
    step = min((b - a for a, b in zip(xs, xs[1:])), default=0) or 1
    for x in xs:
        if out and x - out[-1][1] <= step * 1.01:
            out[-1][1] = x
        else:
            out.append([x, x])
    return out


def blanks_dir() -> Path:
    return config.home() / "blanks"


def spectra_dir() -> Path:
    return config.out_dir() / "spectra"


def params(study: dict) -> dict:
    return {k: float(study[k]) if k in study else DEFAULTS[k] for k in PARAMS}


def phases(p: dict) -> tuple[list[dict], list[dict]]:
    """(the scan's sets, the dark's) for these parameters, as EzSpec builds them."""
    scan = acq.absorbance_sets(p["start_nm"], p["end_nm"], p["step_nm"], p["integration_s"], p["band_pass_nm"], 0)
    dark = [acq.dark_set(p["integration_s"], p["band_pass_nm"], 0)]
    return scan, dark


def _csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [",".join(cols)] + [",".join("" if r.get(c) is None else f"{r[c]:.6g}" if isinstance(r[c], float)
                                         else str(r[c]) for c in cols) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _readings(points: list[dict]) -> list[dict]:
    return [{k: p[k] for k in ("nm", "ref_ua", "abs_ua", "ms")} for p in points]


def measure_blank(inst, study: dict, stopped) -> dict:
    p = params(study)
    scan, dark = phases(p)
    ctx = {"kind": "blank", "label": study.get("label") or "blank"}
    s = inst.measure(scan, stopped, {**ctx, "phase": "scan"})
    d = inst.measure(dark, stopped, {**ctx, "phase": "dark"})
    bid = time.strftime("%Y%m%d_%H%M%S")
    blank = {"id": bid, "time": time.time(), "params": p, "label": study.get("label") or "blank",
             "points": _readings(s["points"]), "dark": _readings(d["points"])[0]}
    blanks_dir().mkdir(parents=True, exist_ok=True)
    store.write_json(blanks_dir() / f"{bid}.json", blank)
    csv = spectra_dir() / f"{bid}_blank.csv"
    _csv(csv, blank["points"], ["nm", "ref_ua", "abs_ua", "ms"])
    meta = {"kind": "blank", "label": blank["label"], "blank": bid, "readings_file": str(csv),
            **{k: p[k] for k in PARAMS}, "dark_ref_ua": blank["dark"]["ref_ua"], "dark_abs_ua": blank["dark"]["abs_ua"]}
    x = [q["nm"] for q in blank["points"]]
    plot = {"title": f"blank: {blank['label']}", "unit": "µA", "x_label": "nm", "meta": meta,
            "series": [{"name": "reference detector", "x": x, "y": [q["ref_ua"] for q in blank["points"]]},
                       {"name": "absorbance detector", "x": x, "y": [q["abs_ua"] for q in blank["points"]]}]}
    low = low_light(blank["points"], blank["dark"])
    out = {"plot": plot, "blank": bid, "label": blank["label"], "points": len(blank["points"]), **{k: p[k] for k in PARAMS},
           "dark_ref_ua": blank["dark"]["ref_ua"], "dark_abs_ua": blank["dark"]["abs_ua"],
           "readings_file": str(csv), "scan_s": s.get("seconds")}
    if low:
        out["too_little_light_nm"] = _ranges(low)          # the blank's own: no absorbance there for its samples
    if "initialized_s" in s:
        out["initialized_s"] = s["initialized_s"]
    return out


def find_blank(bid: str | None) -> dict:
    """The blank by its id, or the newest one."""
    d = blanks_dir()
    if bid:
        b = store.read_json(d / f"{bid}.json")
        if not b:
            raise RuntimeError(f"no blank {bid!r} (blanks are kept on the PC: measure one with a `blank` study)")
        return b
    files = sorted(d.glob("*.json")) if d.exists() else []
    if not files:
        raise RuntimeError("no blank measured yet: measure one first, with a `blank` study (its own request)")
    return store.read_json(files[-1])


def measure_sample(inst, study: dict, stopped) -> dict:
    b = find_blank(study.get("blank"))
    p = b["params"]
    scan, dark = phases(p)
    ctx = {"kind": "absorbance", "label": study.get("label") or "sample", "blank": b["id"]}
    s = inst.measure(scan, stopped, {**ctx, "phase": "scan"})
    d = inst.measure(dark, stopped, {**ctx, "phase": "dark"})
    sample = _readings(s["points"])
    sdark = _readings(d["points"])[0]
    # each ratio less its own run's dark (EzSpec: one dark per run; the blank's dark kept with it)
    bd = b["dark"]
    ratio_b = {q["nm"]: absorbance.ratio(q["ref_ua"], q["abs_ua"], bd["ref_ua"], bd["abs_ua"]) for q in b["points"]}
    low = low_light(b["points"], bd)
    spectrum = []
    for q in sample:
        point = {"nm": q["nm"], "A": None}
        if q["nm"] in low:
            point["why"] = f"no absorbance here: the blank lets too little light through (under {LOW_BLANK:.0%} of its most)"
            spectrum.append(point)
            continue
        try:
            t = absorbance.ratio(q["ref_ua"], q["abs_ua"], sdark["ref_ua"], sdark["abs_ua"]) / ratio_b[q["nm"]]
            if t <= 0:
                raise ValueError(f"transmittance {t:g}")
            import math
            point["A"] = -math.log10(t)
        except (KeyError, ZeroDivisionError, ValueError) as ex:
            point["why"] = f"no absorbance here: {ex}"
        spectrum.append(point)
    label = study.get("label") or "sample"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    csv = spectra_dir() / f"{stamp}_{''.join(c for c in label if c.isalnum() or c in '-_') or 'sample'}.csv"
    rows = [{**q, "A": sp["A"]} for q, sp in zip(sample, spectrum)]
    _csv(csv, rows, ["nm", "A", "ref_ua", "abs_ua", "ms"])
    out = {"label": label, "blank": b["id"], "blank_age_min": round((time.time() - b["time"]) / 60, 1),
           **{k: p[k] for k in PARAMS}, "points": len(spectrum),
           "spectrum": [{"nm": q["nm"], "A": None if q["A"] is None else round(q["A"], 5)} for q in spectrum],
           "dark_ref_ua": sdark["ref_ua"], "dark_abs_ua": sdark["abs_ua"], "file": str(csv),
           "scan_s": s.get("seconds")}
    good = [q for q in spectrum if q["A"] is not None]
    out["plot"] = {"title": f"absorbance: {label}", "unit": "A", "x_label": "nm",
                   "series": [{"name": "A", "x": [q["nm"] for q in good], "y": [q["A"] for q in good]}],
                   "meta": {"kind": "absorbance", "label": label, "blank": b["id"], "blank_age_min": out["blank_age_min"],
                            "file": str(csv), **{k: p[k] for k in PARAMS}}}
    gaps = [q["nm"] for q in spectrum if q["A"] is None]
    if gaps:
        out["no_absorbance_nm"] = _ranges(gaps)
        out["no_absorbance_why"] = sorted({q["why"] for q in spectrum if q.get("why")})
    if "initialized_s" in s:
        out["initialized_s"] = s["initialized_s"]
    return out


# ---------------------------------------------------------------- fluorescence: emission and eem (fluorescence.py)

FL_DEFAULTS = {"integration_s": 0.05, "ex_band_pass_nm": 5.0, "em_band_pass_nm": 5.0, "ex_step_nm": 10.0}  # EzSpec's
FL_KEYS = {"emission": ("excitation_nm", "em_start_nm", "em_end_nm", "integration_s", "ex_band_pass_nm",
                        "em_band_pass_nm"),
           "eem": ("ex_start_nm", "ex_end_nm", "ex_step_nm", "em_start_nm", "em_end_nm", "integration_s",
                   "ex_band_pass_nm", "em_band_pass_nm")}


def fl_params(study: dict) -> dict:
    k = study["kind"]
    p = {key: float(study[key]) if key in study else FL_DEFAULTS[key] for key in FL_KEYS[k]}
    if k == "emission":
        p.update(ex_start_nm=p["excitation_nm"], ex_end_nm=p["excitation_nm"], ex_step_nm=1.0)
    return p


def fl_phases(p: dict) -> tuple[list[dict], list[dict]]:
    """(the scan's sets, the dark's) for these parameters, as EzSpec builds them."""
    scan = acq.fluorescence_sets(p["ex_start_nm"], p["ex_end_nm"], p["ex_step_nm"], p["integration_s"],
                                 p["ex_band_pass_nm"], p["em_band_pass_nm"], 0)
    dark = [acq.dark_set(p["integration_s"], p["ex_band_pass_nm"], 1, p["em_band_pass_nm"])]
    return scan, dark


def _safe(label: str, default: str) -> str:
    return "".join(c for c in label if c.isalnum() or c in "-_") or default


def _fluorescence(inst, study: dict, stopped) -> tuple[dict, list[tuple[float, list[dict]]], dict, dict]:
    """Both phases measured and computed: (params, [(ex, rows)], the dark's point, corrections)."""
    from . import fluorescence
    from .instrument import Simulated
    p = fl_params(study)
    corr = fluorescence.load(p["ex_band_pass_nm"], p["em_band_pass_nm"], flat_if_missing=isinstance(inst, Simulated))
    scan, dark = fl_phases(p)
    ctx = {"kind": study["kind"], "label": study.get("label") or "sample",
           "em_nm": [p["em_start_nm"], p["em_end_nm"]]}
    s = inst.measure(scan, stopped, {**ctx, "phase": "scan"})
    d = inst.measure(dark, stopped, {**ctx, "phase": "dark"})
    axis = s.get("ccd_nm")
    pix = fluorescence.pixels(axis, p["em_start_nm"], p["em_end_nm"])
    dp = d["points"][0]
    spectra_ = [(q["nm"], fluorescence.emission(q["ccd"], dp["ccd"], q["ref_ua"], dp["ref_ua"], q["nm"], axis, pix,
                                                corr)) for q in s["points"]]
    meta = {"scan_s": s.get("seconds"), "dark_ref_ua": dp["ref_ua"], "ref_ua": {q["nm"]: q["ref_ua"] for q in s["points"]},
            "initialized_s": s.get("initialized_s")}
    return p, spectra_, meta, corr


def _away(ex: float, em: float, p: dict) -> bool:
    """Away from the excitation's own scatter (first and second order: em near ex or 2 ex, within the two band
    passes): where a peak is looked for."""
    w = p["ex_band_pass_nm"] + p["em_band_pass_nm"]
    return abs(em - ex) > w and abs(em - 2 * ex) > w


PEAK_RULE = ("the largest intensity away from the excitation's scatter (emission within the two band passes' sum of "
             "the excitation or twice it) and from saturated pixels")


PLOT_POINTS = 60_000            # an EEM's plot page at most this many points in all (every pixel stays in its CSV)


def _thin(rows: list[dict], n_series: int) -> list[dict]:
    """One excitation's plotted points: unsaturated, every k-th pixel so that all series hold about PLOT_POINTS."""
    k = max(1, -(-len(rows) * n_series // PLOT_POINTS))
    return [r for r in rows[::k] if not r["saturated"] and r["I"] is not None]


def _round(v):
    return None if v is None else float(f"{v:.5g}")


def measure_emission(inst, study: dict, stopped) -> dict:
    from . import fluorescence
    p, specs, meta, corr = _fluorescence(inst, study, stopped)
    ex, rows = specs[0]
    label = study.get("label") or "sample"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    csv = spectra_dir() / f"{stamp}_{_safe(label, 'sample')}_em{ex:g}.csv"
    _csv(csv, [{**r, "nm": round(r["nm"], 4), "saturated": int(r["saturated"])} for r in rows],
         ["nm", "I", "counts", "saturated"])
    sat = fluorescence.saturated_ranges(rows)
    good = [r for r in rows if not r["saturated"] and r["I"] is not None]
    peak = max((r for r in good if _away(ex, r["nm"], p)), key=lambda r: r["I"], default=None)
    out = {"label": label, "excitation_nm": ex, **{k: p[k] for k in FL_KEYS["emission"]},
           "points": len(rows), "unit": fluorescence.UNIT,
           "spectrum": [{"nm": round(r["nm"], 2), "I": None if r["saturated"] else _round(r["I"])} for r in rows],
           "ref_ua": meta["ref_ua"][ex], "dark_ref_ua": meta["dark_ref_ua"], "file": str(csv),
           "corrections": corr["file"] or "none (simulated: factors 1)", "scan_s": meta["scan_s"]}
    if peak:
        out["peak"] = {"nm": round(peak["nm"], 2), "I": _round(peak["I"]), "rule": PEAK_RULE}
    if sat:
        out["saturated_nm"] = sat
        out["saturated_why"] = ("the CCD saturated (65535 counts) there: no intensity given (the file keeps the "
                                "computed one, flagged); a shorter integration or a narrower band pass lowers it")
    if meta.get("initialized_s") is not None:
        out["initialized_s"] = meta["initialized_s"]
    out["plot"] = {"title": f"emission: {label}, excited at {ex:g} nm", "unit": fluorescence.UNIT, "x_label": "nm",
                   "series": [{"name": f"Ex. {ex:g} nm", "x": [round(r["nm"], 3) for r in good],
                               "y": [r["I"] for r in good]}],
                   "meta": {"kind": "emission", "label": label, "file": str(csv),
                            **{k: p[k] for k in FL_KEYS["emission"]}}}
    return out


def measure_eem(inst, study: dict, stopped) -> dict:
    from . import fluorescence
    p, specs, meta, corr = _fluorescence(inst, study, stopped)
    label = study.get("label") or "sample"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = spectra_dir() / f"{stamp}_{_safe(label, 'sample')}_eem"
    exs = sorted(ex for ex, _ in specs)
    by_ex = {ex: rows for ex, rows in specs}
    ems = [r["nm"] for r in specs[0][1]]
    # the matrix: one row per emission wavelength, one column per excitation (ascending), EzSpec's numbers
    cols = ["em_nm"] + [f"ex_{ex:g}" for ex in exs]
    rows_i = [{"em_nm": round(em, 4), **{f"ex_{ex:g}": by_ex[ex][j]["I"] for ex in exs}} for j, em in enumerate(ems)]
    rows_c = [{"em_nm": round(em, 4), **{f"ex_{ex:g}": by_ex[ex][j]["counts"] for ex in exs}} for j, em in enumerate(ems)]
    _csv(base.with_suffix(".csv"), rows_i, cols)
    _csv(base.with_name(base.name + "_counts.csv"), rows_c, cols)
    good = [(ex, r) for ex in exs for r in by_ex[ex] if not r["saturated"] and r["I"] is not None
            and _away(ex, r["nm"], p)]
    peak = max(good, key=lambda t: t[1]["I"], default=None)
    sat = {f"{ex:g}": fluorescence.saturated_ranges(by_ex[ex]) for ex in exs}
    sat = {k: v for k, v in sat.items() if v}
    out = {"label": label, **{k: p[k] for k in FL_KEYS["eem"]}, "excitations": len(exs), "emission_points": len(ems),
           "unit": fluorescence.UNIT, "file": str(base.with_suffix(".csv")),
           "counts_file": str(base.with_name(base.name + "_counts.csv")),
           "file_layout": "one row per emission nm, one column per excitation nm (ex_<nm>)",
           "corrections": corr["file"] or "none (simulated: factors 1)", "dark_ref_ua": meta["dark_ref_ua"],
           "scan_s": meta["scan_s"]}
    if peak:
        out["peak"] = {"ex_nm": peak[0], "em_nm": round(peak[1]["nm"], 2), "I": _round(peak[1]["I"]), "rule": PEAK_RULE}
    if sat:
        out["saturated_nm"] = sat
        out["saturated_why"] = ("the CCD saturated (65535 counts) at these emission ranges, per excitation (nm): "
                                "mostly the excitation's own scatter; the plot leaves them out, the file keeps them")
    if meta.get("initialized_s") is not None:
        out["initialized_s"] = meta["initialized_s"]
    out["plot"] = {"title": f"EEM: {label} (one emission spectrum per excitation)",  # labt's pages: lines only "unit": fluorescence.UNIT,
                   "x_label": "emission nm",
                   "series": [{"name": f"Ex. {ex:g} nm",
                               "x": [round(r["nm"], 3) for r in _thin(by_ex[ex], len(exs))],
                               "y": [_round(r["I"]) for r in _thin(by_ex[ex], len(exs))]}
                              for ex in exs],
                   "meta": {"kind": "eem", "label": label, "file": out["file"], **{k: p[k] for k in FL_KEYS["eem"]}}}
    return out

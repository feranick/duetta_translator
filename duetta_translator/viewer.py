"""viewer.py: what the view window draws (labt's lab_translator.viewer: `duettat view`, Start > duettat), the
spectrum live as it is measured.

As ls6t's status window draws its latest spectrum (Nicola, 2026-12-17: beside the session window, not in it; the
window itself is every translator's, so labt's: planning.md). While a
phase runs, its points as they arrive: the session window records ICL's data channel (iclhost.py) and the phase says
where it began in that record (measure.write_live: `DUETTAT_HOME/icl/live.json`); a sample's scan is drawn as its
absorbance against its blank as the points come (less the blank's dark until its own is read), a blank's (and any
dark's) as its two detectors. Otherwise the newest finished spectrum: a sample's A, or a blank's detectors (the CSVs
in DUETTAT_OUT/spectra).

Read only: it reads files, never ICL or the instrument. `collect()` gathers what is drawn, without tkinter (tested):
{title, unit, series: [{name, x, y}], points, expected, live, time, note?, file?}. A fluorescence phase live: the
CCD's newest spectrum (raw counts); its result: the corrected emission spectrum, or an EEM's one per excitation.
"""
from __future__ import annotations

import csv
import math
import time
from pathlib import Path

from lab_translator import store

from . import acquire, measure, spectra

def _series_ccd(info: dict, out: dict) -> dict:
    """A fluorescence phase live: the CCD's newest spectrum, its raw counts over the emission range (the corrected
    intensity needs the dark, read last)."""
    if info.get("points") is not None:                       # the simulator's
        axis, frames = info.get("ccd_nm"), [p.get("ccd") for p in info["points"] if p.get("ccd")]
        exs = [p["nm"] for p in info["points"]]
    else:
        try:
            with open(info["file"], "rb") as f:
                f.seek(int(info.get("offset") or 0))
                raw = f.read()
        except (OSError, KeyError):
            raw = b""
        ccd = acquire.frames(raw)
        axis, frames = ccd["nm"], ccd["frames"]
        exs = [p["nm"] for p in acquire.points(raw)]
    if not axis or not frames:
        return {**out, "unit": "counts", "series": []}
    lo, hi = (info.get("em_nm") or [min(axis), max(axis)])[:2]
    idx = sorted((i for i, w in enumerate(axis) if lo <= w <= hi), key=lambda i: axis[i])
    if info.get("kind") == "eem" and info.get("phase") == "scan" and len(info.get("ex_nm") or []) > 1:
        # the matrix filling up, an excitation a row as it is measured (raw counts; the rest not yet: no value)
        got = {ex: fr for ex, fr in zip(exs, frames)}
        ys = sorted(float(e) for e in info["ex_nm"])
        return {**out, "kind": "map", "unit": "counts", "x_label": "emission (nm)", "y_label": "excitation (nm)",
                "points": len(frames), "x": [axis[i] for i in idx], "y": ys,
                "z": [[got[e][i] for i in idx] if e in got else [None] * len(idx) for e in ys],
                "note": "the CCD's raw counts, an excitation a row as measured; the result is corrected (counts/µA)"}
    ex = exs[len(frames) - 1] if len(exs) >= len(frames) else None
    name = f"Ex. {ex:g} nm" if ex is not None and ex >= 200 else "dark" if ex is not None else "CCD"
    return {**out, "unit": "counts", "points": len(frames),
            "series": [{"name": name, "x": [axis[i] for i in idx], "y": [frames[-1][i] for i in idx]}],
            "note": "the CCD's raw counts of the newest excitation; the result is corrected (counts/µA)"}


def _series_live(info: dict) -> dict:
    if info.get("kind") in ("emission", "eem"):
        return _series_ccd(info, {
            "title": f"{info.get('label') or info.get('kind')}: {info.get('kind')} {info.get('phase') or 'scan'}"
                     f" {'(measuring)' if not info.get('done') else '(done)' if not info.get('stopped') else '(stopped)'}",
            "expected": info.get("expected"), "live": not info.get("done"),
            "time": time.strftime("%H:%M:%S", time.localtime(info.get("started") or time.time()))})
    if info.get("points") is not None:                       # the simulator writes its points whole
        pts = info["points"]
    else:
        try:
            with open(info["file"], "rb") as f:
                f.seek(int(info.get("offset") or 0))
                pts = acquire.points(f.read())
        except (OSError, KeyError):
            pts = []
    out = {"title": f"{info.get('label') or info.get('kind') or 'phase'}: {info.get('phase') or 'scan'}"
                    f" {'(measuring)' if not info.get('done') else '(done)' if not info.get('stopped') else '(stopped)'}",
           "points": len(pts), "expected": info.get("expected"), "live": not info.get("done"),
           "time": time.strftime("%H:%M:%S", time.localtime(info.get("started") or time.time()))}
    if info.get("kind") == "absorbance" and info.get("phase") == "scan" and info.get("blank") and pts:
        try:
            b = spectra.find_blank(info["blank"])
            d = b["dark"]
            low = spectra.low_light(b["points"], d)
            ratio_b = {q["nm"]: (q["abs_ua"] - d["abs_ua"]) / (q["ref_ua"] - d["ref_ua"])
                       for q in b["points"] if q["ref_ua"] != d["ref_ua"]}
            xs, ys = [], []
            for p in pts:
                rb = None if p["nm"] in low else ratio_b.get(p["nm"])
                r = (p["abs_ua"] - d["abs_ua"]) / (p["ref_ua"] - d["ref_ua"]) if p["ref_ua"] != d["ref_ua"] else None
                if rb and r and r / rb > 0:
                    xs.append(p["nm"])
                    ys.append(-math.log10(r / rb))
            out.update(unit="A", series=[{"name": "A", "x": xs, "y": ys}],
                       note="live A uses the blank's dark; the result uses this run's own")
            return out
        except (RuntimeError, KeyError, ZeroDivisionError, TypeError):
            pass
    out.update(unit="µA", series=[{"name": "reference", "x": [p["nm"] for p in pts], "y": [p["ref_ua"] for p in pts]},
                                  {"name": "absorbance detector", "x": [p["nm"] for p in pts],
                                   "y": [p["abs_ua"] for p in pts]}])
    return out


def _series_file(path: Path) -> dict:
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    x = [float(r["nm"]) for r in rows] if rows and "nm" in rows[0] else []
    out = {"title": path.stem, "points": len(rows), "live": False,
           "time": time.strftime("%H:%M:%S", time.localtime(path.stat().st_mtime))}
    if rows and "em_nm" in rows[0]:                          # an EEM's matrix: a map (rows emission, columns ex_<nm>)
        cols = [c for c in rows[0] if c.startswith("ex_")]
        sat = set()                                          # saturated pixels (its counts' file): no value, as the page
        counts = path.with_name(path.stem + "_counts.csv")
        if counts.exists():
            with open(counts, encoding="utf-8", newline="") as fh:
                for j, r in enumerate(csv.DictReader(fh)):
                    sat |= {(c, j) for c in cols if r.get(c) not in (None, "") and float(r[c]) >= acquire.SATURATED}
        rows = [{c: ("" if (c, j) in sat else v) for c, v in r.items()} for j, r in enumerate(rows)]
        out.update(kind="map", unit="counts/µA", x_label="emission (nm)", y_label="excitation (nm)",
                   x=[float(r["em_nm"]) for r in rows], y=[float(c[3:]) for c in cols],
                   z=[[float(r[c]) if r.get(c) not in (None, "") else None for r in rows] for c in cols])
        out.pop("series", None)
        return out
    if rows and "I" in rows[0]:                              # an emission spectrum
        pairs = [(a, float(r["I"])) for a, r in zip(x, rows) if r.get("I") not in (None, "") and r.get("saturated") != "1"]
        out.update(unit="counts/µA", series=[{"name": "I", "x": [a for a, _ in pairs], "y": [b for _, b in pairs]}])
        return out
    if rows and "A" in rows[0]:
        pairs = [(a, float(r["A"])) for a, r in zip(x, rows) if r.get("A") not in (None, "")]
        out.update(unit="A", series=[{"name": "A", "x": [a for a, _ in pairs], "y": [b for _, b in pairs]}])
    else:
        out.update(unit="µA", series=[{"name": "reference", "x": x, "y": [float(r["ref_ua"]) for r in rows]},
                                      {"name": "absorbance detector", "x": x, "y": [float(r["abs_ua"]) for r in rows]}])
    return out


def collect() -> dict:
    """What the window draws now: the running phase (live) when one is, else the newest finished spectrum."""
    info = store.read_json(measure.live_path()) or {}
    files = sorted((p for p in spectra.spectra_dir().glob("*.csv") if not p.stem.endswith("_counts")),
                   key=lambda p: p.stat().st_mtime) \
        if spectra.spectra_dir().exists() else []
    newest = files[-1] if files else None
    if info and not info.get("done") and time.time() - float(info.get("updated") or 0) < 3600:
        if info.get("phase") == "dark":                  # its one point: the scan just measured stays drawn
            scan = store.read_json(measure.live_path().with_name("live_scan.json")) or {}
            if scan and scan.get("label") == info.get("label"):
                v = _series_live({**scan, "done": True})
                return {**v, "title": f"{scan.get('label')}: the dark (measuring), after its scan",
                        "live": True, "expected": None}
        return _series_live(info)
    if newest is not None:
        return {**_series_file(newest), "file": str(newest)}
    return {"title": "no spectrum yet", "series": [], "points": 0, "live": False}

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
import os
import time
from pathlib import Path

from lab_translator import store

from . import acquire, iclhost, spectra

_EMPTY = {"title": "no spectrum yet", "series": [], "points": 0, "live": False}
_FILE_CACHE: tuple[tuple, dict] | None = None
_BLANK_CACHE: tuple[tuple, tuple[dict, set, dict]] | None = None
_STREAM_CACHE: dict = {}


def _stat_key(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


def _read_stream(file_path: str, offset: int, want_frames: bool, started=None) -> tuple[list[dict], dict]:
    """Incremental single-pass read of ICL's recorded binary channel from `offset`."""
    try:
        st = Path(file_path).stat()
    except OSError:
        return [], {"nm": None, "frames": []}
    cur_size, cur_mtime = st.st_size, st.st_mtime_ns
    c = _STREAM_CACHE
    same = (c.get("file") == file_path and c.get("offset") == offset
            and c.get("want_frames") == want_frames and c.get("started") == started
            and cur_size >= c.get("pos", -1)
            and not (cur_size == c.get("pos") and cur_mtime != c.get("mtime")))
    if not same:
        c.clear()
        c.update(file=file_path, offset=offset, want_frames=want_frames, started=started,
                 dec=acquire.StreamDecoder(want_frames=want_frames), pos=offset, mtime=cur_mtime,
                 pts=[], ccd={"nm": None, "frames": []})
    dec, pos = c["dec"], c["pos"]
    if cur_size > pos:
        try:
            with open(file_path, "rb") as f:
                f.seek(pos)
                chunk = f.read()
        except OSError:
            return c["pts"], c["ccd"]
        c["pos"] = pos + len(chunk)
        c["mtime"] = cur_mtime
        dec.feed(chunk)
        c["pts"] = dec.points()
        c["ccd"] = dec.frames() if want_frames else {"nm": None, "frames": []}
    return c["pts"], c["ccd"]


def _blank_ratios(bid: str) -> tuple[dict, set, dict]:
    """Cached (dark, low_light_nms, {nm: blank_ratio}) for live absorbance preview."""
    global _BLANK_CACHE
    bpath = spectra.blanks_dir() / f"{bid}.json"
    bkey = (str(bpath), _stat_key(bpath))
    if _BLANK_CACHE is not None and _BLANK_CACHE[0] == bkey and bkey[1] is not None:
        return _BLANK_CACHE[1]
    b = spectra.find_blank(bid)
    d = b["dark"]
    low = spectra.low_light(b["points"], d)
    ratio_b = {q["nm"]: (q["abs_ua"] - d["abs_ua"]) / (q["ref_ua"] - d["ref_ua"])
               for q in b["points"] if q["ref_ua"] != d["ref_ua"]}
    val = (d, low, ratio_b)
    if bkey[1] is not None:
        _BLANK_CACHE = (bkey, val)
    return val


def _series_ccd(info: dict, out: dict) -> dict:
    """A fluorescence phase live: the CCD's newest spectrum, its raw counts over the emission range (the corrected
    intensity needs the dark, read last)."""
    if info.get("points") is not None:                       # the simulator's
        axis, frames = info.get("ccd_nm"), [p.get("ccd") for p in info["points"] if p.get("ccd")]
        exs = [p["nm"] for p in info["points"]]
    elif info.get("file"):
        pts, ccd = _read_stream(info["file"], int(info.get("offset") or 0), True, info.get("started"))
        axis, frames = ccd["nm"], ccd["frames"]
        exs = [p["nm"] for p in pts]
    else:
        axis, frames, exs = None, [], []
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
    elif info.get("file"):
        pts, _ = _read_stream(info["file"], int(info.get("offset") or 0), False, info.get("started"))
    else:
        pts = []
    out = {"title": f"{info.get('label') or info.get('kind') or 'phase'}: {info.get('phase') or 'scan'}"
                    f" {'(measuring)' if not info.get('done') else '(done)' if not info.get('stopped') else '(stopped)'}",
           "points": len(pts), "expected": info.get("expected"), "live": not info.get("done"),
           "time": time.strftime("%H:%M:%S", time.localtime(info.get("started") or time.time()))}
    if info.get("kind") == "absorbance" and info.get("phase") == "scan" and info.get("blank") and pts:
        try:
            d, low, ratio_b = _blank_ratios(info["blank"])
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
    global _FILE_CACHE
    counts = path.with_name(path.stem + "_counts.csv")
    f_stat = _stat_key(path)
    key = (str(path), f_stat, _stat_key(counts))
    if _FILE_CACHE is not None and _FILE_CACHE[0] == key and f_stat is not None:
        return _FILE_CACHE[1]
    with open(path, encoding="utf-8", newline="") as fh:
        rdr = csv.reader(fh)
        header = next(rdr, None) or []
        raw_rows = [r for r in rdr if r]
    col = {name: i for i, name in enumerate(header)}
    mtime = (f_stat[1] / 1e9) if f_stat is not None else time.time()
    out: dict = {"title": path.stem, "points": len(raw_rows), "live": False,
                 "time": time.strftime("%H:%M:%S", time.localtime(mtime)), "file": str(path)}
    if raw_rows and "em_nm" in col:                          # an EEM's matrix: a map (rows emission, columns ex_<nm>)
        em_i = col["em_nm"]
        ex_cols = [(i, name, float(name[3:])) for i, name in enumerate(header) if name.startswith("ex_")]
        sat: set[tuple[int, int]] = set()                    # saturated pixels (its counts' file): no value, as the page
        if counts.exists():
            with open(counts, encoding="utf-8", newline="") as fh:
                crdr = csv.reader(fh)
                chead = next(crdr, None) or []
                ccol = {name: i for i, name in enumerate(chead)}
                c_idx = [(k, ccol[name]) for k, (_, name, _) in enumerate(ex_cols) if name in ccol]
                for j, r in enumerate(crdr):
                    rlen = len(r)
                    for k, ci in c_idx:
                        if ci < rlen and r[ci] and float(r[ci]) >= acquire.SATURATED:
                            sat.add((k, j))
        out.update(kind="map", unit="counts/µA", x_label="emission (nm)", y_label="excitation (nm)",
                   x=[float(r[em_i]) for r in raw_rows], y=[y for _, _, y in ex_cols],
                   z=[[None if (k, j) in sat or ci >= len(r) or not r[ci] else float(r[ci])
                       for j, r in enumerate(raw_rows)] for k, (ci, _, _) in enumerate(ex_cols)])
    elif raw_rows and "I" in col:                            # an emission spectrum
        nm_i, i_i, sat_i = col["nm"], col["I"], col.get("saturated")
        xs, ys = [], []
        for r in raw_rows:
            if r[i_i] and (sat_i is None or r[sat_i] != "1"):
                xs.append(float(r[nm_i]))
                ys.append(float(r[i_i]))
        out.update(unit="counts/µA", series=[{"name": "I", "x": xs, "y": ys}])
    elif raw_rows and "A" in col:
        nm_i, a_i = col["nm"], col["A"]
        xs, ys = [], []
        for r in raw_rows:
            if r[a_i]:
                xs.append(float(r[nm_i]))
                ys.append(float(r[a_i]))
        out.update(unit="A", series=[{"name": "A", "x": xs, "y": ys}])
    else:
        nm_i, ref_i, abs_i = col.get("nm"), col.get("ref_ua"), col.get("abs_ua")
        if raw_rows and nm_i is not None and ref_i is not None and abs_i is not None:
            x = [float(r[nm_i]) for r in raw_rows]
            out.update(unit="µA", series=[{"name": "reference", "x": x, "y": [float(r[ref_i]) for r in raw_rows]},
                                          {"name": "absorbance detector", "x": x,
                                           "y": [float(r[abs_i]) for r in raw_rows]}])
        else:
            out.update(unit="µA", series=[{"name": "reference", "x": [], "y": []},
                                          {"name": "absorbance detector", "x": [], "y": []}])
    if f_stat is not None:
        _FILE_CACHE = (key, out)
    return out


def _newest_csv() -> Path | None:
    sdir = spectra.spectra_dir()
    if not sdir.exists():
        return None
    best_key, best_path = (-1, ""), None
    try:
        with os.scandir(sdir) as it:
            for e in it:
                name = e.name
                if not name.endswith(".csv") or name.endswith("_counts.csv") or not e.is_file():
                    continue
                try:
                    key = (e.stat().st_mtime_ns, name)
                except OSError:
                    continue
                if key > best_key:
                    best_key, best_path = key, Path(e.path)
    except OSError:
        return None
    return best_path


def collect() -> dict:
    """What the window draws now: the running phase (live) when one is, else the newest finished spectrum."""
    lpath = iclhost.live_path()
    info = store.read_json(lpath) or {}
    if info and not info.get("done") and time.time() - float(info.get("updated") or 0) < 3600:
        if info.get("phase") == "dark":                  # its one point: the scan just measured stays drawn
            scan = store.read_json(lpath.with_name("live_scan.json")) or {}
            if scan and scan.get("label") == info.get("label"):
                v = _series_live({**scan, "done": True})
                return {**v, "title": f"{scan.get('label')}: the dark (measuring), after its scan",
                        "live": True, "expected": None}
        return _series_live(info)
    newest = _newest_csv()
    if newest is not None:
        return _series_file(newest)
    return _EMPTY

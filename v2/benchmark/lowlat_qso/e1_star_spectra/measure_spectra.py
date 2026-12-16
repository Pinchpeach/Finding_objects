#!/usr/bin/env python3
"""Measure the SDSS 'lite' spectra of two QSO-scored 'stars' the way ``PREREG_E1_STAR_SPECTRA_2026-12-12.md`` (sections 3-5, 5th edition) fixed it before any value.

What this does: reads spectrum FILES (and, if there is one, the CSV the SkyServer query returned) that are already on disk and writes the numbers of section 4 and the
sentence of section 5.  It NEVER asks a service for anything: there is no network code in this file (a test checks the imports); the requests of section 3 are made by
``fetch_spectra.py`` and this tool only reads what they brought back.  It changes no truth file and no verdict of M2 / E1 (section 2: a description).

Parts (the numbers are those of the lock document; where it was silent the choice made here is marked ``INTERPRETATION`` and listed in the work report):

* valid pixel = ``ivar > 0`` and ``and_mask == 0`` (and finite); pixel width = lambda * ln 10 * 1e-4.  Whole-spectrum S/N = median of ``flux*sqrt(ivar)`` over the valid pixels
  of 3800-9200 A.  Below 2 every absorption line is "측정 불가" (not measurable) and the broad-line pair is "판단 불가" (cannot tell); section 5 then gives the sentence.
* absorption lines at rest (z = 0): window +-15 A, continuum c = median flux of the valid pixels of the two side bands (-45..-15, +15..+45 A) taken together; Ca K uses only
  its blue band and Ca H only its red band (they lie in each other's bands).  W = sum (1 - f/c) dlambda with
  sigma_W^2 = sum (dlambda/c)^2 / ivar + (sum f dlambda / c^2)^2 sigma_c^2, sigma_c = 1.2533 sqrt(sum 1/ivar_continuum) / n_c (the error of the continuum median is in);
  "detected" = W > 0 and W/sigma_W >= 3.  Fewer than half of the pixels valid in the window, or in a band, = not measurable (a band below half is left out, the other one
  alone is used and flagged).  The line group of the sub-class has three states: 검출 (enough lines detected), 측정 불가 (not enough detected but detected + not measurable
  would be enough), 검출 아님 (otherwise).
* broad emission, main method: residual flux - model in windows of 150 A moved in 10 A steps (centres 3875...9125 A); sky lines 5570-5590 and 6292-6312 A and the absorption
  bands 6860-6890 and 7590-7650 A are not valid; window value = sum(r) / sqrt(sum(1/ivar)); a window with fewer than half of its pixels valid is dropped; a PEAK = a run of
  consecutive windows with value >= +5, placed at the centre of the highest window; k = number of positive peaks; negative peaks (value <= -5) are only counted.
  "한 z로 설명됨" = some z > 0.1 (candidates lambda_peak / rho_line - 1) for which (i) at least two list lines have their expected place rho (1 + z) inside 3875-9125 A and every
  one of them has a positive peak within +-1 %, and (ii) every positive peak lies within +-1 % of some list line at that z.  Pair: 있음 = k >= 3 and explained; 없음 = k = 0;
  판단 불가 = everything else (k = 1, k = 2, k >= 2 not explained, no ``model`` column, S/N < 2).  Side record: the same with a 1000 A running median in place of the model.
* "QSO spectrum" = a row of the query result within 2" of the object, with class QSO and zWarning 0, that is not the object's own spectrum: 있음 / 없음 / 확인 못함.
* the sentence of section 5 from (absorption group, pair, QSO spectrum): five sentences, a term that could not be confirmed is never read as "none".

Usage::

    python measure_spectra.py --truth benchmark/sdss_sky/truth.csv --object SKY000187=spec-7166-56602-0109.fits --object SKY002168=spec-9139-58038-0378.fits \\
        [--sql-csv specobjall_boxes.csv] --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent.parent
sys.path.insert(0, str(BENCH))
import run_info as RI  # noqa: E402

# ------------------------------------------------------------------------------------------------------------------------------ constants of the lock document
ABSORPTION_LINES = (("CaK", 3934.8), ("CaH", 3969.6), ("Hdelta", 4102.9), ("Hgamma", 4341.7), ("Hbeta", 4862.7), ("Mgb", 5175.0), ("Halpha", 6564.6))  # vacuum rest, A; Na D left out
HALF_WINDOW, SIDE_NEAR, SIDE_FAR, DETECT_SIGMA = 15.0, 15.0, 45.0, 3.0
ONE_SIDE = {"CaK": "blue", "CaH": "red"}  # each lies in the other's other band
GROUPS = {"CalciumWD": (("CaK", "CaH"), 2), "A4V": (("Hdelta", "Hgamma", "Hbeta", "Halpha"), 2)}  # subclass -> (lines, how many must be detected)
MEDIAN_ERROR_FACTOR = 1.2533  # error of a median = 1.2533 x the error of the mean (section 4)
SN_RANGE, SN_MIN = (3800.0, 9200.0), 2.0
EM_HALF_WIDTH, EM_STEP, EM_FIRST, EM_LAST, PEAK_SIGMA = 75.0, 10.0, 3875.0, 9125.0, 5.0
EXCLUDED = ((5570.0, 5590.0), (6292.0, 6312.0), (6860.0, 6890.0), (7590.0, 7650.0))
EMISSION_LINES = (("Lya", 1215.7), ("CIV", 1549.5), ("CIII]", 1908.7), ("MgII", 2799.1), ("Hbeta", 4862.7), ("Halpha", 6564.6))
PAIR_Z_MIN, PAIR_TOL, PAIR_MIN_K, RUNNING_MEDIAN_HALF = 0.1, 0.01, 3, 500.0
SQL_RADIUS_ARCSEC = 2.0
MIN_VALID_FRACTION = 0.5
SIDE_SQL_COLUMNS = ("rchi2diff", "rchi2", "class_noqso", "subclass_noqso", "z_noqso", "zerr_noqso", "snmedian", "programname", "targettype", "boss_target1", "eboss_target1",
                    "ancillary_target1", "ancillary_target2", "survey", "scienceprimary", "plate", "mjd", "fiberid", "class", "subclass", "z", "zerr", "zwarning")

# the three states of the three terms (section 5) and the five sentences
ABS_DETECTED, ABS_NOT, ABS_UNMEASURABLE = "검출", "검출 아님", "측정 불가"
PAIR_YES, PAIR_NO, PAIR_UNDECIDED = "있음", "없음", "판단 불가"
QSO_YES, QSO_NO, QSO_UNKNOWN = "있음", "없음", "확인 못함"
ABS_STATES, PAIR_STATES, QSO_STATES = (ABS_DETECTED, ABS_NOT, ABS_UNMEASURABLE), (PAIR_YES, PAIR_NO, PAIR_UNDECIDED), (QSO_YES, QSO_NO, QSO_UNKNOWN)
VERDICTS = ("별 분류가 분광으로 뒷받침됨", "QSO 쪽 분광 증거 있음", "QSO 쪽 분광 증거 있음(별 선 측정 불가: 겹침을 가리지 못함)", "둘 다 보임(겹침 가능)", "분광으로 가릴 수 없음")


# ------------------------------------------------------------------------------------------------------------------------------ reading
def read_lite(path) -> dict:
    """The arrays and the header facts of an SDSS 'lite' spectrum.  ``columns`` lists the COADD columns found (whether ``model`` is there is a fact to record)."""
    from astropy.io import fits

    with fits.open(path) as h:
        names = [x.name for x in h]
        d = h["COADD"].data if "COADD" in names else h[1].data
        cols = {c.lower(): c for c in d.columns.names}
        out = {"wave": 10.0 ** np.asarray(d[cols["loglam"]], float), "flux": np.asarray(d[cols["flux"]], float), "ivar": np.asarray(d[cols["ivar"]], float),
               "and_mask": np.asarray(d[cols["and_mask"]]), "model": np.asarray(d[cols["model"]], float) if "model" in cols else None, "columns": sorted(cols)}
        info = {}
        hdr0 = h[0].header
        for k in ("PLATEID", "MJD", "FIBERID", "RUN2D"):
            if k in hdr0:
                info[k.lower()] = hdr0[k]
        sp = h["SPALL"] if "SPALL" in names else (h[2] if len(h) > 2 else None)
        if sp is not None and getattr(sp, "data", None) is not None and len(sp.data):
            row, spc = sp.data[0], {c.lower(): c for c in sp.data.columns.names}
            for k in ("plate", "mjd", "fiberid", "run2d", "class", "subclass", "z", "z_err", "zwarning", "rchi2diff", "sn_median_all", "class_noqso", "subclass_noqso", "z_noqso"):
                if k in spc:
                    v = row[spc[k]]
                    info["hdu2_" + k] = v.item() if hasattr(v, "item") else v
        out["info"] = {k: (v.strip() if isinstance(v, str) else v) for k, v in info.items()}
    return out


def compare_header(info: dict, truth: dict) -> list[str]:
    """Differences between what the file says about itself and the row of truth.csv (section 3: said as they are, the verdict rule is applied all the same)."""
    pairs = (("plate", ("hdu2_plate", "plateid"), "plate"), ("mjd", ("hdu2_mjd", "mjd"), "mjd"), ("fiberid", ("hdu2_fiberid", "fiberid"), "fiberid"),
             ("class", ("hdu2_class",), "class"), ("subclass", ("hdu2_subclass",), "subclass"), ("z", ("hdu2_z",), "z"))
    diffs = []
    for name, keys, tcol in pairs:
        got = next((info[k] for k in keys if k in info), None)
        if got is None or tcol not in truth:
            diffs.append(f"{name}: not comparable (file {got!r}, truth {truth.get(tcol)!r})")
            continue
        want = truth[tcol]
        if name == "z":
            same = math.isclose(float(got), float(want), rel_tol=0, abs_tol=1e-5)
        elif name in ("class", "subclass"):
            same = str(got).split(" (")[0].strip() == str(want).split(" (")[0].strip()
        else:
            same = int(got) == int(want)
        if not same:
            diffs.append(f"{name}: file {got!r} != truth {want!r}")
    return diffs


# ------------------------------------------------------------------------------------------------------------------------------ pixels
def valid_pixels(flux, ivar, and_mask, model=None) -> np.ndarray:
    ok = np.isfinite(flux) & np.isfinite(ivar) & (ivar > 0) & (np.asarray(and_mask) == 0)
    return ok & np.isfinite(model) if model is not None else ok


def pixel_width(wave) -> np.ndarray:
    return np.asarray(wave, float) * math.log(10.0) * 1e-4


def overall_sn(wave, flux, ivar, valid) -> float:
    m = valid & (wave >= SN_RANGE[0]) & (wave <= SN_RANGE[1])
    return float(np.median(flux[m] * np.sqrt(ivar[m]))) if m.any() else float("nan")


def _excluded(wave) -> np.ndarray:
    bad = np.zeros(len(wave), bool)
    for lo, hi in EXCLUDED:
        bad |= (wave >= lo) & (wave <= hi)
    return bad


# ------------------------------------------------------------------------------------------------------------------------------ absorption
def measure_absorption(wave, flux, ivar, valid, name, centre) -> dict:
    """One line at ``centre`` (A).  ``status`` = ``measured`` or ``unmeasurable`` (an unmeasurable line is neither detected nor "not detected": the group keeps it apart)."""
    rec = {"line": name, "centre": float(centre)}
    win = (wave >= centre - HALF_WINDOW) & (wave <= centre + HALF_WINDOW)
    n_win, n_ok = int(win.sum()), int((win & valid).sum())
    rec.update(n_window=n_win, n_window_valid=n_ok)
    if n_win == 0 or n_ok / n_win < MIN_VALID_FRACTION:
        return {**rec, "status": "unmeasurable", "why": "fewer than half of the window pixels are valid"}
    bands = {"blue": (wave >= centre - SIDE_FAR) & (wave < centre - SIDE_NEAR), "red": (wave > centre + SIDE_NEAR) & (wave <= centre + SIDE_FAR)}
    if name in ONE_SIDE:
        bands = {ONE_SIDE[name]: bands[ONE_SIDE[name]]}
    used, dropped = [], []
    for side, m in bands.items():
        n_all = int(m.sum())
        (used if n_all and int((m & valid).sum()) / n_all >= MIN_VALID_FRACTION else dropped).append(side)
    if not used:
        return {**rec, "status": "unmeasurable", "why": "no side band with at least half of its pixels valid", "bands_dropped": dropped}
    cont_pixels = np.zeros(len(wave), bool)
    for side in used:
        cont_pixels |= bands[side] & valid
    c = float(np.median(flux[cont_pixels]))
    if not c > 0:
        return {**rec, "status": "unmeasurable", "why": f"continuum {c:.4g} is not positive", "bands_used": used, "bands_dropped": dropped}
    n_c = int(cont_pixels.sum())
    sigma_c = MEDIAN_ERROR_FACTOR * math.sqrt(float(np.sum(1.0 / ivar[cont_pixels]))) / n_c  # error of the continuum median
    m = win & valid
    dl = pixel_width(wave[m])
    w = float(np.sum((1.0 - flux[m] / c) * dl))
    var_noise = float(np.sum((dl / c) ** 2 / ivar[m]))
    slope = float(np.sum(flux[m] * dl)) / c**2  # dW/dc
    sigma = math.sqrt(var_noise + slope**2 * sigma_c**2)
    snr = w / sigma if sigma > 0 else float("nan")
    return {**rec, "status": "measured", "continuum": c, "n_continuum": n_c, "sigma_continuum": sigma_c, "W": w, "sigma_W_noise_only": math.sqrt(var_noise), "sigma_W": sigma,
            "W_over_sigma": snr, "detected": bool(w > 0 and snr >= DETECT_SIGMA), "bands_used": used, "bands_dropped": dropped}


def measure_lines(wave, flux, ivar, valid, redshift: float = 0.0) -> dict:
    return {n: measure_absorption(wave, flux, ivar, valid, n, c * (1.0 + redshift)) for n, c in ABSORPTION_LINES}


def unmeasurable_lines(why: str) -> dict:
    return {n: {"line": n, "centre": c, "status": "unmeasurable", "why": why} for n, c in ABSORPTION_LINES}


def group_result(lines: dict, group: tuple[str, ...], need: int) -> dict:
    """The three states of a line group.  A line that is not in ``lines`` or has no measurement counts as not measurable."""
    det = [n for n in group if lines.get(n, {}).get("detected")]
    unm = [n for n in group if lines.get(n, {}).get("status") != "measured"]
    if len(det) >= need:
        state = ABS_DETECTED
    elif len(det) + len(unm) >= need:
        state = ABS_UNMEASURABLE
    else:
        state = ABS_NOT
    return {"lines": list(group), "need": need, "detected": det, "unmeasurable": unm, "state": state}


# ------------------------------------------------------------------------------------------------------------------------------ broad emission
def window_values(wave, resid, ivar, valid) -> list[dict]:
    """The value of every 150 A window; windows with fewer than half of their pixels valid are left out (not zero)."""
    ok = valid & ~_excluded(wave)
    out = []
    n_steps = int(round((EM_LAST - EM_FIRST) / EM_STEP))
    for k in range(n_steps + 1):
        c = EM_FIRST + EM_STEP * k
        win = (wave >= c - EM_HALF_WIDTH) & (wave <= c + EM_HALF_WIDTH)
        n_all, m = int(win.sum()), win & ok
        if n_all == 0 or int(m.sum()) / n_all < MIN_VALID_FRACTION:
            continue
        out.append({"k": k, "centre": c, "value": float(np.sum(resid[m]) / np.sqrt(np.sum(1.0 / ivar[m])))})
    return out


def find_peaks(values: list[dict], sign: int = 1) -> list[dict]:
    """A peak = consecutive windows (10 A apart, none dropped between) with ``sign * value >= 5``; its place = the centre of the strongest of them (the first on a tie).
    ``sign = -1`` gives the negative peaks (value <= -5), which are only counted."""
    peaks, run = [], []
    hit = lambda v: v is not None and sign * v["value"] >= PEAK_SIGMA  # noqa: E731
    for v in values + [None]:
        if hit(v) and (not run or v["k"] == run[-1]["k"] + 1):
            run.append(v)
            continue
        if run:
            best = max(run, key=lambda r: (sign * r["value"], -r["k"]))
            peaks.append({"lambda": best["centre"], "value": best["value"], "n_windows": len(run)})
        run = [v] if hit(v) else []
    return peaks


def explaining_redshifts(peak_lambdas, lines=EMISSION_LINES) -> list[dict]:
    """Every z > 0.1 (candidates lambda / rho - 1 over all peak/line pairs) for which (i) at least two list lines have rho (1 + z) inside 3875-9125 A and each of them has a
    positive peak within +-1 % (of its expected place), and (ii) every positive peak lies within +-1 % of some list line at that z.  Sorted by z."""
    peaks = [float(p) for p in peak_lambdas]
    found = []
    for lam in peaks:
        for _, rho in lines:
            z = lam / rho - 1.0
            if not z > PAIR_Z_MIN:
                continue
            in_range = [(n, r * (1.0 + z)) for n, r in lines if EM_FIRST <= r * (1.0 + z) <= EM_LAST]
            matched = []
            for n, expected in in_range:
                near = [p for p in peaks if abs(p / expected - 1.0) <= PAIR_TOL]
                if near:
                    matched.append({"line": n, "expected": expected, "peak": min(near, key=lambda p: abs(p - expected))})
            if len(in_range) < 2 or len(matched) < len(in_range):
                continue
            if all(any(abs(p / (r * (1.0 + z)) - 1.0) <= PAIR_TOL for _, r in lines) for p in peaks):
                found.append({"z": z, "n_lines_in_range": len(in_range), "matched": matched})
    return sorted(found, key=lambda f: f["z"])


def pair_state(k: int, explained: list, peaks: list[dict] | None = None) -> tuple[str, str]:
    """Section 4: 있음 = k >= 3 and explained by one z; 없음 = k = 0 only; 판단 불가 = the rest (with the reason)."""
    if k == 0:
        return PAIR_NO, "k = 0"
    if k >= PAIR_MIN_K and explained:
        return PAIR_YES, f"k = {k}, explained by one z"
    if k == 1:
        p = (peaks or [{}])[0]
        return PAIR_UNDECIDED, f"k = 1 (a single peak: lambda {p.get('lambda')}, value {p.get('value')})"
    if k == 2 and explained:
        return PAIR_UNDECIDED, "k = 2, explained by one z (a chance of about 6 %)"
    return PAIR_UNDECIDED, f"k = {k}, not explained by one z"


def running_median_continuum(wave, flux, valid) -> np.ndarray:
    """1000 A (+-500 A) running median of the valid flux at every pixel (the side method)."""
    idx = np.flatnonzero(valid)
    w, f = wave[idx], flux[idx]
    cont = np.full(len(wave), np.nan)
    lo, hi = np.searchsorted(w, wave - RUNNING_MEDIAN_HALF, "left"), np.searchsorted(w, wave + RUNNING_MEDIAN_HALF, "right")
    for i in range(len(wave)):
        if hi[i] > lo[i]:
            cont[i] = np.median(f[lo[i]:hi[i]])
    return cont


def emission(wave, flux, ivar, valid, resid_source) -> dict:
    resid = flux - resid_source
    ok = valid & np.isfinite(resid)
    values = window_values(wave, resid, ivar, ok)
    peaks, negative = find_peaks(values), find_peaks(values, sign=-1)
    explained = explaining_redshifts([p["lambda"] for p in peaks])
    state, why = pair_state(len(peaks), explained, peaks)
    return {"n_windows": len(values), "k": len(peaks), "peaks": peaks, "n_negative_peaks": len(negative), "negative_peaks": negative, "explained_by_one_z": explained,
            "pair": state, "pair_why": why, "max_window_value": max((v["value"] for v in values), default=None)}


# ------------------------------------------------------------------------------------------------------------------------------ the query result
def _sep_arcsec(ra1, dec1, ra2, dec2) -> np.ndarray:
    r1, d1, r2, d2 = (np.radians(np.asarray(x, float)) for x in (ra1, dec1, ra2, dec2))
    h = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((r2 - r1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))) * 3600.0


def qso_spectrum_status(rows: pd.DataFrame | None, ra: float, dec: float, own_specobjid: int, radius: float = SQL_RADIUS_ARCSEC) -> dict:
    """``있음`` / ``없음`` / ``확인 못함``.  ``확인 못함`` = no query result, or one that does not even contain the object's own spectrum (INTERPRETATION: a query that does not
    find the spectrum the object came from cannot confirm that no other spectrum is there)."""
    if rows is None:
        return {"status": QSO_UNKNOWN, "why": "no query result"}
    rows = rows.rename(columns=str.lower)
    for need in ("specobjid", "ra", "dec", "class", "zwarning"):
        if need not in rows.columns:
            return {"status": QSO_UNKNOWN, "why": f"the result has no column {need}"}
    sep = _sep_arcsec(ra, dec, pd.to_numeric(rows["ra"], errors="coerce").to_numpy(float), pd.to_numeric(rows["dec"], errors="coerce").to_numpy(float))
    near = rows[sep <= radius].copy()
    near["sep_arcsec"] = sep[sep <= radius]
    sid = [int(x) for x in near["specobjid"]]  # python ints: an SDSS specobjid can be larger than 2**63 and must not go through int64 or float
    own = np.array([x == int(own_specobjid) for x in sid], bool)
    side = [{c: (v.item() if hasattr(v, "item") else v) for c, v in r.items() if c in SIDE_SQL_COLUMNS or c in ("specobjid", "sep_arcsec")} for _, r in near.iterrows()]
    if not own.any():
        return {"status": QSO_UNKNOWN, "why": "the result does not contain the object's own spectrum", "n_within": int(len(near)), "rows": side}
    other = near[~own]
    qso = other[(other["class"].astype(str).str.strip() == "QSO") & (pd.to_numeric(other["zwarning"], errors="coerce") == 0)]
    return {"status": QSO_YES if len(qso) else QSO_NO, "n_within": int(len(near)), "n_other": int(len(other)), "qso_specobjid": [int(x) for x in qso["specobjid"]], "rows": side}


# ------------------------------------------------------------------------------------------------------------------------------ the sentence
def verdict(*, absorption: str, pair: str, qso: str) -> tuple[str, list[str]]:
    """Section 5.  "QSO evidence" = pair 있음 or QSO spectrum 있음; "QSO evidence confirmed absent" = both terms 없음 (a term that could not be confirmed is never "none").
    Returns the sentence and, for the fifth one, the reason (which term was in which state)."""
    if absorption not in ABS_STATES or pair not in PAIR_STATES or qso not in QSO_STATES:
        raise ValueError(f"not a state: absorption {absorption!r}, pair {pair!r}, QSO spectrum {qso!r}")
    evidence = pair == PAIR_YES or qso == QSO_YES
    if evidence:
        if absorption == ABS_NOT:
            return VERDICTS[1], []
        if absorption == ABS_UNMEASURABLE:
            return VERDICTS[2], []
        return VERDICTS[3], []
    if absorption == ABS_DETECTED and pair == PAIR_NO and qso == QSO_NO:
        return VERDICTS[0], []
    return VERDICTS[4], [f"line group: {absorption}", f"broad-line pair: {pair}", f"QSO spectrum: {qso}"]


# ------------------------------------------------------------------------------------------------------------------------------ one object
def measure(spec: dict, *, group: tuple[tuple[str, ...], int] | None, qso: dict | None = None, pipeline_z: float | None = None) -> dict:
    wave, flux, ivar, mask, model = spec["wave"], spec["flux"], spec["ivar"], spec["and_mask"], spec.get("model")
    valid = valid_pixels(flux, ivar, mask)
    sn = overall_sn(wave, flux, ivar, valid)
    sn_ok = bool(sn >= SN_MIN)
    rec: dict = {"overall_sn": sn, "sn_ok": sn_ok, "model_column": model is not None, "n_pixels": int(len(wave)), "n_valid": int(valid.sum())}
    lines = measure_lines(wave, flux, ivar, valid) if sn_ok else unmeasurable_lines("whole-spectrum S/N below 2")
    rec["lines"] = lines
    if group is not None:
        rec["group"] = group_result(lines, group[0], group[1])
        absorption = rec["group"]["state"]
    else:
        rec["group"] = {"state": ABS_UNMEASURABLE, "why": "no line group is defined for this sub-class"}
        absorption = ABS_UNMEASURABLE
    if sn_ok and pipeline_z is not None:
        rec["side_lines_at_pipeline_z"] = {"z": float(pipeline_z), "lines": measure_lines(wave, flux, ivar, valid, pipeline_z)}
    if not sn_ok:
        pair = PAIR_UNDECIDED
        rec["emission"] = {"status": "skipped", "why": "S/N below 2", "pair": pair}
    elif model is None:
        pair = PAIR_UNDECIDED
        rec["emission"] = {"status": "not applicable", "why": "no model column in the file", "pair": pair}
    else:
        em = emission(wave, flux, ivar, valid_pixels(flux, ivar, mask, model), model)
        pair = em["pair"]
        rec["emission"] = {"status": "applied", **em}
    if sn_ok:
        side = emission(wave, flux, ivar, valid, running_median_continuum(wave, flux, valid))
        rec["side_emission_running_median"] = {**side, "used_for_verdict": False}
    qso_rec = qso or {"status": QSO_UNKNOWN, "why": "no query result"}
    rec["qso_spectrum"] = qso_rec
    word, why = verdict(absorption=absorption, pair=pair, qso=qso_rec["status"])
    rec["terms"] = {"line_group": absorption, "broad_line_pair": pair, "qso_spectrum": qso_rec["status"]}
    rec["verdict"], rec["verdict_notes"] = word, why
    return rec


# ------------------------------------------------------------------------------------------------------------------------------ command line
def _truth_row(truth: pd.DataFrame, bid: str) -> dict:
    r = truth[truth["benchmark_id"] == bid]
    if len(r) != 1:
        raise SystemExit(f"{bid}: {len(r)} rows in the truth table")
    return {k: (v.item() if hasattr(v, "item") else v) for k, v in r.iloc[0].items()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--object", action="append", required=True, metavar="BENCHMARK_ID=FITS", help="repeat once per object")
    ap.add_argument("--sql-csv", type=Path, help="the CSV the SkyServer query returned (omit when it was not made or failed: the QSO-spectrum term is then 'unknown')")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t0 = RI.start()
    truth = pd.read_csv(a.truth, dtype={"specobjid": str, "bestobjid": str})  # ids as text: they can pass 2**63
    sql = pd.read_csv(a.sql_csv, comment="#", dtype=str) if a.sql_csv and a.sql_csv.exists() else None
    out, inputs = {}, [a.truth]
    for item in a.object:
        bid, _, path = item.partition("=")
        path = Path(path)
        inputs.append(path)
        tr = _truth_row(truth, bid)
        base = str(tr["subclass"]).split(" (")[0].strip()
        if base not in GROUPS:
            raise SystemExit(f"{bid}: no line group is fixed for the sub-class {tr['subclass']!r} (lock document section 4 has {sorted(GROUPS)})")
        spec = read_lite(path)
        z_file = spec["info"].get("hdu2_z")
        rec = measure(spec, group=GROUPS[base], qso=qso_spectrum_status(sql, float(tr["ra"]), float(tr["dec"]), int(tr["specobjid"])) if sql is not None else None,
                      pipeline_z=z_file if z_file is not None else tr["z"])
        rec.update(benchmark_id=bid, file=path.name, subclass=tr["subclass"], file_info=spec["info"], file_columns=spec["columns"], header_vs_truth=compare_header(spec["info"], tr))
        out[bid] = rec
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "measurements.json").write_text(json.dumps(out, indent=1, default=float, allow_nan=True) + "\n")
    pd.DataFrame([{"benchmark_id": b, "verdict": r["verdict"], "notes": "; ".join(r["verdict_notes"]), **r["terms"], "overall_sn": r["overall_sn"],
                   "k": (r["emission"] or {}).get("k"), "n_negative_peaks": (r["emission"] or {}).get("n_negative_peaks")} for b, r in out.items()]).to_csv(a.out / "verdicts.csv", index=False)
    if sql is not None:
        inputs.append(a.sql_csv)
    RI.write(a.out, inputs=inputs, t0=t0, note="E1 star spectra (PREREG_E1_STAR_SPECTRA, 5th edition): measurements of files already on disk; no request")
    for b, r in out.items():
        print(f"{b}: {r['verdict']}  {r['terms']}  notes={r['verdict_notes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Cumulative surface density of OUR quasar labels per field (E5 of the post-M2 exploration; research-direction session request, 2026-12-08).

    python qso_field_density.py --fields-root DIR_WITH_FIELD_FOLDERS --out DIR

What it is: for every field folder of an independent-field set (``<field>/field.json`` and ``<field>/objects_blind.csv.gz``; the 200 fields of set B on the ``validation-data`` branch) the number of objects
that the field path labelled QSO, per square degree, cumulative in Gaia G (G < 20, 20.5, 21) and in Legacy Surveys r (r < 21, 22, 23).  A table of numbers: nothing is judged here.

Not the same as ``compare_qso_options.py`` (its ``qso_options_field_density.csv`` counts ALL labels of a field per QSO option, with no magnitude limit): here the count is cumulative in magnitude, so fields can be
compared, and the labels without a Gaia G or a Legacy Surveys r are counted only in the ``all QSO labels`` column (they are most of that column: see ``n_qso_without_gaia_g`` / ``n_qso_without_ls_r``).

What it does NOT use: any truth, spectroscopic or literature class, any list of published quasars, the M2 sample.  The raw field files stay on the ``validation-data`` branch (233 MB); only the tables
written here are committed.

Definitions (all of them are choices of this tool, none comes from a paper; the numbers are comparable only under them):
* **our QSO** = a TOP-LEVEL object (``parent_object_id`` empty) whose ``primary_class`` is ``QSO`` in the blind-mode table (``objects_blind.csv.gz``: the spectroscopic collectors are off, so the label
  is the one the field path gives without a spectrum).  Component rows (``parent_object_id`` set; they carry the parent's class) are not counted again: they are listed in ``n_component_rows`` only.
* **area** = the exact area of the spherical cap of the field radius, ``2 pi (1 - cos(radius))`` in square degrees.  The collection of a field takes the objects inside that radius of the field centre;
  the area is not corrected for gaps in a survey's footprint (see the Legacy Surveys rule below).
* **G < X**: ``gaia_dr3__phot_g_mean_mag`` strictly below X.  A field without any Gaia magnitude (no Gaia rows) has NO G density (empty), not 0.
* **r < X**: ``std_mag__ls_r`` strictly below X (the Legacy Surveys DR10 r magnitude of the standardised table).  Legacy Surveys DR10 does not cover every field and covers some only in part, so a
  Legacy-Surveys density is given only where ``ls_r_fraction`` (the share of the field's top-level objects that have a finite ``std_mag__ls_r``) is at least ``--min-ls-coverage`` (0.6; the fractions of
  the 200 fields of set B are 0 for 60 fields, 0.01 / 0.13 / 0.53 / 0.59 for four, and 0.61 or more for the rest: 0.6 sits in that gap and is a design choice).  The fraction is also written for every field
  so that another threshold can be applied afterwards.
* **r-less** = a top-level object that has a finite Legacy Surveys g, i or z but no r (``std_mag__ls_g/i/z`` finite, ``std_mag__ls_r`` not): the pattern of the DR10 sky without the r band.  ``ls_rless_fraction`` is its share
  of the field's top-level objects and ``n_qso_ls_rless`` the number of our QSO among them; both are written for every field and change no density.
* **high latitude** = |b| >= 20 deg of the field centre (the same cut as the M2 main bins); |b| >= 30 deg is given too.

The summary rows (one per subset x cumulative cut): the number of fields, the POOLED density (sum of counts / sum of areas) with an exact (Garwood) 68.27 % Poisson interval of the pooled count, and the
per-field median, 16th and 84th percentile, minimum and maximum of the per-field densities.  Per-field densities of a small count are noisy (one object in a 12-arcmin field is 8 per square degree).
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
sys.path.insert(0, str(HERE))
G_CUTS = (20.0, 20.5, 21.0)
R_CUTS = (21.0, 22.0, 23.0)
MIN_LS_COVERAGE = 0.6
HIGHLAT = (20.0, 30.0)
OBJECTS_FILE = "objects_blind.csv.gz"
LS_OTHER = ("std_mag__ls_g", "std_mag__ls_i", "std_mag__ls_z")
WANT = {"parent_object_id", "primary_class", "gaia_dr3__phot_g_mean_mag", "std_mag__ls_r", *LS_OTHER}
COVERAGE = 0.6826894921370859  # the 1 sigma probability of a normal distribution


def cap_area_deg2(radius_arcmin: float) -> float:
    """Area of the spherical cap of angular radius ``radius_arcmin`` (an exact expression, not the flat-sky pi r^2)."""
    theta = math.radians(radius_arcmin / 60.0)
    return float(2.0 * math.pi * (1.0 - math.cos(theta)) * (180.0 / math.pi) ** 2)


def galactic_b(ra: float, dec: float) -> float:
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    return float(SkyCoord(ra * u.deg, dec * u.deg, frame="icrs").galactic.b.deg)


def poisson_interval(n: int, coverage: float = COVERAGE) -> tuple[float, float]:
    """Exact (Garwood 1936) central interval of a Poisson mean from one observed count."""
    from scipy.stats import chi2

    a = 1.0 - coverage
    lo = 0.0 if n == 0 else 0.5 * chi2.ppf(a / 2.0, 2 * n)
    hi = 0.5 * chi2.ppf(1.0 - a / 2.0, 2 * n + 2)
    return float(lo), float(hi)


def field_row(folder: Path, min_ls_coverage: float = MIN_LS_COVERAGE, objects_file: str = OBJECTS_FILE) -> dict:
    fj = json.loads((folder / "field.json").read_text())
    for k in ("ra", "dec", "radius_arcmin"):
        if k not in fj or not isinstance(fj[k], (int, float)) or isinstance(fj[k], bool) or not math.isfinite(fj[k]) or (k == "radius_arcmin" and fj[k] <= 0):
            raise ValueError(f"{folder.name}/field.json: '{k}' is missing or not a usable number ({fj.get(k)!r})")
    path = folder / objects_file
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist")
    t = pd.read_csv(path, usecols=lambda c: c in WANT, low_memory=False)
    for c in WANT - set(t.columns):
        t[c] = np.nan
    if "primary_class" not in t.columns or t["primary_class"].isna().all():
        raise ValueError(f"{path}: no primary_class")
    top = t[t["parent_object_id"].isna()]
    area = cap_area_deg2(fj["radius_arcmin"])
    qso = top[top["primary_class"].astype(str) == "QSO"]
    g = pd.to_numeric(top["gaia_dr3__phot_g_mean_mag"], errors="coerce")
    r = pd.to_numeric(top["std_mag__ls_r"], errors="coerce")
    qg = pd.to_numeric(qso["gaia_dr3__phot_g_mean_mag"], errors="coerce")
    qr = pd.to_numeric(qso["std_mag__ls_r"], errors="coerce")
    ls_frac = float(r.notna().mean()) if len(top) else 0.0
    # "r-less": a Legacy Surveys row with g, i or z but no r (the DR10 sky where the r band is missing); an object with no Legacy Surveys row at all is not counted here
    other = pd.concat([pd.to_numeric(top[c], errors="coerce") for c in LS_OTHER], axis=1).notna().any(axis=1)
    rless = other & r.isna()
    has_g = bool(g.notna().any())
    ls_covered = ls_frac >= min_ls_coverage
    row = {"field": folder.name, "ra": fj["ra"], "dec": fj["dec"], "b_deg": galactic_b(fj["ra"], fj["dec"]), "radius_arcmin": fj["radius_arcmin"], "area_deg2": area,
           "n_top_objects": int(len(top)), "n_component_rows": int(len(t) - len(top)), "n_qso": int(len(qso)), "n_qso_density": len(qso) / area,
           "gaia_mag_objects": int(g.notna().sum()), "has_gaia_mag": has_g, "ls_r_fraction": ls_frac, "ls_covered": ls_covered, "n_qso_without_gaia_g": int(qg.isna().sum()), "n_qso_without_ls_r": int(qr.isna().sum()),
           "ls_rless_fraction": float(rless.mean()) if len(top) else 0.0, "n_qso_ls_rless": int(rless[qso.index].sum())}
    for x in G_CUTS:
        n = int((qg < x).sum())
        row[f"n_G_lt_{x:g}"], row[f"dens_G_lt_{x:g}"] = (n, n / area) if has_g else (None, None)
    for x in R_CUTS:
        n = int((qr < x).sum())
        row[f"n_r_lt_{x:g}"], row[f"dens_r_lt_{x:g}"] = (n, n / area) if ls_covered else (None, None)
    return row


def metrics():
    return [("n_qso", "n_qso_density", "all QSO labels")] + [(f"n_G_lt_{x:g}", f"dens_G_lt_{x:g}", f"G < {x:g}") for x in G_CUTS] + [(f"n_r_lt_{x:g}", f"dens_r_lt_{x:g}", f"LS r < {x:g}") for x in R_CUTS]


def summarize(table: pd.DataFrame) -> pd.DataFrame:
    """One row per subset x cumulative cut.  A field with an empty value for a cut (no Gaia magnitudes, no Legacy Surveys coverage) is not part of that cut's row."""
    subsets = [("all fields", pd.Series(True, index=table.index))] + [(f"|b| >= {b:g} deg", table["b_deg"].abs() >= b) for b in HIGHLAT]
    out = []
    for name, sel in subsets:
        for ncol, dcol, label in metrics():
            part = table[sel & table[ncol].notna()]
            if not len(part):
                out.append({"subset": name, "cut": label, "n_fields": 0})
                continue
            n, a = int(part[ncol].sum()), float(part["area_deg2"].sum())
            lo, hi = poisson_interval(n)
            d = part[dcol].astype(float)
            out.append({"subset": name, "cut": label, "n_fields": int(len(part)), "total_area_deg2": a, "total_count": n, "pooled_density": n / a, "pooled_low_68": lo / a, "pooled_high_68": hi / a,
                        "field_median": float(d.median()), "field_p16": float(d.quantile(0.16)), "field_p84": float(d.quantile(0.84)), "field_min": float(d.min()), "field_max": float(d.max())})
    return pd.DataFrame(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fields-root", type=Path, required=True, help="folder with one sub-folder per field (field.json + objects_blind.csv.gz)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--min-ls-coverage", type=float, default=MIN_LS_COVERAGE)
    ap.add_argument("--objects-file", default=OBJECTS_FILE)
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    folders = sorted(p for p in a.fields_root.iterdir() if p.is_dir() and (p / "field.json").exists())
    if not folders:
        raise SystemExit(f"{a.fields_root}: no field folder with a field.json")
    table = pd.DataFrame([field_row(f, a.min_ls_coverage, a.objects_file) for f in folders])
    if table["field"].duplicated().any():
        raise SystemExit("a field name is repeated")
    a.out.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out / "field_qso_density.csv", index=False, float_format="%.6g")
    summary = summarize(table)
    summary.to_csv(a.out / "field_qso_density_summary.csv", index=False, float_format="%.6g")
    (a.out / "definitions.json").write_text(json.dumps({"our_qso": "top-level object (parent_object_id empty) with primary_class == QSO in the blind-mode table", "area": "spherical cap 2 pi (1 - cos(radius)) in deg^2", "G_cuts": list(G_CUTS), "r_cuts": list(R_CUTS),
                                                           "ls_r": "std_mag__ls_r", "min_ls_coverage": a.min_ls_coverage, "high_latitude_abs_b_deg": list(HIGHLAT), "poisson_interval": "exact (Garwood), coverage 0.6827", "objects_file": a.objects_file,
                                                           "n_fields": int(len(table))}, indent=1) + "\n")
    print(summary.to_string(index=False, float_format=lambda v: f"{v:.4g}"))
    RI.write(a.out, inputs=[p for f in folders for p in (f / "field.json", f / a.objects_file)], t0=t0, status="ok", note="E5: our-QSO cumulative surface density per field (no truth, no M2 sample)",
             extra={"n_fields": int(len(table)), "min_ls_coverage": a.min_ls_coverage})
    return 0


if __name__ == "__main__":
    sys.exit(main())

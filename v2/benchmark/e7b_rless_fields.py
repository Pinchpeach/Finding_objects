#!/usr/bin/env python3
"""E7b (post-M2 exploration; research-direction session decision 1 of 2026-12-08): our STORED default-arm labels in the set-B fields that have no Legacy Surveys r band at all.

    python e7b_rless_fields.py --fields-root SET_B_DIR --ls-bands e7_value_free_checks/set_b_ls_bands.csv --out DIR

No new collection, no re-run of any pipeline stage (the stored set-B products cannot replay stage 5: ``independent_fields_b_scores/e7_value_free_checks/README.md``): the table is the blind
label table of the field path as it was stored (``<field>/objects_blind.csv.gz``).  Definitions and the one prediction (Q7d) were committed BEFORE any value was computed
(``independent_fields_b_scores/e7b_rless_baseline/PREDICTIONS_E7B_2026-12-08.md``, commit 4d47a2d).

Per field of the fields with ``rless_frac_of_ls > 0.5`` in the table of ``e7_value_free_checks`` (written from the same objects):
* ``D_qso``  our top-level QSO labels with z_AB < 22.7 per deg^2, ``D_qso_rless`` the same restricted to r-less objects, ``D_gaia`` the top-level objects with a finite Gaia G per deg^2;
  z_AB = 22.5 - 2.5 log10(flux_z / t), ``t`` = ``mw_transmission_z`` taken as 1 outside (0, 1.2] (the rule of ``lowlat_qso/dissect_rless_labels.py::third``, from which the 4,391 -> 218 deg^-2 of the
  re-judgement were counted, depth z_AB < 22.7); the area is the whole spherical cap of the field (no correction for a part of the field without Legacy Surveys rows: ``ls_frac`` is written);
* the Legacy Surveys ``type`` of the QSO labels (all and r-less) and, as a reference, of all r-less top-level objects at the same depth;
* the r-less QSO labels that have another top-level object within 1 arcsec (objects and unordered pairs), with and without the depth limit;
* the share of r-less top-level objects labelled QSO in four z_AB bins;
* the stored prior columns (``prior_*``): their per-field median if the table has any, and the list of columns found (none: not stored).
Summary: the Spearman rank correlation of ``D_qso`` with ``D_gaia`` over the fields (all; ``ls_frac >= 0.6``; |b| >= 20 deg; |b| < 20 deg) and its leave-one-out range.  A subset of fewer than 8 fields gets
its rho written and ``judgeable = False`` (pre-registered).  Nothing is judged here.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e7_value_free_checks as E7  # noqa: E402
import qso_field_density as Q  # noqa: E402

OBJECTS_FILE = "objects_blind.csv.gz"
Z_LIMIT = 22.7
Z_BINS = ((-np.inf, 20.0), (20.0, 21.0), (21.0, 21.5), (21.5, Z_LIMIT))
TYPES = ("PSF", "REX", "EXP", "DEV", "SER")
MATCH_ARCSEC = 1.0
MIN_FIELDS = 8
MIN_LS_FRAC = 0.6
LS = "desi_legacy_surveys_dr10__"
WANT = {"parent_object_id", "primary_class", "ra", "dec", "gaia_dr3__phot_g_mean_mag", "std_mag__ls_g", "std_mag__ls_r", "std_mag__ls_i", "std_mag__ls_z", f"{LS}flux_z", f"{LS}mw_transmission_z", f"{LS}type"}


def z_ab(flux_z: pd.Series, transmission: pd.Series) -> pd.Series:
    """Extinction-corrected AB z magnitude of ``flux_z`` (nanomaggies); NaN where the flux is not positive.  A transmission outside (0, 1.2] counts as 1 (``dissect_rless_labels.third``)."""
    f = pd.to_numeric(flux_z, errors="coerce")
    t = pd.to_numeric(transmission, errors="coerce")
    t = t.where((t > 0) & (t <= 1.2), 1.0)
    return 22.5 - 2.5 * np.log10((f / t).where(f > 0))


def type_counts(types: pd.Series, prefix: str) -> dict:
    s = types.astype("string").str.strip().str.upper()
    out = {f"{prefix}_{t.lower()}": int((s == t).sum()) for t in TYPES}
    out[f"{prefix}_other"] = int(len(s) - sum(out.values()))
    return out


def neighbour_counts(ra, dec, flagged, arcsec: float = MATCH_ARCSEC) -> tuple[int, int]:
    """``(objects, pairs)``: flagged objects that have another object (flagged or not) within ``arcsec`` (great-circle), and the unordered pairs with at least one flagged member (each pair once)."""
    from scipy.spatial import cKDTree

    a, d = np.radians(np.asarray(ra, float)), np.radians(np.asarray(dec, float))
    flagged = np.asarray(flagged, bool)
    if len(a) < 2 or not flagged.any():
        return 0, 0
    xyz = np.column_stack([np.cos(d) * np.cos(a), np.cos(d) * np.sin(a), np.sin(d)])
    chord = 2.0 * math.sin(math.radians(arcsec / 3600.0) / 2.0)
    pairs = np.array(sorted(cKDTree(xyz).query_pairs(chord)), dtype=int).reshape(-1, 2)
    keep = flagged[pairs[:, 0]] | flagged[pairs[:, 1]]
    has = np.zeros(len(a), bool)
    has[pairs[:, 0]] = True
    has[pairs[:, 1]] = True
    return int((has & flagged).sum()), int(keep.sum())


def field_row(folder: Path, ls_frac: float, rless_frac: float) -> dict:
    fj = json.loads((folder / "field.json").read_text())
    t = pd.read_csv(folder / OBJECTS_FILE, usecols=lambda c: c in WANT or c.startswith("prior_"), low_memory=False)
    for c in WANT - set(t.columns):
        t[c] = np.nan
    top = E7.top_level(t).reset_index(drop=True)
    area = Q.cap_area_deg2(fj["radius_arcmin"])
    r = pd.to_numeric(top["std_mag__ls_r"], errors="coerce")
    other = pd.concat([pd.to_numeric(top[c], errors="coerce") for c in ("std_mag__ls_g", "std_mag__ls_i", "std_mag__ls_z")], axis=1).notna().any(axis=1)
    rless = (other & r.isna()).to_numpy()
    z = z_ab(top[f"{LS}flux_z"], top[f"{LS}mw_transmission_z"])
    deep = (z < Z_LIMIT).to_numpy()
    qso = (top["primary_class"].astype(str) == "QSO").to_numpy()
    ltype = top[f"{LS}type"]
    n_gaia = int(pd.to_numeric(top["gaia_dr3__phot_g_mean_mag"], errors="coerce").notna().sum())
    row = {"field": folder.name, "ra": fj["ra"], "dec": fj["dec"], "b_deg": Q.galactic_b(fj["ra"], fj["dec"]), "radius_arcmin": fj["radius_arcmin"], "area_deg2": area, "n_top": int(len(top)),
           "ls_frac": ls_frac, "rless_frac_of_ls": rless_frac, "n_gaia": n_gaia, "D_gaia": n_gaia / area,
           "n_qso_all": int(qso.sum()), "n_qso_rless_all": int((qso & rless).sum()),
           "n_qso_deep": int((qso & deep).sum()), "D_qso": float((qso & deep).sum()) / area, "n_qso_rless_deep": int((qso & rless & deep).sum()), "D_qso_rless": float((qso & rless & deep).sum()) / area,
           "n_rless_deep": int((rless & deep).sum()),
           # added after the first values were seen (post hoc): in some fields no r-less object has a z flux, so the depth limit cannot be applied to them
           "n_rless": int(rless.sum()), "n_rless_z_defined": int((rless & z.notna().to_numpy()).sum()), "n_qso_rless_z_undefined": int((qso & rless & z.isna().to_numpy()).sum()),
           "D_qso_all": float(qso.sum()) / area, "D_qso_rless_all": float((qso & rless).sum()) / area}
    row.update(type_counts(ltype[qso & deep], "qso_deep_type"))
    row.update(type_counts(ltype[qso & rless & deep], "qso_rless_deep_type"))
    row.update(type_counts(ltype[rless & deep], "rless_deep_type"))
    for tag, sel in (("all", qso & rless), ("deep", qso & rless & deep)):
        n_obj, n_pair = neighbour_counts(top["ra"], top["dec"], sel)
        row[f"qso_rless_{tag}_with_neighbour_1as"], row[f"qso_rless_{tag}_pairs_1as"] = n_obj, n_pair
    for lo, hi in Z_BINS:
        sel = rless & ((z >= lo) & (z < hi)).to_numpy()
        tag = f"z_{'lt' + format(hi, 'g') if lo == -np.inf else format(lo, 'g') + '_' + format(hi, 'g')}"
        row[f"n_rless_{tag}"], row[f"n_qso_of_rless_{tag}"] = int(sel.sum()), int((sel & qso).sum())
    priors = sorted(c for c in t.columns if c.startswith("prior_"))
    row["prior_columns_stored"] = ";".join(priors)
    for c in priors:
        row[f"median_{c}"] = float(pd.to_numeric(top[c], errors="coerce").median())
    return row


def spearman(table: pd.DataFrame, x: str = "D_qso", y: str = "D_gaia") -> dict:
    """Spearman rho of two columns over the rows (average ranks for ties), its two-sided p value, and the range of rho when each field is left out in turn."""
    from scipy.stats import spearmanr

    n = len(table)
    if n < 3 or table[x].nunique() < 2 or table[y].nunique() < 2:
        return {"n_fields": n, "rho": float("nan"), "p_two_sided": float("nan"), "loo_min": float("nan"), "loo_max": float("nan"), "judgeable": False}
    res = spearmanr(table[x], table[y])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # a leave-one-out sample without any variation has no rho (NaN, skipped by nanmin/nanmax)
        loo = [spearmanr(table[x].drop(i), table[y].drop(i)).statistic for i in table.index] if n > 3 else [float("nan")]
    return {"n_fields": n, "rho": float(res.statistic), "p_two_sided": float(res.pvalue), "loo_min": float(np.nanmin(loo)), "loo_max": float(np.nanmax(loo)), "judgeable": n >= MIN_FIELDS}


def summary(table: pd.DataFrame) -> pd.DataFrame:
    subsets = [("all fields", pd.Series(True, index=table.index)), (f"ls_frac >= {MIN_LS_FRAC:g}", table["ls_frac"] >= MIN_LS_FRAC), ("|b| >= 20 deg", table["b_deg"].abs() >= 20.0), ("|b| < 20 deg", table["b_deg"].abs() < 20.0)]
    return pd.DataFrame([{"subset": name, **spearman(table[sel].reset_index(drop=True))} for name, sel in subsets])


def posthoc_summary(table: pd.DataFrame) -> pd.DataFrame:
    """POST HOC (not pre-registered; written after the first values showed that z_AB is undefined for every r-less object of 11 of the 19 fields, which sets their ``D_qso`` to 0 by construction): the
    same rank correlation (with ``D_gaia``) over the fields where the depth limit can be applied (``n_rless_deep > 0``), and with the QSO density WITHOUT a depth limit (``D_qso_all``, ``D_qso_rless_all``;
    the depth then differs between fields) over all fields and the two latitude halves."""
    high = table["b_deg"].abs() >= 20.0
    spec = [("z_AB defined (n_rless_deep > 0): D_qso", table["n_rless_deep"] > 0, "D_qso"),
            ("all fields: D_qso_all (no depth limit)", pd.Series(True, index=table.index), "D_qso_all"),
            ("all fields: D_qso_rless_all (no depth limit)", pd.Series(True, index=table.index), "D_qso_rless_all"),
            ("|b| >= 20 deg: D_qso_all", high, "D_qso_all"),
            ("|b| < 20 deg: D_qso_all", ~high, "D_qso_all")]
    return pd.DataFrame([{"subset": name, "x": col, "status": "post hoc", **spearman(table[sel].reset_index(drop=True), x=col)} for name, sel, col in spec])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fields-root", type=Path, required=True, help="set-B field folders (field.json + objects_blind.csv.gz)")
    ap.add_argument("--ls-bands", type=Path, required=True, help="e7_value_free_checks/set_b_ls_bands.csv (selects the fields with rless_frac_of_ls > 0.5)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    bands = pd.read_csv(a.ls_bands)
    chosen = bands[bands["rless_frac_of_ls"] > 0.5].sort_values("field")
    if chosen.empty:
        raise SystemExit("no field with rless_frac_of_ls > 0.5")
    rows = [field_row(a.fields_root / r.field, r.ls_frac, r.rless_frac_of_ls) for r in chosen.itertuples()]
    table = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out / "rless_fields_default_arm.csv", index=False, float_format="%.6g")
    s = summary(table)
    s.to_csv(a.out / "spearman_dqso_dgaia.csv", index=False, float_format="%.6g")
    posthoc_summary(table).to_csv(a.out / "spearman_posthoc.csv", index=False, float_format="%.6g")
    (a.out / "definitions.json").write_text(json.dumps({"fields": "rless_frac_of_ls > 0.5 in the set_b_ls_bands.csv given", "z_limit": Z_LIMIT, "z_bins": [[None if lo == -np.inf else lo, hi] for lo, hi in Z_BINS],
                                                           "match_arcsec": MATCH_ARCSEC, "min_fields_to_judge": MIN_FIELDS, "ls_frac_subset": MIN_LS_FRAC, "predictions_commit": "4d47a2d"}, indent=1) + "\n")
    print(s.to_string(index=False, float_format=lambda v: f"{v:.3g}"))
    RI.write(a.out, inputs=[a.ls_bands] + [a.fields_root / f / n for f in chosen["field"] for n in ("field.json", OBJECTS_FILE)], t0=t0, status="ok",
             note="E7b: stored default-arm labels in the set-B fields without LS r: matched-depth QSO density, LS type, 1 arcsec neighbours, z bins, Spearman rho with the Gaia density",
             extra={"n_fields": int(len(table))})
    return 0


if __name__ == "__main__":
    sys.exit(main())

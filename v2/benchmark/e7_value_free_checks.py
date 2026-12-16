#!/usr/bin/env python3
"""Value-free checks for E7 (post-M2 exploration; research-direction session request, 2026-12-08): where the Legacy Surveys r band is missing, and what is stored of set B.

    python e7_value_free_checks.py --set-a DIR --set-b DIR --sdss-sky DIR --out DIR

Four tables, none of which judges anything:

1. ``set_a_ls_bands.csv`` / ``set_b_ls_bands.csv`` -- per field of an independent-field set (``<field>/objects_blind.csv.gz``): how many top-level objects have any Legacy Surveys (LS) optical magnitude
   (``ls_frac``), how many of those have an r (``r_frac_of_ls``), and how many have g, i or z but no r (``rless_frac_of_ls``; ``n_gz_no_r`` = g AND z but no r).  Only ``parent_object_id`` and the four
   ``std_mag__ls_<band>`` columns are read: no label and no truth column (the research session asked for exactly this for set A).
2. ``set_b_evidence_storage.csv`` -- per set-B field, how many objects the field table holds and how many rows the stored evidence table ``objects_blind_evidence.csv.gz`` holds (its ``object_id`` column
   only).  Stage 5 of the pipeline (``Preprocess/05_likelihood_vectors.py``) fuses the ``evidence_json`` of every object, so a stage-5 re-run from the stored products needs one evidence row per object.
   This table also reads ``primary_class`` (OUR blind label, not a truth class) to count the QSO labels and the r-less QSO labels that have a stored evidence row.
3. ``sdss_sky_train_rless.csv`` -- the sdss_sky sample's ``train`` rows (the M2 scoring sample): per |b| bin and Gaia presence, how many have an LS row, and how many have LS g AND z but no r.  Read from the
   manifest (``benchmark_id``, ``split``, ``has_gaia_dr3``), the truth table (``benchmark_id``, ``gal_b``: NOT ``truth_class``) and the LS feature table (``flux_ivar_<band>``): no class is read.
4. ``set_b_field_pools.csv`` -- the sampling pool of every set-B field from its name (``select_fields_b.py``: ``bsgp`` ..., the ``special`` fields are the ones chosen around an object).

Definitions (choices of this tool, none comes from a paper):
* a TOP-LEVEL object has an empty ``parent_object_id`` (component rows copy the parent's values and are not counted again);
* "has an LS magnitude" = a finite ``std_mag__ls_g/r/i/z``; "r-less" = a finite g, i or z and no finite r (the same pattern as ``qso_field_density.py``'s ``ls_rless``, there per top-level object, here per LS row);
* sdss_sky: a band is observed when its ``flux_ivar_<band>`` is > 0 (the rule of ``Preprocess/ls_bands.observed``; the stored set tables have magnitudes, not fluxes, hence the other rule above);
  every ``benchmark_id`` must have at most one LS row (it has: the sample's feature table is one row per object) or the tool stops; high latitude = |b| >= 20 deg, as in the M2 main bins.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

OBJECTS_FILE = "objects_blind.csv.gz"
EVIDENCE_FILE = "objects_blind_evidence.csv.gz"
BANDS = ("g", "r", "i", "z")
HIGH_LAT = 20.0  # |b| >= 20 deg is "high latitude" (the M2 main bins)
POOL_PREFIXES = ("bsgp", "bngp", "bs82", "bsth", "blam")  # select_fields_b.py: sgp, ngp, s82, sth, lam pools


def ls_band_row(top: pd.DataFrame) -> dict:
    """LS band counts of the top-level rows ``top`` (a frame with the four ``std_mag__ls_<band>`` columns; a missing column counts as no magnitude)."""
    finite = {b: top[f"std_mag__ls_{b}"].notna().to_numpy() if f"std_mag__ls_{b}" in top else np.zeros(len(top), bool) for b in BANDS}
    any_ls = finite["g"] | finite["r"] | finite["i"] | finite["z"]
    rless = any_ls & ~finite["r"]
    n_ls = int(any_ls.sum())
    return {
        "n_top": int(len(top)),
        "n_ls": n_ls,
        "ls_frac": n_ls / len(top) if len(top) else float("nan"),
        "n_r": int(finite["r"].sum()),
        "r_frac_of_ls": float(finite["r"].sum()) / n_ls if n_ls else float("nan"),
        "n_rless": int(rless.sum()),
        "rless_frac_of_ls": float(rless.sum()) / n_ls if n_ls else float("nan"),
        "n_gz_no_r": int((finite["g"] & finite["z"] & ~finite["r"]).sum()),
    }


def top_level(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[frame["parent_object_id"].isna() | (frame["parent_object_id"].astype(str).str.strip() == "")]


def read_ls_columns(path: Path) -> pd.DataFrame:
    """Only ``parent_object_id`` and the LS magnitudes of a field table (no label, no truth, no other column)."""
    want = {"parent_object_id", *(f"std_mag__ls_{b}" for b in BANDS)}
    return pd.read_csv(path, usecols=lambda c: c in want, low_memory=False)


def field_ls_table(root: Path) -> pd.DataFrame:
    rows = []
    for folder in sorted(p for p in root.iterdir() if (p / OBJECTS_FILE).exists()):
        frame = read_ls_columns(folder / OBJECTS_FILE)
        if "parent_object_id" not in frame:
            raise SystemExit(f"{folder / OBJECTS_FILE}: no parent_object_id column")
        rows.append({"field": folder.name, **ls_band_row(top_level(frame))})
    if not rows:
        raise SystemExit(f"{root}: no field folder with {OBJECTS_FILE}")
    return pd.DataFrame(rows)


def evidence_storage_row(objects: pd.DataFrame, evidence_ids: pd.Series) -> dict:
    """Stored evidence rows against the objects of a field (``objects``: ``object_id``, ``parent_object_id``, ``primary_class``, LS magnitudes).

    The QSO label is OURS (blind mode), as in ``qso_field_density.py``; ``n_qso_rless`` = our top-level QSO labels with g, i or z but no LS r."""
    top = top_level(objects)
    stored = set(evidence_ids.astype(str))
    in_store = top["object_id"].astype(str).isin(stored).to_numpy()
    qso = (top["primary_class"] == "QSO").to_numpy()
    finite = {b: top[f"std_mag__ls_{b}"].notna().to_numpy() if f"std_mag__ls_{b}" in top else np.zeros(len(top), bool) for b in BANDS}
    rless = (finite["g"] | finite["r"] | finite["i"] | finite["z"]) & ~finite["r"]
    return {
        "n_obj": int(len(objects)),
        "n_top": int(len(top)),
        "n_evidence_rows": int(len(evidence_ids)),
        "n_qso": int(qso.sum()),
        "n_qso_with_evidence": int((qso & in_store).sum()),
        "n_qso_rless": int((qso & rless).sum()),
        "n_qso_rless_with_evidence": int((qso & rless & in_store).sum()),
    }


def evidence_storage_table(root: Path) -> pd.DataFrame:
    rows = []
    want = {"object_id", "parent_object_id", "primary_class", *(f"std_mag__ls_{b}" for b in BANDS)}
    for folder in sorted(p for p in root.iterdir() if (p / OBJECTS_FILE).exists()):
        objects = pd.read_csv(folder / OBJECTS_FILE, usecols=lambda c: c in want, low_memory=False)
        ev_path = folder / EVIDENCE_FILE
        ids = pd.read_csv(ev_path, usecols=["object_id"])["object_id"] if ev_path.exists() else pd.Series([], dtype=str)
        rows.append({"field": folder.name, "has_evidence_file": ev_path.exists(), **evidence_storage_row(objects, ids)})
    return pd.DataFrame(rows)


def pool_of(name: str) -> str:
    """The sampling pool of a set-B field from its name (``bsgp_354m25`` -> ``sgp``); anything else was chosen around an object (``special``)."""
    head = name.split("_", 1)[0]
    return head[1:] if head in POOL_PREFIXES else "special"


def sdss_sky_train_table(manifest: pd.DataFrame, gal_b: pd.DataFrame, ls: pd.DataFrame, split: str = "train") -> pd.DataFrame:
    """Per |b| bin and Gaia presence: rows of ``split``, rows with an LS row, LS g AND z but no r (``rless_gz``), and any band but no r (``rless_any``).

    ``manifest``: benchmark_id, split, has_gaia_dr3; ``gal_b``: benchmark_id, gal_b; ``ls``: benchmark_id, flux_ivar_<band>.  A benchmark_id with two LS rows stops the tool."""
    if ls["benchmark_id"].duplicated().any():
        raise ValueError("a benchmark_id has more than one LS row: the nearest-row choice is not defined here")
    t = manifest[manifest["split"] == split][["benchmark_id", "has_gaia_dr3"]].merge(gal_b[["benchmark_id", "gal_b"]], on="benchmark_id", how="left", validate="one_to_one")
    if t["gal_b"].isna().any():
        raise ValueError(f"{int(t['gal_b'].isna().sum())} rows of the {split} split have no gal_b")
    t = t.merge(ls, on="benchmark_id", how="left", validate="one_to_one")
    t["has_ls"] = t["benchmark_id"].isin(ls["benchmark_id"])
    seen = {b: (t[f"flux_ivar_{b}"].fillna(0) > 0).to_numpy() if f"flux_ivar_{b}" in t else np.zeros(len(t), bool) for b in BANDS}
    has_ls = t["has_ls"].to_numpy()
    t["rless_gz"] = has_ls & seen["g"] & seen["z"] & ~seen["r"]
    t["rless_any"] = has_ls & ~seen["r"] & (seen["g"] | seen["i"] | seen["z"])
    t["lat_bin"] = np.where(t["gal_b"].abs() >= HIGH_LAT, "|b|>=20", "|b|<20")
    t["has_gaia_dr3"] = t["has_gaia_dr3"].astype(bool)
    g = t.groupby(["lat_bin", "has_gaia_dr3"]).agg(n=("benchmark_id", "size"), n_ls=("has_ls", "sum"), n_rless_gz=("rless_gz", "sum"), n_rless_any=("rless_any", "sum")).reset_index()
    total = {"lat_bin": "all", "has_gaia_dr3": "all", "n": int(len(t)), "n_ls": int(has_ls.sum()), "n_rless_gz": int(t["rless_gz"].sum()), "n_rless_any": int(t["rless_any"].sum())}
    return pd.concat([g, pd.DataFrame([total])], ignore_index=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set-a", type=Path, required=True, help="folder with the set-A field folders (validation-data: v2/benchmark/independent_fields)")
    ap.add_argument("--set-b", type=Path, required=True, help="folder with the set-B field folders (validation-data: v2/benchmark/independent_fields_b)")
    ap.add_argument("--sdss-sky", type=Path, required=True, help="v2/benchmark/sdss_sky (manifest.csv, truth.csv, catalog_features/desi_legacy_trd.csv.gz)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    set_a, set_b = field_ls_table(a.set_a), field_ls_table(a.set_b)
    set_a.to_csv(a.out / "set_a_ls_bands.csv", index=False, float_format="%.6g")
    set_b.to_csv(a.out / "set_b_ls_bands.csv", index=False, float_format="%.6g")
    store = evidence_storage_table(a.set_b)
    store.to_csv(a.out / "set_b_evidence_storage.csv", index=False)
    pools = pd.DataFrame({"field": set_b["field"], "pool": [pool_of(f) for f in set_b["field"]]})
    pools.to_csv(a.out / "set_b_field_pools.csv", index=False)
    manifest = pd.read_csv(a.sdss_sky / "manifest.csv", usecols=["benchmark_id", "split", "has_gaia_dr3"])
    gal_b = pd.read_csv(a.sdss_sky / "truth.csv", usecols=["benchmark_id", "gal_b"])
    ls = pd.read_csv(a.sdss_sky / "catalog_features" / "desi_legacy_trd.csv.gz", usecols=lambda c: c == "benchmark_id" or (c.startswith("flux_ivar_") and c[len("flux_ivar_"):] in BANDS))
    sky = sdss_sky_train_table(manifest, gal_b, ls)
    sky.to_csv(a.out / "sdss_sky_train_rless.csv", index=False)
    print(f"set A: {len(set_a)} fields, {int((set_a.n_ls == 0).sum())} without any LS magnitude; fully r-less (rless_frac_of_ls > 0.5): {int((set_a.rless_frac_of_ls > 0.5).sum())}")
    print(f"set B: {len(set_b)} fields, {int((set_b.n_ls == 0).sum())} without any LS magnitude; fully r-less (rless_frac_of_ls > 0.5): {int((set_b.rless_frac_of_ls > 0.5).sum())}")
    print(f"set B evidence rows: {int(store.n_evidence_rows.sum())} of {int(store.n_obj.sum())} objects")
    print(sky.to_string(index=False))
    (a.out / "definitions.json").write_text(json.dumps({"top_level": "parent_object_id empty", "has_ls": "finite std_mag__ls_g/r/i/z", "rless": "finite g, i or z and no finite r", "n_gz_no_r": "finite g and z, no finite r",
                                                           "sdss_sky_observed_band": "flux_ivar_<band> > 0", "high_latitude_abs_b_deg": HIGH_LAT, "sdss_sky_split": "train", "pools": list(POOL_PREFIXES)}, indent=1) + "\n")
    RI.write(a.out, inputs=[a.set_a, a.set_b, a.sdss_sky / "manifest.csv", a.sdss_sky / "truth.csv", a.sdss_sky / "catalog_features" / "desi_legacy_trd.csv.gz"], t0=t0, status="ok",
             note="E7 value-free checks: LS r-less fractions of set A/B, stored evidence rows of set B, sdss_sky train r-less counts (no truth class read)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

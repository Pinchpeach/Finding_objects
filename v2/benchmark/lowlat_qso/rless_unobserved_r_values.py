#!/usr/bin/env python3
"""The value every r column takes in a Legacy Surveys row where r was not observed (PREREG_RLESS_UNOBSERVED_VALUES_2026-12-06.md): counts only, no mask is built here.

    python rless_unobserved_r_values.py --raw ROOT --arms rless_third/arms.csv --out DIR

``ROOT`` holds the raw collector files of the rejudgement (``<region>/raw/*/desi_legacy_*.csv``; ``validation-data:raw_archive/rless_third``).  An unobserved row has ``nobs_r == 0``; an observed
row ``nobs_r > 0`` and ``flux_ivar_r > 0``.  A column is ``constant`` when every unobserved row has the same value (NaN equal to NaN), ``nonconstant`` otherwise (it is not masked), ``absent`` when the
collector does not receive it.  ``shape_r`` and ``shape_r_ivar`` are the half-light radius of the Tractor model, not r-band columns: they are listed and flagged, never put in the mask list.
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402

# columns of the draft's section 1 (r-band columns of the LS catalogue) plus the two ``shape_r`` look-alikes
R_BAND_COLUMNS = [
    "flux_r", "flux_ivar_r", "nobs_r", "fiberflux_r", "fibertotflux_r", "apflux_r", "apflux_ivar_r", "apflux_resid_r", "apflux_masked_r", "apflux_blobresid_r",
    "psfdepth_r", "galdepth_r", "psfsize_r", "rchisq_r", "fracflux_r", "fracmasked_r", "fracin_r", "anymask_r", "allmask_r", "mw_transmission_r",
]
NOT_A_BAND = ["shape_r", "shape_r_ivar"]  # half-light radius (Tractor): the name ends in _r, the quantity is not the r band
CANDIDATES = R_BAND_COLUMNS + NOT_A_BAND
EXISTING_ZERO_R = ["flux_r", "flux_ivar_r", "nobs_r", "fiberflux_r", "fracflux_r"]  # the r columns of mask_ls_bands.ZERO (all set to 0)


def read_rows(root: Path, arms: pd.DataFrame) -> pd.DataFrame:
    """Every row of every ``desi_legacy_*.csv`` under ROOT with its region and arm (region = first path component under ROOT)."""
    files = sorted(glob.glob(str(root / "*" / "raw" / "*" / "desi_legacy_*.csv")))
    if not files:
        raise SystemExit(f"no desi_legacy_*.csv under {root}/<region>/raw/*/")
    arm_of = dict(zip(arms["region"].astype(str), arms["arm"].astype(str)))
    parts = []
    for f in files:
        region = Path(f).relative_to(root).parts[0]
        d = pd.read_csv(f, low_memory=False)
        d["region"] = region
        d["arm"] = arm_of.get(region, "unknown")
        parts.append(d)
    return pd.concat(parts, ignore_index=True)


def _same(a: pd.Series, mode) -> np.ndarray:
    v = a.to_numpy()
    return (pd.isna(v) if pd.isna(mode) else v == mode)


U_DEFS = ("nobs0", "nobs0_ivar_nonpos")  # nobs0: nobs_r == 0 (pre-registered first run); nobs0_ivar_nonpos: also flux_ivar_r not positive = the ``nobs_r_zero`` of the cause decomposition (ADDENDUM 1)


def unobserved_mask(x: pd.DataFrame, u_def: str = "nobs0") -> pd.Series:
    nobs = pd.to_numeric(x["nobs_r"], errors="coerce")
    m = nobs == 0
    if u_def == "nobs0_ivar_nonpos":
        m = m & ~(pd.to_numeric(x["flux_ivar_r"], errors="coerce") > 0)
    elif u_def != "nobs0":
        raise ValueError(f"u_def must be one of {U_DEFS}")
    return m


def column_table(x: pd.DataFrame, arm_label: str, u_def: str = "nobs0") -> pd.DataFrame:
    """One row per candidate column for the rows of one arm (or ALL): its value in the unobserved rows U and what the observed rows O have."""
    nobs = pd.to_numeric(x.get("nobs_r"), errors="coerce")
    ivar = pd.to_numeric(x.get("flux_ivar_r"), errors="coerce")
    U = x[unobserved_mask(x, u_def)]
    O = x[(nobs > 0) & (ivar > 0)]
    rows = []
    for c in CANDIDATES:
        r = dict(column=c, arm=arm_label, is_band_column=c not in NOT_A_BAND, n_unobserved_rows=len(U), n_observed_rows=len(O))
        if c not in x.columns:
            r.update(status="absent")
            rows.append(r)
            continue
        u = U[c]
        mode = u.mode(dropna=False)
        mode = mode.iloc[0] if len(mode) else np.nan
        same = _same(u, mode)
        o_same = _same(O[c], mode) if len(O) else np.array([], bool)
        fin = pd.to_numeric(u, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        r.update(
            status="constant" if len(U) and bool(same.all()) else ("nonconstant" if len(U) else "no_unobserved_rows"),
            mode_value=mode, n_mode=int(same.sum()), share_mode=float(same.mean()) if len(U) else np.nan, n_exceptions=int((~same).sum()),
            n_nan=int(u.isna().sum()), n_distinct=int(u.nunique(dropna=False)), min_value=fin.min() if len(fin) else np.nan, max_value=fin.max() if len(fin) else np.nan,
            observed_share_equal_mode=float(o_same.mean()) if len(o_same) else np.nan, observed_n_distinct=int(O[c].nunique(dropna=False)) if len(O) else 0,
        )
        rows.append(r)
    return pd.DataFrame(rows)


def row_checks(x: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for arm, g in [("ALL", x)] + [(a, d) for a, d in x.groupby("arm")]:
        nobs = pd.to_numeric(g["nobs_r"], errors="coerce")
        ivar = pd.to_numeric(g["flux_ivar_r"], errors="coerce")
        rows.append(dict(
            arm=arm, n_rows=len(g), n_nobs_zero=int((nobs == 0).sum()), n_nobs_nan=int(nobs.isna().sum()), n_nobs_zero_ivar_positive=int(((nobs == 0) & (ivar > 0)).sum()),
            n_nobs_positive_ivar_not_positive=int(((nobs > 0) & ~(ivar > 0)).sum()), n_observed=int(((nobs > 0) & (ivar > 0)).sum()),
        ))
    return pd.DataFrame(rows)


def zero_vs_constants(tab: pd.DataFrame) -> pd.DataFrame:
    """Does ``mask_ls_bands.ZERO`` (value 0) give the notation of a real unobserved row?  One row per r column of ZERO, in the ALL table."""
    a = tab[tab.arm == "ALL"].set_index("column")
    rows = []
    for c in EXISTING_ZERO_R:
        s = a.at[c, "status"] if c in a.index else "absent"
        m = a.at[c, "mode_value"] if s in ("constant", "nonconstant") else np.nan
        rows.append(dict(column=c, status=s, zero_gives=0.0, unobserved_mode=m, same_notation=bool(s == "constant" and m == 0)))
    return pd.DataFrame(rows)


def mask_list(tab: pd.DataFrame) -> dict:
    a = tab[(tab.arm == "ALL") & (tab.status == "constant") & tab.is_band_column]
    out = {}
    for _, r in a.iterrows():
        v = r["mode_value"]
        out[r["column"]] = None if pd.isna(v) else float(v)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--arms", type=Path, required=True)
    ap.add_argument("--u-def", choices=U_DEFS, default="nobs0", help="definition of an unobserved row (default: nobs_r == 0, as pre-registered; ADDENDUM 1: nobs0_ivar_nonpos)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    x = read_rows(a.raw, pd.read_csv(a.arms))
    tabs = [column_table(x, "ALL", a.u_def)] + [column_table(g, arm, a.u_def) for arm, g in x.groupby("arm")]
    tab = pd.concat(tabs, ignore_index=True)
    tab.to_csv(a.out / "r_columns_unobserved.csv", index=False)
    row_checks(x).to_csv(a.out / "row_checks.csv", index=False)
    zero_vs_constants(tab).to_csv(a.out / "zero_vs_constants.csv", index=False)
    (a.out / "r_only_mask.json").write_text(json.dumps(mask_list(tab), indent=1) + "\n")
    RI.write_args(a, ("raw", "arms"), t0=t0, note=f"PREREG_RLESS_UNOBSERVED_VALUES_2026-12-06 (u_def={a.u_def}): value of every r column in a Legacy Surveys row without r")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

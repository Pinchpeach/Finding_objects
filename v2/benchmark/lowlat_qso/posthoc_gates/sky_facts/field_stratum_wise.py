"""Per field: split the stratum  Gaia-less  AND  |b| >= 20 deg  AND  Legacy Surveys PSF  by whether the object already has an AllWISE row.

Definitions (the same as ``field_facts.py`` / ``field_fill.py``, so the stratum total equals ``n_gaialess_tok_highb_ls_PSF`` of ``per_field_facts.csv``):
  * Gaia-less      : the token "Gaia DR3" is not in the "|"-separated ``catalogs`` string.
  * |b| >= 20      : per object, from ``ra``/``dec`` (``field_facts.gal_b``, IAU 1958 north pole).
  * LS PSF         : the token "DESI Legacy Surveys DR10" is in ``catalogs`` and ``desi_legacy_surveys_dr10__type`` (stripped) is "PSF".
  * AllWISE row    : the repository's own ``wise_fill.apply`` condition, ``no_row = catalogs has no "AllWISE" substring AND allwise__W1mag NaN AND allwise__W2mag NaN``;
                     "present" is ``~no_row``.  The reasons of the rows without a row are the ones ``wise_fill.apply(df, "F1")`` writes (module not modified).
Reads only the columns in ``COLUMNS`` (no classification column).  No network from here; the caller streams the blob.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "Preprocess"))
import field_facts as FF  # noqa: E402
import wise_fill as WF  # noqa: E402

LS = WF.LS
COLUMNS = ["catalogs", "ra", "dec", LS + "type", LS + "maskbits",
           LS + "flux_w1", LS + "flux_w2", LS + "flux_ivar_w1", LS + "flux_ivar_w2", "allwise__W1mag", "allwise__W2mag"]
REASONS = (WF.REASON_FILLED, WF.REASON_BELOW_LISTING, WF.REASON_NO_PHOTOMETRY)
NO_COLUMNS = "no_ls_columns_in_table"  # the table lacks the forced-photometry columns: apply() returns without a reason column
FIELDS = ["field", "n_rows", "n_stratum", "n_stratum_without_ls_token", "n_present", "n_absent", "absent_ls_ok_both", "absent_ls_ok_one", "absent_ls_ok_none"] + \
         ["absent_reason__" + r for r in REASONS + (NO_COLUMNS,)] + ["absent_reason__other"]


def stratum_counts(d: pd.DataFrame, field: str) -> dict:
    """One line of the table for one field table ``d`` (already read with the columns of ``COLUMNS`` that it has)."""
    n = len(d)
    cats = d["catalogs"].fillna("").astype(str) if "catalogs" in d else pd.Series("", index=d.index)
    tok = cats.str.split("|")
    gaialess = ~tok.apply(lambda t: "Gaia DR3" in t)
    ls_tok = tok.apply(lambda t: "DESI Legacy Surveys DR10" in t)
    num = lambda c: pd.to_numeric(d[c], errors="coerce") if c in d else pd.Series(np.nan, index=d.index)
    b = pd.Series(FF.gal_b(num("ra").to_numpy(float), num("dec").to_numpy(float)), index=d.index)
    psf = (d[LS + "type"].fillna("").astype(str).str.strip() == "PSF") if (LS + "type") in d else pd.Series(False, index=d.index)
    base = gaialess & (b.abs() >= 20) & psf
    stratum = base & ls_tok
    no_row = ~cats.str.contains("AllWISE", regex=False) & num("allwise__W1mag").isna() & num("allwise__W2mag").isna()
    out_frame, _ = WF.apply(d, WF.MAIN_ARM)
    reason = out_frame[WF.REASON_COLUMN].fillna("") if WF.REASON_COLUMN in out_frame else pd.Series(NO_COLUMNS, index=d.index)
    i1, i2 = num(LS + "flux_ivar_w1"), num(LS + "flux_ivar_w2")
    ok1 = num(LS + "flux_w1").notna() & i1.notna() & (i1 > 0)
    ok2 = num(LS + "flux_w2").notna() & i2.notna() & (i2 > 0)
    absent = stratum & no_row
    r = {"field": field, "n_rows": int(n), "n_stratum": int(stratum.sum()), "n_stratum_without_ls_token": int(base.sum()),
         "n_present": int((stratum & ~no_row).sum()), "n_absent": int(absent.sum()),
         "absent_ls_ok_both": int((absent & ok1 & ok2).sum()), "absent_ls_ok_one": int((absent & (ok1 ^ ok2)).sum()), "absent_ls_ok_none": int((absent & ~ok1 & ~ok2).sum())}
    for name in REASONS + (NO_COLUMNS,):
        r["absent_reason__" + name] = int((absent & reason.eq(name)).sum())
    r["absent_reason__other"] = int((absent & ~reason.isin(REASONS + (NO_COLUMNS,))).sum())
    return r


def stratum_counts_from_bytes(raw: bytes, field: str) -> dict:
    head = pd.read_csv(io.BytesIO(raw), compression="gzip", nrows=0)
    use = [c for c in COLUMNS if c in head.columns]
    d = pd.read_csv(io.BytesIO(raw), compression="gzip", usecols=use, low_memory=False)
    return stratum_counts(d, field)

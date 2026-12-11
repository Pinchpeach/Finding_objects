#!/usr/bin/env python3
"""Is a benchmark object a member of a published quasar list?  Positions within a radius (M2, ``PLAN_M2_PUBLISHED_QSO_LISTS_2026-12-06.md`` sections 3-5), offline.

    python list_membership.py --sample sdss_sky/truth.csv --sample-cols ra dec --sample-id-col gaia_source_id --key benchmark_id \
        --manifest sdss_sky/manifest.csv --allowed-splits train \
        --list LISTFILE --list-cols RA DEC --list-id-col GAIA_ID --list-name quaia --out DIR [--radius-arcsec 1.0]

What a "member" is (fixed here, before any list was opened): the list FILE has a row within ``radius`` of the object.  The list is already a candidate table with its own cut, so
membership is "has a row", not "has a row with a probability above X" (a higher cut inside the table is a separate decision of the pre-registration, not made here).  The radius is
inclusive (separation <= radius, with 1e-9 arcsec of room for float64 rounding on the boundary).  Per object:

* ``status``      ``member`` / ``not_member`` / ``no_position`` (the object has no usable position: it is NOT counted as "not in the list");
* ``sep_arcsec``  separation to the nearest list row inside the radius, else missing; ``n_within`` rows of the list inside the radius (more than one = the position is ambiguous, counted);
* ``list_row``    0-based row number of the nearest row in the list AS READ (ties on the separation go to the smaller row number: the answer does not depend on how the tree was built);
* ``list_id`` / ``agreement``  with an identifier column on both sides (Gaia ``source_id``): the second, position-free reading.  ``position_and_id`` (the matched row carries the object's
  id), ``position_only_id_differs`` (a row is inside the radius but it has another id: the match is on a different object, or the object's id is not the one the list holds),
  ``id_only`` (no row in the radius, but the object's id is in the list: the positions differ by more than the radius, e.g. proper motion between the epochs; no epoch propagation is
  done here), ``neither``, and ``no_id`` (no id on one side).  The pre-registration counts how many objects the two readings disagree on and reports both.

Why identifiers are read as TEXT and a float id column is refused: a Gaia ``source_id`` has 19 digits and a float64 keeps 15-16, so two different sources can turn into the same float
(the lesson of the ADDENDUM 5m measurement tools: ids as text).

Why the column names are arguments and not constants: the names of the columns of the Zenodo files and the VizieR tables are not confirmed (the plan, section 2, is from a web
search summary).  The test queries of plan section 7 come first and the pre-registration records the names; a list whose names differ from it stops the run, it is not adapted.

Why a split guard: the plan reads the 5,848 train objects of the sky benchmark only.  Their positions are matched here, the test and calibration positions are not (they are not sent to a
service either).  ``--manifest`` + ``--allowed-splits`` make the tool fail when the sample holds an id of another split (``cv_folds.reject_split_ids``); a sample that has no
split at all (a list of DESI items, whose membership table is made without scoring) says so with ``--sample-has-no-split``.

The sphere: positions become unit vectors and a k-d tree on the list finds the candidates inside the chord of the radius; the separation that is reported and compared with the radius is the
haversine angle in float64 (exact at the arcsecond; the chord is only the pre-selection and is widened by the same 2e-9 arcsec, so the one tolerance on the boundary is ``EPS_ARCSEC``).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import cv_folds  # noqa: E402  (reject_split_ids: the guard against reading a split that is not allowed)
import run_info as RI  # noqa: E402

EPS_ARCSEC = 1e-9  # a pair that lies exactly on the radius is computed as radius +- 1e-12 arcsec by float64: it is a member (inclusive), a pair 1e-6 arcsec outside is not
MAX_RADIUS_ARCSEC = 60.0  # a radius of an arcminute or more is not "the same object" any more: refuse it instead of matching crowds
STATUSES = ("member", "not_member", "no_position")
AGREEMENTS = ("position_and_id", "position_only_id_differs", "id_only", "neither", "no_id")


def _valid_position(ra, dec) -> np.ndarray:
    ra = np.asarray(ra, dtype=float)
    dec = np.asarray(dec, dtype=float)
    return np.isfinite(ra) & np.isfinite(dec) & (np.abs(dec) <= 90.0)


def unit_vectors(ra_deg, dec_deg) -> np.ndarray:
    ra, dec = np.radians(np.asarray(ra_deg, dtype=float)), np.radians(np.asarray(dec_deg, dtype=float))
    return np.column_stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)])


def separation_arcsec(ra1, dec1, ra2, dec2) -> np.ndarray:
    """Great-circle separation (haversine, float64), arcseconds; arguments broadcast."""
    r1, d1, r2, d2 = (np.radians(np.asarray(v, dtype=float)) for v in (ra1, dec1, ra2, dec2))
    h = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((r2 - r1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0.0, 1.0)))) * 3600.0


def _ids_as_text(frame: pd.DataFrame, col: str, what: str) -> pd.Series:
    s = frame[col]
    if pd.api.types.is_float_dtype(s):
        raise ValueError(f"{what} id column '{col}' is a float column: a 19-digit source_id does not survive float64; read it as text (dtype=str)")
    out = s.astype("string").str.strip()
    return out.mask(out.isin(["", "nan", "NaN", "<NA>", "None", "-1", "0"]))  # "0" / "-1": the placeholders the archives use for "no id"


def match_membership(sample: pd.DataFrame, listing: pd.DataFrame, *, key: str = "benchmark_id", sample_cols=("ra", "dec"), list_cols=("ra", "dec"), radius_arcsec: float = 1.0,
                     sample_id_col: str | None = None, list_id_col: str | None = None) -> tuple[pd.DataFrame, dict]:
    """Membership of every ``sample`` row in ``listing``.  Returns (table with one row per sample row, in the sample's order; counts of what was set aside)."""
    from scipy.spatial import cKDTree

    if not (0 < radius_arcsec <= MAX_RADIUS_ARCSEC):
        raise ValueError(f"radius must be in (0, {MAX_RADIUS_ARCSEC}] arcsec, got {radius_arcsec}")
    for need, frame, what in ((key, sample, "sample"), (sample_cols[0], sample, "sample"), (sample_cols[1], sample, "sample"), (list_cols[0], listing, "list"), (list_cols[1], listing, "list")):
        if need not in frame.columns:
            raise ValueError(f"{what} has no column '{need}'")
    if sample[key].duplicated().any():
        raise ValueError(f"duplicate {key} in the sample (first: {sample.loc[sample[key].duplicated(), key].head(3).tolist()})")
    if (sample_id_col is None) != (list_id_col is None):
        raise ValueError("give both --sample-id-col and --list-id-col, or neither")

    s_ra, s_dec = pd.to_numeric(sample[sample_cols[0]], errors="coerce").to_numpy(), pd.to_numeric(sample[sample_cols[1]], errors="coerce").to_numpy()
    l_ra, l_dec = pd.to_numeric(listing[list_cols[0]], errors="coerce").to_numpy(), pd.to_numeric(listing[list_cols[1]], errors="coerce").to_numpy()
    s_ok, l_ok = _valid_position(s_ra, s_dec), _valid_position(l_ra, l_dec)
    info = dict(sample_rows=int(len(sample)), sample_no_position=int((~s_ok).sum()), list_rows=int(len(listing)), list_rows_no_position=int((~l_ok).sum()), radius_arcsec=float(radius_arcsec))

    n = len(sample)
    sep, n_within, list_row = np.full(n, np.nan), np.zeros(n, dtype=int), np.full(n, -1, dtype=int)
    l_rows = np.flatnonzero(l_ok)
    if len(l_rows) and s_ok.any():
        tree = cKDTree(unit_vectors(l_ra[l_rows], l_dec[l_rows]))
        chord = 2.0 * np.sin(np.radians((radius_arcsec + 2 * EPS_ARCSEC) / 3600.0) / 2.0)  # pre-selection only; the one tolerance is EPS_ARCSEC, applied to the haversine below
        s_rows = np.flatnonzero(s_ok)
        cand = tree.query_ball_point(unit_vectors(s_ra[s_rows], s_dec[s_rows]), r=chord)
        for i, c in zip(s_rows, cand):
            if not c:
                continue
            rows = l_rows[np.asarray(c)]
            d = separation_arcsec(s_ra[i], s_dec[i], l_ra[rows], l_dec[rows])
            inside = d <= radius_arcsec + EPS_ARCSEC
            if not inside.any():
                continue
            rows, d = rows[inside], d[inside]
            order = np.lexsort((rows, d))  # nearest first; equal separations: smaller list row first
            sep[i], list_row[i], n_within[i] = d[order[0]], rows[order[0]], len(rows)

    member = list_row >= 0
    status = np.where(~s_ok, "no_position", np.where(member, "member", "not_member"))
    out = pd.DataFrame({key: sample[key].to_numpy(), "status": status, "sep_arcsec": sep, "n_within": n_within, "list_row": pd.array(np.where(member, list_row, -1), dtype="Int64")})
    out.loc[~member, "list_row"] = pd.NA
    if sample_id_col is not None:
        for col, frame, what in ((sample_id_col, sample, "sample"), (list_id_col, listing, "list")):
            if col not in frame.columns:
                raise ValueError(f"{what} has no id column '{col}'")
        s_id, l_id = _ids_as_text(sample, sample_id_col, "sample"), _ids_as_text(listing, list_id_col, "list")
        in_list_ids = set(l_id.dropna())
        matched_id = pd.Series(pd.array([l_id.iat[r] if r >= 0 else pd.NA for r in list_row], dtype="string"))
        agreement = []
        for sid, mid, is_member in zip(s_id.to_numpy(), matched_id.to_numpy(), member):
            if pd.isna(sid):
                agreement.append("no_id")
            elif is_member:
                agreement.append("no_id" if pd.isna(mid) else "position_and_id" if mid == sid else "position_only_id_differs")
            else:
                agreement.append("id_only" if sid in in_list_ids else "neither")
        out["list_id"] = matched_id.to_numpy()
        out["agreement"] = agreement
    return out, info


def agreement_counts(table: pd.DataFrame) -> pd.DataFrame:
    """How many objects each reading puts where (the table the pre-registration reports): status x agreement."""
    if "agreement" not in table:
        return table.groupby("status", observed=True).size().rename("n").reset_index()
    return table.groupby(["status", "agreement"], observed=True).size().rename("n").reset_index()


def read_table(path: Path, columns: list[str], id_cols: list[str], fmt: str | None = None) -> pd.DataFrame:
    """A list file or a sample as a DataFrame with ``columns``; ``id_cols`` are read as TEXT.  CSV / CSV.GZ, or FITS (astropy, imported only then)."""
    fmt = fmt or ("fits" if ".fit" in "".join(path.suffixes).lower() else "csv")
    if fmt == "csv":
        return pd.read_csv(path, usecols=columns, dtype={c: str for c in id_cols}, low_memory=False)
    if fmt != "fits":
        raise ValueError(f"unknown format {fmt}")
    from astropy.table import Table  # noqa: PLC0415

    t = Table.read(str(path))
    missing = [c for c in columns if c not in t.colnames]
    if missing:
        raise ValueError(f"{path.name} has no column(s) {missing}; it has {t.colnames}")
    out = {}
    for c in columns:
        col = t[c]
        if c in id_cols:
            out[c] = pd.array([None if getattr(v, "mask", False) is True else str(int(v)) if np.issubdtype(np.asarray(v).dtype, np.integer) else str(v).strip() for v in col], dtype="string")
        else:
            out[c] = np.asarray(col.filled(np.nan) if hasattr(col, "filled") else col, dtype=float)
    return pd.DataFrame(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", type=Path, required=True)
    ap.add_argument("--sample-cols", nargs=2, default=["ra", "dec"])
    ap.add_argument("--sample-id-col", default=None)
    ap.add_argument("--key", default="benchmark_id")
    ap.add_argument("--manifest", type=Path, default=None, help="split table (benchmark_id, split); every sample id must belong to --allowed-splits")
    ap.add_argument("--allowed-splits", nargs="+", default=["train"])
    ap.add_argument("--sample-has-no-split", action="store_true", help="the sample has no split (a DESI list): no guard; stated, not defaulted")
    ap.add_argument("--list", type=Path, required=True, dest="listing")
    ap.add_argument("--list-format", choices=("csv", "fits"), default=None)
    ap.add_argument("--list-cols", nargs=2, required=True)
    ap.add_argument("--list-id-col", default=None)
    ap.add_argument("--list-name", required=True)
    ap.add_argument("--radius-arcsec", type=float, default=1.0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if (a.manifest is None) == (not a.sample_has_no_split):
        ap.error("give --manifest (+ --allowed-splits) or --sample-has-no-split, exactly one of them")
    t0 = RI.start()
    sample = read_table(a.sample, [a.key, *a.sample_cols] + ([a.sample_id_col] if a.sample_id_col else []), [a.key] + ([a.sample_id_col] if a.sample_id_col else []))
    if a.manifest is not None:
        cv_folds.reject_split_ids(sample[a.key].astype(str), pd.read_csv(a.manifest, dtype={"benchmark_id": str}), allowed=tuple(a.allowed_splits))
    listing = read_table(a.listing, list(a.list_cols) + ([a.list_id_col] if a.list_id_col else []), [a.list_id_col] if a.list_id_col else [], a.list_format)
    table, info = match_membership(sample, listing, key=a.key, sample_cols=tuple(a.sample_cols), list_cols=tuple(a.list_cols), radius_arcsec=a.radius_arcsec, sample_id_col=a.sample_id_col, list_id_col=a.list_id_col)
    a.out.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out / f"membership_{a.list_name}.csv.gz", index=False, float_format="%.6f")
    counts = agreement_counts(table)
    counts.insert(0, "list", a.list_name)
    counts.to_csv(a.out / f"membership_counts_{a.list_name}.csv", index=False)
    pd.DataFrame([{"list": a.list_name, **info}]).to_csv(a.out / f"membership_info_{a.list_name}.csv", index=False)
    RI.write_args(a, ("sample", "manifest", "listing"), t0=t0, note="list_membership: position (and id) membership of the sample in a published quasar list; membership = the list file has a row within the radius")
    print(counts.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

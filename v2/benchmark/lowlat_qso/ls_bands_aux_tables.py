#!/usr/bin/env python3
"""Auxiliary tables of the 2.62.22 results that ``ls_bands_variants.py tables`` does not write (task "kkeo"; recounted for the independent objects only, Codex review of 2.62.22).

    python ls_bands_aux_tables.py --hl-scratch SCR_HL --cal-scratch SCR_CAL --cal-names n1 ... --cal-regions fields.csv --truth lowlat_truth.csv.gz --out DIR

* ``by_ls_band_pattern.csv``: the 24 high-latitude cones, objects with a Legacy Surveys row by observed-band pattern (``flux_ivar > 0``): QSO labels by default and with ``prior_z`` / ``knn_optical``.
* ``class_transitions_cal14.csv``: the primary-label transitions of ``knn_optical``, ``knn_imaged``, ``prior_z``, ``zonly_independent``, ``all3`` on the calibration cones.
* ``remaining_labels_ki_pzq_s2.csv``: the QSO labels that are not on a sample quasar left by ``knn_imaged,prior_z_qso`` + ``surveys2`` on the calibration cones (observed bands, catalogues).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import dissect_ls_cones as D  # noqa: E402
import run_info as RI  # noqa: E402

LS = "DESI Legacy Surveys DR10"


def key(c: pd.DataFrame) -> pd.Series:
    return c.ra.round(6).astype(str) + "," + c.dec.round(6).astype(str)


def bands(c: pd.DataFrame) -> pd.Series:
    p = "desi_legacy_surveys_dr10__flux_ivar_"
    return pd.Series(["".join(b for b in "griz" if (v := (row.get(f"{p}{b}") if hasattr(row, "get") else None)) is not None and v > 0) for row in c.to_dict("records")], index=c.index)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hl-scratch", type=Path, required=True)
    ap.add_argument("--hl-names", nargs="+", required=True)
    ap.add_argument("--cal-scratch", type=Path, required=True)
    ap.add_argument("--cal-names", nargs="+", required=True)
    ap.add_argument("--cal-regions", type=Path, required=True)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--out-hl", type=Path, required=True)
    ap.add_argument("--out-cal", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    # high latitude: pattern table
    rows = []
    for name in a.hl_names:
        c0 = D.top_level(D.read_classified(a.hl_scratch / "none" / name))
        cols = {b: c0.get(f"desi_legacy_surveys_dr10__flux_ivar_{b}") for b in "griz"}
        has_ls = c0.get("catalogs", pd.Series("", index=c0.index)).astype(str).str.contains(LS, regex=False)
        pat = pd.Series(["".join(b for b in "griz" if cols[b] is not None and pd.notna(cols[b].iloc[i]) and cols[b].iloc[i] > 0) for i in range(len(c0))], index=c0.index)
        k0 = key(c0)
        base = pd.Series(c0.primary_class.values, index=k0.values)
        base = base[~base.index.duplicated()]
        per = {}
        for v in ("prior_z", "knn_optical"):
            c1 = D.top_level(D.read_classified(a.hl_scratch / v / name))
            s = pd.Series(c1.primary_class.values, index=key(c1).values)
            per[v] = s[~s.index.duplicated()]
        for pattern, idx in pat[has_ls].groupby(pat[has_ls]).groups.items():
            ks = k0.loc[idx]
            row = dict(pattern=pattern or "none", ls_objects=len(idx), qso_labels=int((c0.loc[idx].primary_class == "QSO").sum()))
            for v, tag in (("prior_z", "prior_z"), ("knn_optical", "knn_optical")):
                lab = per[v].reindex(ks.values)
                row[f"qso_after_{tag}"] = int((lab == "QSO").sum())
                row[f"changed_by_{tag}"] = int((lab.values != c0.loc[idx].primary_class.values).sum())
            rows.append(row)
    P = pd.DataFrame(rows).groupby("pattern", as_index=False).sum().sort_values("ls_objects", ascending=False)
    P["qso_labels_per_1000"] = (1000 * P.qso_labels / P.ls_objects).round(1)
    a.out_hl.mkdir(parents=True, exist_ok=True)
    P.to_csv(a.out_hl / "by_ls_band_pattern.csv", index=False)
    print(P.to_string(index=False))
    # calibration: class transitions and remaining labels
    fields = pd.read_csv(a.cal_regions).set_index("name")
    truth = pd.read_csv(a.truth)
    tr, rem = [], []
    for v in ("knn_optical", "knn_imaged", "prior_z", "zonly_independent", "all3"):
        tt = {}
        for name in a.cal_names:
            c0 = D.top_level(D.read_classified(a.cal_scratch / "none" / name))
            c1 = D.top_level(D.read_classified(a.cal_scratch / v / name))
            s0 = pd.Series(c0.primary_class.values, index=key(c0).values)
            s0 = s0[~s0.index.duplicated()]
            s1 = pd.Series(c1.primary_class.values, index=key(c1).values)
            s1 = s1[~s1.index.duplicated()]
            j = pd.concat([s0.rename("a"), s1.rename("b")], axis=1, join="inner")
            for (x, y), n in j[j.a != j.b].groupby(["a", "b"]).size().items():
                tt[(x, y)] = tt.get((x, y), 0) + int(n)
        for (x, y), n in tt.items():
            tr.append(dict(variant=v, base_class=x, variant_class=y, objects=n))
    T = pd.DataFrame(tr).sort_values(["variant", "objects"], ascending=[True, False])
    a.out_cal.mkdir(parents=True, exist_ok=True)
    T.to_csv(a.out_cal / "class_transitions_cal14.csv", index=False)
    for name in a.cal_names:
        c = D.top_level(D.read_classified(a.cal_scratch / "ki_pzq+s2" / name))
        ids = D.sample_ids(c, truth, float(fields.at[name, "ra"]), float(fields.at[name, "dec"]), 3.0)
        q = c[(c.primary_class == "QSO") & ~c.object_id.astype(str).isin(ids)]
        for r in q.to_dict("records"):
            b = "".join(x for x in "griz" if pd.notna(r.get(f"desi_legacy_surveys_dr10__flux_ivar_{x}")) and r.get(f"desi_legacy_surveys_dr10__flux_ivar_{x}") > 0)
            rem.append(dict(region=name, bands=b, catalogs=r.get("catalogs")))
    pd.DataFrame(rem).to_csv(a.out_cal / "remaining_labels_ki_pzq_s2.csv", index=False)
    print(len(rem), "remaining labels")
    a.out = a.out_hl  # run_info.json goes next to the high-latitude table
    RI.write_args(a, ("truth", "cal_regions"), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

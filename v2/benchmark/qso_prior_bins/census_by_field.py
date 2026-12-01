#!/usr/bin/env python3
"""Census of the deep COSMOS fields for the QSO magnitude prior (task "bo", 2026-12-01): per field and per LS r bin the number of independent detected objects and of Chandra COSMOS Legacy type-1 AGN
(Marchesi et al. 2016; the truth of ``faint_qso_candidates.truth_table``), the share, and the scatter of the share between fields.

    python census_by_field.py --deep DIR_WITH_run_base --fields-file ../deep_cosmos_confirmation/fields_all26.csv --out OUT

Independent objects = rows without ``parent_object_id`` inside the edge cut (r < 5.75'); the r of the bin is ``std_mag__ls_r`` (observed AB, any S/N, as the candidate flag and the share table of
``qso_options.faint_share_factor`` read it).  The type-1 count is the number of truth type-1 AGN matched (1'') to an object of the bin.  The calibration half is deep_cosmos_1-9, the confirmation half 10-26.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B))
import faint_qso_candidates as FQ  # noqa: E402
import measure_cosmos_xray_agn as X  # noqa: E402
import run_info as RI  # noqa: E402

BINS = [(21.0, 22.0), (22.0, 23.0), (23.0, 24.0), (24.0, 25.0), (25.0, 26.0), (26.0, 27.0)]


def half(field: str) -> str:
    return "cal" if int(field.rsplit("_", 1)[1]) <= 9 else "conf"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deep", type=Path, required=True)
    ap.add_argument("--run", default="base")
    ap.add_argument("--fields-file", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    FQ.FIELDS = FQ.load_fields(a.fields_file)
    area1 = math.pi * ((FQ.RADIUS_ARCMIN - FQ.EDGE_ARCMIN) / 60) ** 2
    rows = []
    for f, (ra0, de0) in FQ.FIELDS.items():
        o = pd.read_csv(a.deep / f"run_{a.run}" / f / "classified_objects.csv", low_memory=False, usecols=lambda c: c in FQ.COLS)
        top = o[o.parent_object_id.isna()]
        sep = X.sep_arcsec(ra0, de0, top.ra.to_numpy(float), top.dec.to_numpy(float)) / 60
        top = top[sep <= FQ.RADIUS_ARCMIN - FQ.EDGE_ARCMIN]
        m = FQ.match(o, FQ.truth_table(a.deep, f))
        t1 = m[m.truth == "TYPE1"]
        for lo, hi in BINS:
            n_all = int(((top.std_mag__ls_r >= lo) & (top.std_mag__ls_r < hi)).sum())
            n1 = int(((t1.o_std_mag__ls_r >= lo) & (t1.o_std_mag__ls_r < hi)).sum())
            rows.append(dict(field=f, half=half(f), r_lo=lo, r_hi=hi, area_deg2=round(area1, 5), n_objects=n_all, n_type1=n1))
    d = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out / "census_by_field.csv", index=False)
    rng = np.random.default_rng(20261201)
    out = []
    for (h, lo, hi), g in list(d.groupby(["half", "r_lo", "r_hi"])) + [(("all", lo, hi), x) for (lo, hi), x in d.groupby(["r_lo", "r_hi"])]:
        n_f = g.field.nunique()
        tot_all, tot_1 = int(g.n_objects.sum()), int(g.n_type1.sum())
        share = tot_1 / tot_all if tot_all else float("nan")
        # bootstrap over fields (cosmic variance + Poisson)
        idx = np.arange(len(g))
        boots = []
        for _ in range(4000):
            s = g.iloc[rng.choice(idx, len(idx), replace=True)]
            boots.append(s.n_type1.sum() / max(s.n_objects.sum(), 1))
        per = g.n_type1 / g.n_objects.replace(0, np.nan)
        pois = tot_1 / max(tot_all, 1) / math.sqrt(max(tot_1, 1))  # Poisson error of the share
        out.append(dict(half=h, r_lo=lo, r_hi=hi, fields=n_f, area_deg2=round(n_f * area1, 4), n_objects=tot_all, dens_objects_deg2=round(tot_all / (n_f * area1)), n_type1=tot_1, type1_dens_deg2=round(tot_1 / (n_f * area1), 1),
                        share=round(share, 5), share_lo16=round(float(np.quantile(boots, 0.16)), 5), share_hi84=round(float(np.quantile(boots, 0.84)), 5), share_poisson_err=round(pois, 5),
                        field_to_field_rms_of_share=round(float(np.nanstd(per)), 5), type1_per_field_mean=round(tot_1 / n_f, 2), type1_per_field_var=round(float(g.n_type1.var()), 2) if n_f > 1 else float("nan")))
    pd.DataFrame(out).sort_values(["half", "r_lo"]).to_csv(a.out / "census_pooled.csv", index=False)
    RI.write(a.out, inputs=[a.fields_file, a.deep / f"run_{a.run}"], t0=t0, note="task bo: census of the deep COSMOS fields per r bin")
    print(pd.DataFrame(out).sort_values(["half", "r_lo"]).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

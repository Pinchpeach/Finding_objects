#!/usr/bin/env python3
"""Post-hoc, descriptive: where the non-saturated Gaia colour fails (PREREG_GAIA_NONSAT_2026-12-01.md measured it; nothing here decides anything).

    python nonsat_post_hoc.py --per-star results_container/gaia_nonsat/per_star.csv --out results_container/gaia_nonsat

* ``post_hoc_bins.csv``: the measured stars by Gaia BP-RP and by G: n, median / p90 Delta E (arm A).
* ``post_hoc_reference_280.csv``: the 280 Gaia-painted objects of the 99 committed reference tables (the population the app really colours from Gaia and no measurement had covered) by the same bins: how many
  are in the BP-RP and G ranges where the measured stars were good or bad.  The reference tables carry no spectrum, so this says nothing about THEIR Delta E; it says how far the measured stars resemble them.
A rule that keeps Gaia for some BP-RP range would be a NEW rule that the measured stars suggested: it needs its own pre-registration and an independent sample before it is adopted.
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

BP_RP = [(-9, 1.0, "<1"), (1.0, 2.0, "1-2"), (2.0, 3.0, "2-3"), (3.0, 99, ">=3")]
G = [(0, 14.0, "<14"), (14.0, 17.0, "14-17"), (17.0, 19.0, "17-19"), (19.0, 99, ">=19")]


def bins(x: pd.Series, spec) -> pd.Series:
    out = pd.Series("", index=x.index, dtype=object)
    for lo, hi, lab in spec:
        out[(x >= lo) & (x < hi)] = lab
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-star", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    s = pd.read_csv(a.per_star)
    rows = []
    for name, spec, col in (("bp_rp", BP_RP, "bp_rp"), ("G", G, "phot_g_mean_mag")):
        b = bins(s[col], spec)
        for lab in [x[2] for x in spec]:
            g = s[b == lab]
            d = g.delta_e_a.dropna()
            rows.append(dict(by=name, bin=lab, stars=len(g), with_spectrum=len(d), median_dE=round(float(d.median()), 3) if len(d) else np.nan, p90_dE=round(float(np.percentile(d, 90)), 3) if len(d) else np.nan,
                             share_le_5=round(float((d <= 5).mean()), 3) if len(d) else np.nan))
    pd.DataFrame(rows).to_csv(a.out / "post_hoc_bins.csv", index=False)
    import object_colour as oc

    oc.GAIA_FALLBACK = True  # the colour code as it was before PREREG_GAIA_NONSAT decided: the 280 are the objects that it painted from Gaia
    parts = [pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(str(V2 / "reference_objects/validation/probe/*/full_classified_objects.csv.gz")))]
    d = pd.concat(parts, ignore_index=True).copy()
    res = oc.apparent_colours(d)
    gaia = (res.system == "gaia")
    bp = pd.to_numeric(d["gaia_dr3__bp_rp"], errors="coerce")[gaia]
    gm = pd.to_numeric(d["gaia_dr3__phot_g_mean_mag"], errors="coerce")[gaia]
    ref = []
    for name, spec, x in (("bp_rp", BP_RP, bp), ("G", G, gm)):
        b = bins(x, spec)
        for lab in [v[2] for v in spec]:
            ref.append(dict(by=name, bin=lab, reference_objects=int((b == lab).sum()), share_pct=round(100 * float((b == lab).mean()), 1)))
    pd.DataFrame(ref).to_csv(a.out / "post_hoc_reference_280.csv", index=False)
    print(pd.DataFrame(rows).to_string(index=False))
    print(pd.DataFrame(ref).to_string(index=False), "objects:", int(gaia.sum()))
    RI.write(a.out, t0=t0, inputs=[a.per_star], note="post hoc, descriptive: the non-saturated Gaia colour by BP-RP and G, and the 280 reference-table objects in the same bins; no verdict uses it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

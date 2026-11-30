#!/usr/bin/env python3
"""The PS1 floor and the magnitude model against COSMOS2020 on the 26 deep COSMOS fields, at the faint end the Gaia test cannot reach (task "저", 2026-11-30).

    python cosmos2020_floor_check.py --stage1 DIR --truth-flux DIR --a-mag-model A --out OUT [--floors 0 0.3 0.45 0.6 0.8]

NOT an independent check: the COSMOS2020 residual is where the 0.6'' floor was chosen (``WORK_REPORT_2026-11-28g.md``).  It is here to show what the floors that the Gaia test prefers do where the Gaia
test has no objects.  The clean objects are those of ``position_residual.py`` (their resolving rows reach exactly one COSMOS2020 source with HSC i < 25); the residual is the distance of the position
``best_positions`` chooses (the whole object, Gaia included) from that source, for the anchor position and for every floor / the magnitude model.  ``--stage1 DIR`` holds ``<field>/source_association.csv``;
the PS1 magnitudes of the model come from the PS1 rows of the Stage 1 table's own raw file only if given (``--ps1 DIR`` of ``<field>.csv.gz``); without them the model keeps the old 0.6'' bound for PS1.
Output: ``cosmos2020_by_variant.csv`` (clean objects, residual median / 90 / 99 percentile, share beyond 0.3 / 0.5 / 1.0'') for all objects and by HSC i bin, and by the catalogue of the chosen row.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
AT = V2 / "benchmark" / "association_truth"
sys.path.insert(0, str(V2))
sys.path.insert(0, str(AT))
sys.path.insert(0, str(V2 / "benchmark"))
import measure_association as MA  # noqa: E402
import object_position as OP  # noqa: E402
import position_residual as PR  # noqa: E402

sys.path.insert(0, str(HERE))
import validate_against_gaia as VG  # noqa: E402
import run_info as RI  # noqa: E402

PS1 = "Pan-STARRS1 DR2 MeanObject"
IBINS = [(-np.inf, 20.0, "i<20"), (20.0, 22.0, "20-22"), (22.0, 24.0, "22-24"), (24.0, 25.0, "24-25")]


def choose(asc: pd.DataFrame, v: "VG.Variant", mag: pd.Series | None) -> pd.DataFrame:
    if v.kind == "anchor":  # the anchor of Stage 1 (the whole object, Gaia included)
        o = asc.drop_duplicates("object_id").set_index("object_id")
        return pd.DataFrame(dict(ra=o.object_ra, dec=o.object_dec, source=o.object_anchor_catalog))
    return v.choose(asc, mag)[["ra", "dec", "source"]]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage1", type=Path, required=True)
    ap.add_argument("--truth-flux", type=Path, required=True)
    ap.add_argument("--ps1", type=Path, default=None)
    ap.add_argument("--a-mag-model", type=float, default=None)
    ap.add_argument("--floors", type=float, nargs="+", default=[0.0, 0.3, 0.45, 0.6, 0.8])
    ap.add_argument("--step-ic", type=float, nargs="*", default=[], help="post hoc step variants (see validate_against_gaia.py)")
    ap.add_argument("--ls-first", action="store_true", help="post hoc LS-first variant (see validate_against_gaia.py)")
    ap.add_argument("--ext-delta", type=float, nargs="*", default=[], help="post hoc extendedness variants (see validate_against_gaia.py)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    split = pd.read_csv(AT / "fields_split.csv").set_index("name")
    rows = []
    variants = [VG.Variant("anchor", "anchor")] + [VG.Variant(f"best_floor_{f:g}", "best", f) for f in a.floors] + ([VG.Variant("best_mag_model", "best", mag_A=a.a_mag_model)] if a.a_mag_model else [])
    variants += [VG.Variant(f"best_step_i{ic:g}", "best", step_ic=ic) for ic in a.step_ic] + [VG.Variant(f"best_ext_{e:g}", "best", ext_delta=e) for e in a.ext_delta] + ([VG.Variant("best_ls_first", "best", ls_first=True)] if a.ls_first else [])
    for d in sorted(p for p in a.stage1.iterdir() if p.is_dir() and (p / "source_association.csv").exists()):
        f = d.name
        asc = pd.read_csv(d / "source_association.csv", low_memory=False, dtype={"catalog_object_id": "string"})
        truth = MA.load_truth(a.truth_flux / f"{f}.csv.gz", (split.ra[f], split.dec[f]))
        clean = PR.clean_objects(asc, truth).drop(columns=["object_ra", "object_dec"])
        mag = VG.ps1_mags(a.ps1 / f"{f}.csv.gz") if a.ps1 is not None else None
        for v in variants:
            name = v.name
            ch = choose(asc, v, mag)
            x = clean.copy()
            x["residual"] = PR.sep_arcsec(ch.ra.reindex(x.object_id).to_numpy(), ch.dec.reindex(x.object_id).to_numpy(), x.truth_ra.to_numpy(), x.truth_dec.to_numpy())
            x["source"] = ch.source.reindex(x.object_id).to_numpy()
            x["variant"], x["field"] = name, f
            rows.append(x[["variant", "field", "object_id", "imag", "residual", "source"]])
    d = pd.concat(rows, ignore_index=True)
    d.to_csv(a.out / "cosmos2020_residuals.csv.gz", index=False, compression="gzip")

    def summ(g: pd.DataFrame) -> dict:
        r = g.residual.dropna().to_numpy()
        return dict(objects=len(r), median=round(float(np.median(r)), 4), p90=round(float(np.percentile(r, 90)), 4), p99=round(float(np.percentile(r, 99)), 4),
                    gt_0p3_pct=round(100 * float((r > 0.3).mean()), 2), gt_0p5_pct=round(100 * float((r > 0.5).mean()), 2), gt_1p0_pct=round(100 * float((r > 1.0).mean()), 2))  # fmt: skip

    out = []
    for v, g in d.groupby("variant", sort=False):
        out.append(dict(variant=v, slice="all", **summ(g)))
        for lo, hi, lab in IBINS:
            s = g[(g.imag >= lo) & (g.imag < hi)]
            if len(s):
                out.append(dict(variant=v, slice=lab, **summ(s)))
    t = pd.DataFrame(out)
    t.to_csv(a.out / "cosmos2020_by_variant.csv", index=False)
    by = d.groupby(["variant", d.source.fillna("none")]).size().rename("objects").reset_index()
    by.to_csv(a.out / "cosmos2020_chosen_catalog.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_columns", 20, "display.max_rows", 200):
        print(t.to_string(index=False))
    RI.write_args(a, ("stage1", "truth_flux", "ps1"), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

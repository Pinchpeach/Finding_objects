#!/usr/bin/env python3
"""E7b: the fixed rule that pairs every set-B field without LS r with one r-bearing control field of the same sky pool and about the same Galactic latitude.

    python e7b_select_controls.py --ls-bands e7_value_free_checks/set_b_ls_bands.csv --pools e7_value_free_checks/set_b_field_pools.csv --e5 qso_field_density/field_qso_density.csv --out DIR

Rule v1 (written before any new collection; only stored tables are read, no label of any object):
* universe: set-B fields with a 12 arcmin radius and a Galactic latitude from the E5 table (``qso_field_density/field_qso_density.csv``);
* TARGET: ``rless_frac_of_ls > 0.5`` and ``ls_frac >= 0.6`` and ``|b| >= 20 deg`` and the field belongs to a grid pool (``pool != "special"``: the 50 special fields lie around named objects, e.g. clusters);
* CANDIDATE control: ``rless_frac_of_ls <= 0.5`` (r-bearing; a field without LS rows has no ratio and is never a candidate) and ``ls_frac >= 0.6`` and ``|b| >= 20 deg`` and not a target;
* pairing: the targets in the order of their names; each takes the still unused candidate of ITS OWN pool with the smallest ``abs(|b| - |b_target|)``, ties by field name.  A target without a candidate is written with an empty control.
Why this rule: the stellar density (and with it the star-like priors) follows the Galactic latitude, and the sky pool decides the survey layout, so a control of the same pool and latitude differs from its target mainly in
the presence of r.  The pool names are those of ``select_fields_b.py``.  The rule has no random element and does not look at any label.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

RADIUS_ARCMIN = 12.0
MIN_LS_FRAC = 0.6
MIN_ABS_B = 20.0
RLESS_LIMIT = 0.5
E5_DENSITY_COLUMNS = ("n_qso", "n_qso_density", "n_top_objects", "dens_r_lt_23")


def universe(bands: pd.DataFrame, pools: pd.DataFrame, e5: pd.DataFrame) -> pd.DataFrame:
    """One row per field of the three tables (inner join): ls_frac, rless_frac_of_ls, pool, |b|, radius, and the E5 density columns that exist."""
    keep = ["field", "b_deg", "radius_arcmin"] + [c for c in E5_DENSITY_COLUMNS if c in e5.columns]
    m = bands[["field", "ls_frac", "rless_frac_of_ls"]].merge(pools[["field", "pool"]], on="field").merge(e5[keep], on="field")
    m["abs_b"] = m["b_deg"].abs()
    return m[m["radius_arcmin"] == RADIUS_ARCMIN].reset_index(drop=True)


def pair(universe_table: pd.DataFrame) -> pd.DataFrame:
    """Rule v1: one row per target with its control (empty when its pool has none left)."""
    u = universe_table
    covered = (u["ls_frac"] >= MIN_LS_FRAC) & (u["abs_b"] >= MIN_ABS_B)
    targets = u[covered & (u["rless_frac_of_ls"] > RLESS_LIMIT) & (u["pool"] != "special")].sort_values("field")
    cand = u[covered & (u["rless_frac_of_ls"] <= RLESS_LIMIT)]  # NaN compares false: a field without LS rows is no candidate
    used: set[str] = set()
    rows = []
    for t in targets.itertuples():
        c = cand[(cand["pool"] == t.pool) & ~cand["field"].isin(used)].copy()
        row = {"target": t.field, "pool": t.pool, "target_abs_b": t.abs_b, "target_ls_frac": t.ls_frac, "control": "", "control_abs_b": float("nan"), "delta_abs_b": float("nan"), "control_ls_frac": float("nan"),
               "control_rless_frac": float("nan")}
        if len(c):
            c["d"] = (c["abs_b"] - t.abs_b).abs()
            best = c.sort_values(["d", "field"]).iloc[0]
            used.add(best["field"])
            row.update({"control": best["field"], "control_abs_b": best["abs_b"], "delta_abs_b": best["d"], "control_ls_frac": best["ls_frac"], "control_rless_frac": best["rless_frac_of_ls"]})
            for col in E5_DENSITY_COLUMNS:
                if col in best.index:
                    row[f"control_{col}"] = best[col]
        for col in E5_DENSITY_COLUMNS:
            if col in u.columns:
                row[f"target_{col}"] = getattr(t, col)
        rows.append(row)
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ls-bands", type=Path, required=True)
    ap.add_argument("--pools", type=Path, required=True)
    ap.add_argument("--e5", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    table = pair(universe(pd.read_csv(a.ls_bands), pd.read_csv(a.pools), pd.read_csv(a.e5)))
    a.out.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out / "controls_v1.csv", index=False, float_format="%.6g")
    print(table[["target", "pool", "target_abs_b", "control", "control_abs_b", "delta_abs_b"]].to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    RI.write(a.out, inputs=[a.ls_bands, a.pools, a.e5], t0=t0, status="ok", note="E7b: r-less set-B fields paired with r-bearing controls of the same pool and latitude (rule v1)", extra={"n_targets": int(len(table))})
    return 0


if __name__ == "__main__":
    sys.exit(main())

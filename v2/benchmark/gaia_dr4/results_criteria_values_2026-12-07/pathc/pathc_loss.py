#!/usr/bin/env python3
"""PREREG_DR4_CRITERIA 3.2 'path c' loss count (report only): what the D1 train truth white dwarfs matched in both releases lose in DR4 while C* is off.

    python -I pathc_loss.py --d1 gaia_dr4_trd.csv.gz --d1-dr3 gaia_dr3_trd.csv.gz --truth ground_truth.csv --out DIR   (DIR gets pathc_loss.json and run_info.json)

For every WD (truth subclass /WD/, same definition as ``fix_dr4_values doorwd``) it runs the classifier's own Gaia HR-locus signal ``Classifier.branches.star._wd_hr_signal`` on the DR3 row and the
DR4 row, for the default gate and for the gates that need C*, and counts True / False / None (None = the gate abstains, i.e. no ``hr_gate`` evidence).  The DR3 row carries the excess factor
(column ``E(BP/RP)`` renamed), the DR4 row has none (no ``phot_bp_rp_excess_factor`` in any DR4 table; C* off).  Column names are the classifier's (both stored tables use them).
Nothing is fitted; the numbers are counts of the 83-ish objects, a description and not a test.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[3]
sys.path.insert(0, str(V2 / "benchmark" / "gaia_dr4"))
sys.path.insert(0, str(V2 / "benchmark" / "split_key"))
sys.path.insert(0, str(V2 / "benchmark"))
import fix_dr4_values as F  # noqa: E402
import run_info as RI  # noqa: E402


def _load_star():
    """Classifier/branches/star.py is a stand-alone file (no package import); load it by path like the tests do."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("star_branch", V2 / "Classifier" / "branches" / "star.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

GATES = ("plx4_or_pm10_p75", "plx4_or_pm10", "plx4", "plx4_cstar5", "plx4_cstar5_ruwe", "plx4_or_pm10_cstar5")


def _signals(rows: pd.DataFrame, star, gate: str) -> dict:
    out = {"True": 0, "False": 0, "None": 0}
    for row in rows.to_dict("records"):
        s = star._wd_hr_signal(row, gate)
        out[str(s)] += 1
    return out


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("--d1", required=True)
    ap.add_argument("--d1-dr3", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    star = _load_star()
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = F._d1_train(d1)
    tr = tr.drop_duplicates("benchmark_id")
    dr3 = pd.read_csv(a.d1_dr3, low_memory=False).drop_duplicates("benchmark_id").rename(columns={"E(BP/RP)": "phot_bp_rp_excess_factor"})
    truth = pd.read_csv(a.truth, low_memory=False, usecols=["benchmark_id", "truth_class", "subclass"]).drop_duplicates("benchmark_id")
    ids = tr[["benchmark_id"]].merge(dr3[["benchmark_id"]], on="benchmark_id").merge(truth, on="benchmark_id")
    ids = ids[(ids["truth_class"] == "STAR") & (F.truth_group(ids["subclass"]) == "WD")]
    r4 = tr.set_index("benchmark_id").loc[ids["benchmark_id"]].reset_index()
    r3 = dr3.set_index("benchmark_id").loc[ids["benchmark_id"]].reset_index()
    out = {"n_wd_train_matched_both": int(len(ids)), "gates": {}}
    for g in GATES:
        out["gates"][g] = {"DR3": _signals(r3, star, g), "DR4": _signals(r4, star, g)}
    text = json.dumps(out, indent=1)
    print(text)
    (a.out / "pathc_loss.json").write_text(text + "\n")
    RI.write(a.out, inputs=[a.d1, a.d1_dr3, a.truth], t0=t0, note="PREREG_DR4_CRITERIA 3.2 path c, report only: HR-gate signal of the D1 train truth WDs matched in both releases, DR3 vs DR4 (C* off)", status="ok")
    return out


if __name__ == "__main__":
    main()

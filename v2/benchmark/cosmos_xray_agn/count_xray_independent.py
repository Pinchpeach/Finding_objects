#!/usr/bin/env python3
"""How many X-ray AGN readings (agn_host.py, V2_AGN_HOST=xray) the 100 stored independent fields hold.

Exploratory count, 2026-12-25; no pass or fail follows from it.  The question is whether the products already on
the validation-data branch can test the reading outside COSMOS (WORK_REPORT_2026-12-25.md section 9).

The branch keeps the evidence of a blind run (and so the X-ray flux) only for objects within 3" of a truth
position; the other rows keep the names of their catalogues.  So the count is an interval:
* certain: a GALAXY label, LS r < 22, evidence stored, log(fX/fopt) >= -1;
* possible: the same with an X-ray catalogue but no stored flux.  For these the flux that would give the reading
  is computed from r (ratio of Maccacaro et al. 1988, as in rule XRAY-001).
Truth: score_independent_fields.truth_table (spectroscopic surveys, quality cuts of their papers), nearest within 3".

Only the 100 fields of VALIDATION_100_FIELDS_2026-10-24.md are read.  The other fields on the branch are left
unopened, so that they stay usable for a check with criteria fixed in advance.

    git archive origin/validation-data v2/benchmark/independent_fields | tar -x -C DIR
    python v2/benchmark/cosmos_xray_agn/count_xray_independent.py --root DIR/v2/benchmark/independent_fields --out OUT
"""

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(V2 / "Preprocess")]
import agn_host as AH  # noqa: E402
import run_info as RI  # noqa: E402
import score_independent_fields as F  # noqa: E402

REPORT = HERE.parent / "VALIDATION_100_FIELDS_2026-10-24.md"
XRAY = ("Chandra", "XMM", "eROSITA")
TRUTH_ARCSEC = 3.0  # the radius within which the branch kept the evidence
FLUXES = (5e-15, 1e-14, 5e-14)  # erg/s/cm2, 0.3-3.5 keV
COLUMNS = ["object_id", "ra", "dec", "catalogs", "primary_class", "parent_object_id", "subclass", AH.LS_R]


def fields(report=REPORT):
    """The fields of the report's table, in its order."""
    names = re.findall(r"^\| ([a-z0-9]+_[a-z0-9]+) \|", Path(report).read_text(encoding="utf-8"), re.M)
    assert len(names) == len(set(names)) == 100, len(names)
    return names


def flux_needed(r):
    """X-ray flux (0.3-3.5 keV) at which an object of magnitude r reaches the limit of the reading."""
    return 10 ** (AH.XRAY_MIN_RATIO - 5.37 - np.asarray(r, float) / 2.5)


def ratio(items):
    return next((e["value"] for e in items if e.get("class") == AH.XRAY_FEATURE), np.nan)


def read_field(d):
    """GALAXY labels with an X-ray counterpart: r, ratio where the evidence is stored, and the truth."""
    o = pd.read_csv(d / "objects_blind.csv.gz", usecols=COLUMNS, low_memory=False)
    o = o[
        o.primary_class.eq("GALAXY") & o.parent_object_id.isna() & o.catalogs.fillna("").str.contains("|".join(XRAY))
    ].copy()
    o["field"] = d.name
    e = d / "objects_blind_evidence.csv.gz"
    ev = (
        pd.read_csv(e, usecols=["object_id", "evidence_json"]).set_index("object_id").evidence_json
        if e.exists()
        else {}
    )
    o["evidence_stored"] = [i in ev for i in o.object_id]
    o["log_fx_fo"] = [ratio(json.loads(ev[i])) if i in ev else np.nan for i in o.object_id]
    t, _ = F.truth_table(d / "truth")
    o["truth"], o["truth_survey"] = "", ""
    if len(o) and len(t):
        i, s = F._nearest(o.ra.to_numpy(float), o.dec.to_numpy(float), t.ra.to_numpy(float), t.dec.to_numpy(float))
        for c, src in (("truth", "truth"), ("truth_survey", "survey")):
            o[c] = np.where(s <= TRUTH_ARCSEC, t[src].to_numpy()[i], "")
    o["xray"] = o.catalogs.map(lambda c: "+".join(k for k in XRAY if k in c))
    return o.drop(columns=["catalogs", "parent_object_id", "primary_class"]).rename(columns={AH.LS_R: "ls_r"})


def count(o):
    b = o[o.ls_r < AH.XRAY_MAX_R]
    known, unknown = b[b.log_fx_fo.notna()], b[b.log_fx_fo.isna()]
    mark = known[known.log_fx_fo >= AH.XRAY_MIN_RATIO]
    need = flux_needed(unknown.ls_r)
    return {
        "galaxies_with_xray": len(o),
        "of_these_r_below_22": len(b),
        "r_22_or_fainter": int((o.ls_r >= AH.XRAY_MAX_R).sum()),
        "no_ls_r": int(o.ls_r.isna().sum()),
        "fields_with_one": int(b.field.nunique()),
        "ratio_known": len(known),
        "marks_certain": len(mark),
        "ratio_unknown": len(unknown),
        "marks_at_most": len(mark) + len(unknown),
        "unknown_marked_if_flux_at_least": {f"{f:g}": int((need <= f).sum()) for f in FLUXES},
        "with_truth": int(b.truth.ne("").sum()),
        "marks_with_truth": {k: int(v) for k, v in mark.truth[mark.truth.ne("")].value_counts().items()},
        "xray": {k: int(v) for k, v in b.xray.value_counts().sort_index().items()},
        "r_below_20": int((b.ls_r < 20).sum()),
        "r_median": round(float(b.ls_r.median()), 2) if len(b) else None,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "--root", type=Path, required=True, help="independent_fields directory of the validation-data branch"
    )
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    names = fields()
    o = pd.concat([read_field(a.root / f) for f in names], ignore_index=True)
    r = {"fields": len(names), **count(o)}
    a.out.mkdir(parents=True, exist_ok=True)
    o[o.ls_r < AH.XRAY_MAX_R].round({"log_fx_fo": 4, "ls_r": 3}).to_csv(a.out / "objects.csv", index=False)
    (a.out / "counts.json").write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    RI.write(
        a.out,
        inputs=[REPORT, *(a.root / f / "objects_blind.csv.gz" for f in names)],
        t0=t0,
        note="count_xray_independent (exploratory)",
    )
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()

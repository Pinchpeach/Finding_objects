#!/usr/bin/env python3
"""One-time check of the X-ray AGN mark on GALAXY labels (PREREG_XRAY_MARK_2026-12-25.md).

    python confirm_xray_mark.py score --set dev     --runs RUNS --specz ALL.fits --surveys LIST --out OUT
    python confirm_xray_mark.py lock                --runs RUNS --specz ALL.fits --surveys LIST       # RUNS: the G1 runs of deep_cosmos_10-26
    python confirm_xray_mark.py score --set confirm --runs RUNS --specz ALL.fits --surveys LIST --approval "..."     # fixed output directory, once

Sample, X-ray luminosity and truth are those of ``agn_in_galaxy.py``; the mark is GALAXY, r < 22 and log(fX/fopt) of rule XRAY-001 >= -1.  Nothing is classified here.
The confirmation fields stay closed unless every locked file (pre-registration, tools, truth, spectroscopic list, the 17 classified tables) is unchanged and committed, and
no result exists yet.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import agn_in_galaxy as A  # noqa: E402
import run_info as RI  # noqa: E402
import score_bright_qso as B  # noqa: E402
import specz_identity as SI  # noqa: E402

PREREG = HERE / "PREREG_XRAY_MARK_2026-12-25.md"
LOCK = HERE / "XRAY_MARK_LOCK.json"
OUT = HERE / "results_2026-12-25_xray_mark"
MIN_KNOWN_SHARE, MIN_KNOWN, MIN_LOW = 0.80, 20, 0.65  # V, R
STRICT_LX = 3.32e42  # 3e42 erg/s in 0.5-8 keV (Xue et al. 2010) as a 0.5-10 keV luminosity, photon index 1.8


def mark(o: pd.DataFrame) -> pd.Series:
    return o.primary_class.eq("GALAXY") & (o.log_fx_fo >= A.AGN_FXFO)


def judge(k: int, known: int, marked: int) -> dict:
    """V and R of the pre-registration from the counts: AGN luminosities, known luminosities, marks."""
    valid = marked > 0 and known / marked >= MIN_KNOWN_SHARE and known >= MIN_KNOWN
    good = known > 0 and B.wilson_low(k, known) >= MIN_LOW
    return {"V": bool(valid), "R": bool(good), "verdict": "not judged" if not valid else "pass" if good else "fail"}


def metrics(o: pd.DataFrame) -> dict:
    m, gal, bright = mark(o), o.primary_class.eq("GALAXY"), o.lx >= A.AGN_LX
    known = m & o.lx.notna()
    weak = gal & (o.log_fx_fo < A.AGN_FXFO) & o.lx.notna()
    wise = gal & o.secondary_class.eq("QSO")
    line = o.B & ~o.A
    n = lambda x: int(x.sum())  # noqa: E731
    return {
        "objects": len(o), "galaxies": n(gal), "marked": n(m), "agn_luminosity": B.rate(n(known & bright), n(known)), "rules": judge(n(known & bright), n(known), n(m)),
        "descriptive": {
            "unknown_counted_wrong": B.rate(n(known & bright), n(m)), "agn_luminosity_0.5-8keV_limit": B.rate(n(known & (o.lx >= STRICT_LX)), n(known)),
            "ratio_below_limit": B.rate(n(weak & bright), n(weak)), "wise_mark": {"marked": n(wise), "also_xray": n(wise & m), "agn_luminosity": B.rate(n(wise & bright), n(wise & o.lx.notna()))},
            "xray_types": o.xray[m].replace("", "none").value_counts().to_dict(),
            "recovered_among_galaxy_labels": {"A": B.rate(n(m & o.A), n(gal & o.A)), "B": B.rate(n(m & o.B), n(gal & o.B)), "broad line without X-ray type 1": B.rate(n(m & line), n(gal & line))},
            "log_lx": A.quantiles(np.log10(o.lx[known])), "z": A.quantiles(o.z[known]), "r": A.quantiles(o.std_mag__ls_r[m]),
            "by_field": {f: [n(known[g.index] & bright[g.index]), n(known[g.index]), n(m[g.index])] for f, g in o.groupby("field", sort=False)},
        },
    }


# ------------------------------------------------------------------ lock
def hashes(runs: Path, specz: Path, surveys: Path) -> dict:
    files = {"prereg": PREREG, "tool": Path(__file__), "sample": Path(A.__file__), "identity": Path(SI.__file__), "loader": Path(B.__file__), "truth_types": Path(A.MX.__file__),
             "truth": A.MX.TRUTH, "fields": B.FIELDS_2, "specz": specz, "surveys": surveys}
    files |= {f"classified {f}": runs / f / "classified_objects.csv" for f in B.field_centres("confirm")}
    return {k: RI.sha256_file(p) for k, p in files.items()}


def uncommitted() -> list[str]:
    """Changed or untracked files among the locked ones of the repository."""
    own = [PREREG, LOCK, Path(__file__), *(Path(x.__file__) for x in (A, SI, B, A.MX)), A.MX.TRUTH, B.FIELDS_2]
    r = subprocess.run(["git", "status", "--porcelain", "-uall", "--", *map(str, own)], cwd=HERE, capture_output=True, text=True, check=True).stdout
    return [x[3:] for x in r.splitlines()]


def closed(lock: Path, have: dict, dirty: list[str], approval: str, out: Path) -> list[str]:
    """Why the confirmation fields may not be opened ([] = they may)."""
    if not lock.exists():
        return ["no lock file"]
    want = json.loads(lock.read_text(encoding="utf-8"))["sha256"]
    why = [f"{k} differs from the lock" for k in sorted(set(want) | set(have)) if want.get(k) != have.get(k)] + [f"{x} is not committed" for x in dirty]
    return why + ([] if approval.strip() else ["no --approval note"]) + (["already scored"] if out.exists() else [])


def write_lock(a) -> None:
    made = json.loads((a.runs / "made_with.json").read_text(encoding="utf-8"))
    g1 = json.loads(B.LOCK.read_text(encoding="utf-8"))["sha256"]["classifier_files"]
    if made["set"] != "confirm" or made["variant"] != "default" or made["classifier_files"] != g1 or not made["clean"]:
        raise SystemExit("the runs are not the default runs of the classifier locked for G1")
    LOCK.write_text(json.dumps({"made_with": made, "sha256": hashes(a.runs, a.specz, a.surveys)}, indent=1) + "\n", encoding="utf-8")


def score(a) -> None:
    t0 = RI.start()
    out = OUT if a.set == "confirm" else a.out
    if a.set == "confirm":
        why = closed(LOCK, hashes(a.runs, a.specz, a.surveys), uncommitted(), a.approval, OUT)
        if why:
            raise SystemExit("confirmation fields stay closed: " + "; ".join(why))
    o = A.sample(a.runs, a.specz, a.surveys, B.field_centres(a.set), "." if a.set == "confirm" else "w")
    res = metrics(o)
    out.mkdir(parents=True)
    (out / "metrics.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    keep = o[mark(o) | (o.primary_class.eq("GALAXY") & (o.B | o.log_fx_fo.notna() | o.secondary_class.eq("QSO")))]
    cols = ["field", "object_id", "ra", "dec", "std_mag__ls_r", "ls_type", "primary_class", "p_qso", "secondary_class", "log_fx_fo", "xray", "fx", "z", "z_specz", "z_xray", "lx", "specz_kind", "z_conflict", "A", "B"]
    keep[cols].assign(marked=mark(keep)).to_csv(out / "objects.csv", index=False)
    RI.write(out, inputs=[*([LOCK] if a.set == "confirm" else []), PREREG, A.MX.TRUTH, a.specz, a.surveys, *(a.runs / f / ("." if a.set == "confirm" else "w") / "classified_objects.csv" for f in B.field_centres(a.set))],
             t0=t0, note=f"confirm_xray_mark, set {a.set}, approval: {a.approval or '-'}")
    print(json.dumps(res, indent=1, ensure_ascii=False))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("score", "lock"))
    p.add_argument("--set", choices=("dev", "confirm"), default="dev")
    for k in ("runs", "specz", "surveys"):
        p.add_argument(f"--{k}", type=Path, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--approval", default="")
    a = p.parse_args()
    if a.command == "lock":
        write_lock(a)
    elif a.set == "dev" and a.out is None:
        p.error("--set dev needs --out")
    else:
        score(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Download and unpack one raw collection of the confirmation of the output-position study from the ``validation-data`` branch (READ ONLY: GitHub contents API; nothing is written to the branch).

    python fetch_confirmation_data.py --kind cones|gaps|deep2 --run RUN_ID --out DIR [--only a,b]

``cones``  ``raw_archive/lowlat_posconf/<run>/<name>.tar.gz``   the 130 new low-latitude cones (``v2_object_position_cones.yml``)
``gaps``   ``raw_archive/cosmos_gaps/<run>/<name>.tar.gz``       the 15 fresh COSMOS2020 discs (``v2_object_position_cosmos_gaps.yml``; raw catalogues + COSMOS2020 truth)
``deep2``  ``deep_cosmos2/<run>/deep_cosmos_<k>.tar.gz``          the 17 deep COSMOS fields of the second set (NOT fresh: they chose the old rule's floor; reported only)
``deep1``  ``deep_cosmos1/<run>/...``                              the nine calibration fields (already used in the calibration)

Every archive is checked against the ``SHA256SUMS`` of its folder (``deep2`` has ``.state.json`` next to the archives instead; no sums: the size is reported), unpacked into ``DIR/<name>/`` (the layout that
``build_member_tables.py`` and ``evaluate_position_rules.py faint`` read), and ``DIR/gaia_source_by_region.csv`` lists, per region, whether its Gaia rows are the ESA archive's (``tap``) or the VizieR copy's
(``vizier_fallback``): the review session asked for the result to be split by path if the two mix.  Requests to GitHub are one per file with a pause (the files are 0.3-3 MB).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import collect_deep_cosmos as D  # noqa: E402
import run_info as RI  # noqa: E402

REPO = "Pinchpeach/Finding_objects"
BRANCH = "validation-data"
BASE = {"cones": "raw_archive/lowlat_posconf", "gaps": "raw_archive/cosmos_gaps", "deep2": "deep_cosmos2", "deep1": "deep_cosmos1"}


def gh_json(path: str) -> list[dict]:
    r = subprocess.run(["gh", "api", f"repos/{REPO}/contents/{path}?ref={BRANCH}"], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def gh_raw(path: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as f:
        subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{path}?ref={BRANCH}"], stdout=f, check=True)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=sorted(BASE), required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--pause", type=float, default=1.0)
    a = ap.parse_args()
    t0 = RI.start()
    folder = f"{BASE[a.kind]}/{a.run}"
    listing = gh_json(folder)
    names = sorted(x["name"] for x in listing)
    dl = a.out / "_download"
    sums = {}
    if "SHA256SUMS" in names:
        gh_raw(f"{folder}/SHA256SUMS", dl / "SHA256SUMS")
        sums = {ln.split()[1]: ln.split()[0] for ln in (dl / "SHA256SUMS").read_text().splitlines() if ln.strip()}
    want = {n for n in a.only.split(",") if n}
    rows, bad = [], []
    for fn in [n for n in names if n.endswith(".tar.gz")]:
        region = fn.removesuffix(".tar.gz")
        if want and region not in want:
            continue
        gh_raw(f"{folder}/{fn}", dl / fn)
        got = sha256(dl / fn)
        if sums and sums.get(fn) != got:
            bad.append(fn)
            continue
        dest = a.out / region
        dest.mkdir(parents=True, exist_ok=True)
        with tarfile.open(dl / fn) as t:
            t.extractall(dest, filter="data")
        raws = sorted(p for p in (dest / "raw").iterdir() if p.is_dir()) if (dest / "raw").exists() else []
        src = D.gaia_source(raws[0] if raws else dest / "raw")
        rows.append((a.kind, region, src, got))
        time.sleep(a.pause)
    with open(a.out / "gaia_source_by_region.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["set", "region", "gaia_source", "archive_sha256"])
        w.writerows(rows)
    print(f"{len(rows)} archives unpacked into {a.out}; checksum mismatches: {bad}")
    RI.write(a.out, t0=t0, status="failed" if bad else "ok", note=f"READ-ONLY download of {folder} on {BRANCH} for the confirmation of the output-position study", extra={"kind": a.kind, "run": a.run, "bad": bad, "archives": len(rows)})
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""SFD E(B-V) for the calibration rows (task "처", 2026-11-30): the APOGEE rows carry no extinction column, so the colour route of the classifier ran on the observed colour.

    python add_extinction.py --cal calibration --out calibration/apogee_sfd_ebv.csv.gz

One request per position to the IRSA dust service (https://irsa.ipac.caltech.edu/applications/DUST/, ``refPixelValueSFD`` = Schlegel, Finkbeiner & Davis 1998 E(B-V) at the pixel of the
position; it is the same quantity the pipeline calls ``std_ebv`` when it comes from the Legacy Surveys ``mw_transmission_g``, ``Preprocess/units.py``).  A small thread pool and a resume file
(``--cache``) so the run can be repeated; the output is committed because the answer of a web service can change.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0]))
import run_info as RI  # noqa: E402

URL = "https://irsa.ipac.caltech.edu/cgi-bin/DUST/nph-dust?locstr={ra:.6f}+{dec:.6f}+equ+j2000"
PAT = re.compile(r"<refPixelValueSFD>\s*([-0-9.eE+]+)\s*\(mag\)")


def one(args):
    cid, ra, dec = args
    for k in range(4):
        try:
            with urllib.request.urlopen(URL.format(ra=ra, dec=dec), timeout=40) as r:
                m = PAT.search(r.read().decode("utf8", "replace"))
            if m:
                return cid, float(m.group(1))
        except Exception:
            time.sleep(1.5 * (k + 1))
    return cid, float("nan")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cal", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--set", default="apogee")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    t0 = RI.start()
    d = pd.read_csv(a.cal / f"{a.set}.csv.gz", usecols=["cal_id", "ra", "dec"])
    cache = a.cache or a.out.with_suffix(".cache.csv")
    done = pd.read_csv(cache) if cache.exists() else pd.DataFrame(columns=["cal_id", "sfd_ebv"])
    todo = d[~d.cal_id.isin(done.cal_id)]
    print(f"{len(d)} rows, {len(done)} cached, {len(todo)} to query")
    rows = []
    with ThreadPoolExecutor(a.jobs) as ex:
        for i, (cid, v) in enumerate(ex.map(one, zip(todo.cal_id, todo.ra, todo.dec)), 1):
            rows.append((cid, v))
            if i % 500 == 0:
                pd.concat([done, pd.DataFrame(rows, columns=["cal_id", "sfd_ebv"])]).to_csv(cache, index=False)
                print(i, flush=True)
    out = pd.concat([done, pd.DataFrame(rows, columns=["cal_id", "sfd_ebv"])]).drop_duplicates("cal_id")
    out.to_csv(cache, index=False)
    out = d[["cal_id"]].merge(out, on="cal_id", how="left")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out, index=False, compression="gzip")
    print("missing:", int(out.sfd_ebv.isna().sum()), "of", len(out))
    RI.write_args(a, ("cal",), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

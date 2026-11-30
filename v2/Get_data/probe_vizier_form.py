#!/usr/bin/env python3
"""Does the plain VizieR form (``V2_VIZIER_FORM=plain``, 2.62.20) give the same rows as astroquery's mini form, with fewer requests?

    python probe_vizier_form.py --field ngc4522 188.4155 9.1751 2 --field cosmos 150.1191 2.2058 2 --field plane_l30_bm2 283.3044 -3.5206 1 \\
        --out OUT [--forms mini plain] [--rounds 1]

For every field, round and form, ``Get_data/controller.py`` runs with ``V2_VIZIER_FORM=<form>``, ``V2_CACHE=0`` (no answer is taken from an earlier
run), ``V2_HTTP_LOG=1`` and the collectors that ask no VizieR mirror skipped (``NON_VIZIER``); the raw catalogues and the log go to
``OUT/<field>/r<round>_<form>/``.  A second round runs the forms in the other order (mini, plain, plain, mini), so that a mirror that changes
during the probe does not favour one form.  Then, per field, round and collector, the plain run is compared with the mini run:

* ``identical``: the same columns in the same order and the same rows as text (row order ignored); both without a file counts as identical;
* requests from the ``[http]`` lines of the collector's threads, how many of them were confirmations (``confirm``) and existence probes (``probe``);
* the collector's seconds (``elapsed_seconds`` of the controller's summary).

Written: ``compare.csv`` (one row per field, round and collector), ``summary.csv`` (per field, round and form: requests, confirmations, probes,
collector seconds, wall seconds of the controller run), ``requests.csv`` (every ``[http]`` line with its field, round, form and ``kind``, the
answer without its counts and error text) and ``run_info.json``.  The tally of ``kind`` per form and mirror is printed, so the job log shows
why a request was made (a failing mirror, a retry) without the artifact.  The raw catalogues are not meant to be committed.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

# collectors that ask no VizieR mirror (SkyServer, MAST, Data Lab, HEASARC first, SIMBAD, NED): not run by the probe
NON_VIZIER = ("sdss_dr18", "panstarrs1", "desi_legacy", "sdss_spectroscopy", "desi_fastspec", "atnf_pulsar", "simbad", "ned")
HTTP = re.compile(r"\[http\] (\S+) (\S+) (.+) ([0-9.]+)s$")


def http_lines(log: Path) -> pd.DataFrame:
    rows = []
    for line in open(log, encoding="utf-8", errors="replace"):
        m = HTTP.match(line.strip())
        if m:
            rows.append(dict(collector=m.group(1).split("/")[0], host=m.group(2), outcome=m.group(3), seconds=float(m.group(4))))
    return pd.DataFrame(rows, columns=["collector", "host", "outcome", "seconds"])


def outcome_kind(outcome: str) -> str:
    """The answer of a request without its counts and error text: ``200 plain empty 3`` -> ``200 plain empty``,
    ``200 tableless error: Table or Catalog not found`` -> ``200 tableless error``."""
    o = re.sub(r"\bempty \d+", "empty", outcome)
    o = re.sub(r"(error|again)\b.*$", r"\1", o)
    return o.split(":")[0].strip()


def read_output(run: Path, name: str, summary: pd.DataFrame) -> pd.DataFrame | None:
    row = summary[summary.collector == name]
    f = str(row.output_file.iloc[0]) if len(row) and "output_file" in row and pd.notna(row.output_file.iloc[0]) else ""
    p = Path(f) if f else None
    if p is None or not p.name:
        return None
    p = run / p.name
    return pd.read_csv(p, dtype=str, keep_default_na=False) if p.exists() else None


def same_rows(a: pd.DataFrame | None, b: pd.DataFrame | None) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return False
    cols = list(a.columns)
    return a.sort_values(cols, kind="mergesort").reset_index(drop=True).equals(b.sort_values(cols, kind="mergesort").reset_index(drop=True))


def run_controller(form: str, ra: float, dec: float, radius: float, out: Path) -> float:
    sys.path.insert(0, str(HERE))
    import controller as C

    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, V2_VIZIER_FORM=form, V2_CACHE="0", V2_HTTP_LOG="1", V2_SKIP_COLLECTORS=",".join(n for n in NON_VIZIER if n in C.COLLECTORS))
    t0 = time.monotonic()
    with open(out / "run.log", "w") as log:
        r = subprocess.run([sys.executable, "-u", str(HERE / "controller.py"), "--ra", str(ra), "--dec", str(dec), "--radius", str(radius), "--out-dir", str(out)],
                           env=env, stdout=log, stderr=subprocess.STDOUT)  # fmt: skip
    if r.returncode:
        raise SystemExit(f"controller failed ({form}, {out}); see {out / 'run.log'}")
    return round(time.monotonic() - t0, 1)


def compare_runs(mini: Path, plain: Path) -> pd.DataFrame:
    sm, sp = (pd.read_csv(sorted(d.glob("collection_summary_*.csv"))[-1]) for d in (mini, plain))
    hm, hp = http_lines(mini / "run.log"), http_lines(plain / "run.log")
    rows = []
    for name in sorted(set(sm.collector) | set(sp.collector)):
        a, b = read_output(mini, name, sm), read_output(plain, name, sp)
        r = dict(collector=name, identical=same_rows(a, b), rows_mini=None if a is None else len(a), rows_plain=None if b is None else len(b))
        for tag, s, h in (("mini", sm, hm), ("plain", sp, hp)):
            x = s[s.collector == name]
            q = h[h.collector == name]
            r[f"status_{tag}"] = x.status.iloc[0] if len(x) else None
            r[f"seconds_{tag}"] = float(x.elapsed_seconds.iloc[0]) if len(x) else None
            r[f"requests_{tag}"] = int(len(q))
            r[f"confirmations_{tag}"] = int(q.outcome.str.startswith("confirm").sum())
            r[f"probes_{tag}"] = int(q.outcome.str.startswith("probe").sum())
            r[f"hosts_{tag}"] = ",".join(sorted(set(q.host)))
        rows.append(r)
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--field", nargs=4, action="append", required=True, metavar=("NAME", "RA", "DEC", "RADIUS_ARCMIN"))
    ap.add_argument("--forms", nargs=2, default=["mini", "plain"])
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    comp, summ, reqs = [], [], []
    for name, ra, dec, radius in a.field:
        for rnd in range(1, a.rounds + 1):
            order = a.forms if rnd % 2 else list(reversed(a.forms))
            runs = {}
            for form in order:
                d = a.out / name / f"r{rnd}_{form}"
                wall = run_controller(form, float(ra), float(dec), float(radius), d)
                runs[form] = d
                h = http_lines(d / "run.log")
                reqs.append(h.assign(field=name, round=rnd, form=form, kind=h.outcome.map(outcome_kind)))
                s = pd.read_csv(sorted(d.glob("collection_summary_*.csv"))[-1])
                summ.append(dict(field=name, round=rnd, form=form, wall_s=wall, requests=len(h), confirmations=int(h.outcome.str.startswith("confirm").sum()),
                                 probes=int(h.outcome.str.startswith("probe").sum()), collector_seconds=round(float(s.elapsed_seconds.sum()), 1),
                                 errors=int(s.status.isin(["error", "timeout"]).sum())))  # fmt: skip
                print(summ[-1], flush=True)
            c = compare_runs(runs[a.forms[0]], runs[a.forms[1]])
            c.insert(0, "round", rnd)
            c.insert(0, "field", name)
            comp.append(c)
            print(c[["field", "round", "collector", "identical", "rows_mini", "rows_plain", "requests_mini", "requests_plain", "seconds_mini", "seconds_plain"]].to_string(index=False), flush=True)
    compare = pd.concat(comp, ignore_index=True)
    compare.to_csv(a.out / "compare.csv", index=False)
    summary = pd.DataFrame(summ)
    summary.to_csv(a.out / "summary.csv", index=False)
    print(summary.to_string(index=False))
    requests = pd.concat(reqs, ignore_index=True)
    requests.to_csv(a.out / "requests.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_rows", 500):
        print(requests.groupby(["host", "kind", "form"]).size().unstack("form", fill_value=0).to_string())
    print(f"identical: {int(compare.identical.sum())} of {len(compare)} (field, round, collector)")
    RI.write_args(a, (), t0=t0, note="mini vs plain VizieR form")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

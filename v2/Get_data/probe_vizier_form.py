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

Other VizieR paths (review condition 3 of the default switch, 2.62.20), each run once per form with the same environment:

* ``--real-samples``: ``Classifier/validate_real_samples.py`` (the named objects of the cross validation's aggregate job: cones through the
  collectors, as the controller); its ``real_sample_validation.csv`` is compared row by row without ``resolve_note`` (SIMBAD's error text,
  which changes from run to run whatever VizieR answers);
* ``--batch N``: the multi-target Gaia DR3 batches of ``Classifier/collect_star_gaia.py`` (the WD HR-gates recollection and the STAR truth
  builders): the first N positions of each WD HR-gates truth list and 10 of them moved 0.5 deg north (few or no rows), in blocks of 50
  (the CfA limit), by ``_vizier_blocks`` itself, so the XMatch layout the gates read is what is compared.

Written: ``compare.csv`` (one row per field, round and collector), ``summary.csv`` (per field, round and form: requests, confirmations, probes,
collector seconds, wall seconds of the controller run), ``requests.csv`` (every ``[http]`` line with its field, round, form and ``kind``, the
answer without its counts and error text) and ``run_info.json``.  The tally of ``kind`` per form and mirror is printed, so the job log shows
why a request was made (a failing mirror, a retry) without the artifact.  The other paths write ``paths.csv`` (one row per path and part:
identical, rows, requests, confirmations, seconds of each form) and their own ``requests.csv`` lines.  The raw catalogues are not meant to be committed.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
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


def _run_logged(form: str, cmd: list, out: Path, **env_extra) -> float:
    """``cmd`` with ``V2_VIZIER_FORM=form``, the cache off and every request logged into ``out/run.log``; the wall seconds."""
    out.mkdir(parents=True, exist_ok=True)
    # astroquery's own disk cache is keyed by astroquery's request (with the mini form, whatever throttle then sends): a run after another would
    # get the first form's answers without asking (collect_star_gaia asks with cache=True first; the first paths probe, 46424038098, read the
    # mini run's batches back in the plain run: 0 requests in 1.7 s).  Every run gets an empty astropy cache of its own (XDG_CACHE_HOME).
    xdg = Path(tempfile.mkdtemp(prefix=f"vf_{form}_"))
    (xdg / "astropy").mkdir()
    env = dict(os.environ, V2_VIZIER_FORM=form, V2_CACHE="0", V2_HTTP_LOG="1", XDG_CACHE_HOME=str(xdg), **env_extra)
    t0 = time.monotonic()
    with open(out / "run.log", "w") as log:
        r = subprocess.run([sys.executable, "-u", *map(str, cmd)], env=env, stdout=log, stderr=subprocess.STDOUT)
    if r.returncode:
        raise SystemExit(f"{Path(str(cmd[0])).name} failed ({form}, {out}); see {out / 'run.log'}")
    return round(time.monotonic() - t0, 1)


def run_controller(form: str, ra: float, dec: float, radius: float, out: Path) -> float:
    sys.path.insert(0, str(HERE))
    import controller as C

    skip = ",".join(n for n in NON_VIZIER if n in C.COLLECTORS)
    return _run_logged(form, [HERE / "controller.py", "--ra", ra, "--dec", dec, "--radius", radius, "--out-dir", out], out, V2_SKIP_COLLECTORS=skip)


REAL_SAMPLES = V2 / "Classifier" / "validate_real_samples.py"
REAL_IGNORE = ("resolve_note",)  # SIMBAD's error text while it is down: changes from run to run whatever VizieR answers
BATCH_BLOCK = 50  # the CfA limit of positions per request (throttle.VIZIER_MAX_TARGETS)
BATCH_SHIFTED = 10  # positions moved 0.5 deg north: few or no Gaia rows


def batch_positions(n: int, v2: Path = V2) -> pd.DataFrame:
    """The first ``n`` positions of each WD HR-gates truth list, and ``BATCH_SHIFTED`` of them moved 0.5 deg north (``part`` names which)."""
    sys.path.insert(0, str(v2 / "Classifier"))
    import wd_hr_gates_gaia as W

    C = W._collector()
    parts = []
    for name, spec in W.SETS.items():
        t = W.mixed_truth(v2 / spec["truth"]) if spec.get("mixed") else C.read_truth(v2 / spec["truth"])
        t = t[["benchmark_id", "ra", "dec"]].dropna().head(n)
        parts.append(t.assign(part=name))
        moved = t.head(BATCH_SHIFTED).assign(dec=lambda d: (d.dec.astype(float) + 0.5).clip(upper=89.9), part=f"{name}_moved")
        parts.append(moved.assign(benchmark_id=moved.benchmark_id.astype(str) + "_moved"))
    return pd.concat(parts, ignore_index=True)


def batch_worker(out: Path, n: int) -> int:
    """In the form's own process: ``_vizier_blocks`` over each part, rows in the XMatch layout to ``out``."""
    sys.path.insert(0, str(V2 / "Classifier"))
    import collect_star_gaia as G

    pos = batch_positions(n)
    rows = []
    for part, t in pos.groupby("part", sort=True):
        xm, _ = G._vizier_blocks(t.drop(columns="part"), 2.0, None, block=BATCH_BLOCK)
        rows.append(xm.assign(part=part))
        print(f"[batch] {part}: {len(t)} positions, {len(xm)} rows", flush=True)
    pd.concat(rows, ignore_index=True).to_csv(out, index=False)
    return 0


BATCH_IGNORE = ("gaia_service",)  # the mirror that answered ("VizieR I/355/gaiadr3 <host>"): may differ between runs whatever the form


def compare_paths(mini: Path, plain: Path, what: str) -> pd.DataFrame:
    """One row per part of a path (each real-sample object, each batch part): identical without the path's ignored columns (``REAL_IGNORE``,
    ``BATCH_IGNORE``), rows of each form, the columns that differ, and for the batches the services that answered and whether any row came
    from astroquery's cache (then the comparison says nothing about the form)."""
    if what == "real_samples":
        a, b = (pd.read_csv(d / "real_sample_validation.csv", dtype=str, keep_default_na=False) for d in (mini, plain))
        key, ignore = "name", REAL_IGNORE
    else:
        a, b = (pd.read_csv(d / "batch_rows.csv", dtype=str, keep_default_na=False) for d in (mini, plain))
        key, ignore = "part", BATCH_IGNORE
    out = []
    for k in sorted(set(a[key]) | set(b[key])):
        x, y = a[a[key] == k], b[b[key] == k]
        diff = [c for c in a.columns if c in b.columns and sorted(x[c]) != sorted(y[c])] if len(x) == len(y) else ["rows"]
        same = same_rows(*(f.drop(columns=list(ignore), errors="ignore").reset_index(drop=True) for f in (x, y)))
        r = dict(path=what, part=k, identical=same, rows_mini=len(x), rows_plain=len(y), differing=",".join(diff))
        if "gaia_service" in a.columns:
            r["services_mini"], r["services_plain"] = (",".join(sorted(set(f.gaia_service))) for f in (x, y))
            r["from_cache"] = bool(x.gaia_service.str.contains("astroquery cache").any() or y.gaia_service.str.contains("astroquery cache").any())
        out.append(r)
    return pd.DataFrame(out)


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


def batch_raw(n: int = 10, hosts=("vizier.idia.ac.za", "vizier.cfa.harvard.edu")) -> int:
    """The same multi-target Gaia DR3 request (the first ``n`` positions of the SDSS STAR list, then the same moved 0.5 deg north), asked
    straight of each mirror in both forms (no throttle, a 4 s pause between requests): the structure of each answer (tables, rows, streams,
    the FIELD declarations of a few columns) and what ``_drop_empty_tables`` leaves, parsed as astroquery parses it.  For a difference of the
    batch comparison that the rows alone do not explain (2.62.20, paths probe 46427442037)."""
    import io

    import requests
    from astropy.coordinates import SkyCoord
    import astropy.units as u
    from astropy.io.votable import parse
    from astroquery.vizier import Vizier

    sys.path.insert(0, str(HERE))
    import throttle

    pos = batch_positions(n)
    v = Vizier(columns=["**"], row_limit=-1)
    for part in ("sdss_star", "sdss_star_moved"):
        t = pos[pos.part == part].head(n)
        coords = SkyCoord(t.ra.to_numpy(float) * u.deg, t.dec.to_numpy(float) * u.deg)
        body = v.query_region(coords, radius=12 * u.arcsec, catalog="I/355/gaiadr3", get_query_payload=True)
        body = body if isinstance(body, str) else "\n".join(f"{k}={x}" for k, x in body.items())
        for host in hosts:
            for form, data in (("mini", body), ("plain", throttle._plain_form(body))):
                time.sleep(4)
                try:
                    r = requests.post(f"https://{host}/viz-bin/votable", data=data, timeout=120)
                except Exception as exc:  # noqa: BLE001
                    print(f"[raw] {part} {host} {form}: {type(exc).__name__}", flush=True)
                    continue
                text = r.text
                fields = re.findall(r"<FIELD [^>]*>", text)
                pick = [f for f in fields if re.search(r'name="(_q|RA_ICRS|Source|SolID|RandomI|Gmag)"', f)]
                print(f"[raw] {part} {host} {form}: HTTP {r.status_code}, {len(text)} chars, TABLE {text.count('<TABLE')}, TR {text.count('<TR')}, "
                      f"STREAM {text.count('<STREAM')}, FIELD {len(fields)}", flush=True)  # fmt: skip
                for f in pick:
                    print(f"[raw]    {f}", flush=True)
                for inf in re.findall(r"<INFO [^>]*>", text)[:6]:
                    print(f"[raw]    {inf[:200]}", flush=True)
                if form == "plain":
                    resp = requests.Response()
                    resp.status_code, resp.encoding, resp._content = r.status_code, r.encoding or "utf-8", r.content
                    cut = throttle._drop_empty_tables(resp)
                    text = resp.text
                    print(f"[raw]    after _drop_empty_tables: {cut} cut, TABLE {text.count('<TABLE')}, TR {text.count('<TR')}", flush=True)
                try:
                    vot = parse(io.BytesIO(text.encode("utf-8")))
                    for tab in vot.iter_tables():
                        a = tab.to_table()
                        cols = [c for c in ("_q", "Source", "SolID", "RA_ICRS", "Gmag") if c in a.colnames]
                        first = {c: (str(a[c].dtype), str(a[c][0]) if len(a) else "") for c in cols}
                        print(f"[raw]    table {tab.ID or tab.name}: {len(a)} rows, {len(a.colnames)} columns, {first}", flush=True)
                except Exception as exc:  # noqa: BLE001
                    print(f"[raw]    parse: {type(exc).__name__}: {str(exc)[:200]}", flush=True)
    return 0


def batch_differences(a: pd.DataFrame, b: pd.DataFrame, k: str, cols=("benchmark_id", "angDist", "RA_ICRS", "DE_ICRS", "Source", "SolID", "Gmag")) -> str:
    """A few rows of part ``k`` in both forms, side by side, for a part whose rows differ."""
    x, y = (f[f.part == k] for f in (a, b))
    c = [col for col in cols if col in x.columns]
    srt = [col for col in ("benchmark_id", "angDist") if col in x.columns]
    return (f"--- {k}: columns {'the same' if list(x.columns) == list(y.columns) else 'differ'} ({len(x.columns)} / {len(y.columns)})\n"
            f"mini:\n{x.sort_values(srt)[c].head(4).to_string(index=False)}\nplain:\n{y.sort_values(srt)[c].head(4).to_string(index=False) if len(y) else '(no rows)'}")  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--field", nargs=4, action="append", default=[], metavar=("NAME", "RA", "DEC", "RADIUS_ARCMIN"))
    ap.add_argument("--real-samples", action="store_true", help="compare validate_real_samples.py in both forms")
    ap.add_argument("--batch", type=int, default=0, metavar="N", help="compare the multi-target Gaia batches of N positions per WD truth list")
    ap.add_argument("--batch-worker", type=Path, help=argparse.SUPPRESS)  # internal: one form's batches, in its own process
    ap.add_argument("--batch-raw", action="store_true", help="print the structure of one multi-target answer per mirror and form")
    ap.add_argument("--forms", nargs=2, default=["mini", "plain"])
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.batch_worker:
        return batch_worker(a.batch_worker, a.batch)
    if a.batch_raw:
        return batch_raw()
    if not (a.field or a.real_samples or a.batch):
        ap.error("nothing to compare: give --field, --real-samples or --batch")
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
    paths = []
    for what, on in (("real_samples", a.real_samples), ("batch", a.batch > 0)):
        if not on:
            continue
        runs = {}
        for form in a.forms:
            d = a.out / what / form
            if what == "real_samples":
                wall = _run_logged(form, [REAL_SAMPLES, "--out-dir", d, "--max-workers", 4], d)
            else:
                wall = _run_logged(form, [Path(__file__).resolve(), "--batch", a.batch, "--batch-worker", d / "batch_rows.csv", "--out", d], d)
            runs[form] = d
            h = http_lines(d / "run.log")
            reqs.append(h.assign(field=what, round=1, form=form, kind=h.outcome.map(outcome_kind)))
            summ.append(dict(field=what, round=1, form=form, wall_s=wall, requests=len(h), confirmations=int(h.outcome.str.startswith("confirm").sum()),
                             probes=int(h.outcome.str.startswith("probe").sum()), collector_seconds=None, errors=None))  # fmt: skip
            print(summ[-1], flush=True)
        c = compare_paths(runs[a.forms[0]], runs[a.forms[1]], what)
        paths.append(c)
        with pd.option_context("display.width", 250, "display.max_rows", 500, "display.max_colwidth", 80):
            print(c.to_string(index=False), flush=True)
            if what == "batch" and (~c.identical).any():
                ra, rb = (pd.read_csv(runs[f] / "batch_rows.csv", dtype=str, keep_default_na=False) for f in a.forms)
                for k in c.part[~c.identical]:
                    print(batch_differences(ra, rb, k), flush=True)
    if comp:
        compare = pd.concat(comp, ignore_index=True)
        compare.to_csv(a.out / "compare.csv", index=False)
    summary = pd.DataFrame(summ)
    summary.to_csv(a.out / "summary.csv", index=False)
    print(summary.to_string(index=False))
    requests = pd.concat(reqs, ignore_index=True)
    requests.to_csv(a.out / "requests.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_rows", 500):
        print(requests.groupby(["field", "host", "kind", "form"]).size().unstack("form", fill_value=0).to_string())
    if comp:
        print(f"identical: {int(compare.identical.sum())} of {len(compare)} (field, round, collector)")
    if paths:
        p = pd.concat(paths, ignore_index=True)
        p.to_csv(a.out / "paths.csv", index=False)
        print(f"identical: {int(p.identical.sum())} of {len(p)} (path, part)")
    RI.write_args(a, (), t0=t0, note="mini vs plain VizieR form")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

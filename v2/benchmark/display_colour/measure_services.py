#!/usr/bin/env python3
"""M3 and M4 of PREREG_DISPLAY_2026-12-01.md: how the spectrum services answer, and whether the marked lines sit where the lines are (network).

    python measure_services.py services --out DIR [--per-class 20] [--cache DIR] [--dev]
    python measure_services.py line-positions --out DIR [--max-candidates 400] [--target 100] [--cache DIR] [--dev]
    python measure_services.py xp-sample --out DIR [--sample xp2/sample_xp2.csv] [--cache DIR] [--dev]       # M3b of ADDENDUM 2: Gaia XP on the new has_xp_sampled sample

``services``: per service (SDSS, DESI DR1, LAMOST, Gaia XP) and class (STAR, GALAXY, QSO) up to ``--per-class`` objects, fetched ONE AT A TIME through ``spectra.fetch`` (the app's pacing: at least 3 s between two requests
to one service): success, latency (call time minus the pacing wait), the reason of a failure; then the same objects again for the local cache time (ms).  SDSS objects come from set B, the others from the committed
``reference_objects`` results (identifiers read as text through ``Preprocess/table_io``).  Set C is not used.
``line-positions``: set B galaxies in seeded random order; the SDSS file's SPZLINE ``H_alpha`` fit S/N (LINEAREA / LINEAREA_ERR) >= 10 selects; the mark is at 6564.61 A x (1 + z) (z of that spectrum); the criterion: the
maximum-flux good pixel within +-10 A of the mark lies within 2 pixels (the local pixel width) of it.
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(V2 / "Preprocess"))
import run_info as RI  # noqa: E402
import http_log  # noqa: E402
from http_log import LoggedSession  # noqa: E402
import table_io  # noqa: E402

SEED = 20261201
HALPHA_VAC = 6564.61


def wilson(k: int, n: int, z: float = 1.0) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def _seeded_pick(df: pd.DataFrame, k: int, rng) -> pd.DataFrame:
    return df.iloc[np.sort(rng.choice(len(df), size=min(k, len(df)), replace=False))] if len(df) else df


def sdss_refs(per_class: int, spectra):
    gt = pd.read_csv(V2 / "benchmark/truth_data/ground_truth.csv").sort_values("benchmark_id")
    rng = np.random.default_rng(SEED)
    out = []
    for cls in ("STAR", "GALAXY", "QSO"):
        for _, r in _seeded_pick(gt[gt.truth_class == cls], per_class, rng).iterrows():
            ref = spectra.SpectrumRef("sdss", f"{int(r.plate)}-{int(r.mjd)}-{int(r.fiberid)}", tuple(sorted({"specobjid": int(r.specobjid), "plate": int(r.plate), "mjd": int(r.mjd), "fiberid": int(r.fiberid)}.items())), None, "", "")
            out.append((cls, ref))
    return out


def reference_refs(per_class: int, spectra):
    """DESI, LAMOST and Gaia XP refs from the committed reference_objects results: up to ``per_class`` per class and service, in file order."""
    taken: dict = {}
    out = []
    for f in sorted(glob.glob(str(V2 / "reference_objects/**/full_classified_objects.csv.gz"), recursive=True)):
        df = table_io.read_table(f)  # identifiers as text (Preprocess/table_io.py), as the app reads the results since 2.65.0
        for pos in range(len(df)):
            row = df.iloc[pos]
            cls = str(row.get("primary_class", ""))
            if cls not in ("STAR", "GALAXY", "QSO"):
                continue
            for ref in spectra.refs_for_row(row):
                if ref.service == "sdss":
                    continue
                k = (ref.service, cls)
                if taken.get(k, 0) >= per_class or any(ref.key == r.key and ref.service == r.service for _, r in out):
                    continue
                taken[k] = taken.get(k, 0) + 1
                out.append((cls, ref))
    return out


class TimedPacer:
    """``spectra.Pacer`` that adds up the time it waited, so that the latency of a request can be told from the courtesy wait."""

    def __init__(self, spectra):
        self.inner = spectra.Pacer()
        self.waited = 0.0

    def lock(self, service):
        return self.inner.lock(service)

    def wait(self, service):
        s = self.inner.wait(service)
        self.waited += s
        return s

    def done(self, service):
        self.inner.done(service)


def run_services(a, spectra) -> int:
    t0 = RI.start()
    refs = sdss_refs(a.per_class, spectra) + reference_refs(a.per_class, spectra)
    if a.dev:
        refs = [x for x in refs if True][:0] + [next(x for x in refs if x[1].service == s) for s in ("sdss", "desi", "lamost", "gaia_xp") if any(y[1].service == s for y in refs)]
    pacer = TimedPacer(spectra)
    logged = LoggedSession(spectra._session())
    rows = []
    for cls, ref in refs:  # cold pass
        w0 = pacer.waited
        t = time.perf_counter()
        try:
            spectra.fetch(ref, session=logged, pacer=pacer, use_cache=False)
            ok, err = True, ""
        except spectra.SpectrumError as exc:
            ok, err = False, str(exc)
        el = time.perf_counter() - t
        rows.append(dict(service=ref.service, cls=cls, key=ref.key, ok=ok, latency_s=round(el - (pacer.waited - w0), 3), error=err))
    t = pd.DataFrame(rows)
    # warm pass: the cache the cold pass filled (fetch(use_cache=False) still saves)
    warm = []
    for cls, ref in refs:
        t1 = time.perf_counter()
        try:
            spectra.fetch(ref, session=logged, pacer=pacer, use_cache=True)
            hit = True
        except spectra.SpectrumError:
            hit = False
        warm.append(round((time.perf_counter() - t1) * 1000.0, 2) if hit else np.nan)
    t["cache_hit_ms"] = warm
    a.out.mkdir(parents=True, exist_ok=True)
    t.to_csv(a.out / "services_fetch.csv", index=False)
    http = http_log.write([logged], a.out)
    if a.dev:
        print("dev run:", len(t), "requests; ok:", int(t.ok.sum()))
        RI.write(a.out, t0=t0, note="DEV run: counts only")
        return 0
    summ = []
    for (svc, cls), g in list(t.groupby(["service", "cls"])) + [((s, "ALL"), g) for s, g in t.groupby("service")]:
        n, k = len(g), int(g.ok.sum())
        lo, hi = wilson(k, n)
        lat = g[g.ok].latency_s
        hit = g[g.ok].cache_hit_ms.dropna()
        summ.append(dict(service=svc, cls=cls, n=n, ok=k, success=round(k / n, 3), success_lo=round(lo, 3), success_hi=round(hi, 3), latency_median_s=lat.median(), latency_p95_s=lat.quantile(0.95) if len(lat) else np.nan,
                         cache_median_ms=hit.median(), cache_p95_ms=hit.quantile(0.95) if len(hit) else np.nan))
    pd.DataFrame(summ).round(3).to_csv(a.out / "services_summary.csv", index=False)
    t[~t.ok].groupby(["service", "error"]).size().rename("n").reset_index().to_csv(a.out / "services_failures.csv", index=False)
    RI.write(a.out, t0=t0, note="PREREG_DISPLAY M3: spectrum services, one at a time through spectra.fetch", extra={"per_class": a.per_class, **http})
    print(pd.DataFrame(summ).round(2).to_string(index=False))
    return 0


def run_lines(a, spectra) -> int:
    from astropy.io import fits  # noqa: F401  (spectra.parse_sdss_fits needs it)
    import io

    t0 = RI.start()
    gt = pd.read_csv(V2 / "benchmark/truth_data/ground_truth.csv").sort_values("benchmark_id")
    gal = gt[(gt.truth_class == "GALAXY") & (gt.zwarning == 0)]
    rng = np.random.default_rng(SEED)
    order = rng.permutation(len(gal))
    pacer = spectra.Pacer()
    sess = LoggedSession(spectra._session())
    rows = []
    cand = 3 if a.dev else a.max_candidates
    for j in order[:cand]:
        r = gal.iloc[int(j)]
        plate, mjd, fiber = int(r.plate), int(r.mjd), int(r.fiberid)
        blob = None
        for run2d in spectra.sdss_run2d_candidates(int(r.specobjid), plate):
            try:
                blob = spectra._call(sess, "sdss", "GET", f"{spectra.SDSS_SAS}/{run2d}/spectra/lite/{plate:04d}/spec-{plate:04d}-{mjd}-{fiber:04d}.fits", pacer).content
                break
            except spectra.SpectrumError as exc:
                if "HTTP 404" not in str(exc):
                    break
        if blob is None:
            rows.append(dict(benchmark_id=r.benchmark_id, status="no file"))
            continue
        with fits.open(io.BytesIO(blob)) as h:
            names = [x.name for x in h]
            zl = h[names.index("SPZLINE")].data if "SPZLINE" in names else None
            ha = None
            if zl is not None:
                sel = [i for i, nm in enumerate(zl["LINENAME"]) if str(nm).strip() == "H_alpha"]
                if sel:
                    ha = (float(zl["LINEAREA"][sel[0]]), float(zl["LINEAREA_ERR"][sel[0]]))
        try:
            sp = spectra.parse_sdss_fits(blob, f"{plate}-{mjd}-{fiber}")
        except spectra.SpectrumError as exc:  # a candidate whose spectrum has no usable pixel is a row of the table, not a crash (first attempt of M4 stopped here)
            rows.append(dict(benchmark_id=r.benchmark_id, status="no usable spectrum: " + str(exc)))
            continue
        if ha is None or not ha[1] > 0 or ha[0] / ha[1] < 10 or sp.z is None:
            rows.append(dict(benchmark_id=r.benchmark_id, status="no H-alpha with S/N >= 10", snr=(ha[0] / ha[1] if ha and ha[1] > 0 else np.nan)))
        else:
            lam = HALPHA_VAC * (1.0 + sp.z)
            w, f = sp.wave, sp.flux
            near = sp.good & (np.abs(w - lam) <= 10.0)
            if near.sum() < 4:
                rows.append(dict(benchmark_id=r.benchmark_id, status="no good pixels near the mark", snr=ha[0] / ha[1]))
            else:
                k = np.flatnonzero(near)[int(np.argmax(f[near]))]
                pix = lam * np.log(10.0) * 1e-4  # SDSS: delta log10(lambda) = 1e-4
                off = abs(w[k] - lam)
                rows.append(dict(benchmark_id=r.benchmark_id, status="measured", snr=round(ha[0] / ha[1], 1), z=round(sp.z, 5), mark_A=round(lam, 2), peak_A=round(float(w[k]), 2), offset_A=round(off, 2), pixel_A=round(pix, 2), within_2_px=bool(off <= 2 * pix)))
        if not a.dev and sum(1 for x in rows if x["status"] == "measured") >= a.target:
            break
    t = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    t.to_csv(a.out / "line_positions.csv", index=False)
    http = http_log.write([sess], a.out)
    m = t[t.status == "measured"] if "status" in t else t
    if "within_2_px" not in m:  # no candidate was measured (a small --max-candidates, or every SDSS request failed): a zero-measurement result, not a crash
        m = m.assign(within_2_px=pd.Series(dtype=bool), offset_A=pd.Series(dtype=float)).iloc[0:0]
    if a.dev:
        print("dev run:", len(t), "candidates; measured:", len(m))
        RI.write(a.out, t0=t0, note="DEV run: counts only")
        return 0
    k, n = int(m.within_2_px.sum()), len(m)
    lo, hi = wilson(k, n)
    pd.DataFrame([dict(candidates=len(t), measured=n, within_2_px=k, share=round(k / n, 3) if n else np.nan, share_lo=round(lo, 3), share_hi=round(hi, 3), offset_median_A=round(float(m.offset_A.median()), 2) if n else np.nan,
                       offset_p90_A=round(float(m.offset_A.quantile(0.9)), 2) if n else np.nan)]).to_csv(a.out / "line_positions_summary.csv", index=False)
    RI.write(a.out, t0=t0, note="PREREG_DISPLAY M4: marked H-alpha position against the maximum-flux pixel, SDSS set B galaxies with SPZLINE H_alpha S/N >= 10", extra=http)
    print(f"H-alpha within 2 pixels: {k}/{n} = {k / n:.3f} (Wilson 1 sigma {lo:.3f}-{hi:.3f})" if n else f"H-alpha within 2 pixels: no candidate measured ({len(t)} candidates)")
    return 0


def run_xp_sample(a, spectra) -> int:
    """M3b of ADDENDUM 2: the click path of Gaia XP on the NEW sample (``xp2/sample_xp2.csv``, chosen by has_xp_sampled = 1).  One request per source, the pacer keeps >= 3 s, no retry.
    ``--dev`` uses the four sources that M3 diagnosed (never the sample) and prints counts only."""
    import hashlib

    t0 = RI.start()
    if a.dev:
        ids = ["74993878495208320", "4050346677743390080", "4564460241668270464", "4050346677752701696"]
        sample = a.sample
    else:
        s = pd.read_csv(a.sample, dtype={"source_id": str})
        ids, sample = list(s.source_id), a.sample
    pacer = TimedPacer(spectra)
    logged = LoggedSession(spectra._session())
    rows = []
    for sid in ids:  # cold pass: the click path, nothing from the cache
        ref = spectra.SpectrumRef("gaia_xp", sid, (("source_id", int(sid)),), None, "", f"Gaia DR3 {sid}")
        w0 = pacer.waited
        t = time.perf_counter()
        try:
            sp = spectra.fetch(ref, session=logged, pacer=pacer, use_cache=False)
            ok, err, kind, n_pts = True, "", "", len(sp.wave)
        except spectra.SpectrumError as exc:
            ok, err, n_pts = False, str(exc), 0
            kind = ("flag_false" if "did not publish" in err else "archive_mismatch" if "lists an XP spectrum" in err else "not_found" if "not found in this archive" in err
                    else "access" if any(k in err for k in ("could not be reached", "did not answer", "answered HTTP", "limiting requests")) else "parse")
        rows.append(dict(source_id=sid, ok=ok, failure_kind=kind, points=n_pts, latency_s=round(time.perf_counter() - t - (pacer.waited - w0), 3), error=err))
    t = pd.DataFrame(rows)
    warm = []
    for sid in ids:  # warm pass: what the cold pass cached
        ref = spectra.SpectrumRef("gaia_xp", sid, (("source_id", int(sid)),), None, "", f"Gaia DR3 {sid}")
        t1 = time.perf_counter()
        try:
            spectra.fetch(ref, session=logged, pacer=pacer, use_cache=True)
            warm.append(round((time.perf_counter() - t1) * 1000.0, 2))
        except spectra.SpectrumError:
            warm.append(np.nan)
    t["cache_hit_ms"] = warm
    a.out.mkdir(parents=True, exist_ok=True)
    t.to_csv(a.out / "xp_sample_fetch.csv", index=False)
    http = http_log.write([logged], a.out)
    n, k = len(t), int(t.ok.sum())
    if a.dev:
        print("dev run:", n, "requests; ok:", k)
        RI.write(a.out, t0=t0, note="DEV run: counts only (the four diagnosed sources, not the sample)")
        return 0
    lo, hi = wilson(k, n)
    lat = t[t.ok].latency_s
    hit = t[t.ok].cache_hit_ms.dropna()
    pd.DataFrame([dict(n=n, ok=k, success=round(k / n, 3), success_lo=round(lo, 3), success_hi=round(hi, 3), r4b_line=19, r4b_pass=bool(n == 20 and k >= 19),
                       latency_median_s=round(float(lat.median()), 3) if len(lat) else np.nan, latency_p95_s=round(float(lat.quantile(0.95)), 3) if len(lat) else np.nan,
                       cache_median_ms=round(float(hit.median()), 2) if len(hit) else np.nan)]).to_csv(a.out / "xp_sample_summary.csv", index=False)
    t[~t.ok].groupby("failure_kind").size().rename("n").reset_index().to_csv(a.out / "xp_sample_failures.csv", index=False)
    sha = hashlib.sha256(Path(sample).read_bytes()).hexdigest()
    RI.write(a.out, inputs=[sample], t0=t0, note="PREREG_DISPLAY ADDENDUM 2, M3b: Gaia XP click path on the new sample (has_xp_sampled = 1)", extra={"sample_sha256": sha, **http})
    print(f"Gaia XP, new sample: {k}/{n} = {k / n:.3f} (Wilson 1 sigma {lo:.3f}-{hi:.3f}); R4b line 19/20: {'PASS' if n == 20 and k >= 19 else 'MISS'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("services", "line-positions"):
        s = sub.add_parser(name)
        s.add_argument("--out", type=Path, required=True)
        s.add_argument("--cache", type=Path, default=None)
        s.add_argument("--dev", action="store_true", help="a handful of requests, prints counts only")
    s = sub.add_parser("xp-sample")  # ADDENDUM 2, M3b
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--cache", type=Path, default=None)
    s.add_argument("--sample", type=Path, default=HERE / "xp2/sample_xp2.csv")
    s.add_argument("--dev", action="store_true", help="the four sources diagnosed in M3 (not the sample), prints counts only")
    sub.choices["services"].add_argument("--per-class", type=int, default=20)
    sub.choices["line-positions"].add_argument("--max-candidates", type=int, default=400)
    sub.choices["line-positions"].add_argument("--target", type=int, default=100)
    a = ap.parse_args()
    os.environ["V2_CACHE_DIR"] = str(a.cache or (a.out / "cache"))
    os.environ.pop("V2_CACHE", None)
    import spectra

    return run_services(a, spectra) if a.cmd == "services" else run_xp_sample(a, spectra) if a.cmd == "xp-sample" else run_lines(a, spectra)


if __name__ == "__main__":
    raise SystemExit(main())

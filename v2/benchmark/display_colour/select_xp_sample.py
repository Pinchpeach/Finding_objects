#!/usr/bin/env python3
"""ADDENDUM 2 of PREREG_DISPLAY_2026-12-01.md: select the NEW Gaia XP sample (20 sources that have a published sampled XP spectrum).

    python select_xp_sample.py --out DIR

Why: the first M3 sample had 17 of 20 Gaia XP spectra (R4 not reached); two of the three failures were sources for which Gaia published no XP spectrum at all
(``has_xp_sampled = 0``) although G < 15, one was a proxy error.  The new sample is chosen BY THE ARCHIVE'S OWN FLAG, so that what the re-test measures is the click path
(request, answer, parse) and not whether Gaia has a spectrum.

Selection rule (fixed here; nothing about any spectrum of these sources was requested before this file existed):

1. one ADQL query to the ARI TAP (``QUERY`` below): the first 200 sources of ``gaiadr3.gaia_source`` with 8 <= G < 15 and ``random_index < 5000000``, in ascending
   ``random_index`` (Gaia DR3's own column for reproducible subsets).  The flag is returned as a column: the ADQL parser of the archive does not take ``has_xp_sampled = 1``
   or ``= TRUE``, so the flag is filtered here;
2. drop sources whose ``has_xp_sampled`` is not 1;
3. drop the sources of the first M3 sample (``--exclude``, default ``results_container/m3/services_fetch.csv``, the rows of the service ``gaia_xp``);
4. the first 20 that are left, in the order of step 1, are the sample.  Fewer than 20 left: the tool stops (it does not widen the rule).

Outputs: ``selection_query_result.csv`` (the 200 rows, as returned), ``sample_xp2.csv`` (rank, source_id as text, G, random_index) and ``sample_xp2.sha256``, ``run_info.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

QUERY = (
    "SELECT TOP 200 source_id, phot_g_mean_mag, has_xp_sampled, random_index FROM gaiadr3.gaia_source "
    "WHERE random_index < 5000000 AND phot_g_mean_mag >= 8 AND phot_g_mean_mag < 15 ORDER BY random_index"
)
N_SAMPLE = 20


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exclude", type=Path, default=HERE / "results_container/m3/services_fetch.csv")
    a = ap.parse_args()
    import spectra

    t0 = RI.start()
    ex = pd.read_csv(a.exclude, dtype={"key": str})
    excluded = set(ex[ex.service == "gaia_xp"].key)
    r = spectra._call(spectra._session(), "gaia_xp", "POST", spectra.GAIA_XP_TAP, spectra.Pacer(), data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": QUERY})
    d = pd.read_csv(io.StringIO(r.text), dtype={"source_id": str})
    assert d.random_index.is_monotonic_increasing, "the archive did not return the rows in ascending random_index"
    keep = d[(d.has_xp_sampled == 1) & ~d.source_id.isin(excluded)].head(N_SAMPLE)
    if len(keep) < N_SAMPLE:
        raise SystemExit(f"only {len(keep)} sources left of {len(d)}: the rule is not widened")
    a.out.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out / "selection_query_result.csv", index=False)
    s = keep.assign(rank=range(1, N_SAMPLE + 1))[["rank", "source_id", "phot_g_mean_mag", "random_index"]]
    s.to_csv(a.out / "sample_xp2.csv", index=False)
    sha = hashlib.sha256((a.out / "sample_xp2.csv").read_bytes()).hexdigest()
    (a.out / "sample_xp2.sha256").write_text(sha + "  sample_xp2.csv\n")
    print(f"query rows {len(d)}, flag = 1: {int((d.has_xp_sampled == 1).sum())}, in M3 sample: {int(d.source_id.isin(excluded).sum())}, sample {len(s)}; sha256 {sha}")
    RI.write(a.out, inputs=[a.exclude], t0=t0, note="PREREG_DISPLAY ADDENDUM 2: new Gaia XP sample chosen by has_xp_sampled = 1; query text in QUERY", extra={"query": QUERY, "sample_sha256": sha})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

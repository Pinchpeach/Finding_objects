#!/usr/bin/env python3
"""How many rows of a stage-4 table does the c1b switch (``V2_C1B``, arm K of the E7b pre-registration) reach?

    python v2/benchmark/e7b_c1b_row_counts.py --table NAME=EVIDENCE.csv[.gz] [--table ...] --out DIR

Stage 5 multiplies the GALAXY and QSO likelihoods by ``position_prior``: c1b (``min(1, rho_ref / rho)``, the local Gaia density) where it can be measured, the
latitude x Magellanic factor elsewhere.  ``V2_C1B=off`` uses the second kind everywhere.  A test that "the default output of the code before the switch and
of C* are identical" shows something only if the switch has rows to bite on, so for each table this counts

  * ``rows``;
  * ``c1b_finite``: rows where the c1b factor (``qso_options.density_prior``) is finite (the only rows the switch can change);
  * ``c1b_differs``: of those, rows where it is not exactly the latitude x Magellanic factor (the rows whose prior_position changes with the switch);
  * ``c1b_below_1``: of the finite rows, those with c1b < 1 (the dense-sky branch of ``min(1, ...)``; c1b == 1 only differs from the other factor when that
    factor is not 1).

The numbers do not depend on ``V2_C1B`` (``density_prior`` is not switched).  The tables are read by ``Preprocess/table_io`` as Stage 5 reads them.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V2 / "Preprocess"))
import run_info as RI  # noqa: E402


def counts_from_factors(c1b, other) -> dict:
    """The three counts from the two factors (arrays of the same length): ``c1b`` may be NaN (not measurable), ``other`` is the latitude x Magellanic factor."""
    c1b = np.asarray(c1b, dtype=float)
    other = np.asarray(other, dtype=float)
    finite = np.isfinite(c1b)
    return dict(
        rows=int(len(c1b)),
        c1b_finite=int(finite.sum()),
        c1b_differs=int((finite & (c1b != other)).sum()),
        c1b_below_1=int((finite & (c1b < 1.0)).sum()),
    )


def _stage5():
    spec = importlib.util.spec_from_file_location("stage5_likelihood_vectors", V2 / "Preprocess" / "05_likelihood_vectors.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def count_table(path, s5=None) -> dict:
    s5 = s5 or _stage5()
    df = s5.TABLE_IO.read_table(path)
    rho = s5.QSO_OPT.local_density(df)
    return counts_from_factors(s5.QSO_OPT.density_prior(df, rho), s5.latitude_factor(df) * s5.magellanic_factor(df))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", action="append", required=True, metavar="NAME=PATH", help="a stage-4 table with ra, dec and the Gaia columns (repeatable)")
    ap.add_argument("--out", required=True, help="output folder (c1b_row_counts.json, run_info.json)")
    a = ap.parse_args()
    t0 = RI.start()
    s5 = _stage5()
    tables = {}
    for item in a.table:
        name, _, path = item.partition("=")
        if not name or not path:
            ap.error(f"--table wants NAME=PATH, got {item!r}")
        tables[name] = count_table(path, s5)
    total = {k: sum(t[k] for t in tables.values()) for k in ("rows", "c1b_finite", "c1b_differs", "c1b_below_1")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "c1b_row_counts.json").write_text(json.dumps(dict(tables=tables, total=total), indent=1, sort_keys=True) + "\n")
    RI.write_args(a, input_names=("table",), t0=t0, note="rows the V2_C1B switch can change in the stage-4 tables of the K-switch end-to-end identity test")
    print(json.dumps(dict(tables=tables, total=total), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

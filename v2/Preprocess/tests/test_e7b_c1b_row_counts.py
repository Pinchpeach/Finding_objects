"""``benchmark/e7b_c1b_row_counts.py``: the counts that tell whether the K-switch identity test had rows to bite on (E7b lock §A2)."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_c1b_row_counts as T  # noqa: E402

LOCK = V2 / "benchmark" / "independent_fields_b_scores" / "e7b_rless_stage4"
FROZEN = V2 / "benchmark" / "giants" / "results_2026-11-30" / "inputs"


def test_the_counts_on_a_hand_made_case():
    nan = float("nan")
    c1b = [nan, 1.0, 0.5, 0.2, nan, 1.0]
    other = [1.0, 0.9, 0.5, 1.0, 0.3, 1.0]
    # finite: rows 1, 2, 3, 5.  Differing from the other factor: 1 (1.0 vs 0.9) and 3 (0.2 vs 1.0); not 2 (equal), not 5 (equal), not the NaN rows.
    assert T.counts_from_factors(c1b, other) == dict(rows=6, c1b_finite=4, c1b_differs=2, c1b_below_1=2)


def test_nothing_finite_means_nothing_differs():
    nan = float("nan")
    assert T.counts_from_factors([nan, nan], [0.5, 1.0]) == dict(rows=2, c1b_finite=0, c1b_differs=0, c1b_below_1=0)
    assert T.counts_from_factors([], []) == dict(rows=0, c1b_finite=0, c1b_differs=0, c1b_below_1=0)


def test_a_c1b_of_exactly_one_differs_only_where_the_other_factor_is_not_one():
    assert T.counts_from_factors([1.0, 1.0], [1.0, 0.8]) == dict(rows=2, c1b_finite=2, c1b_differs=1, c1b_below_1=0)


class _Stub:
    """Stage 5 with known factors: ``count_table`` must pass rho on and compare c1b with the PRODUCT of the latitude and the Magellanic factor."""

    class TABLE_IO:
        @staticmethod
        def read_table(path):
            return pd.DataFrame({"x": [0, 1, 2, 3]})

    class QSO_OPT:
        @staticmethod
        def local_density(df):
            return "rho"

        @staticmethod
        def density_prior(df, rho):
            assert rho == "rho"
            return np.array([0.25, 1.0, np.nan, 0.4])

    @staticmethod
    def latitude_factor(df):
        return np.array([0.5, 1.0, 0.5, 0.5])

    @staticmethod
    def magellanic_factor(df):
        return np.array([0.5, 0.8, 1.0, 0.8])


def test_the_other_factor_is_the_product_of_the_latitude_and_the_magellanic_factor_and_rho_is_passed_on():
    # row 0: c1b 0.25 == 0.5 * 0.5 (the same); row 1: c1b 1.0 against 1.0 * 0.8 (differs); row 2: c1b not measurable (not counted);
    # row 3: c1b 0.4 == 0.5 * 0.8 (the same).  Against the latitude factor alone rows 0 and 3 would differ and row 1 would not: two, not one.
    assert T.count_table("ignored", _Stub) == dict(rows=4, c1b_finite=3, c1b_differs=1, c1b_below_1=2)


def _crowded_frame():
    rng = np.random.default_rng(0)
    n = 400
    ra = np.r_[150 + rng.uniform(-0.05, 0.05, n), 80.9, 200.0]
    dec = np.r_[2 + rng.uniform(-0.05, 0.05, n), -69.75, 45.0]
    return pd.DataFrame({"ra": ra, "dec": dec, "gaia_dr3__phot_g_mean_mag": 19.0})


def test_a_table_is_read_the_way_stage_5_reads_it_and_a_crowded_sky_has_c1b_below_one(tmp_path):
    path = tmp_path / "crowded_evidence.csv"
    _crowded_frame().to_csv(path, index=False)
    got = T.count_table(path)
    assert got["rows"] == 402 and got["c1b_finite"] == 402  # the same frame test_c1b_switch.py uses: c1b can be measured everywhere on it
    assert got["c1b_below_1"] >= 300 and got["c1b_differs"] >= got["c1b_below_1"] - 5  # the 400 clustered sources are crowded: c1b < 1 and not the latitude factor


def test_the_committed_counts_are_what_the_two_frozen_stage_4_tables_give(tmp_path):
    out = tmp_path / "o"
    subprocess.run(
        [sys.executable, str(V2 / "benchmark" / "e7b_c1b_row_counts.py"), "--table", f"B_validation={FROZEN / 'frozen_rows_B_validation_evidence.csv.gz'}",
         "--table", f"P_production={FROZEN / 'frozen_rows_P_production_evidence.csv.gz'}", "--out", str(out)], check=True, capture_output=True, text=True, timeout=600)
    got = json.loads((out / "c1b_row_counts.json").read_text())
    committed = json.loads((LOCK / "c1b_row_counts" / "c1b_row_counts.json").read_text())
    assert got == committed
    assert (out / "run_info.json").exists()
    assert got["total"] == dict(rows=906, c1b_finite=453, c1b_differs=447, c1b_below_1=0)  # the numbers the lock states in §A2

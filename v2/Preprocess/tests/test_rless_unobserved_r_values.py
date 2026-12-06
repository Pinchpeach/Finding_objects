"""The value of every r column in an unobserved LS row (PREREG_RLESS_UNOBSERVED_VALUES_2026-12-06.md) on synthetic rows: constant / nonconstant / absent, NaN as a value,
the ``shape_r`` look-alikes, the row checks, the comparison with ``mask_ls_bands.ZERO`` and the command."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import rless_unobserved_r_values as U  # noqa: E402


def _rows(region, n_unobs, n_obs, nan_fiber=False, extra_unobs=None):
    unobs = pd.DataFrame(dict(
        nobs_r=0.0, flux_r=0.0, flux_ivar_r=0.0, fiberflux_r=np.nan if nan_fiber else 0.0, fracflux_r=0.0,
        mw_transmission_r=np.linspace(0.8, 0.9, n_unobs), shape_r=np.linspace(0.1, 2.0, n_unobs), shape_r_ivar=1.0,
    ), index=range(n_unobs))
    obs = pd.DataFrame(dict(
        nobs_r=2.0, flux_r=5.0, flux_ivar_r=1.0, fiberflux_r=1.0, fracflux_r=0.1, mw_transmission_r=0.85, shape_r=0.5, shape_r_ivar=2.0,
    ), index=range(n_obs))
    d = pd.concat([unobs, obs], ignore_index=True)
    if extra_unobs is not None:
        d = pd.concat([d, pd.DataFrame([extra_unobs])], ignore_index=True)
    d["region"] = region
    return d


def _data():
    a = _rows("tA_1", 6, 2)
    b = _rows("tB_1", 5, 3, nan_fiber=True)
    x = pd.concat([a, b], ignore_index=True)
    x["arm"] = x.region.map({"tA_1": "A_rless", "tB_1": "B_control"})
    return x


def test_constant_nonconstant_and_absent_columns():
    t = U.column_table(_data(), "ALL").set_index("column")
    assert t.at["flux_r", "status"] == "constant" and t.at["flux_r", "mode_value"] == 0
    assert t.at["nobs_r", "status"] == "constant"
    assert t.at["mw_transmission_r", "status"] == "nonconstant"  # varies with the position
    assert t.at["apflux_r", "status"] == "absent" and t.at["psfdepth_r", "status"] == "absent"
    # fiberflux_r: 0 in arm A rows, NaN in arm B rows -> two values over ALL
    assert t.at["fiberflux_r", "status"] == "nonconstant" and t.at["fiberflux_r", "n_exceptions"] == 5


def test_nan_is_a_value_and_per_arm_status_differs():
    x = _data()
    ta = U.column_table(x[x.arm == "A_rless"], "A_rless").set_index("column")
    tb = U.column_table(x[x.arm == "B_control"], "B_control").set_index("column")
    assert ta.at["fiberflux_r", "status"] == "constant" and ta.at["fiberflux_r", "mode_value"] == 0
    assert tb.at["fiberflux_r", "status"] == "constant" and np.isnan(tb.at["fiberflux_r", "mode_value"])  # NaN equals NaN


def test_shape_r_is_listed_but_flagged_as_not_a_band_column():
    t = U.column_table(_data(), "ALL").set_index("column")
    assert not t.at["shape_r", "is_band_column"] and not t.at["shape_r_ivar", "is_band_column"]
    assert t.at["shape_r_ivar", "status"] == "constant"  # a constant, yet it must stay out of the mask list
    assert "shape_r_ivar" not in U.mask_list(U.column_table(_data(), "ALL"))
    assert set(U.mask_list(U.column_table(_data(), "ALL"))) == {"flux_r", "flux_ivar_r", "nobs_r", "fracflux_r"}


def test_one_exception_makes_a_column_nonconstant_and_counts_the_observed_rows_that_differ():
    x = _data()
    x.loc[x.index[0], "flux_ivar_r"] = 1e-9  # one unobserved row with a tiny ivar
    t = U.column_table(x, "ALL").set_index("column")
    assert t.at["flux_ivar_r", "status"] == "nonconstant" and t.at["flux_ivar_r", "n_exceptions"] == 1 and t.at["flux_ivar_r", "share_mode"] > 0.9
    t2 = U.column_table(_data(), "ALL").set_index("column")
    assert t2.at["flux_r", "observed_share_equal_mode"] == 0.0  # masking changes every observed row


def test_row_checks_count_the_contradictions():
    x = _data()
    x = pd.concat([x, pd.DataFrame([dict(nobs_r=0.0, flux_ivar_r=2.0, region="tA_1", arm="A_rless"), dict(nobs_r=np.nan, flux_ivar_r=0.0, region="tA_1", arm="A_rless"), dict(nobs_r=3.0, flux_ivar_r=0.0, region="tB_1", arm="B_control")])], ignore_index=True)
    c = U.row_checks(x).set_index("arm")
    assert c.at["ALL", "n_rows"] == len(x) and c.at["ALL", "n_nobs_zero"] == 6 + 5 + 1
    assert c.at["A_rless", "n_nobs_zero_ivar_positive"] == 1 and c.at["A_rless", "n_nobs_nan"] == 1
    assert c.at["B_control", "n_nobs_positive_ivar_not_positive"] == 1


def test_comparison_with_the_existing_zero_list():
    z = U.zero_vs_constants(U.column_table(_data(), "ALL")).set_index("column")
    assert z.at["flux_r", "same_notation"] and z.at["nobs_r", "same_notation"]
    assert not z.at["fiberflux_r", "same_notation"]  # NaN in arm B rows: not one constant
    import mask_ls_bands as MK  # noqa: E402
    assert all(c in MK.ZERO for c in U.EXISTING_ZERO_R)  # the list compared against is the real ZERO of mask_ls_bands


def test_command_writes_the_tables(tmp_path, monkeypatch):
    x = _data()
    for region, g in x.groupby("region"):
        d = tmp_path / "raw_root" / region / "raw" / "cone1"
        d.mkdir(parents=True)
        g.drop(columns=["region", "arm"]).to_csv(d / "desi_legacy_cone1.csv", index=False)
    pd.DataFrame(dict(region=["tA_1", "tB_1"], arm=["A_rless", "B_control"])).to_csv(tmp_path / "arms.csv", index=False)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["rless_unobserved_r_values.py", "--raw", str(tmp_path / "raw_root"), "--arms", str(tmp_path / "arms.csv"), "--out", str(out)])
    assert U.main() == 0
    for f in ("r_columns_unobserved.csv", "row_checks.csv", "zero_vs_constants.csv", "r_only_mask.json", "run_info.json"):
        assert (out / f).exists(), f
    t = pd.read_csv(out / "r_columns_unobserved.csv")
    assert set(t.arm) == {"ALL", "A_rless", "B_control"}
    assert json.loads((out / "r_only_mask.json").read_text())["flux_r"] == 0.0


def _with_contradiction():
    """one row with nobs_r == 0 but a positive inverse variance (the 166 rows of the first run) among the unobserved rows of arm A"""
    x = _data()
    extra = dict(nobs_r=0.0, flux_r=3.0, flux_ivar_r=2.0, fiberflux_r=0.0, fracflux_r=0.0, mw_transmission_r=0.8, shape_r=1.0, shape_r_ivar=1.0, region="tA_1", arm="A_rless")
    return pd.concat([x, pd.DataFrame([extra])], ignore_index=True)


def test_addendum_1_definition_drops_the_rows_with_a_positive_ivar():
    x = _with_contradiction()
    first = U.column_table(x, "ALL").set_index("column")  # u_def = nobs0 (pre-registered first run)
    second = U.column_table(x, "ALL", "nobs0_ivar_nonpos").set_index("column")
    assert first.at["flux_r", "status"] == "nonconstant" and first.at["flux_ivar_r", "n_exceptions"] == 1
    assert second.at["flux_r", "status"] == "constant" and second.at["flux_ivar_r", "status"] == "constant"
    assert second.at["flux_r", "n_unobserved_rows"] == first.at["flux_r", "n_unobserved_rows"] - 1
    assert second.at["mw_transmission_r", "status"] == "nonconstant"  # a position-dependent column stays out of the mask
    assert U.unobserved_mask(x, "nobs0").sum() - U.unobserved_mask(x, "nobs0_ivar_nonpos").sum() == 1


def test_nan_ivar_counts_as_not_positive_and_an_unknown_definition_is_refused():
    x = _data()
    x.loc[x.index[0], "flux_ivar_r"] = np.nan
    assert U.unobserved_mask(x, "nobs0_ivar_nonpos").iloc[0]
    try:
        U.unobserved_mask(x, "anything")
    except ValueError:
        pass
    else:
        raise AssertionError("an unknown definition must raise")


def test_command_with_the_second_definition(tmp_path, monkeypatch):
    x = _with_contradiction()
    for region, g in x.groupby("region"):
        d = tmp_path / "raw_root" / region / "raw" / "cone1"
        d.mkdir(parents=True)
        g.drop(columns=["region", "arm"]).to_csv(d / "desi_legacy_cone1.csv", index=False)
    pd.DataFrame(dict(region=["tA_1", "tB_1"], arm=["A_rless", "B_control"])).to_csv(tmp_path / "arms.csv", index=False)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["rless_unobserved_r_values.py", "--raw", str(tmp_path / "raw_root"), "--arms", str(tmp_path / "arms.csv"), "--u-def", "nobs0_ivar_nonpos", "--out", str(out)])
    assert U.main() == 0
    mask = json.loads((out / "r_only_mask.json").read_text())
    assert mask["flux_ivar_r"] == 0.0 and "mw_transmission_r" not in mask and "shape_r" not in mask
    assert "nobs0_ivar_nonpos" in (out / "run_info.json").read_text()


def test_mask_columns_module_is_pinned_to_the_committed_results():
    """r_mask_columns.py records what the committed tables of the rejudgement say (second definition) under the 99.9 % rule of the research-direction session; a change of either one fails here"""
    import r_mask_columns as MC  # noqa: E402

    res = V2 / "benchmark" / "lowlat_qso" / "results_2026-12-06_rless_unobserved_r_values" / "second_nobs0_ivar_nonpos"
    t = pd.read_csv(res / "r_columns_unobserved.csv")
    a = t[t.arm == "ALL"].set_index("column")
    present = a[a.status != "absent"]
    by_rule = {c: float(present.at[c, "mode_value"]) for c in present.index if present.at[c, "is_band_column"] and present.at[c, "share_mode"] >= MC.MASK_MIN_SHARE}
    assert by_rule == MC.R_ONLY_MASK
    assert set(present.index) - set(MC.R_ONLY_MASK) == set(MC.NOT_MASKED)
    assert {c for c in a.index if a.at[c, "status"] == "absent"} == set(MC.ABSENT)
    assert a.at["flux_r", "n_unobserved_rows"] == 69247
    for c in ("fiberflux_r", "fracflux_r"):
        assert a.at[c, "n_exceptions"] == 5 and a.at[c, "share_mode"] > 0.9999 - 1e-4  # 69,242 of 69,247
    for arm, n in (("A_rless", 68465), ("B_control", 782)):
        assert t[(t.arm == arm) & (t.column == "flux_r")].n_unobserved_rows.iloc[0] == n
    # the strict rule of the pre-registration (all rows equal) gives three of the five; its json is kept in the results
    assert set(json.loads((res / "r_only_mask.json").read_text())) == {"flux_r", "flux_ivar_r", "nobs_r"}
    assert set(json.loads((res / "r_only_mask.json").read_text())) <= set(MC.R_ONLY_MASK)
    # the pre-registered first run is kept next to it: 166 rows with nobs_r == 0 and a positive ivar make the same columns nonconstant there
    rc = pd.read_csv(res.parent / "first_run_nobs0" / "row_checks.csv").set_index("arm")
    assert rc.at["ALL", "n_nobs_zero_ivar_positive"] == 166 and rc.at["ALL", "n_nobs_zero"] == 69413
    assert set(U.EXISTING_ZERO_R) == set(MC.R_ONLY_MASK)  # the r columns of mask_ls_bands.ZERO are exactly the five columns (ZERO sets g and i as well)

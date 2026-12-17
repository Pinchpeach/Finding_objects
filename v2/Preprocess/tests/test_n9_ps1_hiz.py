"""Tests of the N9 tool (``benchmark/n9_ps1_hiz/n9_lib.py``, ``n9_measure.py``): the four cuts of PS1-QSO-HIZ-001 against the rule's own code and against hand-made answers, on synthetic tables.

Nothing here reads a truth file of the benchmark, a raw cone or the network.  The identity of the tool with the checkout's pipeline on real cones is the job of ``n9_measure.py check`` (run before any value is read).
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
TOOL = V2 / "benchmark" / "n9_ps1_hiz"
sys.path.insert(0, str(TOOL))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "benchmark" / "split_key"))
sys.path.insert(0, str(V2 / "benchmark" / "n1_n3"))
import frozen_split as FS  # noqa: E402
import n9_lib as N  # noqa: E402
import n9_measure as MM  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S3 = _load("t_n9_s3", V2 / "Preprocess" / "03_extract_features.py")
S4 = _load("t_n9_s4", V2 / "Preprocess" / "04_build_evidence.py")
RULES = pd.read_csv(V2 / "Preprocess" / "classification_rules.csv", keep_default_na=False)
RULE = RULES[RULES.rule_id == "PS1-QSO-HIZ-001"].iloc[0].to_dict()
PFX = "pan_starrs1_dr2_meanobject"


def raw_rows(n, seed=1, hard=True):
    """Random raw PS1 rows around the edges of the rule (colours, errors, PSF-Kron, i limit), with sentinels, missing values and a few exact boundary values."""
    rng = np.random.default_rng(seed)
    i = rng.uniform(14.0, 21.5, n)
    gr = rng.uniform(0.6, 2.8, n)
    ri = rng.uniform(-0.3, 1.2, n)
    iz = rng.uniform(-0.3, 0.6, n)
    raw = pd.DataFrame(dict(iMeanPSFMag=i, gMeanPSFMag=i + ri + iz + gr, rMeanPSFMag=i + ri, zMeanPSFMag=i - iz, rMeanPSFMagErr=rng.uniform(0.001, 0.4, n), iMeanPSFMagErr=rng.uniform(0.001, 0.4, n),
                            iMeanKronMag=i - rng.uniform(-0.1, 0.2, n)))  # fmt: skip
    if hard:
        k = max(n // 20, 1)
        for col, bad in (("gMeanPSFMag", -999.0), ("rMeanPSFMag", -999.0), ("zMeanPSFMag", 0.0), ("iMeanPSFMag", np.nan), ("rMeanPSFMagErr", -999.0), ("iMeanPSFMagErr", 7.0), ("iMeanKronMag", -999.0)):
            raw.loc[rng.choice(n, k, replace=False), col] = bad
        edge = rng.choice(n, 3 * k, replace=False)
        raw.loc[edge[:k], "iMeanPSFMag"] = 20.2
        raw.loc[edge[k : 2 * k], "iMeanPSFMag"] = 15.0
        raw.loc[edge[2 * k :], "iMeanPSFMag"] = 20.2000001
    return raw


def stage3(raw: pd.DataFrame, tmp_path: Path) -> pd.DataFrame:
    """The checkout's own stage 3 on a table with the PS1 columns namespaced as stage 2 writes them."""
    df = raw.add_prefix(f"{PFX}__")
    df.insert(0, "object_id", [f"OBJ{i:06d}" for i in range(len(df))])
    src, out = tmp_path / "objects.csv", tmp_path / "features.csv"
    df.to_csv(src, index=False)
    S3.run(src, V2 / "Preprocess" / "classification_rules.csv", out)
    return pd.read_csv(out, low_memory=False)


def rule_hits(feat: pd.DataFrame, force_imag=None) -> np.ndarray:
    """``evaluate`` of stage 4 for every row: does PS1-QSO-HIZ-001 fire (QSO item)?  ``force_imag`` replaces the i magnitude the limit reads (None = as it is)."""
    out = []
    for _, r in feat.iterrows():
        row = r.to_dict()
        if force_imag is not None:
            row[f"{PFX}__iMeanPSFMag"] = force_imag
        ev = S4.evaluate(RULE, row, frozenset({PFX}))
        out.append(any(e["rule_id"] == "PS1-QSO-HIZ-001" and e["class"] == "QSO" for e in ev))
    return np.array(out)


# ---- identity with the rule's own code ----------------------------------------------------------------------------------------------------------------------------------------------------
def test_prepare_matches_the_stage3_columns(tmp_path):
    raw = raw_rows(300, seed=2)
    feat = stage3(raw, tmp_path)
    p = N.prepare(raw)
    for mine, theirs in MM.DERIVED.items():
        a, b = p[mine].to_numpy(), feat[theirs].to_numpy()
        assert np.array_equal(np.isnan(a), np.isnan(b)), mine
        assert np.allclose(a[~np.isnan(a)], b[~np.isnan(b)], atol=1e-9), mine
    assert np.array_equal(np.isnan(p.imag.to_numpy()), feat[f"{PFX}__iMeanPSFMag"].isna().to_numpy())


@pytest.mark.parametrize("seed", [3, 4, 5])
def test_c1_is_the_rule_c0_is_the_rule_without_the_limit(tmp_path, seed):
    raw = raw_rows(400, seed=seed)
    feat = stage3(raw, tmp_path)
    flags = N.cuts(N.prepare(raw))
    assert np.array_equal(flags.c1.to_numpy(), rule_hits(feat))
    # c0: the rule with the limit removed = the rule with the i magnitude put inside the window wherever the colours exist (a missing i has no i - z / r - i colour anyway)
    assert np.array_equal(flags.c0.to_numpy(), rule_hits(feat, force_imag=17.0) & flags.in_c0.to_numpy())
    assert flags.c1.sum() <= flags.c0.sum()  # the limit only removes objects (the non-vacuity of the grid is a test of its own)
    assert (flags.c1 & ~flags.c0).sum() == 0


def test_grid_fires_both_ways_so_the_identity_is_not_vacuous(tmp_path):
    raw = raw_rows(1500, seed=6, hard=False)
    feat = stage3(raw, tmp_path)
    got = rule_hits(feat)
    assert 20 < got.sum() < len(got) - 20


def _passing_row(i=17.5, **kw):
    """A row that passes c1: g-r 1.2, r-i 0.05, i-z 0.0, errors 0.05, PSF - Kron 0."""
    r = i + 0.05
    row = dict(gMeanPSFMag=r + 1.2, rMeanPSFMag=r, iMeanPSFMag=i, zMeanPSFMag=i, rMeanPSFMagErr=0.05, iMeanPSFMagErr=0.05, iMeanKronMag=i)
    row.update(kw)
    return pd.DataFrame([row])


def test_boundary_values_are_strict_where_the_rule_is_strict():
    assert bool(N.cuts(N.prepare(_passing_row())).c1[0])
    # i limit: 15 < i <= 20.2 (the rule's own constants)
    assert bool(N.cuts(N.prepare(_passing_row(i=20.2))).c1[0]) and not bool(N.cuts(N.prepare(_passing_row(i=20.2000001))).c1[0])
    assert not bool(N.cuts(N.prepare(_passing_row(i=15.0))).c1[0]) and bool(N.cuts(N.prepare(_passing_row(i=15.0000001))).c1[0])
    assert bool(N.cuts(N.prepare(_passing_row(i=15.0))).c0[0])  # c0 has no limit
    # PSF - Kron < 0.05 (binary-exact values so that no rounding decides)
    assert not bool(N.cuts(N.prepare(_passing_row(iMeanKronMag=17.5 - 0.0625))).c1[0])
    assert bool(N.cuts(N.prepare(_passing_row(iMeanKronMag=17.5 - 0.03125))).c1[0])
    # errors < 0.2 and a missing / invalid error is "no input", not "small"
    assert not bool(N.cuts(N.prepare(_passing_row(rMeanPSFMagErr=0.25))).c1[0]) and not bool(N.cuts(N.prepare(_passing_row(rMeanPSFMagErr=-999.0))).c1[0])
    assert not bool(N.cuts(N.prepare(_passing_row(iMeanPSFMagErr=5.0))).in_c1[0])  # an error of 5 or more is invalid (stage 3: 0 < err < 5)
    # g - r > 1.0 strict, i - z < 0.25 strict
    assert not bool(N.cuts(N.prepare(_passing_row(gMeanPSFMag=17.55 + 1.0))).c1[0])
    assert not bool(N.cuts(N.prepare(_passing_row(zMeanPSFMag=17.5 - 0.25))).c1[0]) and bool(N.cuts(N.prepare(_passing_row(zMeanPSFMag=17.5 - 0.24))).c1[0])
    # r - i against the line 0.08 + 0.42 (g - r - 0.96): g - r 1.2 -> 0.1808; and the g - r > 2.26 branch passes any r - i
    assert not bool(N.cuts(N.prepare(_passing_row(rMeanPSFMag=17.5 + 0.2, gMeanPSFMag=17.5 + 0.2 + 1.2))).c1[0])
    assert bool(N.cuts(N.prepare(_passing_row(rMeanPSFMag=17.5 + 0.9, gMeanPSFMag=17.5 + 0.9 + 2.3, zMeanPSFMag=17.5))).c1[0])


# ---- the transformation and the extinction ---------------------------------------------------------------------------------------------------------------------------------------------
def test_tonry_transform_matches_the_definitions_hand_values():
    gr, ri, iz = N.transform_colours(pd.Series([1.0, 2.26]), pd.Series([0.0, 0.0]), pd.Series([0.0, 0.0]))
    assert gr.tolist() == pytest.approx([1.166, 2.62626 - 0.01 + 0.0], abs=0.02)  # 0.015 + 1.151 x
    assert gr[0] == pytest.approx(0.015 + 1.151 * 1.0, abs=1e-12) and gr[1] == pytest.approx(0.015 + 1.151 * 2.26, abs=1e-12)
    assert ri.tolist() == pytest.approx([0.003 - 0.009 * 1.0, 0.003 - 0.009 * 2.26], abs=1e-12)
    assert iz.tolist() == pytest.approx([-0.017 + 0.070 * 1.0, -0.017 + 0.070 * 2.26], abs=1e-12)
    assert iz[0] == pytest.approx(0.053, abs=1e-9) and iz[1] == pytest.approx(0.14120, abs=1e-9)  # the definition's "+0.053" and "+0.141"


def test_tonry_quadratic_g_changes_only_the_g_r_colour():
    x = pd.Series([1.0, 2.0])
    lin = N.transform_colours(x, x * 0, x * 0)
    quad = N.transform_colours(x, x * 0, x * 0, g_model="quadratic")
    dg_lin = 0.014 + 0.162 * x
    dg_quad = 0.013 + 0.145 * x + 0.019 * x * x
    assert (quad[0] - lin[0]).tolist() == pytest.approx((dg_quad - dg_lin).tolist(), abs=1e-12)
    assert np.allclose(quad[1], lin[1]) and np.allclose(quad[2], lin[2])
    with pytest.raises(ValueError):
        N.transform_colours(x, x, x, g_model="cubic")


def test_ebv_inversion_and_validity():
    r = N.R_G_DECAM
    t = pd.Series([10 ** (-0.4 * r * 0.1), 1.0, 1.5, 0.0, -0.2, np.nan, 10 ** (-0.4 * r * 0.3)])
    e = N.ebv_from_transmission(t)
    assert e[0] == pytest.approx(0.1, abs=1e-12) and e[1] == pytest.approx(0.0, abs=1e-12) and e[6] == pytest.approx(0.3, abs=1e-12)
    assert e[2:6].isna().all()  # T > 1, T <= 0 and missing give no E(B-V)
    assert N.ebv_from_transmission(pd.Series([10 ** (-0.4 * 3.237 * 0.1)]), r_g=3.237)[0] == pytest.approx(0.1, abs=1e-12)


def test_deredden_subtracts_r_times_ebv_per_band():
    raw = pd.DataFrame([dict(gMeanPSFMag=20.0, rMeanPSFMag=19.0, iMeanPSFMag=18.5, zMeanPSFMag=18.4, rMeanPSFMagErr=0.05, iMeanPSFMagErr=0.05, iMeanKronMag=18.5)])
    d = N.deredden(N.prepare(raw), pd.Series([0.2]))
    assert d.g[0] == pytest.approx(20.0 - 3.172 * 0.2) and d.r[0] == pytest.approx(19.0 - 2.271 * 0.2) and d.i[0] == pytest.approx(18.5 - 1.682 * 0.2) and d.z[0] == pytest.approx(18.4 - 1.322 * 0.2)
    assert d.gr[0] == pytest.approx(1.0 - (3.172 - 2.271) * 0.2) and d.iz[0] == pytest.approx(0.1 - (1.682 - 1.322) * 0.2)
    assert N.deredden(N.prepare(raw), pd.Series([np.nan])).gr.isna().all()


def _marginal_row(**kw):
    # PS1 colours g-r 0.9 (fails g-r > 1.0 as it is), r-i 0.05, i-z 0.05: the correction (reddening removes colour) makes it BLUER, the transform redder
    base = dict(gMeanPSFMag=19.0 + 0.05 + 0.9, rMeanPSFMag=19.0 + 0.05, iMeanPSFMag=19.0, zMeanPSFMag=18.95, rMeanPSFMagErr=0.05, iMeanPSFMagErr=0.05, iMeanKronMag=19.0)
    base.update(kw)
    return pd.DataFrame([base])


def test_c2_can_pass_what_c1_fails_and_c3_needs_an_ebv():
    p = N.prepare(_marginal_row())
    f = N.all_flags(p, pd.Series([np.nan]))
    assert not bool(f.c1[0]) and bool(f.c2[0])  # PS1 g - r 0.9 fails g - r > 1.0; transformed 0.015 + 1.151 * 0.9 = 1.0509 passes it, and r - i, i - z stay inside the line
    assert not bool(f.in_c3[0]) and not bool(f.c3[0]) and np.isnan(f.ebv[0])
    # with extinction: dereddened PS1 g - r = 0.9 - 0.901 E(B-V); at T_g from E = 0.05 the colour 0.855 transforms to 0.999 -> fails again
    t = 10 ** (-0.4 * N.R_G_DECAM * 0.05)
    f2 = N.all_flags(p, pd.Series([t]))
    assert bool(f2.in_c3[0]) and not bool(f2.c3[0])
    assert f2.ebv[0] == pytest.approx(0.05, abs=1e-9)


def test_c3_excluded_rows_stay_out_of_the_denominator_of_c3_only():
    raw = pd.concat([_marginal_row(), _marginal_row()], ignore_index=True)
    f = N.all_flags(N.prepare(raw), pd.Series([np.nan, 0.9]))
    assert f.in_c1.tolist() == [True, True] and f.in_c3.tolist() == [False, True]


def test_sensitivities_change_only_what_they_name():
    raw = raw_rows(600, seed=8, hard=False)
    tg = pd.Series(np.random.default_rng(9).uniform(0.6, 1.0, len(raw)))
    f = N.all_flags(N.prepare(raw), tg)
    assert {"c2_quad", "c3_quad", "c3_rg3237", "c3_idered"} <= set(f.columns)
    # R_g = 3.237 changes E(B-V) by 0.7 %: the passes of c3 move by far fewer objects than the sample
    assert (f.c3 != f.c3_rg3237).sum() < 0.02 * len(f)
    # the limit on the dereddened i is a different rule: it can only change objects through the window
    assert (f.c3 != f.c3_idered).sum() >= 0
    p = N.prepare(raw)
    assert (N.cuts(p, N.ebv_from_transmission(tg), i_limit="observed").c3 == f.c3).all()
    with pytest.raises(ValueError):
        N.cuts(p, None, i_limit="somewhere")


# ---- reporting helpers -------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_wilson_interval_known_values():
    lo, hi = N.wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=5e-4)
    lo, hi = N.wilson(5, 10)
    assert (lo, hi) == pytest.approx((0.2366, 0.7634), abs=5e-4)
    lo, hi = N.wilson(10, 10)
    assert hi == pytest.approx(1.0, abs=1e-12) and lo == pytest.approx(0.7225, abs=5e-4)
    assert all(math.isnan(x) for x in N.wilson(0, 0))


def test_class_group_splits_qso_at_z_3p5_strictly():
    g = N.class_group
    assert g("QSO", 3.5) == "QSO z<=3.5" and g("QSO", 3.5000001) == "QSO z>3.5" and g("QSO", 1.0) == "QSO z<=3.5"
    assert g("QSO", None) == "QSO z missing" and g("QSO", float("nan")) == "QSO z missing" and g("QSO", "x") == "QSO z missing"
    assert g("star ", 0.0) == "STAR" and g("GALAXY", 0.3) == "GALAXY" and g("WD", 0) == "other:WD" and g(None, 0) == "other:none" and g(float("nan"), 0) == "other:none"
    assert N.order_groups(["GALAXY", "other:WD", "STAR", "QSO z>3.5"]) == ["QSO z>3.5", "STAR", "GALAXY", "other:WD"]


def _flags(in_c1, c1, c2, in_c3=None, c3=None):
    n = len(c1)
    in_c3 = in_c3 if in_c3 is not None else [False] * n
    c3 = c3 if c3 is not None else [False] * n
    return pd.DataFrame(dict(in_c0=in_c1, in_c1=in_c1, in_c2=in_c1, in_c3=in_c3, c0=c1, c1=c1, c2=c2, c3=c3))


def test_pass_table_counts_inputs_passes_and_wilson_per_group():
    fl = _flags([True, True, True, False, True], [True, False, True, False, False], [True, True, True, False, False])
    grp = pd.Series(["QSO z>3.5", "QSO z>3.5", "STAR", "STAR", "STAR"])
    t = N.pass_table(pd.DataFrame(index=range(5)), fl, grp)
    q = t[(t.group == "QSO z>3.5") & (t.cut == "ka")].iloc[0]
    assert (q.n, q.n_inputs, q.n_pass) == (2, 2, 1) and q.share == 0.5
    s = t[(t.group == "STAR") & (t.cut == "na")].iloc[0]
    assert (s.n, s.n_inputs, s.n_pass) == (3, 2, 1)  # one STAR row has no inputs
    assert s.wilson_lo == pytest.approx(N.wilson(1, 2)[0]) and s.wilson_hi == pytest.approx(N.wilson(1, 2)[1])
    assert s.share == 0.5  # 1 pass of the 2 STAR objects that have the inputs, not 1 of 3


def test_switch_table_gain_loss_net_and_indistinct_flag():
    # 6 objects: c1 -> c2: gains 4, loss 1  (net +3 -> indistinct), one without inputs is left out
    in_c1 = [True] * 6 + [False]
    c1 = [False, False, False, False, True, False, False]
    c2 = [True, True, True, True, False, False, True]
    fl = _flags(in_c1, c1, c2)
    grp = pd.Series(["QSO z>3.5"] * 7)
    t = N.switch_table(fl, grp, pairs=(("c1", "c2"),))
    r = t.iloc[0]
    assert (r.n_both_inputs, r.gain, r.loss, r.net, r.n_pass_from, r.n_pass_to) == (6, 4, 1, 3, 1, 4) and bool(r.indistinct)
    c2b = [True, True, True, True, True, True, True]
    t2 = N.switch_table(_flags(in_c1, c1, c2b), grp, pairs=(("c1", "c2"),))
    assert int(t2.iloc[0].net) == 5 and not bool(t2.iloc[0].indistinct)


# ---- the data guards ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("part", ["desi_external", "confirmation", "pn_truth", "deep_cosmos"])
def test_forbidden_paths_are_refused(part):
    with pytest.raises(MM.Forbidden):
        MM.refuse_forbidden(Path("/x") / part / "truth.csv")
    with pytest.raises(MM.Forbidden):
        MM.refuse_forbidden(f"/x/{part.upper()}_set/a.csv")
    MM.refuse_forbidden(Path("/x/truth_data/ground_truth.csv"))  # the allowed truth table passes


SDSS_OBJID0 = 100000000000000001


def _make_bench(tmp_path, n=400, seed=11):
    """A synthetic ground truth + feature files for ``n`` objects with keys chosen so that all three splits occur."""
    rng = np.random.default_rng(seed)
    ids = [100000 + 7 * i for i in range(n)]
    split_of = [FS.hash_split(str(k)) for k in ids]  # not in the frozen file: the hash rule of the stable key decides
    cls = rng.choice(["QSO", "STAR", "GALAXY"], n, p=[0.3, 0.4, 0.3])
    z = np.where(cls == "QSO", rng.uniform(0.2, 4.5, n), 0.0)
    gt = pd.DataFrame(dict(specobjid=ids, benchmark_id=[f"TRD{i:06d}" for i in range(n)], z=z, truth_class=cls))
    raw = raw_rows(n, seed=seed + 1, hard=False)
    raw.insert(0, "objID", [SDSS_OBJID0 + i for i in range(n)])  # 18-digit ids that differ by 1: a float cannot tell them apart (2**53 is 9.0e15)
    ps1 = pd.concat([gt[["benchmark_id", "truth_class"]], raw], axis=1)
    ls = pd.concat([gt[["benchmark_id", "truth_class"]], pd.DataFrame(dict(mw_transmission_g=rng.uniform(0.6, 1.0, n)))], axis=1)
    feats = tmp_path / "catalog_features"
    feats.mkdir()
    ps1.to_csv(feats / "panstarrs1_trd.csv.gz", index=False)
    ls.to_csv(feats / "desi_legacy_trd.csv.gz", index=False)
    (tmp_path / "ground_truth.csv").write_text(gt.to_csv(index=False))
    return gt, ps1, ls, split_of, feats


def test_bench_keeps_only_train_rows_and_never_reads_the_others_into_the_frame(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    frame, meta = MM.load_bench(tmp_path / "ground_truth.csv", feats)
    train_ids = {f"TRD{i:06d}" for i, s in enumerate(split_of) if s == "train"}
    assert set(frame.benchmark_id) == train_ids
    assert meta["split_counts"] == {k: split_of.count(k) for k in ("train", "calibration", "test")} and meta["n_train"] == len(train_ids)
    assert 0 < len(train_ids) < len(gt) and set(split_of) == {"train", "calibration", "test"}
    # the PS1 and LS columns of a kept row are that row's own
    row = frame.iloc[3]
    src = ps1[ps1.benchmark_id == row.benchmark_id].iloc[0]
    assert row.iMeanPSFMag == src.iMeanPSFMag and row.t_g == ls[ls.benchmark_id == row.benchmark_id].iloc[0].mw_transmission_g
    tables = MM.bench_tables(frame)
    assert set(tables) == {"inputs", "passes", "passes_common", "switches", "sensitivities"}
    assert tables["inputs"].n_train.sum() == len(train_ids)


def test_bench_stops_on_duplicated_ids_and_a_disagreeing_class(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    bad = pd.concat([ps1, ps1.iloc[[0]]])
    first_train = next(i for i, s in enumerate(split_of) if s == "train")
    bad = pd.concat([ps1, ps1.iloc[[first_train]]])
    bad.to_csv(feats / "panstarrs1_trd.csv.gz", index=False)
    with pytest.raises(ValueError, match="duplicated"):
        MM.load_bench(tmp_path / "ground_truth.csv", feats)
    wrong = ps1.copy()
    wrong.loc[first_train, "truth_class"] = "WD"
    wrong.to_csv(feats / "panstarrs1_trd.csv.gz", index=False)
    with pytest.raises(ValueError, match="truth_class"):
        MM.load_bench(tmp_path / "ground_truth.csv", feats)


def test_bench_refuses_a_forbidden_path(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    d = tmp_path / "desi_external"
    d.mkdir()
    (d / "truth.csv").write_text((tmp_path / "ground_truth.csv").read_text())
    with pytest.raises(MM.Forbidden):
        MM.load_bench(d / "truth.csv", feats)


def test_the_guard_rejects_a_test_id_that_got_into_the_train_frame(tmp_path):
    import cv_folds

    table = pd.DataFrame(dict(benchmark_id=["a", "b", "c"], split=["train", "test", "calibration"]))
    cv_folds.reject_split_ids(["a"], table, allowed=("train",))
    for bad in ("b", "c", "zz"):
        with pytest.raises(ValueError):
            cv_folds.reject_split_ids(["a", bad], table, allowed=("train",))


# ---- the fire tables (no truth) -------------------------------------------------------------------------------------------------------------------------------------------------------------
def _assoc():
    rows = [
        # object, catalog, catalog_object_id
        ("O1", MM.PS1_LABEL, "p1"), ("O1", MM.LS_LABEL, "l1"),
        ("O2", MM.PS1_LABEL, "p2"),  # no LS row in the group
        ("O3", MM.PS1_LABEL, "p3"), ("O3", MM.LS_LABEL, "l9"),  # an LS id the raw LS table does not list
        ("O4", MM.LS_LABEL, "l4"),  # LS only
        ("O5", MM.PS1_LABEL, "p6"),  # a second PS1 row without an LS row
    ]  # fmt: skip
    return pd.DataFrame(rows, columns=["object_id", "catalog", "catalog_object_id"])


def test_link_ps1_ls_takes_the_transmission_of_the_group_ls_row():
    ps1 = pd.DataFrame(dict(catalog_object_id=["p1", "p2", "p3", "p5", "p6"], iMeanPSFMag=[17.0, 18.0, 19.0, 20.0, 20.1]))
    ls = pd.DataFrame(dict(catalog_object_id=["l1", "l4"], mw_transmission_g=[0.9, 0.8]))
    linked, info = MM.link_ps1_ls(_assoc(), ps1, ls)
    by = linked.set_index("catalog_object_id")
    assert by.loc["p1", "t_g"] == 0.9 and by.loc["p1", "object_id"] == "O1"
    assert math.isnan(by.loc["p2", "t_g"]) and math.isnan(by.loc["p3", "t_g"]) and math.isnan(by.loc["p5", "t_g"]) and math.isnan(by.loc["p6", "t_g"])
    assert info == dict(n_ps1_not_in_assoc=1, n_groups_multi_ls=0, n_ps1_with_ls_group=2)  # p1 and p3 sit in a group with an LS row (p3's LS row has no transmission); p2, p5, p6 do not
    # an LS id that the raw LS table lists twice does not multiply the PS1 rows (the first row counts)
    dup = MM.link_ps1_ls(_assoc(), ps1, pd.DataFrame(dict(catalog_object_id=["l1", "l1", "l4"], mw_transmission_g=[0.9, 0.5, 0.8])))[0]
    assert len(dup) == len(ps1) and dup.set_index("catalog_object_id").loc["p1", "t_g"] == 0.9
    # a group with two LS rows takes one and is counted
    a2 = pd.concat([_assoc(), pd.DataFrame([("O1", MM.LS_LABEL, "l2")], columns=_assoc().columns)], ignore_index=True)
    linked2, info2 = MM.link_ps1_ls(a2, ps1, pd.DataFrame(dict(catalog_object_id=["l1", "l2", "l4"], mw_transmission_g=[0.9, 0.7, 0.8])))
    assert info2["n_groups_multi_ls"] == 1 and len(linked2) == len(ps1) and linked2.set_index("catalog_object_id").loc["p1", "t_g"] == 0.9



def test_same_values_and_hit_in_evidence():
    assert MM.same_values(pd.Series([1.0, np.nan, 2.0]), pd.Series([1.0 + 1e-12, np.nan, 2.1])).tolist() == [True, True, False]
    assert MM.same_values(pd.Series([1.0, np.nan, 2.0]), pd.Series([1.0 + 1e-5, 3.0, np.nan])).tolist() == [False, False, False]  # 1e-5 is a difference; NaN against a number is a difference
    ev = json.dumps([{"rule_id": "PS1-QSO-HIZ-001", "class": "QSO"}, {"rule_id": "X", "class": "STAR"}])
    assert MM.hit_in_evidence(ev) and not MM.hit_in_evidence(json.dumps([{"rule_id": "PS1-QSO-HIZ-001", "class": "STAR"}])) and not MM.hit_in_evidence("") and not MM.hit_in_evidence(float("nan")) and not MM.hit_in_evidence("{{")


def _objects(spec):
    """``spec``: list of (cone, [c0, c1, c2, c3 flags], in_c3) -> an objects table of the fire stage."""
    rows = []
    for cone, (c0, c1, c2, c3), in3 in spec:
        rows.append(dict(catalog_object_id=f"x{len(rows)}", cone=cone, in_c0=True, in_c1=True, in_c2=True, in_c3=in3, c0=c0, c1=c1, c2=c2, c3=c3 and in3, c2_quad=c2, c3_quad=c3 and in3, c3_rg3237=c3 and in3, c3_idered=c3 and in3))
    return pd.DataFrame(rows)


def test_count_table_rless_third_arms_apart_and_lowlat_ls_cones_only_for_c3():
    cones = pd.DataFrame(dict(cone=["tA_1", "tA_2", "tB_1"], arm=["arm A", "arm A", "arm B"], n_ps1_rows=[10, 20, 5], has_ls_rows=[True, True, True]))
    obj = _objects([("tA_1", (True, True, True, True), True), ("tA_2", (True, False, True, False), True), ("tB_1", (False, False, False, False), False)])
    t = MM.count_table(obj, cones, "rless_third")
    fc = t["fire_counts"]
    a = fc[(fc.scope == "arm A") & (fc.cut == "ka")].iloc[0]
    assert (a.n_cones, a.n_ps1_rows, a.n_inputs, a.n_fire) == (2, 30, 2, 1)
    b3 = fc[(fc.scope == "arm B") & (fc.cut == "da")].iloc[0]
    assert b3.n_inputs == 0 and b3.n_fire == 0  # rless_third evaluates c3 in both arms; an arm without an E(B-V) row has 0 inputs
    assert set(fc.scope) == {"arm A", "arm B"}
    e = t["fire_ebv"]
    assert e[e.scope == "arm A"].iloc[0].share_without_ebv == 0.0 and e[e.scope == "arm B"].iloc[0].share_without_ebv == 1.0
    cones2 = pd.DataFrame(dict(cone=["a", "b", "c"], arm=["all cones"] * 3, n_ps1_rows=[10, 20, 5], has_ls_rows=[True, False, False]))
    obj2 = _objects([("a", (True, True, True, True), True), ("b", (True, True, False, False), False), ("c", (False, False, False, False), False)])
    t2 = MM.count_table(obj2, cones2, "lowlat_cal")
    fc2 = t2["fire_counts"]
    assert set(fc2.scope) == {"all cones", "cones with LS rows (1/3 원뿔)", "cones without LS rows (2/3 원뿔)"}
    c3_all = fc2[(fc2.scope == "all cones") & (fc2.cut == "da")].iloc[0]
    assert math.isnan(c3_all.n_fire) and "1/3" in c3_all.note  # c3 is not reported over all cones: only over the cones that have LS rows
    c3_ls = fc2[(fc2.scope == "cones with LS rows (1/3 원뿔)") & (fc2.cut == "da")].iloc[0]
    assert (c3_ls.n_inputs, c3_ls.n_fire) == (1, 1)
    assert math.isnan(fc2[(fc2.scope == "cones without LS rows (2/3 원뿔)") & (fc2.cut == "da")].iloc[0].n_fire)
    assert t2["fire_counts"][(t2["fire_counts"].scope == "all cones") & (t2["fire_counts"].cut == "ka")].iloc[0].n_fire == 2
    com = t2["fire_common"]
    assert list(com.scope) == ["cones with LS rows (1/3 원뿔)"] and (com.n_common[0], com.fire_c1[0], com.fire_c3[0]) == (1, 1, 1)
    assert "per_cone" not in "".join(t2["fire_counts"].columns)  # no per-cone fire count is written


def test_arm_of_uses_the_name_prefix():
    assert MM.arm_of("rless_third", "tA_0006m167") == "arm A" and MM.arm_of("rless_third", "tB_0006m167") == "arm B" and MM.arm_of("lowlat_cal", "fu_001") == "all cones"


# ---- added after the first mutation run: edges, contracts, hand-made marginal rows, the data guards, the check instrument ---------------------------------------------------------------
def _row_from_colours(gr, ri, iz, i=18.0, **kw):
    """One raw PS1 row with the given PS1 colours (g-r, r-i, i-z), i magnitude, errors 0.05 and PSF - Kron 0."""
    r = i + ri
    row = dict(gMeanPSFMag=r + gr, rMeanPSFMag=r, iMeanPSFMag=i, zMeanPSFMag=i - iz, rMeanPSFMagErr=0.05, iMeanPSFMagErr=0.05, iMeanKronMag=i)
    row.update(kw)
    return pd.DataFrame([row])


def test_colour_cut_is_strict_at_every_edge():
    s = lambda *v: pd.Series(v, dtype=float)  # noqa: E731
    cc = N.colour_cut
    assert not cc(s(1.0), s(0.0), s(0.0))[0] and cc(s(1.0000001), s(0.0), s(0.0))[0]
    line = 0.08 + 0.42 * (1.2 - 0.96)  # the same floating-point expression as the rule's
    assert cc(s(1.2), s(line - 1e-9), s(0.0))[0] and not cc(s(1.2), s(line), s(0.0))[0] and not cc(s(1.2), s(line + 1e-9), s(0.0))[0]
    assert not cc(s(2.26), s(0.9), s(0.0))[0] and cc(s(2.28), s(0.9), s(0.0))[0] and not cc(s(2.2), s(0.9), s(0.0))[0]  # above 2.26 any r - i passes, at 2.26 and below the line decides
    assert not cc(s(1.2), s(0.0), s(0.25))[0] and cc(s(1.2), s(0.0), s(0.2499))[0]
    assert not cc(s(np.nan), s(0.0), s(0.0))[0] and not cc(s(1.2), s(np.nan), s(0.0))[0] and not cc(s(1.2), s(0.0), s(np.nan))[0]


def test_error_and_compactness_limits_are_strict_in_every_cut():
    base = N.prepare(_passing_row())
    ebv = pd.Series([0.05])
    ok = N.cuts(base, ebv)
    assert bool(ok.c0[0]) and bool(ok.c1[0]) and bool(ok.c2[0]) and bool(ok.c3[0])
    for col, limit in (("er", 0.2), ("ei", 0.2), ("pk", 0.05)):
        q = base.copy()
        q.loc[0, col] = limit
        f = N.cuts(q, ebv)
        assert not any(bool(f[c][0]) for c in ("c0", "c1", "c2", "c3")), col  # exactly at the limit fails
        q.loc[0, col] = limit - 1e-9
        f = N.cuts(q, ebv)
        assert all(bool(f[c][0]) for c in ("c0", "c1", "c2", "c3")), col


def test_invalid_values_are_no_input_not_a_value():
    for col, bad in (("gMeanPSFMag", 45.0), ("gMeanPSFMag", 40.0), ("gMeanPSFMag", 0.0), ("gMeanPSFMag", -999.0), ("rMeanPSFMagErr", 0.0), ("rMeanPSFMagErr", 5.0), ("iMeanPSFMagErr", 0.0),
                     ("iMeanKronMag", -999.0), ("iMeanKronMag", 45.0)):  # fmt: skip
        f = N.cuts(N.prepare(_passing_row(**{col: bad})))
        assert not bool(f.in_c1[0]) and not bool(f.c1[0]) and not bool(f.c0[0]), (col, bad)
    f = N.cuts(N.prepare(_passing_row(rMeanPSFMagErr=4.9)))  # a valid (< 5) but large error: an input, and it fails the error limit
    assert bool(f.in_c1[0]) and not bool(f.c1[0])
    assert bool(N.cuts(N.prepare(_passing_row(gMeanPSFMag=39.9))).in_c1[0])


def test_c1_to_c3_need_an_i_magnitude_and_c0_does_not():
    p = N.prepare(_passing_row())
    p.loc[0, "imag"] = np.nan  # not what ``prepare`` produces (its i magnitude is the one of the colours) but the contract of ``cuts``
    f = N.cuts(p, pd.Series([0.05]))
    assert bool(f.in_c0[0]) and bool(f.c0[0])
    assert not any(bool(f[c][0]) for c in ("in_c1", "in_c2", "in_c3", "c1", "c2", "c3"))


def test_deredden_keeps_the_signs_of_every_colour():
    raw = pd.DataFrame([dict(gMeanPSFMag=20.0, rMeanPSFMag=19.0, iMeanPSFMag=18.5, zMeanPSFMag=18.4, rMeanPSFMagErr=0.05, iMeanPSFMagErr=0.05, iMeanKronMag=18.5)])
    d = N.deredden(N.prepare(raw), pd.Series([0.2]))
    assert d.gr[0] == pytest.approx(1.0 - (3.172 - 2.271) * 0.2) and d.ri[0] == pytest.approx(0.5 - (2.271 - 1.682) * 0.2) and d.iz[0] == pytest.approx(0.1 - (1.682 - 1.322) * 0.2)
    assert (N.R_G_DECAM, N.R_G_DECAM_ALT) == (3.214, 3.237) and N.R_PS1 == {"g": 3.172, "r": 2.271, "i": 1.682, "z": 1.322}  # the constants as the definition and its sources give them


def test_ebv_from_transmission_hand_values():
    t = 10 ** (-0.4 * 3.214 * 0.1)
    assert N.ebv_from_transmission(pd.Series([t]))[0] == pytest.approx(0.1, abs=1e-12)
    assert N.ebv_from_transmission(pd.Series([t]), r_g=3.237)[0] == pytest.approx(0.1 * 3.214 / 3.237, abs=1e-12)  # the larger R_g gives the smaller E(B-V)
    assert N.ebv_from_transmission(pd.Series([1.0]))[0] == 0.0 and N.ebv_from_transmission(pd.Series([0.0, -1.0, 1.0000001, np.nan])).isna().all()


def test_the_quadratic_g_fit_flips_a_marginal_row_in_c2_and_in_c3():
    p = N.prepare(_row_from_colours(0.857, 0.05, 0.05))
    lin, quad = N.cuts(p), N.cuts(p, g_model="quadratic")
    assert not bool(lin.c1[0]) and bool(lin.c2[0]) and not bool(quad.c2[0])  # SDSS g - r 1.0015 (linear) against 0.9998 (quadratic)
    e = 0.1
    p3 = N.prepare(_row_from_colours(0.857 + 0.901 * e, 0.05 + 0.589 * e, 0.05 + 0.36 * e))
    ebv = pd.Series([e])
    assert bool(N.cuts(p3, ebv).c3[0]) and not bool(N.cuts(p3, ebv, g_model="quadratic").c3[0])


def test_c3_moves_the_dereddened_colours_to_sdss_before_the_cut():
    e = 0.1
    p = N.prepare(_row_from_colours(0.9 + 0.901 * e, 0.05 + 0.589 * e, 0.05 + 0.36 * e))  # dereddened PS1 colours 0.9, 0.05, 0.05: g - r fails as it stands (0.9) and passes moved (1.0509)
    f = N.cuts(p, pd.Series([e]))
    assert not bool(f.c1[0]) and bool(f.c2[0]) and bool(f.c3[0])
    f0 = N.cuts(N.prepare(_row_from_colours(0.9, 0.05, 0.05)), pd.Series([0.0]))  # no extinction: c3 equals c2
    assert bool(f0.c2[0]) and bool(f0.c3[0])


def test_the_i_limit_of_c3_is_the_observed_i_unless_the_sensitivity_dereddens_it():
    tg = pd.Series([10 ** (-0.4 * 3.214 * 0.1)])  # E(B-V) 0.1: A_i = 0.1682, A_r = 0.2271
    got = {}
    for i in (15.1, 15.2, 20.30, 20.40, 20.5):
        f = N.all_flags(N.prepare(_row_from_colours(1.3, 0.05, 0.0, i=i)), tg)
        got[i] = (bool(f.c3[0]), bool(f.c3_idered[0]), bool(f.in_c3[0]))
    assert got == {15.1: (True, False, True), 15.2: (True, True, True), 20.30: (False, True, True), 20.40: (False, False, True), 20.5: (False, False, True)}


def test_sensitivity_columns_are_the_named_variant_of_the_main_column_on_a_dense_grid():
    rng = np.random.default_rng(5)
    n = 20000
    e = rng.uniform(0.02, 0.4, n)
    grd, ri, iz, i = rng.uniform(0.80, 0.95, n), rng.uniform(-0.05, 0.1, n), rng.uniform(-0.05, 0.1, n), rng.uniform(20.0, 20.5, n)
    r = i + ri + 0.589 * e
    raw = pd.DataFrame(dict(iMeanPSFMag=i, rMeanPSFMag=r, gMeanPSFMag=r + grd + 0.901 * e, zMeanPSFMag=i - iz - 0.36 * e, rMeanPSFMagErr=0.05, iMeanPSFMagErr=0.05, iMeanKronMag=i))
    tg = pd.Series(10 ** (-0.4 * 3.214 * e))
    p = N.prepare(raw)
    f = N.all_flags(p, tg)
    ebv, ebv237 = -2.5 * np.log10(tg) / 3.214, -2.5 * np.log10(tg) / 3.237  # independent of ``ebv_from_transmission``
    for col, want in (("c2", N.cuts(p, ebv).c2), ("c3", N.cuts(p, ebv).c3), ("c2_quad", N.cuts(p, ebv, g_model="quadratic").c2), ("c3_quad", N.cuts(p, ebv, g_model="quadratic").c3),
                      ("c3_rg3237", N.cuts(p, ebv237).c3), ("c3_idered", N.cuts(p, ebv, i_limit="dereddened").c3)):  # fmt: skip
        assert (f[col].to_numpy() == want.to_numpy()).all(), col
    for col, main in (("c2_quad", "c2"), ("c3_quad", "c3"), ("c3_rg3237", "c3"), ("c3_idered", "c3")):
        assert (f[col] != f[main]).sum() > 0, col  # the grid separates every variant from its main cut: the comparison above is not vacuous
    assert (N.ebv_from_transmission(tg) - ebv).abs().max() < 1e-12
    assert (f.ebv - ebv).abs().max() < 1e-12


def test_ebv_is_aligned_to_the_rows_by_index():
    raw = pd.concat([_row_from_colours(0.9 + 0.901 * 0.1, 0.05 + 0.589 * 0.1, 0.05 + 0.36 * 0.1)] * 3, ignore_index=True)
    p = N.prepare(raw)
    ebv = pd.Series([0.1, np.nan, 0.1], index=[2, 7, 0])  # another order, another index (one label is not a row of p)
    f = N.cuts(p, ebv)
    assert f.in_c3.tolist() == [True, False, True] and f.c3.tolist() == [True, False, True]  # label 0 and 2 have a value, label 1 has none, label 7 is not a row
    assert len(f) == 3


def test_wilson_stays_inside_zero_one_and_uses_the_95_percent_quantile():
    for n in range(1, 300):
        for k in {0, 1, n // 2, max(n - 1, 0), n}:
            lo, hi = N.wilson(k, n)
            assert 0.0 <= lo <= hi <= 1.0, (k, n)
    assert N.Z_95 == pytest.approx(1.959964)


def test_order_groups_puts_the_known_groups_first_in_report_order():
    got = N.order_groups(["STAR", "other:ZZ", "QSO z<=3.5", "GALAXY", "QSO z missing", "QSO z>3.5", "other:AA"])
    assert got == ["QSO z<=3.5", "QSO z>3.5", "QSO z missing", "STAR", "GALAXY", "other:AA", "other:ZZ"]
    assert N.class_group("QSO", "3.7") == "QSO z>3.5" and N.class_group("QSO", float("inf")) == "QSO z missing" and N.class_group("QSO", float("-inf")) == "QSO z missing"


def test_switch_table_default_pairs_count_only_objects_with_both_inputs():
    fl = pd.DataFrame(dict(in_c1=[True] * 4, in_c2=[True] * 4, in_c3=[True, True, False, False], c1=[False, False, True, True], c2=[True, False, True, False], c3=[True, False, False, False]))
    t = N.switch_table(fl, pd.Series(["STAR"] * 4))
    assert t[["from_cut", "to_cut"]].values.tolist() == [["ka", "na"], ["na", "da"]]
    a, b = t.iloc[0], t.iloc[1]
    assert (a.n_both_inputs, a.gain, a.loss, a.net) == (4, 1, 1, 0)
    assert (b.n_both_inputs, b.n_pass_from, b.n_pass_to, b.gain, b.loss) == (2, 1, 1, 0, 0)  # the two objects without c3's inputs are out of the c2 -> c3 comparison


def test_switch_table_indistinct_threshold_and_sign():
    grp = lambda n: pd.Series(["STAR"] * n)  # noqa: E731
    for gain, loss, indistinct in ((0, 5, False), (0, 3, True), (3, 0, True), (4, 0, False), (2, 6, False), (5, 5, True)):
        n = gain + loss + 1
        c1 = [False] * gain + [True] * loss + [False]
        c2 = [True] * gain + [False] * loss + [False]
        t = N.switch_table(_flags([True] * n, c1, c2), grp(n), pairs=(("c1", "c2"),))
        r = t.iloc[0]
        assert (r.gain, r.loss, r.net, bool(r.indistinct)) == (gain, loss, gain - loss, indistinct), (gain, loss)


# ---- the data guards of ``load_bench`` ------------------------------------------------------------------------------------------------------------------------------------------------------
def test_bench_guard_is_called_with_train_as_the_only_allowed_split(tmp_path, monkeypatch):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    calls = []
    orig = MM.cv_folds.reject_split_ids

    def spy(ids, table, **kw):
        calls.append(kw)
        return orig(ids, table, **kw)

    monkeypatch.setattr(MM.cv_folds, "reject_split_ids", spy)
    MM.load_bench(tmp_path / "ground_truth.csv", feats)
    assert len(calls) == 1 and tuple(calls[0].get("allowed", ())) == ("train",)


def test_bench_ignores_rows_of_the_other_splits_even_when_they_are_broken(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    other = next(i for i, s in enumerate(split_of) if s != "train")
    pd.concat([ps1, ps1.iloc[[other]]]).to_csv(feats / "panstarrs1_trd.csv.gz", index=False)  # a duplicated id of a test / calibration object is never looked at
    frame, _ = MM.load_bench(tmp_path / "ground_truth.csv", feats)
    assert f"TRD{other:06d}" not in set(frame.benchmark_id)
    twin = gt.iloc[[0]].assign(specobjid=999999999)  # the same benchmark_id under another stable key: the split key's own uniqueness check does not see it
    (tmp_path / "ground_truth.csv").write_text(pd.concat([gt, twin]).to_csv(index=False))
    with pytest.raises(ValueError, match="not unique"):
        MM.load_bench(tmp_path / "ground_truth.csv", feats)


def test_bench_marks_train_objects_without_a_ps1_row_and_keeps_their_class_group(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    train_idx = [i for i, s in enumerate(split_of) if s == "train"]
    drop = train_idx[0]
    ps1[ps1.benchmark_id != f"TRD{drop:06d}"].to_csv(feats / "panstarrs1_trd.csv.gz", index=False)
    frame, meta = MM.load_bench(tmp_path / "ground_truth.csv", feats)
    by = frame.set_index("benchmark_id")
    assert not bool(by.loc[f"TRD{drop:06d}", "has_ps1"]) and by.drop(index=f"TRD{drop:06d}").has_ps1.all()
    assert meta["n_with_ps1_row"] == len(train_idx) - 1 and meta["n_with_ls_transmission"] == len(train_idx)
    want = {f"TRD{i:06d}": N.class_group(gt.truth_class[i], gt.z[i]) for i in train_idx}
    assert by.group.to_dict() == want and "QSO z>3.5" in set(want.values())  # each object keeps the redshift and class of its own truth row


# ---- reading a raw cone ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_read_raw_ps1_ls_reads_ids_as_text_and_copes_with_a_missing_ls_table(tmp_path):
    d = tmp_path / "cone"
    d.mkdir()
    (d / "panstarrs1_x.csv").write_text("catalog_object_id,objID,iMeanPSFMag,junk\n123456789012345678,123456789012345678,17.5,zz\n")
    ps1, ls = MM.read_raw_ps1_ls(d)
    assert ps1.catalog_object_id.tolist() == ["123456789012345678"] and ps1.objID.tolist() == ["123456789012345678"] and "junk" not in ps1.columns
    assert len(ls) == 0 and list(ls.columns) == ["catalog_object_id", "mw_transmission_g"]
    (d / "desi_legacy_y.csv").write_text("catalog_object_id,flux_r\n5,1.0\n")  # an LS table without the transmission column
    _, ls = MM.read_raw_ps1_ls(d)
    assert ls.catalog_object_id.tolist() == ["5"] and ls.mw_transmission_g.isna().all()
    (d / "desi_legacy_y.csv").write_text("catalog_object_id,mw_transmission_g\n5,0.9\n")
    _, ls = MM.read_raw_ps1_ls(d)
    assert ls.mw_transmission_g.tolist() == [0.9]


def test_read_raw_ps1_ls_wants_exactly_one_ps1_table_and_refuses_closed_data(tmp_path):
    d = tmp_path / "cone"
    d.mkdir()
    with pytest.raises(RuntimeError):
        MM.read_raw_ps1_ls(d)
    (d / "panstarrs1_a.csv").write_text("catalog_object_id\n1\n")
    (d / "panstarrs1_b.csv").write_text("catalog_object_id\n2\n")
    with pytest.raises(RuntimeError):
        MM.read_raw_ps1_ls(d)
    closed = tmp_path / "deep_cosmos1"
    closed.mkdir()
    with pytest.raises(MM.Forbidden):
        MM.read_raw_ps1_ls(closed)


# ---- the fire tables on a fixture that separates every column ---------------------------------------------------------------------------------------------------------------------------
def _obj(cone, in3, c0, c1, c2, c3, c2q, c3q, c3r, c3i):
    return dict(catalog_object_id="", cone=cone, in_c0=True, in_c1=True, in_c2=True, in_c3=in3, c0=c0, c1=c1, c2=c2, c3=c3, c2_quad=c2q, c3_quad=c3q, c3_rg3237=c3r, c3_idered=c3i)


def _lowlat_fixture():
    rows = [
        _obj("a", True, True, True, True, False, False, True, True, False),
        _obj("a", True, True, False, True, True, True, True, True, True),
        _obj("a", False, True, True, False, False, False, False, False, False),
        _obj("b", False, True, False, True, False, False, False, False, False),
    ]
    objs = pd.DataFrame(rows)
    objs["catalog_object_id"] = [f"x{i}" for i in range(len(objs))]
    cones = pd.DataFrame(dict(cone=["a", "b"], arm=["all cones"] * 2, n_ps1_rows=[3, 1], has_ls_rows=[True, False]))
    return objs, cones


def test_count_table_common_subset_and_sensitivities_on_a_fixture():
    objs, cones = _lowlat_fixture()
    t = MM.count_table(objs, cones, "lowlat_cal")
    com = t["fire_common"].iloc[0]
    assert (com.scope, com.n_common, com.fire_c0, com.fire_c1, com.fire_c2, com.fire_c3) == ("cones with LS rows (1/2 원뿔)", 2, 2, 1, 2, 1)  # x3 has no E(B-V): out of the common subset
    sens = t["fire_sensitivities"]

    def row(scope, name, cut):
        r = sens[(sens.scope == scope) & (sens.sensitivity == name) & (sens.cut == cut)]
        assert len(r) == 1, (scope, name, cut)
        return r.iloc[0]

    w = "cones with LS rows (1/2 원뿔)"
    assert (row(w, "quad", "na").n_inputs, row(w, "quad", "na").n_fire_main, row(w, "quad", "na").n_fire_sensitivity, bool(row(w, "quad", "na").same)) == (3, 2, 1, False)
    assert (row(w, "quad", "da").n_inputs, row(w, "quad", "da").n_fire_main, row(w, "quad", "da").n_fire_sensitivity) == (2, 1, 2)
    assert (row(w, "rg3237", "da").n_fire_main, row(w, "rg3237", "da").n_fire_sensitivity) == (1, 2)
    assert (row(w, "idered", "da").n_fire_main, row(w, "idered", "da").n_fire_sensitivity, bool(row(w, "idered", "da").same)) == (1, 1, True)
    # the scopes without c3 report the quadratic g sensitivity of c2 only
    for scope in ("all cones", "cones without LS rows (1/2 원뿔)"):
        assert set(zip(sens[sens.scope == scope].sensitivity, sens[sens.scope == scope].cut)) == {("quad", "na")}
    n = row("cones without LS rows (1/2 원뿔)", "quad", "na")
    assert (n.n_inputs, n.n_fire_main, n.n_fire_sensitivity) == (1, 1, 0)
    a = row("all cones", "quad", "na")
    assert (a.n_inputs, a.n_fire_main, a.n_fire_sensitivity) == (4, 3, 1)


def test_cmd_report_writes_the_tables_and_the_link_facts(tmp_path):
    import argparse

    objs, cones = _lowlat_fixture()
    objs.loc[3, "catalog_object_id"] = objs.loc[0, "catalog_object_id"]  # the same text id in two cones
    cones = cones.assign(n_ps1_not_in_assoc=[1, 2], n_groups_multi_ls=[0, 3], n_ps1_objid_duplicated=[4, 5], n_centre_excluded=[1, 0])
    out = tmp_path / "res"
    out.mkdir()
    cones.to_csv(out / "cones.csv", index=False)
    objs.to_csv(out / "objects.csv.gz", index=False)
    assert MM.cmd_report(argparse.Namespace(set="lowlat_cal", out=str(out))) == 0
    rep = out / "report"
    assert sorted(f.name for f in rep.iterdir()) == ["fire_common.csv", "fire_counts.csv", "fire_ebv.csv", "fire_sensitivities.csv", "link_facts.json", "run_info.json"]
    assert json.loads((rep / "link_facts.json").read_text()) == dict(n_cones=2, n_ps1_rows=4, n_ps1_not_in_assoc=3, n_groups_multi_ls=3, n_centre_rows_excluded=1, n_ps1_objid_duplicated_within_cones=9, n_objects_rows=4, objid_text_duplicated_across_cones=1)
    fc = pd.read_csv(rep / "fire_counts.csv")
    assert fc[(fc.scope == "all cones") & (fc.cut == "ka")].n_fire.iloc[0] == 2
    assert fc[(fc.scope == "all cones") & (fc.cut == "ka")].n_ps1_rows.iloc[0] == 3 and fc[(fc.scope == "cones without LS rows (1/2 원뿔)") & (fc.cut == "ka")].n_ps1_rows.iloc[0] == 1  # 4 PS1 rows, one at a cone centre


# ---- the identity instrument against a synthetic "pipeline" -----------------------------------------------------------------------------------------------------------------------------------
def _fake_pipeline(tmp_path, n=400, seed=21):
    """A raw PS1 table with ids, an LS table, and the stage 1 / 3 / 4 tables a pipeline run would leave (stage 3 is the checkout's own, the evidence is built from the cut itself)."""
    raw = raw_rows(n, seed=seed)
    raw.insert(0, "catalog_object_id", [str(9000000000000000 + i) for i in range(n)])
    ls = pd.DataFrame(dict(catalog_object_id=[f"l{i}" for i in range(0, n, 2)], mw_transmission_g=[0.55 + 0.4 * (i % 50) / 50 for i in range(0, n, 2)]))
    assoc = [(f"OBJ{i:06d}", MM.PS1_LABEL, raw.catalog_object_id[i]) for i in range(n)] + [(f"OBJ{i:06d}", MM.LS_LABEL, f"l{i}") for i in range(0, n, 2)]
    tg = {i: ls.mw_transmission_g[i // 2] if i % 2 == 0 else np.nan for i in range(n)}
    ns = raw.drop(columns=["catalog_object_id"]).add_prefix(f"{PFX}__")
    ns.insert(0, "object_id", [f"OBJ{i:06d}" for i in range(n)])
    ns[f"{PFX}__catalog_object_id"] = raw.catalog_object_id.to_numpy()
    ns["desi_legacy_surveys_dr10__mw_transmission_g"] = [tg[i] for i in range(n)]
    ns[f"association_confidence__{PFX}"] = 1.0
    src, out = tmp_path / "objects.csv", tmp_path / "features_in.csv"
    ns.to_csv(src, index=False)
    S3.run(src, V2 / "Preprocess" / "classification_rules.csv", out)
    work = tmp_path / "work"
    work.mkdir()
    feat = pd.read_csv(out, low_memory=False, dtype={"object_id": str, f"{PFX}__catalog_object_id": str})
    feat.to_csv(work / "features.csv", index=False)
    c1 = N.cuts(N.prepare(raw)).c1.to_numpy()
    ev = pd.DataFrame(dict(object_id=feat.object_id, evidence_json=[json.dumps([dict(rule_id="PS1-QSO-HIZ-001", **{"class": "QSO"})] if h else []) for h in c1]))
    ev.to_csv(work / "evidence.csv", index=False)
    pd.DataFrame(assoc, columns=["object_id", "catalog", "catalog_object_id"]).to_csv(work / "source_association.csv", index=False)
    return raw, ls, work, c1


def test_compare_with_pipeline_is_zero_on_an_identical_pipeline_and_names_each_difference(tmp_path):
    raw, ls, work, c1 = _fake_pipeline(tmp_path)
    assert c1.sum() > 3  # the fixture has hits to compare
    res = MM.compare_with_pipeline(raw, ls, work)
    assert {k: v for k, v in res.items() if k.startswith("mismatch_")} == {f"mismatch_{k}": 0 for k in list(MM.DERIVED) + ["imag", "t_g", "hit_c1"]}
    assert (res["n_ps1_rows"], res["n_in_pipeline_features"], res["n_not_in_pipeline_features"], res["n_zero_association_confidence"]) == (len(raw), len(raw), 0, 0)

    feat0, ev0 = pd.read_csv(work / "features.csv", low_memory=False, dtype={"object_id": str, f"{PFX}__catalog_object_id": str}), pd.read_csv(work / "evidence.csv", dtype={"object_id": str})

    def run(feat=None, ev=None):
        (feat0 if feat is None else feat).to_csv(work / "features.csv", index=False)
        (ev0 if ev is None else ev).to_csv(work / "evidence.csv", index=False)
        return {k: v for k, v in MM.compare_with_pipeline(raw, ls, work).items() if k.startswith("mismatch_") and v != 0}

    for mine, col in MM.DERIVED.items():  # one changed value in each derived stage-3 column is found, and only there
        f = feat0.copy()
        f.loc[f[col].first_valid_index(), col] += 0.5
        assert run(feat=f) == {f"mismatch_{mine}": 1}, mine
    f = feat0.copy()
    f.loc[f["desi_legacy_surveys_dr10__mw_transmission_g"].first_valid_index(), "desi_legacy_surveys_dr10__mw_transmission_g"] += 0.01
    assert run(feat=f) == {"mismatch_t_g": 1}
    f = feat0.copy()
    f.loc[f[f"{PFX}__iMeanPSFMag"].first_valid_index(), f"{PFX}__iMeanPSFMag"] += 0.01
    assert run(feat=f) == {"mismatch_imag": 1}
    hit_row = int(np.flatnonzero(c1)[0])
    e = ev0.copy()
    e.loc[hit_row, "evidence_json"] = "[]"  # the pipeline does not fire where this tool does
    assert run(ev=e) == {"mismatch_hit_c1": 1}
    e = ev0.copy()
    miss_row = int(np.flatnonzero(~c1)[0])
    e.loc[miss_row, "evidence_json"] = json.dumps([dict(rule_id="PS1-QSO-HIZ-001", **{"class": "QSO"})])  # the pipeline fires where this tool does not
    assert run(ev=e) == {"mismatch_hit_c1": 1}
    # a zero association confidence silences the pipeline's hit: no mismatch, and the count says so
    f = feat0.copy()
    f.loc[hit_row, f"association_confidence__{PFX}"] = 0.0
    e = ev0.copy()
    e.loc[hit_row, "evidence_json"] = "[]"
    f.to_csv(work / "features.csv", index=False)
    e.to_csv(work / "evidence.csv", index=False)
    res = MM.compare_with_pipeline(raw, ls, work)
    assert res["mismatch_hit_c1"] == 0 and res["n_zero_association_confidence"] == 1
    # a column the pipeline does not have is -1, not 0
    f2 = feat0.drop(columns=[f"{PFX}__iMeanPSFMag"])
    f2.to_csv(work / "features.csv", index=False)
    ev0.to_csv(work / "evidence.csv", index=False)
    res = MM.compare_with_pipeline(raw, ls, work)
    assert res["mismatch_imag"] == -1


def test_check_verdict_needs_every_part_to_be_clean():
    good = dict(stage1_identical=True, raw_columns_ok=True, n_not_in_pipeline_features=0, mismatch_gr=0, mismatch_hit_c1=0)
    proof = dict(sent_total=0, any_stopped=False)
    assert MM.check_verdict([good], proof) == (True, [])
    for k, v in (("mismatch_gr", 1), ("mismatch_imag", -1), ("stage1_identical", False), ("raw_columns_ok", False), ("n_not_in_pipeline_features", 2)):
        ok, mism = MM.check_verdict([good, {**good, k: v}], proof)
        assert not ok and mism == ([k] if k.startswith("mismatch_") else []), k
    assert not MM.check_verdict([good], dict(sent_total=1, any_stopped=False))[0] and not MM.check_verdict([good], dict(sent_total=0, any_stopped=True))[0]


def test_cmd_check_writes_the_verdict_and_sets_the_exit_status(tmp_path, monkeypatch):
    import argparse

    import n1n3_measure as M

    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    regions = tmp_path / "regions.csv"
    regions.write_text("name,ra,dec,r\nc1,10.0,20.0,3.0\n")
    state = dict(bad=0)

    def fake(job):
        return dict(cone=job["name"], stage1_identical=True, raw_columns_ok=True, n_not_in_pipeline_features=0, mismatch_gr=state["bad"], caps=[dict(cap=1, sent=0, stopped=False)])

    monkeypatch.setattr(MM, "check_cone", fake)

    def go(name):
        a = argparse.Namespace(raw_root=str(tmp_path / "raw"), regions=str(regions), radius=None, out=str(tmp_path / name), scratch=str(tmp_path / "scr"), cones=["c1"])
        return MM.cmd_check(a), json.loads((tmp_path / name / "check_result.json").read_text())

    rc, res = go("ok")
    assert rc == 0 and res["all_ok"] is True and res["mismatching_columns"] == [] and res["offline_proof"]["sent_total"] == 0 and (tmp_path / "ok" / "run_info.json").exists()
    state["bad"] = 2
    rc, res = go("bad")
    assert rc == 1 and res["all_ok"] is False and res["mismatching_columns"] == ["mismatch_gr"]
    with pytest.raises(M.RunStopped):
        MM.cmd_check(argparse.Namespace(raw_root=str(tmp_path / "raw"), regions=str(regions), radius=None, out=str(tmp_path / "x"), scratch=str(tmp_path / "scr"), cones=["c1", "nope"]))
    with pytest.raises(MM.Forbidden):  # the closed data are refused before anything runs
        MM.cmd_check(argparse.Namespace(raw_root=str(tmp_path / "desi_external"), regions=str(regions), radius=None, out=str(tmp_path / "y"), scratch=str(tmp_path / "scr"), cones=["c1"]))
    assert not (tmp_path / "y").exists()

    def not_offline(read=None):
        raise M.RunStopped("network interfaces exist")

    monkeypatch.setattr(M, "require_isolated_network", not_offline)
    with pytest.raises(M.RunStopped, match="network"):  # no isolated network namespace: nothing is measured
        MM.cmd_check(argparse.Namespace(raw_root=str(tmp_path / "raw"), regions=str(regions), radius=None, out=str(tmp_path / "z"), scratch=str(tmp_path / "scr"), cones=["c1"]))
    assert not (tmp_path / "z").exists()


def test_measure_cone_links_the_ls_row_and_returns_flags_without_positions(tmp_path, monkeypatch):
    import n1_chance_match as NC
    import n1n3_measure as M

    e = 0.1
    p1 = _row_from_colours(0.9 + 0.901 * e, 0.05 + 0.589 * e, 0.05 + 0.36 * e)  # passes c2 and c3, fails c1
    p2 = _row_from_colours(0.2, 0.3, 0.1)  # fails every cut
    p3 = _row_from_colours(1.3, 0.05, 0.0)  # passes every cut, sits 1 arcsec from the cone centre
    ps1 = pd.concat([p1, p2, p3], ignore_index=True)
    ids = ["123456789012345671", "123456789012345672", "123456789012345673"]
    ps1.insert(0, "dec", [20.1, 20.2, 20.0 + 1.0 / 3600.0])
    ps1.insert(0, "ra", [10.1, 10.2, 10.0])
    ps1.insert(0, "objID", ids)
    ps1.insert(0, "catalog_object_id", ids)
    raw = tmp_path / "cone1" / "raw"
    raw.mkdir(parents=True)
    ps1.to_csv(raw / "panstarrs1_a.csv", index=False)
    pd.DataFrame(dict(catalog_object_id=["l1"], mw_transmission_g=[10 ** (-0.4 * 3.214 * e)])).to_csv(raw / "desi_legacy_b.csv", index=False)
    (raw / "search.json").write_text(json.dumps(dict(ra=10.0, dec=20.0, radius_arcmin=4.0)))

    def fake_stage1(v2_root, raw_dir, out_dir, cap_file):
        Path(out_dir).mkdir(parents=True)
        rows = [("O1", MM.PS1_LABEL, ids[0]), ("O1", MM.LS_LABEL, "l1"), ("O2", MM.PS1_LABEL, ids[1]), ("O3", MM.PS1_LABEL, ids[2])]
        pd.DataFrame(rows, columns=["object_id", "catalog", "catalog_object_id"]).to_csv(Path(out_dir) / "source_association.csv", index=False)
        return 1.25

    monkeypatch.setattr(NC, "run_stage1", fake_stage1)
    job = dict(set="rless_third", name="tA_x", ra=10.0, dec=20.0, radius=4.0, raw=str(tmp_path / "cone1"), scratch=str(tmp_path / "scr"), v2=str(V2))
    res = MM.measure_cone(job)  # no centre radius: every row is counted
    c = res["cone"]
    assert (c["cone"], c["arm"], c["n_ps1_rows"], c["n_ls_rows"], c["has_ls_rows"], c["seconds_stage1"], c["n_ps1_with_ls_group"], c["n_ps1_not_in_assoc"], c["n_centre_excluded"]) == ("tA_x", "arm A", 3, 1, True, 1.25, 1, 0, 0)
    o = res["objects"]
    assert list(o.columns) == ["catalog_object_id"] + MM.FLAG_COLS + ["cone"] and len(o) == 3 and o.catalog_object_id.tolist() == ps1.catalog_object_id.tolist()
    assert o.loc[0, ["in_c3", "c1", "c2", "c3"]].tolist() == [True, False, True, True] and o.loc[1, ["in_c1", "in_c3", "c0", "c1", "c2", "c3"]].tolist() == [True, False, False, False, False, False]
    assert o.loc[2, ["c1", "c2", "in_c3"]].tolist() == [True, True, False]
    assert not (tmp_path / "scr" / "tA_x").exists()  # the cone's work folder is removed
    ct = MM.count_table(o, pd.DataFrame([c]), "rless_third")  # the objects table has every column the counting reads (the sensitivities too)
    assert set(ct) == {"fire_counts", "fire_ebv", "fire_common", "fire_sensitivities"} and not ct["fire_sensitivities"].empty
    assert MM.FLAG_COLS == ["in_c0", "in_c1", "in_c2", "in_c3", "c0", "c1", "c2", "c3", "c2_quad", "c3_quad", "c3_rg3237", "c3_idered"]
    r2 = MM.measure_cone({**job, "centre_arcsec": 2.0})  # the row 1 arcsec from the centre is not counted and its flags are not kept
    assert r2["cone"]["n_centre_excluded"] == 1 and r2["cone"]["n_ps1_rows"] == 3 and r2["objects"].catalog_object_id.tolist() == ids[:2] and len(r2["objects"]) == 2
    for key, bad in (("ra", 11.0), ("dec", 21.0), ("radius", 3.0)):  # the cone list and the cone's own search.json must agree on every number
        with pytest.raises(M.RunStopped):
            MM.measure_cone({**job, key: bad})


def test_the_i_window_applies_to_c1_c2_and_c3_but_not_to_c0():
    ebv = pd.Series([0.05])
    for i, inside in ((14.9, False), (15.0, False), (15.1, True), (20.2, True), (20.3, False), (20.5, False)):
        f = N.cuts(N.prepare(_passing_row(i=i)), ebv)
        assert bool(f.c0[0]), i  # no limit
        assert [bool(f.c1[0]), bool(f.c2[0]), bool(f.c3[0])] == [inside] * 3, i


def test_centre_rows_selects_the_rows_within_the_radius_of_the_cone_centre():
    ra0, dec0 = 10.0, 20.0
    cosd = math.cos(math.radians(dec0))
    ps1 = pd.DataFrame(dict(
        ra=[ra0, ra0, ra0 + 1.9 / 3600.0 / cosd, ra0 + 2.5 / 3600.0 / cosd, ra0, np.nan, ra0, ra0 + 3.0, ra0],
        dec=[dec0 + 1.0 / 3600.0, dec0 + 3.0 / 3600.0, dec0, dec0, dec0 - 1.999 / 3600.0, dec0, np.nan, dec0, dec0],
    ))  # fmt: skip
    got = MM.centre_rows(ps1, ra0, dec0, 2.0)
    assert got.tolist() == [True, False, True, False, True, False, False, False, True]  # the right-ascension offset is scaled by cos(dec) (row 2: 1.9 arcsec on the sky, 2.02 without the factor); no position = not at the centre
    assert not MM.centre_rows(ps1, ra0, dec0, 0.0).any() and not MM.centre_rows(ps1.drop(columns=["ra"]), ra0, dec0, 2.0).any()  # radius 0 leaves out even a row exactly at the centre
    exact = float(np.hypot(0.0, (dec0 + 1.0 / 3600.0) - dec0) * 3600.0)
    assert MM.centre_rows(ps1.iloc[[0]], ra0, dec0, exact).tolist() == [True] and MM.centre_rows(ps1.iloc[[0]], ra0, dec0, exact * (1 - 1e-9)).tolist() == [False]  # "within" includes the radius itself
    wrap = pd.DataFrame(dict(ra=[359.9999, 0.0003], dec=[0.0, 0.0]))
    assert MM.centre_rows(wrap, 0.0001, 0.0, 1.0).tolist() == [True, True] and MM.centre_rows(wrap, 0.0001, 0.0, 0.5).tolist() == [False, False]  # both are 0.0002 deg = 0.72 arcsec from the centre, one across ra 0
    assert MM.CENTRE_EXCLUDE_ARCSEC == {"lowlat_cal": 1.0}  # this tool's reading of the definition: the literature-quasar cone centre of lowlat_cal is not counted, rless_third has no such centre


# ---- added for the 2026-12-17 changes: desi_fusion read apart, the centre radius that is never below its default, the per-scope count of rows without a stage-1 group -----------------------------
def test_bench_reads_the_ps1_object_id_as_text_and_stops_without_the_column(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    frame, _ = MM.load_bench(tmp_path / "ground_truth.csv", feats)
    got = dict(zip(frame.benchmark_id, frame.ps1_objid))
    assert got["TRD000000"] == str(SDSS_OBJID0) and got["TRD000007"] == str(SDSS_OBJID0 + 7) and all(isinstance(v, str) for v in got.values())  # not rounded through float
    assert len({float(v) for v in got.values()}) < len(got)  # the premise of the test: as floats these ids would collide
    ps1.drop(columns=["objID"]).to_csv(feats / "panstarrs1_trd.csv.gz", index=False)
    with pytest.raises(ValueError, match="objID"):
        MM.load_bench(tmp_path / "ground_truth.csv", feats)


def test_desi_class_group_splits_the_high_z_qsos_at_4p5_strictly():
    g = N.desi_class_group
    assert [g("QSO", z) for z in (0.5, 3.5, 3.5000001, 4.0, 4.5, 4.5000001, 5.2)] == ["QSO z<=3.5", "QSO z<=3.5", "QSO 3.5<z<=4.5", "QSO 3.5<z<=4.5", "QSO 3.5<z<=4.5", "QSO z>4.5", "QSO z>4.5"]
    assert g("QSO", float("nan")) == "QSO z missing" and g("QSO", None) == "QSO z missing" and g("QSO", "4.7") == "QSO z>4.5"
    assert g("STAR", 5.0) == "STAR" and g("GALAXY", 0.1) == "GALAXY" and g("WD", 9.0) == "other:WD" and g(float("nan"), 9.0) == "other:none"  # only QSOs are split
    assert N.class_group("QSO", 5.2) == "QSO z>3.5"  # the SDSS table keeps its single high-z group
    got = N.order_groups(["STAR", "QSO z>4.5", "QSO z<=3.5", "QSO 3.5<z<=4.5", "GALAXY", "QSO z missing"])
    assert got == ["QSO z<=3.5", "QSO 3.5<z<=4.5", "QSO z>4.5", "QSO z missing", "STAR", "GALAXY"]
    assert N.QSO_VERY_HIGH_Z == 4.5 and N.QSO_HIGH_Z == 3.5


def test_overlap_count_counts_distinct_identifiers_in_both_and_ignores_missing_ones():
    a = pd.Series(["100000000000000001", "100000000000000002", "100000000000000002", None, "", " ", "nan", "NaN"])
    b = pd.Series(["100000000000000002", "100000000000000003", np.nan, "", "nan", "100000000000000001 ", "NAN", None])
    assert N.overlap_count(a, b) == 2  # ...01 (b has it with a blank after) and ...02 once; a missing id, blank text and 'nan' text are no identifier
    assert N.overlap_count(a, pd.Series([], dtype=object)) == 0 and N.overlap_count(pd.Series([], dtype=object), a) == 0
    assert N.overlap_count(pd.Series([1, 2, 3]), pd.Series(["2", "3", "4"])) == 2  # compared as text


def _flags_for(rows, t_g=1.0):
    p = N.prepare(pd.concat(rows, ignore_index=True))
    return N.all_flags(p, pd.Series([t_g] * len(p)))


def test_program_pass_table_is_the_pass_table_of_every_program_apart():
    fail, ok = _row_from_colours(0.2, 0.3, 0.1), _row_from_colours(1.3, 0.05, 0.0)
    fl = _flags_for([ok, fail, ok, ok, fail])
    grp = pd.Series(["QSO z>4.5", "QSO z>4.5", "STAR", "STAR", "STAR"])
    prog = pd.Series(["dark", "dark", "bright", "dark", "missing"])
    t = N.program_pass_table(prog, fl, grp)
    assert list(t.columns) == ["desi_program", "group", "cut", "n", "n_inputs", "n_pass", "share", "wilson_lo", "wilson_hi"]
    assert t.index.tolist() == list(range(len(t)))  # one running row number, not one per program
    assert list(dict.fromkeys(t.desi_program)) == ["bright", "dark", "missing"]  # sorted programs, each with its own groups
    row = lambda pr, g, c: t[(t.desi_program == pr) & (t.group == g) & (t.cut == c)].iloc[0]  # noqa: E731
    assert (row("dark", "QSO z>4.5", "ka").n, row("dark", "QSO z>4.5", "ka").n_pass) == (2, 1) and (row("dark", "STAR", "ka").n, row("dark", "STAR", "ka").n_pass) == (1, 1)
    assert (row("bright", "STAR", "ka").n, row("bright", "STAR", "ka").n_pass) == (1, 1) and (row("missing", "STAR", "da").n, row("missing", "STAR", "da").n_pass) == (1, 0)
    assert ("bright", "QSO z>4.5") not in set(zip(t.desi_program, t.group))  # a program has no group row for a class it does not have
    assert N.program_pass_table(pd.Series([], dtype=object), fl.iloc[:0], pd.Series([], dtype=object)).empty


DESI_ROWS = [  # (class, z, desi_program, passes?, has a PS1 row?, objID)
    ("QSO", 4.0, "dark", True, True, SDSS_OBJID0 + 5000),
    ("QSO", 5.0, "dark", True, True, SDSS_OBJID0 + 5001),
    ("QSO", 4.5, "bright", False, True, SDSS_OBJID0 + 5002),
    ("QSO", 4.5000001, "bright", True, True, SDSS_OBJID0 + 5003),
    ("STAR", 0.0, "bright", False, True, SDSS_OBJID0 + 5004),
    ("GALAXY", 0.3, None, True, False, None),  # no program, no PS1 row
    ("QSO", 2.0, "dark", True, True, SDSS_OBJID0 + 5006),
    ("QSO", float("nan"), "dark", False, True, SDSS_OBJID0 + 5007),
]


def _make_desi(tmp_path, shared_ids=()):
    """A tiny ``desi_fusion`` directory (``truth.csv`` + ``catalog_features/``): the eight objects of ``DESI_ROWS`` (their PS1 objID replaced by ``shared_ids[k]`` where given)."""
    d = tmp_path / "desi_fusion"
    feats = d / "catalog_features"
    feats.mkdir(parents=True)
    gt, ps1_rows, ls_rows = [], [], []
    for k, (cls, z, prog, passes, has_ps1, objid) in enumerate(DESI_ROWS):
        bid = f"DESI{k:06d}"
        gt.append(dict(benchmark_id=bid, ra=10.0 + k, dec=1.0, truth_class=cls, truth_subclass="", z=z, r_mag=20.0, r_bin="20-21", desi_targetid=39000000000000000 + k, desi_program=prog, truth_source="DESI", truth_quality="ok"))
        if has_ps1:
            row = (_row_from_colours(1.3, 0.05, 0.0) if passes else _row_from_colours(0.2, 0.3, 0.1)).iloc[0].to_dict()
            ps1_rows.append(dict(benchmark_id=bid, truth_class=cls, objID=shared_ids[k] if k < len(shared_ids) and shared_ids[k] else objid, **row))
        ls_rows.append(dict(benchmark_id=bid, truth_class=cls, mw_transmission_g=1.0))
    pd.DataFrame(gt).to_csv(d / "truth.csv", index=False)
    pd.DataFrame(ps1_rows).to_csv(feats / "panstarrs1_trd.csv.gz", index=False)
    pd.DataFrame(ls_rows).to_csv(feats / "desi_legacy_trd.csv.gz", index=False)
    return d


def test_load_desi_fusion_reads_every_row_with_the_split_high_z_groups_and_the_program(tmp_path):
    d = _make_desi(tmp_path)
    frame, meta = MM.load_desi_fusion(d / "truth.csv", d / "catalog_features")
    assert len(frame) == 8 and meta["n_rows"] == 8 and meta["n_with_ps1_row"] == 7 and meta["n_with_ls_transmission"] == 8  # no split: every row is read
    assert frame.group.tolist() == ["QSO 3.5<z<=4.5", "QSO z>4.5", "QSO 3.5<z<=4.5", "QSO z>4.5", "STAR", "GALAXY", "QSO z<=3.5", "QSO z missing"]
    assert frame.desi_program.tolist() == ["dark", "dark", "bright", "bright", "bright", "missing", "dark", "dark"]  # no program -> 'missing'
    assert frame.has_ps1.tolist() == [True] * 5 + [False] + [True] * 2 and frame.ps1_objid.iloc[0] == str(SDSS_OBJID0 + 5000) and pd.isna(frame.ps1_objid.iloc[5])
    assert set(meta["files"]) == {"truth", "panstarrs1_trd", "desi_legacy_trd"} and all(len(v) == 64 for v in meta["files"].values())
    t = MM.bench_tables(frame)
    assert set(t) == {"inputs", "passes", "passes_common", "switches", "sensitivities", "by_program"}
    ps = t["passes"]
    cell = lambda g, c: ps[(ps.group == g) & (ps.cut == c)].iloc[0]  # noqa: E731
    assert (cell("QSO z>4.5", "ka").n, cell("QSO z>4.5", "ka").n_inputs, cell("QSO z>4.5", "ka").n_pass) == (2, 2, 2) and (cell("QSO 3.5<z<=4.5", "ka").n, cell("QSO 3.5<z<=4.5", "ka").n_pass) == (2, 1)
    assert (cell("GALAXY", "ka").n, cell("GALAXY", "ka").n_inputs, cell("GALAXY", "ka").n_pass) == (1, 0, 0) and (cell("QSO z<=3.5", "da").n_pass, cell("QSO z missing", "ka").n_pass) == (1, 0)
    bp = t["by_program"]
    sel = lambda pr, g: bp[(bp.desi_program == pr) & (bp.group == g) & (bp.cut == "ka")].iloc[0]  # noqa: E731
    assert (sel("dark", "QSO z<=3.5").n_pass, sel("bright", "QSO z>4.5").n_pass, sel("bright", "QSO 3.5<z<=4.5").n_pass, sel("missing", "GALAXY").n_inputs) == (1, 1, 0, 0)
    assert not any("complet" in c.lower() for tab in t.values() for c in tab.columns)  # the pass share is never called a completeness


def test_load_desi_fusion_reads_numeric_ids_and_numeric_programs_as_text(tmp_path):
    d = _make_desi(tmp_path)
    feats = d / "catalog_features"
    num = lambda col: col.str.replace("DESI", "").astype(int) + 1  # noqa: E731  DESI000000 -> 1
    t = pd.read_csv(d / "truth.csv")
    t["benchmark_id"] = num(t.benchmark_id)
    t["desi_program"] = t.desi_program.map({"dark": 1, "bright": 2})  # numbers (and a missing one): read as float
    t.to_csv(d / "truth.csv", index=False)
    for name in ("panstarrs1_trd.csv.gz", "desi_legacy_trd.csv.gz"):
        f = pd.read_csv(feats / name)
        f["benchmark_id"] = num(f.benchmark_id)
        f.to_csv(feats / name, index=False)
    frame, meta = MM.load_desi_fusion(d / "truth.csv", feats)
    assert frame.benchmark_id.tolist() == [str(i) for i in range(1, 9)] and meta["n_with_ps1_row"] == 7  # numeric ids match the feature files' ids as text
    assert all(isinstance(v, str) for v in frame.desi_program) and frame.desi_program.tolist() == ["1.0", "1.0", "2.0", "2.0", "2.0", "missing", "1.0", "1.0"]


def test_load_desi_fusion_reads_only_desi_fusion_paths(tmp_path):
    for bad in ("desi_external", "confirmation", "pn_truth", "deep_cosmos"):  # the closed data: refused before anything is opened (the paths do not exist)
        with pytest.raises(MM.Forbidden):
            MM.load_desi_fusion(Path("/x/desi_fusion") / bad / "truth.csv", Path("/x/desi_fusion/catalog_features"))
        with pytest.raises(MM.Forbidden):
            MM.load_desi_fusion(Path("/x/desi_fusion/truth.csv"), Path("/x") / bad / "catalog_features")
    with pytest.raises(MM.Forbidden, match="desi_fusion"):  # a table that is not desi_fusion (even an allowed one) is not read by this function
        MM.load_desi_fusion(Path("/x/truth_data/ground_truth.csv"), Path("/x/desi_fusion/catalog_features"))
    with pytest.raises(MM.Forbidden, match="desi_fusion"):
        MM.load_desi_fusion(Path("/x/desi_fusion/truth.csv"), Path("/x/catalog_features"))
    MM.require_desi_fusion("/x/DESI_FUSION/truth.csv")  # the name is compared without case, like the closed names


def test_load_desi_fusion_stops_on_a_duplicated_id_a_missing_program_column_and_a_disagreeing_class(tmp_path):
    d = _make_desi(tmp_path)
    t = pd.read_csv(d / "truth.csv")
    t.drop(columns=["desi_program"]).to_csv(d / "truth.csv", index=False)
    with pytest.raises(ValueError, match="desi_program"):
        MM.load_desi_fusion(d / "truth.csv", d / "catalog_features")
    pd.concat([t, t.iloc[[0]]]).to_csv(d / "truth.csv", index=False)
    with pytest.raises(ValueError, match="not unique"):
        MM.load_desi_fusion(d / "truth.csv", d / "catalog_features")
    t.to_csv(d / "truth.csv", index=False)
    ps1 = pd.read_csv(d / "catalog_features" / "panstarrs1_trd.csv.gz")
    ps1.loc[0, "truth_class"] = "WD"
    ps1.to_csv(d / "catalog_features" / "panstarrs1_trd.csv.gz", index=False)
    with pytest.raises(ValueError, match="truth_class"):
        MM.load_desi_fusion(d / "truth.csv", d / "catalog_features")


def _bench_args(tmp_path, desi=None, out="out"):
    import argparse

    return argparse.Namespace(truth=str(tmp_path / "ground_truth.csv"), features=str(tmp_path / "catalog_features"), out=str(tmp_path / out), desi_fusion=desi)


def test_cmd_bench_writes_the_desi_tables_apart_and_only_the_number_of_shared_objects(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    train = [i for i, sp in enumerate(split_of) if sp == "train"]
    test = [i for i, sp in enumerate(split_of) if sp == "test"]
    shared = [SDSS_OBJID0 + train[0], SDSS_OBJID0 + train[1], SDSS_OBJID0 + test[0], None, None, None, None, SDSS_OBJID0 + train[0]]  # two train objects, one TEST object (not loaded: not counted), one train object twice
    d = _make_desi(tmp_path, shared_ids=shared)
    assert MM.cmd_bench(_bench_args(tmp_path, desi=str(d))) == 0
    out = tmp_path / "out"
    assert sorted(f.name for f in out.iterdir()) == ["bench_inputs.csv", "bench_meta.json", "bench_passes.csv", "bench_passes_common.csv", "bench_sensitivities.csv", "bench_switches.csv", "desi_fusion", "run_info.json"]
    dd = out / "desi_fusion"
    assert sorted(f.name for f in dd.iterdir()) == ["DESCRIPTIVE_NOTE.txt", "bench_by_program.csv", "bench_inputs.csv", "bench_meta.json", "bench_passes.csv", "bench_passes_common.csv", "bench_sensitivities.csv", "bench_switches.csv", "overlap.json"]
    assert json.loads((dd / "overlap.json").read_text())["n_objects_in_both_samples"] == 2 and set(json.loads((dd / "overlap.json").read_text())) == {"n_objects_in_both_samples", "key"}
    sd, dp = pd.read_csv(out / "bench_passes.csv"), pd.read_csv(dd / "bench_passes.csv")
    assert set(sd.group) <= {"QSO z<=3.5", "QSO z>3.5", "QSO z missing", "STAR", "GALAXY"} and "QSO z>4.5" in set(dp.group) and "QSO z>4.5" not in set(sd.group)  # the two tables are not pooled
    assert pd.read_csv(dd / "bench_inputs.csv").n_train.sum() == 8 and pd.read_csv(out / "bench_inputs.csv").n_train.sum() == len(train)
    note = (dd / "DESCRIPTIVE_NOTE.txt").read_text()
    assert "descriptive only" in note and "not a completeness" in note and "stratified" in note and "not confirmed" in note and "desi_external is not opened" in note
    info = json.loads((out / "run_info.json").read_text())
    assert info["extra"]["n_desi_fusion"] == 8 and any("truth.csv" in str(x) for x in info["inputs"]) and any("desi_fusion" in str(x) for x in info["inputs"])
    tables = [pd.read_csv(f) for f in sorted(out.glob("bench_*.csv"))] + [pd.read_csv(f) for f in sorted(dd.glob("bench_*.csv"))]
    assert not any("complet" in c.lower() for t in tables for c in t.columns)


def test_cmd_bench_without_the_flag_does_not_read_desi_fusion(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    assert MM.cmd_bench(_bench_args(tmp_path)) == 0
    out = tmp_path / "out"
    assert not (out / "desi_fusion").exists() and sorted(f.name for f in out.glob("bench_*.csv")) == ["bench_inputs.csv", "bench_passes.csv", "bench_passes_common.csv", "bench_sensitivities.csv", "bench_switches.csv"]
    assert "n_desi_fusion" not in json.loads((out / "run_info.json").read_text())["extra"]


def test_cmd_bench_refuses_a_closed_desi_directory(tmp_path):
    gt, ps1, ls, split_of, feats = _make_bench(tmp_path)
    ext = tmp_path / "desi_external"
    with pytest.raises(MM.Forbidden):
        MM.cmd_bench(_bench_args(tmp_path, desi=str(ext)))
    other = tmp_path / "some_other_table"
    with pytest.raises(MM.Forbidden, match="desi_fusion"):
        MM.cmd_bench(_bench_args(tmp_path, desi=str(other)))


def test_resolve_centre_exclude_never_goes_below_the_default_of_a_set():
    r = MM.resolve_centre_exclude
    assert r("lowlat_cal", None) == 1.0 and r("lowlat_cal", 1.0) == 1.0 and r("lowlat_cal", 2.0) == 2.0 and r("rless_third", None) == 0.0 and r("rless_third", 0.0) == 0.0 and r("rless_third", 1.5) == 1.5
    for bad in (0.0, 0.5, 0.999999, -1.0):
        with pytest.raises(MM.Refused, match="below the default"):
            r("lowlat_cal", bad)
    with pytest.raises(MM.Refused):
        r("rless_third", -0.1)
    assert issubclass(MM.Refused, RuntimeError) and not issubclass(MM.Refused, MM.Forbidden)


def test_cmd_fire_stops_before_anything_else_on_lowlat_cal_with_a_radius_below_one_arcsec():
    import argparse

    for bad in (0.0, 0.5):
        a = argparse.Namespace(set="lowlat_cal", centre_exclude_arcsec=bad)  # nothing else is needed: the radius is checked first (no network namespace, no files)
        with pytest.raises(MM.Refused):
            MM.cmd_fire(a)


def test_the_argument_parser_documents_the_default_radius_and_the_desi_flag(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["n9_measure.py", "fire", "--help"])
    with pytest.raises(SystemExit):
        MM.main()
    text = " ".join(capsys.readouterr().out.split())
    assert "default: 1 for lowlat_cal, 0 for rless_third" in text and "below the default is refused" in text
    monkeypatch.setattr(sys, "argv", ["n9_measure.py", "bench", "--help"])
    with pytest.raises(SystemExit):
        MM.main()
    assert "desi_external is refused" in " ".join(capsys.readouterr().out.split())


def _measure_cone_setup(tmp_path, monkeypatch, omit):
    """The cone of ``test_measure_cone_links...`` (three rows, the third 1 arcsec from the centre) with a fake stage 1 that leaves the rows of ``omit`` out of its table."""
    import n1_chance_match as NC

    ps1 = pd.concat([_row_from_colours(1.3, 0.05, 0.0)] * 3, ignore_index=True)
    ids = ["123456789012345671", "123456789012345672", "123456789012345673"]
    ps1.insert(0, "dec", [20.1, 20.2, 20.0 + 1.0 / 3600.0])
    ps1.insert(0, "ra", [10.1, 10.2, 10.0])
    ps1.insert(0, "objID", ids)
    ps1.insert(0, "catalog_object_id", ids)
    raw = tmp_path / "cone1" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    ps1.to_csv(raw / "panstarrs1_a.csv", index=False)
    (raw / "search.json").write_text(json.dumps(dict(ra=10.0, dec=20.0, radius_arcmin=4.0)))

    def fake_stage1(v2_root, raw_dir, out_dir, cap_file):
        Path(out_dir).mkdir(parents=True)
        pd.DataFrame([(f"O{k}", MM.PS1_LABEL, i) for k, i in enumerate(ids) if k not in omit], columns=["object_id", "catalog", "catalog_object_id"]).to_csv(Path(out_dir) / "source_association.csv", index=False)
        return 0.5

    monkeypatch.setattr(NC, "run_stage1", fake_stage1)
    return dict(set="rless_third", name="tA_x", ra=10.0, dec=20.0, radius=4.0, raw=str(tmp_path / "cone1"), scratch=str(tmp_path / "scr"), v2=str(V2))


def test_measure_cone_counts_the_rows_without_a_stage1_group_among_the_counted_rows_only(tmp_path, monkeypatch):
    job = _measure_cone_setup(tmp_path, monkeypatch, omit={1})
    c = MM.measure_cone(job)["cone"]
    assert (c["n_ps1_not_in_assoc"], c["n_ps1_not_in_assoc_counted"], c["n_centre_excluded"]) == (1, 1, 0)
    c = MM.measure_cone({**job, "centre_arcsec": 2.0})["cone"]  # the row 1 arcsec from the centre is left out; the row without a group is still counted
    assert (c["n_ps1_not_in_assoc"], c["n_ps1_not_in_assoc_counted"], c["n_centre_excluded"]) == (1, 1, 1)
    job2 = _measure_cone_setup(tmp_path, monkeypatch, omit={2})  # the row that has no group IS the centre row: total 1, counted 0
    c = MM.measure_cone({**job2, "centre_arcsec": 2.0})["cone"]
    assert (c["n_ps1_not_in_assoc"], c["n_ps1_not_in_assoc_counted"], c["n_centre_excluded"]) == (1, 0, 1)
    c = MM.measure_cone(job2)["cone"]  # no exclusion: it is counted
    assert (c["n_ps1_not_in_assoc"], c["n_ps1_not_in_assoc_counted"], c["n_centre_excluded"]) == (1, 1, 0)


def test_count_table_has_the_per_scope_count_of_rows_without_a_stage1_group():
    cones = pd.DataFrame(dict(cone=["tA_1", "tA_2", "tB_1"], arm=["arm A", "arm A", "arm B"], n_ps1_rows=[10, 20, 5], has_ls_rows=[True, True, True], n_centre_excluded=[0, 0, 0], n_ps1_not_in_assoc_counted=[2, 3, 7]))
    obj = _objects([("tA_1", (True, True, True, True), True), ("tB_1", (False, False, False, False), False)])
    t = MM.count_table(obj, cones, "rless_third")
    fc, e = t["fire_counts"], t["fire_ebv"]
    assert set(fc[fc.scope == "arm A"].n_ps1_not_in_assoc) == {5} and set(fc[fc.scope == "arm B"].n_ps1_not_in_assoc) == {7}  # summed over the cones of the scope, on every row of the scope
    assert e.set_index("scope").n_ps1_not_in_assoc.to_dict() == {"arm A": 5, "arm B": 7}
    cones2 = pd.DataFrame(dict(cone=["a", "b", "c"], arm=["all cones"] * 3, n_ps1_rows=[10, 20, 5], has_ls_rows=[True, False, False], n_centre_excluded=[1, 0, 1], n_ps1_not_in_assoc_counted=[1, 4, 0]))
    obj2 = _objects([("a", (True, True, True, True), True), ("b", (True, True, False, False), False), ("c", (False, False, False, False), False)])
    fc2 = MM.count_table(obj2, cones2, "lowlat_cal")["fire_counts"]
    by = fc2.groupby("scope").n_ps1_not_in_assoc.agg(lambda x: sorted(set(x))).to_dict()
    assert by == {"all cones": [5], "cones with LS rows (1/3 원뿔)": [1], "cones without LS rows (2/3 원뿔)": [4]}  # the 'da' row of 'all cones' (not evaluated) carries it too
    old = cones.drop(columns=["n_ps1_not_in_assoc_counted"])  # a result folder of an earlier tool version has no such column: NaN, not a stop
    assert MM.count_table(obj, old, "rless_third")["fire_counts"].n_ps1_not_in_assoc.isna().all()

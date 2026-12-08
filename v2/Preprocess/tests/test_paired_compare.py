"""The measures of the Gaia DR3 / DR4 paired comparison on synthetic data (3.0.0): the numbers of the adoption decision must be right before a real DR4 row is read.  Offline."""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = _load(V2 / "benchmark" / "gaia_dr4" / "paired_compare.py", "t_paired_compare")


# ------------------------------------------------------------------ helpers
def _truth_probs(fields=("deep_cosmos_1", "deep_cosmos_2", "deep_cosmos_3", "deep_cosmos_4"), per=50, wrong=()):
    """Truth-matched objects: ``per`` per field, truth cycling STAR / GALAXY / QSO, ``ours`` right except at the (field, index) in ``wrong``."""
    rows = []
    for f in fields:
        for i in range(per):
            t = ("STAR", "GALAXY", "QSO")[i % 3]
            ours = t if (f, i) not in wrong else {"STAR": "GALAXY", "GALAXY": "QSO", "QSO": "GALAXY"}[t]
            rows.append({"field": f, "t_ra": 150.0 + 0.001 * i, "t_dec": 2.0 + 0.01 * int(f.rsplit("_", 1)[1]), "t_truth": t, "ours": ours, "object_id": f"{f}-{i}"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------- the locked numbers
def test_the_locked_thresholds_are_the_ones_of_the_readiness_protocol():
    doc = (V2 / "GAIA_DR4_READINESS_2026-11-25.md").read_text()
    section = doc[doc.index("### (다) 채택 기준") : doc.index("### (라)")]
    for text in ("−0.10 %p", "−0.5 %p", "0.98", "−5 %", "−0.2 %p", "1 %p", "20 %", "5 %"):
        assert text in section, text
    assert P.LOCK == {
        "acc_ci_lower_pp": -0.10,
        "acc_group_pp": -0.5,
        "hc_purity_lower84": 0.98,
        "hc_count_ratio": 0.95,
        "ab_acc_pp": -0.2,
        "ab_qso_recall_pp": -1.0,
        "axis_loss": 0.05,
        "axis_min_labels": 30,
        "time_ratio": 1.20,
    }


def test_the_split_is_the_parity_rule_of_the_deep_cosmos_study():
    import faint_qso_candidates as FQC

    for f in ("deep_cosmos_1", "deep_cosmos_2", "deep_cosmos_17", "deep_cosmos_26"):
        assert P.split_of(f) == FQC.split_of(f)
    assert [P.split_of(f) for f in ("deep_cosmos_1", "deep_cosmos_2")] == ["cal", "test"]


# ----------------------------------------------------------------- arm B
def _gaia(ids, release="DR4"):
    return pd.DataFrame({"source_id": ids, "gaia_release": release, "ra": 150.0, "dec": 2.0, "gaia_base_query_status": "tap"})


def test_arm_b_is_arm_a_plus_the_rows_outside_gaia_source_marked_apart():
    b = P.build_arm_b(_gaia([5, 1, 3]), _gaia([4, 2]))
    assert list(b.source_id) == [1, 2, 3, 4, 5]
    assert dict(zip(b.source_id, b.gaia_arm_b_extra)) == {1: 0, 2: 1, 3: 0, 4: 1, 5: 0}
    assert list(P.build_arm_b(_gaia([1]), pd.DataFrame()).gaia_arm_b_extra) == [0]


def test_arm_b_refuses_a_mixture_of_releases_and_rows_that_are_in_both():
    with pytest.raises(ValueError, match="DR4 rows only"):
        P.build_arm_b(_gaia([1]), _gaia([2], "DR3"))
    with pytest.raises(ValueError, match="also in gaia_source"):
        P.build_arm_b(_gaia([1, 2]), _gaia([2, 3]))


# ----------------------------------------------------------- variant folders
def _stored(tmp_path, region="deep_cosmos_1", tag="ra1_dec2_r6arcmin"):
    raw = tmp_path / "deep" / region / "raw" / tag
    raw.mkdir(parents=True)
    (raw / f"gaia_dr3_{tag}.csv").write_text("source_id,gaia_release\n9,DR3\n")
    (raw / f"allwise_{tag}.csv").write_text("a,b\n1,2\n")
    pair = tmp_path / "pair" / region
    for rel, ids in (("dr3", [9, 8]), ("dr4", [1, 2])):
        (pair / rel).mkdir(parents=True)
        _gaia(ids, rel.upper()).to_csv(pair / rel / f"gaia_dr3_{tag}.csv", index=False)
    _gaia([3], "DR4").assign(gaia_arm_b_extra=1).to_csv(pair / "dr4" / f"extras_b_rows_{tag}.csv", index=False)
    pd.DataFrame({"source_id": [1, 2, 9], "cstar_udf_dr4arg": [0.25, -0.5, 7.0], "cstar_udf_dr3arg": [0.1, -0.6, 7.0]}).to_csv(pair / "dr4" / f"extras_cstar_udf_{tag}.csv", index=False)
    return tmp_path / "deep", tmp_path / "pair", region, tag


def test_a_variant_folder_links_every_stored_file_and_replaces_only_the_gaia_one(tmp_path):
    deep, pair, region, tag = _stored(tmp_path)
    stored_gaia = deep / region / "raw" / tag / f"gaia_dr3_{tag}.csv"
    before = stored_gaia.read_bytes()
    for variant, ids in (("base", [8, 9]), ("dr4a", [1, 2]), ("dr4b", [1, 2, 3])):
        d = P.make_variant_raw(deep, pair, region, variant)
        assert d == P.variant_raw_dir(deep, region, variant)
        assert (d / f"allwise_{tag}.csv").is_symlink() and (d / f"allwise_{tag}.csv").read_text() == "a,b\n1,2\n"
        assert not (d / f"gaia_dr3_{tag}.csv").is_symlink()
        assert sorted(pd.read_csv(d / f"gaia_dr3_{tag}.csv").source_id) == ids
    assert stored_gaia.read_bytes() == before  # the stored collection is never written
    assert P.make_variant_raw(deep, pair, region, "dr3stored") == deep / region / "raw" / tag


def test_the_arm_b_file_marks_the_added_rows_and_a_second_run_changes_nothing(tmp_path):
    deep, pair, region, tag = _stored(tmp_path)
    d = P.make_variant_raw(deep, pair, region, "dr4b")
    t = pd.read_csv(d / f"gaia_dr3_{tag}.csv")
    assert dict(zip(t.source_id, t.gaia_arm_b_extra)) == {1: 0, 2: 0, 3: 1}
    first = (d / f"gaia_dr3_{tag}.csv").read_bytes()
    P.make_variant_raw(deep, pair, region, "dr4b")
    assert (d / f"gaia_dr3_{tag}.csv").read_bytes() == first
    with pytest.raises(ValueError):
        P.make_variant_raw(deep, pair, region, "nope")


def test_the_dr4_variants_carry_the_archive_c_star_from_the_probe_file_and_dr3_variants_do_not(tmp_path):
    deep, pair, region, tag = _stored(tmp_path)
    col = P.CSTAR_COLUMN
    a = pd.read_csv(P.make_variant_raw(deep, pair, region, "dr4a") / f"gaia_dr3_{tag}.csv")
    assert dict(zip(a.source_id, a[col])) == {1: 0.25, 2: -0.5}  # the DR4-argument value, matched by source_id (9 is not in the cone)
    b = pd.read_csv(P.make_variant_raw(deep, pair, region, "dr4b") / f"gaia_dr3_{tag}.csv")
    got = dict(zip(b.source_id, b[col]))
    assert got[1] == 0.25 and got[2] == -0.5 and np.isnan(got[3])  # an arm-B row the probe never listed is "not measured", not 0
    for variant in ("base", "dr3stored"):
        d = P.make_variant_raw(deep, pair, region, variant)
        gaia = pd.read_csv(next(d.glob("gaia_dr3_*.csv")))
        assert col not in gaia.columns  # the DR3 files stay byte-identical to what the DR3 path always read


def test_c_star_merge_leaves_a_file_that_already_has_the_column_and_refuses_dr3_rows():
    have = _gaia([1, 2]).assign(**{P.CSTAR_COLUMN: [0.3, 0.4]})
    udf = pd.DataFrame({"source_id": [1, 2], "cstar_udf_dr4arg": [9.0, 9.0]})
    assert list(P.merge_cstar_udf(have, udf)[P.CSTAR_COLUMN]) == [0.3, 0.4]  # the collector's own value wins over the probe
    none = P.merge_cstar_udf(_gaia([1]), None)
    assert np.isnan(none[P.CSTAR_COLUMN].iloc[0]) and none.gaia_cstar_query_status.iloc[0] == "absent"
    with pytest.raises(ValueError, match="DR4 rows only"):
        P.merge_cstar_udf(_gaia([1], "DR3"), udf)


# ------------------------------------------------------------- item 1: accuracy
def test_identical_variants_have_zero_difference_and_a_p_of_one():
    a = _truth_probs()
    t = P.paired_accuracy(a, a.copy(), nboot=200).set_index("split")
    assert (t.diff_pp == 0).all() and (t.fixed == 0).all() and (t.mcnemar_p == 1.0).all()
    assert list(t.n) == [100, 100, 200] and t.loc["all", "n_fields"] == 4  # cal = fields 1, 3; test = fields 2, 4


def test_fixed_and_broken_objects_move_the_difference_and_the_exact_mcnemar():
    a = _truth_probs(wrong={("deep_cosmos_1", 0), ("deep_cosmos_2", 1)})
    b = _truth_probs(wrong={("deep_cosmos_3", 4), ("deep_cosmos_3", 5), ("deep_cosmos_4", 7), ("deep_cosmos_4", 8), ("deep_cosmos_4", 9), ("deep_cosmos_2", 1)})
    t = P.paired_accuracy(a, b, nboot=500).set_index("split")
    assert (t.loc["all", "fixed"], t.loc["all", "broken"]) == (1, 5)  # (1, 0) is fixed; (3, 4), (3, 5), (4, 7), (4, 8), (4, 9) are broken
    assert t.loc["all", "diff_pp"] == pytest.approx(-100 * 4 / 200)
    assert t.loc["cal", "fixed"] == 1 and t.loc["cal", "broken"] == 2 and t.loc["test", "broken"] == 3
    from scipy.stats import binomtest

    assert t.loc["all", "mcnemar_p"] == pytest.approx(binomtest(1, 6, 0.5).pvalue, abs=1e-5)
    assert t.loc["all", "ci_lo_pp"] <= t.loc["all", "diff_pp"] <= t.loc["all", "ci_hi_pp"]


def test_the_bootstrap_is_reproducible_and_draws_whole_fields():
    a = _truth_probs(wrong={("deep_cosmos_1", 0)})
    b = _truth_probs(wrong={("deep_cosmos_2", 0), ("deep_cosmos_2", 1)})
    x = P.paired_accuracy(a, b, nboot=300)
    y = P.paired_accuracy(a, b, nboot=300)
    assert x.equals(y)
    # a difference that sits in one field of four: some redraws omit it (lower end 0 or higher), some repeat it
    r = x.set_index("split").loc["all"]
    assert r.ci_lo_pp < r.diff_pp < r.ci_hi_pp or r.ci_lo_pp == r.ci_hi_pp == 0


def test_only_the_objects_both_variants_matched_are_compared():
    a = _truth_probs()
    b = a[a.object_id != "deep_cosmos_1-0"]
    assert P.paired_accuracy(a, b, nboot=50).set_index("split").loc["all", "n"] == 199


def test_qso_recall_is_taken_over_the_truth_qsos_both_matched():
    a = _truth_probs()
    broken = {(f, i) for f in ("deep_cosmos_1", "deep_cosmos_2") for i in range(2, 50, 3)}  # every QSO of two fields
    r = P.paired_recall(a, _truth_probs(wrong=broken))
    assert r["n"] == 4 * 16 and r["recall_a"] == 100.0 and r["recall_b"] == 50.0 and r["diff_pp"] == -50.0
    assert np.isnan(P.paired_recall(a[a.t_truth != "QSO"], a[a.t_truth != "QSO"])["recall_a"])


# --------------------------------------------------- item 3: decisive motion
def _item(rule, value, rel=0.9, assoc=0.9, **extra):
    return {"rule_id": rule, "value": value, "reliability": rel, "association_reliability": assoc, **extra}


def test_the_decisive_rule_is_the_pipelines_own_function():
    ev = pd.Series(
        [
            json.dumps([_item("AST-GAL-002", 12.0, cstar_sigma=0.1)]),  # point-like proper motion, 12 sigma: decisive
            json.dumps([_item("AST-GAL-002", 12.0, cstar_sigma=9.0)]),  # not point-like: a proper motion is never decisive
            json.dumps([_item("AST-GAL-001", 16.0, cstar_sigma=9.0)]),  # not point-like parallax needs 15 sigma
            json.dumps([_item("AST-GAL-001", 12.0, cstar_sigma=9.0)]),
            json.dumps([_item("AST-GAL-002", 12.0, rel=0.5)]),  # poor astrometric solution
            json.dumps([_item("AST-GAL-002", 9.0)]),
            "[]",
            None,
        ]
    )
    assert list(P.decisive_flags(ev)) == [True, False, True, False, False, False, False, False]


def test_false_triggers_count_the_fired_objects_that_are_not_stars():
    t = pd.Series(["STAR", "GALAXY", "QSO", "GALAXY", "STAR"])
    f = pd.Series([True, True, True, False, False])
    assert P.false_triggers(t, f) == {"fired": 3, "false": 2, "fired_star": 1}


# -------------------------------------------------------------- item 4: axes
def _axis_frames(n=60, lose=0):
    a = pd.DataFrame({"physical_class": ["WD"] * n, "compact_class": [None] * n, "subclass_code": ["K3V"] * n, "variability_class": ["UNKNOWN"] * n, "extragalactic_class": ["AGN"] * 5 + [None] * (n - 5)})
    b = a.copy()
    b.loc[: lose - 1, "physical_class"] = None if lose else "WD"
    return a, b


def test_an_axis_that_loses_more_than_five_percent_of_its_dr3_labels_is_over_the_limit():
    a, b = _axis_frames(60, lose=4)  # 4 / 60 = 6.7 %
    t = P.axis_changes(a, b).set_index(["axis", "label"])
    r = t.loc[("physical", "ALL")]
    assert (r.n_a, r.lost, r.to_null, r.judged, r.over_limit) == (60, 4, 4, True, True)
    assert not P.axis_changes(*_axis_frames(60, lose=3)).set_index(["axis", "label"]).loc[("physical", "ALL")].over_limit  # 5.0 % exactly is not over


def test_the_spectral_letter_is_the_mk_letter_and_unknown_is_no_label():
    a, b = _axis_frames(60)
    t = P.axis_changes(a, b).set_index(["axis", "label"])
    assert t.loc[("spectral_letter", "K"), "n_a"] == 60
    assert ("variability", "UNKNOWN") not in t.index and t.loc[("variability", "ALL"), "n_a"] == 0
    b2 = b.assign(subclass_code=["M0V"] * 60)  # K -> M: the DR3 letter is lost
    assert P.axis_changes(a, b2).set_index(["axis", "label"]).loc[("spectral_letter", "K"), "lost"] == 60


def test_missing_sub_class_codes_are_no_spectral_letter_and_do_not_crash_the_axis_count():
    """A real ``classified_objects.csv`` has empty ``subclass_code`` cells (NaN once read): they are no label, not an error."""
    a, b = _axis_frames(60)
    a["subclass_code"] = ["K3V"] * 30 + [np.nan] * 30
    b["subclass_code"] = ["K3V"] * 30 + ["STAR:?"] * 30  # a code that is not an MK type is no spectral letter either
    t = P.axis_changes(a, b).set_index(["axis", "label"])
    assert t.loc[("spectral_letter", "K"), "n_a"] == 30 and t.loc[("spectral_letter", "K"), "lost"] == 0 and t.loc[("spectral_letter", "ALL"), "gained"] == 0


def test_a_small_axis_is_counted_and_not_judged_and_a_missing_column_is_not_zero():
    a, b = _axis_frames(60)
    t = P.axis_changes(a, b).set_index(["axis", "label"])
    assert t.loc[("extragalactic", "AGN"), "n_a"] == 5 and not t.loc[("extragalactic", "AGN"), "judged"]
    t2 = P.axis_changes(a.drop(columns="physical_class"), b.drop(columns="physical_class")).set_index(["axis", "label"])
    assert t2.loc[("physical", "ALL"), "note"] == "column absent" and not t2.loc[("physical", "ALL"), "judged"]
    g = P.axis_changes(a.assign(compact_class=None), b.assign(compact_class=["HOT_SDB"] * 60)).set_index(["axis", "label"])
    assert g.loc[("compact", "ALL"), "gained"] == 60


# ---------------------------------------------------------- object pairing
def test_objects_are_paired_by_ls_id_then_objid_then_the_mutual_nearest_neighbour():
    a = pd.DataFrame({"ra": [10.0, 10.001, 10.002, 10.003], "dec": [0.0] * 4, "ls_x__ls_id": [1, 2, None, None], "ps1__objid": [None, None, 7, None]})
    b = pd.DataFrame({"ra": [10.0, 10.002, 10.001, 10.0031, 10.01], "dec": [0.0] * 5, "ls_x__ls_id": [2, 1, None, None, None], "ps1__objid": [None, None, 7, None, None]})
    p = P.pair_objects(a, b)
    assert sorted(map(tuple, p.to_numpy())) == [(0, 1), (1, 0), (2, 2), (3, 3)]  # ls_id 1 <-> 1, 2 <-> 2; objid 7; the last by position (0.0001 deg = 0.36")
    assert len(p) == len(set(p.ia)) == len(set(p.ib))


def test_a_duplicated_identity_is_not_used_and_a_distant_object_stays_unpaired():
    a = pd.DataFrame({"ra": [10.0, 11.0], "dec": [0.0, 0.0], "k__ls_id": [5, 5]})
    b = pd.DataFrame({"ra": [10.0, 12.0], "dec": [0.0, 0.0], "k__ls_id": [5, 6]})
    p = P.pair_objects(a, b)
    assert [tuple(r) for r in p.to_numpy()] == [(0, 0)]  # found by position, not by the repeated ls_id


def test_reading_only_the_needed_columns_gives_the_same_pairing_axes_and_nss_table_as_reading_every_column(tmp_path):
    """The first measurement attempt (ecd4d75) ran out of memory reading ~2,800 columns x 29 regions x 3 variants; item 4 now reads ``needed_columns`` only."""
    rng = np.random.default_rng(3)
    n = 60
    ra = 150.0 + 0.001 * np.arange(n)
    tags = ["", "binary (Gaia DR4 non-single-star solution)", "astrometric binary candidate"]

    def frame(shift, with_mark):
        d = {"ra": ra + shift, "dec": 2.0, "primary_class": "STAR", "subclass_code": ["K3V"] * n, "physical_class": ["WD"] * n, "subclass_tags": [tags[1] if with_mark and i % 5 == 0 else "" for i in range(n)],
             "subclass": ["" if i % 5 == 0 else "K" for i in range(n)], "desi_legacy_surveys_dr10__ls_id": np.arange(n), "sdss_dr18_photoobj__objid": np.arange(n) + 7}
        for k in range(40):  # unrelated columns that must not be read
            d[f"junk_{k}"] = rng.normal(size=n)
        return pd.DataFrame(d)

    pa, pb = tmp_path / "a.csv", tmp_path / "b.csv"
    frame(0.0, False).to_csv(pa, index=False)
    frame(0.0, True).to_csv(pb, index=False)
    full_a, full_b = pd.read_csv(pa, low_memory=False), pd.read_csv(pb, low_memory=False)
    part_a, part_b = P.read_classified(pa), P.read_classified(pb)
    assert not any(c.startswith("junk_") for c in part_a.columns) and "subclass_tags" in part_a.columns and "desi_legacy_surveys_dr10__ls_id" in part_a.columns
    pf, pp = P.pair_objects(full_a, full_b), P.pair_objects(part_a, part_b)
    assert pf.equals(pp) and len(pp) == n
    for tool in (P.axis_changes, P.nss_mark_changes):
        fa, fb = full_a.loc[pf.ia].reset_index(drop=True), full_b.loc[pf.ib].reset_index(drop=True)
        qa, qb = part_a.loc[pp.ia].reset_index(drop=True), part_b.loc[pp.ib].reset_index(drop=True)
        assert tool(fa, fb).equals(tool(qa, qb))
    wanted = set(P.NSS_COLUMNS) | set(P.AXES.values()) | set(P.PAIRING_COLUMNS)
    assert (wanted & set(full_a.columns)) <= set(part_a.columns)  # every column the item-4 tools name is read when the file has it


def test_the_gaia_partner_counts_separate_lost_gained_and_arm_b_partners_and_a_missing_column_is_not_zero():
    a = pd.DataFrame({"gaia_dr3__source_id": [1, 2, None, 4, None]})
    b = pd.DataFrame({"gaia_dr3__source_id": [1, None, 3, 4, None, 9], "gaia_dr3__gaia_arm_b_extra": [0, 0, 0, 0, 0, 1]})
    pairs = pd.DataFrame({"ia": [0, 1, 2, 3, 4], "ib": [0, 1, 2, 3, 4]})  # object 5 of b is unpaired (it is an extra row's object)
    c = P.partner_counts(a, b, pairs)
    assert (c["n_base"], c["n_variant"], c["base_partner"], c["variant_partner"]) == (5, 6, 3, 4)
    assert (c["partner_lost"], c["partner_gained"], c["arm_b_partner"]) == (1, 1, 1)
    d = P.partner_counts(a.drop(columns="gaia_dr3__source_id"), b, pairs)
    assert d["base_partner"] is None and d["partner_lost"] is None and d["n_base"] == 5


def test_the_item_five_sums_keep_the_arm_b_column_of_arm_b_and_leave_it_empty_for_arm_a(tmp_path, monkeypatch):
    deep, pair, regions = _mini_run(tmp_path, monkeypatch)
    for variant, flag in (("base", None), ("dr4a", None), ("dr4b", 1)):  # a dr4b run next to the base and dr4a ones
        if variant == "dr4b":
            for r in regions.itertuples():
                work = deep / "run_dr4b" / r.name
                work.mkdir(parents=True)
                for f in ("classified_objects.csv", "evidence.csv"):
                    (work / f).write_bytes((deep / "run_dr4a" / r.name / f).read_bytes())
                o = pd.read_csv(work / "classified_objects.csv")
                o["gaia_dr3__source_id"] = np.arange(len(o)) + 1
                o["gaia_dr3__gaia_arm_b_extra"] = [1 if i < 3 else 0 for i in range(len(o))]
                o.to_csv(work / "classified_objects.csv", index=False)
        elif variant == "base":
            for r in regions.itertuples():
                o = pd.read_csv(deep / "run_base" / r.name / "classified_objects.csv")
                o["gaia_dr3__source_id"] = np.arange(len(o)) + 1
                o.to_csv(deep / "run_base" / r.name / "classified_objects.csv", index=False)
        else:
            for r in regions.itertuples():
                o = pd.read_csv(deep / "run_dr4a" / r.name / "classified_objects.csv")
                o["gaia_dr3__source_id"] = np.arange(len(o)) + 1
                o.to_csv(deep / "run_dr4a" / r.name / "classified_objects.csv", index=False)
    out = tmp_path / "out5"
    import faint_qso_candidates as FQC

    monkeypatch.setattr(FQC, "high_confidence_effect", lambda b, a: pd.DataFrame({"split": ["all"], "truth_reading": ["cosmos2020"], "purity_a_lower84": [0.9815], "hc_b": [1000], "hc_a": [998]}))
    P.measure(deep, pair, regions, out, ["base", "dr4a", "dr4b"], inputs=())
    t = pd.read_csv(out / "item5_gaia_partners.csv").set_index("variant")
    assert t.loc["dr4b", "arm_b_partner"] == 6 and pd.isna(t.loc["dr4a", "arm_b_partner"])  # 3 arm-B partners in each of the two regions; arm A has none to count
    assert t.loc["dr4a", "variant_partner"] == 80 and t.loc["dr4a", "partner_lost"] == 0


# --------------------------------------------------------------- item 6: time
def _state(d3, d4, ok3=True, ok4=True):
    r = lambda s, n, ok: {"ok": ok, "last_attempt_seconds": s, "last_attempt_requests": n}  # noqa: E731
    return {"regions": {f"r{i}": {"DR3": r(*d3[i], ok3), "DR4": r(*d4[i], ok4)} for i in range(len(d3))}}


def test_the_time_ratio_is_the_median_of_the_kept_attempts_and_skips_unfinished_regions():
    s = _state([(10, 8), (20, 8), (30, 8)], [(12, 8), (20, 9), (60, 10)])
    t = P.time_ratio([s])
    assert t["regions"] == 3 and t["seconds_ratio_median"] == 1.2 and t["requests_ratio_median"] == pytest.approx(1.125)
    assert np.isnan(t["seconds_ratio_median_with_udf"]) and t["regions_with_udf"] == 0  # no probe recorded: nothing to add
    t2 = P.time_ratio([_state([(10, 8)], [(12, 8)], ok4=False)])
    assert t2["regions"] == 0 and t2["skipped"] == 1 and np.isnan(t2["seconds_ratio_median"])


def test_the_time_ratio_adds_the_c_star_probe_seconds_to_the_dr4_side_and_criterion_six_judges_that():
    s = _state([(10, 8), (20, 8), (30, 8)], [(11, 8), (22, 8), (33, 8)])
    for r, sec in zip(s["regions"].values(), (1.0, 2.0, 3.0)):
        r["extras"] = {"cstar_udf": {"ok": True, "seconds": sec}}
    s["regions"]["r1"]["extras"]["cstar_udf"] = {"ok": False, "seconds": 99.0}  # a failed probe is not counted
    t = P.time_ratio([s])
    assert t["regions_with_udf"] == 2 and t["seconds_ratio_median"] == pytest.approx(1.1)
    assert t["seconds_ratio_median_with_udf"] == pytest.approx(np.median([(11 + 1) / 10, (33 + 3) / 30]))  # 1.2 for both
    table = P.adoption(_acc(), _HC, {"false_dr3": 2, "false_dr4": 2}, _AX, {**_TIME, "seconds_ratio_median": 1.1, "seconds_ratio_median_with_udf": 1.25})
    assert _status(table)["6"] == "fail"  # 1.10 alone would pass: the judged number includes the product's own cost
    assert "1.25" in table[table.criterion.str.startswith("6")].value.iloc[0] and "alone 1.1" in table[table.criterion.str.startswith("6")].value.iloc[0]


# ------------------------------------------------------------ the adoption table
def _acc(all_ci_lo=-0.05, all_diff=0.0, cal=0.0, test=0.0, fixed=3, broken=3, p=1.0):
    return pd.DataFrame(
        [
            {"split": "cal", "n": 1, "n_fields": 1, "acc_a": 0, "acc_b": 0, "diff_pp": cal, "ci_lo_pp": 0, "ci_hi_pp": 0, "fixed": 0, "broken": 0, "mcnemar_p": 1.0},
            {"split": "test", "n": 1, "n_fields": 1, "acc_a": 0, "acc_b": 0, "diff_pp": test, "ci_lo_pp": 0, "ci_hi_pp": 0, "fixed": 0, "broken": 0, "mcnemar_p": 1.0},
            {"split": "all", "n": 2, "n_fields": 2, "acc_a": 0, "acc_b": 0, "diff_pp": all_diff, "ci_lo_pp": all_ci_lo, "ci_hi_pp": 0.05, "fixed": fixed, "broken": broken, "mcnemar_p": p},
        ]
    )


_AX = pd.DataFrame({"axis": ["physical"], "label": ["ALL"], "judged": [True], "over_limit": [False], "lost_share": [0.01]})
_HC = {"purity_lower84": 0.9818, "hc_count_dr3": 1000, "hc_count_dr4": 990}
_TIME = {"seconds_ratio_median": 1.1, "requests_ratio_median": 1.0, "regions": 29, "skipped": 0}


def _status(t):
    return {r.criterion.split()[0]: r.status for r in t.itertuples()}


def test_all_six_criteria_pass_on_numbers_inside_the_locks_and_criterion_three_waits_for_phase_two():
    t = P.adoption(_acc(), _HC, {"false_dr3": 2, "false_dr4": 2}, _AX, _TIME)
    assert _status(t) == {"1": "pass", "2": "pass", "3": "pending", "4": "pass", "5": "pass", "6": "pass"}
    assert "pending" in t.attrs["gate_1_3"]
    t = P.adoption(_acc(), _HC, {"false_dr3": 2, "false_dr4": 2}, _AX, _TIME, ab={"acc_diff_pp": -0.1, "qso_recall_diff_pp": -0.5})
    assert _status(t)["3"] == "pass" and "approval" in t.attrs["gate_1_3"]  # a default switch is the user's decision


@pytest.mark.parametrize(
    "kw, key",
    [
        (dict(all_ci_lo=-0.11), "1"),  # interval lower end below -0.10
        (dict(cal=-0.6), "1"),  # a group worse than -0.5
        (dict(fixed=0, broken=9, p=0.004), "1"),  # significantly more broken than fixed
    ],
)
def test_criterion_one_fails_on_each_of_its_three_conditions(kw, key):
    assert _status(P.adoption(_acc(**kw), _HC, None, _AX, _TIME))[key] == "fail"


def test_a_failed_criterion_one_to_three_keeps_dr3_as_the_default():
    t = P.adoption(_acc(all_ci_lo=-0.2), _HC, None, _AX, _TIME)
    assert t.attrs["gate_1_3"] == "DR3 stays the default"
    t = P.adoption(_acc(), {**_HC, "purity_lower84": 0.9799}, None, _AX, _TIME)
    assert _status(t)["2"] == "fail" and t.attrs["gate_1_3"] == "DR3 stays the default"
    t = P.adoption(_acc(), {**_HC, "hc_count_dr4": 940}, None, _AX, _TIME)  # -6 %
    assert _status(t)["2"] == "fail"
    t = P.adoption(_acc(), _HC, None, _AX, _TIME, ab={"acc_diff_pp": -0.3, "qso_recall_diff_pp": 0.0})
    assert _status(t)["3"] == "fail"
    t = P.adoption(_acc(), _HC, None, _AX, _TIME, ab={"acc_diff_pp": 0.0, "qso_recall_diff_pp": -1.5})
    assert _status(t)["3"] == "fail"


def test_criteria_four_to_six_fail_without_deciding_the_default():
    ax = pd.DataFrame({"axis": ["physical", "compact"], "label": ["WD", "HOT_SDB"], "judged": [True, True], "over_limit": [True, True], "lost_share": [0.2, 0.3]})
    t = P.adoption(_acc(), _HC, {"false_dr3": 1, "false_dr4": 3}, ax, {**_TIME, "seconds_ratio_median": 1.25})
    assert (_status(t)["4"], _status(t)["5"], _status(t)["6"]) == ("fail", "fail", "fail")
    assert "approval" not in t.attrs["gate_1_3"] and t.attrs["gate_1_3"] != "DR3 stays the default"  # 1-3 untouched: (4)-(6) mean "fix the cause and repeat"
    # an axis explained by a DR4 column that does not exist is shown, and does not fail
    t = P.adoption(_acc(), _HC, None, ax, _TIME, explained={("compact", "HOT_SDB"), ("physical", "WD")})
    assert _status(t)["5"] == "pass" and "2 explained" in t.iloc[4].value


# ------------------------------------------------------------- item 7 and tool
def test_the_gaia_diagnostics_leave_absent_columns_empty(tmp_path):
    deep, pair, region, tag = _stored(tmp_path)
    d4 = pd.read_csv(pair / region / "dr4" / f"gaia_dr3_{tag}.csv").assign(tentative_parallax_bias=[-0.05, None])
    d4.to_csv(pair / region / "dr4" / f"gaia_dr3_{tag}.csv", index=False)
    t = P.gaia_diagnostics(pair, pd.DataFrame({"name": [region]}))
    r = t.iloc[0]
    assert (r.n_dr3, r.n_dr4, r.ratio, r.bias_null_share, r.bias_median_mas) == (2, 2, 1.0, 0.5, -0.05)
    assert "astrometry_origin" not in t.columns and "unreliable_share" not in t.columns


# ------------------------------------------- the DR4 non-single-star mark (PREREG A1.11)
def _nss_frames(n=10, with_mark=3, label_in_a=0):
    """DR3 variant ``a`` (no NSS mark, STAR rows without a sub-class) and DR4 variant ``b`` where the first ``with_mark`` rows carry it, as ``subclass.annotate`` writes them."""
    a = pd.DataFrame({"primary_class": ["STAR"] * n, "subclass": [None] * n, "subclass_code": [None] * n, "subclass_status": ["NO_SUBCLASS_EVIDENCE"] * n,
                      "subclass_provenance": ["NONE"] * n, "subclass_rule": [None] * n, "subclass_tags": [None] * n, "physical_class": [None] * n,
                      "compact_class": [None] * n, "variability_class": [None] * n, "extragalactic_class": [None] * n})
    for i in range(label_in_a):
        a.loc[i, ["subclass", "subclass_code", "subclass_status", "subclass_rule"]] = ["G star", "G2V", "CLASSIFIED", "GAIA_TEFF"]
        a.loc[i, "subclass_provenance"] = "INFERRED"
    b = a.copy()
    for i in range(with_mark):
        b.loc[i, "subclass_tags"] = P.NSS_LABEL  # a star that already has a sub-class keeps it: the mark is only listed among the tags
    for i in range(label_in_a, with_mark):  # no other evidence: the tag becomes the attribute (subclass.classify)
        b.loc[i, ["subclass", "subclass_code", "subclass_status", "subclass_rule"]] = [P.NSS_LABEL.capitalize(), "STAR:?", "CLASSIFIED", "GAIA_DR4_NSS"]
        b.loc[i, "subclass_provenance"] = "EXTERNAL_CLASSIFIER"
    return a, b


def _by_name(t):
    return t.set_index(["kind", "name"])


def test_the_two_tag_labels_are_the_ones_the_classifier_writes():
    """The counter reads ``subclass_tags``; a drifted label string would silently count zero marks."""
    spec = importlib.util.spec_from_file_location("v2_subclass_for_pair_test", V2 / "Classifier" / "subclass.py")
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    row = {"primary_class": "STAR", "gaia_dr3__gaia_release": "DR4", "gaia_dr3__astrometry_origin": "nss_two_body_orbit", "gaia_dr3__ruwe": 2.0,
           "gaia_dr3__bp_rp": 0.82, "gaia_dr3__phot_g_mean_mag": 9.6, "gaia_dr3__parallax": 10.0, "gaia_dr3__parallax_error": 0.05}
    labels = {t["tag"]: t["label"] for t in sc.classify(row)["tags"]}
    assert labels["NSS_BINARY"] == P.NSS_LABEL and labels["ASTROMETRIC_BINARY"] == P.RUWE_LABEL


def test_the_nss_mark_counts_as_new_labels_and_never_as_lost_ones():
    a, b = _nss_frames(10, with_mark=3)
    t = _by_name(P.nss_mark_changes(a, b))
    assert (t.loc[("tag", "NSS_BINARY"), "n_a"], t.loc[("tag", "NSS_BINARY"), "n_b"], t.loc[("tag", "NSS_BINARY"), "gained"], t.loc[("tag", "NSS_BINARY"), "lost"]) == (0, 3, 3, 0)
    for col in ("subclass", "subclass_code", "subclass_status", "subclass_provenance", "subclass_rule"):
        r = t.loc[("column", col)]
        assert (r.rows, r.new, r.changed, r.lost, r.same) == (3, 3, 0, 0, 0), col
    r = t.loc[("column", "primary_class")]
    assert (r.new, r.changed, r.lost, r.same) == (0, 0, 0, 3)  # the mark never moves the primary class
    note = P.nss_note(P.nss_mark_changes(a, b))
    assert "3 rows gain it" in note and "subclass_code 3" in note and "replaced or removed: 0" in note and "새로 생김" in note


def test_a_label_the_mark_replaces_would_show_as_changed_so_the_never_replaces_rule_is_checked():
    a, b = _nss_frames(10, with_mark=3, label_in_a=0)
    b.loc[0, "subclass_code"] = "STAR:?"
    a.loc[0, "subclass_code"] = "K3V"  # a DR3 label that the DR4 run overwrote on a marked row
    t = _by_name(P.nss_mark_changes(a, b))
    assert t.loc[("column", "subclass_code"), "changed"] == 1
    assert "replaced or removed: 1" in P.nss_note(P.nss_mark_changes(a, b))


def test_the_nss_count_separates_the_mark_from_the_ruwe_tag_and_from_rows_that_already_had_a_label():
    a, b = _nss_frames(10, with_mark=3, label_in_a=1)  # row 0 had a sub-class in DR3: the mark is added as a tag only, nothing replaced
    b.loc[5, "subclass_tags"] = P.RUWE_LABEL
    a.loc[6, "subclass_tags"] = P.RUWE_LABEL
    t = _by_name(P.nss_mark_changes(a, b))
    assert t.loc[("tag", "ASTROMETRIC_BINARY"), "gained"] == 1 and t.loc[("tag", "ASTROMETRIC_BINARY"), "lost"] == 1  # RUWE tag changes are not the mark's
    r = t.loc[("column", "subclass_code")]
    assert (r.rows, r.new, r.changed, r.lost, r.same) == (3, 2, 0, 0, 1)  # the row with a DR3 label is unchanged in its column


def test_a_dr3_only_comparison_has_no_mark_and_a_missing_column_is_not_zero():
    a, _ = _nss_frames(10, with_mark=0)
    t = _by_name(P.nss_mark_changes(a, a))
    assert t.loc[("tag", "NSS_BINARY"), "n_b"] == 0 and t.loc[("tag", "NSS_BINARY"), "gained"] == 0 and (t[t.index.get_level_values(0) == "column"].new == 0).all()
    t2 = P.nss_mark_changes(a.drop(columns="subclass_tags"), a.drop(columns="subclass_tags"))
    assert (t2.note == "column absent").all() and P.nss_note(t2) == "NSS mark: column subclass_tags absent"
    t3 = _by_name(P.nss_mark_changes(*(x.drop(columns="physical_class") for x in _nss_frames(10, 3))))
    assert t3.loc[("column", "physical_class"), "note"] == "column absent"


def test_the_axis_columns_are_those_the_multi_axis_documentation_names():
    doc = (V2 / "Classifier" / "README_MULTI_AXIS.md").read_text()
    for col in ("physical_class", "compact_class", "variability_class", "extragalactic_class"):
        assert col in doc and col in P.AXES.values()
    assert P.AXES["spectral_letter"] == "subclass_code"


# ---------------------------------------------------- measure(): the glue, with the heavy tools stubbed
def _mini_run(tmp_path, monkeypatch, dr4_extra_fired=False):
    """Two deep fields with a base and a dr4a run on disk, the pair folder and a stubbed accuracy / high-confidence step."""
    import faint_qso_candidates as FQC

    monkeypatch.setattr(FQC, "FIELDS", dict(FQC.FIELDS))
    deep, pair = tmp_path / "deep", tmp_path / "pair"
    regions = pd.DataFrame({"name": ["deep_cosmos_1", "deep_cosmos_2"], "ra": [150.0, 150.1], "dec": [2.0, 2.1], "r": [6.0, 6.0], "group": ["deep26", "deep26"]})
    star_ev = json.dumps([_item("AST-GAL-002", 12.0, cstar_sigma=0.1)])
    for variant in ("base", "dr4a"):
        for r in regions.itertuples():
            work = deep / f"run_{variant}" / r.name
            work.mkdir(parents=True)
            n = 40
            obj = pd.DataFrame({"object_id": [f"{r.name}-{i}" for i in range(n)], "ra": 150.0 + 0.001 * np.arange(n), "dec": r.dec, "primary_class": "GALAXY",
                                "desi_legacy_surveys_dr10__ls_id": np.arange(n), "physical_class": ["WD"] * n, "subclass_code": ["K3V"] * n})
            obj.to_csv(work / "classified_objects.csv", index=False)
            fired = {0} | ({1} if (dr4_extra_fired and variant == "dr4a") else set())
            pd.DataFrame({"object_id": obj.object_id, "evidence_json": [star_ev if i in fired else "[]" for i in range(n)]}).to_csv(work / "evidence.csv", index=False)
    for r in regions.itertuples():
        for rel in ("dr3", "dr4"):
            (pair / r.name / rel).mkdir(parents=True)
            _gaia([1, 2, 3], rel.upper()).to_csv(pair / r.name / rel / "gaia_dr3_ra1_dec2_r6arcmin.csv", index=False)
    state = {"regions": {r.name: {"DR3": {"ok": True, "last_attempt_seconds": 10, "last_attempt_requests": 9}, "DR4": {"ok": True, "last_attempt_seconds": 11, "last_attempt_requests": 9}} for r in regions.itertuples()}}
    (pair / "collection_state.json").write_text(json.dumps(state))

    def accuracy_tables(deep_, variants, out):
        ab = deep_ / "ab_out"
        ab.mkdir(exist_ok=True)
        for v in variants:
            t = _truth_probs(("deep_cosmos_1", "deep_cosmos_2"), per=40)
            t["object_id"] = [f"{f}-{i}" for f, i in zip(t.field, t.groupby("field").cumcount())]
            t.to_csv(ab / f"truth_probs_{v}.csv.gz", index=False)
        return pd.DataFrame({"variant": variants})

    monkeypatch.setattr(FQC, "accuracy_tables", accuracy_tables)
    monkeypatch.setattr(FQC, "matched", lambda deep_, v: pd.DataFrame({"v": [v]}))
    monkeypatch.setattr(FQC, "high_confidence_effect", lambda b, a: pd.DataFrame({"split": ["all"], "truth_reading": ["cosmos2020"], "purity_a_lower84": [0.9815], "hc_b": [1000], "hc_a": [998]}))
    return deep, pair, regions


def test_measure_writes_every_item_and_an_adoption_table_that_reads_the_columns_it_should(tmp_path, monkeypatch):
    deep, pair, regions = _mini_run(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert P.measure(deep, pair, regions, out, ["base", "dr4a"], inputs=()) == 0
    for name in ("item5_gaia_partners.csv", "item5_gaia_partners_by_region.csv", "item1_accuracy_dr4a_vs_base.csv", "item1_label_changes_dr4a.csv", "item2_highconf_dr4a_vs_base.csv", "item3_decisive_motion.csv", "item4_axes_dr4a_vs_base.csv", "item4b_nss_mark_dr4a_vs_base.csv",
                 "item6_time.json", "item7_gaia_diagnostics.csv", "adoption_table.csv", "adoption_gate.txt", "run_info.json"):
        assert (out / name).exists(), name
    t = pd.read_csv(out / "adoption_table.csv")
    status = {r.criterion.split()[0]: r.status for r in t.itertuples()}
    assert status == {"1": "pass", "2": "pass", "3": "pending", "4": "pass", "5": "pass", "6": "pass"}
    d = pd.read_csv(out / "item3_decisive_motion.csv").set_index("variant")
    assert d.loc["base", "fired"] == 2 and d.loc["base", "false"] == 0  # object 0 of each field fired; the truth of object 0 is STAR
    lc = pd.read_csv(out / "item1_label_changes_dr4a.csv").iloc[0]
    assert (lc.paired, lc.only_base, lc.only_variant, lc.primary_changed) == (80, 0, 0, 0)


def test_measure_counts_the_nss_mark_apart_and_names_it_in_criterion_five(tmp_path, monkeypatch):
    deep, pair, regions = _mini_run(tmp_path, monkeypatch)
    for r in regions.itertuples():  # object 3 of each field: DR4 only, the mark makes a sub-class code appear
        for variant in ("base", "dr4a"):
            f = deep / f"run_{variant}" / r.name / "classified_objects.csv"
            d = pd.read_csv(f)
            d["subclass_tags"] = None
            if variant == "dr4a":
                d.loc[3, "subclass_tags"] = P.NSS_LABEL
            d.loc[3, "subclass_code"] = None if variant == "base" else "STAR:?"
            d.to_csv(f, index=False)
    out = tmp_path / "out"
    assert P.measure(deep, pair, regions, out, ["base", "dr4a"], inputs=()) == 0
    t = pd.read_csv(out / "item4b_nss_mark_dr4a_vs_base.csv").set_index(["kind", "name"])
    assert t.loc[("tag", "NSS_BINARY"), "gained"] == 2 and t.loc[("column", "subclass_code"), "new"] == 2 and t.loc[("column", "primary_class"), "changed"] == 0
    c5 = pd.read_csv(out / "adoption_table.csv").set_index("criterion").loc["5 detailed axes", "value"]
    assert "NSS mark" in c5 and "2 rows gain it" in c5 and "subclass_code 2" in c5 and "replaced or removed: 0" in c5
    assert pd.read_csv(out / "adoption_table.csv").set_index("criterion").loc["5 detailed axes", "status"] == "pass"  # a label that appears is not a loss


def test_more_false_decisive_triggers_with_dr4_fail_criterion_four_only(tmp_path, monkeypatch):
    deep, pair, regions = _mini_run(tmp_path, monkeypatch, dr4_extra_fired=True)
    out = tmp_path / "out"
    P.measure(deep, pair, regions, out, ["base", "dr4a"])
    t = pd.read_csv(out / "adoption_table.csv")
    s = {r.criterion.split()[0]: r.status for r in t.itertuples()}
    assert s["4"] == "fail" and s["1"] == "pass" and s["2"] == "pass"  # object 1 has truth GALAXY in the stub
    assert (out / "adoption_gate.txt").read_text().startswith("pending")  # (1)-(3) untouched by a (4) failure


# ---------------------------------------------- evaluation session conditions (2026-12-03)
def test_an_unjudged_axis_that_loses_even_one_label_is_marked_and_named_in_the_table():
    a, b = _axis_frames(60)
    b.loc[0, "extragalactic_class"] = None  # one of the 5 AGN labels is lost: 5 labels < 30, not judged
    ax = P.axis_changes(a, b).set_index(["axis", "label"])
    assert not ax.loc[("extragalactic", "AGN"), "judged"] and ax.loc[("extragalactic", "AGN"), "any_lost"] and ax.loc[("extragalactic", "AGN"), "lost"] == 1
    assert not ax.loc[("physical", "ALL"), "any_lost"]
    t = P.adoption(_acc(), _HC, None, P.axis_changes(a, b), _TIME)
    five = t.iloc[4]
    assert five.status == "pass" and "NOT JUDGED" in five.value and "extragalactic:AGN 1/5" in five.value


def test_the_control_gives_a_caveat_where_it_moves_more_than_half_of_the_pair():
    pair = pd.DataFrame({"split": ["cal", "test", "all"], "diff_pp": [-0.04, 0.02, -0.01]})
    control = pd.DataFrame({"split": ["cal", "test", "all"], "diff_pp": [0.03, 0.005, 0.0]})
    c = P.control_caveats(pair, control).set_index("split")
    assert dict(c.caveat) == {"cal": True, "test": False, "all": False}  # 0.03 > 0.02; 0.005 < 0.01; no movement at all is no caveat
    t = P.adoption(_acc(), _HC, None, _AX, _TIME, caveats={"1": ["cal"]})
    assert "CAVEAT" in t.iloc[0].value and "cal" in t.iloc[0].value and t.iloc[0].status == "pass"  # a reservation, not a failure


def test_measure_reports_the_control_next_to_the_pair_for_every_group(tmp_path, monkeypatch):
    import shutil

    deep, pair, regions = _mini_run(tmp_path, monkeypatch)
    shutil.copytree(deep / "run_base", deep / "run_dr3stored")
    for r in regions.itertuples():  # the control differs from the same-day DR3 in 6 objects of the first region, the pair in 2
        f = deep / "run_dr3stored" / r.name / "classified_objects.csv"
        d = pd.read_csv(f)
        if r.name == "deep_cosmos_1":
            d.loc[:5, "primary_class"] = "STAR"
        d.to_csv(f, index=False)
        g = deep / "run_dr4a" / r.name / "classified_objects.csv"
        d = pd.read_csv(g)
        if r.name == "deep_cosmos_1":
            d.loc[:1, "primary_class"] = "QSO"
        d.to_csv(g, index=False)
    out = tmp_path / "out"
    P.measure(deep, pair, regions, out, ["base", "dr4a", "dr3stored"])
    c = pd.read_csv(out / "control_label_caveats.csv").set_index("variant")
    assert c.loc["dr4a", "primary_changed"] == 2 and c.loc["dr4a", "control_changed"] == 6 and bool(c.loc["dr4a", "caveat"])
    assert (out / "control_accuracy_caveats_dr4a.csv").exists()


# ----------------------------------------------- the RUWE calibration lattice overlaps no other sample
def test_the_ruwe_calibration_cones_overlap_no_other_sample():
    """Evaluation session, 2026-12-03: the 36 cones must not overlap set C (60 regions), the low-latitude calibration (169) and confirmation (140) cones, the 130 cones of the position
    confirmation, the COSMOS gap discs, the deep COSMOS and real-use regions of the paired comparison, or the independent A / B fields.  A cone pair overlaps when its centres are closer than the
    sum of the radii; the rule of the earlier samples (more than 6 arcmin apart) is applied as a floor.  Radii: 12' for set C and A / B (their default; a few regions use 6', so this is the
    conservative side), 3' for the low-latitude and COSMOS-gap cones, the file's own for the rest."""
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    b = V2 / "benchmark"
    lat = pd.read_csv(b / "gaia_dr4" / "regions_ruwe_cal.csv")
    others = []

    def add(label, names, ra, dec, r):
        others.extend(zip([label] * len(names), names, map(float, ra), map(float, dec), map(float, r)))

    c = pd.read_csv(b / "fields_c.csv")
    add("set C", c.name, c.ra, c.dec, [12.0] * len(c))
    for label, f in (("lowlat cal", "lowlat_qso/fields_lowlat.csv"), ("lowlat confirm", "lowlat_qso/fields_lowlat_confirm.csv"), ("position confirmation", "object_position/fields_lowlat_posconf.csv")):
        t = pd.read_csv(b / f)
        add(label, t.name, t.ra, t.dec, [3.0] * len(t))
    g = pd.read_csv(b / "object_position" / "fields_cosmos_gaps.csv")
    add("cosmos gaps", g.name, g.ra, g.dec, g.r)
    p = pd.read_csv(b / "gaia_dr4" / "regions_pair.csv")
    add("pair", p.name, p.ra, p.dec, p.r)
    for label, f in (("A", "independent_fields_scores"), ("B", "independent_fields_b_scores")):
        d = json.loads((b / f / "fields_blind.json").read_text())
        add("independent " + label, [x["field"] for x in d], [x["ra"] for x in d], [x["dec"] for x in d], [12.0] * len(d))
    O = pd.DataFrame(others, columns=["list", "name", "ra", "dec", "r"])
    assert O.groupby("list").size().to_dict() == {"set C": 60, "lowlat cal": 169, "lowlat confirm": 140, "position confirmation": 130, "cosmos gaps": 15, "pair": 29, "independent A": 197, "independent B": 185}
    centres_l = SkyCoord(lat.ra.to_numpy() * u.deg, lat.dec.to_numpy() * u.deg)
    centres_o = SkyCoord(O.ra.to_numpy() * u.deg, O.dec.to_numpy() * u.deg)
    for i, row in lat.iterrows():
        sep = centres_l[i].separation(centres_o).arcmin
        need = np.maximum(row.r + O.r.to_numpy(), 6.0)
        close = np.flatnonzero(sep <= need)
        assert len(close) == 0, f"{row['name']} overlaps {[(O.list[j], O.name[j], round(float(sep[j]), 1)) for j in close]}"
    # and the cones do not overlap each other
    s = centres_l.separation(centres_l[:, None]).arcmin
    assert (s[~np.eye(len(lat), dtype=bool)] > 2 * 8.0).all()

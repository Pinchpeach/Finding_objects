"""``benchmark/score_bright_qso.py`` (goal G1): truth matching, the existing methods, the decision rules, the lock."""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import score_bright_qso as S  # noqa: E402

AS = 1 / 3600


def truth(rows):
    """rows: (ra, dec, type); the X-ray position is 5" off so that only the optical one can match."""
    d = pd.DataFrame(rows, columns=["RAOdeg", "DEOdeg", "ttype"])
    return d.assign(RAJ2000=d.RAOdeg + 5 * AS, DEJ2000=d.DEOdeg, ra=d.RAOdeg, dec=d.DEOdeg)


def ls_quasar(**kw):
    """One Legacy Surveys PSF row with quasar colours (r = 20, g-r = 0.2, r-z = 0.2, red in WISE); keywords replace columns."""
    m = {"g": 20.2, "r": 20.0, "z": 19.8, "w1": 19.0, "w2": 18.6}
    d = {S.L + f"flux_{b}": 10 ** ((22.5 - v) / 2.5) for b, v in m.items()} | {S.L + f"mw_transmission_{b}": 1.0 for b in m}
    d |= {S.L + "flux_ivar_w1": 25.0, S.L + "flux_ivar_w2": 25.0, S.L + "type": "PSF", S.L + "maskbits": 0} | {S.L + f"nobs_{b}": 2 for b in "grz"}
    d |= {S.L + k: v for k, v in kw.items()}
    return d


def mag(m):
    return 10 ** ((22.5 - m) / 2.5)


# ------------------------------------------------------------------ truth
def test_truth_is_matched_at_the_optical_counterpart_not_at_the_xray_position():
    t = truth([(150.0, 2.0, "TYPE1")])
    o = pd.DataFrame({"ra": [150.0, 150.0 + 5 * AS], "dec": [2.0, 2.0]})
    assert list(S.truth_pairs(o, t)) == ["TYPE1", ""]


def test_the_match_radius_is_one_arcsecond_and_the_farther_of_two_objects_is_a_duplicate():
    t = truth([(150.0, 0.0, "TYPE1"), (151.0, 0.0, "TYPE2")])
    o = pd.DataFrame({"ra": [150.0 + 0.9 * AS, 150.0 + 0.2 * AS, 151.0 + 0.99 * AS, 151.0 - 1.01 * AS], "dec": 0.0})
    assert list(S.truth_pairs(o, t)) == ["DUP", "TYPE1", "TYPE2", ""]


def test_the_committed_truth_uses_the_optical_position_where_there_is_one():
    t = S.load_truth()
    has = t.RAOdeg.notna()
    assert has.sum() == 3899 and (t.ra[has] == t.RAOdeg[has]).all() and (t.ra[~has] == t.RAJ2000[~has]).all()


def test_bins_hold_every_object_once_and_objects_without_r_are_in_the_last():
    r = pd.Series([10.0, 21.999, 22.0, 23.0, 24.0, 30.0, np.nan])
    k = pd.DataFrame({n: S.in_bin(r, n) for n in S.BINS})
    assert (k.sum(axis=1) == 1).all() and list(k.idxmax(axis=1)) == ["r<22", "r<22", "22-23", "23-24", "r>=24 or none", "r>=24 or none", "r>=24 or none"]


def test_a_field_keeps_independent_objects_inside_the_edge_and_needs_its_columns(tmp_path):
    row = {c: 1.0 for c in S.LS_NEEDED} | {"object_id": "a", "ra": 150.0, "dec": 2.0, "parent_object_id": None, "primary_class": "QSO", "std_mag__ls_r": 20.0, "p_qso": 0.9}
    rows = [row, row | {"object_id": "child", "parent_object_id": "a"}, row | {"object_id": "in", "dec": 2.0 + 5.74 / 60}, row | {"object_id": "out", "dec": 2.0 + 5.76 / 60}]
    pd.DataFrame(rows).to_csv(tmp_path / "c.csv", index=False)
    assert list(S.load_field(tmp_path / "c.csv", "f", (150.0, 2.0)).object_id) == ["a", "in"]
    pd.DataFrame(rows).drop(columns=S.L + "maskbits").to_csv(tmp_path / "d.csv", index=False)
    with pytest.raises(ValueError, match="maskbits"):
        S.load_field(tmp_path / "d.csv", "f", (150.0, 2.0))


# ------------------------------------------------------------------ existing methods
def test_dsc_needs_the_quasar_probability_above_the_galaxy_and_above_all_stars_together():
    c = [S.G + x for x in ("quasar", "galaxy", "star", "whitedwarf", "binarystar")]
    o = pd.DataFrame([[0.6, 0.2, 0.1, 0.05, 0.05], [0.4, 0.4, 0.2, 0, 0], [0.4, 0.1, 0.2, 0.1, 0.2], [0.5, 0.1, 0.4, np.nan, np.nan], [np.nan] * 5], columns=c).assign(**{S.L + "type": "PSF"})
    assert list(S.methods(o).dsc) == [True, False, False, True, False]


def test_the_assef_limit_is_equation_4_and_needs_a_detection_and_a_point_source():
    assert S.assef_cut(pd.Series([10.0, 13.07]), 0.486, 0.092, 13.07).tolist() == [0.486, 0.486]
    assert S.assef_cut(pd.Series([15.07]), 0.486, 0.092, 13.07)[0] == pytest.approx(0.486 * math.exp(0.092 * 4))
    o = pd.DataFrame({S.A + "W1mag": [13.5, 13.48, 13.5, 13.5, 13.5], S.A + "W2mag": [13.0] * 5, S.A + "e_W2mag": [0.05, 0.05, 0.3, np.nan, 0.05], S.L + "type": ["PSF", "PSF", "PSF", "PSF", "REX"]})
    m = S.methods(o)
    assert list(m.assef) == [True, False, False, False, False]
    assert not m.assef90.any() and not m.stern.any()  # 0.50 is red enough for neither R90 (0.65) nor Stern (0.8)


@pytest.mark.parametrize("change", [
    {"type": "REX"}, {"maskbits": 2}, {"maskbits": 4096}, {"maskbits": 8192}, {"nobs_g": 0}, {"nobs_z": 0},
    {"flux_ivar_w1": 0.01}, {"flux_ivar_w2": 0.001},
    {"flux_g": mag(17.6), "flux_r": mag(17.4), "flux_z": mag(17.2), "flux_w1": mag(16.4), "flux_w2": mag(16.0)},  # the same colours at r = 17.4
    {"flux_g": mag(21.4)},  # g-r 1.4
    {"flux_z": mag(18.8)},  # r-z 1.2
    {"flux_z": mag(20.5)},  # r-z -0.5
    {"flux_w2": mag(19.5)},  # W1-W2 -0.5
    {"flux_w1": mag(21.6), "flux_w2": mag(21.4)},  # no infrared excess: (grz-W) < (g-z)-1.0
    {"mw_transmission_r": 0.5},  # the colours are dereddened
])
def test_each_condition_of_the_desi_cuts_removes_a_quasar(change):
    assert bool(S.desi_colour(pd.DataFrame([ls_quasar()]))[0])
    assert not bool(S.desi_colour(pd.DataFrame([ls_quasar(**change)]))[0])


def test_the_desi_cuts_drop_the_stellar_locus_unless_wise_is_red():
    star = {"flux_g": mag(20.55), "flux_r": mag(20.0), "flux_z": mag(19.72)}  # g-r 0.55, r-z 0.28: on the locus
    assert bool(S.desi_colour(pd.DataFrame([ls_quasar(**star)]))[0])  # W1-W2 = 0.4 >= 0.3 keeps it
    assert not bool(S.desi_colour(pd.DataFrame([ls_quasar(**star, flux_w2=mag(18.8))]))[0])  # W1-W2 = 0.2


def test_a_mask_bit_that_is_not_bright_galaxy_or_cluster_does_not_matter():
    assert bool(S.desi_colour(pd.DataFrame([ls_quasar(maskbits=2**8 | 2**9)]))[0])


# ------------------------------------------------------------------ metrics and rules
def table(n1, hits, wrong, theirs, extra=0, bin="r<22"):
    """n1 type-1 objects of which the first ``hits`` are ours, ``wrong`` of our labels without truth; ``theirs``: set of indices method X selects."""
    n = n1 + wrong + extra
    d = pd.DataFrame({"field": [f"f{i % 4}" for i in range(n)], "r_bin": bin, "truth": ["TYPE1"] * n1 + [""] * (wrong + extra), "ours": [i < hits or n1 <= i < n1 + wrong for i in range(n)],
                      "p_qso": np.linspace(0.99, 0.01, n), "n_chandra_3arcmin": 20})
    for m in S.METHODS:
        d[m] = [i in theirs for i in range(n)]
    return d


def test_every_label_without_a_type_1_counterpart_is_wrong_and_duplicates_are_left_out():
    d = table(10, 8, 2, set())
    d.loc[10, "truth"] = "TYPE2"
    r = S.metrics(pd.concat([d, d.iloc[[0]].assign(truth="DUP")], ignore_index=True))
    b = r["bins"]["r<22"]
    assert (b["purity"]["k"], b["purity"]["n"], b["recall"]["n"]) == (8, 10, 10) and r["duplicates_dropped"] == 1
    assert b["labels_by_truth"] == {"no X-ray": 1, "TYPE1": 8, "TYPE2": 1}


@pytest.mark.parametrize("n1,hits,wrong,r1,r2", [
    (72, 58, 8, True, True),  # 0.879, lower limit 0.779
    (72, 58, 11, False, True),  # 0.841, lower limit 0.738
    (150, 118, 22, False, True),  # 0.843, lower limit 0.774: only the 0.85 is missed
    (20, 18, 3, False, True),  # 0.857 but the lower limit is 0.65
    (72, 54, 5, True, True),  # recall exactly 0.75
    (72, 53, 5, True, False),
])
def test_rules_1_and_2_at_their_edges(n1, hits, wrong, r1, r2):
    j = S.metrics(table(n1, hits, wrong, set()))["rules"]
    assert (j["R1_purity"], j["R2_recall"]) == (r1, r2)


def test_the_list_of_the_same_length_takes_the_highest_probabilities():
    d = table(6, 6, 0, {4, 5}, extra=4)
    c = S.compare(d, "dsc")
    assert (c["same_n_hits_ours"], c["same_n_hits_theirs"], c["same_n_only_ours"], c["same_n_only_theirs"]) == (2, 2, 2, 2)
    d["p_qso"] = d.p_qso.to_numpy()[::-1]  # now the objects without truth come first
    assert S.compare(d, "dsc")["same_n_hits_ours"] == 0


def r3(**kw):
    base = {"default_only_ours": 0, "default_only_theirs": 0, "default_p": 1.0, "same_n_hits_ours": 10, "same_n_hits_theirs": 10, "same_n_p": 1.0, "purity_difference": 0.0}
    return S.verdict_against(base | kw)


def test_rule_3_better_worse_and_neither():
    win = {"default_only_ours": 20, "default_only_theirs": 1, "default_p": 0.001}
    loss = {"default_only_ours": 1, "default_only_theirs": 20, "default_p": 0.001}
    assert r3() == "no difference shown"
    assert r3(**win) == "better" and r3(**loss) == "worse"
    assert r3(**win, same_n_hits_ours=9) == "no difference shown"  # more objects only because the list is longer
    assert r3(**win, purity_difference=-0.11) == "no difference shown" and r3(**win, purity_difference=-0.10) == "better"
    assert r3(**loss, same_n_hits_theirs=9) == "no difference shown" and r3(**loss, purity_difference=0.11) == "no difference shown"
    assert r3(**(win | {"default_p": 0.01})) == "no difference shown"
    assert r3(same_n_hits_ours=20, same_n_p=0.001) == "better" and r3(same_n_hits_theirs=20, same_n_p=0.001) == "worse"


def test_better_than_all_needs_every_judged_method():
    d = table(72, 60, 4, set(range(20)))
    assert S.metrics(d)["rules"]["R3_better_than_all"]
    d["desi"] = d.ours
    j = S.metrics(d)["rules"]
    assert j["R3"] == {"dsc": "better", "assef": "better", "desi": "no difference shown"} and not j["R3_better_than_all"]


def test_mcnemar_is_the_exact_two_sided_binomial():
    assert S.exact_mcnemar(0, 0) == 1.0 and S.exact_mcnemar(5, 0) == pytest.approx(2 / 32) and S.exact_mcnemar(3, 5) == S.exact_mcnemar(5, 3)


def test_the_field_bootstrap_resamples_fields_not_objects():
    d = table(8, 8, 0, set())
    assert S.bootstrap(d, n=200) == {"purity": [1.0, 1.0], "recall": [1.0, 1.0]}
    d["field"] = "one"
    d["ours"] = [True] * 4 + [False] * 4
    assert S.bootstrap(d, n=200)["recall"] == [0.5, 0.5]  # a single field: no spread


# ------------------------------------------------------------------ archives and lock
def test_the_blob_id_is_gits(tmp_path):
    (tmp_path / "x").write_bytes(b"hello\n")
    assert S.git_blob_id(tmp_path / "x") == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_every_field_of_both_sets_has_a_pinned_archive_and_the_sets_are_disjoint():
    dev, con = S.field_centres("dev"), S.field_centres("confirm")
    assert len(dev) == 9 and len(con) == 17 and not set(dev) & set(con)
    assert set(S.BLOBS) == set(dev) | set(con) and all(len(v) == 40 for v in S.BLOBS.values())


def test_the_confirmation_set_needs_a_matching_lock_and_an_approval(monkeypatch, tmp_path):
    S.guard("dev", "")
    monkeypatch.setattr(S, "current_hashes", lambda: {"tool": "a", "prereg": "b"})
    monkeypatch.setattr(S, "code_is_clean", lambda: True)
    monkeypatch.setattr(S, "LOCK", tmp_path / "lock.json")
    monkeypatch.setattr(S.check_lock, "__defaults__", (tmp_path / "lock.json",))
    with pytest.raises(SystemExit, match="no lock file"):
        S.guard("confirm", "someone")
    (tmp_path / "lock.json").write_text(json.dumps({"sha256": {"tool": "a", "prereg": "b"}}))
    S.guard("confirm", "someone")
    with pytest.raises(SystemExit, match="approval"):
        S.guard("confirm", " ")
    (tmp_path / "lock.json").write_text(json.dumps({"sha256": {"tool": "changed", "prereg": "b"}}))
    with pytest.raises(SystemExit, match="tool differs"):
        S.guard("confirm", "someone")
    (tmp_path / "lock.json").write_text(json.dumps({"sha256": {"tool": "a", "prereg": "b"}}))
    monkeypatch.setattr(S, "code_is_clean", lambda: False)
    with pytest.raises(SystemExit, match="uncommitted"):
        S.guard("confirm", "someone")


def test_a_second_score_into_the_same_directory_is_refused(tmp_path):
    (tmp_path / "metrics.json").write_text("{}")
    with pytest.raises(SystemExit, match="once"):
        S.score(type("A", (), {"out": tmp_path, "runs": tmp_path, "set": "dev", "approval": ""}))


# ------------------------------------------------------------------ the committed result of the opened fields
def test_the_committed_dev_table_gives_the_committed_dev_metrics():
    d = S.DATA / "results_2026-12-24_g1" / "dev"
    want = json.loads((d / "metrics.json").read_text())
    got = json.loads(json.dumps(S.metrics(S.read_objects(d / "objects.csv.gz"))))
    assert {k: v for k, v in want.items() if k != "set"} == got
    b = want["bins"]["r<22"]
    assert (b["labels"], b["purity"]["k"], b["type1"]) == (43, 39, 47)

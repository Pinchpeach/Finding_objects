"""The replacement experiment on AGN called galaxies (benchmark/cosmos_xray_agn/agn_in_galaxy.py)."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("astropy")
DIR = Path(__file__).resolve().parents[2] / "benchmark" / "cosmos_xray_agn"
_s = importlib.util.spec_from_file_location("agn_in_galaxy", DIR / "agn_in_galaxy.py")
A = importlib.util.module_from_spec(_s)
sys.modules["agn_in_galaxy"] = A
_s.loader.exec_module(A)
LS, PS, AW, SD = A.LS, A.PS, A.AW, A.SD


def row(kind="SER", r=10.0, scale=1.0, kron=0.5, **more):
    d = {"object_id": "OBJ1", LS + "type": kind, LS + "sersic": "4.0", LS + "shape_r": "0.8", LS + "shape_r_ivar": "900.0", SD + "type": "3" if kind != "PSF" else "6"}
    d |= {f"{LS}dchisq_{k}": str(100.0 * k) for k in range(1, 6)}
    d |= {f"{LS}flux_{b}": str(r * f * scale) for b, f in (("g", 0.4), ("r", 1 / scale), ("i", 1.5), ("z", 2.0), ("w1", 3.0), ("w2", 2.0))}
    d |= {f"{LS}mw_transmission_{b}": t for b, t in (("g", "0.94"), ("r", "0.96"), ("i", "0.97"), ("z", "0.98"), ("w1", "1.0"), ("w2", "1.0"))}
    for i, b in enumerate("grizy"):
        d |= {f"{PS}{b}MeanPSFMag": str(20.0 - 0.3 * i * scale), f"{PS}{b}MeanKronMag": str(20.0 - 0.3 * i * scale - kron), f"{PS}{b}MeanPSFMagStd": "0.2"}
    d |= {f"{AW}W{b}mag": str(16.0 - scale * int(b)) for b in "123"}
    return d | {"flux_g": d[LS + "flux_g"], "sersic": d[LS + "sersic"]} | more


def ratio(d, b):
    return A.value(d, f"{LS}flux_{b}") / A.value(d, f"{LS}mw_transmission_{b}") / (A.value(d, f"{LS}flux_r") / A.value(d, f"{LS}mw_transmission_r"))


def test_shape_takes_the_donor_shape_and_keeps_the_light():
    t, d = row(), row("PSF", r=30.0, scale=0.5, kron=0.01, **{LS + "shape_r": "0.0", LS + "dchisq_2": "101.0"})
    out = A.set_shape(t, d)
    assert out[LS + "type"] == "PSF" and out[SD + "type"] == "6" and out[LS + "shape_r"] == "0.0" and out[LS + "dchisq_2"] == "101.0"
    for b in "grizy":
        assert A.value(out, f"{PS}{b}MeanPSFMag") - A.value(out, f"{PS}{b}MeanKronMag") == pytest.approx(0.01)
        assert out[f"{PS}{b}MeanPSFMag"] == t[f"{PS}{b}MeanPSFMag"]
    assert all(out[k] == t[k] for k in t if "flux" in k or k.startswith(AW))
    assert t == row()  # the input is not changed


def test_epoch_scatter_is_removed_only_where_the_target_was_resolved():
    d = row("PSF")
    assert [A.set_shape(row(), d)[f"{PS}{b}MeanPSFMagStd"] for b in "gri"] == ["", "", ""]
    assert A.set_shape(row("PSF"), d)[f"{PS}rMeanPSFMagStd"] == "0.2"


def test_colour_takes_the_donor_colours_at_the_target_brightness():
    t, d = row(), row("PSF", r=30.0, scale=0.5, **{f"{LS}mw_transmission_{b}": x for b, x in (("g", "0.80"), ("r", "0.85"), ("z", "0.90"))})  # a dustier line of sight
    out = A.set_colour(t, d)
    assert out[LS + "flux_r"] == t[LS + "flux_r"] and out[LS + "type"] == "SER"
    for b in ("g", "i", "z", "w1", "w2"):
        assert ratio(out, b) == pytest.approx(ratio(d, b)) != pytest.approx(ratio(t, b))
    m = lambda x, b, k="PSF": A.value(x, f"{PS}{b}Mean{k}Mag")  # noqa: E731
    for b in "gizy":
        assert m(out, b) - m(out, "r") == pytest.approx(m(d, b) - m(d, "r"))
        assert m(out, b) - m(out, b, "Kron") == pytest.approx(m(t, b) - m(t, b, "Kron"))
    w = lambda x, b: A.value(x, f"{AW}W{b}mag")  # noqa: E731
    r = lambda x: -2.5 * np.log10(A.value(x, LS + "flux_r") / A.value(x, LS + "mw_transmission_r"))  # noqa: E731
    for b in "123":
        assert w(out, b) - r(out) == pytest.approx(w(d, b) - r(d))


def test_both_is_shape_and_colour():
    t, d = row(), row("PSF", r=30.0, scale=0.5, kron=0.02)
    out = A.EDITS["both"](t, d)
    assert out[LS + "type"] == "PSF" and ratio(out, "g") == pytest.approx(ratio(d, "g"))
    assert A.value(out, f"{PS}iMeanPSFMag") - A.value(out, f"{PS}iMeanKronMag") == pytest.approx(0.02)


def test_a_missing_cell_stays_missing_and_a_missing_donor_value_empties_it():
    t, d = row(), row("PSF")
    for c in (f"{AW}W1mag", f"{PS}iMeanKronMag", SD + "type"):
        t[c] = ""
    d[f"{PS}zMeanKronMag"] = "-999.0"
    out = A.EDITS["both"](t, d)
    assert out[f"{AW}W1mag"] == out[f"{PS}iMeanKronMag"] == out[SD + "type"] == "" and out[f"{PS}zMeanKronMag"] == ""


def test_the_copy_without_the_prefix_follows():
    t = row(type="other", **{"shape_r": "0.8"})
    out = A.EDITS["both"](t, row("PSF", r=30.0, scale=0.5, **{LS + "shape_r": "0.0"}))
    assert out["flux_g"] == out[LS + "flux_g"] and out["shape_r"] == "0.0"
    assert out["type"] == "other"  # another catalogue's value under the bare name


def objects():
    n = 12
    o = pd.DataFrame({"object_id": [f"OBJ{i}" for i in range(n)], "field": "deep_cosmos_1", "primary_class": ["QSO"] * 6 + ["GALAXY"] * 6, "std_mag__ls_r": np.linspace(19, 21.2, n),
                      "xray": ["TYPE1"] * 6 + ["TYPE1", "TYPE2", "", "", "", ""], "specz_kind": ["NONE"] * 9 + ["BROAD", "LOWZ", "LOWZ"], "ls_type": ["PSF"] * 5 + ["REX"] + ["SER"] * 6,
                      "secondary_class": [None] * 6 + ["QSO"] + [None] * 5, "p_qso": [0.9] * 6 + [0.3, 0.2, 0.05, 0.1, 0.0, 0.01]})
    o["A"] = o.xray.eq("TYPE1")
    o["B"] = o.A | o.specz_kind.eq("BROAD")
    return o


def test_plan_targets_and_donors():
    o = objects()
    p = A.plan(o)
    assert set(p.target[p.what == "shape"]) == set(range(6, 12)) and set(p.target[p.what == "colour"]) == {6, 9} == set(p.target[p.what == "both"])
    assert set(p.donor[p.what == "shape"]) == {0, 1, 2, 3, 4}  # labelled QSO, type 1, point-like
    assert set(p.target[p.what == "reverse"]) == {0, 1, 2, 3, 4} and set(p.donor[p.what == "reverse"]) == {8, 10, 11}  # no AGN gives a galaxy shape


def test_nearest_in_r():
    pool = pd.DataFrame({"std_mag__ls_r": [18.0, 19.0, 20.0, 20.5, 21.5, 22.25, 26.0]}, index=list("abcdefg"))
    assert A.nearest_r(20.5, pool) == list("dcebf")


def test_layer():
    o = pd.DataFrame([("QSO", 0, 1, 0, 1), ("GALAXY", 0.6, 0.4, 0.8, 0.2), ("GALAXY", 0.3, 0.7, 0.6, 0.4), ("UNKNOWN", 0.3, 0.7, 0.4, 0.6)],
                     columns=["primary_class", "p_galaxy_training_prior", "p_qso_training_prior", "likelihood_galaxy", "likelihood_qso"])
    o["p_star_training_prior"] = o["likelihood_star"] = 0.0
    assert list(A.layer(o)) == ["", "evidence", "prior", "rule"]


def test_votes_and_marks():
    o = objects()
    r = A.plan(o)
    r["primary_class"] = np.where((r.what == "shape") & ((r.target == 6) | ((r.target == 10) & (r.k < 3)) | ((r.target == 11) & (r.k < 2))), "QSO", "GALAXY")
    o = o.join(A.votes(r, o))
    m = A.marks(o)
    assert list(m.index[m.F1]) == [6] and list(m.index[m.F2]) == [6, 7, 9] and list(m.index[m.F3]) == [6, 10]
    s = A.mark_result(o, m.F2)
    assert (s["recovers_A"]["k"], s["recovers_A"]["n"]) == (1, 1) and (s["recovers_B"]["k"], s["recovers_B"]["n"]) == (2, 2)
    assert s["purity_B"]["k"] == 2 and s["purity_B_or_type2"]["k"] == 3 == s["marked"]


def test_xray_luminosity():
    f, z = pd.Series([1e-14, 1e-14, np.nan, 1e-14]), pd.Series([1.0, 0.0, 1.0, np.nan])
    lx = A.xray_luminosity(f, z)
    assert lx[0] == pytest.approx(4 * np.pi * (6607.7 * 3.0857e24) ** 2 * 1e-14 * 2**-0.2, rel=2e-3) and lx[1:].isna().all()


def test_training_table_is_bright_and_split_by_model_type(tmp_path):
    p = tmp_path / "t.csv"
    pd.DataFrame({"spectype": ["QSO", "QSO", "GALAXY", "QSO"], "p_morphtype": ["PSF", "SER", "REX", "SER"], "p_flux_r": [5.0, 5.0, 5.0, 1.0]}).to_csv(p, index=False)
    t = A.training(p)
    assert t["rows"] == 3 and (t["extended_among_qso"]["k"], t["extended_among_qso"]["n"]) == (1, 2) and (t["qso_among_extended"]["k"], t["qso_among_extended"]["n"]) == (1, 2)


def test_differences_see_a_changed_label_and_a_changed_probability():
    a = pd.DataFrame({"object_id": ["a", "b", "c"], **{c: pd.Series([0.5, np.nan, 0.5], dtype=object) for c in A.SAME}})
    b = a.copy()
    assert A.differences(a, b.iloc[::-1]) == []
    b.loc[2, "p_qso"] = 0.5000001
    b.loc[1, "primary_class"] = "QSO"
    assert A.differences(a, b) == ["b", "c"]
    assert A.differences(a, a.iloc[:2]) == ["c"]


def test_stages_give_a_point_like_quasar_its_label_back():
    """A real run of stages 3-5: a galaxy-shaped blue source changes when it gets a point-source fit, and the density is the one handed in."""
    base = row("SER", r=20.0) | {"catalogs": "Legacy_Surveys_DR10", "ra": "150.1", "dec": "2.2"} | {f"{LS}flux_ivar_{b}": "1000.0" for b in ("g", "r", "i", "z", "w1", "w2")}
    point = A.set_shape(base, row("PSF", kron=0.0, **{LS + "shape_r": "0.0", LS + "shape_r_ivar": "0.0", LS + "dchisq_2": "100.0"})) | {"object_id": "OBJ1#shape0"}
    r = A.classify(pd.DataFrame([base, point]), {"OBJ1": 1234.5})
    assert list(r.object_id) == ["OBJ1", "OBJ1#shape0"] and list(r.prior_gaia_density) == [1234.5, 1234.5]
    assert r.p_galaxy[0] > r.p_galaxy[1]


def test_stage5_numbers_are_read_exactly(tmp_path):
    v = list(np.random.default_rng(1).lognormal(0, 12, 3000))  # the default parser of pandas is off in the last bit for some of these
    pd.DataFrame({"object_id": range(len(v)), "p_qso": v}).to_csv(tmp_path / "likelihood_vectors.csv", index=False)
    assert list(A.stage5(tmp_path).p_qso) == v


def test_xray_ratio_is_read_from_the_evidence():
    e = pd.Series(['[{"rule_id": "XRAY-001", "class": "FEATURE:xray_detected", "value": 1.0}, {"rule_id": "XRAY-001", "class": "FEATURE:xray_log_fx_fo", "value": -0.4}]', "[]", np.nan])
    assert A.xray_ratio(e)[0] == -0.4 and A.xray_ratio(e)[1:].isna().all()


def test_summary_counts_the_xray_mark_and_the_luminosity_split(monkeypatch):
    o = objects()
    o = o.assign(layer="evidence", z=0.5, lx=[1e44, 9.9e43, 2e44, 1e45, np.nan, 5e42, 1e44, 2e42, 5e42, np.nan, np.nan, np.nan], log_fx_fo=[0.0] * 6 + [-1.0, -0.5, 0.2, -1.1, np.nan, 0.3])
    r = A.plan(o).assign(primary_class="GALAXY")
    o = o.join(A.votes(r, o))
    monkeypatch.setattr(A, "training", dict)
    s = A.summary(o)["post_hoc"]
    x = s["F4 X-ray"]
    assert x["marked"] == 4 and (x["recovers_A"]["k"], x["recovers_B"]["k"], x["recovers_B"]["n"]) == (1, 1, 2)
    assert (x["agn_luminosity"]["k"], x["agn_luminosity"]["n"]) == (2, 3) and x["xray_types"] == {"none": 2, "TYPE1": 1, "TYPE2": 1}
    assert s["F2 or F4"]["marked"] == 5 and s["F2 or F4"]["recovers_B"]["k"] == 2
    assert s["p_qso >= 0.1, any label but QSO"] == {"marked": 3, "labels": {"GALAXY": 3}, "A": 1, "B": 2}
    assert [(v["k"], v["n"]) for v in s["recall_by_lx"]["A"].values()] == [(1, 1), (1, 1), (3, 4)]

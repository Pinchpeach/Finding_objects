"""benchmark/lowlat_qso/m3b_pattern_constants.py (M3b): synthetic photometry in which the constant of every detection pattern is known; no pipeline run, no label."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
TOOL = V2 / "benchmark" / "lowlat_qso" / "m3b_pattern_constants.py"
LS = "desi_legacy_surveys_dr10__"
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Preprocess"))
spec = importlib.util.spec_from_file_location("m3b_pattern_constants", TOOL)
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

# what r - z is built to be, by the pattern the object is given (so that the constant of a cell is known): PSF objects +0.3 mag on top
BUILT = {"giz": 0.90, "gz": 0.95, "iz": 0.50, "z": 0.40, "gi": 0.80}


def _flux(m):
    return 10 ** ((22.5 - m) / 2.5)


def make_region(rng, n=300, patterns=("giz", "iz", "z", "gz"), unobserved=()):
    """Each object is given a pattern; a detected band has S/N 10, a band that is observed but not detected S/N 1, a band in ``unobserved`` (for the 'z' pattern's i band) flux = ivar = nobs = 0."""
    pat = rng.choice(list(patterns), size=n)
    typ = rng.choice(["PSF", "REX"], size=n, p=[0.5, 0.5])
    z = rng.uniform(21.0, 22.8, n)
    i = z + rng.normal(0.3, 0.05, n)
    g = i + rng.normal(0.9, 0.05, n)
    off = np.array([BUILT.get(p, 0.5) for p in pat]) + np.where(typ == "PSF", 0.3, 0.0)
    r = z + off + rng.normal(0, 0.03, n)
    d = {f"{LS}type": typ, "parent_object_id": [None] * n}
    mags = {"g": g, "r": r, "i": i, "z": z}
    for b in "griz":
        m = mags[b]
        det = np.ones(n, bool) if b == "r" else np.array([b in p for p in pat])
        f = _flux(m)
        snr = np.where(det, 10.0, 1.0)
        ivar = (snr / f) ** 2
        nobs = np.full(n, 3.0)
        if b in unobserved:
            gone = ~det
            f, ivar, nobs = np.where(gone, 0.0, f), np.where(gone, 0.0, ivar), np.where(gone, 0.0, nobs)
        d[f"{LS}flux_{b}"] = f
        d[f"{LS}flux_ivar_{b}"] = ivar
        d[f"{LS}nobs_{b}"] = nobs
        d[f"{LS}mw_transmission_{b}"] = np.ones(n)
    d["ra"], d["dec"] = rng.uniform(0, 1, n), rng.uniform(0, 1, n)
    return pd.DataFrame(d), pat


def make_sample(root: Path, names, seed=1, **kw):
    rng = np.random.default_rng(seed)
    for nm in names:
        d = root / "var" / "none" / nm
        d.mkdir(parents=True)
        make_region(rng, **kw)[0].to_csv(d / "classified_objects.csv", index=False)
    pd.DataFrame(dict(arm="B_control", region=list(names), brickname=list(names), ra=0.0, dec=0.0)).to_csv(root / "arms.csv", index=False)
    return root


def test_the_pattern_the_used_band_and_the_status_follow_the_detection_and_the_exposure_count():
    rng = np.random.default_rng(2)
    df, pat = make_region(rng, n=200, patterns=("giz", "gi", "iz", "z", "g", "i", "gz"), unobserved=("i", "g"))
    p = M.photometry_b(df)
    assert (p.pattern.to_numpy() == pat).all()
    want = {"giz": "z", "gi": "i", "iz": "z", "z": "z", "g": "g", "i": "i", "gz": "z"}
    assert (p.u_band.to_numpy() == np.array([want[x] for x in pat])).all()
    assert (p.loc[p.pattern == "giz", "status"] == "all_observed").all()
    # in the 'z' pattern i and g are not detected and (here) not observed
    assert (p.loc[p.pattern == "z", "status"] == "some_unobserved").all() and p.loc[p.pattern == "z", "unobs_i"].all() and p.loc[p.pattern == "z", "unobs_g"].all()
    assert M.band_of("giz") == "z" and M.band_of("gi") == "i" and M.band_of("g") == "g" and M.band_of("none") == ""
    # a band that is observed (nobs > 0) but has S/N 1 is not 'unobserved'
    df2, pat2 = make_region(rng, n=100, patterns=("z",))
    p2 = M.photometry_b(df2)
    assert (p2.status == "all_observed").all() and p2.n_unobs.eq(0).all()


def test_an_object_without_a_detected_band_is_pattern_none_and_has_no_window_and_no_band():
    df, _ = make_region(np.random.default_rng(3), n=50, patterns=("z",))
    for b in "giz":  # nothing detected: S/N 1
        df[f"{LS}flux_ivar_{b}"] = (1.0 / df[f"{LS}flux_{b}"]) ** 2
    p = M.photometry_b(df)
    assert (p.pattern == "none").all() and (p.u_band == "").all() and p.u_mag.isna().all() and p.u_in_window.all()


def test_the_window_is_applied_to_the_band_that_carries_the_constant():
    df, _ = make_region(np.random.default_rng(4), n=60, patterns=("giz",))
    df[f"{LS}flux_z"] = _flux(24.0)  # z far fainter than the window (20.5-23.0)
    df[f"{LS}flux_ivar_z"] = (10.0 / _flux(24.0)) ** 2
    p = M.photometry_b(df)
    assert (p.u_band == "z").all() and not p.u_in_window.any() and not p["pop"].any()


def test_the_constants_find_the_built_in_offsets_and_a_cell_below_30_objects_is_empty():
    rng = np.random.default_rng(5)
    parts = []
    for k in range(10):
        df, _ = make_region(rng, n=300, patterns=("giz", "iz", "z", "gz"))
        parts.append(M.photometry_b(df).assign(region=f"r{k}"))
    P = pd.concat(parts, ignore_index=True)
    c = M.constants(P[P["pop"]]).set_index(["pattern", "group"])
    for pat, base in (("giz", 0.90), ("iz", 0.50), ("z", 0.40), ("gz", 0.95)):
        assert c.loc[(pat, "extended"), "const"] == pytest.approx(base, abs=0.02)
        assert c.loc[(pat, "PSF"), "const"] == pytest.approx(base + 0.3, abs=0.02)
    assert np.isnan(c.loc[("gi", "PSF"), "const"]) and c.loc[("gi", "PSF"), "n"] == 0  # the pattern does not occur
    assert c.loc[("giz", "extended"), "kind"] == "offset" and c.loc[("none", "extended"), "kind"] == "absolute"
    few = P[P["pop"] & (P.pattern == "z") & (P.group == "PSF")].head(29)
    assert np.isnan(M.constants(few).set_index(["pattern", "group"]).loc[("z", "PSF"), "const"])  # 29 objects: empty (the rule is 30)
    assert M.MIN_CELL == 30


def test_the_constants_come_from_half_f_only_and_the_e_residual_uses_them(tmp_path):
    names = [f"r{i:03d}" for i in range(24)]
    root = make_sample(tmp_path / "one", names, seed=6)
    P1 = M.load({"t": str(root)}, {"t": str(root / "arms.csv")})
    half = M.M3.split_regions(P1.region.unique())
    Q = P1.merge(half[["region", "half"]], on="region")
    F, E = Q[(Q.half == "F") & Q["pop"]], Q[(Q.half == "E") & Q["pop"]]
    ct = M.constants_table(F, E)
    res, Er = M.residual_table(E, ct.rename(columns={"const_F": "const"}))
    r = res[(res.pattern == "giz") & (res.group == "extended")].iloc[0]
    assert r.new_n > 100 and abs(r.new_median) < 0.02 and r.new_width < 0.1  # F and E have the same truth: no bias
    # the E regions with other photometry change no constant of F
    other = make_sample(tmp_path / "two", names, seed=6)
    rng = np.random.default_rng(99)
    for reg in half[half.half == "E"].region:
        make_region(rng, patterns=("giz", "iz"))[0].to_csv(other / "var" / "none" / reg / "classified_objects.csv", index=False)
    P2 = M.load({"t": str(other)}, {"t": str(other / "arms.csv")})
    Q2 = P2.merge(half[["region", "half"]], on="region")
    ct2 = M.constants_table(Q2[(Q2.half == "F") & Q2["pop"]], Q2[(Q2.half == "E") & Q2["pop"]])
    assert ct.const_F.equals(ct2.const_F) and ct.n_F.equals(ct2.n_F)
    assert not ct.const_E_stability_only.equals(ct2.const_E_stability_only)  # the E column does move: it is not used anywhere


def test_the_present_stand_in_has_the_pattern_dependent_bias_that_the_constants_remove(tmp_path):
    """The built-in r - z differs by pattern but the present stand-in uses one offset per group: its residual changes sign across patterns, the new constants do not."""
    root = make_sample(tmp_path, [f"r{i:03d}" for i in range(24)], seed=7)
    P = M.load({"t": str(root)}, {"t": str(root / "arms.csv")})
    half = M.M3.split_regions(P.region.unique())
    Q = P.merge(half[["region", "half"]], on="region")
    F, E = Q[(Q.half == "F") & Q["pop"]], Q[(Q.half == "E") & Q["pop"]]
    res, _ = M.residual_table(E, M.constants_table(F, E).rename(columns={"const_F": "const"}))
    t = res[(res.group == "extended") & res.pattern.isin(["giz", "iz"])].set_index("pattern")
    assert t.loc["giz", "a_median"] != pytest.approx(t.loc["iz", "a_median"], abs=0.2)  # (a) cannot be right for both
    assert abs(t.loc["giz", "new_median"]) < 0.02 and abs(t.loc["iz", "new_median"]) < 0.02
    assert t.loc["giz", "new_on_a_n"] == t.loc["giz", "a_n"]  # the comparison is on the same objects


def test_the_split_of_m3b_is_the_split_of_m3_and_a_different_one_stops_the_tool(tmp_path):
    root = make_sample(tmp_path / "in", [f"r{i:03d}" for i in range(16)], seed=8)
    out = tmp_path / "out"
    run = lambda *extra: subprocess.run([sys.executable, str(TOOL), "--cones", f"t={root}", "--arms", f"t={root / 'arms.csv'}", "--out", str(out), *extra], capture_output=True, text=True)
    p = run()
    assert p.returncode == 0, p.stderr[-2000:]
    for f in ("split.csv", "constants_F.csv", "residuals_E.csv", "pattern_status.csv", "constants_by_status.csv", "predictions_scored.csv", "objects_E.csv.gz", "cell_heterogeneity.csv", "constants_F_boot.csv", "none_population.csv", "run_info.json"):
        assert (out / f).exists(), f
    assert json.loads((out / "run_info.json").read_text())["status"] == "ok"
    sc = pd.read_csv(out / "predictions_scored.csv")
    assert sc.id.tolist() == ["P1", "P2", "P3", "P4", "P5"]
    assert run("--m3-split", str(out / "split.csv")).returncode == 0  # the split it wrote is, of course, the one it expects
    bad = pd.read_csv(out / "split.csv")
    bad.loc[0, "half"] = "E" if bad.loc[0, "half"] == "F" else "F"
    bad.to_csv(tmp_path / "bad.csv", index=False)
    q = run("--m3-split", str(tmp_path / "bad.csv"))
    assert q.returncode != 0 and "split" in (q.stderr + q.stdout)
    objs = pd.read_csv(out / "objects_E.csv.gz")
    assert {"ra", "dec", "pattern", "status", "r_hat", "r_true", "m_a"} <= set(objs.columns)


def test_the_status_table_counts_unobserved_bands_and_the_constants_split_by_status(tmp_path):
    names = [f"r{i:03d}" for i in range(24)]
    root = make_sample(tmp_path, names, seed=9, patterns=("giz", "z"), unobserved=("i",))
    P = M.load({"t": str(root)}, {"t": str(root / "arms.csv")})
    half = M.M3.split_regions(P.region.unique())
    st = M.status_table(P, half)
    z = st[st.pattern == "z"]
    assert (z.n_unobs_i == z.n_r_true).all() and (z.n_some_unobserved == z.n_r_true).all() and (st[st.pattern == "giz"].n_some_unobserved == 0).all()
    Q = P.merge(half[["region", "half"]], on="region")
    cs = M.constants_by_status(Q[(Q.half == "F") & Q["pop"]], Q[(Q.half == "E") & Q["pop"]])
    row = cs[(cs.pattern == "z") & (cs.group == "extended")]
    assert row.status.tolist() == ["some_unobserved"] and row.const_F.iloc[0] == pytest.approx(0.40, abs=0.02)
    assert (cs[cs.pattern == "giz"].status == "all_observed").all()


def _ct(shifts: dict, n=500):
    """A constants table in which the eight z cells have the given shift from the present z offset (cells not listed are empty)."""
    import ls_bands as LB

    rows = []
    for pat in M.PATTERNS:
        for grp in M.GROUPS:
            k = np.nan
            if (pat, grp) in shifts:
                k = LB.STAND_IN_OFFSETS["z"][grp] + shifts[(pat, grp)]
            rows.append(dict(pattern=pat, group=grp, kind="offset", band=M.band_of(pat), n_F=n if np.isfinite(k) else 0, const_F=k, n_E=n if np.isfinite(k) else 0, const_E_stability_only=k))
    return pd.DataFrame(rows)


def _res(rows):
    return pd.DataFrame([dict(pattern=p, group=g, new_n=n, new_median=m, new_width=w) for p, g, n, m, w in rows], columns=["pattern", "group", "new_n", "new_median", "new_width"])


def test_the_scoring_rules_of_p1_to_p5_are_the_ones_of_the_rule_document():
    sign = {"giz": -1, "gz": -1, "iz": +1, "z": +1}
    good = {(p, g): 0.3 * s for p, s in sign.items() for g in ("PSF", "extended")}
    P = pd.DataFrame(dict(r_true=[20.0] * 100, n_unobs=[0] * 98 + [1, 1]))
    sc = M.score(_ct(good), _res([("giz", "extended", 500, 0.02, 0.4), ("none", "extended", 120, 0.0, 1.3)]), None, P).set_index("id")
    assert sc.loc["P1", "holds"] is True or sc.loc["P1", "holds"] == True  # noqa: E712
    assert sc.loc["P2", "holds"] == True and sc.loc["P3", "holds"] == True and sc.loc["P4", "holds"] == True and sc.loc["P5", "holds"] == True  # noqa: E712
    # one cell opposite is allowed, two are not
    one = {**good, ("iz", "PSF"): -0.3}
    two = {**one, ("z", "extended"): -0.3}
    assert M.score(_ct(one), _res([]), None, P).set_index("id").loc["P1", "holds"] == True  # noqa: E712
    assert M.score(_ct(two), _res([]), None, P).set_index("id").loc["P1", "holds"] == False  # noqa: E712
    assert M.score(_ct({k: v for k, v in list(good.items())[:5]}), _res([]), None, P).set_index("id").loc["P1", "holds"] == "not judged"  # five judged cells: fewer than six
    # P2: one cell with >= 300 objects in both halves whose constants differ by 0.12 breaks it; cells under 300 are not judged
    ct = _ct(good)
    ct.loc[(ct.pattern == "giz") & (ct.group == "PSF"), "const_E_stability_only"] += 0.12
    assert M.score(ct, _res([]), None, P).set_index("id").loc["P2", "holds"] == False  # noqa: E712
    ct.loc[(ct.pattern == "giz") & (ct.group == "PSF"), ["n_F", "n_E"]] = 200
    assert M.score(ct, _res([]), None, P).set_index("id").loc["P2", "holds"] == True  # noqa: E712
    # P3: 0.12 passes for a cell of 100 objects (limit 0.15), fails for a cell of 400 (limit 0.10)
    ok = M.score(_ct(good), _res([("giz", "extended", 100, 0.12, 0.3)]), None, P).set_index("id")
    bad = M.score(_ct(good), _res([("giz", "extended", 400, 0.12, 0.3)]), None, P).set_index("id")
    assert ok.loc["P3", "holds"] == True and bad.loc["P3", "holds"] == False  # noqa: E712
    # P4 needs a width of 0.8; an empty cell is not judged. P5: 3 % or more of the objects with an unobserved band fails
    assert M.score(_ct(good), _res([("none", "extended", 60, 0.0, 0.5)]), None, P).set_index("id").loc["P4", "holds"] == False  # noqa: E712
    assert M.score(_ct(good), _res([]), None, P).set_index("id").loc["P4", "holds"] == "not judged"
    many = pd.DataFrame(dict(r_true=[20.0] * 100, n_unobs=[0] * 96 + [2] * 4))
    assert M.score(_ct(good), _res([]), None, many).set_index("id").loc["P5", "holds"] == False  # noqa: E712


def test_the_addendum_tables_describe_region_concentration_the_bootstrap_interval_and_the_none_cell(tmp_path):
    names = [f"r{i:03d}" for i in range(24)]
    root = make_sample(tmp_path, names, seed=10)
    P = M.load({"t": str(root)}, {"t": str(root / "arms.csv")})
    half = M.M3.split_regions(P.region.unique())
    Q = P.merge(half[["region", "half"]], on="region")
    F, E = Q[(Q.half == "F") & Q["pop"]], Q[(Q.half == "E") & Q["pop"]]
    ct = M.constants_table(F, E)
    h = M.cell_heterogeneity(F).set_index(["pattern", "group"])
    g = h.loc[("giz", "extended")]
    assert g.n == (F.pattern.eq("giz") & F.group.eq("extended")).sum() and g.n_regions == 12 and 1 / 12 <= g.top1_share < 0.2 and g.top3_share >= g.top1_share
    assert h.loc[("gi", "PSF"), "n"] == 0 and abs(g.region_median_of_const - 0.90) < 0.03 and g.region_iqr_of_const < 0.05  # the built-in offset is the same in every region
    b = M.constants_boot(F, ct, n_boot=200).set_index(["pattern", "group"])
    r = b.loc[("giz", "extended")]
    assert r.ci95_lo <= r.const_F <= r.ci95_hi and r.ci95_width < 0.05 and abs(r.const_E_stability_only - r.const_F) < 0.02 and isinstance(r.E_inside_interval, (bool, np.bool_))  # the interval is narrow here (the sample has no region effect), so E may lie just outside it
    assert ("gi", "PSF") not in b.index  # a cell under 30 objects has no interval
    again = M.constants_boot(F, ct, n_boot=200).set_index(["pattern", "group"])
    assert b.equals(again)  # fixed seed
    n = M.none_population(F)
    assert n.loc[n.group == "all", "n"].iloc[0] == 0 and (n.n == 0).all()  # no object of the synthetic sample has a pattern 'none'

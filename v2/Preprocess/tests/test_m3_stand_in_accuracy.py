"""benchmark/lowlat_qso/m3_stand_in_accuracy.py (M3, PROGRAM_OWN_CRITERIA 10.3): synthetic photometry with a known r, no pipeline run, no label."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
TOOL = V2 / "benchmark" / "lowlat_qso" / "m3_stand_in_accuracy.py"
LS = "desi_legacy_surveys_dr10__"
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Preprocess"))
spec = importlib.util.spec_from_file_location("m3_stand_in_accuracy", TOOL)
M3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M3)


def _flux(m):
    return 10 ** ((22.5 - m) / 2.5)


def make_region(rng, n=400, a=0.2, b=0.55, scatter=0.03, depth=24.6, colour_spread=0.45):
    """n objects: i uniform in 20-23.2, g - i drawn wide, r = i + a + b (g - i) + scatter (the truth the (b) fit must find); a band is a flux with Gaussian noise of 1 sigma depth ``depth``."""
    typ = rng.choice(["PSF", "REX", "EXP"], size=n, p=[0.4, 0.4, 0.2])
    i = rng.uniform(20.0, 23.2, n)
    gi = rng.normal(0.8, colour_spread, n)
    g = i + gi
    r = i + a + b * gi + rng.normal(0, scatter, n)
    z = i - rng.normal(0.35, 0.15, n)
    w1 = z - rng.normal(0.9, 0.5, n)
    w2 = w1 - rng.normal(0.3, 0.2, n)
    sig = _flux(depth)
    d = {f"{LS}type": typ, "parent_object_id": [None] * n}
    for name, m in zip(("g", "r", "i", "z", "w1", "w2"), (g, r, i, z, w1, w2)):
        f = _flux(m) + rng.normal(0, sig, n)
        d[f"{LS}flux_{name}"] = f
        d[f"{LS}flux_ivar_{name}"] = np.full(n, 1 / sig**2)
        d[f"{LS}mw_transmission_{name}"] = rng.uniform(0.85, 1.0, n)
    return pd.DataFrame(d)


def make_sample(root: Path, names, seed=1, **kw):
    rng = np.random.default_rng(seed)
    for nm in names:
        d = root / "var" / "none" / nm
        d.mkdir(parents=True)
        make_region(rng, **kw).to_csv(d / "classified_objects.csv", index=False)
    pd.DataFrame(dict(arm="B_control", region=list(names), brickname=list(names), ra=0.0, dec=0.0)).to_csv(root / "arms.csv", index=False)
    return root


def test_the_split_is_by_the_sha256_of_the_region_name_half_and_half_and_does_not_depend_on_the_order():
    names = [f"r{i:03d}" for i in range(120)]
    s1 = M3.split_regions(names)
    s2 = M3.split_regions(list(reversed(names)))
    assert s1.equals(s2) and (s1.half == "F").sum() == 60 and (s1.half == "E").sum() == 60
    assert s1.sha256.is_monotonic_increasing and s1.half.tolist()[:4] == ["F", "E", "F", "E"]


def test_the_mag_edges_are_those_of_the_qso_prior_table_and_the_r_edges_those_of_the_class_table():
    s = importlib.util.spec_from_file_location("qso_options_m3", V2 / "Preprocess" / "qso_options.py")
    q = importlib.util.module_from_spec(s)
    s.loader.exec_module(q)
    assert tuple(M3.MAG_EDGES) == tuple(q.MAG_EDGES)
    assert np.allclose(M3.R_EDGES, np.arange(16, 25.5, 0.5))


def test_method_a_is_the_function_of_ls_bands_and_the_fit_of_b_finds_the_relation_it_was_given(tmp_path):
    root = make_sample(tmp_path, [f"r{i:03d}" for i in range(20)], a=0.2, b=0.55)
    P = M3.load({"t": str(root)}, {"t": str(root / "arms.csv")})
    h = M3.split_regions(P.region.unique())
    P = P.merge(h[["region", "half"]], on="region")
    fit = M3.fit_b(P[P.half == "F"]).set_index("group")
    for g in ("extended", "PSF"):
        assert fit.loc[g, "n"] > 100
        # g and i are measured with noise (S/N >= 3 selects), so the slope is within a few hundredths of the one built in
        assert abs(fit.loc[g, "alpha"] - 0.2) < 0.06 and abs(fit.loc[g, "beta"] - 0.55) < 0.06
    # (a) is the function itself: the column is what ``stand_in_r`` returns for the same table
    import ls_bands as LB

    c = pd.read_csv(root / "var" / "none" / "r000" / "classified_objects.csv")
    assert np.allclose(M3.photometry(c).m_a, LB.stand_in_r(c), equal_nan=True)


def test_a_wide_colour_range_makes_b_narrower_than_a_and_the_four_predictions_are_scored(tmp_path):
    root = make_sample(tmp_path, [f"r{i:03d}" for i in range(40)], colour_spread=0.6)
    P = M3.load({"t": str(root)}, {"t": str(root / "arms.csv")})
    h = M3.split_regions(P.region.unique())
    res = M3.measure(P, h, k=15)
    s = res["sets"]["B2"]
    assert len(s) > 500
    wa = M3.stats(s.r_a - s.r_true)["width"]
    wb = M3.stats(s.r_b - s.r_true)["width"]
    assert wb < 0.5 * wa  # the stand-in is a per-type constant of the colour; (b) follows the colour of the object
    assert not res["sets"]["C"].r_c.isna().any() and len(res["sets"]["C"]) > 300
    # the by-z table keeps its ``set`` and ``group`` columns (pandas 3 ``groupby.apply`` dropped them in the first run of 2026-12-06) and each block runs in z-bin order
    bz = res["tables"]["residuals_by_z.csv"]
    assert list(bz.columns[:2]) == ["set", "group"] and {"B2", "C"} <= set(bz["set"]) and {"PSF", "extended"} <= set(bz["group"])
    for _, g in bz.groupby(["set", "group"], sort=False):
        order = [M3.ZBIN_ORDER.index(z) for z in g["zbin"].drop_duplicates()]
        assert order == sorted(order)
    boot = M3._boot_stats(res["sets"], res["seen"], np.array(sorted(res["E"].region.unique())), np.random.default_rng(1), 30)
    sc = M3.score(res, boot).set_index("id")
    assert list(sc.index) == ["G1", "G2", "G3", "G4"]
    assert bool(sc.loc["G1", "holds"]) is True


def test_nothing_of_half_e_enters_the_fit_or_the_neighbours(tmp_path):
    """Replacing the photometry of the E regions changes no coefficient of (b) and no training object of (c)."""
    names = [f"r{i:03d}" for i in range(24)]
    root = make_sample(tmp_path / "one", names, seed=3)
    P1 = M3.load({"t": str(root)}, {"t": str(root / "arms.csv")})
    h = M3.split_regions(P1.region.unique())
    other = make_sample(tmp_path / "two", names, seed=3)
    rng = np.random.default_rng(99)
    for r in h[h.half == "E"].region:  # the E regions get other photometry
        make_region(rng).to_csv(other / "var" / "none" / r / "classified_objects.csv", index=False)
    P2 = M3.load({"t": str(other)}, {"t": str(other / "arms.csv")})
    r1, r2 = M3.measure(P1, h), M3.measure(P2, h)
    assert r1["tables"]["fit_b.csv"].equals(r2["tables"]["fit_b.csv"])
    assert r1["tables"]["knn_train.csv"].equals(r2["tables"]["knn_train.csv"])


def test_the_command_line_writes_the_tables_the_scored_predictions_and_run_info(tmp_path):
    root = make_sample(tmp_path / "in", [f"r{i:03d}" for i in range(16)], seed=5)
    out = tmp_path / "out"
    p = subprocess.run([sys.executable, str(TOOL), "--cones", f"t={root}", "--arms", f"t={root / 'arms.csv'}", "--out", str(out), "--boot", "20"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-2000:]
    for f in ("split.csv", "fit_b.csv", "knn_train.csv", "residuals_pooled.csv", "residuals_by_z.csv", "residuals_by_combo.csv", "bin_change.csv", "application.csv", "predictions_scored.csv", "objects_E.csv.gz", "run_info.json"):
        assert (out / f).exists(), f
    assert json.loads((out / "run_info.json").read_text())["status"] == "ok"
    sc = pd.read_csv(out / "predictions_scored.csv")
    assert sc.id.tolist() == ["G1", "G2", "G3", "G4"]
    # a table without any class column is enough: the tool reads photometry only
    assert not any("class" in c.lower() for c in pd.read_csv(root / "var" / "none" / "r000" / "classified_objects.csv").columns)

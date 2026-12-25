"""Synthetic-table tests of the offline reconstruction tool (``v2/benchmark/lowlat_qso/posthoc_gates/replay_reconstruct``).

No stored value of ``validation-data`` is opened here: every table is made by this file.  The "stored world" is self-consistent (stored P, p_*, labels are what the
code under test itself outputs on the full table), so an exact reproduction is the expected answer, and every deviation is put in on purpose.
The mutation harness (``mutation_check.py`` next to the tool) runs this file against mutated copies of the tool; a mutation is "killed" when a test here fails.
"""
from __future__ import annotations

import ast
import builtins
import csv
import errno
import gc
import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import types
import weakref
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve()
PRE = HERE.parents[1]  # v2/Preprocess
RECON = Path(os.environ.get("RECON_LIB_DIR") or HERE.parents[2] / "benchmark" / "lowlat_qso" / "posthoc_gates" / "replay_reconstruct")
sys.path.insert(0, str(RECON))
import picked_columns as PC  # noqa: E402
import recon_field as F  # noqa: E402
import recon_io as IO  # noqa: E402
import recon_lib as L  # noqa: E402
import recon_run as R  # noqa: E402
import reconstruct as RC  # noqa: E402


# ----------------------------------------------------------------------------------------------------------------- guards
@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Nothing here may reach a network: sockets refuse in this process, and a child ``git`` may only use the ``file`` transport."""

    def refuse(*a, **k):
        raise OSError("blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    for k in [k for k in os.environ if k.startswith("V2_")]:
        monkeypatch.delenv(k, raising=False)


def test_guard_blocks_sockets_and_non_file_git_transports():
    with pytest.raises(OSError):
        socket.create_connection(("192.0.2.1", 80), timeout=1)
    r = subprocess.run(["git", "ls-remote", "https://example.invalid/none.git"], capture_output=True, text=True)
    assert r.returncode != 0 and "not allowed" in r.stderr


# --------------------------------------------------------------------------------------------------------- synthetic data
def rule_keys():
    m = json.load(open(PRE / "fusion_weights.json"))
    return sorted(k for k in m["coef"] if not k.startswith(("AST-GAL", "AST-EXT")))


def items_for(rng, keys, n_items):
    out = []
    for k in rng.choice(keys, size=n_items, replace=False):
        rid, cls = k.rsplit(":", 1)
        out.append({"rule_id": rid, "class": cls, "kind": "binary_evidence", "score": float(rng.uniform(0.3, 0.95)), "raw_score": float(rng.uniform(0.3, 0.95))})
    return out


def crowded_field(seed=0, n_a=400, n_b=600, n_far=300, ev_a=10, ev_b=10, ev_far=6, empty_a=4, gaia=True):
    """A field with a very dense cluster A (density prior 0.002: ``gaia_point_star`` crowded; BGS not covered), a moderately dense cluster B (covered) and a
    sparse rest F.  Only 26 rows carry evidence: the density of an evidence-only table is nothing like the density of the field.
    ``gaia=False``: the table has no ``gaia_dr3__*`` column at all (the real field ``bngp_207m05`` has none); the evidence rows are the same ones."""
    rng = np.random.default_rng(seed)
    keys = rule_keys()
    parts = []
    for ra0, sig, n, region in ((150, 0.005, n_a, "A"), (152, 0.05, n_b, "B")):
        parts.append(pd.DataFrame({"ra": ra0 + rng.normal(0, sig, n), "dec": 2 + rng.normal(0, sig, n), "region": region}))
    parts.append(pd.DataFrame({"ra": 154 + rng.uniform(-1, 1, n_far), "dec": 2 + rng.uniform(-1, 1, n_far), "region": "F"}))
    df = pd.concat(parts, ignore_index=True)
    n = len(df)
    df["object_id"] = [f"obj{i:05d}" for i in range(n)]
    G = np.where(df.region == "A", rng.uniform(18.2, 18.9, n), np.where(df.region == "B", rng.uniform(18.3, 19.5, n), rng.uniform(14, 18.5, n)))
    df["gaia_dr3__phot_g_mean_mag"] = np.where(rng.random(n) < 0.85, G, np.nan)
    df["catalogs"] = "Gaia DR3|DESI Legacy Surveys DR10"
    df["desi_legacy_surveys_dr10__type"] = np.where(df.region == "F", "PSF", "REX")
    for b, m in (("g", 18.0), ("r", 17.5), ("z", 17.0)):
        df[f"desi_legacy_surveys_dr10__flux_{b}"] = 10 ** ((22.5 - (m + rng.normal(0, 0.3, n))) / 2.5)
    df["std_mag__ls_r"] = np.where(rng.random(n) < 0.7, rng.uniform(15, 21, n), np.nan)
    df["std_mag__ps1_r"] = np.where(rng.random(n) < 0.7, rng.uniform(15, 21, n), np.nan)
    df["std_mag__sdss_r"] = np.where(rng.random(n) < 0.5, rng.uniform(15, 21, n), np.nan)
    df["primary_class"], df["classification_status"], df["classification_basis"], df["parent_object_id"] = "STAR", "CLASSIFIED", "evidence", ""

    def pick(region, k):
        idx = df.index[(df.region == region) & df.gaia_dr3__phot_g_mean_mag.notna()].to_numpy()
        return rng.choice(idx, size=k, replace=False)

    sel = np.concatenate([pick("A", ev_a), pick("B", ev_b), pick("F", ev_far)])
    ev = pd.DataFrame({"object_id": df.object_id.to_numpy()[sel]})
    ev["evidence_json"] = ["[]" if (df.region[i] == "A" and j < empty_a) else json.dumps(items_for(rng, keys, int(rng.integers(1, 4)))) for j, i in enumerate(sel)]
    return df.drop(columns=["region"] + ([] if gaia else ["gaia_dr3__phot_g_mean_mag"])), ev


class World:
    """base: input columns; stored: base + stored labels; ev_blind / ev_full: evidence files with stored P / p_*; objects: the 5" file; qopt: qso_options_blind."""


def make_world(V, work, seed=0, **kw):
    w = World()
    base, ev = crowded_field(seed, **kw)
    out_cols = ["primary_class", "classification_status", "classification_basis", "parent_object_id"]
    w.base = base.drop(columns=out_cols)
    t, pos, _ = L.build_table(base, ev)
    full, _ = L.run_stage5(V, t, work)
    w.stored = base.copy()
    for c in ("primary_class", "classification_status", "classification_basis"):
        w.stored[c] = full[c].to_numpy()
    w.ev_blind = ev.copy()
    for c in (*L.PT_COLS, *L.P_COLS):
        w.ev_blind[c] = full[c].to_numpy()[pos]
    w.ev_blind = w.ev_blind[["object_id", "evidence_json", *L.P_COLS, *L.PT_COLS]]
    w.qopt = pd.DataFrame({"object_id": base.object_id, "ra": base.ra, "dec": base.dec, "r": L.r_chain(V, t), "base_class": full["primary_class"].to_numpy()})
    # the 5" file: the evidence rows + 30 more rows; its stored values are what the code gives with the blind table as the density reference
    ids = list(ev.object_id) + list(base.object_id[:30])
    ids = list(dict.fromkeys(ids))
    obj = base[base.object_id.isin(ids)].reset_index(drop=True)
    to, pos_o, _ = L.build_table(obj, ev)
    ref = base.reindex(columns=["ra", "dec", "gaia_dr3__phot_g_mean_mag"])
    fo, _ = L.run_stage5(V, to, work, density_ref=ref)
    w.objects = obj.copy()
    for c in ("primary_class", "classification_status", "classification_basis"):
        w.objects[c] = fo[c].to_numpy()
    w.objects["parent_object_id"] = ""
    w.ev_full = ev.copy()
    for c in (*L.PT_COLS, *L.P_COLS):
        w.ev_full[c] = fo[c].to_numpy()[pos_o]
    w.ev_full = w.ev_full[["object_id", "evidence_json", *L.P_COLS, *L.PT_COLS]]
    return w


def inputs_of(w, fast=True):
    ids = set(w.ev_blind.object_id)
    rows = w.base[w.base.object_id.isin(ids)] if fast else w.base
    light = w.stored[[c for c in F.LIGHT_COLS if c in w.stored.columns]]
    return R.FieldInputs(blind_rows=rows.reset_index(drop=True), blind_light=light, objects=w.objects, ev_blind=w.ev_blind, ev_full=w.ev_full, qopt=w.qopt)


@pytest.fixture(scope="module")
def V():
    return L.Version("cur", PRE)


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return tmp_path_factory.mktemp("work")


@pytest.fixture(scope="module")
def world(V, work):
    return make_world(V, work)


# ------------------------------------------------------------------------------------------------------------ A. bit compare
def test_same_bits_nan_equals_nan_and_one_ulp_differs():
    x = np.array([1.0, np.nan, 0.0, 0.5, np.inf])
    y = x.copy()
    y[0] = np.nextafter(1.0, 2.0)
    y[2] = -0.0
    s = L.same_bits(x, y)
    assert s.tolist() == [False, True, False, True, True]  # NaN == NaN; 1 ulp apart differs; +0.0 and -0.0 differ in bits
    other_nan = np.array([np.nan]).view(np.uint64) | np.uint64(1)  # a NaN with another payload is still NaN
    assert L.same_bits(np.array([np.nan]), other_nan.view(np.float64)).tolist() == [True]


def test_compare_float_counts_and_ulp_diagnostics():
    a = np.array([1.0, 2.0, np.nan, 4.0, 5.0, np.inf])
    b = np.array([np.nextafter(1.0, 2.0), 2.0, 3.0, np.nextafter(np.nextafter(4.0, 5.0), 5.0), 5.5, 1.0])
    r = L.compare_float(a, b)
    assert r["n"] == 6 and r["n_same_bits"] == 1
    assert r["n_diff_bits"] == 5 and r["n_nan_one_side"] == 1 and r["n_nonfinite_other"] == 1
    assert r["n_within_1ulp"] == 1 and r["max_ulp"] > 2  # 5.0 vs 5.5 is far
    assert r["max_abs_diff"] == pytest.approx(0.5)


def test_bit_comparison_is_not_a_tolerance():
    """A value one ulp away is NOT the same (a tolerance would pass it): this is what the question asks."""
    x = np.array([0.123456789, 1e-300, 7.0])
    y = np.nextafter(x, np.inf)
    assert not L.same_bits(x, y).any()
    assert L.compare_float(x, y)["n_same_bits"] == 0
    assert L.compare_float(x, y)["n_within_1ulp"] == 3


def test_same_str_missing_equals_missing_and_exact():
    a, b = ["STAR", None, "QSO", "GALAXY"], ["STAR", np.nan, "QSO ", "galaxy"]
    assert L.same_str(a, b).tolist() == [True, True, False, False]


# ------------------------------------------------------------------------------------------------------------- B. recorder
def frame():
    return L.RecordingFrame({"a": [1, 2, 3], "b": [4.0, 5.0, 6.0], "c": ["x", "y", "z"]})


def test_recorder_notes_getitem_contains_get_and_absent_names():
    rec = L.Recorder()
    df = frame()
    with rec.active():
        df["a"]
        "b" in df
        "zz" in df  # absent column: recorded as not present
        df.get("c")
        df.get("nope")
        df[["a", "b"]]
        name = "g" + "_".join(["", "r"])  # a name made at run time (an f-string in the code under test)
        f"x{name}" in df
    ev = {(n, k, p) for n, k, p, _ in rec.rows()}
    assert ("a", "getitem", True) in ev and ("b", "contains", True) in ev
    assert ("zz", "contains", False) in ev and ("nope", "get", False) in ev and ("c", "get", True) in ev
    assert ("b", "getitem", True) in ev  # a list of names
    assert any(n.startswith("xg") and k == "contains" and not p for n, k, p in ev)
    assert ("c", "getitem", True) not in ev  # DataFrame.get does not also count as a getitem


def test_recorder_is_inherited_by_copies_and_partial_tables():
    rec = L.Recorder()
    df = frame()
    mask = np.array([True, False, True])
    with rec.active():
        df.copy()["a"]
        df[mask]["b"]
        df[mask].copy().get("c")
        sub = df[mask]
        "a" in sub
        pd.concat([df, pd.DataFrame({"d": [0, 0, 0]})], axis=1)["a"]
        df.iloc[:2]["b"]
        df.reset_index(drop=True)["c"]
        df.drop(columns=["c"]).copy()["a"]
    kinds = collections_counter(rec)
    assert kinds[("a", "getitem")] >= 3 and kinds[("b", "getitem")] >= 2 and kinds[("c", "get")] == 1 and kinds[("a", "contains")] == 1
    assert kinds[("c", "getitem")] == 1  # reset_index(...)["c"]
    assert isinstance(df[mask], L.RecordingFrame) and isinstance(df.copy(), L.RecordingFrame)


def collections_counter(rec):
    import collections

    c = collections.Counter()
    for n, k, p, cnt in rec.rows():
        c[(n, k)] += cnt
    return c


def test_recorder_is_off_outside_active_and_what_it_does_not_see_is_pinned():
    """Observed with pandas 3.0.5 and 3.1.0: attribute access and ``.loc[:, name]`` reach ``__getitem__`` inside pandas and ARE recorded (the pre-registration
    listed them as holes); ``.loc[:, [names]]``, ``.filter``, ``.iloc``, ``.columns``, ``.items``, ``to_numpy``, ``apply`` and the whole-table readers are NOT
    (``facts/unrecorded_access_*.csv`` lists them statically).  Pinned here so that a pandas change that alters it is noticed."""
    rec = L.Recorder()
    df = frame()
    df["a"]  # not active
    assert rec.rows() == []
    seen = {}
    for label, fn in {
        "attr": lambda: df.a, "loc_name": lambda: df.loc[:, "b"], "loc_list": lambda: df.loc[:, ["a", "b"]], "filter": lambda: df.filter(items=["a"]),
        "columns": lambda: list(df.columns), "iloc": lambda: df.iloc[:, 0], "items": lambda: list(df.items()), "to_numpy": lambda: df.to_numpy(),
        "apply": lambda: df.apply(lambda r: 1, axis=1), "to_dict": lambda: df.to_dict(), "itertuples": lambda: list(df.itertuples()),
    }.items():
        r = L.Recorder()
        with r.active():
            fn()
        seen[label] = bool(r.rows())
    assert seen == {"attr": True, "loc_name": True, "loc_list": False, "filter": False, "columns": False, "iloc": False, "items": False, "to_numpy": False,
                    "apply": False, "to_dict": False, "itertuples": False}
    assert L.RecordingFrame._ACTIVE is None


# ------------------------------------------------------------------------------------------------------ C. engine on tables
def test_build_table_drops_stage5_outputs_pairs_evidence_and_counts_unpaired():
    base, ev = crowded_field(1, n_a=30, n_b=30, n_far=20, ev_a=3, ev_b=3, ev_far=3, empty_a=1)
    base["p_star"], base["likelihood_qso"], base["field_prior_star"] = 0.1, 0.2, 0.3
    base["prior_gaia_density"], base["prior_layer"] = 7.0, "legacy"  # Stage 5 writes prior_* columns too (05_likelihood_vectors.py, the detail block)
    ev = pd.concat([ev, pd.DataFrame({"object_id": ["nope1", "nope1"], "evidence_json": ["[]", "[]"]})], ignore_index=True)
    t, pos, info = L.build_table(base, ev)
    for c in ("primary_class", "classification_status", "classification_basis", "p_star", "likelihood_qso", "field_prior_star", "prior_gaia_density", "prior_layer"):
        assert c not in t.columns
    assert set(info["dropped_output_columns"]) >= {"prior_gaia_density", "prior_layer", "p_star", "likelihood_qso", "field_prior_star"}
    assert "parent_object_id" in t.columns  # not a Stage 5 output name
    assert info["n_unpaired"] == 2 and info["n_dup_evidence_ids"] == 1
    assert (pos[:-2] >= 0).all() and (pos[-2:] == -1).all()
    ids = t.object_id.to_numpy()
    assert (ids[pos[:-2]] == ev.object_id.to_numpy()[:-2]).all()
    assert (t.evidence_json.to_numpy()[pos[:-2]] == ev.evidence_json.to_numpy()[:-2]).all()
    other = np.ones(len(t), bool)
    other[pos[:-2]] = False
    assert (t.evidence_json.to_numpy()[other] == "[]").all()


def test_apply_arm_fills_only_what_the_arm_names_and_never_changes_the_input():
    base, _ = crowded_field(1, n_a=20, n_b=20, n_far=20, ev_a=2, ev_b=2, ev_far=2, empty_a=1)
    t, _, _ = L.build_table(base, None)
    before = t.copy()
    assert L.apply_arm(t, "N") is t
    s3, s2 = L.apply_arm(t, "S3"), L.apply_arm(t, "S2")
    assert (s3["ls_r_mag"].to_numpy() == t["std_mag__ls_r"].to_numpy()).sum() == t["std_mag__ls_r"].notna().sum()
    assert "sdss_dr18_photoobj__r" in s3.columns and "sdss_dr18_photoobj__r" not in s2.columns
    assert "pan_starrs1_dr2_meanobject__rMeanPSFMag" in s2.columns
    o = L.apply_arm(t, "O", np.arange(len(t), dtype=float))
    assert o["ls_r_mag"].tolist() == list(np.arange(len(t), dtype=float))
    with pytest.raises(L.ReconError):
        L.apply_arm(t, "O", None)
    for wrong in (np.arange(len(t) - 1, dtype=float), np.arange(len(t) + 1, dtype=float)):  # one value per table row, no more and no less
        with pytest.raises(L.ReconError):
            L.apply_arm(t, "O", wrong)
    with pytest.raises(L.ReconError):
        L.apply_arm(t, "X")
    pd.testing.assert_frame_equal(t, before)


def test_clean_env_halts_on_any_v2_variable(monkeypatch):
    L.assert_clean_env()
    monkeypatch.setenv("V2_QSO_OPTIONS", "c8")
    with pytest.raises(L.ReconError):
        L.assert_clean_env()


def test_density_copies_found_and_count_rule(V, world):
    labels = [lab for lab, _, _ in V.copies()]
    assert sorted(labels) == ["BGS.QSO_OPT", "QSO_OPT", "SPARSE.QSO_OPT"]
    ref = world.base[["ra", "dec", "gaia_dr3__phot_g_mean_mag"]]
    with pytest.raises(L.ReconError):
        with L.DensityInjection(V, ref, expected_copies=4):
            pass
    with L.DensityInjection(V, ref, expected_copies=3) as d:
        assert len(d.labels) == 3


def test_two_versions_of_one_tree_in_one_process_do_not_see_each_others_copies(V):
    others = [L.Version(f"second_instance_{i}", PRE) for i in range(2)]  # alive at the same time as V
    sets = [V.copies()] + [o.copies() for o in others]
    for c in sets:
        assert sorted(lab for lab, _, _ in c) == ["BGS.QSO_OPT", "QSO_OPT", "SPARSE.QSO_OPT"]  # no ``gc:`` label: nobody counts a stranger's copy
    ids = [{id(m) for _, m, _ in c} for c in sets]
    assert not (ids[0] & ids[1]) and not (ids[0] & ids[2]) and not (ids[1] & ids[2])


def test_a_copy_held_only_outside_the_stage5_attributes_is_still_found_by_the_load_snapshot():
    v = L.Version("hidden_copy", PRE)
    keep = v.s5.QSO_OPT
    del v.s5.QSO_OPT  # no attribute path leads to it any more; only ``v._created`` (and ``keep``) hold it
    labels = [lab for lab, m, _ in v.copies()]
    assert len(labels) == 3 and sum(lab.startswith("gc:") for lab in labels) == 1
    assert keep in [m for _, m, _ in v.copies()]


def test_a_copy_loaded_during_the_run_stops_the_run_and_every_patch_is_restored(V, work, world):
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    ref = world.base[["ra", "dec", "gaia_dr3__phot_g_mean_mag"]]
    real_run, keep = V.s5.run, []
    saved = [(m, f, getattr(m, f)) for _, m, f in V.copies()]

    def sneaky(*a, **k):
        spec = importlib.util.spec_from_file_location("late_qso_options", PRE / "qso_options.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        keep.append(m)  # a copy nobody swapped, alive after the run
        return real_run(*a, **k)

    V.s5.run = sneaky
    try:
        with pytest.raises(L.ReconError, match="during the run"):
            L.run_stage5(V, t.iloc[pos], work, density_ref=ref, stored_P=np.full((len(pos), 3), 1 / 3), has_P=np.ones(len(pos), bool))
    finally:
        V.s5.run = real_run
    assert keep and all(getattr(m, f) is orig for m, f, orig in saved)


def _drop_a_version():
    """A Version nobody holds any more: its copies stay alive as unreachable cycles until the collector runs.  Weak references to them."""
    before = [weakref.ref(m) for m in L.live_density_modules(PRE)]
    old = {id(r()) for r in before if r() is not None}
    v = L.Version("dropped", PRE)
    return [weakref.ref(m) for _, m, _ in v.copies() if id(m) not in old]


def test_a_copy_that_was_alive_at_the_start_of_the_run_keeps_its_address_until_the_end(V, world):
    """2.73.0 (CI run 51760977004): the start list held ``id()`` numbers only.  The collector freed an unreachable copy during the run, the late copy got its address and was taken for the old one
    (Python: an id is unique only among objects that exist at the same time).  Whether an address is given again depends on the allocator, so this test asks for the cause: no counted copy may be freed."""
    ref = world.base[["ra", "dec", "gaia_dr3__phot_g_mean_mag"]]
    gc.collect()
    gc.disable()
    try:
        dropped = _drop_a_version()
        assert len(dropped) == 3 and all(r() is not None for r in dropped)
        with L.DensityInjection(V, ref, expected_copies=3):
            gc.collect()
            assert all(r() is not None for r in dropped)  # still there: no new module can get one of these addresses
        gc.collect()
        assert all(r() is None for r in dropped)  # and the injection does not keep them after the run
    finally:
        gc.enable()


def test_a_copy_that_was_alive_before_a_version_was_loaded_keeps_its_address_during_the_load(monkeypatch):
    """The same for the before / after comparison of ``Version``: a new copy at the address of a freed one would not be counted as this Version's."""
    real, alive = L.live_density_modules, []
    gc.collect()
    gc.disable()
    try:
        dropped = _drop_a_version()
        calls = []

        def scan(root):
            calls.append(1)
            if len(calls) == 2:  # the scan after the load
                gc.collect()
                alive.extend(r() is not None for r in dropped)
            return real(root)

        monkeypatch.setattr(L, "live_density_modules", scan)
        v = L.Version("loaded_after", PRE)
        assert alive == [True] * 3 and len(v._created) == 3
        gc.collect()
        assert all(r() is None for r in dropped)
    finally:
        gc.enable()


def test_stored_p_is_injected_exactly_used_is_kept_and_csv_keeps_every_bit(V, work):
    """3000 rows of random doubles go in as the fusion output and come back through the output CSV bit for bit (needs the exact float parsing of ``L.exact_float_kwargs``)."""
    rng = np.random.default_rng(5)
    n = 3000
    t = pd.DataFrame({"object_id": [f"i{i}" for i in range(n)], "evidence_json": "[]", "ra": 10 + rng.random(n), "dec": 1 + rng.random(n)})
    P = rng.random((n, 3)) * np.array([1, 1e-3, 1e-7])
    has = np.ones(n, bool)
    has[::7] = False
    real, _ = L.run_stage5(V, t, work)
    res, info = L.run_stage5(V, t, work, stored_P=P, has_P=has)
    got = res[list(L.PT_COLS)].to_numpy()
    assert L.same_bits(got[has], P[has]).all()
    assert L.same_bits(got[~has], real[list(L.PT_COLS)].to_numpy()[~has]).all()  # rows without a stored P keep the code's own value
    assert info["fuse_swapped"] == has.sum() and info["fuse_calls"] >= 1


def test_injecting_the_codes_own_p_back_is_the_identity_on_every_output_column(V, work, world):
    """Identity check of the injection: the fused P of a plain run, put back through ``fuse_many``, changes no output column of the evidence rows (so ``used``
    and everything downstream of the injection point are the code's own)."""
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    plain, _ = L.run_stage5(V, t, work)
    P = np.full((len(t), 3), np.nan)
    P[:] = plain[list(L.PT_COLS)].to_numpy(float)
    has = np.ones(len(t), bool)
    back, info = L.run_stage5(V, t, work, stored_P=P, has_P=has)
    assert info["fuse_swapped"] == len(t)
    for c in sorted(L.OUT_KEEP):
        if c in plain.columns:
            a, b = plain[c], back[c]
            same = L.same_bits(a, b) if a.dtype.kind == "f" else L.same_str(a, b)
            assert same.all(), c


def test_run_stage5_restores_every_patch_even_when_the_run_fails(V, work, world):
    s5 = V.s5
    saved = (s5.fuse_many, s5.TABLE_IO.read_table, [(m, f, getattr(m, f)) for _, m, f in V.copies()])
    import scipy.spatial as sps

    tree = sps.cKDTree
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    ref = world.base[["ra", "dec", "gaia_dr3__phot_g_mean_mag"]]
    L.run_stage5(V, t.iloc[pos], work, density_ref=ref, stored_P=np.full((len(pos), 3), 1 / 3), has_P=np.ones(len(pos), bool))

    def check():
        assert s5.fuse_many is saved[0] and s5.TABLE_IO.read_table is saved[1] and sps.cKDTree is tree
        assert all(getattr(m, f) is orig for m, f, orig in saved[2])
        assert L.RecordingFrame._ACTIVE is None

    check()
    with pytest.raises(L.ReconError):  # fails while the injections are being entered
        L.run_stage5(V, t.iloc[pos], work, density_ref=ref, expected_copies=9, recorder=L.Recorder(),
                     stored_P=np.full((len(pos), 3), 1 / 3), has_P=np.ones(len(pos), bool))
    check()
    real_run = s5.run

    def boom(*a, **k):
        raise RuntimeError("stage 5 failed")

    s5.run = boom
    try:
        with pytest.raises(RuntimeError):  # fails inside run(), after every injection is in place
            L.run_stage5(V, t.iloc[pos], work, density_ref=ref, recorder=L.Recorder(), stored_P=np.full((len(pos), 3), 1 / 3), has_P=np.ones(len(pos), bool))
    finally:
        s5.run = real_run
    check()


def test_run_stage5_checks_that_the_output_rows_are_the_input_rows(V, work, world, monkeypatch):
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    tf = t.iloc[pos].reset_index(drop=True)
    real_run = V.s5.run

    def shuffled(evidence, out, *a, **k):
        real_run(evidence, out, *a, **k)
        d = pd.read_csv(out)
        d.iloc[::-1].to_csv(out, index=False)  # same rows, other order

    monkeypatch.setattr(V.s5, "run", shuffled)
    with pytest.raises(L.ReconError, match="not the input rows"):
        L.run_stage5(V, tf, work)


def test_run_stage5_does_not_touch_its_input(V, work, world):
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    tp = t.iloc[pos].reset_index(drop=True)
    before = tp.copy(deep=True)
    L.run_stage5(V, tp, work, recorder=L.Recorder())
    pd.testing.assert_frame_equal(tp, before)


# --------------------------------------------- D. the fast path (evidence rows + density reference) against the full-table path
OUT_NUM = [c for c in sorted(L.OUT_KEEP) if c not in ("object_id", "primary_class", "classification_status", "classification_basis", "best_candidate_class")]
OUT_STR = ["primary_class", "classification_status", "classification_basis", "best_candidate_class"]


def assert_same_outputs(a, b):
    for c in OUT_NUM:
        assert L.same_bits(a[c].to_numpy(float), b[c].to_numpy(float)).all(), c
    for c in OUT_STR:
        assert L.same_str(a[c], b[c]).all(), c


def full_and_fast(V, work, world, skip=()):
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    full, _ = L.run_stage5(V, t, work)
    tf = t.iloc[pos].reset_index(drop=True)
    ref = world.base.reindex(columns=["ra", "dec", "gaia_dr3__phot_g_mean_mag"])
    fast, info = L.run_stage5(V, tf, work, density_ref=ref, expected_copies=3, skip_density=skip)
    return full.iloc[pos].reset_index(drop=True), fast, info


def test_fast_path_equals_full_table_path_in_a_crowded_field_with_few_evidence_rows(V, work, world):
    """The registered synthetic test: ``gaia_point_star``, ``galaxy_test`` and ``run()`` give the same labels (and every output bit) on 26 evidence rows with a
    density reference as on the whole table of 1,300 rows."""
    full, fast, info = full_and_fast(V, work, world)
    assert_same_outputs(fast, full)
    assert info["density"]["trees_outside"] == 0 and info["density"]["trees_inside"] == 3
    assert set(info["density"]["calls"]) == {"QSO_OPT", "BGS.QSO_OPT", "SPARSE.QSO_OPT"}
    # the three sites are really exercised: sparse prior, BGS test and the Stage 5 position prior all decide labels here
    assert (full.classification_basis == "Gaia point-source counts").any() and (full.classification_basis == "Gaia star-galaxy test (DESI BGS)").any()


@pytest.mark.parametrize("label", ["QSO_OPT", "BGS.QSO_OPT", "SPARSE.QSO_OPT"])
def test_each_density_copy_matters_in_the_synthetic_field(V, work, world, label):
    """Guard on the synthetic table: not swapping ONE copy changes outputs (so the equality test above can tell a missed copy), and the tripwire sees its tree."""
    full, fast, info = full_and_fast(V, work, world, skip=(label,))
    changed = [c for c in OUT_NUM if not L.same_bits(fast[c].to_numpy(float), full[c].to_numpy(float)).all()] + [c for c in OUT_STR if not L.same_str(fast[c], full[c]).all()]
    assert "primary_class" in changed or "classification_basis" in changed, (label, changed)
    assert info["density"]["trees_outside"] >= 1


@pytest.mark.parametrize("label", ["QSO_OPT", "BGS.QSO_OPT", "SPARSE.QSO_OPT"])
def test_run_arm_stops_when_a_copy_builds_its_own_tree(V, work, world, label):
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    tf = t.iloc[pos].reset_index(drop=True)
    ref = world.base[["ra", "dec", "gaia_dr3__phot_g_mean_mag"]]
    PT = world.ev_blind[list(L.PT_COLS)].to_numpy(float)
    with pytest.raises(L.ReconError):
        R.run_arm(V, tf, "N", np.arange(len(tf)), np.ones(len(tf), bool), PT, ref, work, skip_density=(label,))


def test_few_gaia_rows_in_the_evidence_table_do_not_matter_with_a_reference(V, work, world):
    """6 evidence rows (<= 10 Gaia sources in an evidence-only table: the density would be NaN) still get the field's density through the reference."""
    small = make_world(V, work, seed=3, ev_a=2, ev_b=2, ev_far=2, empty_a=1)
    full, fast, _ = full_and_fast(V, work, small)
    assert_same_outputs(fast, full)
    t, pos, _ = L.build_table(small.base, small.ev_blind)
    tf = t.iloc[pos].reset_index(drop=True)
    nan_path, _ = L.run_stage5(V, tf, work)  # no reference: the NaN-density path
    assert not all(L.same_bits(nan_path[c].to_numpy(float), full[c].to_numpy(float)).all() for c in OUT_NUM)


def test_density_values_bracket_upper_reference_is_never_less_dense(V, world):
    rng = np.random.default_rng(2)
    q = pd.DataFrame({"object_id": [f"extra{i}" for i in range(50)], "ra": 150 + rng.normal(0, 0.005, 50), "dec": 2 + rng.normal(0, 0.005, 50)})
    qopt = pd.concat([world.qopt, q.assign(r=np.nan, base_class="STAR")], ignore_index=True)
    light = world.stored[[c for c in F.LIGHT_COLS if c in world.stored.columns]]
    lo, hi, n_extra = R.ref_tables(light, qopt)
    assert n_extra == 50 and len(hi) == len(lo) + 50
    t, pos, _ = L.build_table(world.base, world.ev_blind)
    d_lo, d_hi = R.density_values(V, t.iloc[pos], lo), R.density_values(V, t.iloc[pos], hi)
    fin = np.isfinite(d_lo) & np.isfinite(d_hi)
    assert fin.any() and (d_hi[fin] >= d_lo[fin]).all() or (d_hi[fin] <= d_lo[fin]).all()  # monotone in one direction (era: prior, now: rho)
    assert (~L.same_bits(d_lo, d_hi)).any()  # cluster A rows see the 50 extra neighbours


G_COL = "gaia_dr3__phot_g_mean_mag"


def tiny_tables(with_g=True):
    light = pd.DataFrame({"object_id": ["a", "b", "c"], "ra": [1.0, 2.0, 3.0], "dec": [4.0, 5.0, 6.0]})
    if with_g:
        light[G_COL] = [10.0, np.nan, 12.5]
    qopt = pd.DataFrame({"object_id": ["a", "b", "c", "x", "y"], "ra": [1.0, 2.0, 3.0, 7.0, 8.0], "dec": [4.0, 5.0, 6.0, 9.0, 10.0]})
    return light, qopt


@pytest.mark.parametrize("missing", ["ra", "dec", G_COL])
def test_ref_tables_read_a_column_the_stored_table_lacks_as_nan(missing):
    """Found in the values stage (field ``bngp_207m05``: no ``gaia_dr3__*`` column): the first version indexed ``blind_light[cols]`` and raised KeyError.  The code under
    test reads an absent column as NaN (``qso_options._col``), so the reference table does too."""
    light, qopt = tiny_tables()
    light = light.drop(columns=[missing])
    lo, hi, n_extra = R.ref_tables(light, qopt)
    assert list(lo.columns) == ["ra", "dec", G_COL] and list(hi.columns) == ["ra", "dec", G_COL]
    assert len(lo) == 3 and len(hi) == 5 and n_extra == 2
    assert lo[missing].isna().all() and hi[missing].iloc[:3].isna().all()  # the rows only in qso_options bring their own position
    if missing == G_COL:
        assert hi[missing].isna().all()
    for c in {"ra", "dec", G_COL} - {missing}:
        assert L.same_bits(lo[c].to_numpy(float), light[c].to_numpy(float)).all()


def test_ref_tables_without_a_stored_g_column_the_extra_rows_are_no_gaia_source():
    """No stored G column: no row of the original table was a Gaia source, so the rows only in ``qso_options_blind`` must not become one either (G = NaN, not the 0.0
    that stands for 'finite' when G is stored): the upper table is the lower table plus position-only rows."""
    light, qopt = tiny_tables()
    lo, hi, n_extra = R.ref_tables(light.drop(columns=[G_COL]), qopt)
    assert n_extra == 2 and hi[G_COL].isna().all() and lo[G_COL].isna().all()
    assert hi["ra"].tolist()[-2:] == [7.0, 8.0] and hi["dec"].tolist()[-2:] == [9.0, 10.0]
    lo2, hi2, n2 = R.ref_tables(light, qopt)  # with a stored G column the extras are counted as finite (the upper table of section 9)
    assert n2 == 2 and hi2[G_COL].tolist()[-2:] == [0.0, 0.0] and hi2[G_COL].tolist()[:3][0] == 10.0 and np.isnan(hi2[G_COL].tolist()[1])


def test_ref_tables_with_every_column_are_the_same_bits_as_before_the_fix(world):
    """A field that has all three columns must give what ``blind_light[cols]`` gave (the 290 fields done before the defect were not re-run)."""
    light = world.stored[[c for c in F.LIGHT_COLS if c in world.stored.columns]]
    for qopt in (None, world.qopt, world.qopt.drop(columns=["ra"])):
        lo, hi, n_extra = R.ref_tables(light, qopt)
        old_lo = light[["ra", "dec", G_COL]].reset_index(drop=True)
        pd.testing.assert_frame_equal(lo, old_lo, check_exact=True)
        assert n_extra == 0 and len(hi) == len(lo)
        for c in lo.columns:
            assert L.same_bits(hi[c].to_numpy(float), lo[c].to_numpy(float)).all()
    q = world.qopt.iloc[:5].assign(object_id=[f"new{i}" for i in range(5)])
    lo, hi, n_extra = R.ref_tables(light, pd.concat([world.qopt, q], ignore_index=True))
    assert n_extra == 5 and hi[G_COL].to_numpy()[-5:].tolist() == [0.0] * 5 and hi[G_COL].dtype == lo[G_COL].dtype


@pytest.fixture(scope="module")
def world_no_gaia(V, work):
    return make_world(V, work, seed=5, gaia=False)


def test_a_field_without_any_gaia_column_is_processed_on_both_paths_with_a_nan_density(V, work, world_no_gaia, tmp_path):
    """The real field that stopped the first run: no ``gaia_dr3__*`` column in ``objects_blind`` (so no density: ``density_prior`` gives NaN when it finds <= KNN Gaia
    sources).  The whole counting path (reading from files, speed path, full-table path, density bracket) runs and the speed path equals the full-table path."""
    w = world_no_gaia
    assert not any(c.startswith("gaia_dr3__") for c in w.base.columns) and not any(c.startswith("gaia_dr3__") for c in w.stored.columns)
    inp = inputs_of(w)
    assert G_COL not in inp.blind_light.columns
    res = R.process_field(V, inp, work, expected_copies=3, fast=True)
    c = res["blind"].c
    n = len(w.ev_blind)
    assert c["ref.absent." + G_COL] == 1 and c["ref.absent.ra"] == 0 and c["ref.absent.dec"] == 0
    assert c["arm.N.s2.same_rows"] == n and c["arm.N.s1.same_rows"] == n  # self-consistent: the stored world is what the code gives with a NaN density
    assert c["dens.rows_differ"] == 0  # the upper table adds positions only: no Gaia source, no density
    lo, hi, _ = R.ref_tables(inp.blind_light, inp.qopt)
    t, pos, _ = L.build_table(w.base, w.ev_blind)
    d = R.density_values(V, t.iloc[pos], lo)
    assert np.isnan(d).all() and L.same_bits(d, R.density_values(V, t.iloc[pos], hi)).all()
    # speed path against the full table path, and the same field read from files
    full, fast, _ = full_and_fast(V, work, w)
    assert_same_outputs(fast, full)
    inp_f = IO.read_field(V, write_world(w, tmp_path / "f"), fast=False)
    assert len(inp_f.blind_rows) == len(w.stored) and G_COL not in inp_f.blind_light.columns
    res_f = R.process_field(V, inp_f, work, expected_copies=3, fast=False, arms_blind=("N", "S3"), arms_full=("N", "S3"))
    for k, v in c.items():
        if k.startswith(("arm.N.", "arm.S3.", "cell8", "ne_s3", "touch", "tag.", "ref.absent.")):
            assert res_f["blind"].c[k] == v, k
    acc = R.control_compare(V, inp_f, work, expected_copies=3)
    assert acc.c["control.rows_any_diff"] == 0 and acc.c["control.n_rows"] == n


def test_the_absent_column_counters_are_zero_for_a_field_that_has_every_column(field):
    c = field["blind"].c
    assert [c["ref.absent." + k] for k in ("ra", "dec", G_COL)] == [0, 0, 0]
    assert all(k in c for k in ("ref.absent.ra", "ref.absent.dec", "ref.absent." + G_COL))


# ------------------------------------------------------------------------------------------------------ E. field counting
@pytest.fixture(scope="module")
def field(V, work, world):
    return R.process_field(V, inputs_of(world), work, expected_copies=3, fast=True)


def test_self_consistent_world_is_reproduced_exactly_in_arm_n(field, world):
    c = field["blind"].c
    n = len(world.ev_blind)
    for s in ("s1", "s2", "e2e_p"):
        assert c[f"arm.N.{s}.same_rows"] == n and c[f"arm.N.{s}.n"] == n
    assert c["arm.N.s3.same_rows"] == n and c["arm.N.e2e_label.same_rows"] == n
    assert c["tag.s1.mismatch"] == c["tag.s2.mismatch"] == c["tag.s3.mismatch"] == 0 and c["tag.s3p.mismatch"] == 0
    assert F.words(dict(c), era=True, blind=True) == {"word_2": "재생 가능", "word_3": "재생 가능", "word_1": "", "word": "재생 가능"}
    assert field["blind"].m["arm.N.s2.max_abs_diff"] == 0.0
    f = field["full"].c
    assert f["arm.N.s2.same_rows"] == len(world.ev_full) and f["tag.s2.mismatch"] == 0 and f["tag.s3.mismatch"] == 0
    assert F.words(dict(f), era=True, blind=False)["word"] == "②에서 재생 가능"
    assert F.words(dict(c), era=False, blind=True) == {"word_2": "", "word_3": "", "word_1": "", "word": ""}


def test_filling_r_from_standardised_magnitudes_changes_p_where_the_chain_is_touched(field, world):
    c = field["blind"].c
    assert c["touch.rows"] > 0
    assert c["arm.S3.s2.same_rows"] < len(world.ev_blind) and c["arm.S3.s1.same_rows"] == len(world.ev_blind)  # step 1 never reads the r chain
    assert c["arm.O.s2.same_rows"] == len(world.ev_blind)  # the stored r is the r of the world
    assert c["ne_s3.s2"] > 0
    cells = sum(v for k, v in c.items() if k.startswith("cell8.s2."))
    assert cells == len(world.ev_blind) - c["n_unpaired"]
    assert c["cell8.s2.notouch.ne_s3.eq_stored"] + c["cell8.s2.notouch.ne_s3.ne_stored"] == 0  # structural: untouched rows cannot differ
    assert c["d2.r_stored_same_bits.vs_N"] == c["d2.r_stored_finite.vs_N"]


def test_dens_bracket_counters_exist_and_the_recorder_saw_the_inputs(field):
    c = field["blind"].c
    assert "dens.rows_differ" in c and c["dens.s2_same_rows_upper_ref"] >= 0
    names = {n for n, _, _, _ in field["recorder"]}
    assert {"ra", "dec", "gaia_dr3__phot_g_mean_mag", "evidence_json", "catalogs"} <= names


def perturbed(world, V, work, *, p1=(), p2=(), base_cls=(), drop_base=(), ev_extra=None):
    w = World()
    for k, v in vars(world).items():
        setattr(w, k, v.copy() if hasattr(v, "copy") else v)
    if len(p1):  # step 1: the stored P is one ulp off the code's own fusion, and the rest of the stored world (p_*, labels) was made FROM that stored P
        P = w.ev_blind[list(L.PT_COLS)].to_numpy(float).copy()
        for i in p1:
            P[i, 1] = np.nextafter(P[i, 1], 2.0)
        t, pos, _ = L.build_table(world.stored, w.ev_blind)
        P_tab = np.full((len(t), 3), np.nan)
        P_tab[pos] = P
        has = np.zeros(len(t), bool)
        has[pos] = True
        full, _ = L.run_stage5(V, t, work, stored_P=P_tab, has_P=has)
        for j, c in enumerate(L.PT_COLS):
            w.ev_blind[c] = P[:, j]
        for c in L.P_COLS:
            w.ev_blind[c] = full[c].to_numpy()[pos]
        w.qopt = w.qopt.copy()
        w.qopt["base_class"] = full["primary_class"].to_numpy()
        w.stored = w.stored.copy()
        for c in ("primary_class", "classification_status", "classification_basis"):
            w.stored[c] = full[c].to_numpy()
    for i in p2:
        w.ev_blind.loc[i, "p_qso"] = np.nextafter(w.ev_blind.loc[i, "p_qso"], 2.0)
    for i in base_cls:
        oid = w.ev_blind.object_id[i]
        w.qopt.loc[w.qopt.object_id == oid, "base_class"] = "GALAXY" if w.qopt.loc[w.qopt.object_id == oid, "base_class"].iloc[0] != "GALAXY" else "STAR"
    for i in drop_base:
        oid = w.ev_blind.object_id[i]
        w.qopt = w.qopt[w.qopt.object_id != oid]
    if ev_extra is not None:
        w.ev_blind = pd.concat([w.ev_blind, ev_extra], ignore_index=True)
    return w


def test_one_ulp_in_stored_p_is_a_mismatch_with_the_ulp_diagnostic(V, work, world):
    res = R.process_field(V, inputs_of(perturbed(world, V, work, p1=[0, 5, 9])), work, expected_copies=3)
    c, m = res["blind"].c, res["blind"].m
    assert c["arm.N.s1.same_rows"] == len(world.ev_blind) - 3 and c["tag.s1.mismatch"] == 3
    assert c["arm.N.s1.GALAXY.n_within_1ulp"] == 3 and m["arm.N.s1.max_ulp"] == 1.0 and m["arm.N.s1.max_abs_diff"] > 0
    assert c["tag.s2.mismatch"] == 0 and c["tag.s3.mismatch"] == 0  # steps 2 and 3 are fed the stored P and do not care about step 1
    assert F.words(dict(c), era=True, blind=True) == {"word_2": "재생 가능", "word_3": "재생 가능", "word_1": "C12류에는 지장 없음", "word": "재생 가능"}
    assert c["tag.s1.tag.P_mismatch"] == 3


def test_step_two_and_three_mismatches_give_partial_words_and_tags(V, work, world):
    res = R.process_field(V, inputs_of(perturbed(world, V, work, p2=[1, 2], base_cls=[3, 4, 5], drop_base=[6])), work, expected_copies=3)
    c = res["blind"].c
    assert c["tag.s2.mismatch"] == 2 and c["tag.s2.tag.Q_mismatch"] == 2
    assert c["tag.s3.mismatch"] == 4 and c["tag.s3.tag.no_target"] == 1  # 3 other classes + 1 row without a base_class
    assert c["post.rows"] == 3 and c["no_target.rows"] == 1
    assert F.words(dict(c), era=True, blind=True)["word"] == "부분 재생" and F.words(dict(c), era=True, blind=True)["word_1"] == ""


def test_unpaired_evidence_rows_count_as_mismatches_with_their_tag(V, work, world):
    extra = pd.DataFrame({"object_id": ["ghost"], "evidence_json": ["[]"], **{c: [0.25] for c in (*L.P_COLS, *L.PT_COLS)}})
    res = R.process_field(V, inputs_of(perturbed(world, V, work, ev_extra=extra)), work, expected_copies=3)
    c = res["blind"].c
    n = len(world.ev_blind) + 1
    assert c["n_rows"] == n and c["n_unpaired"] == 1
    for s in ("s1", "s2", "s3"):
        assert c[f"tag.{s}.mismatch"] == 1 and c[f"tag.{s}.tag.unpaired"] == 1
    assert c["d1.ev_not_in_objects_blind"] == 1 and c["d1.ev_not_in_qso_options"] == 1
    assert c["arm.N.s2.paired"] == n - 1


def test_cell8_counts_every_combination_once(V, work):
    """compare_kind on hand-made frames: one row in each of the eight cells at step 2."""
    n = 8
    touch = np.array([True] * 4 + [False] * 4)
    eq_s3 = np.array([True, True, False, False] * 2)
    eq_st = np.array([True, False, True, False] * 2)
    base = np.full((n, 3), 0.25)

    def frame(P, label="STAR"):
        d = {"object_id": [f"r{i}" for i in range(n)], "primary_class": label, "classification_status": "CLASSIFIED", "classification_basis": "evidence",
             "primary_confidence": 0.5, "primary_margin": 0.1, "best_candidate_class": label, "best_candidate_probability": 0.5}
        for j, c in enumerate(L.P_COLS):
            d[c] = P[:, j]
        for j, c in enumerate(L.PT_COLS):
            d[c] = base[:, j]
        for j, c in enumerate(L.likelihood if hasattr(L, "likelihood") else []):
            pass
        return pd.DataFrame(d)

    stored_P = base.copy()
    PN = np.where(eq_st[:, None], stored_P, stored_P + 0.01)  # N equals stored where eq_st
    PS = np.where(eq_s3[:, None], PN, PN + 0.02)  # S3 equals N where eq_s3
    runs = {"N": {"real": frame(PN), "stored": frame(PN)}, "S3": {"real": frame(PS), "stored": frame(PS)}}
    acc = F.compare_kind(n=n, paired=np.ones(n, bool), stored_PT=base, stored_P=stored_P, runs=runs, touch=touch, target=np.array(["STAR"] * n, object),
                         stored_primary=np.array(["STAR"] * n, object), stored_status=np.array(["CLASSIFIED"] * n, object), stored_basis=np.array(["evidence"] * n, object),
                         parent=np.zeros(n, bool), xray=np.zeros(n, bool))
    c = acc.c
    for tk in ("touch", "notouch"):
        for nk in ("eq_s3", "ne_s3"):
            for sk in ("eq_stored", "ne_stored"):
                assert c[f"cell8.s2.{tk}.{nk}.{sk}"] == 1, (tk, nk, sk)
    assert c["ne_s3.s2"] == 4 and c["ne_s3.s3"] == 0 and c["touch.rows"] == 4
    assert c["cell8.s3.touch.eq_s3.eq_stored"] == 4 and c["cell8.s3.notouch.eq_s3.eq_stored"] == 4  # labels all equal
    assert c["tag.s2.tag.touch"] == c["tag.s2.mismatch"] - 2  # mismatched rows (eq_st False) that are touched: 2 of 4


def test_tags_parent_xray_status_and_basis_values_are_counted_per_value():
    n = 6
    P = np.full((n, 3), 0.25)
    bad = P + 0.05  # every row mismatches at steps 1 and 2
    fr = pd.DataFrame({"object_id": list("abcdef"), "primary_class": ["STAR", "STAR", "QSO", "GALAXY", "STAR", "STAR"], "classification_status": "CLASSIFIED",
                       "classification_basis": "evidence", "primary_confidence": 0.5, "primary_margin": 0.1, "best_candidate_class": "STAR", "best_candidate_probability": 0.5,
                       **{c: bad[:, j] for j, c in enumerate(L.P_COLS)}, **{c: bad[:, j] for j, c in enumerate(L.PT_COLS)}})
    runs = {"N": {"real": fr, "stored": fr}}
    stored_status = np.array(["CLASSIFIED", "UNKNOWN", "CLASSIFIED", "CLASSIFIED", "CLASSIFIED", "CLASSIFIED"], object)
    acc = F.compare_kind(n=n, paired=np.ones(n, bool), stored_PT=P, stored_P=P, runs=runs, touch=np.zeros(n, bool), target=None,
                         stored_primary=np.array(["STAR", "STAR", "QSO", "GALAXY", "QSO", "STAR"], object), stored_status=stored_status,
                         stored_basis=np.array(["evidence", "evidence", "host", "host", "Gaia point-source counts", "<x|y>"], object),
                         parent=np.array([True, False, False, False, False, False]), xray=np.array([False, False, True, True, False, False]))
    c = acc.c
    assert c["tag.s1.mismatch"] == 6 and c["tag.s1.tag.parent_row"] == 1 and c["tag.s1.tag.xray_catalog"] == 2
    assert c[f"tag.s1.basis{F.SEP}evidence"] == 2 and c[f"tag.s1.basis{F.SEP}host"] == 2 and c[f"tag.s1.basis{F.SEP}Gaia point-source counts"] == 1 and c[f"tag.s1.basis{F.SEP}<x|y>"] == 1
    # no word target: step 3 compares with the stored primary_class; rows b (status differs) and e (label differs) are not both-same
    assert c["arm.N.s3p.label_same"] == 5 and c["arm.N.s3p.status_same"] == 5 and c["arm.N.s3p.both_same"] == 4
    assert c["tag.s3p.mismatch"] == 2 and c["tag.s3p.tag.label_eq_status_diff"] == 1


def test_catalog_prefix_and_xray_flag_follow_the_era_rule():
    assert F.catalog_prefix("Chandra CSC 2.0") == "chandra_csc_2_0" and F.catalog_prefix("XMM-Newton 4XMM DR13") != "xmm_4xmm_dr13"
    assert F.catalog_prefix("XMM 4XMM DR13") == "xmm_4xmm_dr13" and F.catalog_prefix("eROSITA eRASS1") == "erosita_erass1"
    assert F.catalog_prefix("  --  ") == "catalog" and len(F.catalog_prefix("x" * 80)) == 32
    got = F.xray_flag(["Gaia DR3|Chandra CSC 2.0", "Gaia DR3|AllWISE", None, np.nan, "eROSITA eRASS1", "xmm 4xmm dr13|SIMBAD", "chandra csc 2.0x"])
    assert got.tolist() == [True, False, False, False, True, True, False]


def test_parent_flag_and_class_group():
    assert F.parent_flag(["", "  ", None, np.nan, "nan", "123", 77]).tolist() == [False, False, False, False, False, True, True]
    g = F.class_group(["STAR", "QSO", "GALAXY", "UNKNOWN", None, "WD"])
    assert g.tolist() == ["STAR", "QSO", "GALAXY", "OTHER", "NONE", "OTHER"]


def test_cross_tables_scopes_parents_and_unpaired_rows():
    blind = pd.DataFrame({"object_id": list("abcdefg"), "primary_class": ["STAR", "STAR", "GALAXY", "UNKNOWN", "QSO", "STAR", "STAR"],
                          "parent_object_id": ["", "p1", "", "", "p2", "", ""]})
    qopt = pd.DataFrame({"object_id": list("abcdeXY"), "base_class": ["STAR", "GALAXY", "GALAXY", "STAR", "QSO", "STAR", "WD"]})
    acc = F.cross_tables(blind, qopt, ["a", "b", "d", "f"])
    c = acc.c
    assert c["cross.a.rows_both"] == 5 and c["cross.a.only_blind"] == 2 and c["cross.a.only_qso_options"] == 2
    assert c["cross.a.post_rows"] == 2 and c["cross.a.post_parent_rows"] == 1 and c["cross.a.same"] == 3
    assert c[f"cross.a.x{F.SEP}GALAXY{F.SEP}STAR{F.SEP}parent"] == 1 and c[f"cross.a.x{F.SEP}STAR{F.SEP}OTHER{F.SEP}own"] == 1
    assert c[f"cross.a.raw_other{F.SEP}primary_class{F.SEP}UNKNOWN"] == 1
    assert c["cross.b.rows_both"] == 3 and c["cross.b.only_blind"] == 1 and c["cross.b.only_qso_options"] == 0 and c["cross.b.post_rows"] == 2
    assert F.cross_tables(blind, None, []).c["cross.no_qso_options_file"] == 1


def test_words_rules():
    base = {"n_rows": 10, "tag.s1.mismatch": 0, "tag.s2.mismatch": 0, "tag.s3.mismatch": 0}
    assert F.words(base, era=True, blind=True)["word"] == "재생 가능"
    assert F.words({**base, "tag.s1.mismatch": 2}, era=True, blind=True) == {"word_2": "재생 가능", "word_3": "재생 가능", "word_1": "C12류에는 지장 없음", "word": "재생 가능"}
    w = F.words({**base, "tag.s2.mismatch": 1, "tag.s1.mismatch": 1}, era=True, blind=True)
    assert w["word"] == "부분 재생" and w["word_1"] == "" and w["word_2"] == "부분 재생" and w["word_3"] == "재생 가능"
    assert F.words({**base, "tag.s3.mismatch": 1}, era=True, blind=True)["word"] == "부분 재생"
    full = F.words({**base, "tag.s3.mismatch": 5, "tag.s1.mismatch": 3}, era=True, blind=False)
    assert full["word"] == "②에서 재생 가능" and full["word_3"] == "(말 없음)" and full["word_1"] == ""
    assert F.words({**base, "tag.s2.mismatch": 1}, era=True, blind=False)["word"] == "②에서 부분 재생"
    assert F.words({**base, "tag.s2.mismatch": 1}, era=False, blind=True)["word"] == ""
    assert F.words({"n_rows": 0}, era=True, blind=True)["word"] == ""


@pytest.mark.parametrize("m1, m2, m3", [(a, b, c) for a in (0, 2) for b in (0, 1) for c in (0, 4)])
def test_the_c12_phrase_is_given_only_when_steps_2_and_3_match_and_step_1_does_not(m1, m2, m3):
    """The whole 2 x 2 x 2 table of (step 1, 2, 3 mismatches), so no condition of the phrase can be dropped unseen (the ES review of f0de1da found that
    "ok2 and not ok1" -- step 3 not asked -- passed the tests: the case step 1 and step 3 mismatch while step 2 matches had no row)."""
    c = {"n_rows": 10, "tag.s1.mismatch": m1, "tag.s2.mismatch": m2, "tag.s3.mismatch": m3}
    ok1, ok2, ok3 = m1 == 0, m2 == 0, m3 == 0
    w = F.words(c, era=True, blind=True)
    assert w["word_2"] == ("재생 가능" if ok2 else "부분 재생") and w["word_3"] == ("재생 가능" if ok3 else "부분 재생")
    assert w["word"] == ("재생 가능" if (ok2 and ok3) else "부분 재생")
    assert w["word_1"] == ("C12류에는 지장 없음" if (ok2 and ok3 and not ok1) else ""), (ok1, ok2, ok3)
    f = F.words(c, era=True, blind=False)  # full-run cell: no step 3 word, so never the phrase
    assert f["word_1"] == "" and f["word_3"] == "(말 없음)" and f["word"] == "②에서 " + ("재생 가능" if ok2 else "부분 재생")


# ------------------------------------------------------------------------------------------------------------ F. the readers
def test_exact_float_kwargs_is_measured_and_really_bit_exact_in_this_pandas():
    kw = L.exact_float_kwargs()
    rng = np.random.default_rng(3)
    x = np.concatenate([rng.random(30000) * 10.0 ** rng.integers(-300, 300, 30000), rng.random(30000)])
    got = pd.read_csv(io.StringIO("x\n" + "\n".join(repr(float(v)) for v in x) + "\n"), **kw)["x"].to_numpy()
    assert L.same_bits(got, x).all()
    # the same function is what the readers use: no float_precision hard-wired next to it
    assert L.exact_float_kwargs() == kw and kw is not L.exact_float_kwargs()


def test_exact_float_kwargs_stops_when_no_option_parses_exactly(monkeypatch):
    monkeypatch.setattr(L, "_EXACT_KW", None)
    real = pd.read_csv

    def sloppy(buf, **kw):  # every option parses one ulp off
        df = real(buf, **kw)
        df["x"] = np.nextafter(df["x"].to_numpy(float), np.inf)
        return df

    monkeypatch.setattr(L.pd, "read_csv", sloppy)
    with pytest.raises(L.ReconError, match="bit-exactly"):
        L.exact_float_kwargs()
    monkeypatch.setattr(L, "_EXACT_KW", None)  # monkeypatch restores read_csv; do not keep a cached verdict from the sloppy parser


def test_reader_keeps_every_float_bit_of_the_stored_text(V, tmp_path):
    rng = np.random.default_rng(11)
    x = rng.random(40000) * 10.0 ** rng.integers(-12, 3, 40000)
    df = pd.DataFrame({"object_id": [f"o{i}" for i in range(len(x))], "x": x})
    p = tmp_path / "t.csv.gz"
    df.to_csv(p, index=False)
    got = IO.read_stored(V, p)
    assert L.same_bits(got["x"].to_numpy(), x).all()
    assert pd.api.types.is_string_dtype(got["object_id"]) and list(got["object_id"][:3]) == ["o0", "o1", "o2"]


def test_chunked_blind_read_equals_whole_read(V, world, tmp_path):
    p = tmp_path / "objects_blind.csv.gz"
    world.stored.to_csv(p, index=False)
    whole, light_whole = IO.read_blind(V, p)
    ids = set(world.ev_blind.object_id)
    rows, light = IO.read_blind(V, p, ids, chunk=137)
    assert len(light) == len(world.stored) and list(light.columns) == list(light_whole.columns)
    pd.testing.assert_frame_equal(light.reset_index(drop=True), light_whole.reset_index(drop=True))
    sub = whole[whole.object_id.isin(ids)].reset_index(drop=True)
    pd.testing.assert_frame_equal(rows.reset_index(drop=True), sub)


def write_gz(df, path):
    df.to_csv(path, index=False)
    return path


def write_world(world, d):
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    files = {"objects_blind": write_gz(world.stored, d / "objects_blind.csv.gz"), "objects": write_gz(world.objects, d / "objects.csv.gz"),
             "objects_blind_evidence": write_gz(world.ev_blind, d / "objects_blind_evidence.csv.gz"), "objects_evidence": write_gz(world.ev_full, d / "objects_evidence.csv.gz"),
             "qso_options_blind": write_gz(world.qopt.assign(**{"c1a_class": "STAR", "c1a_conf": 0.5}), d / "qso_options_blind.csv.gz")}
    return files


def test_reading_a_field_from_files_gives_the_same_counters_as_the_in_memory_frames(V, work, world, field, tmp_path):
    files = write_world(world, tmp_path / "f")
    inp = IO.read_field(V, files, fast=True)
    res = R.process_field(V, inp, work, expected_copies=3, fast=True)
    for kind in ("blind", "full", "cross"):
        assert res[kind].c == field[kind].c, kind


def test_full_table_fallback_gives_the_counters_of_the_speed_path(V, work, world, field, tmp_path):
    files = write_world(world, tmp_path / "f")
    inp = IO.read_field(V, files, fast=False)
    assert len(inp.blind_rows) == len(world.stored)
    res = R.process_field(V, inp, work, expected_copies=3, fast=False, arms_blind=("N", "S3"), arms_full=("N", "S3"))
    for k, v in field["blind"].c.items():
        if k.startswith(("arm.N.", "arm.S3.", "cell8", "ne_s3", "touch", "tag.")):
            assert res["blind"].c[k] == v, k


def test_control_compare_reports_equal_bits_and_would_report_a_difference(V, work, world, tmp_path):
    files = write_world(world, tmp_path / "f")
    inp = IO.read_field(V, files, fast=False)
    acc = R.control_compare(V, inp, work, expected_copies=3)
    assert acc.c["control.rows_any_diff"] == 0 and acc.c["control.n_rows"] == len(world.ev_blind)
    assert acc.c["control.real.diff.p_qso"] == 0 and acc.c["control.stored.diff.primary_class"] == 0
    # a reference that is not the field's own (rows of cluster A removed) gives other densities: the comparison must see it
    other = IO.read_field(V, files, fast=False)
    keep = ~other.blind_rows.object_id.isin(set(world.base.object_id[:400]) - set(world.ev_blind.object_id))
    other.blind_rows = other.blind_rows[keep].reset_index(drop=True)
    lo, _, _ = R.ref_tables(inp.blind_light, inp.qopt)  # the fast side keeps the complete reference ...
    acc2 = R.control_compare(V, other, work, expected_copies=3)  # ... the full side no longer holds cluster A
    assert acc2.c["control.rows_any_diff"] > 0


# -------------------------------------------------------------------------------------------------------- G. blobs and disk
def git(*a, cwd=None, env=None):
    e = {**os.environ, "GIT_ALLOW_PROTOCOL": "file", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
         "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, **(env or {})}
    return subprocess.run(["git", *a], cwd=cwd, env=e, check=True, capture_output=True, text=True).stdout.strip()


def make_remote(tmp_path, files: dict):
    """A synthetic ``validation-data``: a bare repository with the files, and a blob:none bare clone of it."""
    src = tmp_path / "src"
    src.mkdir()
    git("init", "-q", "-b", "main", cwd=src)
    git("config", "uploadpack.allowFilter", "true", cwd=src)
    git("config", "uploadpack.allowAnySHA1InWant", "true", cwd=src)
    git("config", "commit.gpgsign", "false", cwd=src)
    for rel, data in files.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    git("add", "-A", cwd=src)
    git("commit", "-q", "-m", "snapshot", cwd=src)
    clone = tmp_path / "vd.git"
    git("clone", "-q", "--bare", "--filter=blob:none", f"file://{src}", str(clone))
    return src, clone


def gz_bytes(df):
    b = io.BytesIO()
    with gzip.GzipFile(fileobj=b, mode="wb", mtime=0) as g:
        g.write(df.to_csv(index=False).encode())
    return b.getvalue()


def test_blob_store_fetches_reads_and_restores_the_pack_set(tmp_path):
    blobs = {f"f/{i}.csv.gz": gz_bytes(pd.DataFrame({"a": np.arange(50) + i})) for i in range(3)}
    src, clone = make_remote(tmp_path, blobs)
    oids = {rel: git("rev-parse", f"HEAD:{rel}", cwd=src) for rel in blobs}
    store = IO.BlobStore(clone, tmp_path / "scratch")
    before = sorted(p.name for p in (clone / "objects" / "pack").iterdir())
    store.fetch(list(oids.values()))
    assert sorted(p.name for p in (clone / "objects" / "pack").iterdir()) != before  # the blobs arrived as a pack
    for rel, oid in oids.items():
        got = store.cat(oid, tmp_path / "scratch" / Path(rel).name).read_bytes()
        assert got == blobs[rel]
    gone = store.cleanup()
    assert gone and store.packs_unchanged()
    assert sorted(p.name for p in (clone / "objects" / "pack").iterdir()) == before


def test_blob_store_disk_guard_stops_and_reads_nothing(tmp_path):
    src, clone = make_remote(tmp_path, {"a.csv.gz": gz_bytes(pd.DataFrame({"a": [1]}))})
    store = IO.BlobStore(clone, tmp_path / "scratch", margin=10**15)
    with pytest.raises(IO.DiskStop):
        store.check_disk([1000])
    ok = IO.BlobStore(clone, tmp_path / "scratch", margin=0)
    ok.check_disk([1000])


# ------------------------------------------------------------------------------------------------------------ H. the driver
def make_synthetic_validation_data(V, work, tmp_path, n_per_set=5):
    """Ten tiny fields (5 per set) in a synthetic ``validation-data`` and their ``input_blobs.csv``."""
    files, rows = {}, []
    for s in ("independent_fields", "independent_fields_b"):
        for i in range(n_per_set):
            w = make_world(V, work, seed=10 + i + (0 if s == "independent_fields" else 50), n_a=120, n_b=160, n_far=80, ev_a=6, ev_b=5, ev_far=4, empty_a=2)
            name = f"fld_{i:02d}"
            kinds = {"objects_blind": w.stored, "objects": w.objects, "objects_blind_evidence": w.ev_blind, "objects_evidence": w.ev_full, "qso_options_blind": w.qopt}
            for k, df in kinds.items():
                files[f"v2/benchmark/{s}/{name}/{k}.csv.gz"] = gz_bytes(df)
    src, clone = make_remote(tmp_path, files)
    for rel in files:
        s, name, f = rel.split("/")[2:5]
        rows.append({"set": s, "field": name, "file": f, "blob_oid": git("rev-parse", f"HEAD:{rel}", cwd=src), "size_bytes": len(files[rel])})
    ib = tmp_path / "input_blobs.csv"
    with open(ib, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["set", "field", "file", "blob_oid", "size_bytes"])
        w.writeheader()
        w.writerows(rows)
    cv = tmp_path / "code_versions.csv"
    with open(cv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["set", "field", "preprocess_tree_at_parent"])
        w.writeheader()
        w.writerows({"set": s, "field": f"fld_{i:02d}", "preprocess_tree_at_parent": "t" * 40} for s in ("independent_fields", "independent_fields_b") for i in range(n_per_set))
    return clone, ib, cv


def make_code_repo(pre_dir, tmp_path, name="coderepo.git", message="synthetic"):
    """A synthetic bare repository with ONE commit whose ``v2/Preprocess`` has exactly the bytes of ``pre_dir`` (how the driver is shown which code it runs).
    Returns (repo, commit id, tree id of the ``v2/Preprocess`` subtree)."""
    repo = tmp_path / name
    git("init", "-q", "--bare", str(repo))
    tree = L.tree_id_of_dir(pre_dir, git_dir=repo)
    env = {"GIT_INDEX_FILE": str(tmp_path / f"{name}.idx")}
    wt = ["--git-dir", str(repo), "--work-tree", str(tmp_path)]  # read-tree and write-tree want a work tree to exist even in a bare repository (nothing is read from it)
    git(*wt, "read-tree", "--prefix=v2/Preprocess/", tree, env=env)
    top = git(*wt, "write-tree", env=env)
    commit = git("--git-dir", str(repo), "commit-tree", top, "-m", message, env=env)
    return repo, commit, tree


@pytest.fixture(scope="module")
def driven(V, work, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("driver")
    clone, ib, cv = make_synthetic_validation_data(V, work, tmp)
    repo, commit, tree = make_code_repo(PRE, tmp)  # the code the driver runs is proven to be this commit's v2/Preprocess
    common = ["--version", "now", "--cache", str(tmp / "cache"), "--input-blobs", str(ib), "--pre-dir", str(PRE), "--git-dir", str(clone), "--scratch", str(tmp / "scratch"),
              "--now-commit", commit, "--repo", str(repo)]
    return {"tmp": tmp, "clone": clone, "ib": ib, "cv": cv, "common": common, "repo": repo, "commit": commit, "tree": tree}


def test_driver_controls_then_fields_then_aggregate_end_to_end(driven, monkeypatch):
    d = driven
    pre_packs = sorted(p.name for p in (d["clone"] / "objects" / "pack").iterdir())
    # the fields stage is refused until the controls passed
    with pytest.raises(L.ReconError):
        RC.main(["fields", *d["common"], "--code-versions", str(d["cv"]), "--arms", "N,S3"])
    assert RC.main(["controls", *d["common"]]) == 0
    assert (d["tmp"] / "cache" / "now" / "speed_path_ok.txt").read_text().strip() == "1"
    assert RC.main(["fields", *d["common"], "--code-versions", str(d["cv"]), "--arms", "N,S3"]) == 0
    assert sorted(p.name for p in (d["clone"] / "objects" / "pack").iterdir()) == pre_packs  # packs deleted after every field
    assert not (d["tmp"] / "scratch" / "field").exists()  # blobs of the field deleted
    out = d["tmp"] / "out"
    assert RC.main(["aggregate", "--version", "now", "--cache", str(d["tmp"] / "cache"), "--input-blobs", str(d["ib"]), "--out", str(out)]) == 0
    for name in ("cells_now.csv", "words_now.csv", "fields_now.csv", "control_now.csv", "run_info.json"):
        assert (out / name).exists(), name
    words = list(csv.DictReader(open(out / "words_now.csv")))
    assert {(r["set"], r["kind"]) for r in words} == {("A", "blind"), ("A", "full"), ("B", "blind"), ("B", "full")}
    assert all(r["word"] == "" for r in words)  # the current-code version never gets a reading word
    cells = list(csv.DictReader(open(out / "cells_now.csv")))
    got = {(r["set"], r["kind"], r["key"]): int(float(r["value"])) for r in cells if r["agg"] == "sum"}
    assert got[("A", "blind", "arm.N.s1.same_rows")] == got[("A", "blind", "n_rows")] > 0
    assert len(list(csv.DictReader(open(out / "fields_now.csv")))) == 20
    ri = json.load(open(out / "run_info.json"))
    assert ri["extra"]["n_fields"] == 10 and ri["extra"]["density_copies"]


@pytest.fixture(scope="module")
def driven_cache(driven):
    """One finished controls + fields(N) run of the 10 synthetic fields in its own cache; tests copy it before they break it."""
    d = driven
    cache = d["tmp"] / "cache_shared"
    common = [a if a != str(d["tmp"] / "cache") else str(cache) for a in d["common"]]
    assert RC.main(["controls", *common]) == 0
    assert RC.main(["fields", *common, "--code-versions", str(d["cv"]), "--arms", "N"]) == 0
    return {**d, "cache": cache, "common_c": common}


def _copy_cache(dc, name):
    dst = dc["tmp"] / name
    shutil.copytree(dc["cache"], dst)
    return dst, [a if a != str(dc["cache"]) else str(dst) for a in dc["common_c"]]


def _aggregate(dc, cache, out):
    return RC.main(["aggregate", "--version", "now", "--cache", str(cache), "--input-blobs", str(dc["ib"]), "--out", str(out)])


def test_aggregate_refuses_an_incomplete_cache_and_writes_nothing(driven_cache):
    dc = driven_cache
    cache, _ = _copy_cache(dc, "cache_incomplete")
    next((cache / "now").glob("A__fld_03.json")).unlink()
    out = dc["tmp"] / "out_partial"
    with pytest.raises(L.ReconError, match="incomplete"):
        _aggregate(dc, cache, out)
    assert not out.exists()


def test_aggregate_of_a_complete_cache_records_the_arms_and_the_path(driven_cache):
    dc = driven_cache
    out = dc["tmp"] / "out_complete"
    assert _aggregate(dc, dc["cache"], out) == 0
    extra = json.load(open(out / "run_info.json"))["extra"]
    assert extra["arms"] == "N" and extra["speed_path"] is True and extra["n_fields"] == 10


def test_aggregate_refuses_a_cache_that_mixes_arms_or_paths(driven_cache):
    dc = driven_cache
    for k, (key, val) in enumerate((("arms", "N,S3"), ("fast", False))):
        cache, _ = _copy_cache(dc, f"cache_mixed_{k}")
        f = next((cache / "now").glob("B__fld_01.json"))
        rec = json.loads(f.read_text())
        rec[key] = val
        f.write_text(json.dumps(rec))
        out = dc["tmp"] / f"out_mixed_{k}"
        with pytest.raises(L.ReconError, match="mixes"):
            _aggregate(dc, cache, out)
        assert not out.exists()


def test_resuming_a_cache_with_other_arms_or_the_other_path_is_refused(driven_cache):
    dc = driven_cache
    cache, common = _copy_cache(dc, "cache_resume")
    cv = str(dc["cv"])
    for extra_args in (["--arms", "N,S3"], ["--arms", "N", "--full-path"]):
        with pytest.raises(L.ReconError, match="cached field"):
            RC.main(["fields", *common, "--code-versions", cv, *extra_args])
    assert RC.main(["fields", *common, "--code-versions", cv, "--arms", "N"]) == 0  # the same arguments resume (nothing left to do)


def test_a_controls_run_that_stops_half_way_removes_the_verdict_of_an_earlier_run(driven_cache, monkeypatch):
    dc = driven_cache
    cache, common = _copy_cache(dc, "cache_stale")
    ok = cache / "now" / "speed_path_ok.txt"
    assert ok.read_text().strip() == "1"

    def boom(*a, **k):
        raise RuntimeError("control run failed")

    monkeypatch.setattr(R, "control_compare", boom)
    with pytest.raises(RuntimeError, match="control run failed"):
        RC.main(["controls", *common])
    assert not ok.exists()
    with pytest.raises(L.ReconError, match="control fields have not passed"):  # and the fields stage is refused again
        RC.main(["fields", *common, "--code-versions", str(dc["cv"]), "--arms", "N"])


def test_disk_stop_halts_the_run_and_reports_no_table(V, driven, monkeypatch):
    d = driven
    tmp = d["tmp"]
    cache2 = tmp / "cache_disk"
    monkeypatch.setattr(IO, "MARGIN_BYTES", 10**15)
    monkeypatch.setattr(IO.BlobStore, "__init__", lambda self, git_dir, scratch, margin=10**15, remote="origin": _init_store(self, git_dir, scratch, margin, remote))
    args = [a if a != str(tmp / "cache") else str(cache2) for a in d["common"]]
    cv = d["cv"]
    (cache2 / "now").mkdir(parents=True)
    (cache2 / "now" / "speed_path_ok.txt").write_text("1\n")
    with pytest.raises(IO.DiskStop):
        RC.main(["fields", *args, "--code-versions", str(cv), "--arms", "N"])
    assert not list((cache2 / "now").glob("[AB]__*.json"))  # not a single field finished, nothing to report (code_identity.json is not a field)
    with pytest.raises(L.ReconError, match="incomplete"):
        RC.main(["aggregate", "--version", "now", "--cache", str(cache2), "--input-blobs", str(d["ib"]), "--out", str(tmp / "out_disk")])
    assert not (tmp / "out_disk").exists()


def _init_store(self, git_dir, scratch, margin, remote):
    self.git_dir, self.scratch, self.margin, self.remote = Path(git_dir), Path(scratch), margin, remote
    self.scratch.mkdir(parents=True, exist_ok=True)
    self._base = self._packs()


def test_control_list_is_the_first_five_of_each_set_by_sorted_names():
    blobs = {(s, f"n{i}"): {} for s in ("independent_fields", "independent_fields_b") for i in (9, 3, 7, 1, 5, 2, 8, 4, 6, 0, 10)}
    got = RC.control_list(blobs)
    assert [f for s, f in got if s == "independent_fields"] == sorted({f for _, f in blobs})[:5]
    assert len(got) == 10 and sorted(set(s for s, _ in got)) == ["independent_fields", "independent_fields_b"]
    real = IO.read_input_blobs(RECON / "facts" / "input_blobs.csv")
    ctl = RC.control_list(real)
    assert [f for s, f in ctl if s == "independent_fields"] == ["des_060m45", "gc_47tuc", "gc_m13", "gc_m15", "gc_m2"]  # the registered names (PREREG 5)
    assert [f for s, f in ctl if s == "independent_fields_b"] == ["blam_002p44", "blam_003p18", "blam_003p23", "blam_006p41", "blam_008p05"]


def test_real_input_blob_list_has_the_registered_shape():
    real = IO.read_input_blobs(RECON / "facts" / "input_blobs.csv")
    assert len(real) == 400 and sum(1 for k in real if k[0] == "independent_fields") == 200
    assert sum("objects_blind_evidence" in v for v in real.values()) == 392


def test_tool_never_imports_a_network_module_or_the_astronomy_collectors():
    banned = {"requests", "urllib", "urllib3", "http", "httpx", "astroquery", "pyvo", "socket", "ftplib"}
    for name in ("recon_lib", "recon_field", "recon_run", "recon_io", "reconstruct"):
        tree = ast.parse((RECON / f"{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods = [a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import) else [node.module.split(".")[0]] if isinstance(node, ast.ImportFrom) and node.module else []
            assert not (set(mods) & banned), (name, mods)
        assert "Get_data" not in (RECON / f"{name}.py").read_text(encoding="utf-8").replace("# ", "")


def test_the_tool_files_are_not_a_copy_of_stage5_code():
    """The tool runs the version's own code and holds none of it: no class-probability arithmetic is re-implemented in the tool."""
    for name in ("recon_lib", "recon_field", "recon_run", "recon_io", "reconstruct"):
        src = (RECON / f"{name}.py").read_text(encoding="utf-8")
        assert "def fuse(" not in src and "def _softmax" not in src and "def estimate_field_prior" not in src and "cKDTree(" not in src


# ----------------------------------------------------------------------------------------- I. added after the first mutation run
# The first run of ``mutation_check.py`` (85 mutations) left 19 alive.  Every test below exists because a mutation of the tool got through: each one pins a
# statement of the tool (or, where noted, shows that the mutation changes nothing a test could see).
def test_fuse_injection_changes_only_the_first_call_keeps_used_and_checks_the_row_count():
    seen = []

    def orig(item_lists, model=None, base_dir=None):
        seen.append(len(item_lists))
        return [({"STAR": 0.1, "GALAXY": 0.2, "QSO": 0.3}, [f"used{len(seen)}_{i}"]) for i in range(len(item_lists))]

    P = np.array([[0.5, 0.25, 0.125], [9.0, 9.0, 9.0], [0.75, 0.0625, 0.03125]])
    has = np.array([True, False, True])
    s5 = types.SimpleNamespace(fuse_many=orig)
    with L.FuseInjection(s5, P, has) as fi:
        first = s5.fuse_many([[], [], []])
        second = s5.fuse_many([[], [], []])  # the current code fuses a second time (without the catalogue labels): left to the original
    assert s5.fuse_many is orig and fi.calls == 2 and fi.swapped == 2
    assert [p for p, _ in first] == [{"STAR": 0.5, "GALAXY": 0.25, "QSO": 0.125}, {"STAR": 0.1, "GALAXY": 0.2, "QSO": 0.3},
                                     {"STAR": 0.75, "GALAXY": 0.0625, "QSO": 0.03125}]
    assert [u for _, u in first] == [["used1_0"], ["used1_1"], ["used1_2"]]  # ``used`` is the original's, for injected and for other rows
    assert second == [({"STAR": 0.1, "GALAXY": 0.2, "QSO": 0.3}, [f"used2_{i}"]) for i in range(3)]
    for k in (2, 4):  # the first fusion must give one result per stored row, no more and no less
        s5b = types.SimpleNamespace(fuse_many=orig)
        with L.FuseInjection(s5b, P, has):
            with pytest.raises(L.ReconError):
                s5b.fuse_many([[]] * k)


def _cmp_frame(P, PT, label):
    n = len(P)
    d = {"object_id": [f"r{i}" for i in range(n)], "primary_class": label, "classification_status": "CLASSIFIED", "classification_basis": "evidence",
         "primary_confidence": 0.5, "primary_margin": 0.1, "best_candidate_class": "STAR", "best_candidate_probability": 0.5}
    for j, c in enumerate(L.P_COLS):
        d[c] = P[:, j]
    for j, c in enumerate(L.PT_COLS):
        d[c] = PT[:, j]
    return pd.DataFrame(d)


def test_each_step_reads_its_own_run_real_for_step_1_and_end_to_end_stored_for_steps_2_and_3():
    n = 4
    stored_P, stored_PT = np.full((n, 3), 0.25), np.full((n, 3), 0.5)
    real = _cmp_frame(stored_P + 0.01, stored_PT, ["GALAXY"] * n)  # own fusion: PT equals the stored one, p_* and the label do not
    stor = _cmp_frame(stored_P, stored_PT + 0.01, ["STAR"] * n)  # stored P injected: p_* and the label equal the stored ones, PT is not looked at
    target = np.array(["STAR"] * n, object)
    acc = F.compare_kind(n=n, paired=np.ones(n, bool), stored_PT=stored_PT, stored_P=stored_P, runs={"N": {"real": real, "stored": stor}}, touch=np.zeros(n, bool),
                         target=target, stored_primary=target, stored_status=np.array(["CLASSIFIED"] * n, object), stored_basis=np.array(["evidence"] * n, object),
                         parent=np.zeros(n, bool), xray=np.zeros(n, bool))
    c = acc.c
    assert c["arm.N.s1.same_rows"] == n and c["arm.N.s2.same_rows"] == n and c["arm.N.s3.same_rows"] == n
    assert c["arm.N.e2e_p.same_rows"] == 0 and c["arm.N.e2e_label.same_rows"] == 0 and c["arm.N.e2e_primary.label_same"] == 0


def test_a_row_without_a_partner_never_counts_as_same_even_when_its_values_agree():
    acc = F.Acc()
    ours = np.full((3, 3), 0.5)
    same = F.float_stage(acc, "x", ours, ours.copy(), np.array([True, False, True]))
    assert same.tolist() == [True, False, True]
    assert acc.c["x.n"] == 3 and acc.c["x.paired"] == 2 and acc.c["x.same_rows"] == 2


def _n_vs_s3(n, *, label_differs, status_differs, touch, target, stored_primary=None):
    """compare_kind on hand-made frames where the arms N and S3 hold the SAME P (so step 2 sees no difference) and differ only in the label and/or the status."""
    P, PT = np.full((n, 3), 0.25), np.full((n, 3), 0.5)
    fn = _cmp_frame(P, PT, ["STAR"] * n)
    fs = _cmp_frame(P, PT, np.where(label_differs, "GALAXY", "STAR"))
    fs["classification_status"] = np.where(status_differs, "UNKNOWN", "CLASSIFIED")
    target = np.asarray(target, object)
    return F.compare_kind(n=n, paired=np.ones(n, bool), stored_PT=PT, stored_P=P, runs={"N": {"real": fn, "stored": fn}, "S3": {"real": fs, "stored": fs}},
                          touch=np.asarray(touch, bool), target=target, stored_primary=target if stored_primary is None else np.asarray(stored_primary, object),
                          stored_status=np.array(["CLASSIFIED"] * n, object), stored_basis=np.array(["evidence"] * n, object), parent=np.zeros(n, bool),
                          xray=np.zeros(n, bool)).c


@pytest.mark.parametrize("label_differs, status_differs", [(False, False), (True, False), (False, True), (True, True)])
def test_a_row_where_n_and_s3_differ_only_in_the_label_or_only_in_the_status_is_a_step_3_difference(label_differs, status_differs):
    """The step 3 N != S3 count (PREREG 8: the label OR the status differs) and its eight-cell table.  The ES review of f0de1da found that joining the two
    sames by `|` instead of `&` passed: no row differed in only one of the two."""
    n = 2  # one row that touches the r chain, one that does not; both carry the same difference
    c = _n_vs_s3(n, label_differs=[label_differs] * n, status_differs=[status_differs] * n, touch=[True, False], target=["STAR"] * n)
    differs = label_differs or status_differs
    assert c["ne_s3.s2"] == 0  # the P columns are equal: only step 3 sees it
    assert c["ne_s3.s3"] == (n if differs else 0)
    key = "ne_s3" if differs else "eq_s3"
    assert c[f"cell8.s3.touch.{key}.eq_stored"] == 1 and c[f"cell8.s3.notouch.{key}.eq_stored"] == 1
    assert sum(v for k, v in c.items() if k.startswith("cell8.s3.")) == n  # every row sits in exactly one of the eight cells


def test_the_step_3_n_s3_difference_fills_the_eight_cells_and_the_tag_of_the_rows_the_stored_run_gets_wrong():
    n = 8
    touch = [True] * 4 + [False] * 4
    label_differs = [False, True, False, True] * 2  # per group of four: nothing / label only / status only / both
    status_differs = [False, False, True, True] * 2
    target = np.array(["STAR"] * n, object)
    target[[1, 2]] = "GALAXY"  # N's stored label misses the target exactly on the label-only row 1 and the status-only row 2
    c = _n_vs_s3(n, label_differs=label_differs, status_differs=status_differs, touch=touch, target=target, stored_primary=["STAR"] * n)
    assert c["ne_s3.s2"] == 0 and c["ne_s3.s3"] == 6  # label only, status only and both, in both halves
    assert c["cell8.s3.touch.eq_s3.eq_stored"] == 1 and c["cell8.s3.touch.eq_s3.ne_stored"] == 0
    assert c["cell8.s3.touch.ne_s3.eq_stored"] == 1 and c["cell8.s3.touch.ne_s3.ne_stored"] == 2
    assert c["cell8.s3.notouch.eq_s3.eq_stored"] == 1 and c["cell8.s3.notouch.eq_s3.ne_stored"] == 0
    assert c["cell8.s3.notouch.ne_s3.eq_stored"] == 3 and c["cell8.s3.notouch.ne_s3.ne_stored"] == 0
    assert c["tag.s3.mismatch"] == 2 and c["tag.s3.tag.ne_s3_s3"] == 2 and c["tag.s3.tag.ne_s3"] == 2 and c["tag.s3.tag.ne_s3_s2"] == 0


def test_tag_counts_tallies_the_basis_values_of_the_mismatched_rows_only():
    acc = F.Acc()
    F.tag_counts(acc, "t", np.array([True, False, True, False]), {"flag": np.array([True, True, False, False])}, np.array(["a", "b", np.nan, "b"], object))
    assert acc.c["t.mismatch"] == 2 and acc.c["t.tag.flag"] == 1
    assert acc.c[f"t.basis{F.SEP}a"] == 1 and acc.c[f"t.basis{F.SEP}<missing>"] == 1
    assert f"t.basis{F.SEP}b" not in acc.c  # the two matching rows are not tallied


def test_control_compare_sees_one_ulp_a_label_and_the_stored_run_and_compares_two_different_paths(V, work, world, tmp_path, monkeypatch):
    """The speed-path control is the licence for the speed path: it must see a 1-ulp float, a changed label and a change in the stored-P run, and its two sides
    must really be different paths (the whole table without a reference, and the evidence rows only against the field's reference)."""
    files = write_world(world, tmp_path / "f")
    inp = IO.read_field(V, files, fast=False)
    orig, calls = R.run_arm, []

    def wrapped(version, t, arm, pos, paired, stored_PT, ref, workdir, **kw):
        real, stor, info = orig(version, t, arm, pos, paired, stored_PT, ref, workdir, **kw)
        calls.append({"n_table": len(t), "ref_given": ref is not None, "fast": kw.get("fast")})
        if kw.get("fast"):  # one change per column kind, each in a different row, only on the speed-path side
            real, stor = real.copy(), stor.copy()
            j = real.columns.get_loc("p_galaxy")
            real.iloc[0, j] = np.nextafter(real.iloc[0, j], 2.0)
            k = real.columns.get_loc("primary_class")
            real.iloc[1, k] = "QSO" if real.iloc[1, k] != "QSO" else "STAR"
            m = stor.columns.get_loc("p_qso")
            stor.iloc[2, m] = np.nextafter(stor.iloc[2, m], 2.0)
        return real, stor, info

    monkeypatch.setattr(R, "run_arm", wrapped)
    acc = R.control_compare(V, inp, work, expected_copies=3)
    c = acc.c
    assert c["control.n_rows"] == len(world.ev_blind)
    assert c["control.real.diff.p_galaxy"] == 1 and c["control.real.diff.primary_class"] == 1 and c["control.stored.diff.p_qso"] == 1
    assert sum(v for k, v in c.items() if ".diff." in k) == 3 and c["control.rows_any_diff"] == 3  # nothing else differs, the three rows are three rows
    full, fast = calls
    assert full["fast"] is False and not full["ref_given"] and full["n_table"] == len(inp.blind_rows)
    assert fast["fast"] is True and fast["ref_given"] and fast["n_table"] == len(set(world.ev_blind.object_id)) < full["n_table"]


@pytest.mark.parametrize("n_rows,any_diff", [(5, 1), (0, 0)])
def test_the_controls_verdict_needs_rows_compared_and_no_row_different(driven, monkeypatch, n_rows, any_diff):
    d = driven
    cache = d["tmp"] / f"cache_verdict_{n_rows}_{any_diff}"
    common = [a if a != str(d["tmp"] / "cache") else str(cache) for a in d["common"]]

    def fake(version, inp, workdir, expected_copies=None):
        acc = F.Acc()
        acc.add("control.n_rows", n_rows)
        acc.add("control.rows_any_diff", any_diff)
        return acc

    monkeypatch.setattr(R, "control_compare", fake)
    assert RC.main(["controls", *common]) == 2
    assert (cache / "now" / "speed_path_ok.txt").read_text().strip() == "0"
    with pytest.raises(L.ReconError, match="control fields have not passed"):
        RC.main(["fields", *common, "--code-versions", str(d["cv"]), "--arms", "N"])


def test_the_era_version_expects_three_density_copies_and_the_current_tree_has_exactly_three(driven):
    assert RC.EXPECTED_COPIES == {"era": 3}
    d = driven
    cache = d["tmp"] / "cache_era_label"
    common = list(d["common"])
    common[common.index("--version") + 1] = "era"
    common[common.index("--cache") + 1] = str(cache)
    del common[common.index("--now-commit"):common.index("--now-commit") + 2]  # the era version refuses a --now-commit (next test)
    assert RC.main(["controls", *common]) == 0  # the era rule (3 copies) holds for the current tree, which also has three
    assert (cache / "era" / "speed_path_ok.txt").read_text().strip() == "1"


# ----------------------------------------------------------------------- J. which code is run (the ES review of f0de1da: "now" = origin/main at the run)
def _small_code_dir(tmp_path, name="pre"):
    d = tmp_path / name
    (d / "sub").mkdir(parents=True)
    (d / "a.py").write_text("x = 1\n")
    (d / "sub" / "b.json").write_text("{}\n")
    return d


def test_the_tree_id_of_a_directory_is_the_git_tree_id_of_its_bytes_and_bytecode_is_not_code(tmp_path):
    d = _small_code_dir(tmp_path)
    (d / ".gitignore").write_text("a.py\n")  # a .gitignore inside the directory must not hide a file from the hash
    ref = tmp_path / "ref"
    shutil.copytree(d, ref)
    git("init", "-q", cwd=ref)
    git("add", "-A", "-f", cwd=ref)
    want = git("write-tree", cwd=ref)
    (d / "__pycache__").mkdir()
    (d / "__pycache__" / "a.cpython-313.pyc").write_bytes(b"\0\1")
    (d / "sub" / "__pycache__").mkdir()
    (d / "sub" / "__pycache__" / "b.cpython-313.pyc").write_bytes(b"\2")
    (d / "sub" / "stray.pyc").write_bytes(b"\3")
    assert L.tree_id_of_dir(d) == want
    assert L.tree_id_of_dir(d) == want  # and nothing was left behind in the directory (the hash does not write into it)
    assert sorted(p.name for p in d.iterdir()) == [".gitignore", "__pycache__", "a.py", "sub"]
    (d / "a.py").write_text("x = 2\n")  # one byte
    assert L.tree_id_of_dir(d) != want
    (d / "a.py").write_text("x = 1\n")
    assert L.tree_id_of_dir(d) == want
    (d / "extra.py").write_text("")  # one more file
    assert L.tree_id_of_dir(d) != want
    (d / "extra.py").unlink()
    (d / "sub" / "b.json").unlink()  # one file less
    assert L.tree_id_of_dir(d) != want
    (d / "sub" / "b.json").write_text("{}\n")
    assert L.tree_id_of_dir(d) == want
    os.chmod(d / "a.py", 0o755)  # the executable bit is part of a git tree
    assert L.tree_id_of_dir(d) != want


def test_a_code_identity_is_proven_from_the_bytes_and_a_wrong_directory_or_commit_id_is_refused(tmp_path):
    d = _small_code_dir(tmp_path)
    repo, commit, tree = make_code_repo(d, tmp_path)
    assert L.verify_code_identity(d, commit, repo) == {"commit": commit, "preprocess_tree": tree}
    (d / "a.py").write_text("x = 2\n")  # an edited file is not the code of that commit
    with pytest.raises(L.ReconError, match="not v2/Preprocess of commit"):
        L.verify_code_identity(d, commit, repo)
    (d / "a.py").write_text("x = 1\n")
    (d / "extra.py").write_text("")  # neither is a directory with one more file
    with pytest.raises(L.ReconError, match="not v2/Preprocess of commit"):
        L.verify_code_identity(d, commit, repo)
    (d / "extra.py").unlink()
    assert L.verify_code_identity(d, commit, repo)["preprocess_tree"] == tree
    git("--git-dir", str(repo), "tag", "-a", "-m", "a tag object", "t1", commit)
    tag_object = git("--git-dir", str(repo), "rev-parse", "refs/tags/t1")  # an annotated tag has an id of its own that peels to the commit
    assert tag_object != commit and git("--git-dir", str(repo), "rev-parse", f"{tag_object}^{{commit}}") == commit
    # a short id, a name that moves, capitals: refused with the instruction to give the full id (the next check would refuse them too, but without saying what to do)
    for bad in (commit[:12], "HEAD", "main", commit.upper()):
        with pytest.raises(L.ReconError, match="full 40-hex commit id"):
            L.verify_code_identity(d, bad, repo)
    for bad in ("0" * 40, tree, tag_object):  # an id the repository does not have, a tree id, an annotated tag's id
        with pytest.raises(L.ReconError):
            L.verify_code_identity(d, bad, repo)
    other = _small_code_dir(tmp_path, "pre_other")
    (other / "a.py").write_text("x = 3\n")
    with pytest.raises(L.ReconError, match="not v2/Preprocess of commit"):  # a real commit, but of other code
        L.verify_code_identity(other, commit, repo)


def test_the_driver_writes_down_which_code_it_ran_in_the_cache_the_fields_and_the_run_info(driven_cache):
    dc = driven_cache
    assert json.loads((dc["cache"] / "now" / "code_identity.json").read_text()) == {"commit": dc["commit"], "preprocess_tree": dc["tree"]}
    rec = json.loads((dc["cache"] / "now" / "A__fld_00.json").read_text())
    assert rec["preprocess_tree"] == dc["tree"] != "t" * 40  # the tree that was run, not the one the (era) code_versions table names
    out = dc["tmp"] / "out_identity"
    assert _aggregate(dc, dc["cache"], out) == 0
    extra = json.load(open(out / "run_info.json"))["extra"]
    assert extra["code_commit"] == dc["commit"] and extra["code_preprocess_tree"] == dc["tree"] and extra["preprocess_trees"] == [dc["tree"]]
    assert {r["preprocess_tree"] for r in csv.DictReader(open(out / "fields_now.csv"))} == {dc["tree"][:12]}


def test_the_driver_refuses_a_now_run_without_a_proven_commit_and_an_era_run_with_one(driven, tmp_path):
    d = driven

    def args(cache, drop_commit=False, **over):
        a = [x if x != str(d["tmp"] / "cache") else str(cache) for x in d["common"]]
        if drop_commit:
            del a[a.index("--now-commit"):a.index("--now-commit") + 2]
        for k, v in over.items():
            a[a.index(k) + 1] = v
        return a

    c1 = tmp_path / "c1"
    with pytest.raises(L.ReconError, match="needs --now-commit"):
        RC.main(["controls", *args(c1, drop_commit=True)])
    with pytest.raises(L.ReconError, match="needs --now-commit"):
        RC.main(["fields", *args(c1, drop_commit=True), "--code-versions", str(d["cv"]), "--arms", "N", "--full-path"])
    with pytest.raises(L.ReconError):  # an id that the repository does not have
        RC.main(["controls", *args(c1, **{"--now-commit": "1" * 40})])
    other = _small_code_dir(tmp_path)  # right commit, other directory: it is not that commit's code
    with pytest.raises(L.ReconError, match="not v2/Preprocess of commit"):
        RC.main(["controls", *args(c1, **{"--pre-dir": str(other)})])
    assert not (c1 / "now").exists() or not list((c1 / "now").iterdir())  # nothing was written for a run that was not proven
    with pytest.raises(L.ReconError, match="for --version now only"):
        RC.main(["controls", *args(tmp_path / "c2", **{"--version": "era"})])
    c3 = tmp_path / "c3"  # a cache that holds the identity of other code is not written into
    (c3 / "now").mkdir(parents=True)
    old = {"commit": "2" * 40, "preprocess_tree": "3" * 40}
    (c3 / "now" / "code_identity.json").write_text(json.dumps(old))
    with pytest.raises(L.ReconError, match="another code identity"):
        RC.main(["controls", *args(c3)])
    assert json.loads((c3 / "now" / "code_identity.json").read_text()) == old


def test_aggregate_refuses_a_now_cache_without_a_code_identity_or_with_fields_of_other_code(driven_cache):
    dc = driven_cache
    cache, _ = _copy_cache(dc, "cache_noident")
    (cache / "now" / "code_identity.json").unlink()
    out = dc["tmp"] / "out_noident"
    with pytest.raises(L.ReconError, match="code_identity.json is missing"):
        _aggregate(dc, cache, out)
    assert not out.exists()
    cache, _ = _copy_cache(dc, "cache_othertree")
    f = cache / "now" / "B__fld_02.json"
    rec = json.loads(f.read_text())
    rec["preprocess_tree"] = "9" * 40
    f.write_text(json.dumps(rec))
    out = dc["tmp"] / "out_othertree"
    with pytest.raises(L.ReconError, match="other code trees"):
        _aggregate(dc, cache, out)
    assert not out.exists()


def test_arm_o_is_requested_for_the_blind_evidence_only(V, work, world, driven, monkeypatch):
    with pytest.raises(L.ReconError, match="arm O"):  # the full-run evidence has no stored r: process_field itself refuses arm O there ...
        R.process_field(V, inputs_of(world), work, expected_copies=3, arms_blind=("N",), arms_full=("N", "O"))
    d = driven
    cache = d["tmp"] / "cache_arm_o"
    common = [a if a != str(d["tmp"] / "cache") else str(cache) for a in d["common"]]
    (cache / "now").mkdir(parents=True)
    (cache / "now" / "speed_path_ok.txt").write_text("1\n")
    seen = []

    def fake(version, inp, workdir, **kw):
        seen.append(kw)
        return {"blind": F.Acc(), "full": F.Acc(), "cross": F.Acc(), "info": {}, "recorder": []}

    monkeypatch.setattr(R, "process_field", fake)
    assert RC.main(["fields", *common, "--code-versions", str(d["cv"]), "--arms", "N,O"]) == 0  # ... so the driver does not ask for it
    assert len(seen) == 10 and all(k["arms_blind"] == ("N", "O") and k["arms_full"] == ("N",) for k in seen)


def test_disk_guard_needs_three_times_the_field_plus_the_margin(tmp_path, monkeypatch):
    store = IO.BlobStore(tmp_path / "no_clone_needed", tmp_path / "scratch", margin=700)
    monkeypatch.setattr(store, "free_bytes", lambda: 1000)
    store.check_disk([100])  # 3 * 100 + 700 = 1000: exactly enough
    store.check_disk([50, 50])
    with pytest.raises(IO.DiskStop):
        store.check_disk([101])  # one byte more
    store0 = IO.BlobStore(tmp_path / "no_clone_needed", tmp_path / "scratch", margin=0)
    monkeypatch.setattr(store0, "free_bytes", lambda: 1000)
    with pytest.raises(IO.DiskStop):  # the size of the field counts even with no margin
        store0.check_disk([400])
    store0.check_disk([333])


def test_a_full_disk_while_writing_a_blob_is_a_disk_stop_and_any_other_error_stays_an_error(tmp_path, monkeypatch):
    store = IO.BlobStore(tmp_path / "no_clone_needed", tmp_path / "scratch")
    real_open = builtins.open
    errno_now = [errno.ENOSPC]

    def fake_open(path, mode="r", *a, **k):
        if str(path).endswith("blob.bin"):
            raise OSError(errno_now[0], "simulated")
        return real_open(path, mode, *a, **k)

    monkeypatch.setattr(builtins, "open", fake_open)
    with pytest.raises(IO.DiskStop):
        store.cat("0" * 40, tmp_path / "blob.bin")
    errno_now[0] = errno.EACCES
    with pytest.raises(OSError) as ei:
        store.cat("0" * 40, tmp_path / "blob.bin")
    assert not isinstance(ei.value, IO.DiskStop) and ei.value.errno == errno.EACCES


# ---------------------------------------------------------------------------------------------- J. D3 (the same code in two environments)
def test_the_p_dump_is_the_codes_own_step_one_p_of_arm_n_and_not_the_stored_one(V, work, world):
    w = perturbed(world, V, work, p1=[0, 5])  # the stored P of rows 0 and 5 is one ulp off the code's own fusion
    inp = inputs_of(w)
    got = {}
    R.process_field(V, inp, work, expected_copies=3, arms_blind=("N",), arms_full=("N",), dump=lambda kind, arr: got.__setitem__(kind, arr.copy()))
    assert set(got) == {"blind", "full"} and got["full"].shape == (len(w.ev_full), 3)
    lo, _, _ = R.ref_tables(inp.blind_light, inp.qopt)
    t, pos, _ = L.build_table(inp.blind_rows, inp.ev_blind)
    plain, _ = L.run_stage5(V, t, work, density_ref=lo)
    expect = plain[list(L.PT_COLS)].to_numpy(float)[pos]
    assert got["blind"].shape == (len(w.ev_blind), 3) and F.rows_same3(got["blind"], expect).all()
    assert not F.rows_same3(got["blind"], w.ev_blind[list(L.PT_COLS)].to_numpy(float)).all()  # rows 0 and 5 differ from the stored P: the dump is not the stored P
    got.clear()
    R.process_field(V, inp, work, expected_copies=3, arms_blind=("S3",), arms_full=("S3",), dump=lambda kind, arr: got.__setitem__(kind, arr))
    assert got == {}  # no arm N, no dump


@pytest.fixture(scope="module")
def dumped(driven):
    """One ``fields --arms N --dump-p`` run of the 10 synthetic fields; tests copy the dump before they break it."""
    d = driven
    cache = d["tmp"] / "cache_d3"
    (cache / "now").mkdir(parents=True)
    (cache / "now" / "speed_path_ok.txt").write_text("1\n")
    common = [a if a != str(d["tmp"] / "cache") else str(cache) for a in d["common"]]
    dump_a = d["tmp"] / "dump_a"
    assert RC.main(["fields", *common, "--code-versions", str(d["cv"]), "--arms", "N", "--dump-p", str(dump_a)]) == 0
    return {**d, "cache_d3": cache, "common_d3": common, "dump_a": dump_a}


def _compare_env(dc, a, b, out):
    return RC.main(["compare-env", "--version", "now", "--dump-a", str(a), "--dump-b", str(b), "--input-blobs", str(dc["ib"]), "--out", str(out)])


def _cells(out):
    return {(r["set"], r["kind"], r["key"], r["agg"]): float(r["value"]) for r in csv.DictReader(open(out / "env_compare_now.csv"))}


def test_the_dump_run_leaves_an_environment_record_a_marker_per_field_and_the_counters_unchanged(dumped, driven_cache):
    base = dumped["dump_a"] / "now"
    env = json.loads((base / "env.json").read_text())
    import platform

    import scipy

    assert env == RC.env_record("now") and set(env) == {"version", "python", "numpy", "pandas", "scipy"}
    assert env["version"] == "now" and env["python"] == platform.python_version() and env["numpy"] == np.__version__ and env["pandas"] == pd.__version__ and env["scipy"] == scipy.__version__
    assert len(list(base.glob("*.done"))) == 10 and len(list(base.glob("*.npy"))) == 20
    assert {p.read_text().strip() for p in base.glob("*.done")} == {"blind,full"}
    records = sorted((dumped["cache_d3"] / "now").glob("[AB]__*.json"))
    assert len(records) == 10
    for p in records:  # keeping the P of arm N changes no counter of the run (field records only)
        a, b = json.loads(p.read_text()), json.loads((driven_cache["cache"] / "now" / p.name).read_text())
        for k in ("blind", "full", "cross", "arms", "fast"):
            assert a[k] == b[k], (p.name, k)


def test_two_identical_dumps_compare_equal_and_one_dumped_ulp_is_found(dumped, tmp_path):
    dc = dumped
    b = tmp_path / "dump_b"
    shutil.copytree(dc["dump_a"], b)
    assert _compare_env(dc, dc["dump_a"], b, tmp_path / "out_same") == 0
    got = _cells(tmp_path / "out_same")
    for s in ("A", "B"):
        for kind in ("blind", "full"):
            n = got[(s, kind, "env.n", "sum")]
            assert n > 0 and got[(s, kind, "env.same_rows", "sum")] == n and got[(s, kind, "fields", "sum")] == 5 and got[(s, kind, "env.max_ulp", "max")] == 0
    ri = json.load(open(tmp_path / "out_same" / "run_info.json"))["extra"]
    assert ri["same_environment"] is True and ri["n_fields"] == 10 and ri["env_a"] == ri["env_b"]
    f = b / "now" / "B__fld_02__blind.npy"  # one bit of one value, in another "environment"
    x = np.load(f)
    assert np.isfinite(x[1, 2])
    x[1, 2] = np.nextafter(x[1, 2], 2.0)
    np.save(f, x)
    env = json.loads((b / "now" / "env.json").read_text())
    env["pandas"] = "0.0.0-other"
    (b / "now" / "env.json").write_text(json.dumps(env))
    assert _compare_env(dc, dc["dump_a"], b, tmp_path / "out_diff") == 0
    got = _cells(tmp_path / "out_diff")
    n = got[("B", "blind", "env.n", "sum")]
    assert got[("B", "blind", "env.same_rows", "sum")] == n - 1 and got[("B", "blind", "env.QSO.n_diff_bits", "sum")] == 1 and got[("B", "blind", "env.max_ulp", "max")] == 1
    assert got[("B", "blind", "env.STAR.n_diff_bits", "sum")] == 0 and got[("A", "blind", "env.same_rows", "sum")] == got[("A", "blind", "env.n", "sum")]
    ri = json.load(open(tmp_path / "out_diff" / "run_info.json"))["extra"]
    assert ri["same_environment"] is False and ri["env_b"]["pandas"] == "0.0.0-other" and ri["env_a"]["pandas"] == pd.__version__


def test_the_environment_comparison_is_bitwise_not_a_tolerance(dumped, tmp_path):
    dc = dumped
    b = tmp_path / "dump_b"
    shutil.copytree(dc["dump_a"], b)
    for f in (b / "now").glob("*.npy"):  # every value moves by about 1e-12 (relative): a tolerance of 1e-9 would call this equal
        x = np.load(f)
        np.save(f, x * (1 + 1e-12))
    assert _compare_env(dc, dc["dump_a"], b, tmp_path / "out") == 0
    got = _cells(tmp_path / "out")
    assert got[("A", "blind", "env.same_rows", "sum")] < got[("A", "blind", "env.n", "sum")] * 0.5 and got[("A", "blind", "env.max_ulp", "max")] > 1000


@pytest.mark.parametrize("what,match", [("missing_done", "incomplete"), ("no_env_json", "env.json"), ("other_kinds", "different evidence kinds"), ("other_shape", "shapes")])
def test_the_environment_comparison_refuses_a_dump_that_is_not_a_complete_copy_of_the_other(dumped, tmp_path, what, match):
    dc = dumped
    b = tmp_path / "dump_b"
    shutil.copytree(dc["dump_a"], b)
    if what == "missing_done":
        (b / "now" / "A__fld_03.done").unlink()
    elif what == "no_env_json":
        (b / "now" / "env.json").unlink()
    elif what == "other_kinds":
        (b / "now" / "A__fld_03.done").write_text("blind\n")
    else:
        np.save(b / "now" / "A__fld_03__blind.npy", np.zeros((1, 3)))
    out = tmp_path / "out"
    with pytest.raises(L.ReconError, match=match):
        _compare_env(dc, dc["dump_a"], b, out)
    assert not out.exists()


def test_the_dump_option_refuses_what_would_give_an_unreliable_comparison(dumped, driven_cache, tmp_path, monkeypatch):
    dc, cv = dumped, str(dumped["cv"])
    with pytest.raises(L.ReconError, match="needs arm N"):
        RC.main(["fields", *dc["common_d3"], "--code-versions", cv, "--arms", "S3", "--dump-p", str(tmp_path / "d1")])
    cache, common = _copy_cache(driven_cache, "cache_without_dump")  # fields cached by a run that kept no dump
    with pytest.raises(L.ReconError, match="no P dump"):
        RC.main(["fields", *common, "--code-versions", cv, "--arms", "N", "--dump-p", str(tmp_path / "d2")])
    other = tmp_path / "dump_other"
    shutil.copytree(dc["dump_a"], other)
    env = json.loads((other / "now" / "env.json").read_text())
    env["numpy"] = "0.0.0-other"
    (other / "now" / "env.json").write_text(json.dumps(env))
    with pytest.raises(L.ReconError, match="another environment"):
        RC.main(["fields", *dc["common_d3"], "--code-versions", cv, "--arms", "N", "--dump-p", str(other)])


def test_a_field_that_is_run_again_starts_from_a_clean_dump(dumped, tmp_path, monkeypatch):
    dc, cv = dumped, str(dumped["cv"])
    dump = tmp_path / "dump_rerun"
    shutil.copytree(dc["dump_a"], dump)
    cache = tmp_path / "cache_rerun"
    shutil.copytree(dc["cache_d3"], cache)
    common = [a if a != str(dc["cache_d3"]) else str(cache) for a in dc["common_d3"]]
    (cache / "now" / "A__fld_00.json").unlink()  # this field is to be run again; its old dump (marker and values) is still there
    (dump / "now" / "A__fld_00__stray.npy").write_bytes(b"left over by an earlier attempt")

    def boom(*a, **k):
        raise RuntimeError("run failed")

    monkeypatch.setattr(R, "process_field", boom)
    with pytest.raises(RuntimeError, match="run failed"):  # the failed attempt must not leave a marker that says "dumped"
        RC.main(["fields", *common, "--code-versions", cv, "--arms", "N", "--dump-p", str(dump)])
    assert not (dump / "now" / "A__fld_00.done").exists() and not list((dump / "now").glob("A__fld_00__*.npy"))
    monkeypatch.undo()
    assert RC.main(["fields", *common, "--code-versions", cv, "--arms", "N", "--dump-p", str(dump)]) == 0
    assert (dump / "now" / "A__fld_00.done").read_text().strip() == "blind,full"
    assert sorted(p.name for p in (dump / "now").glob("A__fld_00__*.npy")) == ["A__fld_00__blind.npy", "A__fld_00__full.npy"]
    for kind in ("blind", "full"):  # and the new values are the ones of the first run
        assert np.array_equal(np.load(dump / "now" / f"A__fld_00__{kind}.npy"), np.load(dc["dump_a"] / "now" / f"A__fld_00__{kind}.npy"), equal_nan=True)


def test_the_dump_callback_of_the_driver_saves_every_bit_names_files_by_set_field_and_kind_and_lists_the_kinds_it_saved(driven, monkeypatch):
    d = driven
    cache = d["tmp"] / "cache_dump_cb"
    (cache / "now").mkdir(parents=True)
    (cache / "now" / "speed_path_ok.txt").write_text("1\n")
    common = [a if a != str(d["tmp"] / "cache") else str(cache) for a in d["common"]]
    dump = d["tmp"] / "dump_cb"
    rng = np.random.default_rng(11)
    arrays = {}

    def fake(version, inp, workdir, **kw):
        field = inp.ev_blind.object_id.iloc[0]  # any value that differs from field to field is enough to tell the files apart
        arrays[field] = {"blind": rng.random((7, 3)) * np.array([1, 1e-3, 1e-7]), "full": rng.random((4, 3)) * np.array([1, 1e-3, 1e-7])}
        kw["dump"]("blind", arrays[field]["blind"])
        if len(arrays) % 2:  # every other field dumps no "full" kind: the marker lists what was saved
            kw["dump"]("full", arrays[field]["full"])
        return {"blind": F.Acc(), "full": F.Acc(), "cross": F.Acc(), "info": {}, "recorder": []}

    monkeypatch.setattr(R, "process_field", fake)
    assert RC.main(["fields", *common, "--code-versions", str(d["cv"]), "--arms", "N", "--dump-p", str(dump)]) == 0
    base = dump / "now"
    blobs = IO.read_input_blobs(d["ib"])
    n_full = 0
    for (s, f) in sorted(blobs):
        tag = f"{RC.SET_LABEL[s]}__{f}"
        kinds = (base / f"{tag}.done").read_text().strip().split(",")
        assert kinds in (["blind"], ["blind", "full"])
        assert sorted(p.name for p in base.glob(f"{tag}__*.npy")) == [f"{tag}__{k}.npy" for k in kinds]
        n_full += "full" in kinds
        for k in kinds:  # whatever the run handed over is on disk bit for bit (no rounding, no cast)
            got = np.load(base / f"{tag}__{k}.npy")
            assert got.dtype == np.float64 and got.shape in ((7, 3), (4, 3))
            assert any(F.rows_same3(got, a[k]).all() for a in arrays.values() if a[k].shape == got.shape)
    assert n_full == 5


# ------------------------------------------------------------------------------- I. after the values-stage defect (conditions of the evaluation session)
FACTS = HERE.parents[2] / "benchmark" / "lowlat_qso" / "posthoc_gates" / "replay_facts"


def test_picked_columns_in_the_committed_inventories_only_the_gaia_g_column_is_not_in_every_stored_file():
    """Condition 1: every column the tool picks by name against the committed column inventories of the 400 fields (names and file counts only)."""
    rows = PC.picked_rows(PC.string_constants(RECON), PC.read_inventory(FACTS), PC.built_names(RECON))
    by = {r["column"]: r for r in rows}
    assert [r["column"] for r in rows if not r["in_every_file"]] == [G_COL]
    assert by[G_COL]["A_objects_blind"] == "200/200" and by[G_COL]["B_objects_blind"] == "199/200" and by[G_COL]["B_objects"] == "199/200"
    for c in ("object_id", "ra", "dec", G_COL, "primary_class", "classification_status", "classification_basis", "parent_object_id", "catalogs", "base_class", "r",
              "evidence_json", "p_qso", "p_qso_training_prior", "std_mag__ls_r"):
        assert c in by, c
    assert by["ls_r_mag"]["origin"].startswith("made by the tool") and by["p_star_training_prior"]["origin"].startswith("built") and by["ls_r_mag"]["in_every_file"]
    assert by["r"]["A_qso_options_blind"] == "200/200" and by["p_qso"]["B_objects_blind_evidence"] == "193/193" and by["p_qso"]["A_objects_evidence"] == "199/199"


def test_picked_columns_scan_reads_the_constants_of_the_tool_files_and_flags_a_column_that_a_file_lacks(tmp_path):
    tool = tmp_path / "tool"
    tool.mkdir()
    for i, f in enumerate(PC.TOOL_FILES):
        (tool / f).write_text('X = "colA"\nY = "not_a_column"\n' if i == 0 else 'Z = "other"\n', encoding="utf-8")
    consts = PC.string_constants(tool)
    assert consts["colA"] == [f"{PC.TOOL_FILES[0]}:1"] and consts["other"][0].startswith(PC.TOOL_FILES[1]) and len(consts["other"]) == len(PC.TOOL_FILES) - 1
    inv = {("A", "objects_blind"): {"files": 4, "cols": {"colA": 3, "other": 4, "unused": 4}}, ("B", "objects_blind"): {"files": 2, "cols": {"colA": 2, "other": 2}}}
    rows = {r["column"]: r for r in PC.picked_rows(consts, inv, {"made_here": "built: x"})}
    assert set(rows) == {"colA", "other", "made_here"}  # 'unused' is in the inventory but not picked; 'not_a_column' is picked but in no inventory
    assert rows["colA"]["in_every_file"] is False and rows["colA"]["A_objects_blind"] == "3/4" and rows["colA"]["B_objects_blind"] == "2/2"
    assert rows["other"]["in_every_file"] is True and rows["made_here"]["used_at"] == "(built)" and rows["made_here"]["A_objects_blind"] == ""


def test_picked_columns_command_writes_the_table_and_the_run_info(tmp_path):
    out = tmp_path / "pc"
    assert PC.main(["--replay-facts", str(FACTS), "--out", str(out)]) == 0
    rows = list(csv.DictReader(open(out / "picked_columns.csv")))
    assert [r["column"] for r in rows if r["in_every_file"] == "False"] == [G_COL]
    extra = json.load(open(out / "run_info.json"))["extra"]
    assert extra["not_in_every_file"] == [G_COL] and extra["n_columns"] == len(rows)


def _field_inputs_without(world, **drop):
    inp = inputs_of(world)
    for k in drop:
        setattr(inp, k, None)
    return inp


@pytest.mark.parametrize("missing", [("ev_blind",), ("ev_full",), ("ev_blind", "ev_full"), ("objects",)])
def test_a_field_without_some_of_its_files_is_counted_and_does_not_stop_the_run(V, work, world, missing):
    """The inventories: one set-A field has no evidence files and seven set-B fields have none (199/200 and 193/200 files): the field is counted with what it has.
    (``qso_options_blind`` is in all 400 fields, so a field without it is not a case; arm O could not run on it.)"""
    inp = _field_inputs_without(world, **{k: None for k in missing})
    res = R.process_field(V, inp, work, expected_copies=3, fast=True)
    assert res["blind"].c["ref.absent." + G_COL] == 0
    if "ev_blind" in missing:
        assert res["blind"].c.get("n_rows", 0) == 0 and res["cross"].c is not None
    else:
        assert res["blind"].c["n_rows"] == len(world.ev_blind)
    if "ev_full" in missing or "objects" in missing:
        assert res["full"].c.get("n_rows", 0) == 0
    else:
        assert res["full"].c["n_rows"] == len(world.ev_full)


def test_a_field_whose_directory_lacks_the_evidence_files_is_read_and_counted(V, work, world, tmp_path):
    """The same case from the files: the field directory holds no ``objects_blind_evidence.csv.gz`` / ``objects_evidence.csv.gz`` (8 of the 400 fields)."""
    files = write_world(world, tmp_path / "f")
    files = {k: v for k, v in files.items() if "evidence" not in k}
    inp = IO.read_field(V, files, fast=True)
    assert inp.ev_blind is None and inp.ev_full is None and inp.qopt is not None and len(inp.blind_light) == len(world.stored)
    res = R.process_field(V, inp, work, expected_copies=3, fast=True)
    assert res["blind"].c.get("n_rows", 0) == 0 and res["full"].c.get("n_rows", 0) == 0 and res["blind"].c["ref.absent." + G_COL] == 0


@pytest.fixture(scope="module")
def driven_again(driven_cache):
    """Two fields computed again into a new cache, controls first: what the evaluation session's condition 2 does with the real fields."""
    dc = driven_cache
    new = dc["tmp"] / "cache_again"
    common = [a if a != str(dc["cache"]) else str(new) for a in dc["common_c"]]
    assert RC.main(["controls", *common]) == 0
    assert RC.main(["fields", *common, "--code-versions", str(dc["cv"]), "--arms", "N", "--only", "A__fld_01,B__fld_03"]) == 0
    return {**dc, "new": new, "common_n": common}


def test_fields_only_computes_exactly_the_chosen_fields_and_refuses_unknown_tags(driven_again):
    da = driven_again
    done = sorted(p.name for p in (da["new"] / "now").glob("[AB]__*.json"))
    assert done == ["A__fld_01.json", "B__fld_03.json"]
    assert sorted(p.name for p in (da["new"] / "now" / RC.SIDECAR_DIR).glob("*.json")) == done  # one tool record per field computed, in a folder of its own
    with pytest.raises(L.ReconError, match="unknown field tags"):
        RC.main(["fields", *da["common_n"], "--code-versions", str(da["cv"]), "--arms", "N", "--only", "A__nope"])
    blobs = IO.read_input_blobs(da["ib"])
    assert RC.select_fields(blobs, None) == sorted(blobs) and RC.select_fields(blobs, "controls") == RC.control_list(blobs)
    assert RC.select_fields(blobs, "B__fld_03,A__fld_01,A__fld_01") == [("independent_fields", "fld_01"), ("independent_fields_b", "fld_03")]
    many = {(s, f"n{i}"): None for s in ("independent_fields", "independent_fields_b") for i in (3, 1, 0, 7, 5, 2, 6, 4)}  # 8 fields per set: 'controls' are the first five of each, sorted
    assert RC.select_fields(many, "controls") == [(s, f"n{i}") for s in ("independent_fields", "independent_fields_b") for i in range(5)]
    assert len(RC.select_fields(many, None)) == 16


def _compare_cache(da, new, out, only="A__fld_01,B__fld_03"):
    return RC.main(["compare-cache", "--version", "now", "--old-cache", str(da["cache"]), "--new-cache", str(new), "--input-blobs", str(da["ib"]), "--only", only, "--out", str(out)])


def test_computing_a_field_again_gives_the_same_bytes_and_compare_cache_says_so(driven_again, tmp_path):
    da = driven_again
    out = tmp_path / "cc"
    assert _compare_cache(da, da["new"], out) == 0
    rows = list(csv.DictReader(open(out / "cache_compare_now.csv")))
    assert [(r["file"], r["same"]) for r in rows] == [("A__fld_01", "True"), ("B__fld_03", "True"), ("control.csv", "True"), ("speed_path_ok.txt", "True")]
    assert all(len(r["sha256_old"]) == 64 and r["sha256_old"] == r["sha256_new"] for r in rows)
    extra = json.load(open(out / "run_info.json"))["extra"]
    assert extra["n_same"] == 4 and extra["n_compared"] == 4 and extra["only"] == "A__fld_01,B__fld_03"


def test_compare_cache_sees_one_added_byte_and_a_missing_file(driven_again, tmp_path):
    da = driven_again
    new = tmp_path / "n2"
    shutil.copytree(da["new"], new)
    f = new / "now" / "A__fld_01.json"
    f.write_bytes(f.read_bytes() + b" ")
    (new / "now" / "B__fld_03.json").unlink()
    out = tmp_path / "cc2"
    assert _compare_cache(da, new, out) == 2
    rows = {r["file"]: r for r in csv.DictReader(open(out / "cache_compare_now.csv"))}
    assert rows["A__fld_01"]["same"] == "False" and rows["A__fld_01"]["sha256_old"] != rows["A__fld_01"]["sha256_new"]
    assert rows["B__fld_03"]["same"] == "False" and rows["B__fld_03"]["new_exists"] == "False" and rows["B__fld_03"]["sha256_new"] == ""
    assert rows["control.csv"]["same"] == "True"
    assert json.load(open(out / "run_info.json"))["extra"]["n_same"] == 2


def test_every_field_has_a_tool_record_next_to_its_file_and_the_field_file_does_not_hold_it(driven_cache):
    dc = driven_cache
    want = {f: hashlib.sha256((RECON / f).read_bytes()).hexdigest() for f in RC.TOOL_FILES}
    fields = sorted((dc["cache"] / "now").glob("[AB]__*.json"))
    assert len(fields) == 10
    for p in fields:
        sc = json.loads(RC.sidecar_path(p).read_text())
        assert sc["files_sha256"] == want and sc["finished_utc"].endswith("Z")
        assert (sc["commit"] is None) == (sc["dirty"] is None) and (sc["commit"] is None or re.fullmatch(r"[0-9a-f]{40}", sc["commit"]))
        assert "files_sha256" not in p.read_text() and "finished_utc" not in p.read_text()  # the bytes of the field file do not depend on the record


def test_tool_identity_names_the_commit_and_says_whether_the_tool_files_differ_from_it(tmp_path):
    plain, repo = tmp_path / "plain", tmp_path / "repo"
    for d in (plain, repo):
        d.mkdir()
        for f in RC.TOOL_FILES:
            shutil.copy(RECON / f, d / f)
    want = {f: hashlib.sha256((RECON / f).read_bytes()).hexdigest() for f in RC.TOOL_FILES}
    assert RC.tool_identity(plain) == {"commit": None, "dirty": None, "files_sha256": want}  # a copy outside a repository
    git("init", "-q", cwd=repo)
    git("add", ".", cwd=repo)
    git("-c", "commit.gpgsign=false", "commit", "-q", "-m", "tool", cwd=repo)
    commit = git("rev-parse", "HEAD", cwd=repo)
    assert RC.tool_identity(repo) == {"commit": commit, "dirty": False, "files_sha256": want}
    (repo / "unrelated.txt").write_text("x")  # files that are not the tool's do not count
    assert RC.tool_identity(repo)["dirty"] is False
    (repo / "recon_run.py").write_text((repo / "recon_run.py").read_text() + "\n# changed\n")
    idt = RC.tool_identity(repo)
    assert idt["dirty"] is True and idt["commit"] == commit and idt["files_sha256"]["recon_run.py"] != want["recon_run.py"]


def test_aggregate_writes_the_tool_commit_of_every_field_and_refuses_fields_without_a_record(driven_cache):
    dc = driven_cache
    out = dc["tmp"] / "out_tool"
    assert _aggregate(dc, dc["cache"], out) == 0
    extra = json.load(open(out / "run_info.json"))["extra"]
    assert sum(extra["tool_commit_counts"].values()) == 10 and len(extra["tool_commit_by_field"]) == 10 and extra["tool_commit_assumed_fields"] == []
    recorded = {p.stem: json.loads(p.read_text()) for p in (dc["cache"] / "now" / RC.SIDECAR_DIR).glob("*.json")}
    assert extra["tool_dirty_fields"] == sorted(t for t, r in recorded.items() if r["dirty"])  # the fields that a tool differing from its commit computed (none when the tree is clean)
    assert extra["tool_commit_by_field"] == {t: r["commit"] for t, r in sorted(recorded.items())}
    rows = list(csv.DictReader(open(out / "fields_now.csv")))
    assert {r["tool_commit_source"] for r in rows} == {"recorded"} and len(rows) == 20
    # fields computed before records were written
    cache, _ = _copy_cache(dc, "cache_norecord")
    shutil.rmtree(cache / "now" / RC.SIDECAR_DIR)
    with pytest.raises(L.ReconError, match="no record of the tool code"):
        _aggregate(dc, cache, dc["tmp"] / "out_norecord")
    assert not (dc["tmp"] / "out_norecord").exists()
    commit = "ab" * 20

    def agg(out_name, commit_arg):
        return RC.main(["aggregate", "--version", "now", "--cache", str(cache), "--input-blobs", str(dc["ib"]), "--out", str(dc["tmp"] / out_name), "--unrecorded-tool-commit", commit_arg])

    with pytest.raises(L.ReconError, match="40-hex"):
        agg("out_badcommit", commit[:12])
    assert agg("out_assumed", commit) == 0
    extra = json.load(open(dc["tmp"] / "out_assumed" / "run_info.json"))["extra"]
    assert extra["tool_commit_counts"] == {commit: 10} and len(extra["tool_commit_assumed_fields"]) == 10
    rows = list(csv.DictReader(open(dc["tmp"] / "out_assumed" / "fields_now.csv")))
    assert {(r["tool_commit"], r["tool_commit_source"]) for r in rows} == {(commit[:12], "assumed")}
    # a cache of two kinds: one field has its record, the others are assumed
    (cache / "now" / RC.SIDECAR_DIR).mkdir()
    own = "cd" * 20  # a commit of its own for the recorded field, so that the table has two commits to keep apart
    rec = json.loads((dc["cache"] / "now" / RC.SIDECAR_DIR / "A__fld_00.json").read_text())
    rec["commit"] = own
    (cache / "now" / RC.SIDECAR_DIR / "A__fld_00.json").write_text(json.dumps(rec))
    assert agg("out_mixed", commit) == 0
    extra = json.load(open(dc["tmp"] / "out_mixed" / "run_info.json"))["extra"]
    assert sum(extra["tool_commit_counts"].values()) == 10 and "A__fld_00" not in extra["tool_commit_assumed_fields"] and len(extra["tool_commit_assumed_fields"]) == 9
    assert extra["tool_commit_counts"] == {own: 1, commit: 9}
    by_field = extra["tool_commit_by_field"]  # every field has the commit that computed it: its own record or the assumed one
    assert by_field["A__fld_00"] == own and {c for t, c in by_field.items() if t != "A__fld_00"} == {commit} and len(by_field) == 10
    rows = {(r["set"], r["field"]): r for r in csv.DictReader(open(dc["tmp"] / "out_mixed" / "fields_now.csv")) if r["kind"] == "blind"}
    assert rows[("A", "fld_00")]["tool_commit_source"] == "recorded" and rows[("A", "fld_01")]["tool_commit_source"] == "assumed"

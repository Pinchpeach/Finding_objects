"""The compiled Stage-1 pair kernel (2.69.1, v2/native/src/pair.rs, ``fo_native.assess_pair``) returns the exact values of
``association_model.assess_pair``.

Stage 1 asks for ~10^5 pairs in a dense field, and every value it returns (separation, sigma, posterior, ...) is written
to source_association.csv or decides a match, so "close" is not enough: each float must have the same bits.  The kernel
repeats the Python operations in the same order with CPython's own math.hypot (3.11's and 3.12/3.13's), atan2 special
cases, ``x ** 2`` through pow() and no fused multiply-add.  A float's repr is unique to its bits, so the tests compare
reprs.  The tests that need the module skip without it; the Unit tests workflow builds it and fails on a skip.
"""

from __future__ import annotations

import importlib.util
import math
import random
import struct
import sys
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Preprocess"))
import association_model as am  # noqa: E402


def _native():
    return pytest.importorskip("fo_native", reason="the compiled module (v2/native) is not built here; CI builds it")


def _assessor():
    mod = _native()
    if am._hypot_version() is None:
        pytest.skip(f"Python {sys.version_info[:2]}: the kernel mirrors the math.hypot of 3.11-3.13 only (falls back elsewhere)")
    return am.PairAssessor(native=mod)


def _random_det(rng: random.Random, base: dict | None = None) -> dict:
    """A detection with the inputs assess_pair reads, including the awkward ones: strings, ints, NaN, +-0, huge
    proper motions, poles, the RA wrap, case variants of the PM keys, and random bit patterns."""

    def bits():
        return struct.unpack("<d", struct.pack("<Q", rng.getrandbits(64)))[0]

    def anyf():
        k = rng.random()
        if k < 0.03:
            return rng.choice((math.nan, math.inf, -math.inf, 0.0, -0.0, 5e-324, 1e308))
        if k < 0.06:
            return bits()
        return rng.uniform(-1.0, 1.0) * 10 ** rng.uniform(-6.0, 6.0)

    if base is None or rng.random() < 0.2:
        ra = rng.uniform(0.0, 360.0) if rng.random() > 0.05 else rng.choice((0.0, -0.0, 359.9999999, 360.0, anyf()))
        dec = rng.uniform(-90.0, 90.0) if rng.random() > 0.1 else rng.choice((90.0, -90.0, 89.9999, rng.uniform(85.0, 90.0)))
    else:
        ra = float(base["ra"]) + rng.gauss(0.0, 1.0) / 3600.0 * 10 ** rng.uniform(-2.0, 1.5)
        dec = min(90.0, max(-90.0, float(base["dec"]) + rng.gauss(0.0, 1.0) / 3600.0 * 10 ** rng.uniform(-2.0, 1.5)))
    d = {"ra": rng.choice((ra, ra, str(ra))), "dec": dec, "catalog": rng.choice(("Gaia DR3", "AllWISE", "Legacy Surveys DR10", "NED", ""))}
    if rng.random() < 0.6:
        d["ref_epoch"] = rng.choice((2016.0, 2000.0, 1991.25, rng.uniform(1950.0, 2025.0), None, "", "nan", "2016.0", 2016))
    if rng.random() < 0.4:
        d[rng.choice(("pmra", "PMRA"))] = rng.choice((rng.gauss(0.0, 50.0), rng.gauss(0.0, 5000.0), None, math.nan, "3.5", anyf()))
        if rng.random() < 0.9:
            d[rng.choice(("pmdec", "PMDEC"))] = rng.choice((rng.gauss(0.0, 50.0), None, math.nan, anyf()))
        if rng.random() < 0.7:
            d["pmra_error"] = rng.choice((abs(rng.gauss(0.0, 0.5)), rng.uniform(0.0, 50.0), None, 0.0, -1.0, anyf()))
        if rng.random() < 0.7:
            d["pmdec_error"] = rng.choice((abs(rng.gauss(0.0, 0.5)), None, math.nan, anyf()))
    d["poserr_arcsec"] = rng.choice((rng.uniform(0.001, 0.05), 10 ** rng.uniform(-4.0, 1.5), 0.0, math.nan, "0.1", anyf()))
    if rng.random() < 0.7:
        d["psf_fwhm_arcsec"] = rng.choice((rng.uniform(0.1, 20.0), 0.0, -0.0, None, math.nan, 6.1, anyf()))
    if rng.random() < 0.6:
        d["max_radius_arcsec"] = rng.choice((5.0, 1.0, 15.0, rng.uniform(0.1, 120.0), math.nan, 3, anyf()))
    return d


def _same(want, got) -> bool:
    return list(want) == list(got) and repr(want) == repr(got) and [type(v) for v in want.values()] == [type(v) for v in got.values()]


def test_the_keys_are_those_of_assess_pair():
    d = {"ra": 10.0, "dec": 20.0, "poserr_arcsec": 0.1}
    assert tuple(am.assess_pair(d, d, None)) == am.PAIR_KEYS


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_pairs_give_the_python_values(seed):
    assess = _assessor()
    rng = random.Random(seed)
    bad = []
    for _ in range(20000):
        a = _random_det(rng)
        b = _random_det(rng, a)
        rho = rng.choice((None, None, rng.uniform(0.0, 0.2), 10 ** rng.uniform(-8.0, 0.0), 0.0, -0.0, -1.0, math.nan, 1))
        want = am.assess_pair(a, b, rho)
        got = assess(a, b, rho)
        if not _same(want, got):
            bad.append((a, b, rho, want, got))
    assert not bad, bad[:3]


def test_an_infinite_position_raises_as_in_python():
    """math.sin(inf) raises ValueError in assess_pair; the kernel would give NaN, so such a pair takes the Python path."""
    assess = _assessor()
    a = {"ra": math.inf, "dec": 10.0, "poserr_arcsec": 0.1, "ref_epoch": 2016.0, "pmra": 5.0, "pmdec": 1.0}
    b = {"ra": 1.0, "dec": 10.0, "poserr_arcsec": 0.1, "ref_epoch": 2000.0}
    with pytest.raises(ValueError):
        am.assess_pair(a, b, None)
    with pytest.raises(ValueError):
        assess(a, b, None)


def test_bad_inputs_raise_the_python_exception_types():
    assess = _assessor()
    good = {"ra": 1.0, "dec": 2.0, "poserr_arcsec": 0.1}
    for bad, exc in (({"dec": 2.0, "poserr_arcsec": 0.1}, KeyError), ({"ra": "x", "dec": 2.0, "poserr_arcsec": 0.1}, ValueError), ({"ra": 1.0, "dec": 2.0}, KeyError)):
        for f in (am.assess_pair, assess):
            with pytest.raises(exc):
                f(good, bad, None)
    with pytest.raises(TypeError):
        assess(good, good, "0.1")


def test_a_recycled_id_is_not_a_cache_hit():
    """The cache is keyed by id(dict); a different dict at the same address must be read afresh."""
    assess = _assessor()
    a = {"ra": 150.0, "dec": 2.0, "poserr_arcsec": 0.05}
    old = {"ra": 150.001, "dec": 2.0, "poserr_arcsec": 0.3}
    new = {"ra": 150.0002, "dec": 2.0001, "poserr_arcsec": 0.1}
    assess(a, old, None)
    assess.cache[id(new)] = assess.cache.pop(id(old))  # what a freed and reused address would look like
    assert repr(assess(a, new, None)) == repr(am.assess_pair(a, new, None))


def test_the_self_check_accepts_the_module_and_rejects_a_wrong_one(monkeypatch):
    mod = _native()
    if am._hypot_version() is None:
        pytest.skip("no kernel for this Python")
    assert am.native_pair_agrees(mod)

    class OneUlpOff:
        PairInputs = mod.PairInputs

        @staticmethod
        def assess_pair(*args):
            out = list(mod.assess_pair(*args))
            out[3] = math.nextafter(out[3], math.inf)  # separation_arcsec
            return tuple(out)

    assert not am.native_pair_agrees(OneUlpOff)
    monkeypatch.setitem(sys.modules, "fo_native", OneUlpOff)
    monkeypatch.setattr(am, "_NATIVE_PAIR", None)
    monkeypatch.delenv("V2_NATIVE", raising=False)
    with pytest.warns(RuntimeWarning):
        assert am._native_pair() is None
    assert am.PairAssessor().native is None


def test_the_switch_off_a_missing_module_and_other_pythons_take_python(monkeypatch):
    monkeypatch.setattr(am, "_NATIVE_PAIR", None)
    monkeypatch.setenv("V2_NATIVE", "0")
    assert am._native_pair() is None and am.PairAssessor().native is None
    monkeypatch.delenv("V2_NATIVE")
    monkeypatch.setitem(sys.modules, "fo_native", None)  # import fails
    assert am._native_pair() is None
    for version, expected in (((3, 10), None), ((3, 11), 311), ((3, 12), 312), ((3, 13), 312), ((3, 14), None)):
        monkeypatch.setattr(sys, "version_info", version + (0, "final", 0))
        assert am._hypot_version() == expected
    assert am._native_pair() is None  # 3.14 here
    d = {"ra": 1.0, "dec": 2.0, "poserr_arcsec": 0.1}
    assert am.PairAssessor()(d, d, None) == am.assess_pair(d, d, None)


def test_every_pair_stage1_asks_for_in_a_real_field(monkeypatch, tmp_path):
    """Stage 1 on the committed NGC 4522 raw data, every assess call checked against the Python function."""
    assess = _assessor()
    spec = importlib.util.spec_from_file_location("s1_native_pair", V2 / "Preprocess" / "01_source_association.py")
    s1 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s1)
    calls, bad = [0], []

    class Checked:
        def __call__(self, a, b, rho=None):
            calls[0] += 1
            want, got = am.assess_pair(a, b, rho), assess(a, b, rho)
            if not _same(want, got):
                bad.append((a, b, rho))
            return want

    monkeypatch.setattr(s1, "PairAssessor", Checked)
    s1.run(V2 / "rawdata", tmp_path / "source_association.csv")
    assert calls[0] > 1000 and not bad, (calls[0], bad[:3])

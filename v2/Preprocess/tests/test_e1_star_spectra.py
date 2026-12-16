"""Tests of ``benchmark/lowlat_qso/e1_star_spectra/measure_spectra.py`` (PREREG_E1_STAR_SPECTRA, sections 3-5, 5th edition) on made-up spectra and a made-up query result.

No file of the repository is read and nothing is requested: every spectrum here is built in the test (a flat model, Gaussian lines, a seeded noise).  The numbers of the
lock document are fixed from both sides of each edge (3 sigma, +5, 1 %, z > 0.1, the 3875-9125 range, half of the pixels, 2 arcsec, S/N 2) and the three states of the three
terms and the five sentences are written out by hand from section 5 (not computed by the rule they test).
"""

from __future__ import annotations

import ast
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "e1_star_spectra"))
import measure_spectra as M  # noqa: E402

LN10E4 = math.log(10.0) * 1e-4
D, N, U = M.ABS_DETECTED, M.ABS_NOT, M.ABS_UNMEASURABLE          # 검출 / 검출 아님 / 측정 불가
PY, PN, PU = M.PAIR_YES, M.PAIR_NO, M.PAIR_UNDECIDED             # 있음 / 없음 / 판단 불가
QY, QN, QU = M.QSO_YES, M.QSO_NO, M.QSO_UNKNOWN                  # 있음 / 없음 / 확인 못함
S1, S2, S3, S4, S5 = M.VERDICTS


# ------------------------------------------------------------------------------------------------------------------------------ made-up spectra
def make(seed=0, level=10.0, sigma=1.0, lo=3600.0, hi=10300.0):
    wave = 10.0 ** np.arange(math.log10(lo), math.log10(hi), 1e-4)
    rng = np.random.default_rng(seed)
    model = np.full(len(wave), level)
    return {"wave": wave, "flux": model + rng.normal(0.0, sigma, len(wave)), "ivar": np.full(len(wave), 1.0 / sigma**2), "and_mask": np.zeros(len(wave), int), "model": model}


def gauss(wave, centre, amp, sig):
    return amp * np.exp(-0.5 * ((wave - centre) / sig) ** 2)


def valid(s):
    return M.valid_pixels(s["flux"], s["ivar"], s["and_mask"])


def flat_line(centre, depth_pixels=(), flux_in=50.0, level=100.0, half=60):
    """1 A pixels at half-integer offsets around ``centre``: flat ``level`` and ``flux_in`` at the offsets listed."""
    off = np.arange(-half, half) + 0.5
    wave = centre + off
    flux = np.full(len(wave), level)
    for o in depth_pixels:
        flux[np.argmin(abs(off - o))] = flux_in
    return wave, flux, np.ones(len(wave)), np.ones(len(wave), bool)


def peaks_at(*lams):
    return [{"lambda": float(x)} for x in lams]


CIV, CIII, MGII, LYA, HB, HA = 1549.5, 1908.7, 2799.1, 1215.7, 4862.7, 6564.6
PAIR_STATES_FOR_TEST = (PY, PN, PU)


def at(z, *rest):
    return [r * (1.0 + z) for r in rest]


# ------------------------------------------------------------------------------------------------------------------------------ pixels, S/N
def test_the_pixel_width_is_lambda_ln10_1e4():
    assert M.pixel_width(np.array([5000.0]))[0] == pytest.approx(5000.0 * math.log(10.0) * 1e-4, rel=1e-12)
    assert M.pixel_width(np.array([5000.0]))[0] == pytest.approx(1.1513, abs=1e-4)


def test_a_valid_pixel_has_positive_ivar_and_a_zero_and_mask_and_finite_numbers():
    flux = np.array([1.0, 1.0, 1.0, np.nan, 1.0, 1.0])
    ivar = np.array([1.0, 0.0, 1.0, 1.0, np.nan, -1.0])
    mask = np.array([0, 0, 4, 0, 0, 0])
    assert M.valid_pixels(flux, ivar, mask).tolist() == [True, False, False, False, False, False]
    assert M.valid_pixels(flux, np.ones(6), np.zeros(6, int), np.array([1.0, 1, 1, 1, np.nan, 1])).tolist() == [True, True, True, False, False, True]


def test_the_overall_sn_is_the_median_of_flux_times_root_ivar_between_3800_and_9200():
    wave = np.array([3000.0, 3900.0, 4000.0, 5000.0, 9300.0, 9100.0])
    flux = np.array([1000.0, 2.0, 4.0, 6.0, 1000.0, 20.0])  # the two outside the range must not count
    ivar = np.array([1.0, 1.0, 1.0, 4.0, 1.0, 0.25])        # f*sqrt(ivar): ., 2, 4, 12, ., 10
    ok = np.ones(6, bool)
    assert M.overall_sn(wave, flux, ivar, ok) == pytest.approx(7.0)  # median of 2, 4, 10, 12
    ok[3] = False
    assert M.overall_sn(wave, flux, ivar, ok) == pytest.approx(4.0)  # median of 2, 4, 10
    assert math.isnan(M.overall_sn(wave, flux, ivar, np.zeros(6, bool)))


# ------------------------------------------------------------------------------------------------------------------------------ absorption: widths and errors
def test_the_equivalent_width_follows_the_formula_with_hand_counted_pixels():
    wave, flux, ivar, ok = flat_line(3934.8, depth_pixels=(-1.5, -0.5, 0.5, 1.5))  # Ca K, 4 pixels at half the continuum
    r = M.measure_absorption(wave, flux, ivar, ok, "CaK", 3934.8)
    win = (wave >= 3934.8 - 15) & (wave <= 3934.8 + 15)
    dl = wave[win] * LN10E4
    assert r["status"] == "measured" and r["continuum"] == 100.0 and r["bands_used"] == ["blue"]
    assert r["W"] == pytest.approx(0.5 * float(dl[flux[win] == 50.0].sum()), rel=1e-12) and int((flux[win] == 50.0).sum()) == 4  # (1 - 50/100) x the widths of the 4 deep pixels
    assert r["n_window"] == 30 and r["n_window_valid"] == 30 and r["n_continuum"] == 30


def test_the_error_of_W_has_the_continuum_term_and_is_the_formula_of_section_4_written_out_pixel_by_pixel():
    wave, flux, ivar, ok = flat_line(4862.7)
    ivar = np.full(len(wave), 4.0)  # sigma of a pixel = 0.5
    r = M.measure_absorption(wave, flux, ivar, ok, "Hbeta", 4862.7)  # both bands: 60 continuum pixels
    win = (wave >= 4862.7 - 15) & (wave <= 4862.7 + 15)
    var_noise = slope = 0.0
    for lam, f in zip(wave[win], flux[win]):
        dl = lam * math.log(10.0) * 1e-4
        var_noise += (dl / 100.0) ** 2 / 4.0
        slope += f * dl
    slope /= 100.0**2
    n_c = 60
    sigma_c = 1.2533 * math.sqrt(n_c / 4.0) / n_c
    assert r["n_continuum"] == n_c and r["sigma_continuum"] == pytest.approx(sigma_c, rel=1e-12)
    assert r["sigma_W_noise_only"] == pytest.approx(math.sqrt(var_noise), rel=1e-12)
    assert r["sigma_W"] == pytest.approx(math.sqrt(var_noise + slope**2 * sigma_c**2), rel=1e-12)
    assert r["sigma_W"] > 1.3 * r["sigma_W_noise_only"]  # 1.34 for two bands of 30 A (lock document)


@pytest.mark.parametrize("name,centre,factor", [("CaK", 3934.8, 1.60), ("Hbeta", 4862.7, 1.34)])
def test_the_error_with_the_continuum_term_is_the_real_scatter_of_W_and_the_one_without_is_too_small(name, centre, factor):
    """White noise, no line: the scatter of W must be sigma_W (the 4th edition's reason); the old noise-only error is too small by 1.60 (one 30 A band) / 1.34 (two bands)."""
    rng = np.random.default_rng(11)
    ws, sig, sig0 = [], [], []
    for _ in range(3000):
        wave, flux, ivar, ok = flat_line(centre)
        flux = flux + rng.normal(0.0, 1.0, len(flux))
        r = M.measure_absorption(wave, flux, ivar, ok, name, centre)
        ws.append(r["W"])
        sig.append(r["sigma_W"])
        sig0.append(r["sigma_W_noise_only"])
    scatter = float(np.std(ws))
    assert scatter == pytest.approx(float(np.mean(sig)), rel=0.07)
    assert scatter / float(np.mean(sig0)) == pytest.approx(factor, rel=0.07)


def test_three_sigma_is_the_edge_from_both_sides_and_the_sign_must_be_absorption():
    wave, flux, ivar, ok = flat_line(4862.7, depth_pixels=(-1.5, -0.5, 0.5, 1.5))
    snr1 = M.measure_absorption(wave, flux, ivar, ok, "Hbeta", 4862.7)["W_over_sigma"]  # snr scales with sqrt(ivar): the continuum term scales the same way
    up = M.measure_absorption(wave, flux, ivar * (3.01 / snr1) ** 2, ok, "Hbeta", 4862.7)
    down = M.measure_absorption(wave, flux, ivar * (2.99 / snr1) ** 2, ok, "Hbeta", 4862.7)
    assert up["W_over_sigma"] == pytest.approx(3.01) and up["detected"] is True
    assert down["W_over_sigma"] == pytest.approx(2.99) and down["detected"] is False
    wave, flux, ivar, ok = flat_line(4862.7, depth_pixels=(-1.5, -0.5, 0.5, 1.5), flux_in=300.0)  # EMISSION of the same size: W < 0
    em = M.measure_absorption(wave, flux, ivar, ok, "Hbeta", 4862.7)
    assert em["W"] < 0 and abs(em["W_over_sigma"]) > 10 and em["detected"] is False


def test_a_line_uses_both_side_bands_but_Ca_K_only_the_blue_and_Ca_H_only_the_red_one():
    wave, flux, ivar, ok = flat_line(4862.7)
    assert M.measure_absorption(wave, flux, ivar, ok, "Hbeta", 4862.7)["bands_used"] == ["blue", "red"]
    # Ca K and Ca H lie 34.8 A apart: the deep Ca H line sits in K's red band and K's line in H's blue band; neither must move the other's continuum
    off = np.arange(-60, 60) + 0.5
    wave = 3934.8 + off
    flux = np.full(len(wave), 100.0)
    for c in (3934.8, 3969.6):
        flux -= gauss(wave, c, 80.0, 2.0)
    ivar, ok = np.ones(len(wave)), np.ones(len(wave), bool)
    k = M.measure_absorption(wave, flux, ivar, ok, "CaK", 3934.8)
    h = M.measure_absorption(wave, flux, ivar, ok, "CaH", 3969.6)
    assert k["bands_used"] == ["blue"] and h["bands_used"] == ["red"]
    assert k["continuum"] == pytest.approx(100.0, abs=1e-6) and h["continuum"] == pytest.approx(100.0, abs=1e-6)
    assert k["detected"] and h["detected"]


def test_a_band_with_less_than_half_valid_pixels_is_left_out_and_without_any_band_the_line_cannot_be_measured():
    wave, flux, ivar, ok = flat_line(4862.7)
    blue = (wave >= 4862.7 - 45) & (wave < 4862.7 - 15)
    bad = ok.copy()
    bad[np.flatnonzero(blue)[:16]] = False  # 16 of 30 invalid: 14/30 < half
    r = M.measure_absorption(wave, flux, ivar, bad, "Hbeta", 4862.7)
    assert r["status"] == "measured" and r["bands_used"] == ["red"] and r["bands_dropped"] == ["blue"]
    bad2 = ok.copy()
    bad2[np.flatnonzero(blue)[:15]] = False  # exactly half valid: kept
    assert M.measure_absorption(wave, flux, ivar, bad2, "Hbeta", 4862.7)["bands_used"] == ["blue", "red"]
    red = (wave > 4862.7 + 15) & (wave <= 4862.7 + 45)
    bad[np.flatnonzero(red)[:16]] = False
    r = M.measure_absorption(wave, flux, ivar, bad, "Hbeta", 4862.7)
    assert r["status"] == "unmeasurable" and "side band" in r["why"]
    wave, flux, ivar, ok = flat_line(3934.8)  # Ca K has one band only: half of it invalid = not measurable
    kb = (wave >= 3934.8 - 45) & (wave < 3934.8 - 15)
    ok[np.flatnonzero(kb)[:16]] = False
    assert M.measure_absorption(wave, flux, ivar, ok, "CaK", 3934.8)["status"] == "unmeasurable"


def test_a_window_with_less_than_half_valid_pixels_and_a_continuum_not_above_zero_cannot_be_measured():
    wave, flux, ivar, ok = flat_line(4862.7, depth_pixels=(-0.5, 0.5))
    win = np.flatnonzero((wave >= 4862.7 - 15) & (wave <= 4862.7 + 15))
    bad = ok.copy()
    bad[win[:16]] = False  # 14 of 30
    assert M.measure_absorption(wave, flux, ivar, bad, "Hbeta", 4862.7)["status"] == "unmeasurable"
    bad2 = ok.copy()
    bad2[win[:15]] = False  # 15 of 30: half is enough
    assert M.measure_absorption(wave, flux, ivar, bad2, "Hbeta", 4862.7)["status"] == "measured"
    neg = M.measure_absorption(wave, flux - 150.0, ivar, ok, "Hbeta", 4862.7)  # continuum -50
    assert neg["status"] == "unmeasurable" and "not positive" in neg["why"]
    assert neg.get("detected") is None  # an unmeasurable line is never "detected"


# ------------------------------------------------------------------------------------------------------------------------------ absorption: the three states of a group
def line(state):
    return {"detected": True, "status": "measured"} if state == "D" else {"detected": False, "status": "measured"} if state == "N" else {"status": "unmeasurable"}


@pytest.mark.parametrize("k,h,expected", [  # the nine combinations of Ca K and Ca H (SKY000187), written out from section 4
    ("D", "D", D), ("D", "N", N), ("D", "U", U),
    ("N", "D", N), ("N", "N", N), ("N", "U", N),
    ("U", "D", U), ("U", "N", N), ("U", "U", U),
])
def test_the_calcium_group_has_three_states_over_the_nine_combinations_of_K_and_H(k, h, expected):
    assert M.group_result({"CaK": line(k), "CaH": line(h)}, *M.GROUPS["CalciumWD"])["state"] == expected


@pytest.mark.parametrize("det,unm,expected", [  # SKY002168: 2 of the 4 Balmer lines; detected + not measurable >= 2 and detected < 2 = 측정 불가
    (4, 0, D), (3, 1, D), (2, 2, D), (2, 0, D),
    (1, 0, N), (1, 1, U), (1, 2, U), (1, 3, U),
    (0, 0, N), (0, 1, N), (0, 2, U), (0, 3, U), (0, 4, U),
])
def test_the_balmer_group_is_detected_at_two_lines_and_cannot_be_measured_when_detected_plus_unmeasurable_reach_two(det, unm, expected):
    names = ("Hdelta", "Hgamma", "Hbeta", "Halpha")
    states = ["D"] * det + ["U"] * unm + ["N"] * (4 - det - unm)
    lines = {n: line(s) for n, s in zip(names, states)}
    assert M.group_result(lines, *M.GROUPS["A4V"])["state"] == expected


def test_lines_outside_the_group_and_a_line_without_a_measurement_count_for_nothing_or_as_unmeasurable():
    other = {n: line("D") for n in ("Mgb", "CaK", "CaH")}
    balmer = {"Hdelta": line("D"), "Hgamma": line("N"), "Hbeta": line("N"), "Halpha": line("N")}
    assert M.group_result({**other, **balmer}, *M.GROUPS["A4V"])["state"] == N  # other lines do not count towards the Balmer pair
    assert M.group_result({"Hdelta": line("D")}, *M.GROUPS["A4V"])["state"] == U  # the three Balmer lines without a measurement are "not measurable": 1 + 3 >= 2
    assert M.group_result({"CaK": line("D")}, *M.GROUPS["CalciumWD"])["state"] == U  # CaH missing: cannot be measured, not "not detected"
    assert M.group_result({"CaK": line("D"), "CaH": line("D")}, *M.GROUPS["CalciumWD"])["detected"] == ["CaK", "CaH"]
    assert set(M.GROUPS) == {"CalciumWD", "A4V"} and {n for n, _ in M.ABSORPTION_LINES} >= {"CaK", "CaH", "Hdelta", "Hgamma", "Hbeta", "Halpha"}
    assert "NaD" not in {n for n, _ in M.ABSORPTION_LINES} and len(M.ABSORPTION_LINES) == 7
    assert M.GROUPS["CalciumWD"] == (("CaK", "CaH"), 2) and M.GROUPS["A4V"] == (("Hdelta", "Hgamma", "Hbeta", "Halpha"), 2)


def balmer_spectrum(*absorbed, masked=()):
    s = make(seed=21)
    for c in absorbed:
        s["flux"] = s["flux"] - gauss(s["wave"], c, 6.0, 4.0)
    s["and_mask"] = s["and_mask"].copy()
    for c in masked:
        s["and_mask"][(s["wave"] > c - 20) & (s["wave"] < c + 20)] = 1
    return s


@pytest.mark.parametrize("absorbed,masked,det,unm,state", [  # H delta 4102.9, H gamma 4341.7; H beta and H alpha are flat in every case
    ((4102.9, 4341.7), (), 2, 0, D),
    ((4102.9,), (), 1, 0, N),
    ((4102.9,), (4341.7,), 1, 1, U),          # one detected + one not measurable reach two
    ((), (4102.9,), 0, 1, N),                 # one not measurable alone cannot reach two
    ((), (4102.9, 4341.7), 0, 2, U),          # two not measurable can
    ((4102.9, 4341.7), (4341.7,), 1, 1, U),   # a line lost to the mask is not detected, only not measurable
])
def test_the_balmer_group_on_a_made_up_spectrum_at_the_detect_and_unmeasurable_boundaries(absorbed, masked, det, unm, state):
    rec = M.measure(balmer_spectrum(*absorbed, masked=masked), group=M.GROUPS["A4V"])
    assert (len(rec["group"]["detected"]), len(rec["group"]["unmeasurable"])) == (det, unm) and rec["group"]["state"] == state


# ------------------------------------------------------------------------------------------------------------------------------ broad emission: windows and peaks
def test_the_windows_run_from_3875_to_9125_in_steps_of_10_and_a_sky_line_is_not_looked_at():
    s = make(seed=1)
    resid = s["flux"] - s["model"]
    v = M.window_values(s["wave"], resid, s["ivar"], valid(s))
    assert len(v) == 526 and v[0]["centre"] == 3875.0 and v[-1]["centre"] == 9125.0 and {b["centre"] - a["centre"] for a, b in zip(v, v[1:])} == {10.0}
    spike = resid.copy()
    for lo, hi in M.EXCLUDED:
        spike[(s["wave"] >= lo) & (s["wave"] <= hi)] += 500.0  # only inside the excluded bands
    same = M.window_values(s["wave"], spike, s["ivar"], valid(s))
    assert [x["value"] for x in same] == [x["value"] for x in v]
    out = resid.copy()
    out[(s["wave"] >= 5600.0) & (s["wave"] <= 5602.0)] += 500.0  # just outside the 5570-5590 band
    moved = M.window_values(s["wave"], out, s["ivar"], valid(s))
    assert max(x["value"] for x in moved) > 20


def test_the_value_of_a_window_is_the_summed_residual_over_the_root_of_the_summed_variance_and_half_the_pixels_must_be_valid():
    s = make(seed=2, sigma=2.0)
    resid = np.zeros(len(s["wave"]))
    sel = (s["wave"] >= 6005 - 75) & (s["wave"] <= 6005 + 75)
    resid[sel] = 3.0
    v = {x["centre"]: x["value"] for x in M.window_values(s["wave"], resid, s["ivar"], valid(s))}
    n = int(sel.sum())
    assert v[6005.0] == pytest.approx(3.0 * n / math.sqrt(n * 4.0))  # ivar = 1/4
    ok = valid(s)
    win = np.flatnonzero(sel)
    ok2 = ok.copy()
    ok2[win[: n // 2 + 1]] = False  # fewer than half valid
    assert 6005.0 not in {x["centre"] for x in M.window_values(s["wave"], resid, s["ivar"], ok2)}


def test_a_peak_is_a_run_of_windows_at_plus_5_or_more_placed_at_the_highest_one():
    mk = lambda pairs: [{"k": k, "centre": 3875.0 + 10.0 * k, "value": v} for k, v in pairs]  # noqa: E731
    p = M.find_peaks(mk([(0, 1.0), (1, 5.0), (2, 7.5), (3, 6.0), (4, 4.99), (5, 5.0), (6, -9.0)]))
    assert [(x["lambda"], x["value"], x["n_windows"]) for x in p] == [(3895.0, 7.5, 3), (3925.0, 5.0, 1)]  # 4.99 breaks the run; +5.0 counts; the position is the maximum
    p = M.find_peaks(mk([(0, 6.0), (1, 6.0), (3, 9.0), (4, 9.0)]))  # a dropped window (k jumps) ends a run although both neighbours are high
    assert [x["n_windows"] for x in p] == [2, 2]
    assert M.find_peaks(mk([(0, 8.0), (1, 8.0), (2, 8.0)]))[0]["lambda"] == 3875.0  # a tie is placed at the first (lowest-lambda) window
    assert M.find_peaks(mk([(0, 6.0), (1, 9.0), (2, 8.0), (3, 9.0), (4, 6.0)]))[0]["lambda"] == 3885.0  # the maximum is not the middle or the last of the run
    assert M.find_peaks(mk([(0, -50.0), (1, 4.0)])) == [] and M.find_peaks([]) == []  # negative values are no positive peak


def test_a_negative_peak_is_a_run_at_minus_5_or_less_and_it_is_only_counted():
    mk = lambda pairs: [{"k": k, "centre": 3875.0 + 10.0 * k, "value": v} for k, v in pairs]  # noqa: E731
    vals = mk([(0, -5.0), (1, -9.0), (2, -4.99), (3, -5.01), (4, 7.0), (5, -6.0)])
    neg = M.find_peaks(vals, sign=-1)
    assert [(x["lambda"], x["value"]) for x in neg] == [(3885.0, -9.0), (3905.0, -5.01), (3925.0, -6.0)]  # -5.0 counts, -4.99 breaks the run; the place is the deepest window
    assert len(neg) == 3 and [x["lambda"] for x in M.find_peaks(vals)] == [3915.0]  # the single positive run (k = 4) is not a negative peak


# ------------------------------------------------------------------------------------------------------------------------------ broad emission: "explained by one z" and the pair
def test_three_lines_of_one_quasar_are_explained_by_their_z_and_the_match_is_recorded():
    z = 2.0  # in range 3875-9125: C IV 4648.5, C III] 5726.1, Mg II 8397.3 (Lya 3647 is below the range)
    got = M.explaining_redshifts(at(z, CIV, CIII, MGII))
    assert got and all(g["z"] == pytest.approx(2.0, abs=1e-9) for g in got)
    assert got[0]["n_lines_in_range"] == 3 and [m["line"] for m in got[0]["matched"]] == ["CIV", "CIII]", "MgII"]
    assert M.pair_state(3, got) == (PY, "k = 3, explained by one z")


def test_a_line_that_falls_in_the_range_but_has_no_peak_makes_the_z_unexplained_condition_i():
    z = 2.0
    assert M.explaining_redshifts(at(z, CIV, CIII)) == []  # Mg II should be at 8397: no peak there
    z = 0.2  # only H beta 5835 and H alpha 7877 are in the range
    two = M.explaining_redshifts(at(z, HB, HA))
    assert two and two[0]["n_lines_in_range"] == 2 and two[0]["z"] == pytest.approx(0.2)


def test_one_extra_peak_that_no_line_explains_removes_the_pair_condition_ii():
    z = 2.0
    clean = at(z, CIV, CIII, MGII)
    assert M.explaining_redshifts(clean)
    assert M.explaining_redshifts(clean + [6000.0]) == []  # a spurious fourth peak
    assert M.explaining_redshifts(clean + [at(z, CIV)[0] * 1.005]) != []  # a fourth peak within 1 % of C IV is explained by C IV


def test_condition_ii_uses_any_line_of_the_list_also_one_whose_place_is_outside_the_range():
    lines = (("a", 2000.0), ("b", 2500.0), ("c", 1920.0))  # at z = 1: 4000, 5000, c at 3840 (below 3875: not part of condition i)
    assert M.explaining_redshifts([4000.0, 5000.0, 3875.0], lines)  # 3875 / 3840 = 1.0091: explained by c although c is outside the range
    assert M.explaining_redshifts([4000.0, 5000.0, 3880.0], lines) == []  # 3880 / 3840 = 1.0104: not explained


def test_a_single_line_in_the_range_can_never_be_explained_whatever_the_peak():
    assert M.explaining_redshifts([4000.0], (("a", 2000.0), ("b", 1000.0))) == []  # z = 1: only a is in the range
    assert M.explaining_redshifts(at(0.95, MGII)) == []  # z 0.877-1.030: Mg II is the only list line in the range (limit 3 / 10 of the lock document)
    assert M.explaining_redshifts(at(5.0, LYA)) == []    # z > 4.889: Lya only


@pytest.mark.parametrize("z,n_in_range", [(0.2, 2), (0.95, 1), (1.45, 2), (1.55, 3), (2.0, 3), (3.75, 3), (3.8, 2), (5.0, 1)])
def test_the_number_of_list_lines_in_the_range_matches_the_z_intervals_of_limit_8(z, n_in_range):
    """Three or more lines only at z 1.501-3.781 (limit 8): the peaks of every line in the range are given, the record says how many lines the match had."""
    expected = [r * (1.0 + z) for _, r in M.EMISSION_LINES if M.EM_FIRST <= r * (1.0 + z) <= M.EM_LAST]
    assert len(expected) == n_in_range
    got = M.explaining_redshifts(expected)
    if n_in_range >= 2:
        assert got and all(g["n_lines_in_range"] == n_in_range for g in got) and got[0]["z"] == pytest.approx(z, abs=1e-9)
    else:
        assert got == []


def test_the_range_of_condition_i_includes_3875_and_9125_and_excludes_what_is_outside():
    lines = (("a", 2000.0), ("b", 2500.0), ("c", 1937.5))  # z = 1: a 4000, b 5000, c 3875.0
    assert M.explaining_redshifts([4000.0, 5000.0], lines) == []  # c sits exactly on the edge: in the range, no peak at it
    lines = (("a", 2000.0), ("b", 2500.0), ("c", 1937.0))  # c 3874.0: outside the range, not needed
    assert M.explaining_redshifts([4000.0, 5000.0], lines)
    lines = (("a", 2000.0), ("b", 2500.0), ("c", 4562.5))  # c 9125.0 / 2 -> z = 1 gives 9125.0: in the range
    assert M.explaining_redshifts([4000.0, 5000.0], lines) == []
    lines = (("a", 2000.0), ("b", 2500.0), ("c", 4563.0))  # 9126.0: outside
    assert M.explaining_redshifts([4000.0, 5000.0], lines)


def test_the_one_percent_edge_of_both_conditions_from_both_sides():
    z = 2.0
    base = at(z, CIV, CIII, MGII)
    for scale, found in ((1.0095, True), (1.0105, False), (0.9905, True), (0.9895, False)):  # the third peak moves, all candidate z are tried
        peaks = [base[0], base[1], base[2] * scale]
        assert bool(M.explaining_redshifts(peaks)) is found, scale


def test_the_redshift_must_exceed_0_1():
    # (z = 0.1 itself cannot be tested: 1.1 is not a float, so the computed z lands on either side of 0.1 by rounding; `>` against `>=` is an equivalent change)
    assert M.explaining_redshifts(at(0.09, HB, HA)) == []
    assert M.explaining_redshifts(at(0.11, HB, HA))
    assert M.explaining_redshifts([5000.0]) == []  # one peak alone: at most one line in the range


@pytest.mark.parametrize("k,explained,expected", [
    (0, [], PN), (0, [1], PN),
    (1, [], PU), (1, [1], PU),
    (2, [], PU), (2, [1], PU),
    (3, [], PU), (3, [1], PY), (4, [], PU), (4, [1], PY), (9, [1], PY),
])
def test_the_pair_has_three_states_none_only_at_k_0_and_yes_only_at_k_3_or_more_explained(k, explained, expected):
    assert M.pair_state(k, explained, [{"lambda": 6000.0, "value": 7.0}])[0] == expected


def test_k_1_records_the_place_and_value_of_the_peak_and_k_2_says_what_it_was():
    word, why = M.pair_state(1, [], [{"lambda": 6003.0, "value": 12.5}])
    assert word == PU and "6003.0" in why and "12.5" in why
    assert M.pair_state(2, [{"z": 0.2}], [])[1].startswith("k = 2, explained") and M.pair_state(2, [], [])[1] == "k = 2, not explained by one z"
    assert M.pair_state(5, [], [])[1] == "k = 5, not explained by one z"


# ------------------------------------------------------------------------------------------------------------------------------ broad emission on made-up spectra
def quasar(seed, z, *lines, amps=(12.0, 10.0, 9.0), width=25.0):
    s = make(seed=seed)
    for ln, a in zip(lines, amps):
        s["flux"] = s["flux"] + gauss(s["wave"], ln * (1 + z), a, width)
    return s


def test_a_quasar_with_three_lines_in_the_range_gives_yes_and_the_record_has_z_lines_k_and_negative_peaks():
    rec = M.measure(quasar(3, 2.0, CIV, CIII, MGII), group=None)
    em = rec["emission"]
    assert em["status"] == "applied" and em["k"] == 3 and em["pair"] == PY and rec["terms"]["broad_line_pair"] == PY
    assert em["explained_by_one_z"] and abs(em["explained_by_one_z"][0]["z"] - 2.0) < 0.01
    assert [m["line"] for m in em["explained_by_one_z"][0]["matched"]] == ["CIV", "CIII]", "MgII"] and em["n_negative_peaks"] == 0


def test_two_peaks_one_peak_a_spurious_extra_peak_and_noise_alone_give_cannot_tell_cannot_tell_cannot_tell_and_none():
    two = M.measure(quasar(3, 0.2, HB, HA), group=None)["emission"]  # z = 0.2: exactly two lines in the range, both seen: k = 2 explained
    assert two["k"] == 2 and two["explained_by_one_z"] and two["pair"] == PU
    one = M.measure(quasar(3, 2.0, CIV), group=None)["emission"]
    assert one["k"] == 1 and one["pair"] == PU and "k = 1" in one["pair_why"]
    s = quasar(3, 2.0, CIV, CIII, MGII)
    s["flux"] = s["flux"] + gauss(s["wave"], 6900.0, 9.0, 25.0)  # a fourth peak no line of this z explains
    extra = M.measure(s, group=None)["emission"]
    assert extra["k"] == 4 and extra["explained_by_one_z"] == [] and extra["pair"] == PU
    quiet = M.measure(make(seed=4), group=None)["emission"]
    assert quiet["k"] == 0 and quiet["pair"] == PN and quiet["peaks"] == []


def test_a_sky_line_spike_is_no_peak_and_a_single_outside_peak_is_a_peak_but_no_pair():
    s2 = make(seed=4)
    s2["flux"] = s2["flux"] + gauss(s2["wave"], 5580.0, 400.0, 3.0)  # a big spike, but inside the sky-line band
    assert M.measure(s2, group=None)["emission"]["k"] == 0
    s3 = make(seed=4)
    s3["flux"][(s3["wave"] > 6000) & (s3["wave"] < 6003)] += 300.0
    r3 = M.measure(s3, group=None)["emission"]
    assert r3["k"] == 1 and r3["pair"] == PU


def test_negative_peaks_are_counted_and_do_not_count_towards_k():
    s = make(seed=5)
    s["flux"] = s["flux"] - gauss(s["wave"], 6200.0, 12.0, 25.0)  # a deep trough in the residual (the model is off)
    em = M.measure(s, group=None)["emission"]
    assert em["k"] == 0 and em["n_negative_peaks"] == 1 and em["pair"] == PN and em["negative_peaks"][0]["value"] <= -5.0


def test_without_a_model_column_the_main_method_does_not_apply_and_the_pair_cannot_be_told():
    s = make(seed=5)
    s["model"] = None
    rec = M.measure(s, group=None)
    assert rec["emission"] == {"status": "not applicable", "why": "no model column in the file", "pair": PU}
    assert rec["terms"]["broad_line_pair"] == PU and rec["model_column"] is False
    assert "side_emission_running_median" in rec  # the side record does not need the model
    s["flux"] = s["flux"] + gauss(s["wave"], 1549.5 * 3, 12.0, 25.0) + gauss(s["wave"], 1908.7 * 3, 12.0, 25.0) + gauss(s["wave"], 2799.1 * 3, 12.0, 25.0)
    assert M.measure(s, group=None)["terms"]["broad_line_pair"] == PU  # lines in the data do not matter without the model


def test_the_running_median_is_the_median_of_the_valid_flux_within_500_A():
    wave = np.linspace(4000.0, 6000.0, 401)
    flux = np.sin(wave / 100.0) + 0.001 * wave
    ok = np.ones(len(wave), bool)
    ok[50:60] = False
    got = M.running_median_continuum(wave, flux, ok)
    for i in (0, 55, 200, 400):
        sel = ok & (wave >= wave[i] - 500) & (wave <= wave[i] + 500)
        assert got[i] == pytest.approx(np.median(flux[sel]))


def test_the_running_median_side_record_is_written_and_never_changes_the_verdict():
    s = make(seed=6)
    for c in (3934.8, 3969.6):
        s["flux"] = s["flux"] - gauss(s["wave"], c, 6.0, 4.0)  # Ca K and H detected
    # a broad hump (about 350 A wide) in flux AND model: the model residual sees nothing, the 1000 A running median follows it only in part and sees peaks
    hump = gauss(s["wave"], 7000.0, 8.0, 150.0)
    s["flux"], s["model"] = s["flux"] + hump, s["model"] + hump
    rec = M.measure(s, group=M.GROUPS["CalciumWD"], qso={"status": QN})
    assert rec["emission"]["k"] == 0 and rec["terms"] == {"line_group": D, "broad_line_pair": PN, "qso_spectrum": QN}
    side = rec["side_emission_running_median"]
    assert side["used_for_verdict"] is False and side["k"] >= 1 and side["pair"] in PAIR_STATES_FOR_TEST
    assert rec["verdict"] == S1  # had the side record leaked into the pair term (cannot tell) the sentence would be the fifth
    assert M.measure(s, group=M.GROUPS["CalciumWD"], qso={"status": QN})["side_emission_running_median"]["k"] == side["k"]


# ------------------------------------------------------------------------------------------------------------------------------ the S/N gate
def test_the_sn_edge_is_2_from_both_sides():
    low, ok = M.measure(make(seed=6, level=1.9), group=M.GROUPS["CalciumWD"]), M.measure(make(seed=6, level=2.1), group=M.GROUPS["CalciumWD"])
    assert 1.8 < low["overall_sn"] < 2.0 and low["sn_ok"] is False
    assert 2.0 < ok["overall_sn"] < 2.2 and ok["sn_ok"] is True and ok["lines"]["CaK"]["status"] == "measured" and set(ok["lines"]) == {n for n, _ in M.ABSORPTION_LINES}


def test_below_a_median_sn_of_2_every_line_is_unmeasurable_and_the_pair_cannot_be_told_even_with_lines_in_the_data():
    s = make(seed=6, level=1.6)  # median flux*sqrt(ivar) is about 1.6 (the lines added below raise it by about 0.2)
    s["flux"] = s["flux"] - gauss(s["wave"], 3934.8, 1.5, 3.0) - gauss(s["wave"], 3969.6, 1.5, 3.0)
    s["flux"] = s["flux"] + gauss(s["wave"], 1549.5 * 3, 12.0, 25.0) + gauss(s["wave"], 1908.7 * 3, 12.0, 25.0) + gauss(s["wave"], 2799.1 * 3, 12.0, 25.0)
    rec = M.measure(s, group=M.GROUPS["CalciumWD"], qso={"status": QN})
    assert rec["sn_ok"] is False and rec["group"]["state"] == U and all(v["status"] == "unmeasurable" and "S/N" in v["why"] for v in rec["lines"].values())
    assert len(rec["lines"]) == 7 and rec["emission"]["status"] == "skipped" and rec["terms"] == {"line_group": U, "broad_line_pair": PU, "qso_spectrum": QN}
    assert rec["verdict"] == M.VERDICTS[4] and "side_emission_running_median" not in rec
    yes = M.measure(s, group=M.GROUPS["CalciumWD"], qso={"status": QY})  # a QSO spectrum is evidence all the same: the third sentence, not "cannot tell"
    assert yes["verdict"] == M.VERDICTS[2]
    assert M.measure(s, group=M.GROUPS["A4V"], qso={"status": QU})["group"]["state"] == U  # the four Balmer lines: all unmeasurable, 0 + 4 >= 2


# ------------------------------------------------------------------------------------------------------------------------------ the five sentences
TABLE = [  # (absorption, pair, QSO spectrum) -> sentence, written out by hand from section 5; "QSO evidence" = pair 있음 or QSO spectrum 있음
    (D, PY, QY, S4), (D, PY, QN, S4), (D, PY, QU, S4),
    (D, PN, QY, S4), (D, PN, QN, S1), (D, PN, QU, S5),
    (D, PU, QY, S4), (D, PU, QN, S5), (D, PU, QU, S5),
    (N, PY, QY, S2), (N, PY, QN, S2), (N, PY, QU, S2),
    (N, PN, QY, S2), (N, PN, QN, S5), (N, PN, QU, S5),
    (N, PU, QY, S2), (N, PU, QN, S5), (N, PU, QU, S5),
    (U, PY, QY, S3), (U, PY, QN, S3), (U, PY, QU, S3),
    (U, PN, QY, S3), (U, PN, QN, S5), (U, PN, QU, S5),
    (U, PU, QY, S3), (U, PU, QN, S5), (U, PU, QU, S5),
]


def test_the_table_covers_all_27_combinations_once():
    assert len({(a, p, q) for a, p, q, _ in TABLE}) == 27 == len(TABLE)


@pytest.mark.parametrize("absorption,pair,qso,expected", TABLE)
def test_the_sentence_for_every_combination_of_the_three_terms(absorption, pair, qso, expected):
    assert M.verdict(absorption=absorption, pair=pair, qso=qso)[0] == expected


def test_the_five_sentences_are_the_words_of_the_lock_document():
    assert M.VERDICTS == ("별 분류가 분광으로 뒷받침됨", "QSO 쪽 분광 증거 있음", "QSO 쪽 분광 증거 있음(별 선 측정 불가: 겹침을 가리지 못함)", "둘 다 보임(겹침 가능)", "분광으로 가릴 수 없음")
    assert (D, N, U, PY, PN, PU, QY, QN, QU) == ("검출", "검출 아님", "측정 불가", "있음", "없음", "판단 불가", "있음", "없음", "확인 못함")


def test_the_fifth_sentence_gives_the_reason_and_the_others_give_none():
    word, why = M.verdict(absorption=D, pair=PN, qso=QU)
    assert word == S5 and why == ["line group: 검출", "broad-line pair: 없음", "QSO spectrum: 확인 못함"]
    assert M.verdict(absorption=U, pair=PU, qso=QN)[1] == ["line group: 측정 불가", "broad-line pair: 판단 불가", "QSO spectrum: 없음"]
    assert all(M.verdict(absorption=a, pair=p, qso=q)[1] == [] for a, p, q, w in TABLE if w != S5)


def test_a_term_that_could_not_be_confirmed_is_never_read_as_none_and_a_wrong_word_is_refused():
    assert M.verdict(absorption=D, pair=PN, qso=QU)[0] != S1 and M.verdict(absorption=D, pair=PU, qso=QN)[0] != S1
    for bad in ({"absorption": "yes", "pair": PN, "qso": QN}, {"absorption": D, "pair": "no", "qso": QN}, {"absorption": D, "pair": PN, "qso": "unknown"}):
        with pytest.raises(ValueError):
            M.verdict(**bad)


# ------------------------------------------------------------------------------------------------------------------------------ the query result
RA, DEC = 317.87106, -1.6270134
OWN = 10289703287340161024  # larger than 2**63: must not pass through int64 or float


def rows(extra=()):
    base = [{"specObjID": str(OWN), "ra": RA, "dec": DEC, "class": "STAR", "zWarning": 0, "survey": "eboss"}]
    return pd.DataFrame(base + list(extra))


def other(dra_arcsec, sid, cls="QSO", zw=0):
    return {"specObjID": str(sid), "ra": RA + dra_arcsec / 3600.0 / math.cos(math.radians(DEC)), "dec": DEC, "class": cls, "zWarning": zw, "survey": "boss"}


def test_a_second_QSO_spectrum_within_2_arcsec_with_zwarning_0_is_a_QSO_spectrum():
    r = M.qso_spectrum_status(rows([other(1.5, OWN + 1)]), RA, DEC, OWN)
    assert r["status"] == QY and r["qso_specobjid"] == [OWN + 1] and r["n_within"] == 2 and r["n_other"] == 1  # the two ids differ by 1: a float would merge them
    assert M.qso_spectrum_status(rows([other(1.99, 5)]), RA, DEC, OWN)["status"] == QY
    assert M.qso_spectrum_status(rows([other(2.05, 5)]), RA, DEC, OWN)["status"] == QN          # outside 2 arcsec
    assert M.qso_spectrum_status(rows([other(1.0, 5, zw=4)]), RA, DEC, OWN)["status"] == QN      # ZWARNING != 0
    assert M.qso_spectrum_status(rows([other(1.0, 5, cls="STAR")]), RA, DEC, OWN)["status"] == QN
    assert M.qso_spectrum_status(rows([other(1.0, 5, cls="GALAXY")]), RA, DEC, OWN)["status"] == QN
    own_qso = rows()
    own_qso.loc[0, "class"] = "QSO"
    assert M.qso_spectrum_status(own_qso, RA, DEC, OWN)["status"] == QN                           # the object's own spectrum is not "another" one


def test_a_missing_or_unusable_query_result_cannot_be_confirmed_and_is_not_none():
    assert M.qso_spectrum_status(None, RA, DEC, OWN)["status"] == QU
    assert M.qso_spectrum_status(rows().iloc[0:0], RA, DEC, OWN)["status"] == QU                 # not even the own spectrum came back
    no_own = pd.DataFrame([other(1.0, 7, cls="STAR")])
    assert M.qso_spectrum_status(no_own, RA, DEC, OWN)["status"] == QU
    assert M.qso_spectrum_status(rows().drop(columns="zWarning"), RA, DEC, OWN)["status"] == QU
    s = M.qso_spectrum_status(pd.DataFrame({k.lower(): v for k, v in rows([other(1.0, 8)]).items()}), RA, DEC, OWN)  # lower-case headers (as truth.csv has them)
    assert s["status"] == QY
    as_text = rows([other(1.0, OWN + 2)]).astype(str)  # a CSV read as text
    assert M.qso_spectrum_status(as_text, RA, DEC, OWN)["qso_specobjid"] == [OWN + 2]


# ------------------------------------------------------------------------------------------------------------------------------ files and the command line
def write_lite(path, s, plate=9139, mjd=58038, fiber=378, with_model=True, cls="STAR", sub="A4V", z=-0.00008):
    from astropy.io import fits

    cols = [fits.Column(name="flux", format="E", array=s["flux"]), fits.Column(name="loglam", format="E", array=np.log10(s["wave"])), fits.Column(name="ivar", format="E", array=s["ivar"]),
            fits.Column(name="and_mask", format="J", array=s["and_mask"])]
    if with_model:
        cols.append(fits.Column(name="model", format="E", array=s["model"]))
    coadd = fits.BinTableHDU.from_columns(cols, name="COADD")
    spall = fits.BinTableHDU.from_columns([fits.Column(name="PLATE", format="J", array=[plate]), fits.Column(name="MJD", format="J", array=[mjd]),
                                           fits.Column(name="FIBERID", format="J", array=[fiber]), fits.Column(name="RUN2D", format="12A", array=["v5_13_2"]),
                                           fits.Column(name="CLASS", format="6A", array=[cls]), fits.Column(name="SUBCLASS", format="21A", array=[sub]),
                                           fits.Column(name="Z", format="E", array=[z])], name="SPALL")
    prim = fits.PrimaryHDU()
    prim.header["PLATEID"], prim.header["MJD"], prim.header["FIBERID"] = plate, mjd, fiber
    fits.HDUList([prim, coadd, spall]).writeto(path, overwrite=True)


def test_a_lite_file_is_read_with_its_columns_and_header_facts_and_compared_with_the_truth_row(tmp_path):
    s = make(seed=7)
    p = tmp_path / "a.fits"
    write_lite(p, s)
    got = M.read_lite(p)
    assert np.allclose(got["wave"], s["wave"], rtol=1e-6) and np.allclose(got["flux"], s["flux"], atol=1e-4) and got["model"] is not None
    assert got["columns"] == ["and_mask", "flux", "ivar", "loglam", "model"]
    assert got["info"]["hdu2_plate"] == 9139 and got["info"]["hdu2_run2d"] == "v5_13_2" and got["info"]["hdu2_subclass"] == "A4V" and got["info"]["fiberid"] == 378
    truth = {"plate": 9139, "mjd": 58038, "fiberid": 378, "class": "STAR", "subclass": "A4V (97603)", "z": -0.000081}
    assert M.compare_header(got["info"], truth) == []
    bad = M.compare_header(got["info"], {**truth, "plate": 9140, "z": 0.5, "class": "QSO"})
    assert len(bad) == 3 and any(b.startswith("plate") for b in bad) and any(b.startswith("z") for b in bad) and any(b.startswith("class") for b in bad)
    write_lite(p, s, with_model=False)
    assert M.read_lite(p)["model"] is None and "model" not in M.read_lite(p)["columns"]


def test_the_command_line_writes_measurements_verdicts_and_run_info_and_uses_the_query_result(tmp_path):
    a, b = make(seed=8), make(seed=9)
    a["flux"] = a["flux"] - gauss(a["wave"], 3934.8, 6.0, 4.0) - gauss(a["wave"], 3969.6, 6.0, 4.0)  # Ca K and H: the CalciumWD group
    for c in (4102.9, 4341.7, 4862.7):                                                              # three Balmer lines: the A4V group
        b["flux"] = b["flux"] - gauss(b["wave"], c, 6.0, 4.0)
    write_lite(tmp_path / "a.fits", a, plate=7166, mjd=56602, fiber=109, sub="CalciumWD", z=0.00415)
    write_lite(tmp_path / "b.fits", b)
    truth = pd.DataFrame([{"benchmark_id": "SKY000187", "specobjid": "8068228804890613760", "ra": 358.91569, "dec": -10.531536, "class": "STAR", "subclass": "CalciumWD", "z": 0.004153, "plate": 7166,
                           "mjd": 56602, "fiberid": 109}, {"benchmark_id": "SKY002168", "specobjid": str(OWN), "ra": RA, "dec": DEC, "class": "STAR", "subclass": "A4V (97603)", "z": -0.000081,
                                                           "plate": 9139, "mjd": 58038, "fiberid": 378}])
    truth.to_csv(tmp_path / "truth.csv", index=False)
    sql = pd.DataFrame([{"specObjID": "8068228804890613760", "ra": 358.91569, "dec": -10.531536, "class": "STAR", "zWarning": 0},
                        {"specObjID": str(OWN), "ra": RA, "dec": DEC, "class": "STAR", "zWarning": 0}, other(1.0, OWN + 1)])
    sql.to_csv(tmp_path / "sql.csv", index=False)
    args = ["--truth", str(tmp_path / "truth.csv"), "--object", f"SKY000187={tmp_path / 'a.fits'}", "--object", f"SKY002168={tmp_path / 'b.fits'}", "--out"]
    assert M.main(args + [str(tmp_path / "o1"), "--sql-csv", str(tmp_path / "sql.csv")]) == 0
    m = json.loads((tmp_path / "o1" / "measurements.json").read_text())
    assert m["SKY000187"]["terms"] == {"line_group": D, "broad_line_pair": PN, "qso_spectrum": QN} and m["SKY000187"]["verdict"] == S1
    assert m["SKY002168"]["terms"] == {"line_group": D, "broad_line_pair": PN, "qso_spectrum": QY} and m["SKY002168"]["verdict"] == S4
    assert sorted(m["SKY002168"]["group"]["detected"]) == ["Hbeta", "Hdelta", "Hgamma"]
    assert m["SKY000187"]["header_vs_truth"] == [] and m["SKY000187"]["file_info"]["hdu2_run2d"] == "v5_13_2" and "side_lines_at_pipeline_z" in m["SKY000187"]
    v = pd.read_csv(tmp_path / "o1" / "verdicts.csv")
    assert v["verdict"].tolist() == [S1, S4] and (tmp_path / "o1" / "run_info.json").exists() and "model" not in v.columns
    assert v["line_group"].tolist() == [D, D] and v["k"].tolist() == [0, 0] and v["qso_spectrum"].tolist() == [QN, QY]
    assert M.main(args + [str(tmp_path / "o2")]) == 0  # no query result: the QSO term is "확인 못함", the sentence cannot be the supported one
    m2 = json.loads((tmp_path / "o2" / "measurements.json").read_text())
    assert m2["SKY000187"]["terms"]["qso_spectrum"] == QU and m2["SKY000187"]["verdict"] == S5
    assert m2["SKY000187"]["verdict_notes"] == ["line group: 검출", "broad-line pair: 없음", "QSO spectrum: 확인 못함"]


def test_a_subclass_without_a_line_group_is_refused_by_the_command_line(tmp_path):
    write_lite(tmp_path / "a.fits", make(seed=8))
    pd.DataFrame([{"benchmark_id": "SKYX", "specobjid": "1", "ra": 1.0, "dec": 1.0, "class": "STAR", "subclass": "K5", "z": 0.0}]).to_csv(tmp_path / "truth.csv", index=False)
    with pytest.raises(SystemExit, match="no line group is fixed"):
        M.main(["--truth", str(tmp_path / "truth.csv"), "--object", f"SKYX={tmp_path / 'a.fits'}", "--out", str(tmp_path / "o")])


def test_the_tool_has_no_network_code():
    tree = ast.parse((V2 / "benchmark" / "lowlat_qso" / "e1_star_spectra" / "measure_spectra.py").read_text())
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            names.add(n.module.split(".")[0])
    assert not names & {"socket", "requests", "urllib", "urllib3", "http", "httpx", "aiohttp", "ftplib", "astroquery", "pyvo", "ssl", "subprocess"}, names

"""The candidate rules of the output-position study (task "퍼", 2026-12-01): documented floors, the photon-noise term, the epoch term, and the order independence.  Synthetic rows; offline."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V2 / "benchmark" / "object_position"))
import object_position as OP  # noqa: E402
import position_rules as R  # noqa: E402


def rows(*members):
    base = dict(object_id="o1", detection_id="", poserr_arcsec=0.05, psf_fwhm_arcsec=1.2, ref_epoch=2013.0, mag=19.0, mag_band="i", snr=50.0, ls_sigma_arcsec=np.nan, ra=10.0, dec=5.0)
    return pd.DataFrame([dict(base, **m, detection_id=f"d{i}") for i, m in enumerate(members)])


def test_the_documented_floors_put_pan_starrs_before_2mass_before_galex():
    o = rows(dict(catalog=R.PS1), dict(catalog=R.TMASS, mag=12.0, mag_band="Ks", ref_epoch=2000.0), dict(catalog=R.GALEX, mag=20.0, mag_band="NUV"))
    f = R.sigma_floor(o)
    assert f[0] == R.DOC[R.PS1] and f[1] == R.TMASS_MID and f[2] == R.DOC[R.GALEX]
    assert f[0] < f[1] < f[2]


def test_the_2mass_and_sdss_floors_depend_on_the_magnitude_as_the_documents_say():
    o = rows(dict(catalog=R.TMASS, mag=8.0, mag_band="Ks"), dict(catalog=R.TMASS, mag=12.0, mag_band="Ks"),
             dict(catalog=R.SDSS, mag=19.0, mag_band="r"), dict(catalog=R.SDSS, mag=21.0, mag_band="r"), dict(catalog=R.SDSS, mag=23.0, mag_band="r"))
    f = R.sigma_floor(o)
    assert f[0] == R.TMASS_BRIGHT and f[1] == R.TMASS_MID  # ~120 mas brighter than Ks = 9, 70-80 mas inside 9 < Ks < 14
    assert f[2] == R.SDSS_BRIGHT and np.isclose(f[3], 0.5 * (R.SDSS_BRIGHT + R.SDSS_FAINT)) and f[4] == R.SDSS_FAINT  # 45 mas to r = 20, 100 mas at r = 22


def test_the_epoch_term_pushes_old_lists_back_and_never_touches_gaia():
    o = rows(dict(catalog=R.GAIA, ref_epoch=2016.0), dict(catalog=R.TMASS, ref_epoch=2000.0, mag=12.0, mag_band="Ks"), dict(catalog=R.WISE, ref_epoch=2010.56, mag=14.0, mag_band="W1"))
    e = R.sigma_epoch(o, 10.0)
    assert e[0] == 0.0 and np.isclose(e[1], 0.16) and np.isclose(e[2], 0.01 * 5.44)  # 10 mas/yr over 16 yr and over 5.44 yr
    assert (R.sigma_epoch(o, 0.0) == 0.0).all()


def test_the_photon_term_is_fwhm_over_two_snr_only_for_the_optical_and_infrared_rows():
    o = rows(dict(catalog=R.PS1, snr=10.0, psf_fwhm_arcsec=1.2), dict(catalog="NVSS", snr=10.0, psf_fwhm_arcsec=45.0), dict(catalog=R.WISE, snr=float("nan"), psf_fwhm_arcsec=6.1))
    s = R.sigma_stat(o, "P")
    assert np.isclose(s[0], 0.06) and s[1] == 0.0 and np.isclose(s[2], 3.05)  # no S/N counts as S/N = 1 (pessimistic)
    d = R.sigma_stat(rows(dict(catalog=R.TMASS, poserr_arcsec=0.2), dict(catalog=R.LS, ls_sigma_arcsec=0.03), dict(catalog=R.PS1)), "D")
    assert np.allclose(d, [0.2, 0.03, 0.0])  # only the formal errors that the documents call errors


def test_with_an_epoch_penalty_a_bright_pan_starrs_row_beats_an_old_2mass_row_and_without_it_the_floors_decide():
    o = rows(dict(catalog=R.PS1, ref_epoch=2013.0, snr=40.0), dict(catalog=R.TMASS, ref_epoch=2000.0, mag=11.0, mag_band="Ks", poserr_arcsec=0.05, psf_fwhm_arcsec=2.5, snr=30.0))
    for kind, mu in ((("D", 0.0)), ("D", 10.0), ("P", 0.0), ("P", 20.0)):
        assert R.choose(o, kind, mu, OP.TIE_PRIORITY).loc["o1", "source"] == R.PS1  # 0.022 (+ photon) against 0.075 (+ epoch)


def test_a_faint_pan_starrs_row_loses_to_a_better_row_under_the_photon_term():
    o = rows(dict(catalog=R.PS1, snr=3.0, mag=23.5), dict(catalog=R.WISE, ref_epoch=2010.56, mag=15.0, mag_band="W1", snr=60.0, psf_fwhm_arcsec=6.1, poserr_arcsec=0.5))
    # PS1 at S/N 3: 0.022 + 1.2 / 6 = 0.2''; AllWISE at S/N 60: 0.1 + 6.1 / 120 = 0.11'': AllWISE wins under P with no epoch term, the floor alone says PS1
    assert R.choose(o, "P", 0.0, OP.TIE_PRIORITY).loc["o1", "source"] == R.WISE
    assert R.choose(o, "D", 0.0, OP.TIE_PRIORITY).loc["o1", "source"] == R.PS1


def test_the_choice_does_not_depend_on_the_order_of_the_rows():
    o = rows(dict(catalog=R.PS1), dict(catalog=R.LS, snr=50.0, poserr_arcsec=0.05), dict(catalog=R.TMASS, ref_epoch=2000.0, mag=12.0, mag_band="Ks"))
    a = R.choose(o, "P", 10.0, OP.TIE_PRIORITY)
    b = R.choose(o.sample(frac=1.0, random_state=3), "P", 10.0, OP.TIE_PRIORITY)
    pd.testing.assert_frame_equal(a, b)

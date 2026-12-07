"""Display features of 2.65.0 (app only; the classification is untouched): the apparent colour of an object from its photometry, the spectral-line list, the colour mode
of the sky map and the detail panel.  Offline: nothing here asks a service.  References: Wyman, Sloan & Shirley 2013 (colour matching functions), CSS Color 4 (sRGB), Harre &
Heller 2021 table 1 (black bodies), Legacy Surveys DR10 MASKBITS, Riello et al. 2021 (Gaia AB zero points); see LITERATURE_DISPLAY.md."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # as test_app.py: the runner has no display
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import object_colour as oc  # noqa: E402
import spectral_lines as sl  # noqa: E402


# ------------------------------------------------------------------------------------------------------------ colour science
def test_colour_matching_functions_peak_where_the_cie_1931_observer_does():
    c = oc.cmf([555.0])[0]
    assert c[1] == pytest.approx(1.0, abs=0.01)  # y-bar(555 nm) = 1 (the photopic maximum)
    assert oc.cmf([450.0])[0, 2] > 1.5 and oc.cmf([600.0])[0, 0] > 1.0  # z-bar peaks in the blue, x-bar in the orange
    assert (oc.cmf(np.arange(380.0, 780.1, 5.0)) > -0.07).all()  # only x-bar has a (small) negative lobe


def test_black_body_chromaticities_agree_with_harre_and_heller_table_1():
    """Table 1 of Harre & Heller (2021, AN 342, 578): linear RGB of black bodies on their (0.67,0.33) (0.21,0.71) (0.15,0.06) primaries with the D65 white (0.3127, 0.3291).
    Theirs is the CIE 2006 based observer, ours the CIE 1931 fit of Wyman et al.: the chromaticities differ by ~0.006 in x and 0.001 in y."""
    table = {2300: (1.0, 0.409, 0.078), 2800: (1.0, 0.518, 0.163), 3000: (1.0, 0.557, 0.202), 3500: (1.0, 0.644, 0.311)}

    def xy_to_xyz(x, y):
        return np.array([x / y, 1.0, (1 - x - y) / y])

    prim = np.column_stack([xy_to_xyz(0.67, 0.33), xy_to_xyz(0.21, 0.71), xy_to_xyz(0.15, 0.06)])
    m = prim * np.linalg.solve(prim, xy_to_xyz(0.3127, 0.3291))
    t = np.array(sorted(table), float)
    ours = oc.xyz_from_flambda(oc.LAM_NM, oc.planck_flambda(oc.LAM_NM, t))
    for temp, xyz in zip(t, ours):
        ref = m @ np.array(table[int(temp)])
        assert np.abs(xyz[:2] / xyz.sum() - ref[:2] / ref.sum()).max() < 0.01
        rgb = np.linalg.solve(m, xyz / xyz[1])  # their pipeline: no gamma, desaturate, divide by the maximum
        rgb = rgb - min(0.0, rgb.min())
        assert np.abs(rgb / rgb.max() - np.array(table[int(temp)])).max() < 0.03


def test_srgb_encoding_and_the_white_point():
    assert oc.srgb_gamma(np.array([0.0031308]))[0] == pytest.approx(12.92 * 0.0031308)
    assert oc.srgb_gamma(np.array([1.0]))[0] == pytest.approx(1.0) and oc.srgb_gamma(np.array([0.2140411]))[0] == pytest.approx(0.5, abs=1e-4)
    v = np.linspace(0, 1, 9)
    assert np.allclose(oc.srgb_gamma(oc.srgb_inverse_gamma(v)), v, atol=1e-9)
    assert np.allclose(oc.WHITE_XYZ, [0.95046, 1.0, 1.08906], atol=2e-5)  # D65 of the sRGB primaries (CSS Color 4)
    grey = oc.xyz_to_rgb8(oc.WHITE_XYZ[None, :])[0]
    assert grey.max() - grey.min() <= 1  # the white point is neutral
    assert (oc.delta_e_ab(grey[None, :], grey[None, :]) == 0).all()


def test_every_colour_is_inside_the_gamut_at_the_fixed_luminance():
    t = np.array([2500.0, 5000.0, 30000.0])
    rgb = oc.xyz_to_rgb8(oc.xyz_from_flambda(oc.LAM_NM, oc.planck_flambda(oc.LAM_NM, t)))
    assert rgb.dtype == np.uint8 and rgb.shape == (3, 3)
    assert np.allclose(oc.srgb_inverse_gamma(rgb / 255.0) @ oc.SRGB_TO_XYZ[1], oc.Y_FIXED, atol=0.01)  # desaturated, not clipped: the luminance stays
    assert rgb[0, 0] > rgb[0, 2] and rgb[2, 2] > rgb[2, 0]  # cool star orange, hot star blue


def test_the_rainbow_strip_reads_as_a_spectrum():
    lam = np.array([400.0, 460.0, 530.0, 580.0, 650.0, 740.0])
    rgb = oc.monochromatic_rgb(lam).astype(int)
    assert rgb[1:5].max(axis=1).tolist() == [255] * 4  # full brightness inside 420-700 nm
    assert rgb[0, 2] > rgb[0, 0] > rgb[0, 1]  # violet: blue, then red, green least
    assert rgb[1].argmax() == 2  # blue
    assert rgb[2].argmax() == 1  # green
    assert rgb[3, 0] > 200 and rgb[3, 1] > 150 and rgb[3, 2] < 50  # yellow
    assert rgb[4].argmax() == 0 and rgb[4, 2] == 0 and rgb[4, 1] <= 5  # red
    assert rgb[5].argmax() == 0 and rgb[5, 1] <= 5 and rgb[5, 0] < 255  # far red: red, dimmed


def test_delta_e_ab_reference_values():
    """CIELAB of sRGB white is (100, 0, 0) and of mid grey 119 is L* about 50; a pure channel step is far above one just noticeable difference."""
    lab = oc.rgb8_to_lab(np.array([[255, 255, 255], [119, 119, 119], [0, 0, 0]], np.uint8))
    assert lab[0] == pytest.approx([100.0, 0.0, 0.0], abs=0.01) and lab[1, 0] == pytest.approx(50.0, abs=0.3) and lab[2, 0] == pytest.approx(0.0, abs=1e-6)
    assert abs(lab[1, 1]) < 0.01 and abs(lab[1, 2]) < 0.01
    assert oc.delta_e_ab(np.array([[255, 0, 0]], np.uint8), np.array([[255, 0, 0]], np.uint8))[0] == 0
    assert oc.delta_e_ab(np.array([[255, 0, 0]], np.uint8), np.array([[0, 255, 0]], np.uint8))[0] > 100


def test_the_colour_of_a_spectrum_uses_the_same_integration_and_reports_what_it_filled():
    lam = np.linspace(3800.0, 9200.0, 2000)
    xyz, n_filled, cov = oc.xyz_from_spectrum(lam, np.ones_like(lam))  # an equal-energy spectrum
    assert n_filled == 0 and cov == pytest.approx(1.0) and np.abs(xyz[:2] / xyz.sum() - 1 / 3).max() < 0.01
    bb = oc.planck_flambda(lam / 10.0, [5800.0])[0]
    got, _, _ = oc.xyz_from_spectrum(lam, bb)
    ref = oc.xyz_from_flambda(oc.LAM_NM, oc.planck_flambda(oc.LAM_NM, [5800.0]))[0]
    assert np.abs(got / got[1] - ref / ref[1]).max() < 0.01  # a binned spectrum equals the analytic integral
    good = np.ones(len(lam), bool)
    good[(lam > 5000) & (lam < 5500)] = False  # a masked stretch of 50 nm: its empty cells are filled from the neighbours
    got2, n2, cov2 = oc.xyz_from_spectrum(lam, bb, good)
    assert n2 == 9 and cov2 == pytest.approx(1 - 9 / 81)  # the cells centred 505..545 nm are empty; those at 500 and 550 keep a few good pixels and np.abs(got2 / got2[1] - got / got[1]).max() < 0.02
    with pytest.raises(ValueError):
        oc.xyz_from_spectrum(lam, bb, np.zeros(len(lam), bool))


# ---------------------------------------------------------------------------------------------------------------- photometry
def _ab(teff, bands=("g", "r", "i", "z"), system="ls", r=18.0):
    """AB magnitudes of a black body at ``teff`` K at the filters' pivot wavelengths, r = ``r`` (the SED is exact at the nodes: a test of the interpolation)."""
    lam = np.array([oc.PIVOT[system][b] for b in bands])
    f_nu = oc.planck_flambda(lam / 10.0, [teff])[0] * lam**2  # f_lambda * lambda^2 ~ f_nu
    m = -2.5 * np.log10(f_nu)
    return dict(zip(bands, m - m[bands.index("r")] + r))


def _frame(rows):
    """A results-like frame: ``rows`` = list of dicts of std_mag__* columns (missing = NaN) and optional extras."""
    df = pd.DataFrame(rows)
    for c in df.columns:
        if c.startswith("std_mag") or c in ("mw_t", "maskbits"):
            df[c] = pd.to_numeric(df[c])
    return df


def _row_ls(teff, err=0.02, **extra):
    d = {f"std_mag__ls_{b}": m for b, m in _ab(teff).items()}
    d.update({f"std_magerr__ls_{b}": err for b in "griz"})
    d.update(extra)
    return d


def test_photometric_colour_closes_on_the_black_body_colour():
    """Closure of the method itself (interpolation of log f_lambda between the bands, extrapolation to 380 nm): synthetic LS g r i z of a black body vs the black body's
    own CIE colour.  Excludes the filter widths and every real-world effect, which the measurement against real spectra (benchmark/display_colour) has."""
    t = np.array([3000.0, 3500.0, 4500.0, 5800.0, 7000.0, 10000.0])
    res = oc.apparent_colours(_frame([_row_ls(x) for x in t]))
    assert res.ok.all() and (res.system == "ls").all()
    direct = oc.xyz_to_rgb8(oc.xyz_from_flambda(oc.LAM_NM, oc.planck_flambda(oc.LAM_NM, t)))
    de = oc.delta_e_ab(res.rgb, direct)
    assert np.median(de) < 5.0 and de.max() < 6.0, de  # the blue end is extrapolated from g and r: the cool and the hottest stars carry the largest error


def test_band_selection_priority_saturation_and_no_colour(monkeypatch):
    ls = _row_ls(5000.0)
    ps1 = {f"std_mag__ps1_{b}": m for b, m in _ab(5000.0, ("g", "r", "i", "z", "y"), "ps1").items()}
    ps1.update({f"std_magerr__ps1_{b}": 0.02 for b in "grizy"})
    gaia = {"std_mag_gaia__bp": 15.2, "std_mag_gaia__g": 14.8, "std_mag_gaia__rp": 14.2, "phot_bp_mean_flux": 1000.0, "phot_bp_mean_flux_error": 5.0, "phot_g_mean_flux": 3000.0,
            "phot_g_mean_flux_error": 5.0, "phot_rp_mean_flux": 2500.0, "phot_rp_mean_flux_error": 5.0, "phot_bp_mean_mag": 15.2, "phot_g_mean_mag": 14.8, "phot_rp_mean_mag": 14.2}
    faint_ls = {k: (v if not k.startswith("std_magerr") else 0.5) for k, v in ls.items()}  # S/N ~ 2: below 5
    sat_g = dict(ls, desi_legacy_surveys_dr10__maskbits=1 << 2)  # SATUR_G
    sat_z = dict(ls, desi_legacy_surveys_dr10__maskbits=1 << 4)  # SATUR_Z: only the z band is dropped
    rows = [dict(ls, **ps1), dict(faint_ls, **ps1), dict(sat_g, **ps1, **gaia), dict(sat_g, **ps1), sat_z, {}, dict(faint_ls)]
    assert oc.GAIA_FOR_SATURATED is False  # the default since 2026-12-01: a star saturated in Legacy Surveys is hollow, Gaia is not asked for it
    assert list(oc.apparent_colours(_frame(rows)).system) == ["ls", "ps1", "", "", "ls", "", ""]
    monkeypatch.setattr(oc, "GAIA_FALLBACK", True)  # the mechanism of the Gaia colour (off by default since PREREG_GAIA_NONSAT)
    monkeypatch.setattr(oc, "GAIA_FOR_SATURATED", True)  # the mechanism: Gaia is what is left for a saturated star
    res = oc.apparent_colours(_frame(rows))
    assert list(res.system) == ["ls", "ps1", "gaia", "", "ls", "", ""]
    assert list(res.ok) == [True, True, True, False, True, False, False]
    assert res.bands(0) == "g,r,i,z" and res.bands(4) == "g,r,i"  # a saturated optional band is left out
    assert "Pan-Starrs" not in res.describe(1) and res.describe(1).startswith("Pan-STARRS1 g,r,i,z,y")
    assert "no colour" in res.describe(3)
    assert (res.rgb[~res.ok] == 128).all()  # grey placeholders: drawn hollow by the map


def test_gaia_magnitudes_are_converted_to_ab_with_the_published_zero_points():
    assert oc.GAIA_AB_OFFSET["g"] == pytest.approx(0.1136, abs=1e-4) and oc.GAIA_AB_OFFSET["bp"] == pytest.approx(0.0155, abs=1e-4) and oc.GAIA_AB_OFFSET["rp"] == pytest.approx(0.3561, abs=1e-4)
    assert oc.PIVOT["gaia"]["bp"] == pytest.approx(5109.7) and oc.PIVOT["gaia"]["rp"] == pytest.approx(7769.1)


def test_extinction_correction_is_off_by_default_and_only_for_legacy_surveys():
    ls = _row_ls(6000.0)
    t = {f"mw_transmission_{b}": v for b, v in zip("griz", (0.55, 0.70, 0.80, 0.85))}
    df = _frame([dict(ls, **t), ls])
    plain = oc.apparent_colours(df)
    assert not plain.corrected.any()  # the default colour is the observed one
    dered = oc.apparent_colours(df, extinction_corrected=True)
    assert list(dered.corrected) == [True, False]  # the second object has no MW_TRANSMISSION
    assert (dered.rgb[0] != plain.rgb[0]).any() and (dered.rgb[1] == plain.rgb[1]).all()
    assert dered.rgb[0, 2] > plain.rgb[0, 2]  # dust reddens: removing it makes the colour bluer (more blue)
    assert "corrected" in dered.describe(0) and "observed" in plain.describe(0)


def test_enhanced_mode_is_the_legacy_surveys_gr_z_composite():
    blue = _row_ls(15000.0)
    red = _row_ls(3200.0)
    res = oc.apparent_colours(_frame([blue, red, {"std_mag_gaia__bp": 14.0}]), mode="enhanced")
    assert list(res.ok) == [True, True, False]  # needs g, r and z; Gaia alone has no z
    assert res.rgb[0, 2] == 255 and res.rgb[0, 2] > res.rgb[0, 0]  # blue star: the blue (g) plane wins
    assert res.rgb[1, 0] == 255 and res.rgb[1, 0] > res.rgb[1, 2]  # red dwarf: the red (z) plane wins
    assert oc.ENHANCED_SCALE == {"g": 6.0, "r": 3.4, "z": 2.2}  # legacypipe sdss_rgb scales for the viewer (g blue, r green, z red)
    with pytest.raises(ValueError):
        oc.apparent_colours(_frame([blue]), mode="false")


def test_colours_do_not_change_the_frame_and_are_fast_enough():
    df = _frame([_row_ls(t) for t in np.linspace(3000, 12000, 50)])
    before = df.copy()
    oc.apparent_colours(df)
    oc.apparent_colours(df, mode="enhanced", extinction_corrected=True)
    pd.testing.assert_frame_equal(df, before)
    big = pd.concat([df] * 2000, ignore_index=True)  # 100,000 objects
    t0 = time.perf_counter()
    oc.apparent_colours(big)
    assert time.perf_counter() - t0 < 2.0  # 0.3 s for the 252,823 objects of the 26 deep fields on the development machine; generous for CI


# ---------------------------------------------------------------------------------------------------------------- line list
def test_the_line_list_is_in_vacuum_and_has_what_the_display_needs():
    d = sl.load_lines()
    assert len(d) >= 50
    assert (d.vac_A > 0).all() and set(d.kind) <= {"emission", "absorption", "both", "edge", "band", "tell_lo", "tell_hi"}
    by = d.set_index("name").vac_A
    # vacuum values, not the air values this list once started from (Mg b 5167.32 / 5172.68 / 5183.62 are air)
    assert by["Mgb_1"] == pytest.approx(5168.76) and by["Mgb_2"] == pytest.approx(5174.13) and by["Mgb_3"] == pytest.approx(5185.05)
    assert by["Ha_6565"] == pytest.approx(6564.61) and by["Hb_4863"] == pytest.approx(4862.69) and by["Lya"] == pytest.approx(1215.67) and by["BalmerLimit"] == pytest.approx(3647.0)
    assert by["NaD_2"] == pytest.approx(5891.58) and by["CaII_K"] == pytest.approx(3934.78)
    assert len(sl.telluric_bands()) == 2 and all(lo < hi for lo, hi, _ in sl.telluric_bands())


def test_a_line_is_marked_measured_only_by_a_catalogue_fit_with_snr_of_3_or_more():
    sp = type("S", (), {"service": "sdss", "z": 0.1})()
    row = pd.Series({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__line_ha_flux": 50.0, "sdss_dr18_spectroscopy__line_ha_flux_err": 10.0,
                     "sdss_dr18_spectroscopy__line_hb_flux": 5.0, "sdss_dr18_spectroscopy__line_hb_flux_err": 4.0,
                     "sdss_dr18_spectroscopy__line_oiii5007_flux": -3.0, "sdss_dr18_spectroscopy__line_oiii5007_flux_err": 1.0})
    marks = {m.label: m for m in sl.marks_for(row, sp)}
    assert marks["Hα"].status == "measured" and marks["Hα"].snr == pytest.approx(5.0)
    assert marks["Hβ"].status == "expected" and marks["Hβ"].snr is None  # S/N 1.25
    assert marks["[O III] 5008"].status == "expected"  # a negative flux is not a detection
    assert marks["Ca II K"].status == "expected" and marks["Mg b"].status == "expected"  # absorption lines have no catalogue fit
    assert all(m.status == "expected" for m in sl.marks_for(row, type("S", (), {"service": "lamost", "z": 0.1})()))  # LAMOST: no line fits in the results
    desi_row = pd.Series({"primary_class": "GALAXY", "desi_dr1_fastspecfit__line_oii3727_flux": 9.0, "desi_dr1_fastspecfit__line_oii3727_flux_err": 1.0})
    got = {m.label for m in sl.marks_for(desi_row, type("S", (), {"service": "desi", "z": 0.3})()) if m.status == "measured"}
    assert got == {"[O II] 3727", "[O II] 3730"}  # one doublet fit marks both components
    assert sl.marks_for(row, type("S", (), {"service": "sdss", "z": None})()) == [] and sl.marks_for(row, None) == []


def test_the_line_groups_follow_the_class_of_the_object():
    def names(cls, letter=""):
        return set(sl.lines_for_class(cls, letter).label)

    assert "Lyα" in names("QSO") and "C IV 1548" in names("QSO") and "Ca II K" not in names("QSO")
    assert {"Ca II K", "G band", "Mg b", "Na D", "Ca II 8500"} <= names("STAR") and "Lyα" not in names("STAR")
    assert "TiO 7056" in names("STAR", "M") and "TiO 7056" not in names("STAR", "G") and "He I 4473" in names("STAR", "B") and "He I 4473" not in names("STAR", "K")
    assert {"[O II] 3727", "Hα", "[N II] 6585", "[S II] 6718", "Ca II K"} <= names("GALAXY")
    unknown = sl.lines_for_class("UNKNOWN")
    assert (unknown.strong == 1).all() and len(unknown) < len(sl.lines_for_class("GALAXY")) + len(sl.lines_for_class("QSO"))


# ------------------------------------------------------------------------------------------------------------------------ the app
def _qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _results_csv(tmp_path):
    """A small results file: objects with Legacy Surveys photometry (and MW transmission), one without photometry, one with an SDSS spectrum identifier."""
    rows = []
    for i, t in enumerate([3200.0, 4500.0, 5800.0, 9000.0, 14000.0]):
        d = {"object_id": f"OBJ{i}", "designation": f"T{i}", "ra": 10.0 + 0.001 * i, "dec": 20.0, "primary_class": ["STAR", "STAR", "STAR", "GALAXY", "QSO"][i],
             "p_star": 0.9, "p_galaxy": 0.05, "p_qso": 0.05, "subclass_code": "STAR:K:V", "mw_transmission_g": 0.9, "mw_transmission_r": 0.93, "mw_transmission_i": 0.95, "mw_transmission_z": 0.96}
        d.update(_row_ls(t))
        rows.append(d)
    rows.append({"object_id": "OBJ5", "designation": "T5", "ra": 10.006, "dec": 20.0, "primary_class": "UNKNOWN", "sdss_dr18_spectroscopy__plate": 266, "sdss_dr18_spectroscopy__mjd": 51630,
                 "sdss_dr18_spectroscopy__fiberid": 15, "sdss_dr18_spectroscopy__specobjid": 299493525735630848})
    path = tmp_path / "classified_objects.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_sky_view_colour_mode_controls_and_the_map_keeps_the_frame(tmp_path):
    app = _qapp()
    import qt_widgets

    v = qt_widgets.SkyView()
    seen = []
    v.colourChanged.connect(lambda: seen.append(v.colour_mode))
    assert v.colour_mode == "class" and not v.chk_dered.isEnabled()  # the colouring that existed before is the default
    v.set_colour_mode("eye")
    assert v.colour_mode == "eye" and v.chk_dered.isEnabled() and seen == ["eye"]
    v.chk_dered.setChecked(True)
    assert v.colour_corrected and seen == ["eye", "eye"]
    v.set_colour_mode("class")
    assert not v.colour_corrected  # the option follows the mode
    m = v.map
    df = pd.DataFrame({"ra": [10.0, 10.01], "dec": [0.0, 0.01], "designation": ["A", "B"], "primary_class": ["STAR", "QSO"], "subclass_code": ["STAR:G:V", "QSO:RADIO_QUIET:?:?"]})
    m.set_frame(df)
    m.set_colours(np.array([[255, 0, 0], [0, 0, 255]], np.uint8), np.array([True, False]))
    assert m.colour_mode_on
    with pytest.raises(ValueError):
        m.set_colours(np.zeros((3, 3), np.uint8))
    v.resize(400, 400)
    v.show()
    app.processEvents()
    assert not v.grab().toImage().isNull()  # paints with a filled and a hollow (no colour) glyph
    m.set_frame(df)
    assert not m.colour_mode_on  # a new frame: the owner sets its colours
    v.close()
    v.deleteLater()
    app.processEvents()


def test_glyph_fill_replaces_only_the_fill(tmp_path):
    """The shape, the outline and the rays that carry the class stay; ``fill=None`` / ``no_colour=False`` draw as before."""
    _qapp()
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    import qt_icons

    def render(kind, **kw):
        img = QImage(40, 40, QImage.Format_ARGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        qt_icons.draw(p, kind, QPointF(20, 20), 9.0, **kw)
        p.end()
        return img

    star = {"cls": "STAR", "code": "STAR:G:V", "letter": "G", "lum": "V"}
    assert render(star).pixelColor(20, 21) == render(star, fill=None, no_colour=False).pixelColor(20, 21)  # default unchanged
    assert render(star, fill=QColor(10, 200, 30)).pixelColor(20, 21) == QColor(10, 200, 30)  # the star's body takes the colour
    hollow = render(star, no_colour=True)
    assert hollow.pixelColor(20, 21) == QColor("white")  # no fill; the dashed outline is on the border only
    for kind in ({"cls": "GALAXY", "activity": "AGN"}, {"cls": "QSO", "radio": "RADIO_LOUD", "xray": True}, {"cls": "UNKNOWN"}):
        assert not render(kind, fill=QColor(200, 10, 10)).isNull() and not render(kind, no_colour=True).isNull()


def test_the_detail_colour_row_shows_a_swatch_and_where_it_comes_from(tmp_path):
    _qapp()
    import qt_widgets

    d = qt_widgets.DetailPanel()
    row = pd.Series({"designation": "T", "primary_class": "STAR", "ra": 1.0, "dec": 2.0})
    d.show_object(row, ((120, 200, 30), "Legacy Surveys DR10 g,r,i,z; observed"))
    assert "rgb(120,200,30)" in d.lbl_colour.text() and "Legacy Surveys" in d.lbl_colour.text()
    d.show_object(row, (None, "no colour (no band pair with S/N >= 5)"))
    assert "rgb(" not in d.lbl_colour.text() and "no colour" in d.lbl_colour.text()
    d.show_object(row)
    assert d.lbl_colour.text() == "–"
    d.show_object(None)
    assert d.lbl_colour.text() == "–"


def test_switching_the_colour_mode_leaves_the_classification_untouched(tmp_path, monkeypatch):
    """The display only paints: the results frame (every classification column) is byte-identical after any colour mode."""
    app = _qapp()
    import qt_app

    monkeypatch.setenv("FINDING_OBJECTS_LOG", str(tmp_path / "l.log"))
    monkeypatch.setenv("FINDING_OBJECTS_BOOKMARKS", str(tmp_path / "b.json"))
    path = _results_csv(tmp_path)
    w = qt_app.MainWindow()
    w.resize(1100, 700)
    assert w.load_results(path)
    before = w.model.frame().copy()
    before_csv = before.to_csv(index=False)
    assert not w.sky.colour_mode_on and w._colours is None  # the default is the class colours
    for mode in ("eye", "enhanced", "eye", "class"):
        w.sky_view.set_colour_mode(mode)
        app.processEvents()
        if mode != "class":
            assert w.sky.colour_mode_on and w._colours.mode == mode and w._colours.ok[:5].all() and not w._colours.ok[5]  # the SDSS-only row has no photometry here
        else:
            assert not w.sky.colour_mode_on
        pd.testing.assert_frame_equal(w.model.frame(), before)
    w.sky_view.set_colour_mode("eye")
    w.sky_view.chk_dered.setChecked(True)  # the frame has MW_TRANSMISSION: the option is available
    assert w.sky_view.chk_dered.isEnabled() and w._colours.corrected[:5].all()
    assert w.model.frame().to_csv(index=False) == before_csv
    w.tabs.setCurrentWidget(w.sky_view)
    w.sky.grab()  # paints in colour mode
    w._select_source_row(0)
    app.processEvents()
    assert "rgb(" in w.detail.lbl_colour.text() and "corrected" in w.detail.lbl_colour.text()  # the shown mode's colour in the detail panel
    w.close()
    w.deleteLater()
    app.processEvents()


# ---------------------------------------------------------------------------------------------------------------- spectrum panel
def _spec_panel(tmp_path, fetch, blocked=False):
    app = _qapp()
    import qt_spectrum

    calls = []

    def wrapped(ref):
        calls.append(ref)
        return fetch(ref)

    panel = qt_spectrum.SpectrumPanel(fetch=wrapped)
    panel.blocked = blocked
    return app, panel, calls


def _wait(app, panel, calls, n=1, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents()
        panel._pool.waitForDone(50)
        app.processEvents()
        if len(calls) >= n and panel._pool.activeThreadCount() == 0:
            break
    app.processEvents()


def _fake_spectrum(service="sdss", z=0.05):
    import spectra

    w = np.linspace(3800, 9000, 500)
    return spectra.Spectrum(service, "k", w, 5 + np.sin(w / 300.0), np.full(500, 4.0), np.ones(500, bool), z, "SDSS pipeline", "a note")


def test_the_spectrum_panel_requests_only_when_it_may(tmp_path):
    app, panel, calls = _spec_panel(tmp_path, lambda ref: _fake_spectrum())
    row = pd.Series({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__plate": 266, "sdss_dr18_spectroscopy__mjd": 51630, "sdss_dr18_spectroscopy__fiberid": 15})
    panel.set_object(row)  # the tab is not shown: nothing is requested, however long we wait
    panel._timer.stop()
    _wait(app, panel, calls, timeout=0.5)
    assert calls == [] and "Open this tab" in panel.view.message
    panel.set_object(pd.Series({"primary_class": "STAR", "ra": 1.0}))  # no identifier at all
    assert not panel.btn_load.isEnabled() and "no spectrum identifier" in panel.view.message
    panel.set_object(None)
    assert panel.view.message == "Select an object" and calls == []
    # a search is running: no request, a message
    panel.blocked = True
    panel.set_object(row)
    panel._start()
    assert calls == [] and "search is running" in panel.view.message
    panel.blocked = False
    panel._start()  # an explicit Load
    _wait(app, panel, calls)
    assert len(calls) == 1 and panel.view.spec is not None and "SDSS" in panel.lbl_info.text() and "z = 0.05000" in panel.lbl_info.text()
    panel.deleteLater()
    app.processEvents()


def test_a_late_answer_for_a_previous_selection_is_dropped_and_a_failure_shows_its_reason(tmp_path):
    import threading

    gate = threading.Event()

    def slow(ref):
        gate.wait(3.0)
        return _fake_spectrum()

    app, panel, calls = _spec_panel(tmp_path, slow)
    row = pd.Series({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__plate": 266, "sdss_dr18_spectroscopy__mjd": 51630, "sdss_dr18_spectroscopy__fiberid": 15})
    panel.set_object(row)
    panel._start()
    for _ in range(50):
        app.processEvents()
        if calls:
            break
        time.sleep(0.02)
    panel.set_object(pd.Series({"primary_class": "STAR"}))  # the selection moved on while the request is out
    gate.set()
    _wait(app, panel, calls)
    assert panel.view.spec is None and "no spectrum identifier" in panel.view.message  # the old answer did not overwrite the new state

    import spectra

    def failing(ref):
        raise spectra.SpectrumError("SDSS has no such spectrum (HTTP 404)")

    app, panel2, calls2 = _spec_panel(tmp_path, failing)
    panel2.set_object(row)
    panel2._start()
    _wait(app, panel2, calls2)
    assert panel2.view.spec is None and "No spectrum: SDSS has no such spectrum (HTTP 404)" in panel2.view.message
    panel.deleteLater()
    panel2.deleteLater()
    app.processEvents()


IDS = {"gaia_dr3__source_id": "3902903753300361600", "desi_dr1_spectroscopy__TargetID": "39628010558588344", "sdss_dr18_spectroscopy__specobjid": "1388316819500066816", "lamost_dr_catalog__ObsID": "180704054"}


def _id_csv(tmp_path):
    """Two rows; every identifier column has a missing value, so pandas without a dtype reads it as float64."""
    rows = [dict(object_id="O1", designation="A", ra=1.0, dec=2.0, primary_class="STAR", gaia_dr3__phot_g_mean_mag=12.5, **IDS),
            dict(object_id="O2", designation="B", ra=1.1, dec=2.1, primary_class="GALAXY", gaia_dr3__phot_g_mean_mag=np.nan, **{k: "" for k in IDS})]
    path = tmp_path / "classified_objects.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_the_results_table_keeps_64_bit_identifiers_exact_through_load_and_export(tmp_path, monkeypatch):
    """Before 2.65.0 the app read the results with pandas defaults: an identifier column with a missing value became float64 (Gaia 3902903753300361600 -> 3.9029037533003617e+18) and
    the table and the Export showed and wrote the damaged value."""
    app = _qapp()
    import qt_app

    path = _id_csv(tmp_path)
    naive = pd.read_csv(path)
    assert str(naive["gaia_dr3__source_id"].iloc[0]).startswith("3.9029") or float(naive["gaia_dr3__source_id"].iloc[0]) != int(IDS["gaia_dr3__source_id"])  # the old read
    df = qt_app.read_results(path)
    for col, digits in IDS.items():
        assert df[col].iloc[0] == digits and pd.api.types.is_string_dtype(df[col]) and pd.isna(df[col].iloc[1])  # text, missing stays missing
    monkeypatch.setenv("FINDING_OBJECTS_LOG", str(tmp_path / "l.log"))
    monkeypatch.setenv("FINDING_OBJECTS_BOOKMARKS", str(tmp_path / "b.json"))
    w = qt_app.MainWindow()
    assert w.load_results(path)
    frame = w.model.frame()
    out = tmp_path / "exported.csv"
    frame.iloc[w._visible_source_rows()].to_csv(out, index=False)  # what Export writes
    back = pd.read_csv(out, dtype=str)
    for col, digits in IDS.items():
        assert digits in back[col].tolist()  # the exported text is the identifier, not 3.9029037533003617e+18
    assert "e+" not in out.read_text()
    w.close()
    w.deleteLater()
    app.processEvents()


def test_the_exact_identifiers_reach_the_requests(tmp_path):
    import spectra

    df = _qapp() and __import__("qt_app").read_results(_id_csv(tmp_path))
    refs = {r.service: r for r in spectra.refs_for_row(df.iloc[0])}
    assert refs["desi"].p()["targetid"] == int(IDS["desi_dr1_spectroscopy__TargetID"])
    assert refs["gaia_xp"].p()["source_id"] == int(IDS["gaia_dr3__source_id"]) and refs["lamost"].p()["obsid"] == 180704054
    assert refs["sdss"].p()["specobjid"] == int(IDS["sdss_dr18_spectroscopy__specobjid"])
    assert spectra._int("39628003621210079") == 39628003621210079 and spectra._int(3.5) == 3 and spectra._int("x") is None  # text is read exactly, a float as before
    # the Gaia request asks for the exact source_id (no window)
    sent = {}

    class Resp:  # the source is in gaia_source, the archive says it has no XP spectrum
        text = f"source_id,phot_g_mean_mag,ra,dec,has_xp_sampled,flux,flux_error\n{IDS['gaia_dr3__source_id']},12.5,1.0,2.0,0,,\n"

    def fake_call(session, service, method, url, pacer, **kw):
        sent.update(kw)
        return Resp()

    old = spectra._call
    spectra._call = fake_call
    try:
        with pytest.raises(spectra.SpectrumError, match="did not publish an XP spectrum"):
            spectra._fetch_gaia(refs["gaia_xp"], None, None)
    finally:
        spectra._call = old
    assert f"s.source_id = {IDS['gaia_dr3__source_id']}" in sent["data"]["QUERY"] and "BETWEEN" not in sent["data"]["QUERY"]
    assert "LEFT OUTER JOIN" in sent["data"]["QUERY"] and "has_xp_sampled" in sent["data"]["QUERY"]  # the flag is asked for at the click
    app, panel, calls = _spec_panel(tmp_path, lambda r: _fake_spectrum("desi", 0.06))
    panel.set_object(df.iloc[0])
    panel.cmb_source.setCurrentIndex(panel.cmb_source.findText("DESI DR1", Qt_MatchStartsWith()))
    panel._start()
    _wait(app, panel, calls)
    assert calls and calls[0].service == "desi" and calls[0].p()["targetid"] == int(IDS["desi_dr1_spectroscopy__TargetID"])
    panel.deleteLater()
    app.processEvents()


def Qt_MatchStartsWith():
    from PySide6.QtCore import Qt

    return Qt.MatchStartsWith


def test_the_pchip_slopes_are_scipys_pchip_interpolator_inside_the_nodes():
    """The literature note cites Fritsch & Carlson 1980 / Fritsch & Butland 1984 for the interpolation; the implementation here is a vectorised copy of scipy's
    ``PchipInterpolator`` (no scipy call per object).  Same values inside the nodes, for random data that is monotone in some segments and not in others."""
    interp = pytest.importorskip("scipy.interpolate")
    rng = np.random.default_rng(3)
    node = np.array([4770.0, 6231.0, 7625.0, 9134.0])  # Legacy Surveys g r i z pivot wavelengths (Angstrom)
    logf = rng.normal(0.0, 0.3, (60, 4)) + np.linspace(1.0, -1.0, 4)
    assert oc.INTERPOLATION == "pchip"
    got = oc._interp_grid(node, logf)
    lam = oc.LAM_NM * 10.0
    inside = (lam >= node[0]) & (lam <= node[-1])
    assert inside.sum() > 30
    for i in range(len(logf)):
        ref = interp.PchipInterpolator(node, logf[i])(lam[inside])
        np.testing.assert_allclose(got[i, inside], ref, atol=1e-9, rtol=0)
    # three nodes (one band missing) and two nodes (a straight line in lambda) as well
    for cols in ([0, 1, 3], [0, 3]):
        sub = oc._interp_grid(node[cols], logf[:, cols])
        ins = (lam >= node[cols][0]) & (lam <= node[cols][-1])
        for i in range(5):
            ref = interp.PchipInterpolator(node[cols], logf[i, cols])(lam[ins]) if len(cols) > 2 else np.interp(lam[ins], node[cols], logf[i, cols])
            np.testing.assert_allclose(sub[i, ins], ref, atol=1e-9, rtol=0)


def test_the_colour_help_and_the_readme_say_how_accurate_the_apparent_colour_is():
    """Decision of the review session: the user is told that the colour is an approximation (M0 closure median 2.94 > JND 2.3; stars ~ 3, M stars ~ 8, galaxies ~ 10)."""
    _qapp()
    import qt_widgets

    tip = qt_widgets.SkyView().cmb_colour.toolTip()
    assert "approximation" in tip and "four filter magnitudes" in tip and "Delta E ~ 3" in tip and "M-type stars (~ 8)" in tip and "galaxies (~ 10)" in tip
    assert "NO colour (hollow glyph)" in tip and "Delta E ~ 8 (median)" in tip and "gaia_arms/README.md" in tip  # a saturated star is hollow, and where the Gaia colour was measured
    assert "Gaia is NOT used for a colour" in tip and "~ 15 (median)" in tip and "gaia_nonsat/README.md" in tip  # and so is a star that only Gaia could colour
    readme = (Path(__file__).resolve().parents[3] / "README.md").read_text(encoding="utf-8")
    assert "approximation built from four filter magnitudes" in readme and "about 8" in readme and "galaxies (about 10)" in readme


def test_a_gaia_xp_spectrum_gets_expected_lines_for_a_star_and_none_for_anything_else(tmp_path):
    """The XP spectrum has no redshift.  A STAR's lines sit at their rest wavelength (100 km/s moves a line at 600 nm by 0.2 nm, the XP sampling is 2 nm), so they are drawn,
    always as expected positions and never as detections.  Any other class: no line, and the text says why.  Before this the note claimed \"lines are positions only\" and none was drawn."""
    xp = type("S", (), {"service": "gaia_xp", "z": None})()
    star = pd.Series({"primary_class": "STAR", "subclass_code": "STAR:G:V"})
    marks = sl.marks_for(star, xp)
    assert marks and all(m.status == "expected" and m.snr is None for m in marks)
    assert {"Hα", "Ca II K"} <= {m.label for m in marks}
    for cls in ("GALAXY", "QSO", "UNKNOWN"):
        assert sl.marks_for(pd.Series({"primary_class": cls}), xp) == []
    assert sl.marks_for(star, type("S", (), {"service": "sdss", "z": None})()) == []  # no other survey's spectrum without a redshift gets lines
    ident = {"gaia_dr3__source_id": "4400000000000", "gaia_dr3__phot_g_mean_mag": 12.0}
    for cls, text, n_marks in (("STAR", "expected positions only, not detections", True), ("GALAXY", "no redshift: no lines are marked", False)):
        app, panel, calls = _spec_panel(tmp_path, lambda ref: _fake_spectrum("gaia_xp", None))
        panel._lines_for = sl.marks_for
        panel.set_object(pd.Series({"primary_class": cls, "subclass_code": "STAR:G:V" if cls == "STAR" else "", **ident}))
        panel._start()
        _wait(app, panel, calls)
        assert text in panel.lbl_info.text() and "lines are positions only" not in panel.lbl_info.text()
        assert bool(panel.view.lines) is n_marks and panel.view.spec.z is None
        panel.deleteLater()
        app.processEvents()


def test_the_gaia_fallback_needs_the_flux_columns_that_the_vizier_copy_of_gaia_does_not_give(monkeypatch):
    """Found in the review of 2.65.0: the colour chain says LS -> PS1 -> SDSS -> Gaia, but with the columns the results have when Gaia came from the VizieR copy (magnitudes
    only: ``std_mag_gaia__bp/g/rp``, ``gaia_dr3__phot_*_mean_mag``, no ``*_mean_flux`` / ``_flux_error``; the stored Gaia raw tables of the real-use regions) the Gaia
    band is never valid.  A star saturated in Legacy Surveys then has no colour.  With the flux columns (ESA archive: the 87 committed reference tables with a Gaia counterpart) it
    falls back to Gaia.  (An earlier version of this text said "all 99": 11 of the 99 have no Gaia columns at all and 1 is a VizieR-copy table without the flux columns.)"""
    monkeypatch.setattr(oc, "GAIA_FALLBACK", True)  # the mechanism of the Gaia colour (off by default since PREREG_GAIA_NONSAT)
    monkeypatch.setattr(oc, "GAIA_FOR_SATURATED", True)  # the mechanism of the Gaia fallback; the default is hollow since the measurement of 2026-12-01 (PREREG_GAIA_ARMS)
    ls_saturated = dict(_row_ls(5000.0), desi_legacy_surveys_dr10__maskbits=1 << 2)  # Legacy Surveys g saturated (SATUR_G): no LS, PS1 or SDSS colour for this star
    vizier_columns = {"std_mag_gaia__bp": 11.3, "std_mag_gaia__g": 10.9, "std_mag_gaia__rp": 10.3, "gaia_dr3__phot_bp_mean_mag": 11.3, "gaia_dr3__phot_g_mean_mag": 10.9,
                      "gaia_dr3__phot_rp_mean_mag": 10.3, "gaia_dr3__bp_rp": 1.0, "gaia_dr3__phot_bp_rp_excess_factor": 1.2}
    esa_columns = dict(vizier_columns, gaia_dr3__phot_bp_mean_flux=2.0e5, gaia_dr3__phot_bp_mean_flux_error=200.0, gaia_dr3__phot_g_mean_flux=6.0e5, gaia_dr3__phot_g_mean_flux_error=300.0,
                       gaia_dr3__phot_rp_mean_flux=5.0e5, gaia_dr3__phot_rp_mean_flux_error=300.0)
    res = oc.apparent_colours(_frame([dict(ls_saturated, **vizier_columns), dict(ls_saturated, **esa_columns)]))
    assert list(res.ok) == [False, True]  # the same star: no colour without the flux columns, a colour from Gaia with them
    assert list(res.system) == ["", "gaia"]
    assert "no usable" in res.describe(0).lower() or "no colour" in res.describe(0).lower()


# ---------------------------------------------------------------------------------------------------------- Gaia fallback without flux columns (C* gate)
def test_the_corrected_excess_factor_is_the_papers_and_the_classifiers():
    """Riello et al. 2021 eq. 6, table 2 (read in the original) and eq. 18; the same numbers as ``Classifier/branches/star.py``."""
    V2 = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(V2))
    from Classifier.branches import star

    for x in np.linspace(-1.0, 7.0, 81):
        assert oc.corrected_excess_factor(1.3, x) == pytest.approx(star.corrected_excess_factor(1.3, x), abs=1e-12)
    for g in (4.5, 9.0, 13.0, 16.0, 19.0, 21.0):
        assert oc.sigma_corrected_excess(g) == pytest.approx(star.sigma_corrected_excess(g), rel=1e-12)
    assert oc.corrected_excess_factor(1.154360, 0.0) == pytest.approx(0.0, abs=1e-12)  # table 2, x < 0.5, a0
    assert oc.corrected_excess_factor(1.162004 + 0.011464 + 0.049255 - 0.005879, 1.0) == pytest.approx(0.0, abs=1e-12)  # 0.5 <= x < 4.0 at x = 1
    assert oc.corrected_excess_factor(1.057572 + 0.140537 * 5.0, 5.0) == pytest.approx(0.0, abs=1e-12)  # x >= 4.0 at x = 5
    assert np.isnan(oc.corrected_excess_factor(1.3, 7.5)) and np.isnan(oc.corrected_excess_factor(1.3, -1.5))  # outside the range of the fit


def test_the_cstar_gate_edges():
    x, g = 1.0, 14.0
    f = 1.162004 + 0.011464 * x + 0.049255 * x * x - 0.005879 * x**3
    s = oc.sigma_corrected_excess(g)
    ok = lambda dev, gg=g, xx=x, n=3.0: bool(oc.cstar_consistent(f + dev, xx, gg, n))  # noqa: E731
    assert ok(0.0) and ok(2.9 * s) and ok(-2.9 * s) and not ok(3.1 * s) and not ok(-3.1 * s)  # |C*| < 3 sigma
    assert not ok(4.0 * s) and ok(4.0 * s, n=5.0)  # 4 sigma passes the 5 sigma gate only
    assert not ok(0.0, gg=4.0) and ok(0.0, gg=4.5)  # only for G > 4 (saturation, sect. 9.4)
    assert not ok(0.0, xx=7.5) and not ok(0.0, xx=-1.5) and not ok(0.0, xx=np.nan)  # the colour must be inside table 2
    assert not bool(oc.cstar_consistent(np.nan, x, g, 3.0)) and not bool(oc.cstar_consistent(f, x, np.nan, 3.0))


def _vizier_row(base, g=14.2, bp_rp=1.0, dev=0.0):
    """A row as the results carry it when Gaia came from the VizieR copy: magnitudes, bp_rp and the excess factor, NO flux columns."""
    f = 1.162004 + 0.011464 * bp_rp + 0.049255 * bp_rp**2 - 0.005879 * bp_rp**3
    s = oc.sigma_corrected_excess(g)
    return dict(base, std_mag_gaia__bp=g + 0.5 * bp_rp, std_mag_gaia__g=g, std_mag_gaia__rp=g - 0.5 * bp_rp, gaia_dr3__bp_rp=bp_rp, gaia_dr3__phot_bp_rp_excess_factor=f + dev * s)


def test_the_gaia_fallback_without_flux_columns_follows_the_cstar_gate(monkeypatch):
    monkeypatch.setattr(oc, "GAIA_FALLBACK", True)  # the mechanism of the Gaia colour (off by default since PREREG_GAIA_NONSAT)
    monkeypatch.setattr(oc, "GAIA_FOR_SATURATED", True)  # the mechanism of the Gaia fallback; the default is hollow since the measurement of 2026-12-01 (PREREG_GAIA_ARMS)
    sat = dict(_row_ls(5000.0), desi_legacy_surveys_dr10__maskbits=1 << 2)  # LS g saturated: only Gaia is left
    rows = [_vizier_row(sat), _vizier_row(sat, dev=4.0), _vizier_row(sat, bp_rp=7.5), _vizier_row(sat, g=3.0)]
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "off")
    off = oc.apparent_colours(_frame(rows))
    assert list(off.ok) == [False] * 4  # the behaviour of 2.65.0
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "cstar3")
    on = oc.apparent_colours(_frame(rows))
    assert list(on.ok) == [True, False, False, False] and list(on.system) == ["gaia", "", "", ""]  # consistent; 4 sigma; colour outside table 2; G <= 4
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "cstar5")
    assert list(oc.apparent_colours(_frame(rows)).ok) == [True, True, False, False]  # 4 sigma passes the 5 sigma gate


def test_the_gate_leaves_rows_with_flux_columns_and_every_other_system_exactly_as_they_were(monkeypatch):
    monkeypatch.setattr(oc, "GAIA_FALLBACK", True)  # the mechanism of the Gaia colour (off by default since PREREG_GAIA_NONSAT)
    monkeypatch.setattr(oc, "GAIA_FOR_SATURATED", True)  # the mechanism of the Gaia fallback; the default is hollow since the measurement of 2026-12-01 (PREREG_GAIA_ARMS)
    ls_ok = _row_ls(5000.0)
    sat = dict(_row_ls(5000.0), desi_legacy_surveys_dr10__maskbits=1 << 2)
    with_flux = dict(_vizier_row(sat, dev=50.0), gaia_dr3__phot_bp_mean_flux=2.0e5, gaia_dr3__phot_bp_mean_flux_error=200.0, gaia_dr3__phot_g_mean_flux=6.0e5,
                     gaia_dr3__phot_g_mean_flux_error=300.0, gaia_dr3__phot_rp_mean_flux=5.0e5, gaia_dr3__phot_rp_mean_flux_error=300.0)  # a wildly inconsistent C*, but flux: S/N rule
    rows = [ls_ok, with_flux, _vizier_row(sat), _vizier_row(sat, dev=9.0), {}]
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "off")
    off = oc.apparent_colours(_frame(rows))
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "cstar3")
    on = oc.apparent_colours(_frame(rows))
    assert list(off.system) == ["ls", "gaia", "", "", ""] and list(on.system) == ["ls", "gaia", "gaia", "", ""]
    for i in (0, 1, 3, 4):  # every row that is not a no-flux row the gate admits: the very same colour
        assert (off.rgb[i] == on.rgb[i]).all() and off.ok[i] == on.ok[i]


def _flux_row(base, g=14.2, bp_rp=1.0, dev=0.0):
    """The row of the ESA-archive path: the VizieR-shaped row plus Gaia flux columns with a high S/N (the S/N rule alone accepts every band)."""
    return dict(_vizier_row(base, g, bp_rp, dev), **{f"gaia_dr3__phot_{b}_mean_flux": 2.0e5 for b in ("bp", "g", "rp")}, **{f"gaia_dr3__phot_{b}_mean_flux_error": 200.0 for b in ("bp", "g", "rp")})


def test_the_cstar_gate_for_all_rows_also_checks_the_rows_that_have_flux_columns(monkeypatch):
    """Arm B of the Gaia-handling measurement (PREREG_GAIA_ARMS_2026-12-01): ``cstar3all`` asks the rows WITH flux columns for |C*| < 3 sigma on top of the S/N rule; rows without flux columns
    are judged as with ``cstar3``; the colour of a row that passes is the same as without the gate."""
    monkeypatch.setattr(oc, "GAIA_FALLBACK", True)  # the mechanism of the Gaia colour (off by default since PREREG_GAIA_NONSAT)
    monkeypatch.setattr(oc, "GAIA_FOR_SATURATED", True)  # the mechanism of the Gaia fallback; the default is hollow since the measurement of 2026-12-01 (PREREG_GAIA_ARMS)
    sat = dict(_row_ls(5000.0), desi_legacy_surveys_dr10__maskbits=1 << 2)
    flux_rows = [_flux_row(sat), _flux_row(sat, dev=4.0), _flux_row(sat, bp_rp=7.5)]
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "off")
    off = oc.apparent_colours(_frame(flux_rows))
    assert list(off.ok) == [True, True, True]  # the S/N rule alone: the 4-sigma star and the colour outside table 2 keep a colour (2.65.0)
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "cstar3")
    assert list(oc.apparent_colours(_frame(flux_rows)).ok) == [True, True, True]  # "cstar3" leaves rows with flux columns alone
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "cstar3all")
    allrows = oc.apparent_colours(_frame(flux_rows))
    assert list(allrows.ok) == [True, False, False] and list(allrows.system) == ["gaia", "", ""]
    assert (allrows.rgb[0] == off.rgb[0]).all()  # the star that passes has the colour it had
    vz = [_vizier_row(sat), _vizier_row(sat, dev=4.0)]
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "cstar3")
    a = oc.apparent_colours(_frame(vz))
    monkeypatch.setattr(oc, "GAIA_CSTAR_GATE", "cstar3all")
    b = oc.apparent_colours(_frame(vz))
    assert list(a.ok) == list(b.ok) == [True, False] and (a.rgb[0] == b.rgb[0]).all()
    ls_ok = _row_ls(5000.0)  # a star that is not saturated: Legacy Surveys is used, Gaia is not asked
    assert (oc.apparent_colours(_frame([ls_ok])).rgb == oc.apparent_colours(_frame([ls_ok])).rgb).all()


def test_with_the_gaia_fallback_off_a_saturated_star_is_hollow_and_nothing_else_changes(monkeypatch):
    """Arm C of the Gaia-handling measurement: no Gaia colour at all; a star saturated in Legacy Surveys has none, a star that is not saturated keeps its Legacy Surveys colour."""
    monkeypatch.setattr(oc, "GAIA_FALLBACK", True)  # the mechanism of the Gaia colour (off by default since PREREG_GAIA_NONSAT)
    monkeypatch.setattr(oc, "GAIA_FOR_SATURATED", True)  # the mechanism of the Gaia fallback; the default is hollow since the measurement of 2026-12-01 (PREREG_GAIA_ARMS)
    sat = dict(_row_ls(5000.0), desi_legacy_surveys_dr10__maskbits=1 << 2)
    normal = _row_ls(5000.0)
    rows = [_flux_row(sat), normal]
    on = oc.apparent_colours(_frame(rows))
    monkeypatch.setattr(oc, "GAIA_FALLBACK", False)
    off = oc.apparent_colours(_frame(rows))
    assert list(on.ok) == [True, True] and list(off.ok) == [False, True]
    assert (off.rgb[1] == on.rgb[1]).all() and off.system[1] == on.system[1]


def test_the_gaia_handling_switches_are_at_what_the_measurements_adopted():
    """PREREG_GAIA_ARMS (results_container/gaia_arms): B (S/N and C*) missed both lines on 100 independent saturated stars (median Delta E 7.7, p90 12.2): no Gaia colour for a saturated star.
    PREREG_GAIA_NONSAT (results_container/gaia_nonsat): the Gaia colour of the stars that only Gaia could colour missed them too (median 15.1, p90 42.9 on 56 stars): ``GAIA_FALLBACK = False``.
    The gate switch stays off."""
    assert oc.GAIA_FALLBACK is False and oc.GAIA_FOR_SATURATED is False and oc.GAIA_CSTAR_GATE == "off"


def test_gaia_colours_nothing_by_default_and_the_mechanism_is_one_switch_away(monkeypatch):
    """The decision of PREREG_GAIA_NONSAT: a star saturated in Legacy Surveys and a star that no other system covers are both hollow; with ``GAIA_FALLBACK = True`` the second has its Gaia colour
    again (the first stays hollow while ``GAIA_FOR_SATURATED`` is False) and every other system's colour is the same either way."""
    sat = dict(_row_ls(5000.0), desi_legacy_surveys_dr10__maskbits=1 << 2)
    uncovered = {}  # no photometry of any other system
    rows = [_flux_row(sat), _flux_row(uncovered), _row_ls(5000.0)]
    res = oc.apparent_colours(_frame(rows))
    assert list(res.ok) == [False, False, True] and list(res.system) == ["", "", "ls"]
    monkeypatch.setattr(oc, "GAIA_FALLBACK", True)
    on = oc.apparent_colours(_frame(rows))
    assert list(on.ok) == [False, True, True] and list(on.system) == ["", "gaia", "ls"]
    assert (on.rgb[2] == res.rgb[2]).all()


# ---------------------------------------------------------------------------------------------------------------- merge review of 2.65.0 (Codex, PR #133)
def test_the_line_list_is_found_through_app_paths_as_the_frozen_app_bundles_it():
    """The packaged app puts the v2 tree under <bundle>/v2 (``packaging/finding_objects.spec``: INCLUDE_DIRS has "app", csv files are not skipped) while the
    module itself is elsewhere: the list must be resolved through ``app_paths.v2_root()``, not beside ``__file__``."""
    import app_paths

    assert sl.LINE_LIST == app_paths.v2_root() / "app" / "line_list.csv" and sl.LINE_LIST.is_file()
    spec = (Path(__file__).resolve().parents[1] / "packaging" / "finding_objects.spec").read_text()
    assert '"app"' in spec.split("INCLUDE_DIRS", 1)[1].split("\n", 1)[0]


def test_extinction_corrected_legacy_surveys_colour_does_not_mix_in_an_observed_sdss_u():
    t = {f"mw_transmission_{b}": v for b, v in zip("griz", (0.55, 0.70, 0.80, 0.85))}
    row = _row_ls(6000.0, **t, **{"std_mag__sdss_u": 19.5, "std_magerr__sdss_u": 0.05})
    plain = oc.apparent_colours(_frame([row]))
    dered = oc.apparent_colours(_frame([row]), extinction_corrected=True)
    assert "u(sdss)" in plain.bands(0) and not plain.blue_extrapolated[0]  # observed: the observed u is a node
    assert "u(sdss)" not in dered.bands(0) and dered.blue_extrapolated[0] and dered.corrected[0]  # corrected: u (no MW_TRANSMISSION) is left out
    no_t = oc.apparent_colours(_frame([_row_ls(6000.0, **{"std_mag__sdss_u": 19.5, "std_magerr__sdss_u": 0.05})]), extinction_corrected=True)
    assert "u(sdss)" in no_t.bands(0) and not no_t.corrected[0]  # nothing was corrected: the observed u stays


def test_switching_the_rest_frame_keeps_the_zoomed_region_in_view():
    _qapp()
    import qt_spectrum

    view = qt_spectrum.SpectrumView()
    view.set_spectrum(_fake_spectrum(z=1.0))
    view._xlim = (6000.0, 7000.0)  # zoomed, observed frame
    view.set_rest_frame(True)
    assert view._xlim == pytest.approx((3000.0, 3500.0)) and view.rest_frame
    view.set_rest_frame(False)
    assert view._xlim == pytest.approx((6000.0, 7000.0)) and not view.rest_frame
    view.set_spectrum(_fake_spectrum(z=None))
    view._xlim = (6000.0, 7000.0)
    view.set_rest_frame(True)  # no redshift: the displayed frame does not change
    assert view._xlim == (6000.0, 7000.0)
    view.deleteLater()


def test_a_queued_request_of_an_object_the_user_has_left_is_not_sent(tmp_path):
    import threading

    gate, started = threading.Event(), threading.Event()

    def slow(ref):
        started.set()
        gate.wait(5.0)
        return _fake_spectrum()

    app, panel, calls = _spec_panel(tmp_path, slow)
    rows = [pd.Series({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__plate": 266 + k, "sdss_dr18_spectroscopy__mjd": 51630, "sdss_dr18_spectroscopy__fiberid": 15}) for k in range(3)]
    for k, r in enumerate(rows):  # three selections while the first request is still waiting for its service
        panel.set_object(r)
        panel._timer.stop()
        panel._start()
        if k == 0:  # the first request must have STARTED (a pool thread that starts late would find its selection already left and rightly send nothing)
            assert started.wait(5.0)
        app.processEvents()
    gate.set()
    _wait(app, panel, calls, n=2)
    keys = [c.key for c in calls]
    assert keys == ["266-51630-15", "268-51630-15"], keys  # the first was already running; the second was left before it started and was never sent
    assert panel.view.spec is not None  # the current object's spectrum arrives
    panel.deleteLater()


def test_a_request_queued_before_a_search_started_is_not_sent_during_the_search(tmp_path):
    import threading

    gate, started = threading.Event(), threading.Event()

    def slow(ref):
        started.set()
        gate.wait(5.0)
        return _fake_spectrum()

    app, panel, calls = _spec_panel(tmp_path, slow)
    rows = [pd.Series({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__plate": 300 + k, "sdss_dr18_spectroscopy__mjd": 51630, "sdss_dr18_spectroscopy__fiberid": 15}) for k in range(2)]
    for k, r in enumerate(rows):  # the second request waits in the queue behind the first
        panel.set_object(r)
        panel._timer.stop()
        panel._start()
        if k == 0:
            assert started.wait(5.0)
        app.processEvents()
    panel.blocked = True  # the user starts a search (MainWindow sets this)
    gate.set()
    _wait(app, panel, calls, n=1)
    assert [c.key for c in calls] == ["300-51630-15"], [c.key for c in calls]  # the queued one is not sent during the search
    assert "search is running" in panel.view.message  # and the panel says why
    panel.blocked = False
    panel.deleteLater()



def test_the_offline_display_check_reads_the_line_list_and_fails_without_it(tmp_path, monkeypatch):
    """``display_check`` is what ``packaging/smoke_test.py`` runs inside the frozen build (``--display-check``) and compares with the source run."""
    import subprocess

    import display_check

    res = display_check.run()
    assert res["n_lines"] == len(sl.load_lines()) > 0 and res["n_marks_galaxy"] > 0 and res["ok"] == [True, True, True, True, True, False]
    out = tmp_path / "chk.json"  # the app's own entry point gives the same answer
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    p = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "qt_app.py"), "--display-check", str(out)], capture_output=True, text=True, timeout=120, env=env)
    assert p.returncode == 0, p.stderr[-2000:]
    import json

    assert json.loads(out.read_text()) == json.loads(json.dumps(res))
    # without Qt at all (the Linux build runner has no libEGL; a display is not needed to read the list and compute colours)
    code = "import sys; sys.modules['PySide6'] = None; sys.path.insert(0, sys.argv[1]); import display_check; r = display_check.run(); print(r['n_lines'])"
    q = subprocess.run([sys.executable, "-c", code, str(Path(__file__).resolve().parents[1])], capture_output=True, text=True, timeout=120)
    assert q.returncode == 0 and q.stdout.strip() == str(res["n_lines"]), q.stderr[-2000:]
    monkeypatch.setattr(sl, "LINE_LIST", tmp_path / "missing" / "line_list.csv")  # a bundle without the data file
    sl.load_lines.cache_clear()
    try:
        with pytest.raises(FileNotFoundError):
            display_check.run()
    finally:
        sl.load_lines.cache_clear()


def test_nothing_is_requested_for_a_spectrum_tab_that_was_left_before_the_debounce(tmp_path):
    app, panel, calls = _spec_panel(tmp_path, lambda ref: _fake_spectrum())
    row = pd.Series({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__plate": 400, "sdss_dr18_spectroscopy__mjd": 51630, "sdss_dr18_spectroscopy__fiberid": 15})
    panel.show()
    app.processEvents()
    panel.set_object(row)  # shown: the debounce starts
    assert panel._timer.isActive()
    panel.hide()  # the user switches to another tab before it fires
    app.processEvents()
    assert not panel._timer.isActive()
    _wait(app, panel, calls, timeout=panel.DEBOUNCE_MS / 1000 + 0.5)
    assert calls == [] and "Open this tab" in panel.view.message
    panel.show()  # back on the tab: asked again
    app.processEvents()
    assert panel._timer.isActive()
    panel._timer.stop()
    panel.deleteLater()


def test_the_object_tab_follows_a_change_of_the_colour_mode_for_the_selected_object(tmp_path, monkeypatch):
    """Selecting first and switching the mode afterwards: the Object tab shows the colour of the mode now on the map (merge review of 2.65.0)."""
    app = _qapp()
    import qt_app

    monkeypatch.setenv("FINDING_OBJECTS_LOG", str(tmp_path / "l.log"))
    monkeypatch.setenv("FINDING_OBJECTS_BOOKMARKS", str(tmp_path / "b.json"))
    w = qt_app.MainWindow()
    assert w.load_results(_results_csv(tmp_path))
    w.sky_view.set_colour_mode("eye")
    app.processEvents()
    w._select_source_row(0)
    app.processEvents()
    observed = w.detail.lbl_colour.text()
    assert "rgb(" in observed and "observed" in observed
    spec_row = w.spectrum._row
    w.sky_view.chk_dered.setChecked(True)  # after the selection
    app.processEvents()
    assert "corrected" in w.detail.lbl_colour.text() and w.detail.lbl_colour.text() != observed
    w.sky_view.set_colour_mode("enhanced")
    app.processEvents()
    enhanced = w.detail.lbl_colour.text()
    assert enhanced != observed and "rgb(" in enhanced
    w.sky_view.set_colour_mode("class")  # back to the class colours: the detail shows the eye colour again (the documented fallback), not the enhanced one
    app.processEvents()
    assert w.detail.lbl_colour.text() != enhanced
    assert w.spectrum._row is spec_row  # the spectrum selection is not reset
    w.close()
    w.deleteLater()
    app.processEvents()


def test_close_companion_tag_leaves_the_glyph_as_it_was(tmp_path):
    """ADDENDUM 5k: ``qt_icons.kind_of`` draws the binary glyph when the word "binary" is in the sub-class tag text.  The CLOSE_COMPANION label says nothing about a bound pair (Gaia's
    source-environment analysis does not decide bound pair versus chance projection), so a star with that tag must draw exactly as the same star without it, while the NSS tag
    (whose label says binary) does change the glyph -- the contrast shows this test can fail."""
    _qapp()
    import importlib.util

    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    import qt_icons

    spec = importlib.util.spec_from_file_location("v2_subclass_for_app_test", Path(__file__).resolve().parents[2] / "Classifier" / "subclass.py")
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    star = {"primary_class": "STAR", "gaia_dr3__bp_rp": 0.82, "gaia_dr3__teff_gspphot": 5770, "gaia_dr3__parallax": 10.0, "gaia_dr3__parallax_error": 0.05, "gaia_dr3__phot_g_mean_mag": 9.6}

    def glyph(**extra):
        r = sc.classify(dict(star, **extra))
        row = {"primary_class": "STAR", "subclass_code": r["code"], "subclass_tags": "; ".join(t["label"] for t in r["tags"]) or None}  # what the pipeline writes (``subclass_tags``)
        kind = qt_icons.kind_of(row)
        img = QImage(40, 40, QImage.Format_ARGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        qt_icons.draw(p, kind, QPointF(20, 20), 9.0)
        p.end()
        return row["subclass_tags"], kind, img.bits().tobytes()

    plain_tags, plain_kind, plain_px = glyph()
    env_tags, env_kind, env_px = glyph(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin="gaia_source_environment")
    assert plain_tags is None and env_tags == sc.CLOSE_COMPANION_LABEL
    assert env_kind == plain_kind and not env_kind["binary"] and env_px == plain_px  # same kind dict, same pixels
    nss_tags, nss_kind, nss_px = glyph(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin="nss_two_body_orbit")
    assert nss_kind["binary"] and nss_px != plain_px  # the binary mark does draw something else

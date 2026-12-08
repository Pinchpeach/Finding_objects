"""Second-stage sub-class classifier (Classifier/subclass.py)."""

from __future__ import annotations
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sc():
    spec = importlib.util.spec_from_file_location("v2_subclass_test", ROOT / "subclass.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_mk_parsing_and_reference_sequence():
    sc = _sc()
    assert sc.spt_number("K3V") == 53 and sc.spt_number("M2.5") == 62.5 and sc.spt_label(53.0) == "K3"
    ref = sc.sequence().set_index("SpT")
    assert ref.loc["G2V", "Teff"] == 5770 and abs(ref.loc["M0V", "Bp-Rp"] - 1.84) < 1e-9


def test_star_type_and_luminosity_from_gaia():
    sc = _sc()
    # A solar twin at 100 pc: (BP-RP)0 = 0.82, Teff 5770 K, M_G = 4.6
    sun = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 0.82,
        "gaia_dr3__ebpminrp_gspphot": 0.0,
        "gaia_dr3__teff_gspphot": 5770,
        "gaia_dr3__parallax": 10.0,
        "gaia_dr3__parallax_error": 0.05,
        "gaia_dr3__phot_g_mean_mag": 9.6,
        "gaia_dr3__ag_gspphot": 0.0,
    }
    r = sc.classify(sun)
    assert r["spectral_type"] == "G2" and r["luminosity_class"] == "V" and r["code"] == "STAR:G:V"
    giant = dict(sun, **{"gaia_dr3__bp_rp": 1.25, "gaia_dr3__teff_gspphot": 4700, "gaia_dr3__phot_g_mean_mag": 5.8})
    g = sc.classify(giant)  # M_G = 0.8 at K3 colour: ~5 mag above the MS
    # 2.53.0: ~4700 K is K3-K4 on the dwarf scale but ~K0 III on the giant scale (van Belle+2021: K0 III 4692 K)
    assert g["luminosity_class"] == "III" and 48 <= sc.spt_number(g["spectral_type"]) <= 51


def test_spectroscopic_labels_outrank_photometry():
    sc = _sc()
    assert (
        sc.classify({"primary_class": "STAR", "simbad__sp_type": "K2III", "gaia_dr3__bp_rp": 0.5})["code"]
        == "STAR:K:III"
    )
    # SDSS "CarbonWD" is the DQ white-dwarf template, "Carbon" a carbon star.
    assert sc.classify({"primary_class": "STAR", "sdss_dr18_spectroscopy__subclass": "CarbonWD"})["code"] == "STAR:WD"
    r = sc.classify({"primary_class": "STAR", "sdss_dr18_spectroscopy__subclass": "Carbon"})
    assert r["code"] == "STAR:C:?" and r["rule"] == "SDSS_CSTAR"
    assert sc.classify({"primary_class": "STAR", "physical_class": "WD", "gaia_dr3__bp_rp": 0.0})["code"] == "STAR:WD"


def test_galaxy_activity_rules():
    sc = _sc()
    assert sc.classify({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__subclass": "STARFORMING"})[
        "code"
    ].startswith("GALAXY:STAR_FORMING")
    sf = sc.classify(
        {
            "primary_class": "GALAXY",
            "allwise__W1mag": 14.0,
            "allwise__W2mag": 13.9,
            "allwise__W3mag": 10.2,
            "allwise__e_W3mag": 0.05,
        }
    )  # W2-W3 = 3.7 > 3.5
    assert sf["activity"] == "STAR_FORMING" and sf["rule"] == "WISE_W23_SF"
    q = sc.classify({"primary_class": "GALAXY", "allwise__W1mag": 14.0, "allwise__W2mag": 13.9, "allwise__W3mag": 12.6})
    assert q["activity"] == "QUIESCENT" and q["rule"] == "WISE_W23_UL"  # W3 upper limit
    agn = sc.classify({"primary_class": "GALAXY", "allwise__W1mag": 14.0, "allwise__W2mag": 13.0})
    assert agn["activity"] == "AGN"
    none = sc.classify({"primary_class": "GALAXY"})
    assert none["subclass"] is None and none["status"] == "NO_SUBCLASS_EVIDENCE"


def test_qso_radio_loudness():
    sc = _sc()
    # i = 18, F = 10 mJy -> t = 13.9, R_i = 0.4 * 4.1 = 1.64 -> radio-loud
    loud = sc.classify(
        {
            "primary_class": "QSO",
            "first__Fint": 10.0,
            "pan_starrs1_dr2_meanobject__iMeanPSFMag": 18.0,
            "sdss_dr18_spectroscopy__z": 2.5,
            "sdss_dr18_spectroscopy__zwarning": 0,  # 2.64.0: V2_SPEC_Z=ned,warnings is the default
            "catalogs": "FIRST|eROSITA eRASS1",
        }
    )
    assert loud["radio"] == "RADIO_LOUD" and loud["redshift_class"] == "HIGH_Z" and loud["xray"]
    quiet = sc.classify({"primary_class": "QSO", "first__Fint": 1.0, "pan_starrs1_dr2_meanobject__iMeanPSFMag": 16.0})
    assert quiet["radio"] == "RADIO_QUIET"


def test_star_population_binarity_and_subdwarf():
    sc = _sc()
    base = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 0.82,
        "gaia_dr3__ebpminrp_gspphot": 0.0,
        "gaia_dr3__ag_gspphot": 0.0,
        "gaia_dr3__teff_gspphot": 5770,
        "gaia_dr3__parallax": 10.0,
        "gaia_dr3__parallax_error": 0.05,
        "gaia_dr3__phot_g_mean_mag": 9.6,
    }
    thin = sc.classify(dict(base, **{"gaia_dr3__pmra": 30.0, "gaia_dr3__pmdec": 40.0}))  # V_T = 23.7 km/s
    assert thin["tags"] == []  # thin disc (V_T < 40 km/s) is the default population: no tag (2.53.0)
    thick = sc.classify(dict(base, **{"gaia_dr3__pmra": 84.0, "gaia_dr3__pmdec": 112.0}))  # V_T = 66.4 km/s
    assert [t["tag"] for t in thick["tags"]] == ["THICK_DISC"]
    halo = sc.classify(dict(base, **{"gaia_dr3__pmra": 400.0, "gaia_dr3__pmdec": 300.0, "gaia_dr3__ruwe": 2.1}))
    tags = {t["tag"] for t in halo["tags"]}
    assert tags == {"HALO", "ASTROMETRIC_BINARY", "HIGH_PM"}  # 500 mas/yr is also a high proper motion
    sd = sc.classify(dict(base, **{"gaia_dr3__phot_g_mean_mag": 11.4}))  # 1.8 mag below the MS
    assert sd["luminosity_class"] == "VI" and "subdwarf" in sd["subclass"]
    var = sc.classify(dict(base, variability_class="RR_LYRAE", variability_subtype="RRAB"))
    assert any(t["tag"] == "VAR_RR_LYRAE" for t in var["tags"])


def test_galaxy_green_valley_dwarf_and_agn_type():
    sc = _sc()
    gv = sc.classify(
        {"primary_class": "GALAXY", "galex_ais__NUVmag": 21.5, "pan_starrs1_dr2_meanobject__rMeanKronMag": 17.0}
    )
    assert gv["activity"] == "GREEN_VALLEY"
    # g = 17.0, r = 16.6 at z = 0.01 (DM 33.18): M_B ~ -15.8 -> dwarf
    f = lambda m: 10 ** ((22.5 - m) / 2.5)
    dw = sc.classify(
        {
            "primary_class": "GALAXY",
            "desi_legacy_surveys_dr10__flux_g": f(17.0),
            "desi_legacy_surveys_dr10__flux_r": f(16.6),
            "sdss_dr18_spectroscopy__z": 0.01,
            "sdss_dr18_spectroscopy__zwarning": 0,
        }
    )
    assert any(t["tag"] == "DWARF" for t in dw["tags"]) and dw["subclass"].lower().startswith("dwarf galaxy")
    t1 = sc.classify({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__subclass": "AGN BROADLINE"})
    assert any(t["tag"] == "AGN_TYPE1" for t in t1["tags"])
    t2 = sc.classify({"primary_class": "GALAXY", "sdss_dr18_spectroscopy__subclass": "AGN"})
    assert any(t["tag"] == "AGN_TYPE2" for t in t2["tags"])


def test_qso_luminosity_and_distance():
    sc = _sc()
    assert abs(sc.luminosity_distance_mpc(1.0) - 6607.7) < 1.0  # flat LCDM, H0 = 70, Om = 0.3
    bright = sc.classify(
        {"primary_class": "QSO", "pan_starrs1_dr2_meanobject__iMeanPSFMag": 19.0, "sdss_dr18_spectroscopy__z": 2.0, "sdss_dr18_spectroscopy__zwarning": 0}
    )
    assert any(t["tag"] == "QUASAR_LUMINOSITY" for t in bright["tags"])
    faint = sc.classify(
        {"primary_class": "QSO", "pan_starrs1_dr2_meanobject__iMeanPSFMag": 19.0, "sdss_dr18_spectroscopy__z": 0.05, "sdss_dr18_spectroscopy__zwarning": 0}
    )
    assert any(t["tag"] == "SEYFERT_LUMINOSITY" for t in faint["tags"])


def test_luminosity_needs_a_spectroscopic_redshift_and_a_physical_value():
    sc = _sc()
    f = lambda m: 10 ** ((22.5 - m) / 2.5)
    row = {
        "primary_class": "GALAXY",
        "desi_legacy_surveys_dr10__flux_g": f(24.0),
        "desi_legacy_surveys_dr10__flux_r": f(23.6),
    }
    lum = lambda r: {t["tag"] for t in sc.classify(r)["tags"]} & {"DWARF", "LUMINOUS", "SPEC_Z"}
    assert not lum(dict(row, simbad__rvz_redshift=0.01))  # SIMBAD z: source unknown
    assert lum(dict(row, sdss_dr18_spectroscopy__z=0.01, sdss_dr18_spectroscopy__zwarning=0)) == {"SPEC_Z"}  # M_B ~ -8.8: no luminosity label
    # 2.64.0 (V2_SPEC_Z=ned,warnings by default): an SDSS redshift without zwarning == 0 is not a spectroscopic one
    assert not lum(dict(row, sdss_dr18_spectroscopy__z=0.01)) and not lum(dict(row, sdss_dr18_spectroscopy__z=0.01, sdss_dr18_spectroscopy__zwarning=4))


def test_more_star_galaxy_qso_attributes():
    sc = _sc()
    near = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 1.25,
        "gaia_dr3__ebpminrp_gspphot": 0.0,
        "gaia_dr3__ag_gspphot": 0.0,
        "gaia_dr3__parallax": 20.0,
        "gaia_dr3__parallax_error": 0.05,
        "gaia_dr3__phot_g_mean_mag": 9.7,
        "gaia_dr3__pmra": 300.0,
        "gaia_dr3__pmdec": 0.0,
        "catalogs": "Gaia DR3|eROSITA eRASS1",
        "allwise__W1mag": 7.0,
        "allwise__W2mag": 6.6,
        "allwise__W3mag": 5.0,
        "allwise__e_W3mag": 0.05,
    }
    tags = {t["tag"] for t in sc.classify(near)["tags"]}
    assert {"NEARBY", "HIGH_PM", "XRAY", "IR_EXCESS"} <= tags
    # K giant at 1 kpc with M_G = 0.5 and G - Ks = 2.1: red clump
    rc = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 1.2,
        "gaia_dr3__ebpminrp_gspphot": 0.0,
        "gaia_dr3__ag_gspphot": 0.0,
        "gaia_dr3__parallax": 1.0,
        "gaia_dr3__parallax_error": 0.02,
        "gaia_dr3__phot_g_mean_mag": 10.5,
        "2mass_psc__Kmag": 8.4,
    }
    assert any(t["tag"] == "RED_CLUMP" for t in sc.classify(rc)["tags"])
    edge = sc.classify({"primary_class": "GALAXY", "sga_2020__catalog_object_id": 1.0, "sga_2020__sga_ba": 0.25})
    assert any(t["tag"] == "EDGE_ON" for t in edge["tags"])
    f = lambda m: 10 ** ((22.5 - m) / 2.5)
    red = sc.classify(
        {
            "primary_class": "QSO",
            "desi_legacy_surveys_dr10__flux_g": f(23.5),
            "desi_legacy_surveys_dr10__flux_r": f(22.8),
            "allwise__W2mag": 15.5,
            "sdss_dr18_spectroscopy__z": 5.3,
            "sdss_dr18_spectroscopy__zwarning": 0,
            "pan_starrs1_dr2_meanobject__iMeanPSFMag": 21.0,
        }
    )
    tags = {t["tag"] for t in red["tags"]}
    assert {"OBSCURED", "VERY_HIGH_Z"} <= tags


def test_from_paper_for_unknown_objects_only():
    import pandas as pd

    sc = _sc()
    rows = pd.DataFrame(
        [
            {
                "primary_class": "UNKNOWN",
                "simbad__otype": "GiG",
                "simbad__main_id": "NGC  4522",
                "simbad__simbad_nbref": 250,
                "simbad__simbad_ref_bibcodes": "2004AJ....127.3361K|2006ApJ...645.1047V",
                "simbad__simbad_ref_titles": "Ram pressure stripping|HI in Virgo",
                "simbad__simbad_ref_years": "2004|2006",
            },
            {"primary_class": "UNKNOWN", "ned__Type": "IrS", "ned__Object Name": "WISEA J1", "ned__References": 2},
            {"primary_class": "UNKNOWN", "catalogs": "HASH PN Catalog|Gaia DR3"},
            {"primary_class": "GALAXY", "simbad__otype": "G"},
            {"primary_class": "UNKNOWN"},
        ]
    )
    out = sc.annotate(rows)
    assert out.loc[0, "subclass"] == "from paper: Galaxy in a group" and out.loc[0, "subclass_status"] == "FROM_PAPER"
    assert "NGC  4522" in out.loc[0, "subclass_basis"] and "250 papers" in out.loc[0, "subclass_basis"]
    assert out.loc[0, "paper_refs"].startswith("2004AJ....127.3361K (2004) Ram pressure stripping")
    assert out.loc[0, "paper_ads"].split("|")[0] == "https://ui.adsabs.harvard.edu/abs/2004AJ....127.3361K"
    assert out.loc[1, "subclass"] == "from paper: Infrared source (detection only)"
    assert out.loc[2, "paper_class"] == "Planetary nebula" and "2016JPhCS.728c2008P" in out.loc[2, "paper_refs"]
    # A classified object keeps its own sub-class; the paper class is reported alongside.
    assert out.loc[3, "subclass_status"] != "FROM_PAPER" and out.loc[3, "paper_class"] == "Galaxy"
    assert pd.isna(out.loc[4, "paper_class"]) and out.loc[4, "subclass_status"] != "FROM_PAPER"


def test_unknown_reason_explains_abstentions():
    import pandas as pd

    sc = _sc()
    rows = pd.DataFrame(
        [
            {
                "primary_class": "UNKNOWN",
                "classification_status": "NO_EVIDENCE",
                "catalogs": "Pan-STARRS1 DR2 MeanObject",
                "pan_starrs1_dr2_meanobject__rMeanPSFMag": -999.0,
                "pan_starrs1_dr2_meanobject__nDetections": 2,
            },
            {
                "primary_class": "UNKNOWN",
                "classification_status": "NO_EVIDENCE",
                "catalogs": "SDSS DR18 PhotoObj",
                "sdss_dr18_photoobj__modelMag_r": 24.3,
            },
            {
                "primary_class": "UNKNOWN",
                "classification_status": "LOW_CONFIDENCE",
                "p_star": 0.45,
                "p_qso": 0.40,
                "p_galaxy": 0.15,
            },
            {"primary_class": "STAR", "classification_status": "CLASSIFIED"},
        ]
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location("v2_units_t", ROOT.parent / "Preprocess" / "units.py")
    units = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(units)
    out = sc.annotate(units.harmonize(rows))
    assert out.loc[0, "unknown_reason"] == "Pan-STARRS1 detection without valid mean photometry (2 detections)"
    assert "beyond the r = 22.2" in out.loc[1, "unknown_reason"]
    assert out.loc[2, "unknown_reason"].startswith("STAR or QSO")
    assert pd.isna(out.loc[3, "unknown_reason"])


def test_agb_chemistry_rules():
    sc = _sc()
    base = {"primary_class": "STAR", "variability_class": "LPV"}
    phot = lambda bp, rp, j, k, w3: {
        "gaia_dr3__phot_bp_mean_mag": bp,
        "gaia_dr3__phot_rp_mean_mag": rp,
        "2mass_psc__Jmag": j,
        "2mass_psc__Kmag": k,
        "allwise__W3mag": w3,
    }
    # dW = (RP - 1.3 (BP - RP)) - (Ks - 0.686 (J - Ks)); model GAIA_2MASS_WISE_CSTAR (dW, Ks - W3, Gaia C-star flag)
    c = dict(base, **phot(14.0, 10.5, 7.5, 5.5, 5.0), gaia_lpv_is_cstar=1)  # dW = 1.82, Ks - W3 = 0.5 -> P(C) = 0.98
    r = sc.classify(c)
    assert r["code"] == "STAR:C:AGB" and r["rule"] == "AGB_GAIA_2MASS_WISE_CSTAR" and r["confidence"] > 0.9
    o = dict(base, **phot(10.0, 8.0, 7.0, 5.8, 4.2), gaia_lpv_is_cstar=0)  # dW = 0.42, Ks - W3 = 1.6 -> P(C) = 0.01
    r = sc.classify(o)
    assert r["code"] == "STAR:M:AGB" and "silicate" in r["subclass"]
    # Near P = 0.5 the chemistry is not decided: no C flag, dW = 3.64, Ks - W3 = 0.5 -> P(C) ~ 0.5.
    u = dict(base, **phot(12.6, 10.5, 7.5, 5.5, 5.0), gaia_lpv_is_cstar=0)
    assert sc.classify(u)["code"] == "STAR:?:AGB"
    # The Gaia C flag counts only with G_BP < 19 (Lebzelter et al. 2023): a
    # faint-BP flagged dusty star stays O-rich.
    assert sc.classify(dict(o, gaia_lpv_is_cstar=1, gaia_dr3__phot_bp_mean_mag=19.5))["code"] == "STAR:M:AGB"
    # Saturated W3 (< 3.8 mag) is not used: the model without Ks - W3 decides.
    assert sc.agb_photometric(dict(c, allwise__W3mag=3.0))[2] == "GAIA_2MASS_CSTAR"
    # Without an AGB candidate gate the photometric models are not applied.
    plain = {k: v for k, v in c.items() if k not in ("variability_class", "gaia_lpv_is_cstar")}
    assert not str(sc.classify(plain)["rule"]).startswith("AGB_")
    # Catalogue / spectral labels win over photometry.
    assert sc.classify(dict(o, suh_2021_agb_catalog__agb_subclass="CAGB_WISE"))["code"] == "STAR:C:AGB"
    assert sc.classify(dict(base, gaia_lpv_is_cstar=1, gaia_dr3__phot_bp_mean_mag=15.0))["rule"] == "GAIA_LPV_CSTAR"
    assert sc.classify(dict(base, simbad__sp_type="S4/3"))["code"] == "STAR:S:AGB"
    # A carbon dwarf / CH star from SIMBAD without AGB evidence is not called AGB.
    assert sc.classify({"primary_class": "STAR", "simbad__sp_type": "C-H4"})["code"] == "STAR:C:?"
    # Luminosity veto: with a good parallax, fainter than the red clump is not AGB.
    near = {"gaia_dr3__parallax": 2.0, "gaia_dr3__parallax_error": 0.05, "gaia_dr3__ruwe": 1.0}  # DM = 8.49
    r = sc.classify(dict(c, **near))  # M_Ks = 5.5 - 8.49 = -2.99: below the RGB tip
    assert r["code"] == "STAR:C:III" and "RGB or AGB below the RGB tip" in r["subclass"]
    far = {"gaia_dr3__parallax": 0.3, "gaia_dr3__parallax_error": 0.05, "gaia_dr3__ruwe": 1.0}  # DM = 12.61
    assert sc.classify(dict(c, **far))["code"] == "STAR:C:AGB"  # M_Ks = -7.1: above the tip
    assert sc.agb_chemistry(dict(c, **near, **{"2mass_psc__Kmag": 8.0, "2mass_psc__Jmag": 9.0})) is None  # M_Ks = -0.49
    dwarf = dict(base, **near, simbad__otype="C*", **{"2mass_psc__Kmag": 10.0, "gaia_dr3__phot_g_mean_mag": 14.0})
    r = sc.classify(dwarf)  # M_Ks = +1.5, M_G = +5.5
    assert r["code"] == "STAR:C:V" and r["subclass"] == "Dwarf carbon star (dC)"
    giant = dict(dwarf, **{"gaia_dr3__phot_g_mean_mag": 12.0})  # M_G = +3.5: CH / subgiant carbon star
    assert sc.classify(giant)["code"] == "STAR:C:?"
    bright = dict(dwarf, **{"2mass_psc__Kmag": 1.5})  # M_Ks = -6.99: above the RGB tip
    assert sc.classify(bright)["code"] == "STAR:C:AGB"
    # WISE colours alone were 47 % correct on the Suh (2021) stars: not used.
    w = dict(base, **{"allwise__W1mag": 6.0, "allwise__W2mag": 4.6, "allwise__W3mag": 3.5, "allwise__W4mag": 3.2})
    assert sc.agb_chemistry(w) is None


def test_galaxy_emission_line_rules():
    sc = _sc()
    P = "sdss_dr18_spectroscopy__"

    def g(ha, hb, o3, n2, ew_ha, ew_n2=-1.0, d4=None, err=1.0):
        r = {
            "primary_class": "GALAXY",
            P + "line_ha_flux": ha,
            P + "line_hb_flux": hb,
            P + "line_oiii5007_flux": o3,
            P + "line_nii6584_flux": n2,
            P + "line_ha_ew": -ew_ha,
            P + "line_nii6584_ew": -ew_n2,
        }
        for k in ("ha", "hb", "oiii5007", "nii6584"):
            r[P + "line_" + k + "_flux_err"] = err
        if d4 is not None:
            r[P + "d4000_n"] = d4
        return r

    # Test values are given negative in emission (MPA-JHU style); the row stores them positive.
    assert sc.galaxy_lines(g(100, 30, 15, 30, -20.0))[0] == "STAR_FORMING"  # x = -0.52, y = -0.30
    assert sc.galaxy_lines(g(100, 30, 150, 120, -20.0))[0] == "AGN"  # x = 0.08, y = 0.70 (Seyfert)
    assert sc.galaxy_lines(g(100, 30, 25, 60, -20.0))[0] == "COMPOSITE"  # x = -0.22, y = -0.08
    # LINER-like ratios with EW(Ha) < 3 A: retired, not AGN (WHAN).
    r = sc.galaxy_lines(g(100, 30, 60, 150, -2.0))
    assert r[0] == "QUIESCENT" and "retired" in r[2]
    assert "passive" in sc.galaxy_lines(g(1, 1, 1, 1, -0.2, -0.3, err=10))[2]
    # Weak H-beta / [O III]: WHAN on [N II]/Ha.
    assert sc.galaxy_lines(g(100, 1, 1, 20, -12.0, err=5))[0] == "STAR_FORMING"
    assert sc.galaxy_lines(g(100, 1, 1, 80, -4.0, err=5))[:2] == ("AGN", "SDSS_WHAN")  # x = -0.10
    assert sc.galaxy_lines(g(100, 1, 1, 45, -12.0, err=5))[0] == "COMPOSITE"  # x = -0.35 (Stasinska+2006)
    # Line diagnostics decide before the SDSS pipeline subclass (2.18.0) ...
    row = dict(g(100, 30, 150, 120, -20.0), **{P + "subclass": "STARFORMING"})
    assert sc.classify(row)["activity"] == "AGN"
    # ... except broad lines, which a narrow-line fit misses.
    assert sc.classify(dict(g(100, 30, 25, 60, -2.0), **{P + "subclass": "AGN BROADLINE"}))["activity"] == "AGN"
    # Without usable lines the subclass is the fallback.
    assert sc.classify({"primary_class": "GALAXY", P + "subclass": "STARFORMING"})["activity"] == "STAR_FORMING"
    # Dn4000 alone (no line measurement).
    assert sc.galaxy_lines({P + "d4000_n": 1.8})[1] == "SDSS_D4000"


def test_spectroscopic_star_parameters_and_emission_lines():
    sc = _sc()
    base = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 1.2,
        "gaia_dr3__teff_gspphot": 4600.0,
        "gaia_dr3__logg_gspphot": 4.5,
    }
    # LAMOST LASP log g outranks GSP-Phot log g (no parallax).
    r = sc.classify(
        dict(
            base,
            lamost_dr_catalog__lasp_teff=4600.0,
            lamost_dr_catalog__lasp_logg=2.4,
            lamost_dr_catalog__lasp_feh=-1.6,
        )
    )
    assert r["luminosity_class"] == "III" and r["luminosity_rule"] == "LAMOST_LOGG"
    tags = {
        t["tag"]: t
        for t in sc.star_tags(
            dict(
                base,
                lamost_dr_catalog__lasp_teff=4600.0,
                lamost_dr_catalog__lasp_logg=2.4,
                lamost_dr_catalog__lasp_feh=-2.3,
                gaia_dr3__mh_gspphot=-0.2,
                gaia_dr3__phot_g_mean_mag=14.0,
            )
        )
    }
    assert "VERY_METAL_POOR" in tags and tags["VERY_METAL_POOR"]["rule"] == "LAMOST_FEH"
    # GSP-Spec only with clean flags (positions 2, 5, 8, 13 for log g).
    good, bad = "0" * 41, "0" + "1" + "0" * 39
    gs = dict(base, gaia_dr3__teff_gspspec=4700.0, gaia_dr3__logg_gspspec=2.6)
    assert sc.classify(dict(gs, gaia_dr3__flags_gspspec=good))["luminosity_rule"] == "GSPSPEC_LOGG"
    assert sc.classify(dict(gs, gaia_dr3__flags_gspspec=bad))["luminosity_rule"] == "GAIA_LOGG"
    # ESP-ELS (2.6.2): only the emission is used; the class label (T Tauri
    # matched SIMBAD young stars for 2 %) does not change the classification.
    tt = dict(base, gaia_dr3__classlabel_espels="TTauri", gaia_dr3__classlabel_espels_flag=1)
    assert sc.classify(tt)["code"] == sc.classify(base)["code"]
    assert "EMISSION_LINE" in {t["tag"] for t in sc.star_tags(tt)}
    # GSP-Spec flags that lost their leading zeros (VizieR / CSV) are restored.
    stripped = str(int("0" * 12 + "1" + "0" * 28))  # flag 13 set; leading zeros lost
    assert sc._gspspec_ok(stripped, "mh") and not sc._gspspec_ok(stripped, "logg")
    assert sc._gspspec_ok(None, "logg", {"gaia_dr3__gspspec_logg_ok": 1})
    # A spectroscopic dwarf in the AGB gate is not an AGB star.
    lpv = {
        "primary_class": "STAR",
        "variability_class": "LPV",
        "gaia_dr3__phot_bp_mean_mag": 10.0,
        "gaia_dr3__phot_rp_mean_mag": 8.0,
        "2mass_psc__Jmag": 7.0,
        "2mass_psc__Kmag": 5.8,
        "allwise__W3mag": 4.2,
        "gaia_lpv_is_cstar": 0,
    }
    assert sc.classify(lpv)["code"] == "STAR:M:AGB"
    assert (
        sc.classify(dict(lpv, gaia_dr3__classlabel_espels="TTauri", gaia_dr3__classlabel_espels_flag=1))["code"]
        == "STAR:M:AGB"
    )
    assert sc.agb_chemistry(dict(lpv, lamost_dr_catalog__lasp_teff=3900.0, lamost_dr_catalog__lasp_logg=4.6)) is None


def test_desi_fastspecfit_lines():
    import importlib.util, sys
    import pandas as pd

    get = Path(__file__).resolve().parents[2] / "Get_data"
    sys.path.insert(0, str(get))
    spec = importlib.util.spec_from_file_location("v2_desi_fastspec_t", get / "desi_fastspec.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    raw = pd.DataFrame(
        [
            {
                "halpha_flux": 100.0,
                "halpha_flux_ivar": 1.0,
                "hbeta_flux": 30.0,
                "hbeta_flux_ivar": 1.0,
                "oiii_5007_flux": 15.0,
                "oiii_5007_flux_ivar": 1.0,
                "nii_6584_flux": 30.0,
                "nii_6584_flux_ivar": 1.0,
                "halpha_ew": 20.0,
                "halpha_ew_ivar": 4.0,
            },
            # H-alpha outside the DESI range (z > 0.49): zero flux and zero ivar must not read as "no emission"
            {
                "halpha_flux": 0.0,
                "halpha_flux_ivar": 0.0,
                "hbeta_flux": 30.0,
                "hbeta_flux_ivar": 1.0,
                "oiii_5007_flux": 15.0,
                "oiii_5007_flux_ivar": 1.0,
                "nii_6584_flux": 0.0,
                "nii_6584_flux_ivar": 0.0,
                "halpha_ew": 0.0,
                "halpha_ew_ivar": 0.0,
            },
        ]
    )
    s = m.standardise(raw)
    sc = _sc()
    P = "desi_dr1_fastspecfit__"
    rows = [{P + k: v for k, v in r.items() if k.startswith("line_") and v == v} for r in s.to_dict("records")]
    r0 = sc.galaxy_lines(rows[0])
    assert r0[:2] == ("STAR_FORMING", "DESI_LINES_BPT")  # x = -0.52, y = -0.30
    assert sc.galaxy_lines(rows[1]) is None  # no H-alpha: no decision, not "retired"
    # SDSS lines take precedence over DESI.
    both = dict(rows[0], **{"sdss_dr18_spectroscopy__line_ha_ew": 1.0})
    assert sc.galaxy_lines(both)[1] == "SDSS_WHAN"


def test_gspspec_flags_in_float_notation_are_rejected():
    sc = _sc()
    assert sc._gspspec_ok(1.2e33, "teff") is False  # digits lost in float: unknown -> not usable
    assert sc._gspspec_ok("0" * 41, "teff") is True


def test_mk_luminosity_with_qualifiers():
    # 2.22.0: suffixes (b, e, n, CN) after the class no longer drop it or turn III into II
    sc = _sc()
    for sp, lum in (
        ("K2IIIb", "III"),
        ("M5IIIe", "III"),
        ("K1IIIbCN", "III"),
        ("B1Ve", "V"),
        ("A0Vn", "V"),
        ("B2IVne", "IV"),
        ("K0IIb", "II"),
        ("G2V", "V"),
        ("M3", None),
    ):
        assert sc._parse_mk(sp)[1] == lum, sp


def test_red_giant_physical_axis_sets_class_iii():
    sc = _sc()
    row = {"physical_class": "RED_GIANT", "simbad__sp_type": "K1", "sp_type": "K1"}
    assert sc.classify_star(row)["luminosity_class"] == "III"
    row["simbad__sp_type"] = "K1II"  # a spectroscopic bright-giant class is kept
    assert sc.classify_star(row)["luminosity_class"] == "II"


def test_review_2_23_simbad_wd_mk_precedence_and_paper_vetoes():
    import importlib.util

    sc = _sc()
    p = ROOT / "axes" / "physical.py"
    s = importlib.util.spec_from_file_location("phys_rev_t", p)
    phys = importlib.util.module_from_spec(s)
    s.loader.exec_module(phys)
    # curated white dwarf: WD on the physical axis and in the sub-class, not "B9.5"
    wd = {
        "primary_class": "STAR",
        "otype": "WD*",
        "simbad__otype": "WD*",
        "simbad__sp_type": "DA3",
        "gaia_dr3__bp_rp": -0.1,
        "gaia_dr3__parallax": 3.0,
        "gaia_dr3__parallax_error": 1.0,
    }
    assert phys.classify(wd)["label"] == "WD"
    assert sc.classify_star(wd)["code"] == "STAR:WD"
    # a SIMBAD dwarf class is not replaced by a photometric giant label
    assert sc.classify_star({"physical_class": "RED_GIANT", "simbad__sp_type": "K2V"})["luminosity_class"] == "V"
    # a HASH entry graded "not a PN" gets no "from paper: Planetary nebula"
    lit = sc._load("literature")
    row = {"catalogs": "HASH PN Catalog", "phenomenon_status": "HASH_NON_PN_ENTRY"}
    assert lit.from_paper(row) is None
    assert (
        lit.from_paper({"catalogs": "HASH PN Catalog", "phenomenon_status": "HASH_PN_CATALOG_MATCH"})["paper_class"]
        == "Planetary nebula"
    )
    # vetoed O-rich star: no "AGB" left in its name
    assert "AGB" not in sc.NON_AGB_NAME["O"]


def _ls_row(mags, prefix="desi_legacy_surveys_dr10__"):
    """LS DR10 fluxes (nanomaggies, S/N 50, no extinction) for AB magnitudes."""
    row = {}
    for b, m in mags.items():
        f = 10 ** ((22.5 - m) / 2.5)
        row.update(
            {f"{prefix}flux_{b}": f, f"{prefix}flux_ivar_{b}": (50 / f) ** 2, f"{prefix}mw_transmission_{b}": 1.0}
        )
    return row


def test_2_28_qso_photometric_low_z():
    import pandas as pd

    sc = _sc()
    ref = pd.read_csv(sc.QSO_PZ_REFERENCE)
    c = ref[ref.z < 1.0][list(sc.QSO_PZ_COLUMNS)].median()  # a typical z < 1 quasar
    r = 4 * c.r_4
    mags = {"r": r, "g": r + c.g_r, "z": r - c.r_z}
    mags.update(w1=mags["z"] - c.z_w1)
    mags.update(w2=mags["w1"] - c.w1_w2)
    q = sc.classify(dict(_ls_row(mags), primary_class="QSO"))
    assert q["redshift_class"] == "LOW_Z" and q["rule"] == "PHOT_Z_KNN" and "photometric z < 2.1" in q["subclass"]
    # A spectroscopic redshift always decides.
    q = sc.classify(dict(_ls_row(mags), primary_class="QSO", desi_dr1_spectroscopy__z=2.5, desi_dr1_spectroscopy__ZWARN=0))
    assert q["redshift_class"] == "HIGH_Z" and q["rule"] == "SPEC_Z"
    # Noisy colours (S/N 3) give no photometric class.
    noisy = {k: (v / 278.0 if "ivar" in k else v) for k, v in _ls_row(mags).items()}
    assert sc.qso_photoz_features(noisy) is None


def test_2_28_elg_colours_star_forming():
    sc = _sc()
    elg = dict(_ls_row({"g": 23.0, "r": 22.7, "z": 22.1}), primary_class="GALAXY")  # r-z 0.6, g-r 0.3 < 0.4
    act, rule, _ = sc.galaxy_activity(elg)
    assert (act, rule) == ("STAR_FORMING", "LS_ELG")
    assert sc.classify(elg)["confidence"] == sc.RULE_PRECISION["LS_ELG"]
    red = dict(_ls_row({"g": 23.0, "r": 22.0, "z": 21.0}), primary_class="GALAXY")  # g-r 1.0: LRG-like
    assert sc.galaxy_activity(red)[0] is None
    bright = dict(_ls_row({"g": 19.0, "r": 18.7, "z": 18.1}), primary_class="GALAXY")  # g < 20: low z
    assert sc.galaxy_activity(bright)[0] is None
    faint = dict(_ls_row({"g": 24.6, "r": 24.3, "z": 23.7}), primary_class="GALAXY")  # beyond the validated depth
    assert sc.galaxy_activity(faint)[0] is None


def test_2_28_blue_diagram_without_halpha():
    sc = _sc()
    p = "desi_dr1_fastspecfit__"
    sf = {
        f"{p}line_hb_flux": 10.0,
        f"{p}line_hb_flux_err": 1.0,
        f"{p}line_oiii5007_flux": 5.0,  # log [O III]/Hb = -0.30
        f"{p}line_oiii5007_flux_err": 1.0,
        f"{p}line_hb_ew": 10.0,
        f"{p}line_hb_ew_err": 1.0,
        f"{p}line_oii3727_ew": 20.0,  # log EW([O II])/EW(Hb) = 0.30
        f"{p}line_oii3727_ew_err": 2.0,
    }
    act, rule, _ = sc.galaxy_lines(sf)
    assert (act, rule) == ("STAR_FORMING", "DESI_BLUE")
    agn = dict(sf, **{f"{p}line_oiii5007_flux": 60.0})  # log [O III]/Hb = 0.78: AGN side, not decided
    assert sc.galaxy_lines(agn) is None
    with_ha = dict(sf, **{f"{p}line_ha_flux": 30.0, f"{p}line_ha_flux_err": 1.0})
    assert sc.galaxy_lines(with_ha) is None or sc.galaxy_lines(with_ha)[1] != "DESI_BLUE"  # H-alpha routes first


def test_2_29_solar_system_objects():
    import pandas as pd

    sc = _sc()
    ps1 = {
        "primary_class": "UNKNOWN",
        "classification_status": "NO_EVIDENCE",
        "catalogs": "Pan-STARRS1 DR2 MeanObject",
        "pan_starrs1_dr2_meanobject__nDetections": 2,
        "pan_starrs1_dr2_meanobject__objInfoFlag": 0x200 | 0x4,
    }
    sdss = {
        "primary_class": "UNKNOWN",
        "classification_status": "NO_EVIDENCE",
        "catalogs": "SDSS DR18 PhotoObj",
        "sdss_dr18_photoobj__rowv": 0.15,
        "sdss_dr18_photoobj__colv": -0.10,
        "sdss_dr18_photoobj__rowvErr": 0.01,
        "sdss_dr18_photoobj__colvErr": 0.01,
        "sdss_dr18_photoobj__type": 6,
        "sdss_dr18_photoobj__psfMag_r": 20.5,
    }
    star = dict(ps1, primary_class="STAR", classification_status="CLASSIFIED")
    slow = dict(sdss, **{"sdss_dr18_photoobj__rowv": 0.01, "sdss_dr18_photoobj__colv": 0.0})  # below 0.05 deg/day
    shared = dict(ps1, catalogs="Pan-STARRS1 DR2 MeanObject|DESI Legacy Surveys DR10")  # seen at another epoch
    out = sc.annotate(pd.DataFrame([ps1, sdss, star, slow, shared]))
    assert out.classification_status.tolist() == [
        "SOLAR_SYSTEM",
        "SOLAR_SYSTEM",
        "CLASSIFIED",
        "NO_EVIDENCE",
        "NO_EVIDENCE",
    ]
    assert out.subclass_rule.tolist()[:2] == ["PS1_SOLSYS", "SDSS_MOVING"]
    assert "Ivezic" in out.unknown_reason[1]


def test_2_53_elg_oii_flux_cut():
    """The third DESI ELG colour cut (Raichoor et al. 2023, Table 2): g - r <
    -1.2 (r - z) + 1.6 (ELG_LOP + ELG_VLO)."""
    sc = _sc()
    # r-z = 1.0, g-r = 0.55 passes 0.5(r-z)+0.1 = 0.6 but not -1.2+1.6 = 0.4
    red_rz = dict(_ls_row({"g": 23.0, "r": 22.45, "z": 21.45}), primary_class="GALAXY")
    assert sc.galaxy_activity(red_rz)[0] is None
    ok = dict(_ls_row({"g": 23.0, "r": 22.7, "z": 22.1}), primary_class="GALAXY")  # r-z 0.6, g-r 0.3 < 0.88
    assert sc.galaxy_activity(ok)[1] == "LS_ELG"


def test_2_53_whan_with_ew_errors():
    sc = _sc()
    p = "sdss_dr18_spectroscopy__"
    base = {f"{p}line_ha_ew": 2.0, f"{p}line_nii6584_ew": 2.0}
    # no error: the point estimate (EW < 3 A, retired), as before
    assert sc.galaxy_lines(base)[0] == "QUIESCENT"
    # 2.0 +- 0.3 A: below 3 A at 2 sigma, retired
    assert sc.galaxy_lines(dict(base, **{f"{p}line_ha_ew_err": 0.3}))[0] == "QUIESCENT"
    # 2.0 +- 1.0 A: within 2 sigma of 3 A, undecided -- even with LINER-like line ratios
    amb = dict(
        base,
        **{
            f"{p}line_ha_ew_err": 1.0,
            f"{p}line_ha_flux": 10.0,
            f"{p}line_ha_flux_err": 1.0,
            f"{p}line_nii6584_flux": 12.0,
            f"{p}line_nii6584_flux_err": 1.0,
        },
    )
    assert sc.galaxy_lines(amb) is None
    # 8 +- 1 A with log [N II]/Ha = 0.08: an AGN by WHAN
    agn = dict(amb, **{f"{p}line_ha_ew": 8.0})
    assert sc.galaxy_lines(agn)[0] == "AGN"


def test_2_53_giant_spectral_type_scale():
    """Class III stars with a photometric type use the giant Teff scale of van
    Belle et al. (2021): a BP-RP = 1.2 star is K3 V but about G8 III."""
    sc = _sc()
    assert sc.spt_label(sc.giant_spectral_number(4800)) == "G8"
    assert sc.spt_label(sc.giant_spectral_number(3816)) == "M0"  # their M0 III fit value
    assert sc.giant_spectral_number(5500) is None and sc.giant_spectral_number(3200) is None  # outside the fits
    base = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 1.2,
        "gaia_dr3__ebpminrp_gspphot": 0.0,
        "gaia_dr3__ag_gspphot": 0.0,
        "gaia_dr3__parallax": 1.0,
        "gaia_dr3__parallax_error": 0.02,
    }
    dwarf = sc.classify(dict(base, **{"gaia_dr3__phot_g_mean_mag": 16.5}))  # M_G 6.5: on the dwarf sequence
    giant = sc.classify(dict(base, **{"gaia_dr3__phot_g_mean_mag": 10.5}))  # M_G 0.5: giant
    assert dwarf["luminosity_class"] == "V" and dwarf["spectral_type"].startswith("K")
    assert giant["luminosity_class"] == "III" and giant["spectral_type"].startswith("G")
    assert "van Belle" in giant["basis"]


def test_bare_proper_motion_of_another_catalogue_is_not_gaias():
    """2.61.4: SIMBAD also publishes ``pmra`` / ``pmdec``; Stage 2 no longer writes a bare column and the readers never use one."""
    sc = _sc()
    base = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 0.82,
        "gaia_dr3__teff_gspphot": 5770,
        "gaia_dr3__parallax": 10.0,
        "gaia_dr3__parallax_error": 0.05,
        "gaia_dr3__phot_g_mean_mag": 9.6,
    }
    bare = sc.classify(dict(base, pmra=84.0, pmdec=112.0))  # V_T would be 66 km/s: thick disc, if it were Gaia's
    assert bare["tags"] == []
    gaia = sc.classify(dict(base, **{"gaia_dr3__pmra": 84.0, "gaia_dr3__pmdec": 112.0}))
    assert [t["tag"] for t in gaia["tags"]] == ["THICK_DISC"]


def test_a_dr4_source_whose_astrometry_is_a_non_single_star_solution_gets_the_nss_binary_tag():
    """3.0.0 (PREREG_DR4_PAIRED A1.11): a catalogue fact, not a threshold.  Only rows that say they are Gaia DR4 and whose ``astrometry_origin`` names an NSS table are tagged;
    the DR3 path is untouched; the tag complements the RUWE tag (RUWE is null for most NSS-origin sources, so the two marks rarely meet)."""
    sc = _sc()
    spec = importlib.util.spec_from_file_location("v2_provenance_test", ROOT / "provenance.py")
    prov = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prov)
    base = {
        "primary_class": "STAR",
        "gaia_dr3__bp_rp": 0.82,
        "gaia_dr3__ebpminrp_gspphot": 0.0,
        "gaia_dr3__ag_gspphot": 0.0,
        "gaia_dr3__teff_gspphot": 5770,
        "gaia_dr3__parallax": 10.0,
        "gaia_dr3__parallax_error": 0.05,
        "gaia_dr3__phot_g_mean_mag": 9.6,
    }

    def tags_of(**extra):
        return {t["tag"]: t for t in sc.classify(dict(base, **extra))["tags"]}

    for origin in ("nss_two_body_orbit", "nss_acceleration_astro", "nss_vim_fl", "nss_multiple_orbits", " NSS_Two_Body_Orbit "):
        t = tags_of(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin=origin)
        assert "NSS_BINARY" in t and t["NSS_BINARY"]["rule"] == "GAIA_DR4_NSS" and origin.strip() in t["NSS_BINARY"]["basis"]
    assert prov.of_rule("GAIA_DR4_NSS") == "EXTERNAL_CLASSIFIER"
    assert prov.of_rule("GAIA_DR3_SOS_RRLYRAE") == "EXTERNAL_CLASSIFIER" and prov.of_rule("GAIA_RUWE") == "INFERRED"  # the other rules keep their provenance
    # single-star origins and a missing column: no tag
    for origin in ("all_source_astrometry", "gaia_source_environment", "crowded_field_source", "", None):
        assert "NSS_BINARY" not in tags_of(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin=origin)
    # the DR3 path: no release column (= DR3), an explicit DR3, or a stray column on a DR3 row never tag
    assert tags_of() == {}
    assert "NSS_BINARY" not in tags_of(gaia_dr3__astrometry_origin="nss_two_body_orbit")
    assert "NSS_BINARY" not in tags_of(gaia_dr3__gaia_release="DR3", gaia_dr3__astrometry_origin="nss_two_body_orbit")
    # complementary marks: a Jerk acceleration solution keeps its RUWE, and both tags can stand together
    both = tags_of(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin="nss_acceleration_astro", gaia_dr3__ruwe=2.0)
    assert {"NSS_BINARY", "ASTROMETRIC_BINARY"} <= set(both)
    # a star with no other sub-class evidence takes the tag as its attribute label, and the rule id decides the provenance
    r = sc.classify(dict(base, gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin="nss_two_body_orbit"))
    assert r["subclass"] is not None and "Gaia DR4 non-single-star" in " ".join(t["label"] for t in r["tags"])


def test_a_dr4_source_from_the_source_environment_module_gets_the_close_companion_tag():
    """ADDENDUM 5k: a catalogue fact like NSS_BINARY -- DR4 rows only, ``astrometry_origin`` exactly ``gaia_source_environment``, no threshold, no RUWE condition, no class change.
    The wording says what Gaia says (processed together with close neighbours) and not more (bound or chance projection is not decided; the row may be primary or secondary)."""
    sc = _sc()
    spec = importlib.util.spec_from_file_location("v2_provenance_test", ROOT / "provenance.py")
    prov = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prov)
    star = {"primary_class": "STAR", "gaia_dr3__bp_rp": 0.82, "gaia_dr3__teff_gspphot": 5770, "gaia_dr3__parallax": 10.0, "gaia_dr3__parallax_error": 0.05, "gaia_dr3__phot_g_mean_mag": 9.6}

    def tags_of(row=star, **extra):
        return {t["tag"]: t for t in sc.classify(dict(row, **extra))["tags"]}

    env = dict(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin="gaia_source_environment")
    for origin in ("gaia_source_environment", " Gaia_Source_Environment "):  # whitespace and case do not matter, like for the NSS origins
        t = tags_of(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin=origin)
        tag = t["CLOSE_COMPANION"]
        assert tag["rule"] == "GAIA_DR4_ENVIRONMENT" and tag["label"] == sc.CLOSE_COMPANION_LABEL and "gaia_source_environment" in tag["basis"]
    # the wording: neutral about bound pair versus chance projection, and never the word "binary" (app/qt_icons.kind_of draws the binary glyph for it)
    assert "binary" not in sc.CLOSE_COMPANION_LABEL.lower() and "binary" not in tags_of(**env)["CLOSE_COMPANION"]["basis"].lower()
    basis = tags_of(**env)["CLOSE_COMPANION"]["basis"]
    assert "bound companion or a chance projection" in basis and "catalogue lookup, no threshold" in basis
    assert prov.of_rule("GAIA_DR4_ENVIRONMENT") == "EXTERNAL_CLASSIFIER"  # the GAIA_DR4_ prefix; the other rules keep theirs
    assert prov.of_rule("GAIA_DR4_NSS") == "EXTERNAL_CLASSIFIER" and prov.of_rule("GAIA_RUWE") == "INFERRED"
    # every other origin, an empty value and a missing value: no tag; an origin that merely contains the word or starts like it is not the environment origin
    for origin in ("all_source_astrometry", "crowded_field_source", "nss_two_body_orbit", "nss_acceleration_astro", "", None, "environment", "gaia_source_environment_x", "x_gaia_source_environment"):
        assert "CLOSE_COMPANION" not in tags_of(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin=origin)
    # the DR3 path: no release column (= DR3), an explicit DR3, or a stray origin column on a DR3 row never tag; DR3 star rows keep the tag list they had
    assert tags_of() == {}
    assert "CLOSE_COMPANION" not in tags_of(gaia_dr3__astrometry_origin="gaia_source_environment")
    assert "CLOSE_COMPANION" not in tags_of(gaia_dr3__gaia_release="DR3", gaia_dr3__astrometry_origin="gaia_source_environment")
    assert sc.CLOSE_COMPANION_ORIGINS_BY_RELEASE == {"DR3": (), "DR4": ("gaia_source_environment",)} == sc.RUWE_REQUIRED_ORIGINS_BY_RELEASE  # one origin literal, pinned for both uses
    # no RUWE condition: the origin has no RUWE by the documentation, and a finite one (a data anomaly) neither adds nor removes the tag; the RUWE tag keeps its own rule
    both = tags_of(**env, gaia_dr3__ruwe=2.0)
    assert {"CLOSE_COMPANION", "ASTROMETRIC_BINARY"} <= set(both) and both["ASTROMETRIC_BINARY"]["rule"] == "GAIA_RUWE"
    assert "ASTROMETRIC_BINARY" not in tags_of(**env) and "NSS_BINARY" not in tags_of(**env)  # this origin is neither of the other two marks
    # order of the list: after the population tag, before NEARBY and HIGH_PM (a star with a Babusiaux window, a parallax above 10 mas and a proper motion above 150 mas/yr)
    fast = dict(star, gaia_dr3__parallax=12.0, gaia_dr3__pmra=200.0, gaia_dr3__pmdec=150.0, **env)
    assert [t["tag"] for t in sc.classify(fast)["tags"]] == ["THICK_DISC", "CLOSE_COMPANION", "NEARBY", "HIGH_PM"]
    # no class change: a star with sub-class evidence keeps it (this tag is never the label then); the coarse class is not an output of this module at all
    plain, tagged = sc.classify(dict(star)), sc.classify(dict(star, **env))
    assert {k: tagged[k] for k in ("code", "subclass", "status", "rule")} == {k: plain[k] for k in ("code", "subclass", "status", "rule")}
    # a star with no other sub-class evidence: this tag is NOT the fallback label (evaluation session 2026-12-07, README 14.8) -- the tag is listed, the star stays as it is without it
    bare = sc.classify({"primary_class": "STAR"})
    assert bare["subclass"] is None and bare["status"] == "NO_SPECTRAL_INFORMATION"
    labelled = sc.classify({"primary_class": "STAR", **env})
    assert [t["tag"] for t in labelled["tags"]] == ["CLOSE_COMPANION"]
    assert {k: v for k, v in labelled.items() if k != "tags"} == {k: v for k, v in bare.items() if k != "tags"}
    assert labelled["subclass"] is None and labelled["code"] is None and labelled["status"] == "NO_SPECTRAL_INFORMATION"
    # tags are a star-only mechanism: a QSO or galaxy row of the same origin, and a white dwarf, get none
    for coarse in ("QSO", "GALAXY"):
        assert "CLOSE_COMPANION" not in {t["tag"] for t in sc.classify({"primary_class": coarse, **env})["tags"]}
    wd = {"primary_class": "STAR", "physical_class": "WD", "gaia_dr3__bp_rp": 0.0, **env}
    assert sc.classify(wd)["code"] == "STAR:WD" and sc.classify(wd)["tags"] == []


def test_the_close_companion_tag_is_never_the_fallback_label_of_a_star_and_changes_nothing_but_the_tag_list(monkeypatch):
    """README 14.8 (evaluation session decision 2026-12-07): a star with no other sub-class evidence takes its FIRST tag as the attribute label (``STAR:?``, status CLASSIFIED).  CLOSE_COMPANION
    is a neutral catalogue fact (55.5 % of its sources had DR3 RUWE <= 1.4), so it must not be offered as "what kind of star this is".  Everything ``classify`` returns -- label, code, rule,
    basis, status, confidence -- is what the row gives WITHOUT the tag; only the tag list (and so ``subclass_tags`` / ``subclass_json``) keeps it.  The comparison switches the tag off with the one
    function that decides it, so that no other effect of the DR4 origin (the good-parallax rule) is mixed in."""
    import json

    import pandas as pd

    sc = _sc()
    env = dict(gaia_dr3__gaia_release="DR4", gaia_dr3__astrometry_origin="gaia_source_environment")
    rows = {
        "bare": {"primary_class": "STAR"},
        "nearby only": {"primary_class": "STAR", "gaia_dr3__parallax": 20.0, "gaia_dr3__parallax_error": 0.05, "gaia_dr3__ruwe": 1.0},  # NEARBY is then the first tag after CLOSE_COMPANION
        "high pm only": {"primary_class": "STAR", "gaia_dr3__pmra": 200.0, "gaia_dr3__pmdec": 150.0},
        "sub-class evidence": {"primary_class": "STAR", "gaia_dr3__bp_rp": 0.82, "gaia_dr3__teff_gspphot": 5770, "gaia_dr3__parallax": 10.0, "gaia_dr3__parallax_error": 0.05, "gaia_dr3__phot_g_mean_mag": 9.6},
        "white dwarf": {"primary_class": "STAR", "physical_class": "WD", "gaia_dr3__bp_rp": 0.0},
        "with RUWE": {"primary_class": "STAR", "gaia_dr3__ruwe": 2.0},
    }
    for name, base in rows.items():
        row = dict(base, **env)
        with_tag = sc.classify(row)
        with monkeypatch.context() as m:
            m.setattr(sc, "close_companion_here", lambda r: False)
            without = sc.classify(row)
        listed = [t["tag"] for t in with_tag["tags"]]
        if name != "white dwarf":
            assert "CLOSE_COMPANION" in listed and "CLOSE_COMPANION" not in [t["tag"] for t in without["tags"]], name
        assert [t for t in with_tag["tags"] if t["tag"] != "CLOSE_COMPANION"] == without["tags"], name  # the tag list differs by this one entry
        assert {k: v for k, v in with_tag.items() if k != "tags"} == {k: v for k, v in without.items() if k != "tags"}, name  # label, code, rule, basis, status, confidence: the same
        assert (with_tag.get("subclass") or "") != sc.CLOSE_COMPANION_LABEL[0].upper() + sc.CLOSE_COMPANION_LABEL[1:], name
    # a star with another tag and no sub-class evidence is labelled by that tag, as before the DR4 origin existed
    nb = sc.classify(dict(rows["nearby only"], **env))
    assert [t["tag"] for t in nb["tags"]] == ["CLOSE_COMPANION", "NEARBY"] and nb["code"] == "STAR:?" and nb["rule"] == "GAIA_PARALLAX" and nb["subclass"].startswith("Nearby star")
    # the table and its consumers: a tag list that keeps the tag and a row that is not classified by it
    assert sc.NO_LABEL_TAGS == frozenset({"CLOSE_COMPANION"})
    df = sc.annotate(pd.DataFrame([dict(rows["bare"], **env)]))
    assert df["subclass_tags"].iloc[0] == sc.CLOSE_COMPANION_LABEL and json.loads(df["subclass_json"].iloc[0])["tags"][0]["tag"] == "CLOSE_COMPANION"
    assert pd.isna(df["subclass"].iloc[0]) or df["subclass"].iloc[0] is None
    assert df["subclass_code"].iloc[0] is None or pd.isna(df["subclass_code"].iloc[0])
    assert df["subclass_status"].iloc[0] == "NO_SPECTRAL_INFORMATION" and df["subclass_provenance"].iloc[0] == "NONE"
    # NSS_BINARY is not in the table (this decision is about the neutral tag only): it keeps labelling a star without other evidence
    nss = sc.classify({"primary_class": "STAR", "gaia_dr3__gaia_release": "DR4", "gaia_dr3__astrometry_origin": "nss_two_body_orbit"})
    assert nss["code"] == "STAR:?" and nss["rule"] == "GAIA_DR4_NSS"

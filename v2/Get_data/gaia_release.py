"""Gaia data-release settings in one place (2.9.0, Gaia DR4 readiness).

Select the release with the environment variable ``V2_GAIA_RELEASE``
(``DR3`` by default; ``DR4`` once the archive serves it).  Only facts that are
fixed by the release are kept here:

* TAP schema of the Gaia archive (``gaiadr3`` ...);
* astrometric reference epoch: DR3 J2016.0 (Lindegren et al. 2021, A&A 649,
  A2); DR4 J2017.5 (66 months of data centred on 2017.5, ESA Gaia DR4
  release scenario);
* designation prefix ("Gaia DR3 <source_id>");
* the VizieR mirror used as an outage fallback (DR3 only for now).

2.60.6 (DR4 readiness, ``v2/GAIA_DR4_READINESS_2026-11-25.md``): the tables and columns the collector reads are a
per-release *product map* (``GaiaRelease.products``), not module constants of ``gaia_dr3.py``.  DR3 holds the map the
collector always used (unchanged); DR4 holds ``None`` until the archive's own metadata has been checked
(``check_gaia_release.py --release DR4``): the 2026-06-26 draft data model splits the astrophysical parameters into
``ap_xp`` / ``ap_rvs`` / ``ap_class`` / ``ap_emission``, drops several DR3 columns and renames others (see
``benchmark/gaia_dr4/dr3_columns_vs_dr4_draft.csv``), so DR3's column lists must not be sent to a DR4 table.

Downstream the Gaia evidence keeps the column slot ``gaia_dr3__*`` (catalogue
name "Gaia DR3") for every release: the classifier rules, fusion weights and
stored benchmark features use that slot.  Each row carries ``gaia_release``
and ``ref_epoch`` of the data it really holds, and the association uses the
row's own ``ref_epoch`` for proper-motion propagation.
Run ``python v2/Get_data/check_gaia_release.py --release DR4`` when DR4 is
public: it lists the columns the collector needs that the archive lacks.
"""

from __future__ import annotations
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    """One archive table the collector reads and the columns it needs from it.

    ``status_column`` is the collector column that records how the query of an optional product went
    (``gaia_ap_query_status`` ...); the base table (``"source"``) has none.
    """

    table: str
    columns: tuple[str, ...]
    status_column: str | None = None
    # DR4 (2026-12-03): the archive's column -> the collector column of the same meaning (``SELECT a AS b``): downstream reads the DR3 names.  The DR3 map has none.
    rename: tuple[tuple[str, str], ...] = ()
    # an extra condition of the query (DR4 ``vari_classifier_result`` has one row per classifier: ``classifier_name = 'Ovr'``, the one published for every source).  None in DR3.
    where: str | None = None

    def out_columns(self) -> tuple[str, ...]:
        """The collector's names of the columns this product delivers."""
        m = dict(self.rename)
        return tuple(m.get(c, c) for c in self.columns)


@dataclass(frozen=True)
class GaiaRelease:
    name: str
    tap_schema: str
    ref_epoch: float
    designation_prefix: str
    vizier_source: str | None
    # product key -> Product; "source" first, then the optional products merged by source_id.
    # None: the release has not been checked against the archive's metadata, so no query is built.
    products: dict | None = None
    # additive corrections (collector column, mag) that bring the archive's magnitudes to the release's official passband system; empty for DR3
    passband_offsets: tuple[tuple[str, float], ...] = ()


# --- DR3 column lists (moved from gaia_dr3.py in 2.60.6; the collector's behaviour is unchanged) -------------
SOURCE = [
    "source_id",
    "designation",
    "ra",
    "dec",
    "ra_error",
    "dec_error",
    "parallax",
    "parallax_error",
    "pmra",
    "pmra_error",
    "pmdec",
    "pmdec_error",
    "pmra_pmdec_corr",  # full proper-motion covariance for the zero-motion test (2.38.0; Li & Fynbo 2026)
    "ruwe",
    "phot_g_mean_flux",
    "phot_g_mean_flux_error",
    "phot_g_mean_mag",
    "phot_bp_mean_flux",
    "phot_bp_mean_flux_error",
    "phot_bp_mean_mag",
    "phot_rp_mean_flux",
    "phot_rp_mean_flux_error",
    "phot_rp_mean_mag",
    "bp_rp",
    "bp_g",
    "g_rp",
    "phot_bp_rp_excess_factor",
    "radial_velocity",
    "radial_velocity_error",
    "rv_nb_transits",
]
AP = [
    "teff_gspphot",
    "logg_gspphot",
    "mh_gspphot",
    "distance_gspphot",
    "ag_gspphot",
    "ebpminrp_gspphot",
    "mass_flame",
    "age_flame",
    "evolstage_flame",
    "flags_flame",
    "classprob_dsc_combmod_quasar",
    "classprob_dsc_combmod_galaxy",
    "classprob_dsc_combmod_star",
    "classprob_dsc_combmod_whitedwarf",
    "classprob_dsc_combmod_binarystar",
]
# Spectroscopic parameters: GSP-Spec from RVS spectra (Recio-Blanco et al.
# 2023) and the ESP-ELS emission-line class from BP/RP (Creevey et al. 2023).
# Same table as AP, fetched in the same query (column names checked against
# the archive metadata, 2026-10-10): a second query would leave one more
# abandoned daemon thread when TAP is slow, and abandoned threads crashed the
# interpreter at exit (scientific cross-validation, compact-pulsar shard).
# ESP-UCD (2.22.0): Teff of ultracool-dwarf candidates (< 2700 K, ~M7 and
# later) from the RP spectrum and its quality category (Sarro et al. 2023,
# A&A 669, A139); names checked against the archive (v2_new_targets.yml).
# Not in the VizieR fallback (left empty there).
SPEC_AP = [
    "teff_gspspec",
    "logg_gspspec",
    "mh_gspspec",
    "flags_gspspec",
    "classlabel_espels",
    "classlabel_espels_flag",
    "teff_espucd",
    "flags_espucd",
]
VAR_SUMMARY = [
    "in_vari_classification_result",
    "in_vari_rrlyrae",
    "in_vari_cepheid",
    "in_vari_long_period_variable",
    "in_vari_eclipsing_binary",
    "in_vari_rotation_modulation",
    "in_vari_agn",
    "in_vari_microlensing",
    "in_vari_compact_companion",
]

DR3_PRODUCTS = {
    "source": Product("gaia_source", tuple(SOURCE)),
    "astrophysical_parameters": Product("astrophysical_parameters", tuple(AP + SPEC_AP), "gaia_ap_query_status"),
    "vari_classifier_result": Product(
        "vari_classifier_result", ("best_class_name", "best_class_score"), "gaia_vari_classifier_query_status"
    ),
    "vari_summary": Product("vari_summary", tuple(VAR_SUMMARY), "gaia_vari_summary_query_status"),
}

# --- DR4 (2026-12-03): the product map, from the archive's own metadata read on the day (benchmark/gaia_dr4/live_columns_2026-12-03.json; test_gaia_dr4.py keeps
# every name below inside that record) and the DR4 documentation (LITERATURE_GAIA_DR4_2026-12-03.md).  The collector delivers the DR3 *names* (downstream reads
# them): what DR4 renamed is renamed back in the SELECT, what it dropped is filled by ``gaia_dr3._dr4_finish`` (see there).
#   * ``gaia_source`` is the high-quality subset (2.0 of 2.8 billion sources); the all-source tables are NOT read here: whether they are needed is measured in the pair
#     comparison (protocol (b), the share of objects with a Gaia counterpart), not assumed.
#   * NOT delivered, because DR4 has no such column: ``phot_bp_rp_excess_factor`` (so no C*), ``bp_g`` / ``g_rp`` (computed from the magnitudes), the DSC white-dwarf and
#     binary-star probabilities (DR4 has three classes).
#   * New in the source table and kept: the per-source parallax bias (``tentative_parallax_bias``; subtract it), which module made the astrometry (``astrometry_origin``),
#     ``unreliable_astrometry``, ``astrometric_gof_al`` (the documentation prefers it to ``ruwe``), ``unreliable_g_photometry``.
DR4_SOURCE = [c for c in SOURCE if c not in ("bp_g", "g_rp", "phot_bp_rp_excess_factor")] + [
    "tentative_parallax_bias",
    "astrometry_origin",
    "unreliable_astrometry",
    "astrometric_gof_al",
    "unreliable_g_photometry",
    # the archive's own reference epoch, read for CHECKING only: ``gaia_dr3.fetch`` refuses the rows when it differs from the release constant (a wrong epoch would shift every
    # propagated position by pm x dt without any visible error); the column is then replaced by the constant like in DR3.
    "ref_epoch",
]
# The archive's G / BP / RP magnitudes were made with the preliminary passbands v3.4, not the official v3.5: "G_true = G_archive + 0.0036", "G_BP,true = G_BP,archive + 0.0060",
# "G_RP,true = G_RP,archive" (ESA Gaia DR4 documentation, photometry chapter "Gaia DR4 passbands" and CU5 external calibration, Table 5.2; read 2026-12-03,
# LITERATURE_GAIA_DR4_2026-12-03.md section 4).  bp_rp = BP - RP therefore moves by the BP offset.  Integrated fluxes in e-/s are unaffected ("require no correction").
DR4_PASSBAND_OFFSETS = (("phot_g_mean_mag", 0.0036), ("phot_bp_mean_mag", 0.0060), ("bp_rp", 0.0060))
# DR4 has no ``phot_bp_rp_excess_factor`` column in any table.  The archive's UDF ``GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(g_flux, bp_flux, rp_flux, bp_rp, data_release)`` returns the corrected
# excess C* itself; with 'DR4' it holds DR4 coefficients (PREREG_DR4_PAIRED ADDENDUM 2: 3,673 probe rows, every one differs from the 'DR3' output, median 0.113).  It is delivered as the
# collector column ``phot_bp_rp_excess_factor_corr`` by a product of its own, so that a failing UDF costs only this column (status ``gaia_cstar_query_status``), never the base astrometry.
CSTAR_UDF_DR4 = "GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(phot_g_mean_flux, phot_bp_mean_flux, phot_rp_mean_flux, bp_rp, 'DR4')"
DR4_PRODUCTS = {
    "source": Product("gaia_source", tuple(DR4_SOURCE)),
    "cstar": Product("gaia_source", (CSTAR_UDF_DR4,), "gaia_cstar_query_status", rename=((CSTAR_UDF_DR4, "phot_bp_rp_excess_factor_corr"),)),
    # DSC (3 classes) and the joint label; the Combmod probabilities are the ones DR3 stored under the same names
    "ap_class": Product(
        "ap_class",
        (
            "classprob_dsc_combmod_quasar",
            "classprob_dsc_combmod_galaxy",
            "classprob_dsc_combmod_star",
            "classlabel_dsc_joint",
            "flags_dsc",
        ),
        "gaia_ap_query_status",
    ),
    # GSP-Phot, FLAME and ESP-UCD from the mean BP/RP spectrum (same names as DR3)
    "ap_xp": Product(
        "ap_xp",
        (
            "teff_gspphot",
            "logg_gspphot",
            "mh_gspphot",
            "distance_gspphot",
            "ag_gspphot",
            "ebpminrp_gspphot",
            "mass_flame",
            "age_flame",
            "evolstage_flame",
            "flags_flame",
            "teff_espucd",
            "flags_espucd",
        ),
        "gaia_ap_query_status",
    ),
    # GSP-Spec: the archive publishes the CALIBRATED values (``*_calib``); they are stored under the DR3 names and ``gspspec_calibrated`` = 1 says so, so that nobody applies the
    # DR3 polynomials a second time (Recio-Blanco+2023 for DR3; DR4 calibrations depend on log g and Teff).  The DR3 flag positions do not hold for DR4 (Table 16.14 changed), so
    # ``gspspec_*_ok`` is 0 for DR4 and the parameters are not used by the classification until the DR4 flag table is implemented.
    "ap_rvs": Product(
        "ap_rvs",
        ("teff_gspspec_calib", "logg_gspspec_calib", "mh_gspspec_calib", "flags_gspspec"),
        "gaia_ap_query_status",
        rename=(("teff_gspspec_calib", "teff_gspspec"), ("logg_gspspec_calib", "logg_gspspec"), ("mh_gspspec_calib", "mh_gspspec")),
    ),
    "ap_emission": Product(
        "ap_emission",
        ("classlabel_espels", "flags_espels_classlabel"),
        "gaia_ap_query_status",
        rename=(("flags_espels_classlabel", "classlabel_espels_flag"),),
    ),
    # one row per (source, classifier): ``Ovr`` is published for every source, so it gives one row per source (documentation 15.4.3)
    "vari_classifier_result": Product(
        "vari_classifier_result",
        ("classifier_best_class_name", "classifier_best_class_prob"),
        "gaia_vari_classifier_query_status",
        rename=(("classifier_best_class_name", "best_class_name"), ("classifier_best_class_prob", "best_class_score")),
        where="classifier_name = 'Ovr'",
    ),
    "vari_summary": Product(
        "vari_summary",
        tuple(["in_vari_classifier_result"] + [c for c in VAR_SUMMARY if c != "in_vari_classification_result"]),
        "gaia_vari_summary_query_status",
        rename=(("in_vari_classifier_result", "in_vari_classification_result"),),
    ),
}

RELEASES = {
    "DR3": GaiaRelease("DR3", "gaiadr3", 2016.0, "Gaia DR3", "I/355/gaiadr3", DR3_PRODUCTS),
    # DR4: schema ``gaiadr4`` (checked against the archive 2026-12-03); reference epoch J2017.5 (ESA DR4 content page).  No VizieR copy is known (the CDS catalogue number is not in
    # the documentation): ``vizier_source`` None, so an outage falls back to the DR3 copy, labelled DR3 (``gaia_dr3.fetch``).
    "DR4": GaiaRelease("DR4", "gaiadr4", 2017.5, "Gaia DR4", None, DR4_PRODUCTS, DR4_PASSBAND_OFFSETS),
}
# The pipeline slot (catalogue name / column prefix) is independent of the release.
SLOT_CATALOG = "Gaia DR3"


def current() -> GaiaRelease:
    name = os.environ.get("V2_GAIA_RELEASE", "DR3").strip().upper()
    if name not in RELEASES:
        raise ValueError(f"unknown Gaia release {name!r}; choose one of {sorted(RELEASES)}")
    return RELEASES[name]


def table(rel: GaiaRelease, name: str) -> str:
    return f"{rel.tap_schema}.{name}"

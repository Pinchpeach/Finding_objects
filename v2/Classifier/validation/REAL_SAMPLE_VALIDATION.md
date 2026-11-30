# Real-sample multi-axis validation

SIMBAD supplies only validation coordinates/reference type; no SIMBAD row enters the blind pipeline.
Transient event rows are associated in a separate entity layer from persistent hosts.

- requested samples: **9**
- successfully executed: **9/9**
- blind exact-axis matches: **9/9 (100.0%)**

| sample | axis | expected | blind | status | sep_arcsec |
|---|---|---|---|---|---:|
| GD 71 | physical | WD | WD | CLASSIFIED_WD | 3.027 |
| RR Lyr | variability | RR_LYRAE | RR_LYRAE | GAIA_DR3_VARIABLE_CANDIDATE | 3.591 |
| delta Cep | variability | CEPHEID | CEPHEID | GAIA_DR3_VARIABLE_CANDIDATE | 0.239 |
| Mira | physical | AGB | AGB | SUH2021_AGB_CATALOG_MATCH | 1.885 |
| PSR B0531+21 | compact | PULSAR | PULSAR | ATNF_CATALOG_MATCH | 0.197 |
| M 57 | phenomenon | PN | PN | HASH_PN_CATALOG_MATCH | 0.291 |
| SN 2018fhw | phenomenon | SN | SN | ASASSN_SUPERNOVA_EVENT_MATCH | 2.531 |
| SN 2011fe | phenomenon | SN | SN | ASIAGO_SUPERNOVA_EVENT_MATCH | 0.886 |
| 3C 273 | extragalactic | AGN | AGN | GAIA_DR3_AGN_CANDIDATE | 0.002 |

## Scientific measurements and association diagnostics

### GD 71

- measured fields: {"ra": 88.11543730306, "dec": 15.88623931523, "ref_epoch": 2016.0, "anchor_catalog": "Gaia DR3", "entity_kind": "persistent_source", "parallax": 19.5638, "parallax_error": 0.0551, "pmra": 76.728, "pmdec": -172.96, "ruwe": 0.97, "phot_g_mean_mag": 12.999769, "phot_bp_mean_mag": 12.853095, "phot_rp_mean_mag": 13.305408, "bp_rp": -0.452312}
- collectors: [{"collector": "gaia_dr3", "status": "ok", "rows": 1, "error": ""}, {"collector": "allwise", "status": "ok", "rows": 1, "error": ""}, {"collector": "twomass", "status": "ok", "rows": 1, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 3.0274160901780185, "catalogs": "2MASS PSC|AllWISE|Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 3.0, "association_confidence_mean": 0.9029576984204523, "proper_motion_propagated_any": true, "primary_class": "STAR", "physical_class": "WD", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}]

### RR Lyr

- measured fields: {"ra": 291.36564029423, "dec": 42.78348879262, "ref_epoch": 2016.0, "anchor_catalog": "Gaia DR3", "entity_kind": "persistent_source", "parallax": 3.9849, "parallax_error": 0.0265, "pmra": -109.599, "pmdec": -195.851, "ruwe": 1.036, "phot_g_mean_mag": 7.618805, "phot_bp_mean_mag": 7.831135, "phot_rp_mean_mag": 7.257368, "bp_rp": 0.573767, "teff_gspphot": 6163.5, "logg_gspphot": 3.2207, "mh_gspphot": -0.6117, "mass_flame": 2.378, "age_flame": 0.697, "evolstage_flame": 407.0, "best_class_name": "RR", "best_class_score": 0.5515927}
- collectors: [{"collector": "gaia_dr3", "status": "ok", "rows": 4, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 3.5908962941486635, "catalogs": "Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "RR_LYRAE", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}, {"object_id": "OBJ000004", "sep_arcsec": 8.547239572957723, "catalogs": "Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}, {"object_id": "OBJ000002", "sep_arcsec": 9.464543540859502, "catalogs": "Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}, {"object_id": "OBJ000003", "sep_arcsec": 11.586044382912116, "catalogs": "Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}]

### delta Cep

- measured fields: {"ra": 337.2928846512, "dec": 58.41520817274, "ref_epoch": 2016.0, "anchor_catalog": "Gaia DR3", "entity_kind": "persistent_source", "parallax": 3.5551, "parallax_error": 0.1475, "pmra": 14.56, "pmdec": 3.238, "ruwe": 2.713, "phot_g_mean_mag": 3.8506, "phot_bp_mean_mag": 4.2317, "phot_rp_mean_mag": 3.261085, "bp_rp": 0.970615, "teff_gspphot": 6355.6, "logg_gspphot": 1.7987, "mh_gspphot": -0.129, "mass_flame": 5.56, "evolstage_flame": 763.0, "best_class_name": "CEP", "best_class_score": 0.16061565}
- collectors: [{"collector": "gaia_dr3", "status": "ok", "rows": 2, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 0.23865278760067946, "catalogs": "Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "CEPHEID", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}, {"object_id": "OBJ000002", "sep_arcsec": 14.450248656856704, "catalogs": "Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}]

### Mira

- measured fields: {"ra": 34.836525, "dec": -2.9781499, "ref_epoch": 2010.5, "anchor_catalog": "AllWISE", "entity_kind": "persistent_source", "agb_subclass": "OAGB_IRAS", "position_basis": "IRAS"}
- collectors: [{"collector": "gaia_dr3", "status": "ok", "rows": 1, "error": ""}, {"collector": "allwise", "status": "ok", "rows": 2, "error": ""}, {"collector": "twomass", "status": "ok", "rows": 1, "error": ""}, {"collector": "agb_suh2021", "status": "ok", "rows": 1, "error": ""}]
- candidates: [{"object_id": "OBJ000002", "sep_arcsec": 0.36699396344921675, "catalogs": "2MASS PSC", "entity_kind": "persistent_source", "anchor_catalog": "2MASS PSC", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}, {"object_id": "OBJ000003", "sep_arcsec": 1.8850268001039285, "catalogs": "AllWISE|Suh 2021 AGB Catalog", "entity_kind": "persistent_source", "anchor_catalog": "AllWISE", "association_members": 2.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "AGB", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}, {"object_id": "OBJ000001", "sep_arcsec": 3.837872379044942, "catalogs": "Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "LPV", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}, {"object_id": "OBJ000004", "sep_arcsec": 6.268178319145986, "catalogs": "AllWISE", "entity_kind": "persistent_source", "anchor_catalog": "AllWISE", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}]

### PSR B0531+21

- measured fields: {"ra": 83.63305654, "dec": 22.01449797, "anchor_catalog": "ATNF Pulsar Catalog", "entity_kind": "persistent_source", "parallax": 0.53, "parallax_error": 0.06, "atnf_pulsar_catalog__period": 0.0333924123, "period": 0.0333924123, "atnf_pulsar_catalog__period_error": 1.2e-09, "period_error": 1.2e-09, "atnf_pulsar_catalog__ref_period": "ljg+15", "ref_period": "ljg+15", "atnf_pulsar_catalog__period_dot": 4.20972e-13, "period_dot": 4.20972e-13, "atnf_pulsar_catalog__period_dot_error": 3e-18, "period_dot_error": 3e-18, "atnf_pulsar_catalog__ref_period_dot": "ljg+15", "ref_period_dot": "ljg+15", "atnf_pulsar_catalog__period_epoch": 48442.5, "period_epoch": 48442.5, "atnf_pulsar_catalog__dm": 56.7712, "atnf_pulsar_catalog__dm_error": 0.0003, "atnf_pulsar_catalog__dm_distance": 1.311, "atnf_pulsar_catalog__dm_sin_bii": -5.72, "atnf_pulsar_catalog__corr_period_dot": 4.21e-13, "corr_period_dot": 4.21e-13}
- collectors: [{"collector": "atnf_pulsar", "status": "ok", "rows": 1, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 0.1972017048961296, "catalogs": "ATNF Pulsar Catalog", "entity_kind": "persistent_source", "anchor_catalog": "ATNF Pulsar Catalog", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "PULSAR", "phenomenon_class": "UNKNOWN"}]

### M 57

- measured fields: {"ra": 283.39615, "dec": 33.02917, "ref_epoch": 2000.0, "anchor_catalog": "HASH PN Catalog", "entity_kind": "persistent_source"}
- collectors: [{"collector": "hash_pn", "status": "ok", "rows": 1, "error": ""}, {"collector": "pn_spectroscopy", "status": "ok", "rows": 1, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 0.2911284177445165, "catalogs": "HASH PN Catalog", "entity_kind": "persistent_source", "anchor_catalog": "HASH PN Catalog", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "PN"}, {"object_id": "OBJ000002", "sep_arcsec": 9.297463093749375, "catalogs": "Acker PN Spectroscopy", "entity_kind": "persistent_source", "anchor_catalog": "Acker PN Spectroscopy", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "PN"}]

### SN 2018fhw

- measured fields: {"ra": 64.52562499999999, "dec": -63.61573888888889, "ref_epoch": 2000.0, "anchor_catalog": "ASAS-SN Supernova Catalog", "entity_kind": "transient_event", "event_time_raw": "2018-08-21.31", "sn_subtype": "Ia"}
- collectors: [{"collector": "asas_sn_supernova", "status": "ok", "rows": 1, "error": ""}, {"collector": "asiago_supernova", "status": "empty", "rows": 0, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 2.5310259952053196, "catalogs": "ASAS-SN Supernova Catalog", "entity_kind": "transient_event", "anchor_catalog": "ASAS-SN Supernova Catalog", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "SN"}]

### SN 2011fe

- measured fields: {"ra": 210.77420833333332, "dec": 54.27372222222222, "ref_epoch": 2000.0, "anchor_catalog": "Asiago Supernova Catalog", "entity_kind": "transient_event", "sn_subtype": "Ia"}
- collectors: [{"collector": "asiago_supernova", "status": "ok", "rows": 1, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 0.885606880440357, "catalogs": "Asiago Supernova Catalog", "entity_kind": "transient_event", "anchor_catalog": "Asiago Supernova Catalog", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "SN"}]

### 3C 273

- measured fields: {"ra": 187.27791583871, "dec": 2.05238866819, "ref_epoch": 2016.0, "anchor_catalog": "Gaia DR3", "entity_kind": "persistent_source", "parallax": -0.016, "parallax_error": 0.0208, "pmra": -0.023, "pmdec": 0.098, "ruwe": 1.106, "phot_g_mean_mag": 12.84409, "phot_bp_mean_mag": 12.989387, "phot_rp_mean_mag": 12.495527, "bp_rp": 0.493859, "teff_gspphot": 9879.6, "logg_gspphot": 2.7659, "mh_gspphot": -2.3554, "best_class_name": "AGN", "best_class_score": 0.18568185}
- collectors: [{"collector": "gaia_dr3", "status": "ok", "rows": 1, "error": ""}, {"collector": "allwise", "status": "ok", "rows": 1, "error": ""}, {"collector": "sdss_dr18", "status": "error", "rows": 0, "error": "ConnectTimeout(MaxRetryError(\"HTTPSConnectionPool(host='skyserver.sdss.org', port=443): Max retries exceeded with url: /dr18/en/tools/search/x_results.aspx?cmd=select+%2A+from+dbo.fDocColumns%28%27PhotoObjAll%27%29&format=json&searchtool=SQL (Caused by ConnectTimeoutError(<HTTPSConnection(host='skyserver.sdss.org', port=443) at 0x7f9ed85d9610>, 'Connection to skyserver.sdss.org timed out. (connect timeout=60)'))\"))"}, {"collector": "sdss_spectroscopy", "status": "error", "rows": 0, "error": "ConnectTimeout(MaxRetryError(\"HTTPSConnectionPool(host='skyserver.sdss.org', port=443): Max retries exceeded with url: /dr18/en/tools/search/x_results.aspx?cmd=select+%2A+from+dbo.fDocColumns%28%27PhotoObjAll%27%29&format=json&searchtool=SQL (Caused by ConnectTimeoutError(<HTTPSConnection(host='skyserver.sdss.org', port=443) at 0x7f9ed84f7450>, 'Connection to skyserver.sdss.org timed out. (connect timeout=60)'))\"))"}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 0.0016190276545219927, "catalogs": "AllWISE|Gaia DR3", "entity_kind": "persistent_source", "anchor_catalog": "Gaia DR3", "association_members": 2.0, "association_confidence_mean": 0.70666515027459, "proper_motion_propagated_any": true, "primary_class": "STAR", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "UNKNOWN", "phenomenon_class": "UNKNOWN"}]

## Interpretation

- UNKNOWN remains abstention, not negative evidence.
- Association scores and Gaia catalog scores are raw evidence; calibrated probabilities are emitted only when an independent calibration model passes support gates.
- Event catalog identity is kept separate from host-galaxy detections and event time is preserved when available.

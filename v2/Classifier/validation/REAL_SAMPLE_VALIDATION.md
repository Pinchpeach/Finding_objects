# Real-sample multi-axis validation

SIMBAD supplies only validation coordinates/reference type; no SIMBAD row enters the blind pipeline.
Transient event rows are associated in a separate entity layer from persistent hosts.

- requested samples: **9**
- successfully executed: **1/9**
- blind exact-axis matches: **1/1 (100.0%)**

| sample | axis | expected | blind | status | sep_arcsec |
|---|---|---|---|---|---:|
| GD 71 | physical | WD | ERROR | NameResolveError('All Sesame queries failed. Unable to retrieve coordinates. See errors per URL below: \n https://cds.unistra.fr/cgi-bin/nph-sesame/SNV?GD%2071: Request took longer than the allowed 10.0 seconds\nhttp://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?GD%2071: Request took longer than the allowed 10.0 seconds') |  |
| RR Lyr | variability | RR_LYRAE | ERROR | NameResolveError('All Sesame queries failed. Unable to retrieve coordinates. See errors per URL below: \n https://cds.unistra.fr/cgi-bin/nph-sesame/SNV?RR%20Lyr: Request took longer than the allowed 10.0 seconds\nhttp://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?RR%20Lyr: Request took longer than the allowed 10.0 seconds') |  |
| delta Cep | variability | CEPHEID | ERROR | NameResolveError('All Sesame queries failed. Unable to retrieve coordinates. See errors per URL below: \n https://cds.unistra.fr/cgi-bin/nph-sesame/SNV?delta%20Cep: Request took longer than the allowed 10.0 seconds\nhttp://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?delta%20Cep: Request took longer than the allowed 10.0 seconds') |  |
| Mira | physical | AGB | ERROR | NameResolveError("Unable to find coordinates for name 'Mira' using http://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?Mira") |  |
| PSR B0531+21 | compact | PULSAR | PULSAR | ATNF_CATALOG_MATCH | 0.174 |
| M 57 | phenomenon | PN | ERROR | NameResolveError('All Sesame queries failed. Unable to retrieve coordinates. See errors per URL below: \n https://cds.unistra.fr/cgi-bin/nph-sesame/SNV?M%2057: Request took longer than the allowed 10.0 seconds\nhttp://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?M%2057: Request took longer than the allowed 10.0 seconds') |  |
| SN 2018fhw | phenomenon | SN | ERROR | NameResolveError('All Sesame queries failed. Unable to retrieve coordinates. See errors per URL below: \n https://cds.unistra.fr/cgi-bin/nph-sesame/SNV?SN%202018fhw: Request took longer than the allowed 10.0 seconds\nhttp://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?SN%202018fhw: Request took longer than the allowed 10.0 seconds') |  |
| SN 2011fe | phenomenon | SN | ERROR | NameResolveError('All Sesame queries failed. Unable to retrieve coordinates. See errors per URL below: \n https://cds.unistra.fr/cgi-bin/nph-sesame/SNV?SN%202011fe: Request took longer than the allowed 10.0 seconds\nhttp://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?SN%202011fe: Request took longer than the allowed 10.0 seconds') |  |
| 3C 273 | extragalactic | AGN | ERROR | NameResolveError('All Sesame queries failed. Unable to retrieve coordinates. See errors per URL below: \n https://cds.unistra.fr/cgi-bin/nph-sesame/SNV?3C%20273: Request took longer than the allowed 10.0 seconds\nhttp://vizier.cfa.harvard.edu/viz-bin/nph-sesame/SNV?3C%20273: Request took longer than the allowed 10.0 seconds') |  |

## Scientific measurements and association diagnostics

### GD 71

- measured fields: {}
- collectors: []
- candidates: []

### RR Lyr

- measured fields: {}
- collectors: []
- candidates: []

### delta Cep

- measured fields: {}
- collectors: []
- candidates: []

### Mira

- measured fields: {}
- collectors: []
- candidates: []

### PSR B0531+21

- measured fields: {"ra": 83.63305654, "dec": 22.01449797, "anchor_catalog": "ATNF Pulsar Catalog", "entity_kind": "persistent_source", "parallax": 0.53, "parallax_error": 0.06, "atnf_pulsar_catalog__period": 0.0333924123, "period": 0.0333924123, "atnf_pulsar_catalog__period_error": 1.2e-09, "period_error": 1.2e-09, "atnf_pulsar_catalog__ref_period": "ljg+15", "ref_period": "ljg+15", "atnf_pulsar_catalog__period_dot": 4.20972e-13, "period_dot": 4.20972e-13, "atnf_pulsar_catalog__period_dot_error": 3e-18, "period_dot_error": 3e-18, "atnf_pulsar_catalog__ref_period_dot": "ljg+15", "ref_period_dot": "ljg+15", "atnf_pulsar_catalog__period_epoch": 48442.5, "period_epoch": 48442.5, "atnf_pulsar_catalog__dm": 56.7712, "atnf_pulsar_catalog__dm_error": 0.0003, "atnf_pulsar_catalog__dm_distance": 1.311, "atnf_pulsar_catalog__dm_sin_bii": -5.72, "atnf_pulsar_catalog__corr_period_dot": 4.21e-13, "corr_period_dot": 4.21e-13}
- collectors: [{"collector": "atnf_pulsar", "status": "ok", "rows": 1, "error": ""}]
- candidates: [{"object_id": "OBJ000001", "sep_arcsec": 0.17383695366664653, "catalogs": "ATNF Pulsar Catalog", "entity_kind": "persistent_source", "anchor_catalog": "ATNF Pulsar Catalog", "association_members": 1.0, "association_confidence_mean": 1.0, "proper_motion_propagated_any": false, "primary_class": "UNKNOWN", "physical_class": "UNKNOWN", "variability_class": "UNKNOWN", "compact_class": "PULSAR", "phenomenon_class": "UNKNOWN"}]

### M 57

- measured fields: {}
- collectors: []
- candidates: []

### SN 2018fhw

- measured fields: {}
- collectors: []
- candidates: []

### SN 2011fe

- measured fields: {}
- collectors: []
- candidates: []

### 3C 273

- measured fields: {}
- collectors: []
- candidates: []

## Interpretation

- UNKNOWN remains abstention, not negative evidence.
- Association scores and Gaia catalog scores are raw evidence; calibrated probabilities are emitted only when an independent calibration model passes support gates.
- Event catalog identity is kept separate from host-galaxy detections and event time is preserved when available.

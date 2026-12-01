# Independent truth-set cross-validation

> **CHANGED**: 2 object(s) have another prediction than the committed run (source commit e6db3a5dd38f); code 2.64.0 at c29b68cc4d44, code hash different. No archive error; the code that makes the predictions changed since that run (or its hash is unknown): this run is the new reference. The objects are in `changed_objects.csv`.

| axis | class | truth id | change | columns | old | new |
|---|---|---|---|---|---|---|
| physical | AGB | 12020455 | changed | sep_arcsec | UNKNOWN / STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE | UNKNOWN / STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE |
| physical | AGB | 9965286 | changed | sep_arcsec | UNKNOWN / STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE | UNKNOWN / STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE |

> **PULSAR·SN 빠짐**: this run (a push) did not validate compact|PULSAR, phenomenon|SN; their 500 rows below are those of the last run that did (source commit 1afaf8787031). A dispatch (before a release) and the weekly run validate every class.

Truth-catalog rows are used only as coordinates/labels. The same catalog is excluded from production evidence for that validation family.

| axis | class | n | classified | coverage | exact all | exact classified | family all | family classified |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| compact | PULSAR | 250 | 5 | 2.0% | 0.0% | 0.0% | 2.0% | 100.0% |
| phenomenon | PN | 250 | 225 | 90.0% | 86.0% | 95.6% | 86.0% | 95.6% |
| phenomenon | SN | 250 | 3 | 1.2% | 1.2% | 100.0% | 1.2% | 100.0% |
| physical | AGB | 250 | 107 | 42.8% | 0.0% | 0.0% | 42.8% | 100.0% |
| physical | RGB | 203 | 105 | 51.7% | 0.0% | 0.0% | 51.7% | 100.0% |
| variability | CEPHEID | 250 | 241 | 96.4% | 93.2% | 96.7% | 93.2% | 96.7% |
| variability | LPV | 250 | 184 | 73.6% | 62.8% | 85.3% | 62.8% | 85.3% |
| variability | MIRA | 250 | 249 | 99.6% | 91.6% | 92.0% | 99.2% | 99.6% |
| variability | RR_LYRAE | 250 | 246 | 98.4% | 91.2% | 92.7% | 91.2% | 92.7% |

Exact accuracy requires the requested leaf label. Family accuracy additionally credits a Mira truth object classified as the broader Gaia LPV family, and a pulsar classified as a radio pulsar candidate, and an RGB or AGB star classified as a red giant; it is reported separately and never substituted for the exact value. UNKNOWN is abstention. Low coverage is therefore reported separately from errors. Pulsar truth explicitly excludes ATNF evidence, and SN truth excludes Asiago evidence; those rows test whether another evidence family can independently recover the identity.

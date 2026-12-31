"""Single source of truth for ``README.md`` and the overview PDF (``OVERVIEW_v<PROGRAM_VERSION>.pdf``).

Both documents are generated from the blocks below by ``build_overview.py``::

    python v2/document/build_overview.py            # rewrite README.md and the PDF
    python v2/document/build_overview.py --check    # fail if README.md is not what this file produces

Edit the text here, never in ``README.md`` (the test ``test_overview_docs.py`` fails if the two differ).  Every number
in these blocks comes from a file of the repository at the version named in ``PROGRAM_VERSION``; the last section
("Where the numbers come from") says which.  Inline markup: ``**bold**``, ```code```, ``[text](path-or-url)``.
Relative link targets stay relative in the README and become GitHub URLs in the PDF.

Block kinds: ``p`` paragraph, ``ul`` bullet list, ``table`` (head, rows, widths as fractions), ``flow`` (stage boxes),
``code``, ``h3``, ``note``.  ``only="readme"`` / ``only="pdf"`` keeps a block out of the other document.
"""

from __future__ import annotations

# The released program the text describes: the header reads "Program version" and links its release.  A later
# documentation-only PATCH keeps it; change it when the text is checked against a new release.  2.64.1 (this text)
# records the set C score of 2.64.0 and documents it; its default output is the output of 2.64.0 (the 2.60.2 text
# is kept as v2/document/OVERVIEW_v2.60.2.pdf).
PROGRAM_VERSION = "2.64.1"
DATE = "2026-12-01"
REPO = "https://github.com/Pinchpeach/Finding_objects"
RELEASE_URL = f"{REPO}/releases/tag/v{PROGRAM_VERSION}"
# The newest app download.  2.74.2 has no macOS build and classifies as 2.64.1 does (byte-identical results on the same files, WORK_REPORT_2026-12-31.md
# section 7), so the text and its figures stay those of PROGRAM_VERSION.
APP_VERSION = "2.74.2"
APP_URL = f"{REPO}/releases/tag/v{APP_VERSION}"
# The 12-slide deck built by build_deck.py from deck_content.py (same program version as this text).
DECK_STEM = f"PIPELINE_STACK_v{PROGRAM_VERSION}"
TITLE = "Finding Objects: program overview"
SUBTITLE = (
    "A field-level multi-catalogue integration and annotation tool for sources on the sky "
    "(radio to X-ray), with a coarse STAR / GALAXY / QSO classifier and a sub-classification layer"
)


def P(text, only=None):
    return {"kind": "p", "text": text, "only": only}


def UL(items, only=None):
    return {"kind": "ul", "items": list(items), "only": only}


def H3(text, only=None):
    return {"kind": "h3", "text": text, "only": only}


def NOTE(text, only=None):
    return {"kind": "note", "text": text, "only": only}


def CODE(text, only=None):
    return {"kind": "code", "text": text, "only": only}


def FLOW(stages, only=None):
    return {"kind": "flow", "stages": list(stages), "only": only}


def TABLE(head, rows, widths=None, only=None):
    return {"kind": "table", "head": list(head), "rows": [list(r) for r in rows], "widths": widths, "only": only}


SECTIONS = []


def section(title, *blocks):
    SECTIONS.append({"title": title, "blocks": list(blocks)})


# ---------------------------------------------------------------------------------------------------------------
section(
    "1. At a glance",
    TABLE(
        ["Item", "What it is"],
        [
            [
                "What it does",
                "You give it a position and a radius (or an object name). It asks **30 public archives** for every "
                "catalogued source there, cross-matches the detections into **one row per object**, and reports for "
                "each object a coarse class, a sub-class where one can be given, the evidence behind the decision and "
                "**where each decision came from**.",
            ],
            [
                "Input",
                "An object name (Sesame) or RA, Dec in degrees plus a radius; or a folder of catalogue files that were "
                "already collected (`--raw-dir`).",
            ],
            [
                "Coarse class",
                "`STAR`, `GALAXY`, `QSO` or `UNKNOWN` (the classifier abstains, and says why, when the evidence is "
                "weak or in conflict). **What decides the class is optical colour and morphology, WISE mid-infrared "
                "colours, Gaia astrometry and the Gaia DSC class probabilities.** Switching X-ray and radio off changed "
                "no coarse label (rule-ablation tests, version 2.51.0); they are used mainly for tags and sub-types. "
                "The fusion does have small learned weights for the radio and X-ray flux ratios, so a radio row that "
                "joins an object can move its class: correcting the radio position errors (2.64.0) changed 27 primary "
                'labels among 366,964 objects. It is not an "all-wavelength" classifier.',
            ],
            [
                "Provenance",
                "Every decision says whether it was copied from a catalogue (`CATALOG`), taken from another survey's "
                "classifier (`EXTERNAL_CLASSIFIER`), inferred from measurements by this program (`INFERRED`) or is "
                "missing (`NONE`). The accuracy of a look-up is the accuracy of the catalogue it came from.",
            ],
            [
                "Sub-classes",
                "Spectral types, white dwarfs, hot subdwarfs, ultracool dwarfs, red giants and AGB stars (carbon or "
                "oxygen rich), variable stars, pulsars, AGN and blazars, planetary nebulae, galaxy activity and "
                "more, plus five independent axes (physical state, variability, compact objects, extragalactic, "
                "phenomena). **Most sub-classes are catalogue look-ups**, see section 6.",
            ],
            [
                "Output",
                "`objects_summary.csv` (29 columns to read first, one row per independent detected object), "
                "`classified_objects.csv` (the full record; 1,587 and 2,457 columns in the NGC 4522 and COSMOS 2′ "
                "test fields at 2.61.4, depending on how many archives cover the field), "
                "`literature_only_entries.csv` (objects known only "
                "from NED or SIMBAD), stage CSVs, `catalog_coverage.json` and `pipeline_summary.csv`.",
            ],
            [
                "How to use",
                "Desktop app for Windows, macOS and Linux (no Python needed) or the command line "
                "`v2/pipeline.py`; other programs can call `find-objects` for the objects they want (JSON or CSV). See section 12.",
            ],
            [
                "Working rules",
                "Every threshold and rule needs a literature basis recorded in a code comment or a `LITERATURE*.md` "
                "note. Accuracy and speed are measured together; a change that costs one needs measurements for both.",
            ],
        ],
        widths=[0.17, 0.83],
    ),
    H3("Defaults changed in 2.64.0"),
    P(
        "Release 2.64 changes five defaults at once (approved as one bundle after each was measured alone). Every "
        "earlier behaviour is still available: with the four switch values in the last column the output is "
        "byte-identical to 2.63.0. Measurements of the five together are in section 7 and in "
        "`v2/WORK_REPORT_2026-12-01_bundle.md` (Korean)."
    ),
    TABLE(
        ["Default (2.64.0)", "What changes", "Measured", "Earlier behaviour"],
        [
            [
                "`V2_POSERR_UNITS=fixed`",
                "VLASS and NVSS position errors are read in their documented units (VLASS degrees, NVSS seconds of "
                "time); read as arcseconds before, they looked almost zero, so a radio row could become the anchor "
                "of an object",
                "27 primary labels changed among 366,964 objects (179 fields)",
                "`legacy`",
            ],
            [
                "`V2_ASSOC_AMBIG=same,nearest`",
                "a detection that two candidate objects claim almost equally is joined, not split off as a new "
                "object, when the two candidates are one object (anchors within 0.3″) or the nearest is within 0.3″ "
                "and the next at least three times farther; fewer fragment objects (COSMOS 2′: 1,146 to 1,137)",
                "26 deep COSMOS fields: AllWISE detections on the right object +14, GALEX +29 (COSMOS2020 truth); "
                "test-field labels 1 broken, 0 fixed",
                "`none`",
            ],
            [
                "`V2_LOWLAT_QSO=surveys2,lit_keep`",
                "at |b| < 20° a QSO label needs measurements from two different surveys, otherwise the object is "
                "`UNKNOWN` with the reading QSO kept as `secondary_class` (reason `LOWLAT_QSO_HELD`); QSO types from "
                "NED or SIMBAD are kept",
                "140 low-latitude confirmation cones: QSO labels that are not known quasars 159.2 to 73.7 per deg², "
                "known quasars found 95 to 96 of 143; spectroscopic quasars held back 0 of 32",
                "`off`",
            ],
            [
                "`V2_SPEC_Z=ned,warnings`",
                "a NED redshift counts as spectroscopic only when NED marks it spectroscopic and secure (a "
                "photometric estimate was read as spectroscopic before); SDSS and DESI redshifts with a warning flag "
                "do not count",
                "COSMOS 2′ field: 0 primary-label changes, 417 sub-class changes",
                "`legacy`",
            ],
            [
                "astroquery 0.4.12 (bound `<0.4.13` in `v2/constraints.txt`)",
                "NED is read through its current interface (N36.1); the legacy interface used before, and by app "
                "2.60.2, has not been updated since January 2026",
                "COSMOS 2′ field, all five together: 71 of 1,771 objects changed (49 primary labels); 60 of the 71 "
                "come from NED's new answers",
                "install astroquery 0.4.11 (frozen NED content)",
            ],
        ],
        widths=[0.2, 0.36, 0.3, 0.14],
    ),
    P(
        "The output gains the column `lowlat_qso_hold` in `classified_objects.csv` and `ambiguity_resolution` in "
        "`source_association.csv`. To reproduce results of 2.63 and earlier, set `V2_POSERR_UNITS=legacy "
        "V2_ASSOC_AMBIG=none V2_LOWLAT_QSO=off V2_SPEC_Z=legacy`."
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "2. Processing flow",
    FLOW(
        [
            (
                "Collect",
                "30 collectors in parallel (6 workers, a time budget per archive, a 3–5 s pause before every "
                "request, local cache, mirrors and fallback routes, footprint checks that skip archives that do not "
                "cover the field). A failed collector is recorded, not hidden.",
            ),
            (
                "1 Associate",
                "Detections of the same object are grouped: positional likelihood ratio with each catalogue's error "
                "model, epoch and proper-motion propagation, chance-coincidence probability. Brighter detections are "
                "placed first, so the result does not depend on the order of the input rows (2.61.0); a detection "
                "two candidates claim almost equally is joined when they are one object or one is clearly nearer "
                "(2.64.0).",
            ),
            (
                "2 Integrate",
                "One row per object, all original columns kept, units unified (AB magnitudes, mJy, redshift).",
            ),
            ("3 Features", "Colours, morphology, signal-to-noise, quality flags, per-catalogue quality confidence."),
            ("4 Evidence", "35 literature-based rules turn measurements into STAR / GALAXY / QSO evidence."),
            (
                "5 Coarse class",
                "Trained fusion (gradient-boosted trees plus a sign-constrained linear model), deterministic motion "
                "rule, one prior layer (position, magnitude, faint star:galaxy ratio), abstention.",
            ),
            (
                "6-7 Sub-classes",
                "Sub-classifiers and five independent axes, each with the measured precision of the rule.",
            ),
            (
                "Post-processing",
                "Large-galaxy fragments, duplicate PS1 detections, bright-star halos, unconfirmed detections, radio "
                "components, galaxy clusters, archive warnings, faint-quasar candidate flag, low-latitude QSO hold, "
                "high-confidence flag.",
            ),
        ]
    ),
    P(
        "Output: `objects_summary.csv` (summary), `literature_only_entries.csv`, `classified_objects.csv` (full record). "
        "Every stage also writes its own CSV into the work directory so intermediate products can be inspected."
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "3. Data sources (30 collectors)",
    TABLE(
        ["Kind", "Collectors", "Mainly provides"],
        [
            [
                "Astrometry",
                "Gaia DR3 (+ variability SOS, DSC, astrophysical parameters)",
                "parallax and proper motion (decisive evidence for stars), class probabilities, variability",
            ],
            [
                "Optical",
                "Pan-STARRS1 DR2, DESI Legacy Surveys DR10, SDSS DR18 imaging",
                "colours, morphology (point source or extended), faint-object machine-learning evidence (LS-GBM)",
            ],
            ["UV / infrared", "GALEX, 2MASS, AllWISE", "UV colour, near-infrared colour, mid-infrared AGN colours"],
            ["Radio", "LoTSS DR2, FIRST, NVSS, TGSS, VLASS", "radio flux, multi-component radio sources"],
            [
                "X-ray",
                "4XMM-DR13, Chandra CSC 2.0, eROSITA eRASS1",
                "X-ray to optical ratio (tags and sub-types), cluster gas",
            ],
            [
                "Spectroscopy",
                "SDSS DR18, DESI DR1 (+ FastSpecFit), LAMOST DR5",
                "spectral class (evidence), redshift, emission lines, stellar parameters",
            ],
            ["Time domain", "ZTF periodic variables", "variable-star sub-types"],
            [
                "Special lists",
                "ATNF pulsars, Roma-BZCAT, Suh 2021 AGB stars, Siena Galaxy Atlas, galaxy-cluster lists, MYStIX young stars, Galaxy Zoo DESI",
                "pulsar, blazar and AGB tags, large-galaxy sizes, cluster membership, young-star membership, galaxy morphology",
            ],
            [
                "Literature databases",
                "SIMBAD, NED (current NED interface N36.1 since 2.64.0)",
                "literature object types (low-weight evidence; objects known only from the literature are listed separately), redshifts",
            ],
        ],
        widths=[0.15, 0.45, 0.40],
    ),
    P(
        "If a key archive (Gaia, Pan-STARRS1, Legacy Surveys, AllWISE) cannot be queried, a warning is shown above the "
        "result table and the photometry-only high-confidence path is switched off. Section 10 describes the fallback "
        "routes."
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "4. Coarse classification (STAR / GALAXY / QSO)",
    H3("What actually decides the class"),
    P(
        "Rule-ablation tests (2.51.0; the same raw data classified with one rule group switched off) show which "
        "wavelengths do the work. Counts are objects whose label becomes right / wrong when the group is removed."
    ),
    TABLE(
        ["Switched off", "Bright fields (3,428 objects)", "COSMOS deep fields (28,194)", "Reading"],
        [
            ["Optical colour", "7 / 22", "935 / 1,895", "the backbone of the classification"],
            ["Optical morphology", "0 / 2", "55 / 87", "matters at the faint end"],
            ["WISE mid-infrared", "1 / 3", "3 / 22", "contributes; QSO recall 96 to 92 % without it"],
            ["Gaia astrometry", "2 / 4", "0 / 0", "not significant in these samples"],
            [
                "Gaia DSC",
                "3 / 3",
                "0 / 0",
                "no effect when Legacy Surveys is present (large effect when it is missing)",
            ],
            ["Variability", "0 / 1", "0 / 9", "small"],
            ["X-ray and radio", "0 / 0", "0 / 0", "**no contribution to the coarse class** (third confirmation)"],
        ],
        widths=[0.2, 0.22, 0.24, 0.34],
    ),
    P(
        "Gaia parallax and proper motion remain decisive evidence when they are significant (rule below), although "
        "removing them changed few labels in these samples. X-ray, radio and UV information is used for tags and "
        "sub-types."
    ),
    H3("Evidence rules (35 rows of `v2/Preprocess/classification_rules.csv`)"),
    TABLE(
        ["Group", "Rows", "Content"],
        [
            [
                "Spectroscopy (SPC)",
                "9",
                "SDSS, DESI and LAMOST spectral classes; confidence 1.0 or 0.5 by quality. Excluded from validation, where spectra are the truth",
            ],
            [
                "Optical (PS1, Legacy Surveys, SDSS)",
                "12",
                "morphology (PSF minus Kron, Tractor models), colour kNN, LS-GBM (gradient boosting fitted on 132,207 DESI spectra, 96.0 % accuracy on 14,447 held-out spectra), high-redshift QSO colour cut, PS1 variability",
            ],
            [
                "Astrometry (Gaia)",
                "4",
                "significant parallax or proper motion means a Galactic star; consistent with zero means extragalactic",
            ],
            ["Gaia DSC and variability", "2", "DSC class probability with its prior removed; Gaia variability"],
            ["WISE", "3", "mid-infrared AGN colours (Stern 2012, Assef 2018 R90) and a colour rule"],
            ["Radio and X-ray", "2", "radio strength, X-ray to optical ratio (linear features only)"],
            ["Lists (SGA, NED, SIMBAD)", "3", "large-galaxy catalogue, literature types (low weight)"],
        ],
        widths=[0.27, 0.08, 0.65],
    ),
    H3("How the evidence is combined"),
    UL(
        [
            "**Fusion:** gradient-boosted trees and a sign-constrained multinomial logistic model, each trained on the "
            "train split of the SDSS and DESI spectroscopic benchmarks, combined as a geometric mean. Evidence without "
            "training support (spectra, literature types) enters through literature prior weights. The test split is "
            "for reporting only.",
            "**Deterministic motion:** parallax or proper motion at 10σ or more with good quality means STAR, "
            "even against other evidence (extragalactic objects do not move).",
            "**One prior layer (2.52.0):** the probabilities are trained on a 1:1:1 class mix, so the real-sky class "
            "mix is applied once, before the decision (Saerens et al. 2002): a local Gaia-density position prior, a "
            "magnitude prior for QSOs, and a faint star:galaxy ratio counted from COSMOS2020 truth (4 % stars at "
            "r = 24). Before 2.52.0 the faint ratio was applied to the label only, so probability and label "
            "disagreed for 1,635 of 28,194 COSMOS objects.",
            "**Abstention:** the object is `UNKNOWN` with a reason when the top probability is below 0.50 or strong "
            "evidence conflicts (Chow 1970 reject option). `--min-confidence` raises the threshold.",
            "**Literature-only objects:** if the only basis is a NED or SIMBAD type, the type is shown with status "
            "`LITERATURE_LABEL` and no probability (a catalogue type is not a calibrated classifier output).",
        ]
    ),
    H3("Provenance of every decision"),
    P(
        "`CATALOG` (copied from a literature or spectroscopic list), `EXTERNAL_CLASSIFIER` (another survey's "
        "classifier: Gaia variability, ESP and DSC candidates, ZTF periodic list, Galaxy Zoo DESI), `INFERRED` "
        "(measured and inferred here), `NONE`. The coarse class is `CATALOG` only if removing the catalogue tags "
        "would change or remove the decision; if measurements alone give the same class it is `INFERRED`. The "
        "pipeline's own performance is therefore measured on `INFERRED` decisions."
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "5. Post-processing and result tables",
    TABLE(
        ["Step", "What it does", "Since"],
        [
            [
                "Large-galaxy grouping",
                "pieces inside an SGA-2020 D26 ellipse (HII regions, nuclei, arms) are grouped under the parent galaxy",
                "2.2.0",
            ],
            ["PS1 duplicates", "several PS1 measurements of one galaxy become parts of that galaxy", "2.34.0"],
            [
                "Bright-star halos",
                "single-catalogue artefacts around G < 16 stars are grouped under the star",
                "2.35.0",
            ],
            [
                "Unconfirmed detections",
                "objects seen only twice in PS1 and absent from the deeper Legacy Surveys, and Legacy-Surveys-only z-band detections without an r detection, are marked `UNCONFIRMED` (9 % of the latter have a COSMOS2020 counterpart, chance 3.5 %)",
                "2.30.0, 2.55.0",
            ],
            [
                "Radio components",
                "catalogue artefacts and lobes of radio galaxies are marked `RADIO_COMPONENT`",
                "2.31.0",
            ],
            ["Galaxy clusters", "brightest cluster galaxy and spectroscopic-redshift membership", "2.32.0"],
            ["Solar-system objects", "PS1 flag and SDSS motion", "2.29.0"],
            [
                "Low-latitude QSO hold",
                "at |b| < 20°, a QSO label measured by only one survey becomes `UNKNOWN` (status `LOW_CONFIDENCE`) with `secondary_class = QSO`, reason `LOWLAT_QSO_HELD` and the column `lowlat_qso_hold`; QSO types from NED or SIMBAD are kept (section 8)",
                "2.61.3, default 2.64.0",
            ],
            [
                "Faint-quasar candidate",
                '22 ≤ LS r < 24, not labelled QSO, `p_qso` ≥ 0.1: `secondary_class = QSO` with reason `FAINT_QSO_CANDIDATE`; the primary label is untouched; shown grey as "QSO?" in the app. A lead, not a classification (section 8)',
                "2.58.0",
            ],
            [
                "Archive warning",
                "failed collectors and what is lost are written to `catalog_coverage.json`, the app banner and the `run_archives_status` / `run_archives_missing` columns of every row; only `complete` is a complete run, so a CSV passed on without the app still says it was degraded",
                "2.36.0, 2.57.0",
            ],
            [
                "High-confidence flag",
                "`high_confidence` with its reason: confirmed by a spectrum or an estimated real-sky purity of at least 98 %. Objects with the faint-quasar flag get no photometric high confidence (spectroscopic stays)",
                "2.36.0, 2.59.0",
            ],
        ],
        widths=[0.2, 0.68, 0.12],
    ),
    P(
        "`objects_summary.csv` is the file to read first (one row per independent object detected by a survey; large-galaxy "
        "pieces and NED/SIMBAD-only entries are kept out of it). `classified_objects.csv` is the full record."
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "6. Sub-classification and independent axes",
    P(
        "Sub-classes are decided per primary class, each with a stated basis and the precision of its rule measured "
        "on independent truth where such truth exists. Five independent axes (physical state, variability, compact "
        "objects, extragalactic, phenomena) are judged separately and each says UNKNOWN when it has no basis."
    ),
    TABLE(
        ["Mostly look-ups (`CATALOG`, `EXTERNAL_CLASSIFIER`)", "Inferred here (`INFERRED`)"],
        [
            [
                "SIMBAD MK spectral types and LAMOST / SDSS templates; ATNF pulsars; Roma-BZCAT blazars; HASH and Acker "
                "planetary nebulae; supernova lists; Suh 2021 AGB stars; Gaia SOS (RR Lyrae, Cepheids) and Gaia "
                "variability classes; ZTF periodic variables; Galaxy Zoo DESI morphology",
                "photometric spectral type (Gaia BP-RP and temperature on the Pecaut and Mamajek sequence); luminosity "
                "class from parallax; AGB chemistry (carbon or oxygen) from a photometric model; white-dwarf, hot-subdwarf "
                "and red-giant gates from the Gaia HR-diagram position; galaxy activity from WISE W1-W2 and W2-W3, GALEX "
                "NUV-r and emission-line ratios (WHAN, BPT) from the spectra; light-profile type; AGN and QSO tags",
            ]
        ],
        widths=[0.5, 0.5],
    ),
    TABLE(
        ["Measured on independent truth", "Result", "Note"],
        [
            [
                "Mira / Cepheid / RR Lyrae / long-period variables",
                "94.8 / 93.2 / 82.4 / 63.6 %",
                "random independent truth, 250 per class (ALGORITHM section 7)",
            ],
            ["Planetary nebulae", "89.2 %", "same cross-validation"],
            ["AGB chemistry (carbon / oxygen)", "95.8 %", "photometric model"],
            [
                "Red giant branch / AGB, sequence match",
                "51.7 / 42.4 %",
                "the two cannot be separated without asteroseismology, so they are merged into `RED_GIANT` in the physical-state axis",
            ],
            [
                "Pulsars",
                "0.4 % (cross-validation), 21.6 % recall (separate benchmark)",
                "the truth set has almost no TGSS-NVSS pairs; pulsar tags are mostly ATNF look-ups",
            ],
            [
                "520 literature-confirmed objects, 52 types, 10 each (2.47.0)",
                "blind: coarse class 89.5 %, sub-type 45.8 %; full: 87.9 % / 55.0 %",
                "blind = spectra and literature lists removed from the evidence. Fixes were made after seeing failures on these objects, so they are cases, not statistics",
            ],
        ],
        widths=[0.38, 0.28, 0.34],
    ),
    P(
        "**X-ray rules that were tested and not adopted (2.56.0).** (1) The Rodriguez et al. 2024 F_X/F_opt line "
        "recovers 101/135 = 75 % of accreting binaries but calls 9/126 = 7.1 % of SDSS spectroscopic stars accretors; "
        "applied to the 4XMM × Gaia galaxy sample the precision ceiling is about 0.80. (2) The Lin et al. 2012 "
        "F_X/F_IR star rule keeps 162/209 = 78 % of spectroscopic stars but calls 22–32 % of X-ray binaries stars. "
        "Neither was added."
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "7. Performance of the coarse classifier",
    P(
        "Accuracy counts an abstention as wrong. Intervals are 95 % intervals from a bootstrap over regions (or sky "
        "cells), not over objects. Each row names its sample, because the samples differ a lot."
    ),
    TABLE(
        ["Test", "Version", "Result", "Sample and caveat"],
        [
            [
                "**Locked test set C** (60 regions, 12′ radius, list locked by SHA-256, scored once per release, aggregate only, expected result committed first)",
                "2.64.0",
                "**99.65 %** (99.40–99.85), 3,170 objects",
                "Regions never used in development (59 hold truth objects). About 95 % of the truth are stars (always answering STAR scores 95.24 %), 144 galaxies and 7 QSOs: **little information on galaxies and QSOs**. On the 97.6 % of objects that have a Gaia DSC class, DSC alone scores 99.55 % and the pipeline 99.81 %. 11 errors (6 stars, 4 galaxies, 1 QSO), the same accuracy as at 2.52.0, 2.60.4 and 2.61.0 (99.65 %, 11 errors each); every pass criterion fixed before the scoring was met (balanced accuracy 94.25 %, recall STAR / GALAXY / QSO 99.80 / 97.22 / 85.71 %). The 2.64.0 defaults are hardly visible here: the input is blind (no NED, no spectra) and the low-latitude truth is stars only. By region pool: low latitude 99.89 % (11 regions, 879 objects, all stars), south 99.08 % (218), LAMOST sky 99.61 % (2,073).",
            ],
            [
                "**Sky-spread SDSS spectroscopic benchmark** (objects in 355 cells of a 768-cell equal-area grid)",
                "2.51.3",
                "**93.79 %** (93.24–94.30), 9,999 objects",
                "All objects unseen in training; 3,333 per class, so the class mix is artificial; SDSS spectroscopic targets only. Recall STAR / GALAXY / QSO 98.7 / 98.5 / 84.1 %. **r > 21: 87.99 %** (QSO recall 71.6 %, star precision 69.9 %). |b| < 20°: 96.09 % but only 32 galaxies and 49 QSOs. Labels unchanged by 2.52.0.",
            ],
            [
                "**COSMOS deep fields**, HST/ACS truth (galaxy morphology plus SED, Weaver et al. 2022)",
                "2.51.0",
                "94.31 % against 91.09 % for always answering GALAXY, 28,194 objects",
                "Nine fields, faint objects (hard end); no QSOs in this truth; truth exists only where HST/ACS covers the field. Before the 2.52.0 prior layer. (The 2.52.0 report of the same fields counts 28,195 objects and 94.30 %.)",
            ],
            [
                "COSMOS test fields after the prior layer",
                "2.52.0",
                "**96.36 %** (was 94.48 %), ECE 0.37 % (was 1.52 %), 12,245 objects",
                "Prior counted on separate calibration fields (split rule fixed before the results). Cost: COSMOS r > 23 star recall 81 to 65 %, precision 47 to 64 % (stars are about 5 % there).",
            ],
            [
                "COSMOS, **17 new fields**, confirmation only (nothing tuned on them)",
                "2.60.1 code",
                "96.68 % and 96.75 % (two halves, 16,057 and 16,757 objects), ECE 0.37 and 0.33 %",
                "Odd / even field split by field number. The always-GALAXY baseline was not recomputed for these fields (91.09 % for the first nine).",
            ],
            [
                "Independent blind fields, sets A and B (200 regions each, 3.5° apart)",
                "2.46.0",
                "99.30 % and 99.33 % (24,663 objects together)",
                "**Development sets**: about 15 releases were built while looking at them (set B was scored once unseen, 98.6 % at 2.40.2). Blind = spectroscopic and literature lists removed from the evidence.",
            ],
            [
                "Set B, the 2.64.0 defaults against the earlier ones (same raw data, 78 regions)",
                "2.64.0",
                "99.008 % against 99.067 %, 3,428 objects",
                "1 label fixed, 3 broken (exact McNemar p = 0.625); balanced accuracy 96.65 % against 97.33 % (one WiggleZ QSO became GALAXY, QSO recall 94.0 % against 96.0 %). All four changes are association changes at |b| ≥ 20°.",
            ],
            [
                "Old SDSS / DESI spectroscopic benchmarks, test split",
                "2.52.0",
                "97.99 % (n = 1,991) / 90.33 % (n = 962)",
                "**Not representative:** class-balanced, concentrated in 84 SDSS plates (7 for galaxies), about 4 points higher than the sky-spread benchmark. Kept for the fusion-training lineage.",
            ],
        ],
        widths=[0.25, 0.09, 0.22, 0.44],
    ),
    UL(
        [
            "**Bright sky:** stable. The locked set shows 99.65 % on a sample that is mostly stars; on the objects "
            "Gaia DSC covers the pipeline scores 99.81 % and DSC alone 99.55 %, so it says little about galaxies and "
            "QSOs.",
            "**Faint end (r > 21) and QSOs are weak,** see section 8.",
            "**Probabilities** are calibrated where they were measured (high-latitude COSMOS and set B regions, ECE "
            "0.37 %, `coarse_probability_calibrated = True` since 2.52.0); not for faint QSO probabilities and not "
            "for dense low-latitude fields at r > 20, where there is no truth.",
        ]
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "8. Limits at the faint end",
    UL(
        [
            "**r > 22 high-confidence GALAXY is little more than the base rate.** The flag requires an estimated "
            "real-sky purity of at least 98 % (threshold 0.6 at r > 22) and it holds: purity 0.983 (84 % lower bound "
            "0.982) on the 17 new COSMOS fields (24,169 flagged objects), 0.982 on the first nine. But faint objects "
            "are mostly galaxies anyway (stars are 5 % of the COSMOS2020 truth at r > 23 and 4 % at r = 24), so the "
            "flag adds only a few points over the base rate: it says the label is as reliable as the prior, not that "
            "this object was individually identified.",
            "**Faint stars are uncertain.** COSMOS r > 23: star recall 65 %, precision 64 % (2.52.0); SDSS sky "
            "benchmark r > 21: star precision 69.9 %. The faint-star truth sample is small, so some magnitude bins "
            "cannot prove a high-confidence star label.",
            "**Type-1 AGN recall by magnitude.** The QSO label recovers 96 % of X-ray-selected (Chandra COSMOS Legacy) "
            "type-1 AGN at r < 21, 76 % at 21–22, 19 % at 22–23 and 6–7 % at 23–24 (nine fields, 2.56.0 and "
            "its reproduction in 2.58.0); 20 % over 22–24 on the 21 fields not used "
            "to choose the candidate threshold. Galaxies outnumber quasars by hundreds to one there, so the posterior "
            "rarely exceeds 0.5.",
            '**The "QSO?" candidate flag** (threshold 0.1, chosen on five calibration fields), measured on the 21 '
            "deep COSMOS fields not used to choose it: **purity 29/119 = 24 % (Wilson 18–33 %)**, "
            "**recall 47/97 = 48 % (39–58 %)**. Purity counts only candidates that lie where HST/ACS covers the "
            "field (the nearest COSMOS2020 row within 1.0″ has F814W photometry), because the COSMOS2020 star and "
            "galaxy classes exist only there (without this the new fields read 0.357). The truth is X-ray selected, "
            "so purity is a lower bound; nine candidates inside the ACS area have no COSMOS2020 row, and counting "
            "them all as false would give 29/128 = 23 %. Three of four candidates are something else. It is a lead that needs a spectrum or X-ray / variability data.",
            "**`p_qso` is under-confident at 22 ≤ r < 24.** In deep COSMOS the observed type-1 fraction is above "
            "the mean `p_qso` in every probability bin (0.05–0.1: 0.15 against 0.07; 0.1–0.2: 0.20 against "
            "0.14; 0.3–0.5: 0.57 against 0.38). The 2.52.0 calibration (ECE 0.37 %) does not cover these "
            "probabilities.",
            "**Known inconsistency of the r > 22 QSO prior.** The prior for QSO at r > 22 (`PI_QSO` = 0.0011) is "
            "not the real-sky fraction: its numerator is the literature density of one magnitude bin (22 to 23) and "
            "its denominator all objects from r = 22 on, so it is 3–7 times lower than the fractions measured in deep "
            "COSMOS (0.51–0.81 % at 22–23, 0.23–0.33 % at 23–24). Two corrected variants broke COSMOS2020 labels "
            "without fixing any and worsened ECE and NLL, so the prior was not changed; the faint quasar is treated as a candidate flag instead.",
            "**Quasars are not recovered at r ≥ 24:** none of 33 X-ray-selected type-1 AGN there received the QSO "
            "label (deep COSMOS, 2.56.0), and the candidate flag is applied only at 22 ≤ r < 24 because no truth "
            "measures its purity fainter. Stars and galaxies at r ≥ 24 are still labelled.",
            "**Many faint objects have only a literature type:** in the COSMOS 2′ "
            "field 2,361 of 3,621 objects carry only a NED or SIMBAD type, shown without a probability (2.54.0).",
            "**Quasars at low Galactic latitude (|b| < 20°) are mostly missed and false QSO labels are common.** "
            "Recall of known quasars was 57 % (86/150) in 169 calibration cones, and 10 % at |b| < 5° (2.61.2, an "
            "upper bound: the quasars were selected with PS1 and AllWISE). QSO labels on objects that are not known "
            "quasars had a density of 144.3 per deg² there. The 2.64.0 hold (section 5) brings this to 78.9 per deg² "
            "(calibration) and 73.7 (140 confirmation cones, from 159.2) while known quasars found go from 86 to 89 "
            "of 150 and from 95 to 96 of 143; the remaining false QSO labels are still far above the true quasar "
            "density, so a low-latitude QSO label needs other confirmation.",
            "**Legacy Surveys rows without optical bands give false QSO labels, at any latitude.** Where DR10 has no "
            "r-band image (11.4 % of the DR10 South area, 5.1 % at |b| > 45°), the QSO magnitude prior and the faint "
            "star:galaxy prior, which both need an r magnitude, are not applied and the infrared colours alone "
            "call many faint galaxies QSO: 4,704 QSO labels per deg² (to z ≈ 22.7) in 60 blind 4′ cones on bricks "
            "without r, 15 times the literature quasar density of 304 per deg² and 17 times that of nearby cones "
            "with r (2.62.27; 4,408 in a third sample, 2.62.31). The 2.64.0 defaults do not change "
            "this; corrections are measured but not yet a default.",
        ]
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "9. How it is validated",
    UL(
        [
            "**Blind independent fields.** Truth comes from spectroscopic surveys that were not used for training "
            "(LAMOST, 2QZ/6QZ, 2SLAQ, 2dFGRS, 6dFGS, WiggleZ, RAVE, APOGEE, Gaia-ESO and others); in the blind run "
            "the spectroscopic and literature catalogues are removed from the evidence, so the truth cannot leak. "
            "Sets A and B are now development sets.",
            "**Locked test set C.** 60 regions at least 3.5° from sets A, B and COSMOS (59 of them hold truth "
            "objects); the list is locked by SHA-256 and the workflow refuses to run if it changes. It is scored "
            "**once per release, aggregate only**, with no tuning on its number, and not at all when a core archive "
            "failed in more than 10 % of the regions. Since 2.64.0 the expected result and the pass criteria are "
            "committed before the scoring (`v2/benchmark/LOCKED_TEST_SET_C_PREREG_2.64.0.md`).",
            "**Sky-cell split benchmark.** SDSS spectra in 355 cells of a 768-cell equal-area grid, split into "
            "train, calibration and test by cell, objects used for tuning removed.",
            "**COSMOS deep fields** with HST/ACS truth and Chandra COSMOS Legacy AGN. Odd-numbered fields calibrate, "
            "even-numbered test (rule fixed before results); the 17 added fields are confirmation only (list locked "
            "by SHA-256).",
            "**Statistics.** Bootstrap over fields or cells for the intervals, Wilson intervals for proportions, exact "
            "McNemar test for paired changes, balanced accuracy, ECE and NLL for probabilities.",
            "**Baselines always reported:** the majority class, Gaia DSC alone, a single gradient-boosted classifier. "
            "(The single classifier won on the spectroscopic benchmarks in all 14 cases and on the sky-spread SDSS "
            "targets, but lost on real-sky COSMOS by 2.6 points, p below 1e-80, so it is not the default: success on "
            "spectroscopic targets does not carry over to the real sky.)",
            "**Archive-health gate.** Scoring stops when the key archives are down, so the single look at a release "
            "is not spent on a degraded run.",
            "**Defaults are changed together and measured together.** The five 2.64.0 defaults were run on the same "
            "raw data as the earlier defaults and as each switch alone (three practical fields, 26 deep COSMOS "
            "fields, 309 low-latitude cones, set B), and every object that changed was checked for interactions "
            "between the switches; none contradicted the single-switch measurements "
            "(`v2/benchmark/bundle_2_64/`).",
        ]
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "10. Operation: speed, archives and failures",
    H3("Time and requests, first search of a new field (cold cache)"),
    P(
        "Measured on 2026-11-24 for three fields (NGC 4522 2′, COSMOS 2′, Galactic plane 1′) with the "
        "cache switched off and an empty VizieR cache; every request waits 3–5 s first (project rule), so run time "
        "is set mainly by the number of requests."
    ),
    TABLE(
        ["Code", "End to end", "Collection (mean)", "Archive requests"],
        [
            ["2.60.2", "128–235 s (6 runs)", "124–231 s (173 s)", "71–87 (mean 80.5)"],
            ["2.60.1, before the request reduction", "160–304 s (9 runs)", "154–274 s (227 s)", "82–113 (mean 93.7)"],
        ],
        widths=[0.34, 0.24, 0.22, 0.20],
    ),
    UL(
        [
            "Classification adds 4–39 s depending on the number of objects (about 38 s for the roughly 3,600 "
            "objects of the COSMOS field).",
            "The spread between repeats of the same code (154–274 s) comes from VizieR mirrors that were unstable "
            "that day (see the dated notes below); the 24 % faster mean is a direction, not a precise figure.",
            "Searching the same field again uses the local cache (11–46 s end to end, measured at 2.54.0). Later "
            "searches in one session need 48–51 requests and none goes to a mirror known to be dead.",
            "Since 2.62.20 an empty VizieR cone costs one request instead of two: the VizieR collectors needed 31 % "
            "fewer requests on the same three fields (255 to 177 and 249 to 171 in two repeats, CfA mirror) with "
            "identical answers. End-to-end time has not been measured again since 2.60.2.",
        ]
    ),
    H3("Dependence on external archives and what happens when one fails"),
    P(
        "The program is only as available as the archives it queries; results change with archive state, and a "
        "degraded run is marked rather than hidden. Fallback routes:"
    ),
    TABLE(
        ["Archive", "Fallback"],
        [
            [
                "VizieR (CDS)",
                "official mirrors in order; empty answers are confirmed, database-error and truncated answers are asked again at the next mirror, mirrors that lack a catalogue move to the back for 24 h; dead mirrors are remembered across searches",
            ],
            [
                "SIMBAD",
                "one direct TAP query for cone and types (and one for references); Harvard mirror if Strasbourg fails; astroquery path if SIMBAD rejects the query",
            ],
            [
                "Gaia (ESA)",
                "if the archive returns its maintenance page, the VizieR copy is used at once; columns the copy lacks are named in the warning and in `run_archives_missing`",
            ],
            ["Pan-STARRS1 (MAST)", "VizieR DR2 copy (objects with two detections are missing)"],
            [
                "Legacy Surveys (Data Lab)",
                "viewer catalogue (`cat.fits`, up to 20′) is asked as well when Data Lab is slow (30 s) or fails, and the first answer is used (DR10 South); for DR9 North it is used only after Data Lab failed, without the DR9 North i band, and the run is marked degraded so `--retry-failed` can ask again",
            ],
            ["ATNF pulsars (HEASARC)", "VizieR copy after 30 s"],
            [
                "Any non-key collector",
                "a failure is remembered for 10 minutes for that cone so it is not waited for again",
            ],
        ],
        widths=[0.25, 0.75],
    ),
    UL(
        [
            "**Marking a degraded run:** warning band in the app, `catalog_coverage.json`, and `run_archives_status` / "
            "`run_archives_missing` on every result row. Only `complete` is a complete run.",
            "**Asking again:** `python v2/pipeline.py --work DIR --retry-failed` asks only the key archives that failed in "
            'the last search (`all`: every failed one) and classifies again; the app has an "Ask failed archives again" button.',
            "**Footprints:** archives that do not cover the field are not asked (NVSS, VLASS south of −40°, TGSS "
            "south of −53°, eRASS1-DE outside its half of the sky, LoTSS DR2 south of +16°, FIRST outside its two "
            "areas, DESI outside its tile list, MYStIX outside its 20 regions).",
            "**Bulk use is limited:** about 2–4 minutes per field (128–235 s end to end for the 1–2′ test fields "
            "in the table above) and dependent on external services.",
        ]
    ),
    H3("Dated notes (not permanent facts)"),
    UL(
        [
            "**2026-11-11:** VizieR answered 404 and NOIRLab 502 for hours; every field run of that day lost AllWISE / "
            "2MASS or Legacy Surveys. This is why the locked-set scoring has an archive-health gate.",
            "**From 2026-11-15:** CDS Strasbourg (SIMBAD and the main VizieR server) returned 404 or timed out "
            "after a CDS security incident. The mirror and fallback routes above were built or tightened in response, and "
            "the 2026-11-24 timings were measured in this state.",
            "**2026-11-25 to 12-02 (announced):** the Gaia ESA archive is down for the Gaia DR4 release; Gaia data "
            "then come from the VizieR copy, which lacks some columns. DR4 is expected to need re-validation of every "
            "Gaia-dependent rule.",
            "**Since January 2026:** NED's legacy web interface, which astroquery 0.4.11 (and app 2.60.2) uses, "
            "returns content that is no longer updated. 2.64.0 reads the current interface (N36.1) through "
            "astroquery 0.4.12; NED answers therefore differ from those of earlier versions.",
        ]
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "11. What is not claimed",
    UL(
        [
            "**No novelty over Gaia DSC on the bright sky.** On the locked set the pipeline reaches 99.81 % where "
            "Gaia DSC alone reaches 99.55 % on the same objects. No independent scientific result is claimed yet; the "
            "contribution is the integration, the provenance, the validation design and the measured limits.",
            "**No calibrated QSO probabilities at the faint end** (22 ≤ r < 24 is under-confident; at r ≥ 24 "
            "quasars are not recovered, 0 of 33 type-1 AGN, and no truth measures the candidate flag there).",
            "**Not a bulk-processing tool**, and not a replacement for a spectrum: sub-classes are mostly look-ups "
            "of other people's catalogues, and the pipeline's own sub-type recovery without spectra or literature "
            "lists is 45.8 % on the 520-object check (2.47.0).",
            "**Not validated** for stars and galaxies in dense low-latitude fields at r > 20 (no truth there); "
            "for low-latitude quasars there is only the measurement in section 8, which shows them weak.",
            "**Development-set numbers** (sets A and B, the 520 objects, COSMOS fields used for calibration) are "
            "not unbiased; the unbiased ones are the locked set C and the COSMOS confirmation fields.",
        ]
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "12. Running it",
    P(
        f"**Desktop app (no Python needed).** Download the zip for Windows or Linux from the [release page of {APP_VERSION}]({APP_URL}); "
        f"the latest macOS build is [{PROGRAM_VERSION}]({RELEASE_URL}) ([all releases]({REPO}/releases)). "
        "Unpack it and run `FindingObjects` (`FindingObjects.exe` on Windows). The Linux app needs glibc 2.35 or newer (Ubuntu 22.04, Debian 12). "
        "Search by object name or coordinates plus a radius, or double-click the map. The app has a sortable and "
        "filterable result table, an object panel with probabilities, evidence, sub-classes and links, a sky map "
        "(high-confidence objects have a gold ring), the archive warning band, bookmarks (Ctrl+D, Ctrl+B) and a log "
        "(Ctrl+L). Every build is tested offline on its system before a release."
    ),
    P(
        "**Find objects (Ctrl+F, app 2.73.0).** Type conditions such as `QSO, r < 21, P(QSO) > 0.9`; the window sorts the objects that fulfil them "
        "and saves them as CSV with the columns of the catalogues you choose. It looks in the displayed results or searches around several names or "
        "coordinates, one after the other. It is not an all-sky search."
    ),
    P(
        "**Apparent colour and real spectrum (app 2.65.0).** The sky map can paint each glyph with the object's apparent "
        "colour (`Colour by`; the default stays the class colours), and the Spectrum tab shows the real spectrum "
        "(SDSS, DESI DR1, LAMOST, Gaia XP) of the selected object with element lines. Nothing is fetched during a search; "
        "selecting an object makes one request, at least 3 s after the previous one to the same service. "
        "**The apparent colour is an approximation built from four filter magnitudes: the typical error is Delta E "
        "about 3 for stars (barely visible), larger for M-type stars (about 8) and galaxies (about 10).** "
        "An object that none of Legacy Surveys, Pan-STARRS1 and SDSS covers, and a star saturated in Legacy Surveys, gets no colour (a hollow glyph): "
        "the Gaia colour that could stand in was measured at Delta E about 8 (median, 100 saturated stars) and about 15 (median, 56 stars that only Gaia could colour) and is not used. "
        "A line is drawn solid, with its S/N, only if the survey's own catalogue fit of that line has S/N of at least 3; "
        "every other line, and every absorption line, is an expected position (dotted). "
        "Gaia XP spectra are marked experimental. The classification output is the same with or without these displays."
    ),
    P(
        "**From source** (`v2/app/requirements.txt` applies the upper bounds of `v2/constraints.txt`, for example "
        "astroquery below 0.4.13):"
    ),
    CODE("pip install -r v2/app/requirements.txt\npython v2/app/qt_app.py"),
    P("**Command line:**"),
    CODE(
        "# collect around a position and classify (needs archive access)\n"
        "python v2/pipeline.py --ra 188.4155 --dec 9.1751 --radius 0.5 --work runs/ngc4522\n"
        "\n"
        "# classify catalogue files that were collected before\n"
        "python v2/pipeline.py --raw-dir v2/rawdata --work runs/ngc4522\n"
        "\n"
        "# after a run that lost an archive: ask only the failed key archives again\n"
        "# (add 'all' to ask every failed archive)\n"
        "python v2/pipeline.py --work runs/ngc4522 --retry-failed"
    ),
    P(
        "`--radius` is in arcminutes. Start with `objects_summary.csv` in the `--work` directory; "
        "`classified_objects.csv` is the full record and `pipeline_summary.csv` has the time of each stage."
    ),
    P(
        "**From another program (2.74.0).** One command finds the objects that fulfil typed conditions, around names or coordinates or in earlier results, "
        "and writes them to standard output as JSON or CSV. It needs no window system. Exit codes tell a complete answer (0) from an unusable request (2) "
        "and an incomplete answer (3). Full description and examples (Python, PowerShell): [`v2/COMMAND_LINE.md`](v2/COMMAND_LINE.md), in Korean."
    ),
    CODE(
        "# search the sky (needs archive access)\n"
        'python v2/find.py "QSO, r < 21, P(QSO) > 0.9" --target "NGC 4522" --radius 5\n'
        "\n"
        "# look in the results of an earlier search, no archive access\n"
        'python v2/find.py "GALAXY, W1-W2 > 0.8" --results runs/ngc4522 --format csv --out agn.csv'
    ),
    P(
        "In the packaged app the same command is `find-objects` (`find-objects.exe` on Windows), next to `FindingObjects`; it is in builds from 2.74.0 on."
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "13. Code layout and development",
    TABLE(
        ["Location", "Role"],
        [
            [
                "`v2/Get_data/`",
                "the 30 collectors, parallel execution and time limits (`controller.py`), cache, request pause and mirrors (`throttle.py`), footprints (`footprint.py`)",
            ],
            [
                "`v2/Preprocess/`",
                "stages 1–5 (association, integration, features, evidence, coarse class), rule table, fusion weights, literature notes",
            ],
            [
                "`v2/Classifier/`",
                "sub-classification (`subclass.py`), the five axes, per-axis calibration, high-confidence table",
            ],
            ["`v2/*.py`", "`pipeline.py`, `find.py` (the command for other programs) and the post-processing modules"],
            ["`v2/app/`", "PySide6 app and PyInstaller packaging"],
            [
                "`v2/benchmark/`",
                "truth sets, preserved catalogue features, evaluation, training, independent-validation and purity scripts",
            ],
            ["`.github/workflows/`", "data collection and validation (manual runs), app build and release"],
            [
                "`v2/document/`",
                "this overview (`overview_content.py`, `build_overview.py`), the 12-slide deck (`deck_content.py`, `build_deck.py`), the paper list, older documents",
            ],
        ],
        widths=[0.25, 0.75],
    ),
    UL(
        [
            "**Literature first:** a rule or threshold is changed only after its basis is recorded (code comment or "
            "`LITERATURE*.md`; classified paper list: [`v2/document/PAPERS.md`](v2/document/PAPERS.md)).",
            "**Adoption rule:** a change without a significant gain on benchmarks and independent truth is not "
            "adopted (GALEX UV, the u band and PS1 variability were measured and rejected).",
            "**Versions:** every merge raises `v2/VERSION` and adds a row with changes, reasons and measurements to "
            "`v2/CHANGELOG.md`; work reports (`v2/WORK_REPORT_*.md`) record the design reasons and the alternatives dropped.",
            "**Tests:** 913 pytest tests at 2.64.1 (preprocessing, classifier and app; the app tests need "
            "PySide6), run on every pull request. Benchmarks reproduce offline from the preserved catalogue features. "
            "Anything that needs the archives runs as a GitHub Actions workflow and returns its results as a commit.",
        ]
    ),
    CODE(
        "# tests\n"
        "cd v2 && python -m pytest -q Preprocess/tests Classifier/tests app/tests\n"
        "\n"
        "# code style (pyproject.toml)\n"
        "black v2\n"
        "\n"
        "# rebuild README.md and the overview PDF from overview_content.py\n"
        "python v2/document/build_overview.py"
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "14. Licence and third-party data",
    UL(
        [
            "Code: MIT licence, see [`LICENSE`](LICENSE).",
            "**No catalogue data are bundled.** The program queries the archives when it runs. The repository holds only "
            "small derived files (for example the DESI DR1 tile centres used to skip the DESI archives, prior tables "
            "counted from COSMOS2020, fusion weights) and, for the benchmarks, preserved feature files. An optional "
            "feature, off by default (turn it on with `V2_LOCAL_LISTS=all`), lets the user's own computer keep two small "
            "VizieR tables in its cache after one first-use download; nothing is shipped.",
            "Third-party components of the app (Qt / PySide6 under LGPLv3, Python, NumPy, pandas, Astropy, astroquery, "
            "PyVO, Requests, PyInstaller) and the terms of the data services are listed in "
            "[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) (in Korean).",
            "When you publish results, follow the citation and acknowledgement requirements of each survey you used.",
        ]
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "15. Other documents",
    TABLE(
        ["Document", "Language", "Content"],
        [
            [
                "[`v2/ALGORITHM.md`](v2/ALGORITHM.md)",
                "Korean",
                "the classification algorithm in detail, stage by stage",
            ],
            ["[`v2/CHANGELOG.md`](v2/CHANGELOG.md)", "Korean", "changes, reasons and measurements per version"],
            [
                "[`v2/STATUS_2026-11-12.md`](v2/STATUS_2026-11-12.md)",
                "Korean",
                "state of the classifier after the first locked-set scoring, and the directions drawn from it",
            ],
            [
                "[`v2/benchmark/LOCKED_TEST_SET_C.md`](v2/benchmark/LOCKED_TEST_SET_C.md)",
                "English",
                "protocol and scores of the locked test set",
            ],
            [
                "`v2/WORK_REPORT_*.md`",
                "Korean",
                "work reports: results, errors and the design reasons and dropped alternatives",
            ],
            [
                "`v2/Preprocess/LITERATURE.md`, `v2/Classifier/LITERATURE_*.md`",
                "English",
                "the literature basis of the rules and thresholds",
            ],
            [
                "`v2/LITERATURE*.md`",
                "Korean (citations in English; `LITERATURE_REVIEW_2026-10.md` mostly English)",
                "literature surveys behind later changes (dated)",
            ],
            [
                "[`v2/document/OVERVIEW_v2.36.1.pdf`](v2/document/OVERVIEW_v2.36.1.pdf)",
                "Korean",
                "the previous overview (version 2.36.1, 2026-10-23); its figures are out of date",
            ],
            [
                "[`v2/document/PIPELINE_STACK_v2.44.0.pdf`](v2/document/PIPELINE_STACK_v2.44.0.pdf) "
                "([PPTX](v2/document/PIPELINE_STACK_v2.44.0.pptx))",
                "English",
                "**the v2.44.0 deck** (drawn by hand, 2026-11-01), replaced by the generated deck linked at the top; **not updated since version 2.44.0**, so its headline figures (29 archives, 36 + 2 rules and models, 99.16 % blind accuracy, 141 tests) are out of date",
            ],
            [
                "[`v2/document/OVERVIEW_v2.60.2.pdf`](v2/document/OVERVIEW_v2.60.2.pdf), "
                "[`v2/document/PIPELINE_STACK_v2.60.2.pdf`](v2/document/PIPELINE_STACK_v2.60.2.pdf)",
                "English",
                "the overview and deck of program version 2.60.2 (2026-11-24), before the 2.64.0 defaults",
            ],
            [
                "[`v2/DEPENDENCIES.md`](v2/DEPENDENCIES.md)",
                "Korean",
                "why each dependency bound in `v2/constraints.txt` is there (astroquery and NED)",
            ],
        ],
        widths=[0.47, 0.11, 0.42],
    ),
)

# ---------------------------------------------------------------------------------------------------------------
section(
    "Where the numbers come from",
    P(
        "Paths are relative to the repository root. All figures were read from these files at version 2.64.1; a "
        "figure measured on an earlier version names that version in the text."
    ),
    TABLE(
        ["Figure", "File"],
        [
            [
                "30 collectors; 35 evidence rules; 29 summary columns; 913 tests",
                "`v2/Get_data/controller.py` (COLLECTORS); `v2/Preprocess/classification_rules.csv`; `v2/summary.py`; `pytest` run of 2.64.1",
            ],
            ["1,587 / 2,457 columns of `classified_objects.csv`", "`v2/CHANGELOG.md` row 2.61.4"],
            [
                "Locked set C (scores, baselines, composition, 59 regions with truth); its pre-registration",
                "`v2/benchmark/LOCKED_TEST_SET_C.md`; `v2/benchmark/locked_c/`; `v2/benchmark/LOCKED_TEST_SET_C_PREREG_2.64.0.md`; `v2/benchmark/doc_claims/`",
            ],
            [
                "The 2.64.0 defaults and their measurements (practical fields, deep COSMOS, low latitude, set B A/B)",
                "`v2/WORK_REPORT_2026-12-01_bundle.md` sections 1, 4 and 5; `v2/benchmark/bundle_2_64/`; `v2/benchmark/experiments/bundle_2_64/`; `v2/CHANGELOG.md` rows 2.62.2, 2.62.6 and 2.62.30",
            ],
            [
                "Radio position errors, 27 labels among 366,964 objects",
                "`v2/benchmark/LOCKED_TEST_SET_C_PREREG_2.64.0.md` section 1; `v2/CHANGELOG.md` rows 2.62.2 and 2.62.6",
            ],
            [
                "Low-latitude quasars (recall, false-label densities)",
                "`v2/benchmark/lowlat_qso/LOWLAT_QSO.md`; `v2/CHANGELOG.md` rows 2.61.2 and 2.61.3",
            ],
            [
                "Legacy Surveys rows without optical bands (11.4 %, 5.1 %, 4,704 and 4,408 per deg²)",
                "`v2/CHANGELOG.md` rows 2.62.22, 2.62.27 and 2.62.31; `v2/ALGORITHM.md` section 4",
            ],
            [
                "355 of 768 sky cells; 84 plates; LS-GBM rows and held-out accuracy",
                "`v2/benchmark/doc_claims/doc_claims_table.md`; `v2/benchmark/desi_gbm_truth/train_report.json`",
            ],
            [
                "NED legacy interface frozen since January 2026",
                "`v2/WORK_REPORT_2026-11-30_ned.md`; `v2/CHANGELOG.md` row 2.62.28",
            ],
            ["VizieR request reduction (2.62.20)", "`v2/CHANGELOG.md` row 2.62.20"],
            [
                "Sky-spread SDSS benchmark; ablation by wavelength; COSMOS 94.31 % and the single-classifier result",
                "`v2/STATUS_2026-11-12.md` sections 2.2 and 2.3; `v2/WORK_REPORT_2026-11-11.md`",
            ],
            [
                "Prior layer, COSMOS after 2.52.0, star recall cost",
                "`v2/WORK_REPORT_2026-11-13.md` section 4; `v2/CHANGELOG.md` row 2.52.0; `v2/ALGORITHM.md` section 5",
            ],
            [
                "COSMOS 17 new fields, candidate flag purity and recall, ACS definition",
                "`v2/WORK_REPORT_2026-11-24.md` sections 3, 6 and 15.1; `v2/benchmark/deep_cosmos_confirmation/` (`groups_base.csv`, `variants/accuracy_ece.csv`); `v2/benchmark/DEEP_COSMOS_EXPANSION.md` section 6.1",
            ],
            [
                "High-confidence purity at r > 22",
                "`v2/WORK_REPORT_2026-11-24.md` section 5; `v2/WORK_REPORT_2026-11-13.md` section 5",
            ],
            [
                "`p_qso` under-confidence; QSO prior inconsistency; type-1 recall by magnitude",
                "`v2/ALGORITHM.md` sections 5 and 10; `v2/WORK_REPORT_2026-11-23c.md`",
            ],
            ["Sets A and B (99.30 / 99.33 %)", "`v2/WORK_REPORT_2026-11-07.md`"],
            ["Old SDSS / DESI benchmarks", "`v2/ALGORITHM.md` section 5 (table of measured values)"],
            [
                "520 reference objects",
                "`v2/reference_objects/validation/REFERENCE_VALIDATION_2026-11-07.md` (2.47.0 section)",
            ],
            ["Sub-class accuracies", "`v2/ALGORITHM.md` sections 6 and 7; `v2/CHANGELOG.md` rows 2.22.0 and 2.18.0"],
            [
                "X-ray rules not adopted",
                "`v2/WORK_REPORT_2026-11-23.md` sections 9 and 10; `v2/CHANGELOG.md` row 2.56.0",
            ],
            [
                "Time and requests; mirror behaviour",
                "`v2/WORK_REPORT_2026-11-24.md` sections 10–15; `v2/benchmark/request_reduction_2_60_2/pipeline_runs.csv`; `v2/WORK_REPORT_2026-11-15.md` (2.54.0 repeat timings)",
            ],
            ["Fallback routes, footprints", "`v2/ALGORITHM.md` section 1; `v2/CHANGELOG.md` rows 2.54.0–2.63.0"],
            [
                "Dated archive notes",
                "`v2/benchmark/LOCKED_TEST_SET_C.md` rule 4; `v2/ALGORITHM.md` section 1; `.github/workflows/v2_deep_cosmos.yml`",
            ],
            ["Release page and zips", f"[{RELEASE_URL}]({RELEASE_URL})"],
        ],
        widths=[0.4, 0.6],
    ),
)

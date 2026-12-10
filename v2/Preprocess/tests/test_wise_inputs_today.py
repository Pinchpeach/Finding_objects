"""What stages 3 and 4 do with the AllWISE inputs of an object today (C10, step 1: pinned before the fill function exists).

C10 (``PREREG_DRAFT_C10_FORCED_WISE``) would give an object without an AllWISE row the W1 / W2 values of the Legacy Surveys unWISE forced photometry.  Before any code
for that is written, these tests pin how the existing code consumes AllWISE values, on small synthetic tables (no label, no sky object):

* ``catalog_confidence_allwise`` (stage 3) is the S/N part min(1, min(S/N1, S/N2) / 10), set to 0 by a blend (nb > 2) or an artefact flag (the first two cc_flags
  characters not "00"), and it exists only where the object's ``catalogs`` names AllWISE;
* the rules WISE-AGN-001 (Stern 2012) and WISE-AGN-R90-001 (Assef 2018) read their reliability from that column and cannot fire when it is missing or 0;
* the fused colour feature (WISE-COLOR-001: ``wise_w1_w2_color``) is NOT gated by the confidence: an object with AllWISE-looking columns and no AllWISE in
  ``catalogs``, or with a blend / artefact flag, still hands its colour to the fusion;
* an unknown AllWISE position does not stop the R90 rule (it is allowed), a position in the Galactic plane does.

Nothing here reads a class label or a stored sky table.
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PRE = Path(__file__).resolve().parents[1]
RULES = PRE / "classification_rules.csv"
LS = "desi_legacy_surveys_dr10__"


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, PRE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S3 = _load("wise_today_s3", "03_extract_features.py")
S4 = _load("wise_today_s4", "04_build_evidence.py")

ALLWISE = {"allwise__W1mag": 14.0, "allwise__e_W1mag": 0.03, "allwise__W2mag": 12.9, "allwise__e_W2mag": 0.04, "allwise__snr1": 30.0, "allwise__snr2": 25.0, "allwise__nb": 1.0,
           "allwise__ccf": "0000"}


def _row(catalogs="AllWISE|DESI Legacy", **allwise):
    row = {"catalogs": catalogs, LS + "type": "PSF", LS + "maskbits": 0.0}
    row.update({**ALLWISE, **allwise})
    return row


# name -> (row, catalog_confidence_allwise expected)
CASES = {
    "clean": (_row(), 1.0),
    "artefact_flag": (_row(allwise__ccf="D000"), 0.0),
    "blended": (_row(allwise__nb=3.0), 0.0),
    "low_snr": (_row(allwise__snr1=5.0, allwise__snr2=2.5), 0.25),
    "not_in_catalogs": (_row(catalogs="DESI Legacy"), None),
}


def _stage3(tmp_path, rows):
    objects, features = tmp_path / "objects.csv", tmp_path / "features.csv"
    pd.DataFrame(rows).to_csv(objects, index=False)
    S3.run(objects, RULES, features)
    return pd.read_csv(features)


def _evaluate(features, rule_id, i):
    rules = {r["rule_id"]: r for r in pd.read_csv(RULES, keep_default_na=False).to_dict("records")}
    namespaced = frozenset(c.split("__", 1)[0] for c in features.columns if "__" in c)
    row = features[S4._rule_columns(features.columns)].to_dict("records")[i]
    row[S4.NIR_POINT] = False
    return S4.evaluate(rules[rule_id], row, namespaced)


@pytest.fixture(scope="module")
def table(tmp_path_factory):
    return _stage3(tmp_path_factory.mktemp("today"), [r for r, _ in CASES.values()])


def test_the_allwise_confidence_is_the_snr_blend_and_artefact_index_and_needs_allwise_in_catalogs(table):
    got = dict(zip(CASES, table["catalog_confidence_allwise"]))
    for name, (_, want) in CASES.items():
        if want is None:
            assert math.isnan(got[name]), name  # the values are there, "AllWISE" is not in catalogs: the confidence stays missing
        else:
            assert got[name] == pytest.approx(want), name


@pytest.mark.parametrize("rule_id", ["WISE-AGN-001", "WISE-AGN-R90-001"])
def test_the_wise_agn_rules_fire_only_on_a_positive_confidence(table, rule_id):
    hits = {name: [e["class"] for e in _evaluate(table, rule_id, i)] for i, name in enumerate(CASES)}
    assert hits["clean"] == ["EXTRAGALACTIC"]
    assert [n for n, h in hits.items() if h] == ["clean"]  # artefact, blend, low S/N and "no AllWISE in catalogs" give nothing
    clean = _evaluate(table, rule_id, 0)[0]
    assert clean["reliability"] == pytest.approx(1.0)  # the confidence is the reliability the evidence is scaled by


def test_the_agn_rule_score_is_scaled_by_the_confidence(tmp_path):
    f = _stage3(tmp_path, [_row(allwise__snr1=30.0, allwise__snr2=10.0)])  # min S/N 10 -> q = 1.0; the Stern rule needs S/N >= 10 in both bands
    assert f["catalog_confidence_allwise"][0] == pytest.approx(1.0)
    assert _evaluate(f, "WISE-AGN-001", 0)[0]["score"] == pytest.approx(0.95)
    f = _stage3(tmp_path, [_row(allwise__snr1=30.0, allwise__snr2=9.9)])  # S/N 9.9 < 10: the rule's own threshold, though q = 0.99
    assert f["catalog_confidence_allwise"][0] == pytest.approx(0.99)
    assert _evaluate(f, "WISE-AGN-001", 0) == []


def test_the_fused_colour_feature_is_not_gated_by_the_confidence(table):
    # every case hands its W1-W2 (14.0 - 12.9 = 1.1) to the fusion, also the ones whose AGN rules are switched off
    for i, name in enumerate(CASES):
        ev = {e["class"]: e for e in _evaluate(table, "WISE-COLOR-001", i)}
        assert ev["FEATURE:wise_w1_w2"]["value"] == pytest.approx(1.1), name
        assert ev["FEATURE:wise_w1_w2_present"]["value"] == 1.0, name
    assert table["wise_w1_w2_color"].tolist() == pytest.approx([1.1] * len(CASES))


def test_the_r90_rule_allows_an_unknown_position_and_refuses_the_galactic_plane(tmp_path):
    centre = {"allwise__RAJ2000": 266.4, "allwise__DEJ2000": -28.9}  # 4 deg from the Galactic Centre
    pole = {"allwise__RAJ2000": 192.86, "allwise__DEJ2000": 27.13}  # the North Galactic Pole
    f = _stage3(tmp_path, [_row(), _row(**centre), _row(**pole)])
    fires = [bool(_evaluate(f, "WISE-AGN-R90-001", i)) for i in range(3)]
    assert fires == [True, False, True]

"""The five anchor independent association readings stay put when only the anchor, the row order or the output coordinates change (2.62.14; METRICS.md; task "결정표", "버").

A scene of AllWISE rows in five situations, each of which gives one of the readings a non-zero value, is measured with ``measure_association.measure_field`` and then the SAME composition
(which rows sit in which object) is presented in three other ways:

* ``anchor``   another member anchors every multi-member object (the status ``new`` / ``matched`` of the members, ``object_ra`` / ``object_dec`` and ``object_anchor_catalog`` follow);
* ``shuffle``  the rows of the table in another order (five random permutations);
* ``output``   only the coordinates the object is SHOWN at change (``object_ra`` / ``object_dec`` moved by up to 5'', and the columns ``V2_OBJECT_POSITION=best`` adds to the final
               table: ``ra_anchor``, ``dec_anchor``, ``position_source`` ...).  The membership and the rows' own positions are not touched.

``right_object``, ``wrong_object``, ``unidentified``, ``shared`` and ``displaced`` must be identical in all four presentations, one test per reading and presentation (15).  A control test shows
that the readings the METRICS.md marks as anchor dependent (``correct``, ``missed``) DO move when only the anchor changes, so the anchor presentation is not an empty test.
The per-row classes ``own_read`` / ``shared`` / ``displaced`` that ``compare_variants.py`` compares are held to the same rule.
"""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "association_truth"))
sys.path.insert(0, str(V2 / "benchmark" / "association_ambiguity"))
sys.path.insert(0, str(V2 / "benchmark"))
_spec = importlib.util.spec_from_file_location("measure_association_inv", V2 / "benchmark" / "association_truth" / "measure_association.py")
MA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MA)
import compare_variants as CV  # noqa: E402

ARC = 1.0 / 3600.0
DEC = 2.0
LS = "DESI Legacy Surveys DR10"
READINGS = ("right_object", "wrong_object", "unidentified", "shared", "displaced")
EXPECTED = dict(right_object=3, wrong_object=1, unidentified=2, shared=1, displaced=1)  # of the scene below (AllWISE rows w1 .. w6)


def readings(rec: dict) -> dict:
    return dict(right_object=rec["correct"] + rec["alone_identified"], wrong_object=rec["false"] + rec["alone_wrong"], unidentified=rec["unknown"] + rec["alone_unidentified"],
                shared=rec["shared"], displaced=rec["displaced"])  # fmt: skip


def _truth() -> pd.DataFrame:
    """Truth sources, all 36'' or more apart (an AllWISE row sees one expected counterpart), except T2b 12'' from T2 (no IRAC flux: a resolved source the AllWISE row does not expect)."""
    ra = [150.000, 150.010, 150.010 + 12 * ARC, 150.020, 150.030, 150.040, 150.050]
    i_mag = [20.0, 20.0, 20.0, 20.0, 20.0, 26.0, 20.0]  # T5 is fainter than the reference limit (i < 25): no resolving row can carry its id
    ch1 = [10.0, 10.0, np.nan, 10.0, 10.0, 10.0, 10.0]
    u = [np.nan] * 6 + [5.0]  # T6 is also a GALEX counterpart
    return pd.DataFrame(dict(ra=ra, dec=DEC, HSCimagAuto=i_mag, FIRACCH1=ch1, FUVISTAKs=np.nan, FCFHTu=u))


def _row(det, cat, oid, ra, status):
    return dict(detection_id=det, catalog=cat, object_id=oid, ra=ra, dec=DEC, association_status=status, normalized_separation=0.5, association_confidence=0.9,
                likelihood_ratio=10.0, lr_sum_candidates=10.0, poserr_arcsec=0.5, combined_sigma_arcsec=1.0, source_density_arcsec2=1e-3, candidate_count=1, catalog_object_id=det)  # fmt: skip


def scene() -> pd.DataFrame:
    """Five AllWISE rows in five situations (the anchor of a multi-member object is the Legacy Surveys row: status ``new``, the AllWISE row is ``matched``):

    w1 in O1 with the LS row of T1                       -> right_object
    w2 in O2 with an LS row of T2b (a source it does not expect) -> wrong_object
    w3 in O3a with the LS row of T3, while O3b holds a second LS row of T3 -> right_object and shared
    w4 alone in O4a, 3'' from T4, while O4b holds the LS row of T4 -> unidentified and displaced
    w5 alone in O5 at the faint T5                         -> unidentified
    w6 with a GALEX row in O6, no resolving row, T6 0.1'' from the GALEX row and 0.9'' from the AllWISE row -> right_object whoever anchors (the 2.62.10 case: T(O) came from
       the ANCHOR position, so the reading flipped to unidentified when AllWISE anchored)
    """
    rows = [
        _row("l1", LS, "O1", 150.000, "new"), _row("w1", "AllWISE", "O1", 150.000 + 0.2 * ARC, "matched"),
        _row("l2", LS, "O2", 150.010 + 12 * ARC, "new"), _row("w2", "AllWISE", "O2", 150.010, "matched"),
        _row("l3a", LS, "O3a", 150.020, "new"), _row("w3", "AllWISE", "O3a", 150.020 + 0.2 * ARC, "matched"), _row("l3b", LS, "O3b", 150.020 + 0.3 * ARC, "new"),
        _row("w4", "AllWISE", "O4a", 150.030 + 3 * ARC, "new"), _row("l4", LS, "O4b", 150.030, "new"),
        _row("w5", "AllWISE", "O5", 150.040, "new"),
        _row("g6", "GALEX AIS", "O6", 150.050 + 0.1 * ARC, "new"), _row("w6", "AllWISE", "O6", 150.050 + 0.9 * ARC, "matched"),
    ]  # fmt: skip
    t = pd.DataFrame(rows)
    t["object_ra"], t["object_dec"] = t.ra, t.dec
    t["object_anchor_catalog"] = t.catalog
    anchor = t[t.association_status == "new"].set_index("object_id")
    t["object_ra"] = t.object_id.map(anchor.ra)
    t["object_dec"] = t.object_id.map(anchor.dec)
    t["object_anchor_catalog"] = t.object_id.map(anchor.catalog)
    return t


def presentation(kind: str, seed: int = 0) -> pd.DataFrame:
    t = scene()
    if kind == "baseline":
        return t
    if kind == "anchor":  # the AllWISE row anchors every object it shares with an LS row; the composition of the objects stays
        for oid, g in t.groupby("object_id"):
            w = g[g.catalog == "AllWISE"]
            if len(g) > 1 and len(w):
                k = w.index[0]
                t.loc[g.index, "association_status"] = "matched"
                t.loc[k, "association_status"] = "new"
                t.loc[g.index, "object_ra"], t.loc[g.index, "object_dec"] = t.loc[k, "ra"], t.loc[k, "dec"]
                t.loc[g.index, "object_anchor_catalog"] = "AllWISE"
        return t
    if kind == "shuffle":
        return t.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    if kind == "output":  # only what the object is SHOWN at: the final coordinates and the columns V2_OBJECT_POSITION=best adds
        rng = np.random.default_rng(seed)
        t["object_ra"] = t.object_ra + rng.uniform(-5, 5, len(t)) * ARC
        t["object_dec"] = t.object_dec + rng.uniform(-5, 5, len(t)) * ARC
        t["ra_anchor"], t["dec_anchor"] = t.object_ra, t.object_dec
        t["position_source"], t["position_sigma_arcsec"], t["position_epoch"], t["position_shift_arcsec"] = "AllWISE", 1.0, 2010.5, 2.0
        return t
    raise ValueError(kind)


def measured(t: pd.DataFrame) -> dict:
    return MA.measure_field(t, _truth())["AllWISE"]


def test_the_scene_has_a_non_zero_value_for_every_reading():
    """Else the invariance tests below would pass on a scene in which nothing happens."""
    assert readings(measured(presentation("baseline"))) == EXPECTED


@pytest.mark.parametrize("reading", READINGS)
@pytest.mark.parametrize("kind", ["anchor", "shuffle", "output"])
def test_a_reading_does_not_move_when_only_the_anchor_the_row_order_or_the_output_coordinates_change(reading, kind):
    base = readings(measured(presentation("baseline")))[reading]
    for seed in range(5):  # the anchor presentation is deterministic; the random ones are tried five times
        assert readings(measured(presentation(kind, seed)))[reading] == base == EXPECTED[reading], (reading, kind, seed)


def test_the_anchor_dependent_readings_do_move_with_the_anchor_so_the_presentation_is_not_empty():
    """Control: when the AllWISE row anchors instead of joining, ``correct`` turns into ``alone_identified`` (and ``missed`` / ``rightly_alone`` change), as METRICS.md says."""
    a, b = measured(presentation("baseline")), measured(presentation("anchor"))
    assert a["correct"] != b["correct"] and a["matched"] != b["matched"]
    assert a["correct"] + a["alone_identified"] == b["correct"] + b["alone_identified"]


def test_the_per_row_classes_compare_variants_uses_follow_the_same_rule():
    """``own_read`` / ``shared`` / ``displaced`` per row: the exchange table of an anchor-only change is empty, the table of the legacy readings is not."""
    def rows(kind, seed=0):
        d = MA.measure_field(presentation(kind, seed), _truth())["_detail"]
        d["field"] = "f1"
        return d[d.catalog == "AllWISE"]

    base = rows("baseline")
    assert CV.has_own_read(base) and sorted(base.own_read) == ["right_object"] * 3 + ["unidentified"] * 2 + ["wrong_object"]
    assert int(base.shared.sum()) == 1 and int(base.displaced.sum()) == 1
    for kind in ("anchor", "shuffle", "output"):
        var = rows(kind)
        ex = CV.exchange_invariant(base, var, "AllWISE")
        assert ex["paired_rows"] == 6 and all(v == 0 for k, v in ex.items() if k != "paired_rows"), (kind, ex)
        r0, r1 = CV.rates_invariant(base, "AllWISE"), CV.rates_invariant(var, "AllWISE")
        assert r0 == r1, (kind, r0, r1)
    legacy = CV.exchange(base, rows("anchor"), "AllWISE")  # the old table sees rows join and leave when only the anchor changed
    assert legacy["newly_joined"] + legacy["unjoined_now"] > 0

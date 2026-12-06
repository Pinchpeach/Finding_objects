"""The fresh COSMOS2020 discs of the faint side of the output-position study (task "퍼", 2026-12-01): the list is what the rule gives, it shares no raw row with the 26 deep COSMOS fields, and the
workflow locks the same SHA-256.  Offline."""

import hashlib
import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
REPO = V2.parent
OP = V2 / "benchmark" / "object_position"
LOCK = "de1d9a485f95300966cdca5e30da58ec9324e1b7ed675d461cacaabef2d43aae"  # also in the workflow and in PREREG_BEST_POSITION_2026-12-01.md


def _module():
    spec = importlib.util.spec_from_file_location("select_cosmos_gaps_t", OP / "select_cosmos_gaps.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_disc_list_is_the_locked_one_and_the_workflow_locks_the_same_hash():
    assert hashlib.sha256((OP / "fields_cosmos_gaps.csv").read_bytes()).hexdigest() == LOCK
    wf = (REPO / ".github/workflows/v2_object_position_cosmos_gaps.yml").read_text()
    assert re.search(r"LOCK_SHA256:\s*" + LOCK, wf) and "fields_cosmos_gaps.csv" in wf
    assert "\t" not in wf and "--cosmos-truth" in wf and "raw_archive/cosmos_gaps/" in wf


def test_the_list_is_what_the_rule_gives():
    got = _module().select()
    want = pd.read_csv(OP / "fields_cosmos_gaps.csv")
    got = got.assign(ra=got.ra.round(5), dec=got.dec.round(5))
    pd.testing.assert_frame_equal(got.reset_index(drop=True), want, check_dtype=False)
    assert len(want) == 15 and list(want.name) == [f"cg_{k:03d}" for k in range(1, 16)] and (want.r == 3.0).all()


def test_no_disc_touches_an_old_field_or_another_disc_and_all_lie_inside_the_hull_of_the_old_centres():
    m = _module()
    new = pd.read_csv(OP / "fields_cosmos_gaps.csv")
    old = pd.read_csv(V2 / "benchmark" / "association_truth" / "fields_split.csv")
    assert len(old) == 26
    s = m.sep_arcmin(new.ra.to_numpy()[:, None], new.dec.to_numpy()[:, None], old.ra.to_numpy()[None, :], old.dec.to_numpy()[None, :])
    assert s.min() >= 6.0 + 3.0 + 0.2 - 0.01  # an old field (6') and a new disc (3') share no raw row
    s2 = m.sep_arcmin(new.ra.to_numpy()[:, None], new.dec.to_numpy()[:, None], new.ra.to_numpy()[None, :], new.dec.to_numpy()[None, :])
    np.fill_diagonal(s2, 99.0)
    assert s2.min() >= 2 * 3.0 + 0.2 - 0.01
    from scipy.spatial import Delaunay

    c = (150.12, 2.21)
    hull = Delaunay(np.c_[(old.ra - c[0]) * np.cos(np.radians(c[1])), old.dec - c[1]])
    assert (hull.find_simplex(np.c_[(new.ra - c[0]) * np.cos(np.radians(c[1])), new.dec - c[1]]) >= 0).all()


def test_the_collector_asks_for_the_cosmos2020_truth_only_on_request():
    src = (OP / "collect_cones.py").read_text()
    assert '"--cosmos-truth"' in src and "if cosmos_truth and not" in src and "truth_deep(ra, dec, RADIUS_ARCMIN + TRUTH_MARGIN_ARCMIN" in src
    assert "J_ApJS_258_11_classic.csv.gz" in src  # the file name that evaluate_position_rules.py faint reads

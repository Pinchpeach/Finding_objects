"""The new low-latitude confirmation cones of the output-position study (task "퍼", 2026-12-01): the list is what the rule gives, it shares nothing with the 309 cones used before, and the workflow
locks the same SHA-256.  Offline."""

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
LL = V2 / "benchmark" / "lowlat_qso"
LOCK = "76d989bfdf7111ecf8e5d70014b7b109aa25ba8c0cb63ab1f5be928054958e97"  # also in the workflow and in PREREG_BEST_POSITION_2026-12-01.md


def _select_module():
    sys.path.insert(0, str(V2 / "benchmark"))
    spec = importlib.util.spec_from_file_location("select_fields_lowlat_t", LL / "select_fields_lowlat.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_cone_list_is_the_locked_one_and_the_workflow_locks_the_same_hash():
    assert hashlib.sha256((OP / "fields_lowlat_posconf.csv").read_bytes()).hexdigest() == LOCK
    wf = (REPO / ".github/workflows/v2_object_position_cones.yml").read_text()
    assert re.search(r"LOCK_SHA256:\s*" + LOCK, wf)
    assert "\t" not in wf  # a tab inside an embedded python block broke the first draft of the store step


def test_the_list_is_what_the_rule_gives_from_the_pool_that_remains():
    m = _select_module()
    used = pd.read_csv(OP / "used_lowlat_cones_309.csv")
    cal, conf = pd.read_csv(LL / "fields_lowlat.csv"), pd.read_csv(LL / "fields_lowlat_confirm.csv")
    assert len(used) == 309 and set(used.name) == set(cal.name) | set(conf.name)  # the exclusion list is the 169 + 140 cones
    got = m.select(pd.read_csv(LL / "lowlat_truth.csv.gz"), exclude=used, prefix="lp", contaminants=False)
    got["ra"], got["dec"] = got.ra.round(5), got.dec.round(5)
    want = pd.read_csv(OP / "fields_lowlat_posconf.csv")
    pd.testing.assert_frame_equal(got.reset_index(drop=True), want, check_dtype=False)
    assert want.stratum.value_counts().to_dict() == {"b5-10": 50, "b10-15": 40, "b15-20": 40}  # |b| < 5 has no quasar left: the first draw took all 20


def test_the_new_cones_share_nothing_with_the_309_used_ones_and_do_not_overlap():
    new = pd.read_csv(OP / "fields_lowlat_posconf.csv")
    used = pd.read_csv(OP / "used_lowlat_cones_309.csv")
    assert not set(new.name) & set(used.name)

    def sep_arcmin(ra1, dec1, ra2, dec2):
        a1, d1, a2, d2 = map(np.radians, (ra1, dec1, ra2, dec2))
        c = np.sin(d1) * np.sin(d2) + np.cos(d1) * np.cos(d2) * np.cos(a1 - a2)
        return np.degrees(np.arccos(np.clip(c, -1, 1))) * 60.0

    s = sep_arcmin(new.ra.to_numpy()[:, None], new.dec.to_numpy()[:, None], used.ra.to_numpy()[None, :], used.dec.to_numpy()[None, :])
    assert s.min() > 6.0  # no cone of 3 arcmin touches an earlier one
    s2 = sep_arcmin(new.ra.to_numpy()[:, None], new.dec.to_numpy()[:, None], new.ra.to_numpy()[None, :], new.dec.to_numpy()[None, :])
    np.fill_diagonal(s2, 99.0)
    assert s2.min() > 6.0
    assert (new.b.abs() >= 5).all() and (new.b.abs() <= 20).all()

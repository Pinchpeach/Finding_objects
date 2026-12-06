"""benchmark/lowlat_qso/rejudge_compare.py: the tables that compare a re-judgement with the committed one (synthetic frames; no pipeline run)."""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
spec = importlib.util.spec_from_file_location("rejudge_compare", V2 / "benchmark" / "lowlat_qso" / "rejudge_compare.py")
RC = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RC)


def _objects(**over):
    d = pd.DataFrame(dict(arm=["A_rless", "A_rless", "B_control", "B_control"], region=["t1", "t1", "t2", "t2"], object_id=["OBJ1", "OBJ2", "OBJ1", "OBJ2"],
                          z_ab=[21.5, 22.0, 20.1, 23.0], ls_type=["REX", "PSF", np.nan, "EXP"], ivar_r=[0.0, 0.0, 5.0, 0.0],
                          none=["QSO", "STAR", "GALAXY", "UNKNOWN"], pzr_rc=["GALAXY", "STAR", "GALAXY", "UNKNOWN"]))
    for k, v in over.items():
        d[k] = v
    return d


def test_objects_are_matched_by_id_and_a_changed_label_is_counted_by_whether_r_was_observed():
    old = _objects()
    new = _objects(pzr_rc=["GALAXY", "STAR", "STAR", "UNKNOWN"])  # one r-observed object (t2/OBJ1) changes
    t = RC.label_tables(old, new, ["none", "pzr_rc"])
    s = t["label_change_summary.csv"].set_index(["variant", "group"])
    assert s.loc[("none", "all"), "n_changed"] == 0
    assert s.loc[("pzr_rc", "all"), "n_changed"] == 1 and s.loc[("pzr_rc", "r_observed"), "n_changed"] == 1 and s.loc[("pzr_rc", "r_not_observed"), "n_changed"] == 0
    assert s.loc[("pzr_rc", "r_not_observed"), "n_matched"] == 3
    m = t["label_change_matrix.csv"]
    assert ((m.variant == "pzr_rc") & (m.group == "all") & (m.old_class == "GALAXY") & (m.new_class == "STAR")).any()
    a = t["label_change_by_arm.csv"].set_index(["variant", "arm", "group"])  # the same changes by arm: the changed object is in the control arm (B_control), r observed
    assert a.loc[("pzr_rc", "B_control", "r_observed"), "n_changed"] == 1 and a.loc[("pzr_rc", "B_control", "r_observed"), "n_matched"] == 1
    assert a.loc[("pzr_rc", "A_rless", "r_not_observed"), "n_changed"] == 0 and a.n_changed.sum() == 1


def test_an_object_whose_id_matches_but_whose_fields_do_not_is_not_believed_and_is_counted():
    old = _objects()
    new = _objects(z_ab=[21.5, 22.0, 20.1, 23.5])  # t2/OBJ2: same id, another object
    new = pd.concat([new, new.iloc[[0]].assign(object_id="OBJ9")], ignore_index=True)  # one object only in the new run
    t = RC.label_tables(old, new, ["none"])
    m = t["match.csv"].set_index("arm")
    assert m.loc["all", "n_old"] == 4 and m.loc["all", "n_new"] == 5 and m.loc["all", "n_matched"] == 4
    assert m.loc["all", "new_only"] == 1 and m.loc["all", "old_only"] == 0 and m.loc["all", "matched_but_fields_differ"] == 1
    assert m.loc["B_control", "matched_but_fields_differ"] == 1 and m.loc["A_rless", "matched_but_fields_differ"] == 0
    assert t["label_change_summary.csv"].query("group == 'all'").n_matched.iloc[0] == 3  # the doubtful pair is left out of the label counts


def test_side_by_side_gives_old_new_and_the_difference_for_numbers_only():
    old = pd.DataFrame(dict(variant=["none", "pzr_rc"], qso=[4408, 218], R5=[False, True]))
    new = pd.DataFrame(dict(variant=["none", "pzr_rc"], qso=[4408, 200], R5=[False, True]))
    t = RC.side_by_side(old, new, ["variant"]).set_index("variant")
    assert t.loc["pzr_rc", "qso_old"] == 218 and t.loc["pzr_rc", "qso_new"] == 200 and t.loc["pzr_rc", "qso_delta"] == -18
    assert "R5_delta" not in t.columns and bool(t.loc["pzr_rc", "R5_new"]) is True


def _scratch(root, variant, region, frame):
    d = root / variant / region
    d.mkdir(parents=True)
    frame.to_csv(d / "classified_objects.csv", index=False)


def test_identity_compares_cells_as_text_and_names_the_columns_that_differ(tmp_path):
    f = pd.DataFrame(dict(object_id=["a", "b"], primary_class=["STAR", "QSO"], p=[0.1, 0.25]))
    g = f.copy()
    g.loc[1, "p"] = 0.2500001  # a tiny number difference is still a difference
    for v in ("none", "pzr_rc"):
        _scratch(tmp_path / "A", v, "r1", f)
        _scratch(tmp_path / "A", v, "r2", f)
        _scratch(tmp_path / "B", v, "r1", f)
    _scratch(tmp_path / "B", "none", "r2", g)
    _scratch(tmp_path / "B", "pzr_rc", "r2", f)
    t = RC.identity_tables(tmp_path / "A", tmp_path / "B", ["none", "pzr_rc"])["identity_summary.csv"].set_index("variant")
    assert t.loc["pzr_rc", "regions_identical"] == 2 and t.loc["pzr_rc", "rows_differing"] == 0
    assert t.loc["none", "regions_identical"] == 1 and t.loc["none", "rows_differing"] == 1 and t.loc["none", "columns_differing"] == "p"


def test_identity_says_so_when_a_table_is_missing_or_has_other_columns(tmp_path):
    f = pd.DataFrame(dict(object_id=["a"], primary_class=["STAR"]))
    _scratch(tmp_path / "A", "none", "r1", f)
    _scratch(tmp_path / "A", "none", "r2", f)
    _scratch(tmp_path / "B", "none", "r1", f.assign(extra=1))
    t = RC.identity_tables(tmp_path / "A", tmp_path / "B", ["none"])
    s = t["identity_summary.csv"].iloc[0]
    assert s.regions == 2 and s.regions_identical == 0 and s.regions_not_comparable == 2  # nothing is called identical that was not compared


def test_the_command_line_writes_its_tables_and_a_run_info(tmp_path):
    old, new = tmp_path / "old.csv.gz", tmp_path / "new.csv.gz"
    _objects().to_csv(old, index=False)
    _objects(pzr_rc=["GALAXY", "STAR", "STAR", "UNKNOWN"]).to_csv(new, index=False)
    sys.argv = ["rejudge_compare.py", "labels", "--old", str(old), "--new", str(new), "--out", str(tmp_path / "out")]
    assert RC.main() == 0
    assert (tmp_path / "out" / "label_change_summary.csv").exists()
    info = json.loads((tmp_path / "out" / "run_info.json").read_text())
    assert info["status"] == "ok" and info["inputs"]

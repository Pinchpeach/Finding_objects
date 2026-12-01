"""benchmark/bundle_2_64/compare_arms.py: pairing of the arms of the 2.64.0 combined measurement (task #79)."""

import importlib.util
import sys
from pathlib import Path

import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
_spec = importlib.util.spec_from_file_location("v2_compare_arms_t", V2 / "benchmark" / "bundle_2_64" / "compare_arms.py")
CA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CA)


def _write(root: Path, field: str, rows):
    d = root / field
    d.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["object_id", "ra", "dec", "primary_class"]).to_csv(d / "classified_objects.csv", index=False)


def test_objects_at_one_position_are_matched_by_label_not_by_an_arbitrary_twin(tmp_path):
    """Three NED-only rows at one position (GALAXY, QSO, QSO; the COSMOS field of the practical probe) and a fourth object nearby.
    The first run of the practical part paired the twins arbitrarily: unpaired rows in every arm and a GALAXY that "became" QSO."""
    base = [("A", 150.0, 2.0, "GALAXY"), ("B", 150.0, 2.0, "QSO"), ("C", 150.0, 2.0, "QSO"), ("D", 150.001, 2.0, "STAR")]
    arm = [("X", 150.0, 2.0, "QSO"), ("Y", 150.0, 2.0, "GALAXY"), ("Z", 150.0, 2.0, "QSO"), ("W", 150.001, 2.0, "STAR")]
    _write(tmp_path / "base", "f", base)
    _write(tmp_path / "arm", "f", arm)
    changed = list(base[:3]) + [("D", 150.001, 2.0, "GALAXY")]  # one real change
    _write(tmp_path / "bundle", "f", changed)
    s, i, c = CA.compare({"base": tmp_path / "base", "arm": tmp_path / "arm", "bundle": tmp_path / "bundle"}, "base", "bundle")
    s = s.set_index("arm")
    assert (s.loc["arm", "unpaired"], s.loc["arm", "primary_changed"]) == (0, 0)
    assert (s.loc["bundle", "unpaired"], s.loc["bundle", "primary_changed"]) == (0, 1)
    r = i.iloc[0]
    assert (r.bundle_changed, r.singles_union_changed, r.only_bundle, r.only_singles, r.disagree) == (1, 0, 1, 0, 0)
    assert c.ra.tolist() == [150.001]


def test_a_label_change_inside_a_shared_position_is_still_seen(tmp_path):
    base = [("A", 150.0, 2.0, "GALAXY"), ("B", 150.0, 2.0, "QSO")]
    arm = [("X", 150.0, 2.0, "GALAXY"), ("Y", 150.0, 2.0, "UNKNOWN")]
    _write(tmp_path / "base", "f", base)
    _write(tmp_path / "bundle", "f", arm)
    s, i, c = CA.compare({"base": tmp_path / "base", "bundle": tmp_path / "bundle"}, "base", "bundle")
    assert s.primary_changed.tolist() == [1] and s.primary_moves.tolist() == ["QSO->UNKNOWN 1"]

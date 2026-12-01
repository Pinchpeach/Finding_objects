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
    s, i, c, x = CA.compare({"base": tmp_path / "base", "arm": tmp_path / "arm", "bundle": tmp_path / "bundle"}, "base", "bundle")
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
    s, i, c, x = CA.compare({"base": tmp_path / "base", "bundle": tmp_path / "bundle"}, "base", "bundle")
    assert s.primary_changed.tolist() == [1] and s.primary_moves.tolist() == ["QSO->UNKNOWN 1"]


def test_a_field_one_arm_lacks_is_left_out_of_every_arm_and_listed(tmp_path):
    """Codex review of 2.64.0: a single arm without field g must not leave the bundle's change there unexplained (only_bundle)."""
    rows = [("A", 150.0, 2.0, "GALAXY")]
    for arm in ("base", "single", "bundle"):
        _write(tmp_path / arm, "f", rows)
    _write(tmp_path / "base", "g", rows)
    _write(tmp_path / "bundle", "g", [("A", 150.0, 2.0, "QSO")])  # the single arm failed on g
    s, i, c, x = CA.compare({a: tmp_path / a for a in ("base", "single", "bundle")}, "base", "bundle")
    assert i.field.tolist() == ["f"] and int(i.only_bundle.sum()) == 0
    assert x.to_dict("records") == [{"field": "g", "missing_in": "single"}]

def test_spectro_held_follows_a_spectrum_by_position_when_the_association_renumbers(tmp_path):
    """2.64.0 (task #79): with same,nearest a LAMOST-only spectral QSO joins its photometric object and the ids are renumbered; matching
    by id then reads another object's label (the first bundle measurement counted 5 of 32 such QSO as held, all false)."""
    import json
    import subprocess

    def root(name, rows):
        d = tmp_path / name / "r1"
        d.mkdir(parents=True)
        pd.DataFrame(rows, columns=["object_id", "ra", "dec", "catalogs", "primary_class", "classification_status", "rules_QSO"]).to_csv(
            d / "objects.csv.gz", index=False)
        return tmp_path / name

    spec_rule = "SPC-LAMOST-003"
    base = root("base", [("OBJ1", 10.0, 5.0, "Gaia DR3|Pan-STARRS1 DR2 MeanObject", "STAR", "CLASSIFIED", ""),
                         ("OBJ2", 10.01, 5.0, "LAMOST DR catalog", "QSO", "CLASSIFIED", spec_rule)])  # fmt: skip
    bundle = root("bundle", [("OBJ1", 10.01, 5.0, "AllWISE|Gaia DR3|LAMOST DR catalog|Pan-STARRS1 DR2 MeanObject", "QSO", "CLASSIFIED", spec_rule),
                             ("OBJ2", 10.0, 5.0, "Gaia DR3", "STAR", "CLASSIFIED", "")])  # fmt: skip
    tool = V2 / "benchmark" / "lowlat_qso" / "spectro_held.py"
    run = lambda match, out: subprocess.run([sys.executable, str(tool), "--base", str(base), "--variants", f"bundle={bundle}", "--match", match,
                                            "--out", str(out)], capture_output=True, text=True, check=True).stdout
    assert "1 are not" in run("id", tmp_path / "id.csv")  # the renumbered id names the star
    assert "0 are not" in run("position", tmp_path / "pos.csv")
    t = pd.read_csv(tmp_path / "pos.csv")
    assert t.label_bundle.tolist() == ["QSO"] and t.n_surveys_bundle.tolist() == [4]  # AllWISE, Gaia, LAMOST, PS1
    assert json.loads(json.dumps(t.object_id_bundle.tolist())) == ["OBJ1"]

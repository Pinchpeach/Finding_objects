"""``benchmark/e7b_truth_counts.py``: class counts of the stored spectroscopic truth per field, with the field-circle restriction of the scorer, and no label table opened."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_truth_counts as T  # noqa: E402


def _field(root: Path, name: str, rows=None):
    f = root / name
    (f / "truth").mkdir(parents=True)
    (f / "field.json").write_text(json.dumps(dict(ra=10.0, dec=20.0, radius_arcmin=12.0)))
    (f / "objects.csv.gz").write_bytes(b"this is not a gzip file: the label table must never be opened")  # reading it would fail
    (f / "objects_blind.csv.gz").write_bytes(b"nor this")
    if rows is not None:
        pd.DataFrame(rows, columns=["_RAJ2000", "_DEJ2000", "Class", "snrg", "snrr", "snri"]).to_csv(f / "truth" / "V_164_dr5.csv.gz", index=False)


def _root(tmp_path):
    rows = [
        (10.0, 20.0, "QSO", 10, 10, 10),  # inside, kept
        (10.5, 20.0, "QSO", 10, 10, 10),  # 28' away: stored, not inside
        (10.0, 20.05, "STAR", 10, 10, 10),  # 3' away: inside
        (10.0, 20.1, "GALAXY", 3, 3, 3),  # S/N below 6: not a truth object at all
        (10.05, 20.0, "GALAXY", 10, 10, 10),  # the two classes at one position: the group is dropped
        (10.05, 20.0, "STAR", 10, 10, 10),
        (10.0, 20.18, "GALAXY", 10, 10, 10),  # 10.8' away: inside, on the right side of the 12' edge
        (10.0, 20.21, "GALAXY", 10, 10, 10),  # 12.6' away: stored only
    ]
    _field(tmp_path, "f1", rows)
    _field(tmp_path, "f2")  # no truth file at all
    names = tmp_path / "fields.txt"
    names.write_text("f1\nf2\n")
    return names


def test_the_counts_are_the_hand_counted_ones_stored_and_inside_the_circle(tmp_path):
    names = _root(tmp_path)
    assert T.main(["--root", str(tmp_path), "--fields", str(names), "--out", str(tmp_path / "out")]) == 0
    d = pd.read_csv(tmp_path / "out" / "truth_counts.csv").set_index("field")
    f1 = d.loc["f1"]
    assert (f1["stored_QSO"], f1["stored_STAR"], f1["stored_GALAXY"]) == (2, 1, 2) and f1["n_conflicts_dropped"] == 1
    assert (f1["inside_QSO"], f1["inside_STAR"], f1["inside_GALAXY"], f1["inside_total"]) == (1, 1, 1, 3)
    f2 = d.loc["f2"]
    assert (f2[["stored_QSO", "stored_STAR", "stored_GALAXY", "inside_total", "n_conflicts_dropped"]] == 0).all()  # a field without truth files gives zeros, not an error
    assert (tmp_path / "out" / "run_info.json").exists()
    assert list(d.columns) == ["ra", "dec", "radius_arcmin", "n_conflicts_dropped", "stored_QSO", "stored_STAR", "stored_GALAXY", "inside_QSO", "inside_STAR", "inside_GALAXY", "inside_total"]  # no label column


def test_a_missing_field_or_a_duplicate_in_the_list_stops_the_run(tmp_path):
    names = _root(tmp_path)
    names.write_text("f1\nnope\n")
    with pytest.raises(FileNotFoundError, match="nope"):
        T.main(["--root", str(tmp_path), "--fields", str(names), "--out", str(tmp_path / "o1")])
    names.write_text("f1\nf1\n")
    with pytest.raises(ValueError, match="duplicates"):
        T.main(["--root", str(tmp_path), "--fields", str(names), "--out", str(tmp_path / "o2")])
    assert not (tmp_path / "o1" / "truth_counts.csv").exists() and not (tmp_path / "o2" / "truth_counts.csv").exists()

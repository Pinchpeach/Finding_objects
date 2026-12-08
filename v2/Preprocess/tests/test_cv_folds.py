"""``benchmark/cv_folds.py``: the one definition of the cross-validation folds of the train split (A3, evaluation-session decision 2026-12-06/07).

Two measurements (the out-of-fold labels of the published-quasar-list measurement M2 and the 5-fold cross-validation of the DR4 PREREG section 3.6) must cut the same
folds, so the folds are a record, not a random draw: these tests pin what makes them reproducible (no dependence on the row order, the numpy version or the other classes)
and what makes them safe (a test-split id is refused).
"""

import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import cv_folds as C  # noqa: E402


def _objects(n_per_class=53, classes=("STAR", "GALAXY", "QSO")):
    ids, cls = [], []
    for c in classes:
        for i in range(n_per_class):
            ids.append(f"{c[0]}{i:05d}")
            cls.append(c)
    return ids, cls


def test_every_fold_has_every_class_and_the_sizes_inside_a_class_differ_by_at_most_one():
    ids, cls = _objects()
    f = C.assign_folds(ids, cls)
    assert list(f.columns) == ["benchmark_id", "truth_class", "fold"] and len(f) == len(ids)
    assert set(f["fold"]) == {0, 1, 2, 3, 4}
    sizes = f.groupby(["truth_class", "fold"]).size().unstack()
    assert not sizes.isna().any().any()
    assert (sizes.max(axis=1) - sizes.min(axis=1) <= 1).all()


def test_the_result_does_not_depend_on_the_order_the_objects_are_held_in():
    ids, cls = _objects()
    rng = np.random.default_rng(3)
    p = rng.permutation(len(ids))
    a = C.assign_folds(ids, cls)
    b = C.assign_folds([ids[i] for i in p], [cls[i] for i in p])
    pd.testing.assert_frame_equal(a, b)
    assert C.folds_digest(a) == C.folds_digest(b)


def test_another_class_added_or_removed_leaves_the_folds_of_a_class_unchanged():
    ids, cls = _objects()
    full = C.assign_folds(ids, cls).set_index("benchmark_id")["fold"]
    keep = [i for i, c in enumerate(cls) if c != "QSO"]
    part = C.assign_folds([ids[i] for i in keep], [cls[i] for i in keep]).set_index("benchmark_id")["fold"]
    assert (part == full.loc[part.index]).all()
    extra_ids, extra_cls = ids + ["X00001", "X00002", "X00003", "X00004", "X00005"], cls + ["WD"] * 5
    more = C.assign_folds(extra_ids, extra_cls).set_index("benchmark_id")["fold"]
    assert (more.loc[full.index] == full).all()


def test_a_member_added_to_the_same_class_can_move_the_others_so_the_set_must_be_the_whole_train_split():
    """Why ``train_folds`` exists: the ranking is inside the class, so a filtered subset is cut differently from the whole."""
    ids, cls = _objects()
    whole = C.assign_folds(ids, cls).set_index("benchmark_id")["fold"]
    drop = {ids[i] for i in range(0, len(ids), 7)}
    sub = [(i, c) for i, c in zip(ids, cls) if i not in drop]
    part = C.assign_folds([i for i, _ in sub], [c for _, c in sub]).set_index("benchmark_id")["fold"]
    assert (part != whole.loc[part.index]).any()


def test_train_folds_cuts_the_complete_train_split_and_a_later_selection_keeps_the_folds():
    ids, cls = _objects()
    split = ["train" if i % 3 else ("calibration" if i % 2 else "test") for i in range(len(ids))]
    man = pd.DataFrame({"benchmark_id": ids, "truth_class": cls, "split": split, "ra": 1.0})
    tf = C.train_folds(man)
    assert set(tf["benchmark_id"]) == set(man.loc[man["split"] == "train", "benchmark_id"])
    assert len(tf) == int((man["split"] == "train").sum())
    # a user that only has a subset (e.g. the objects with a DR4 match) selects AFTER the call
    sel = tf[tf["benchmark_id"].isin(ids[::2])]
    again = C.train_folds(man.sample(frac=1.0, random_state=1)).set_index("benchmark_id")["fold"]
    assert (sel.set_index("benchmark_id")["fold"] == again.loc[sel["benchmark_id"]]).all()
    with pytest.raises(ValueError, match="no train rows"):
        C.train_folds(man.assign(split="test"))
    with pytest.raises(ValueError, match="lacks"):
        C.train_folds(man.drop(columns="split"))


def test_the_assignment_is_pinned_by_a_digest_so_a_change_of_the_rule_cannot_pass_unseen():
    """The scheme is part of the record: seed, ``sha256("<seed>|<class>|<id>")`` ranking, ``j % K``.  A new scheme must change this digest on purpose."""
    ids, cls = _objects(n_per_class=40)
    f = C.assign_folds(ids, cls)
    assert C.SEED == 20261206 and C.K == 5
    assert C.folds_digest(f) == "f22f0d7493c299abb20637c98ebad6bfaa76ec703ee8d5d6aab9746ce5ab92c6"
    # the rule written out once more, independently of the module: rank inside the class by the hash, the j-th goes to fold j % 5
    by_hand = {}
    for c in sorted(set(cls)):
        members = sorted(i for i, cc in zip(ids, cls) if cc == c)
        ranked = sorted(members, key=lambda i: hashlib.sha256(f"20261206|{c}|{i}".encode()).digest())
        for j, i in enumerate(ranked):
            by_hand[i] = j % 5
    assert dict(zip(f["benchmark_id"], f["fold"])) == by_hand


def test_the_digest_does_not_depend_on_the_row_order_of_the_frame_it_is_given():
    ids, cls = _objects()
    f = C.assign_folds(ids, cls)
    assert C.folds_digest(f.sample(frac=1.0, random_state=4)) == C.folds_digest(f)
    assert C.folds_digest(f.iloc[::-1]) == C.folds_digest(f)


def test_the_digest_depends_on_the_seed_and_on_k():
    ids, cls = _objects()
    base = C.folds_digest(C.assign_folds(ids, cls))
    assert C.folds_digest(C.assign_folds(ids, cls, seed=1)) != base
    assert C.folds_digest(C.assign_folds(ids, cls, k=4)) != base


def test_bad_input_is_refused_rather_than_cut_in_some_way():
    ids, cls = _objects()
    with pytest.raises(ValueError, match="at least 2"):
        C.assign_folds(ids, cls, k=1)
    with pytest.raises(ValueError, match="ids but"):
        C.assign_folds(ids, cls[:-1])
    with pytest.raises(ValueError, match="duplicate"):
        C.assign_folds(ids + ids[:1], cls + cls[:1])
    for bad in (None, "", "nan", float("nan"), "None"):
        c2 = list(cls)
        c2[4] = bad
        with pytest.raises(ValueError, match="no class"):
            C.assign_folds(ids, c2)
    with pytest.raises(ValueError, match="fewer than k"):
        C.assign_folds(ids + ["W0", "W1", "W2", "W3"], cls + ["WD"] * 4)


def _manifest():
    return pd.DataFrame(
        {
            "benchmark_id": ["T1", "T2", "C1", "X1", "X2"],
            "split": ["train", "train", "calibration", "test", "test"],
        }
    )


def test_the_guard_lets_train_and_calibration_ids_through():
    C.reject_split_ids(["T1", "T2", "C1"], _manifest())
    C.reject_split_ids(["T1", "T2", "C1"], _manifest(), allowed=("train", "calibration"))
    C.reject_split_ids([], _manifest())


def test_the_guard_refuses_a_test_id_and_an_id_no_split_table_knows():
    with pytest.raises(ValueError, match="forbidden split"):
        C.reject_split_ids(["T1", "X2"], _manifest())
    with pytest.raises(ValueError, match="no split table"):
        C.reject_split_ids(["T1", "NOPE"], _manifest())
    with pytest.raises(ValueError, match="outside the allowed"):
        C.reject_split_ids(["T1", "C1"], _manifest(), allowed=("train",))
    with pytest.raises(ValueError, match="forbidden split"):  # the whole call fails on ONE test id among many
        C.reject_split_ids([f"T{i}" for i in range(1, 3)] * 50 + ["X1"], _manifest())


def test_the_guard_reads_a_numeric_looking_id_as_text():
    man = pd.DataFrame({"benchmark_id": [101, 102], "split": ["train", "test"]})
    C.reject_split_ids(["101"], man)
    with pytest.raises(ValueError, match="forbidden split"):
        C.reject_split_ids([102], man)

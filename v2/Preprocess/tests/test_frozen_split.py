"""The frozen train / calibration / test split (2.62.15, task "서"; ``benchmark/split_key/frozen_split.py``, design ``SPLIT_KEY_DESIGN_2026-11-28.md`` option B).

What has to hold:

1. **0 objects move**: on every committed truth table the split looked up by the stable key is the split the old rule (SHA-256 of the row-number ``benchmark_id``) gave (the proof table
   is ``benchmark/split_key/results_2026-11-30/frozen_vs_old_rule.csv``), so the SDSS test split is still 1,991 objects and the DESI external one 962;
2. **shuffling, renumbering, deleting and adding rows leave the split of every other object unchanged**, which the old rule did not (it moved more than a third of the objects behind a
   deleted row; the test shows both);
3. a new object gets the hash of its stable key (same function and salt as before), whatever its row number is;
4. the consumers (``validate_catalog_truth.py`` and the Classifier scripts) use the lookup, and no script sends a row-number ``benchmark_id`` through a raw hash again.
"""

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "split_key"))
sys.path.insert(0, str(V2 / "benchmark"))
import freeze_splits as FZ  # noqa: E402
import frozen_split as FS  # noqa: E402


def _toy(n=300, seed=0, table="star_truth"):
    """A truth table of ``n`` objects with the columns of ``star_truth`` that matter: ``specobjid`` (stable) and the row-number ``benchmark_id``."""
    rng = np.random.default_rng(seed)
    ids = rng.choice(10**17, size=n, replace=False) + 299_000_000_000_000_000
    return pd.DataFrame(dict(specobjid=ids, benchmark_id=[f"STARTRD{i + 1:06d}" for i in range(n)], star_truth_class="NORMAL_STAR"))


def _freeze(frame, tmp_path, table="star_truth", force=None):
    """A frozen file made from ``frame`` with the OLD rule (what ``freeze_splits.py --write`` does), or with ``force`` for the whole table."""
    salt = FS.TABLES[table][1]
    split = force or frame.benchmark_id.map(lambda b: FS.hash_split(salt + b))
    p = tmp_path / "frozen.csv"
    pd.DataFrame(dict(table=table, key=FS.key_strings(frame.specobjid), split=split, benchmark_id_at_freeze=frame.benchmark_id)).to_csv(p, index=False)
    FS._frozen.cache_clear()
    return p


def legacy(frame, salt="star-wd:"):
    return frame.benchmark_id.map(lambda b: FS.hash_split(salt + b))


# ---- 1. zero objects move on the committed tables --------------------------------------------------------------------------------------------------------------------------------------------


def test_no_object_of_the_committed_truth_tables_moves():
    v = FZ.verify().set_index("table")
    assert set(v.index) == set(FS.TABLES)
    assert (v.objects_that_move_vs_old_rule == 0).all()
    assert (v.not_in_frozen_file == 0).all() and (v.in_frozen_file == v.rows).all()
    for s in FS.NAMES:
        assert (v[f"{s}_old"] == v[f"{s}_frozen"]).all()
    assert v.loc["sdss_ground_truth", "test_frozen"] == 1991 and v.loc["desi_external_truth", "test_frozen"] == 962  # the numbers README / ALGORITHM quote


def test_the_frozen_file_is_the_old_rule_of_the_ids_it_records():
    t = pd.read_csv(FS.FROZEN, dtype=str, keep_default_na=False)
    assert list(t.columns) == ["table", "key", "split", "benchmark_id_at_freeze"]
    assert not t.duplicated(["table", "key"]).any()
    for table, g in t.groupby("table"):
        salt = FS.TABLES[table][1]
        assert (g.benchmark_id_at_freeze.map(lambda b: FS.hash_split(salt + b)) == g.split).all(), table
    assert t.equals(t.sort_values(["table", "key"], kind="mergesort").reset_index(drop=True))  # sorted: the file does not depend on the order of the truth rows


FROZEN_SHA256 = "306b6173727e3cf22de4239fb8618a411f750b7d017f12d34e21e8489f9dd2c9"  # split_frozen.csv as written by ``freeze_splits.py --write`` (2.62.15)


def test_the_frozen_file_is_only_changed_on_purpose():
    """The file is the definition of the split: an edit is a decision.  New objects are pinned with ``freeze_splits.py --append`` (existing entries are never rewritten); then this pin is
    updated in the same commit, like the manifest of the truth tables (``truth_manifest.py build``)."""
    import hashlib

    assert hashlib.sha256(FS.FROZEN.read_bytes()).hexdigest() == FROZEN_SHA256


def test_the_proof_table_in_the_results_folder_is_the_current_proof():
    p = V2 / "benchmark" / "split_key" / "results_2026-11-30" / "frozen_vs_old_rule.csv"
    got = pd.read_csv(p).set_index("table")
    cur = FZ.verify().set_index("table")
    assert (got.objects_that_move_vs_old_rule == 0).all()
    assert got.rows.equals(cur.rows)  # a committed truth table that changed makes this fail: re-run freeze_splits.py --verify


def test_the_registry_agrees_with_the_design_study_tables():
    spec = importlib.util.spec_from_file_location("split_key_impact", V2 / "benchmark" / "split_key" / "split_key_impact.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    study = {name: (rel, salt, stable) for name, rel, salt, stable, *_ in m.TABLES}
    for name, (rel, salt, key) in FS.TABLES.items():
        assert study[name] == (rel, salt, key), name


# ---- 2./3. shuffling, renumbering, deleting, adding -------------------------------------------------------------------------------------------------------------------------------------------


def test_shuffling_renumbering_deleting_and_adding_rows_leave_every_other_split_unchanged(tmp_path):
    t = _toy()
    p = _freeze(t, tmp_path)
    base = dict(zip(FS.key_strings(t.specobjid), FS.assign(t, "star_truth", p)))
    assert set(base.values()) == set(FS.NAMES)

    # shuffle the rows
    sh = t.sample(frac=1.0, random_state=3)
    assert dict(zip(FS.key_strings(sh.specobjid), FS.assign(sh, "star_truth", p))) == base

    # delete row 100 and renumber the list the way the builder does
    dl = t.drop(index=100).reset_index(drop=True)
    dl["benchmark_id"] = [f"STARTRD{i + 1:06d}" for i in range(len(dl))]
    got = dict(zip(FS.key_strings(dl.specobjid), FS.assign(dl, "star_truth", p)))
    assert got == {k: v for k, v in base.items() if k in got} and len(got) == len(t) - 1
    moved_old = int((legacy(dl) != legacy(t).drop(index=100).reset_index(drop=True)).sum())
    assert moved_old > len(dl) // 3  # what the old rule did: about half of the 199 objects behind the deleted row changed split

    # add new rows in the middle and at the end (and renumber)
    extra = _toy(40, seed=9)[["specobjid"]]
    ad = pd.concat([t.iloc[:50][["specobjid"]], extra.iloc[:20], t.iloc[50:][["specobjid"]], extra.iloc[20:]], ignore_index=True)
    ad["benchmark_id"] = [f"STARTRD{i + 1:06d}" for i in range(len(ad))]
    ad_split = dict(zip(FS.key_strings(ad.specobjid), FS.assign(ad, "star_truth", p)))
    assert all(ad_split[k] == v for k, v in base.items())  # the existing objects: unchanged
    for k in FS.key_strings(extra.specobjid):
        assert ad_split[k] == FS.hash_split("star-wd:" + k)  # a new object: the hash of its stable key, not of its row number


def test_the_frozen_split_wins_over_the_hash_for_an_object_that_is_in_the_file(tmp_path):
    t = _toy(60)
    p = _freeze(t, tmp_path, force="test")  # a split the hash would not give
    assert (FS.assign(t, "star_truth", p) == "test").all()
    new = pd.DataFrame(dict(specobjid=[299_123_456_789_012_345], benchmark_id=["STARTRD000001"]))
    assert FS.assign(new, "star_truth", p).iloc[0] == FS.hash_split("star-wd:299123456789012345")


def test_the_stable_key_must_exist_be_unique_and_not_be_read_as_a_float():
    s = pd.Series([299_496_549_392_607_232, 2.0e18, float("nan")], name="specobjid")
    with pytest.raises(ValueError, match="no stable key"):
        FS.key_strings(s)
    assert list(FS.key_strings(pd.Series([3.0, 4.0]))) == ["3", "4"]
    with pytest.raises(ValueError, match="not unique"):
        FS.assign(pd.DataFrame(dict(specobjid=[1, 1], benchmark_id=["A", "B"])), "star_truth")
    with pytest.raises(KeyError, match="no stable key column"):
        FS.assign(pd.DataFrame(dict(benchmark_id=["A"])), "star_truth")


def test_append_pins_new_objects_and_never_changes_an_existing_entry(tmp_path, monkeypatch):
    t = _toy(80)
    truth_csv = tmp_path / "truth.csv"
    t.to_csv(truth_csv, index=False)
    monkeypatch.setattr(FS, "TABLES", {"star_truth": (str(truth_csv), "star-wd:", "specobjid")})
    monkeypatch.setattr(FS, "FROZEN", tmp_path / "frozen.csv")
    monkeypatch.setattr(FS, "V2", Path("/"))  # an absolute path in the registry
    FS._frozen.cache_clear()
    FZ.build().to_csv(FS.FROZEN, index=False)
    before = pd.read_csv(FS.FROZEN, dtype=str)
    t2 = pd.concat([t.drop(index=0), _toy(10, seed=5)], ignore_index=True)
    t2["benchmark_id"] = [f"STARTRD{i + 1:06d}" for i in range(len(t2))]  # renumbered: every old benchmark_id now names another object
    t2.to_csv(truth_csv, index=False)
    after = FZ.append()
    assert len(after) == len(before) + 10
    old = after.merge(before, on=["table", "key"], suffixes=("", "_before"))
    assert len(old) == len(before) and (old.split == old.split_before).all() and (old.benchmark_id_at_freeze == old.benchmark_id_at_freeze_before).all()  # never rewritten
    FS._frozen.cache_clear()


# ---- the consumers -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def test_the_classifier_scripts_split_the_committed_tables_as_before():
    star = _load(V2 / "Classifier" / "train_validate_star_wd.py", "tv_star_wd_frozen")
    wd = _load(V2 / "Classifier" / "train_validate_wd_subtype.py", "tv_wd_frozen")
    st = pd.read_csv(V2 / "Classifier" / "star_truth.csv", low_memory=False)
    wt = pd.read_csv(V2 / "Classifier" / "wd_subtype_truth.csv", low_memory=False)
    assert list(st.benchmark_id.map(star.split_frozen)) == list(st.benchmark_id.map(star.split_for))
    assert list(wt.benchmark_id.map(wd.split_frozen)) == list(wt.benchmark_id.map(wd.split_for))
    with pytest.raises(KeyError, match="not in Classifier/star_truth.csv"):
        star.split_frozen("STARTRD999999")  # no silent fallback to the row-number hash for an id the table does not have
    assert star.split_for("DIVERSE_0123abcd") in FS.NAMES  # an id that is already a stable hash keeps the plain function (evaluate_star_diverse.py)


def test_no_script_sends_a_row_number_benchmark_id_through_a_raw_hash():
    allowed = {"evaluate_star_diverse.py"}  # DIVERSE_<hash> ids: stable by construction
    bad = []
    pat = re.compile(r"benchmark_id\.map\(\s*(?:core\.|_BROADBAND\.|V\.)?split_for\s*\)")
    for p in list((V2 / "Classifier").glob("*.py")) + list((V2 / "benchmark").rglob("*.py")):
        if p.name in allowed or "tests" in p.parts:
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if pat.search(line) and "# legacy: only for a truth file that is not a registered table" not in line:  # the one marked fallback of validate_catalog_truth.py
                bad.append(f"{p.relative_to(V2)}:{i}")
    assert not bad, f"row-number benchmark_id through a raw hash (use split_key/frozen_split.py): {bad}"


def _truth_csv(tmp_path, n_per_class=12):
    rows = []
    for ci, c in enumerate(("STAR", "GALAXY", "QSO")):
        for i in range(n_per_class):
            rows.append(dict(benchmark_id=f"TRD{len(rows) + 1:06d}", truth_class=c, ra=10.0 + len(rows) * 0.01, dec=1.0, specobjid=500_000_000_000_000_000 + ci * 1000 + i))
    t = pd.DataFrame(rows)
    t.to_csv(tmp_path / "truth.csv", index=False)
    (tmp_path / "cat").mkdir()
    return t


def run_validate(tmp_path, *extra):
    out = tmp_path / "ready"
    r = subprocess.run([sys.executable, str(V2 / "benchmark" / "validate_catalog_truth.py"), "--truth", str(tmp_path / "truth.csv"), "--catalog-root", str(tmp_path / "cat"), "--out", str(out), *extra],
                       capture_output=True, text=True)  # fmt: skip
    return r, out


def test_validate_catalog_truth_uses_the_frozen_split_for_a_registered_table_and_says_so_for_others(tmp_path):
    t = _truth_csv(tmp_path)
    r, out = run_validate(tmp_path, "--split-table", "sdss_ground_truth")
    assert r.returncode == 0, r.stderr
    got = pd.read_csv(out / "benchmark_manifest.csv").set_index("benchmark_id").split
    by_key = dict(zip(FS.key_strings(t.specobjid), FS.assign(t, "sdss_ground_truth")))  # not in the frozen file: the hash of the specobjid
    assert (got.reindex(t.benchmark_id).values == FS.assign(t, "sdss_ground_truth").values).all()
    assert (got.reindex(t.benchmark_id).values != t.benchmark_id.map(FS.hash_split).values).any()  # the rule is the stable key's, not the row number's
    # renumber and reverse the list: the split of every object follows its specobjid, not its row
    shifted = t.copy()
    shifted["benchmark_id"] = [f"TRD{i + 1000:06d}" for i in range(len(t))]
    shifted.iloc[::-1].to_csv(tmp_path / "truth.csv", index=False)
    r2, out2 = run_validate(tmp_path, "--split-table", "sdss_ground_truth")
    assert r2.returncode == 0, r2.stderr
    m2 = pd.read_csv(out2 / "benchmark_manifest.csv").set_index("benchmark_id").split
    assert {k: m2[b] for k, b in zip(FS.key_strings(shifted.specobjid), shifted.benchmark_id)} == by_key
    # an unregistered truth file keeps the old rule and says so
    t.to_csv(tmp_path / "truth.csv", index=False)
    r3, out3 = run_validate(tmp_path)
    assert r3.returncode == 0 and "not a registered truth table" in r3.stderr
    m3 = pd.read_csv(out3 / "benchmark_manifest.csv")
    assert (m3.split == m3.benchmark_id.map(FS.hash_split)).all()


def test_validate_catalog_truth_keeps_the_sky_cell_and_split_all_options(tmp_path):
    t = _truth_csv(tmp_path)
    t["sky_cell"] = [i // 4 for i in range(len(t))]
    t.to_csv(tmp_path / "truth.csv", index=False)
    r, out = run_validate(tmp_path, "--split-column", "sky_cell")
    assert r.returncode == 0, r.stderr
    m = pd.read_csv(out / "benchmark_manifest.csv")
    assert (m.split.values == t.sky_cell.map(lambda c: FS.hash_split(f"cell:{c}")).values).all()
    r, out = run_validate(tmp_path, "--split-all", "train")
    assert r.returncode == 0 and set(pd.read_csv(out / "benchmark_manifest.csv").split) == {"train"}


def test_an_integer_key_read_as_float_is_refused_not_rounded():
    """2.62.15 review: DESI targetids are above 2**53 (4,199 of 4,795 change through float); a float key would miss the frozen file without a word."""
    import pandas as pd
    import pytest

    key = 39637252686480579  # an odd DESI-like targetid
    assert FS.key_strings(pd.Series([key], name="desi_targetid")).iloc[0] == str(key)
    with pytest.raises(ValueError, match="above 2\\*\\*53"):
        FS.key_strings(pd.Series([float(key)], name="desi_targetid"))
    assert FS.key_strings(pd.Series([123.0], name="external_id")).iloc[0] == "123"  # a small whole number read as float is still fine

"""``benchmark/fit_fusion_weights.py`` after A3 (evaluation-session decision 2026-12-06/07, DR4 PREREG section 3.6): the fit is a function, the fit may read only train and
calibration rows, and the tool writes its ``run_info`` record.

The fit itself was not changed: ``main`` of the earlier version and ``fit_fusion_model`` give the same ``fusion_weights.json`` byte for byte (measured on the SDSS benchmark
in WORK_REPORT_2026-12-07_a3.md); these tests pin what a synthetic input can pin (same input, same bytes; masks equal to the default; a test id cannot enter).
"""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import fit_fusion_weights as F  # noqa: E402
import run_info as RI  # noqa: E402

CLASSES = ["STAR", "GALAXY", "QSO"]
S5 = F.load(V2 / "Preprocess" / "05_likelihood_vectors.py", "s5_for_fit_test")


def _synthetic(n_per_class=100, seed=0, dataset="synth"):
    """Rows of three classes, each with two evidence items that name the right class most of the time."""
    rng = np.random.default_rng(seed)
    rows = []
    for c in CLASSES:
        for i in range(n_per_class):
            items = []
            for rule, p in (("RA", 0.8), ("RB", 0.7)):
                cl = c if rng.random() < p else CLASSES[int(rng.integers(3))]
                items.append({"rule_id": rule, "class": cl, "score": float(rng.uniform(0.6, 0.95)), "kind": "rule"})
            k = len(rows)
            rows.append(
                {
                    "benchmark_id": f"{dataset[0].upper()}{k:05d}",
                    "evidence_json": json.dumps(items),
                    "truth_class": c,
                    "split": ("train", "train", "train", "calibration", "test")[k % 5],
                    "dataset": dataset,
                }
            )
    return pd.DataFrame(rows).sample(frac=1.0, random_state=seed + 1).reset_index(drop=True)


def _cfg(tmp_path, **kw):
    return F.FitConfig(truth=["synthetic"], out=tmp_path / "w.json", min_support=5, **kw)


def _bytes(model):
    return (json.dumps(model, indent=1, sort_keys=True) + "\n").encode()


def test_the_same_input_gives_the_same_bytes(tmp_path):
    ev = _synthetic()
    a = _bytes(F.fit_fusion_model(ev, S5, _cfg(tmp_path)))
    b = _bytes(F.fit_fusion_model(ev.copy(), S5, _cfg(tmp_path)))
    assert hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest()
    m = json.loads(a)
    assert m["provenance"]["train_rows"] > 100 and set(m["classes"]) == set(CLASSES) and m["coef"]
    assert "test" in m["provenance"] and m["provenance"]["test"]["synth"]["rows"] == int((ev.split == "test").sum())


def test_the_same_input_gives_the_same_bytes_with_augmentation_and_per_dataset_targets(tmp_path):
    ev = pd.concat([_synthetic(seed=0, dataset="one"), _synthetic(seed=5, dataset="two")], ignore_index=True)
    kw = dict(augment_drop=["RA", "RB,RA"], target_scope="each", drop_keys=["RB:QSO"])
    a = _bytes(F.fit_fusion_model(ev, S5, _cfg(tmp_path, **kw)))
    b = _bytes(F.fit_fusion_model(ev.copy(), S5, _cfg(tmp_path, **kw)))
    assert a == b
    m = json.loads(a)
    assert set(m["provenance"]["test"]) == {"one", "two"} and m["provenance"]["excluded_keys"] == ["RB:QSO"]


def test_masks_equal_to_the_default_rows_give_the_default_model(tmp_path):
    ev = _synthetic()
    default = _bytes(F.fit_fusion_model(ev, S5, _cfg(tmp_path)))
    explicit = _bytes(F.fit_fusion_model(ev, S5, _cfg(tmp_path), fit_mask=ev.split.eq("train").to_numpy(), cal_mask=ev.split.eq("calibration").to_numpy()))
    assert default == explicit


def test_a_fold_of_the_train_split_fits_without_the_test_report(tmp_path):
    ev = _synthetic()
    tr = ev.split.eq("train").to_numpy()
    held = tr & (np.arange(len(ev)) % 5 == 0)
    m = F.fit_fusion_model(ev, S5, _cfg(tmp_path), fit_mask=tr & ~held, cal_mask=held, report_test=False)
    assert "test" not in m["provenance"] and m["provenance"]["calibration_rows"] <= int(held.sum())
    assert m["provenance"]["train_rows"] <= int((tr & ~held).sum())


class _Spy:
    """Stage 5 as the fit sees it, with ``fuse_many`` recording whether an evidence list of a test row ever reaches it."""

    def __init__(self, s5):
        self._s5, self.test_rows_evaluated = s5, 0

    def __getattr__(self, name):
        return getattr(self._s5, name)

    def fuse_many(self, lists, *a, **k):
        self.test_rows_evaluated += sum(any(i.get("rule_id") == "TESTROW" for i in items) for items in lists)
        return self._s5.fuse_many(lists, *a, **k)


def test_with_report_test_false_no_test_row_is_evaluated_and_with_true_every_one_is(tmp_path):
    """A cross-validation fold must not touch the test split (it is looked at once, PREREG 3.6): the marker rule exists on test rows only."""
    ev = _synthetic()
    te = ev.split.eq("test").to_numpy()

    def mark(raw):
        return json.dumps(json.loads(raw) + [{"rule_id": "TESTROW", "class": "STAR", "score": 0.7, "kind": "rule"}])

    ev.loc[te, "evidence_json"] = ev.loc[te, "evidence_json"].map(mark)
    quiet = _Spy(S5)
    F.fit_fusion_model(ev, quiet, _cfg(tmp_path), report_test=False)
    assert quiet.test_rows_evaluated == 0
    loud = _Spy(S5)
    F.fit_fusion_model(ev, loud, _cfg(tmp_path))
    assert loud.test_rows_evaluated >= int(te.sum())


def test_a_test_row_in_the_fit_rows_or_the_calibration_rows_fails_before_anything_is_fitted(tmp_path):
    ev = _synthetic()
    tr = ev.split.eq("train").to_numpy()
    ca = ev.split.eq("calibration").to_numpy()
    te = ev.split.eq("test").to_numpy()
    one_test = np.zeros(len(ev), dtype=bool)
    one_test[np.flatnonzero(te)[0]] = True
    with pytest.raises(ValueError, match="forbidden split"):
        F.fit_fusion_model(ev, S5, _cfg(tmp_path), fit_mask=tr | one_test)
    with pytest.raises(ValueError, match="forbidden split"):
        F.fit_fusion_model(ev, S5, _cfg(tmp_path), cal_mask=ca | one_test)
    with pytest.raises(ValueError, match="forbidden split"):
        F.fit_fusion_model(ev, S5, _cfg(tmp_path), fit_mask=te)
    assert not (tmp_path / "w.json").exists()


def test_a_split_table_from_another_source_catches_a_row_whose_split_label_was_edited(tmp_path):
    ev = _synthetic()
    key = ev["dataset"] + "|" + ev["benchmark_id"]
    table = pd.DataFrame({"benchmark_id": key, "split": ev["split"]})
    F.fit_fusion_model(ev, S5, _cfg(tmp_path), split_table=table)  # the table agrees with the rows: fine
    i = int(np.flatnonzero(ev.split.eq("test").to_numpy())[0])
    edited = ev.copy()
    edited.loc[i, "split"] = "train"  # the rows now say "train" for an object the table knows as a test object
    with pytest.raises(ValueError, match="forbidden split"):
        F.fit_fusion_model(edited, S5, _cfg(tmp_path), split_table=table)
    j = int(np.flatnonzero(ev.split.eq("train").to_numpy())[0])
    with pytest.raises(ValueError, match="no split table"):  # a fit row the table does not list cannot be vouched for as non-test
        F.fit_fusion_model(ev, S5, _cfg(tmp_path), split_table=table.drop(index=j))


def test_the_same_id_in_two_benchmarks_is_two_objects_for_the_guard():
    base = _synthetic(seed=0, dataset="one")
    two = base.copy()
    two["dataset"] = "two"
    two["split"] = np.roll(base["split"].to_numpy(), 1)  # the same ids with other labels
    ev = pd.concat([base, two], ignore_index=True)
    train_two = (ev.dataset.eq("two") & ev.split.eq("train")).to_numpy()
    test_in_one = set(base.loc[base.split.eq("test"), "benchmark_id"])
    assert test_in_one & set(ev.loc[train_two, "benchmark_id"])  # some of these ids are test objects of the OTHER benchmark
    F.guard_fit_rows(ev, train_two)  # keyed by dataset and id: a train row of "two" is not the test row of "one"
    with pytest.raises(ValueError, match="forbidden split"):
        F.guard_fit_rows(ev, (ev.dataset.eq("two") & ev.split.eq("test")).to_numpy())


def _fake_main(tmp_path, monkeypatch, ev):
    """Run ``main`` on tiny files: the evidence table is replaced (the stage 3/4 run on the benchmark takes a minute); everything else is the real path."""
    truth = tmp_path / "set_a" / "truth.csv"
    truth.parent.mkdir()
    truth.write_text("benchmark_id\n" + "\n".join(ev.benchmark_id) + "\n")
    root = tmp_path / "cat"
    root.mkdir()
    (root / "x.csv").write_text("a\n1\n")
    man = tmp_path / "manifest.csv"
    ev[["benchmark_id", "truth_class", "split"]].to_csv(man, index=False)
    monkeypatch.setattr(F, "evidence_table", lambda t, r: ev[["benchmark_id", "evidence_json"]].copy())
    out = tmp_path / "res" / "fusion_weights.json"
    out.parent.mkdir()
    argv = ["fit_fusion_weights.py", "--truth", str(truth), "--catalog-root", str(root), "--manifest", str(man), "--out", str(out), "--min-support", "5"]
    monkeypatch.setattr(sys, "argv", argv)
    return out, truth, man


def test_main_writes_the_weights_and_the_run_info_record_beside_them(tmp_path, monkeypatch, capsys):
    ev = _synthetic()
    out, truth, man = _fake_main(tmp_path, monkeypatch, ev)
    F.main()
    capsys.readouterr()
    info = RI.target(out)
    assert info.exists() and info.parent == out.parent and info.name != out.name
    rec = json.loads(info.read_text())
    assert rec["status"] == "ok" and rec["argv"][-1] == "5"
    paths = {Path(i["path"]).name: i["sha256"] for i in rec["inputs"] if i.get("sha256")}
    assert paths["truth.csv"] == hashlib.sha256(truth.read_bytes()).hexdigest()
    assert paths["manifest.csv"] == hashlib.sha256(man.read_bytes()).hexdigest()
    # the weights file is exactly what the function gives for the same rows (main added nothing and took nothing away)
    ev2 = ev[["benchmark_id", "evidence_json"]].merge(ev[["benchmark_id", "truth_class", "split"]], on="benchmark_id")
    ev2["dataset"] = "set_a"
    cfg = F.FitConfig(truth=[truth], out=out, min_support=5)
    assert out.read_bytes() == _bytes(F.fit_fusion_model(ev2, S5, cfg))


def test_a_failed_run_leaves_the_earlier_weights_file_alone(tmp_path, monkeypatch):
    """No train row left (the manifest calls them all ``test``): the fit fails and the weights written before stay as they were."""
    ev = _synthetic()
    out, truth, man = _fake_main(tmp_path, monkeypatch, ev)
    F.main()
    first = out.read_bytes()
    m = pd.read_csv(man)
    m.loc[m.split.eq("train"), "split"] = "test"
    m.to_csv(man, index=False)
    with pytest.raises(Exception):
        F.main()
    assert out.read_bytes() == first  # the failed run left the earlier file alone


def test_the_tool_is_not_on_the_run_info_pending_list_any_more():
    pending = (V2 / "benchmark" / "run_info_pending.txt").read_text().splitlines()
    assert "benchmark/fit_fusion_weights.py" not in [x.strip() for x in pending]
    assert "run_info" in (V2 / "benchmark" / "fit_fusion_weights.py").read_text()


def test_the_config_names_are_the_argument_names():
    """``main`` fills ``FitConfig`` from the parsed namespace by field name; a renamed argument must not drop out silently."""
    src = (V2 / "benchmark" / "fit_fusion_weights.py").read_text()
    for f in F.FitConfig.__dataclass_fields__:
        assert f'"--{f.replace("_", "-")}"' in src, f

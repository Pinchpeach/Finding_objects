"""The comparison tools write only anchor independent readings as comparison columns (2.62.14; METRICS.md; ``association_truth/metric_names.py``).

The rule: ``right_object``, ``wrong_object``, ``unidentified``, ``shared``, ``displaced`` and ``shifted_any_pct`` may be compared between variants; ``matched``, ``correct``, ``false``, ``unknown``,
``missed``, ``rightly_alone``, the ``alone_*`` split and everything derived from them move with the anchor of an object, so they stay as plain per-variant counts or carry the suffix ``_legacy``.
Every tool that compares variants runs ``metric_names.check`` on its own output; here each of them is run on synthetic input and its columns are held to the rule, METRICS.md and the module agree
on which reading is which, and a tool that would write ``d_correct`` or ``missed_pct`` is refused.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
for sub in ("benchmark/association_truth", "benchmark/association_ambiguity", "benchmark", "Preprocess/tests"):
    sys.path.insert(0, str(V2 / sub))
import metric_names as MN  # noqa: E402
import test_association_metric_invariance as INV  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


CV = _load(V2 / "benchmark" / "association_ambiguity" / "compare_variants.py", "compare_variants_mn")
RR = _load(V2 / "benchmark" / "association_truth" / "right_object_recount.py", "right_object_recount_mn")
SN = _load(V2 / "benchmark" / "association_truth" / "summarize_native_error_variants.py", "summarize_native_error_variants_mn")
OC = _load(V2 / "benchmark" / "association_truth" / "outside_cosmos_summary.py", "outside_cosmos_summary_mn")
DT = _load(V2 / "benchmark" / "lowlat_qso" / "decision_table_combos.py", "decision_table_combos_mn")


def run(mod, monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", [mod.__name__, *map(str, args)])
    assert mod.main() == 0


# ---- the rule itself ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------


def test_the_rule_names_what_moves_with_the_anchor():
    for ok in ("right_object", "wrong_object", "unidentified", "shared", "displaced", "shifted_any_pct", "d_right_object_pp", "d_shared", "right_object_to_wrong_object", "with_expected",
               "d_missed_legacy", "missed_pct_legacy", "relabel_share_of_d_correct_legacy_pct", "assoc_cal9_AllWISE_false_missed_pct_legacy", "correct", "missed", "alone_identified",
               "anchored_by_AllWISE", "d_anchored_by_AllWISE_pct", "objects_differing_from_base", "merged_gt1", "extra_fragment_objects"):  # fmt: skip
        assert MN.violations([ok]) == [], ok
    for bad in ("d_correct", "d_missed", "d_alone_identified", "missed_pct", "false_pct_of_matched_known", "shifted_false_pct", "d_shifted_false_pct_AllWISE", "net_correct", "new_false",
                "lost_correct", "switched_to_false", "newly_joined", "unjoined_now", "d_false_pp", "d_rightly_alone", "allwise_rows_joined", "false_wilson", "assoc_cal9_AllWISE_false_missed_pct"):  # fmt: skip
        assert MN.violations([bad]) == [bad], bad
    with pytest.raises(SystemExit, match="d_correct"):
        MN.check(["right_object", "d_correct"], "a tool")
    df = pd.DataFrame(columns=["variant", "correct", "d_correct", "missed_pct", "right_object"])
    assert list(MN.legacy(df).columns) == ["variant", "correct", "d_correct_legacy", "missed_pct_legacy", "right_object"]  # a level stays, a comparison of it is renamed


def test_metrics_md_and_the_module_agree_on_which_reading_is_which():
    text = (V2 / "benchmark" / "association_truth" / "METRICS.md").read_text(encoding="utf-8")
    rows = {}
    for line in text.splitlines():
        if line.startswith("| ") and line.count("|") >= 5:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            for name in re.findall(r"`([a-z_0-9]+)`", cells[0]):
                rows.setdefault(name, cells)
    for name in ("right_object", "wrong_object", "unidentified", "shared", "displaced", "shifted_any_pct"):
        assert name in rows and rows[name][2].replace("*", "").startswith("아니오"), f"{name} must be marked as independent of the anchor in METRICS.md"
        assert not MN.is_anchor_dependent(name), name
    for name in ("matched", "correct", "unknown", "rightly_alone", "missed", "shifted_false_pct", "false_pct_of_matched_known"):
        assert name in rows and not rows[name][2].replace("*", "").startswith("아니오"), f"{name} must be marked as anchor dependent in METRICS.md"
        assert rows[name][3].replace("*", "").startswith("아니오") or "참고" in rows[name][3], f"{name} must not be marked for variant comparison"
        assert MN.is_anchor_dependent(name), name
    assert "anchored_by_" in text and "_legacy" in text  # the descriptor and the suffix are explained where the table is


# ---- every tool, on synthetic input -------------------------------------------------------------------------------------------------------------------------------------------------------------


def _measure_dir(root: Path, variant: str, kind: str):
    """``measure_association.py`` outputs of one variant: the scene of the invariance tests twice (two fields), presented as ``kind``."""
    d = root / variant
    d.mkdir(parents=True)
    detail, structure = [], []
    for f in ("deep_cosmos_1", "deep_cosmos_2"):
        rec = INV.MA.measure_field(INV.presentation(kind), INV._truth())
        det = rec.pop("_detail")
        det["field"] = f
        detail.append(det)
        structure.append(dict(field=f, n_objects=rec["n_objects"], merged_objects_gt1=rec["merged_objects_gt1"], merged_objects_gt2=rec["merged_objects_gt2"]))
    pd.concat(detail, ignore_index=True).to_csv(d / f"rows_{variant}.csv.gz", index=False)
    pd.DataFrame(structure).to_csv(d / f"structure_{variant}.csv", index=False)


def test_compare_variants_writes_anchor_independent_tables_and_the_old_ones_as_legacy(tmp_path, monkeypatch):
    _measure_dir(tmp_path / "m", "base", "baseline")
    _measure_dir(tmp_path / "m", "anchor", "anchor")
    run(CV, monkeypatch, "--measure", tmp_path / "m", "--variants", "base", "anchor", "--boot", 40, "--out", tmp_path / "o")
    out = tmp_path / "o"
    for name in ("rates", "exchange", "paired", "structure"):
        assert MN.violations(pd.read_csv(out / f"{name}.csv").columns) == [], name
    for name in ("rates_legacy", "exchange_legacy", "paired_legacy"):
        assert (out / f"{name}.csv").exists()
    ex = pd.read_csv(out / "exchange.csv").set_index("catalog").loc["AllWISE"]
    assert ex["paired_rows"] == 12 and all(ex[k] == 0 for k in ex.index if k not in ("variant", "catalog", "paired_rows"))  # only the anchor changed: nothing moved
    pr = pd.read_csv(out / "paired.csv").set_index("catalog").loc["AllWISE"]
    assert all(pr[f"d_{k}_pp"] == 0 for k in INV.READINGS) and pr["d_right_object_ci"] == "0.000 to 0.000"
    leg = pd.read_csv(out / "exchange_legacy.csv").set_index("catalog").loc["AllWISE"]
    assert leg["newly_joined"] + leg["unjoined_now"] > 0  # the legacy table sees the anchor change as joins and losses: why it is not used
    rates = pd.read_csv(out / "rates.csv").set_index(["variant", "catalog"])
    assert rates.loc[("base", "AllWISE"), "right_object"] == 6 and rates.loc[("anchor", "AllWISE"), "right_object"] == 6


def test_compare_variants_without_the_per_row_classes_writes_only_the_legacy_tables(tmp_path, monkeypatch):
    for v, kind in (("base", "baseline"), ("anchor", "anchor")):
        _measure_dir(tmp_path / "m", v, kind)
        f = tmp_path / "m" / v / f"rows_{v}.csv.gz"
        pd.read_csv(f).drop(columns=["own_read", "shared", "displaced"]).to_csv(f, index=False)  # a measurement made before 2.62.14
    (tmp_path / "o").mkdir()
    for name in ("rates", "exchange", "paired"):  # the tables of an earlier run in the same folder (Codex review of 2.62.14): removed, not left next to this run's legacy ones
        (tmp_path / "o" / f"{name}.csv").write_text("variant,catalog\nold,AllWISE\n")
    run(CV, monkeypatch, "--measure", tmp_path / "m", "--variants", "base", "anchor", "--boot", 40, "--out", tmp_path / "o")
    names = sorted(p.name for p in (tmp_path / "o").glob("*.csv"))
    assert names == ["exchange_legacy.csv", "paired_legacy.csv", "rates_legacy.csv", "structure.csv"]  # no "rates.csv" that pretends to be the new table


def _recount_per_field(variants):
    out = []
    for v, chg in variants.items():
        for f in INV.__dict__.get("FIELDS", ["deep_cosmos_1", "deep_cosmos_2"]):
            r = dict(variant=v, field=f, catalog="AllWISE", rows=100, no_expected=10, matched=60, correct=50, false=2, unknown=8, missed=20, rightly_alone=20, alone_identified=15, alone_wrong=0,
                     alone_unidentified=5, shared=3, displaced=4, shift_rows=100, shift_false=10, shift_any=12)  # fmt: skip
            for k, d in chg.items():
                r[k] += d
            out.append(r)
    return pd.DataFrame(out)


def test_right_object_recount_names_its_changes_by_the_anchor_independent_readings(tmp_path):
    per = _recount_per_field({"base": {}, "v": dict(correct=+1, alone_identified=-1, matched=+1, shared=-1)})
    fields = sorted(per.field.unique())
    counts, delta = RR.compute(per, {"all": fields}, "base")
    assert MN.violations(counts.columns) == [] and MN.violations(delta.columns) == []
    d = delta.iloc[0]
    assert d["d_right_object"] == 0 and d["d_correct_legacy"] == 2 and d["d_shared"] == -2 and d["relabel_share_of_d_correct_legacy_pct"] == 100.0
    assert {"d_wrong_object_pp", "d_unidentified_pp", "d_shared_pp", "d_displaced_pp", "d_right_object_ci"} <= set(delta.columns)  # the bootstrap covers the five readings
    assert not any(c.startswith("d_missed") and not c.endswith("_legacy") for c in delta.columns)


def _measure_summary_dir(root: Path, variants: list[str]):
    base_cols = dict(half="all", rows=100, with_expected=90, matched=60, correct=50, false=2, unknown=8, missed=20, rightly_alone=20, alone_identified=15, alone_wrong=0, alone_unidentified=5,
                     false_pct_of_matched_known=3.8, false_wilson="1-9", missed_pct_of_expected=22.2, shifted_false_pct=10.0, shifted_any_pct=12.0, shared=3, displaced=4)  # fmt: skip
    for v in variants:
        (root / f"meas_{v}").mkdir(parents=True)
        rows = [dict(variant=v, catalog=c, **base_cols) for c in ("AllWISE", "GALEX AIS")]
        pd.DataFrame(rows).to_csv(root / f"meas_{v}" / f"false_missed_{v}.csv", index=False)
        (root / v / "f1").mkdir(parents=True)
        pd.DataFrame(dict(object_id=["a", "a", "b"], detection_id=["x", "y", "z"], object_anchor_catalog=["AllWISE", "AllWISE", "GALEX AIS"])).to_csv(root / v / "f1" / "source_association.csv", index=False)


def test_summarize_native_error_variants_has_no_change_column_of_an_anchor_dependent_reading(tmp_path, monkeypatch):
    _measure_summary_dir(tmp_path / "r", ["base", "allwise"])
    run(SN, monkeypatch, "--root", tmp_path / "r", "--out", tmp_path / "o", "--variants", "base", "allwise")
    t = pd.read_csv(tmp_path / "o" / "native_error_false_missed.csv")
    assert MN.violations(t.columns) == []
    assert {"d_right_object", "d_wrong_object", "d_unidentified", "d_shared", "d_displaced", "d_shifted_any_pct", "missed_pct_of_expected_legacy", "shifted_false_pct_legacy"} <= set(t.columns)
    assert not [c for c in t.columns if c.startswith("d_") and MN.is_anchor_dependent(c)]


def test_outside_cosmos_summary_keeps_only_the_anchor_independent_chance_join_rate_as_a_comparison(tmp_path, monkeypatch):
    for v in ("base", "floored"):
        for s in ("real",):
            for sub in (v, f"{v}_shift"):
                d = tmp_path / "r" / s / sub / "f1"
                d.mkdir(parents=True)
                pd.DataFrame(dict(object_id=["a", "a", "b"], detection_id=["x", "y", "z"], catalog=["AllWISE", "DESI Legacy Surveys DR10", "AllWISE"], association_status=["new", "matched", "new"],
                                  object_anchor_catalog=["AllWISE", "AllWISE", "AllWISE"])).to_csv(d / "source_association.csv", index=False)  # fmt: skip
    run(OC, monkeypatch, "--root", tmp_path / "r", "--sets", "real", "--variants", "base", "floored", "--out", tmp_path / "o")
    t = pd.read_csv(tmp_path / "o" / "outside_cosmos.csv")
    assert MN.violations(t.columns) == []
    assert "d_shifted_any_pct_all" in t.columns and "shifted_false_pct_legacy_all" in t.columns and "allwise_rows_joined_legacy" in t.columns
    assert not [c for c in t.columns if c.startswith("d_") and MN.is_anchor_dependent(c)]


def test_the_decision_table_association_columns_are_the_five_readings_and_the_legacy_ones(tmp_path):
    rec = pd.DataFrame([dict(variant=v, split=sp, catalog=c, with_expected=100, right_object=80, wrong_object=2, unidentified=18, shared=5, displaced=6)
                        for v in ("base", "same_nearest") for sp in ("cal9", "conf17") for c in ("AllWISE", "GALEX AIS")])  # fmt: skip
    rec.to_csv(tmp_path / "recount_counts.csv", index=False)
    cols = DT.invariant_assoc_cols(tmp_path, "same_nearest")
    assert MN.violations(cols) == []
    assert cols["assoc_cal9_AllWISE_right_object_pct"] == "80.00" and cols["assoc_conf17_GALEX_shared"] == 5 and cols["assoc_cal9_GALEX_displaced"] == 6
    assert len(cols) == 2 * 2 * 5
    with pytest.raises(SystemExit, match="fixed_same_nearest"):
        DT.invariant_assoc_cols(tmp_path, "fixed_same_nearest")  # an association that was not measured with the fixed tools is refused, not left empty


def test_the_committed_decision_table_has_only_invariant_or_legacy_association_columns():
    t = pd.read_csv(V2 / "benchmark" / "lowlat_qso" / "results_2026-11-30" / "decision_table.csv")
    assoc = [c for c in t.columns if c.startswith("assoc_")]
    assert MN.violations(assoc) == []
    assert len(t) == 11 and sum(c.endswith("_legacy") for c in assoc) == 10 and sum(not c.endswith("_legacy") for c in assoc) == 20
    assert not [c for c in t.columns if c in ("assoc_cal9_AllWISE_false_missed_pct", "assoc_new_joins_false_all")]  # the old names are gone
    info = json.loads((V2 / "benchmark" / "lowlat_qso" / "results_2026-11-30" / "decision_table.run_info.json").read_text())
    assert info["status"] == "ok"


def test_the_label_readings_that_move_with_the_printed_position_say_so_in_the_decision_table():
    """2.62.14 review: ``exists`` (and ``pick`` / ``every``) count a truth source as right when an object of its class lies near it, so a run that only moves the printed position
    changes them; a position column built from them carries ``_position_effect`` (METRICS.md 6), the class-only ``exists_both_near`` does not need to."""
    t = pd.read_csv(V2 / "benchmark" / "lowlat_qso" / "results_2026-11-30" / "decision_table.csv")
    for c in t.columns:
        words = c.split("_")
        if c.startswith("position_") and any(w in ("exists", "pick", "every") for w in words) and "both" not in words:
            assert c.endswith("_position_effect"), c

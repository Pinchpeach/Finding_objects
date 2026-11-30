"""The comparison of the VizieR form probe (2.62.20): the same rows as text whatever their order, requests counted per collector."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Get_data"))
import probe_vizier_form as P  # noqa: E402


def _run(d: Path, rows: dict, log: list[str], status=None):
    d.mkdir(parents=True)
    summ = []
    for name, frame in rows.items():
        f = ""
        if frame is not None:
            f = str(d / f"{name}_tag.csv")
            frame.to_csv(f, index=False)
        summ.append(dict(collector=name, status=(status or {}).get(name, "ok" if frame is not None and len(frame) else "empty"), rows=0 if frame is None else len(frame),
                         elapsed_seconds=4.0, output_file=f))  # fmt: skip
    pd.DataFrame(summ).to_csv(d / "collection_summary_tag.csv", index=False)
    (d / "run.log").write_text("\n".join(log) + "\n")


def test_the_same_rows_in_another_order_are_identical_and_a_changed_value_is_not():
    a = pd.DataFrame({"id": ["1", "2"], "x": ["0.1", "0.2"]})
    assert P.same_rows(a, a.iloc[::-1].reset_index(drop=True))
    assert not P.same_rows(a, a.assign(x=["0.1", "0.20"]))
    assert not P.same_rows(a, a[["x", "id"]])
    assert P.same_rows(None, None) and not P.same_rows(a, None)


def test_the_requests_of_a_collector_and_its_threads_are_counted(tmp_path):
    frame = pd.DataFrame({"id": ["1"], "x": ["0.5"]})
    _run(tmp_path / "mini", {"vlass": None, "allwise": frame},
         ["[http] vlass vizier.cfa.harvard.edu 200 tableless 0.40s", "[http] vlass vizier.cfa.harvard.edu confirm 200 empty table 0.30s",
          "[http] allwise/part1 vizier.cfa.harvard.edu 200 0.90s", "noise"])  # fmt: skip
    _run(tmp_path / "plain", {"vlass": None, "allwise": frame},
         ["[http] vlass vizier.cfa.harvard.edu 200 plain empty 1 0.40s", "[http] allwise vizier.cfa.harvard.edu 200 plain 0.80s"])
    c = P.compare_runs(tmp_path / "mini", tmp_path / "plain").set_index("collector")
    assert c.identical.all()
    assert c.loc["vlass", "requests_mini"] == 2 and c.loc["vlass", "confirmations_mini"] == 1 and c.loc["vlass", "requests_plain"] == 1
    assert c.loc["allwise", "requests_mini"] == 1 and c.loc["allwise", "rows_plain"] == 1


def test_the_kind_of_an_answer_drops_its_counts_and_error_text():
    assert P.outcome_kind("200 plain empty 3") == "200 plain empty"
    assert P.outcome_kind("200 tableless error: Table or Catalog not found") == "200 tableless error"
    assert P.outcome_kind("confirm backend error, again: no connection") == "confirm backend error"
    assert P.outcome_kind("confirm 200 empty table") == "confirm 200 empty table"
    assert P.outcome_kind("ReadTimeout") == "ReadTimeout"

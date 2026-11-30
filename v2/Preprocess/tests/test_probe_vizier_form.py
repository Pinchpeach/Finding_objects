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


def test_the_batch_positions_are_the_first_of_each_wd_list_and_ten_of_them_moved_north():
    p = P.batch_positions(20)
    assert p.groupby("part").size().to_dict() == {"lamost_star": 20, "lamost_star_moved": 10, "sdss_mixed": 20, "sdss_mixed_moved": 10,
                                                   "sdss_star": 20, "sdss_star_moved": 10}  # fmt: skip
    a, m = p[p.part == "sdss_star"].head(10).reset_index(drop=True), p[p.part == "sdss_star_moved"].reset_index(drop=True)
    assert (m.dec.astype(float) - a.dec.astype(float)).round(9).eq(0.5).all() and (m.ra == a.ra).all()
    assert m.benchmark_id.str.endswith("_moved").all() and not p.benchmark_id.duplicated().any()


def test_the_real_samples_are_compared_without_simbads_error_text(tmp_path):
    rows = pd.DataFrame({"name": ["GD 71", "RR Lyr"], "blind_class": ["WD", "RR_LYRAE"], "resolve_note": ["404 Not Found", ""]})
    for form in ("mini", "plain"):
        (tmp_path / form).mkdir()
    rows.to_csv(tmp_path / "mini" / "real_sample_validation.csv", index=False)
    rows.assign(resolve_note=["Connection failed", ""], blind_class=["WD", "UNKNOWN"]).to_csv(tmp_path / "plain" / "real_sample_validation.csv", index=False)
    c = P.compare_paths(tmp_path / "mini", tmp_path / "plain", "real_samples").set_index("part")
    assert c.loc["GD 71", "identical"] and not c.loc["RR Lyr", "identical"] and c.loc["RR Lyr", "differing"] == "blind_class"


def test_the_batch_rows_are_compared_part_by_part_whichever_mirror_answered(tmp_path):
    rows = pd.DataFrame({"benchmark_id": ["a", "b", "c"], "source_id": ["1", "2", "3"], "angDist": ["0.1", "0.2", "0.3"], "part": ["x", "x", "y_moved"],
                         "gaia_service": ["VizieR I/355/gaiadr3 vizier.idia.ac.za"] * 3})  # fmt: skip
    for form in ("mini", "plain"):
        (tmp_path / form).mkdir()
    rows.to_csv(tmp_path / "mini" / "batch_rows.csv", index=False)
    # another order, row a of x missing, another mirror
    rows.iloc[[2, 1]].assign(gaia_service="VizieR I/355/gaiadr3 vizier.cfa.harvard.edu").to_csv(tmp_path / "plain" / "batch_rows.csv", index=False)
    c = P.compare_paths(tmp_path / "mini", tmp_path / "plain", "batch").set_index("part")
    assert c.loc["y_moved", "identical"] and c.loc["y_moved", "differing"] == "gaia_service" and not c.loc["y_moved", "from_cache"]
    assert not c.loc["x", "identical"] and c.loc["x", "differing"] == "rows"
    assert (c.rows_mini.to_dict(), c.rows_plain.to_dict()) == ({"x": 2, "y_moved": 1}, {"x": 1, "y_moved": 1})
    assert c.loc["y_moved", "services_plain"] == "VizieR I/355/gaiadr3 vizier.cfa.harvard.edu"


def test_batch_rows_read_back_from_astroquerys_cache_are_flagged(tmp_path):
    """The first paths probe (46424038098): the plain run read the mini run's batches from astroquery's disk cache (0 requests)."""
    rows = pd.DataFrame({"benchmark_id": ["a"], "source_id": ["1"], "part": ["x"], "gaia_service": ["VizieR I/355/gaiadr3 vizier.idia.ac.za"]})
    for form in ("mini", "plain"):
        (tmp_path / form).mkdir()
    rows.to_csv(tmp_path / "mini" / "batch_rows.csv", index=False)
    rows.assign(gaia_service="VizieR I/355/gaiadr3 astroquery cache").to_csv(tmp_path / "plain" / "batch_rows.csv", index=False)
    assert P.compare_paths(tmp_path / "mini", tmp_path / "plain", "batch").from_cache.all()


def test_every_run_gets_an_empty_astropy_cache_of_its_own(tmp_path, monkeypatch):
    seen = []

    class Done:
        returncode = 0

    def run(cmd, env, stdout, stderr):
        seen.append(env["XDG_CACHE_HOME"])
        assert (Path(env["XDG_CACHE_HOME"]) / "astropy").is_dir() and not any((Path(env["XDG_CACHE_HOME"]) / "astropy").iterdir())
        return Done()

    monkeypatch.setattr(P.subprocess, "run", run)
    P._run_logged("mini", ["x.py"], tmp_path / "a")
    P._run_logged("plain", ["x.py"], tmp_path / "b")
    assert len(set(seen)) == 2

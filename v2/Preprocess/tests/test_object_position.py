"""``V2_OBJECT_POSITION`` (task "버"): the printed position of an object is the most precise member's, and NOTHING else changes.

The rule (object_position.py): the member with the smallest effective error ``max(poserr, 0.02'', PSF / 6)`` (the error of the association, without the proper-motion term), ties by the
astrometric priority of the catalogue; one member's position at that member's epoch, no mixing.  The switch is applied once, at the end of ``pipeline.py``: a run with ``best`` equals the
default run in every column but ``ra`` / ``dec`` and the six new columns.
"""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Preprocess"))
_spec = importlib.util.spec_from_file_location("v2_object_position_t", V2 / "object_position.py")
OP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(OP)
import association_model as AM  # noqa: E402


def det(cat, ra, dec, poserr, psf, oid="OBJ1", did=None, epoch=None):
    return dict(object_id=oid, catalog=cat, ra=ra, dec=dec, poserr_arcsec=poserr, psf_fwhm_arcsec=psf, ref_epoch=epoch, detection_id=did or f"{cat}:{ra}")


def frame(*rows):
    return pd.DataFrame(list(rows))


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv(OP.ENV, raising=False)


def test_the_switch_values(monkeypatch):
    assert OP.mode() == "anchor"
    for v, want in (("", "anchor"), ("anchor", "anchor"), ("BEST", "best"), (" best ", "best")):
        monkeypatch.setenv(OP.ENV, v)
        assert OP.mode() == want
    monkeypatch.setenv(OP.ENV, "ivw")
    with pytest.raises(ValueError):
        OP.mode()


def test_effective_sigma_is_the_one_of_the_association():
    rows = [det("Gaia DR3", 1, 1, 0.0003, 0.18), det("AllWISE", 1, 1, 0.2, 6.1), det("DESI Legacy Surveys DR10", 1, 1, 0.05, 1.2), det("VLASS", 1, 1, 2e-5, 2.5), det("X", 1, 1, 0.3, None)]
    s = OP.effective_sigma(frame(*rows))
    for r, v in zip(rows, s):
        assert v == pytest.approx(AM.effective_sigma_arcsec({"catalog": r["catalog"], "poserr_arcsec": r["poserr_arcsec"], "psf_fwhm_arcsec": r["psf_fwhm_arcsec"]}))


def test_the_most_precise_member_wins_and_allwise_does_not():
    a = frame(det("AllWISE", 10.0003, 5.0, 0.2, 6.1, did="w"), det("DESI Legacy Surveys DR10", 10.0, 5.0, 0.05, 1.2, did="ls"), det("2MASS PSC", 10.0001, 5.0, 0.08, 2.5, did="2m"))
    b = OP.best_positions(a).loc["OBJ1"]
    assert b.source == "DESI Legacy Surveys DR10" and b.sigma == pytest.approx(0.2) and b.ra == 10.0
    g = frame(det("Gaia DR3", 10.0, 5.0, 0.0003, 0.18, epoch=2016.0), *a.to_dict("records"))
    b = OP.best_positions(g).loc["OBJ1"]
    assert b.source == "Gaia DR3" and b.sigma == pytest.approx(0.03) and b.epoch == 2016.0


def test_a_radio_row_with_a_legacy_unit_error_does_not_win():
    """VLASS stored its error in degrees, read as arcsec it is 2e-5'' (the default legacy units, benchmark/position_errors/UNITS.md): the PSF / 6 floor keeps it behind an optical row."""
    a = frame(det("VLASS Epoch 1 QL", 3.0, 3.0, 2e-5, 2.5, did="v"), det("DESI Legacy Surveys DR10", 3.0002, 3.0, 0.05, 1.2, did="ls"))
    assert OP.best_positions(a).loc["OBJ1"].source == "DESI Legacy Surveys DR10"


def test_ties_are_broken_by_the_catalogue_priority_not_the_row_order():
    rows = [det("SDSS DR18 PhotoObj", 1.0, 1.0, 0.05, 1.2, did="p"), det("DESI Legacy Surveys DR10", 1.0001, 1.0, 0.05, 1.2, did="l")]
    for order in (rows, rows[::-1]):
        assert OP.best_positions(frame(*order)).loc["OBJ1"].source == "DESI Legacy Surveys DR10"  # both 0.2'': Legacy Surveys ranks first


def test_pan_starrs1_does_not_beat_legacy_surveys_on_its_scatter_statistic():
    """raMeanErr of Pan-STARRS1 is the scatter of single-epoch RAs (0.03'' median); on the COSMOS fields the Legacy Surveys row of the same object is far closer to the truth (1.9 % against
    17.1 % beyond 0.5'').  The catalogue floor of 0.6'' puts the Legacy Surveys row (0.6'' for an unresolved-model error) first by the tie rule."""
    rows = [det("Pan-STARRS1 DR2 MeanObject", 1.0, 1.0, 0.03, 1.2, did="p"), det("DESI Legacy Surveys DR10", 1.0001, 1.0, 0.6, 1.2, did="l")]
    for order in (rows, rows[::-1]):
        b = OP.best_positions(frame(*order)).loc["OBJ1"]
        assert b.source == "DESI Legacy Surveys DR10" and b.sigma == pytest.approx(0.6)
    only = OP.best_positions(frame(rows[0])).loc["OBJ1"]  # Pan-STARRS1 alone is still printed (its floor only ranks)
    assert only.source == "Pan-STARRS1 DR2 MeanObject" and only.sigma == pytest.approx(0.6)


def test_a_tie_of_the_floor_is_decided_by_the_measured_error():
    """Legacy Surveys and SDSS both read 0.2'' under the PSF / 6 floor; the one whose own measured error is smaller wins, whatever the catalogue priority."""
    rows = [det("SDSS DR18 PhotoObj", 1.0, 1.0, 0.05, 1.2, did="p"), det("DESI Legacy Surveys DR10", 1.0001, 1.0, 0.1, 1.2, did="l")]
    for order in (rows, rows[::-1]):
        assert OP.best_positions(frame(*order)).loc["OBJ1"].source == "SDSS DR18 PhotoObj"


def test_the_result_does_not_depend_on_the_row_order():
    rng = np.random.default_rng(0)
    rows = [det(c, 20 + 1e-4 * i, 4.0, s, p, did=f"d{i}") for i, (c, s, p) in enumerate([("AllWISE", 0.2, 6.1), ("2MASS PSC", 0.08, 2.5), ("GALEX AIS", 0.5, 5.3), ("SDSS DR18 PhotoObj", 0.1, 1.4), ("Pan-STARRS1 DR2 MeanObject", 0.05, 1.2)])]
    base = OP.best_positions(frame(*rows))
    for _ in range(5):
        idx = rng.permutation(len(rows))
        pd.testing.assert_frame_equal(OP.best_positions(frame(*[rows[i] for i in idx])), base)


def test_the_default_mode_returns_the_table_untouched():
    out = pd.DataFrame({"object_id": ["OBJ1"], "ra": [10.0003], "dec": [5.0], "primary_class": ["STAR"]})
    assert OP.apply(out, frame(det("DESI Legacy Surveys DR10", 10.0, 5.0, 0.05, 1.2))) is out


def test_best_mode_changes_only_ra_dec_and_adds_six_columns(monkeypatch):
    monkeypatch.setenv(OP.ENV, "best")
    assoc = frame(det("AllWISE", 10.0003, 5.0, 0.2, 6.1, did="w"), det("DESI Legacy Surveys DR10", 10.0, 5.0, 0.05, 1.2, did="ls"), det("2MASS PSC", 77.0, 8.0, 0.08, 2.5, oid="OBJ2", did="2m"))
    out = pd.DataFrame({"object_id": ["OBJ1", "OBJ2", "OBJ9"], "ra": [10.0003, 77.0, 1.0], "dec": [5.0, 8.0, 2.0], "primary_class": ["GALAXY", "STAR", "UNKNOWN"]})
    new = OP.apply(out, assoc)
    assert list(new.columns[:4]) == list(out.columns) and list(new.columns[4:]) == OP.NEW_COLUMNS
    assert (new.primary_class == out.primary_class).all() and list(new.object_id) == ["OBJ1", "OBJ2", "OBJ9"]
    assert new.ra.tolist() == [10.0, 77.0, 1.0]  # OBJ9 is not in the association: unchanged
    assert new.ra_anchor.tolist() == [10.0003, 77.0, 1.0]
    assert new.position_source.tolist()[:2] == ["DESI Legacy Surveys DR10", "2MASS PSC"] and pd.isna(new.position_source.iloc[2])
    assert new.position_shift_arcsec.iloc[0] == pytest.approx(0.0003 * np.cos(np.radians(5.0)) * 3600.0, rel=1e-6) and new.position_shift_arcsec.iloc[1] == 0.0
    assert np.isnan(new.position_shift_arcsec.iloc[2])


def test_an_empty_search_gets_the_columns_too(monkeypatch):
    monkeypatch.setenv(OP.ENV, "best")
    out = OP.apply(pd.DataFrame(columns=["object_id", "ra", "dec"]), pd.DataFrame())
    assert list(out.columns) == ["object_id", "ra", "dec"] + OP.NEW_COLUMNS and len(out) == 0


def test_the_pipeline_with_the_switch_equals_the_default_run_in_every_other_column(tmp_path, monkeypatch):
    """The committed NGC 4522 raw data, 12' (89 objects): labels, probabilities, names, distances and the object set are those of the default run."""
    spec = importlib.util.spec_from_file_location("v2_pipeline_pos", V2 / "pipeline.py")
    pipe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pipe)
    raw = V2 / "rawdata"
    kw = dict(ra=188.4155, dec=9.1751, radius=12.0)
    a = pipe.run(tmp_path / "a", raw, **kw)
    monkeypatch.setenv(OP.ENV, "best")
    b = pipe.run(tmp_path / "b", raw, **kw)
    assert list(b.columns[: len(a.columns)]) == list(a.columns) and list(b.columns[len(a.columns):]) == OP.NEW_COLUMNS
    for c in a.columns:
        if c in ("ra", "dec"):
            continue
        assert ((a[c].isna() & b[c].isna()) | (a[c] == b[c])).all(), f"column {c} changed"
    assert (b.position_shift_arcsec.fillna(0) < 5.0).all() and (b.position_shift_arcsec > 0).any()
    # the Stage 1 table is the only input of the association readings of METRICS.md (right_object, wrong_object, unidentified, shared, displaced, shifted_any_pct): with the REAL switch on it is the
    # same file byte for byte, so the five readings cannot move (task "저", 2026-11-30; the synthetic version of the same rule is test_association_metric_invariance.py)
    assert (tmp_path / "a" / "source_association.csv").read_bytes() == (tmp_path / "b" / "source_association.csv").read_bytes()
    s = pd.read_csv(tmp_path / "b" / "objects_summary.csv")
    assert "position_source" in s and "position_source" not in pd.read_csv(tmp_path / "a" / "objects_summary.csv")


def test_the_shift_of_an_object_across_ra_zero_is_its_true_distance(monkeypatch):
    """2.62.13 review: the RA difference was not wrapped, so a member at 359.99995 deg and an anchor at 0.00005 deg gave a shift of 1.28e6''."""
    monkeypatch.setenv(OP.ENV, "best")
    assoc = frame(det("AllWISE", 0.00005, 10.0, 0.3, 6.1, did="w"), det("Gaia DR3", 359.99995, 10.0, 0.01, 0.4, did="g", epoch=2016.0))
    new = OP.apply(pd.DataFrame({"object_id": ["OBJ1"], "ra": [0.00005], "dec": [10.0]}), assoc)
    assert new.ra.iloc[0] == 359.99995 and new.position_source.iloc[0] == "Gaia DR3"
    assert new.position_shift_arcsec.iloc[0] == pytest.approx(0.0001 * np.cos(np.radians(10.0)) * 3600.0, rel=1e-6)  # 0.354''


def test_the_association_metrics_do_not_see_the_printed_position(monkeypatch):
    """2.62.13 review: METRICS.md's association metrics (right_object, wrong_object, unidentified, shared, displaced, shifted_any_pct) are read from the Stage 1 table, which
    the switch must leave alone; the label readings pick / exists and the fragment count read the printed ra / dec and DO move (METRICS.md 6)."""
    spec = importlib.util.spec_from_file_location("measure_association_op", V2 / "benchmark" / "association_truth" / "measure_association.py")
    MA = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(V2 / "benchmark" / "association_truth"))
    spec.loader.exec_module(MA)
    arc = 1.0 / 3600.0

    def row(d, cat, ra, status):
        return dict(detection_id=d, catalog=cat, object_id="OBJ1", ra=ra, dec=2.0, object_ra=150.0, object_dec=2.0, association_status=status, normalized_separation=0.5,
                    association_confidence=0.9, likelihood_ratio=10.0, lr_sum_candidates=10.0, poserr_arcsec=0.5 if cat == "AllWISE" else 0.05,
                    psf_fwhm_arcsec=6.1 if cat == "AllWISE" else 1.2, combined_sigma_arcsec=1.0, source_density_arcsec2=1e-3, candidate_count=1, catalog_object_id=d)

    assoc = pd.DataFrame([row("w", "AllWISE", 150.0, "new"), row("ls", "DESI Legacy Surveys DR10", 150.0 + 0.4 * arc, "matched")])
    truth = pd.DataFrame(dict(ra=[150.0 + 0.4 * arc], dec=[2.0], HSCimagAuto=[21.0], FIRACCH1=[10.0], FUVISTAKs=[np.nan], FCFHTu=[np.nan]))
    before = assoc.copy(deep=True)
    m_anchor = MA.measure_field(assoc, truth)
    monkeypatch.setenv(OP.ENV, "best")
    printed = OP.apply(pd.DataFrame({"object_id": ["OBJ1"], "ra": [150.0], "dec": [2.0]}), assoc)
    assert printed.position_source.iloc[0] == "DESI Legacy Surveys DR10" and printed.position_shift_arcsec.iloc[0] > 0.3  # the printed position moved
    pd.testing.assert_frame_equal(assoc, before)  # the Stage 1 table is not touched
    m_best = MA.measure_field(assoc, truth)
    keys = ("rows", "correct", "false", "unknown", "missed", "rightly_alone", "alone_identified", "alone_wrong", "alone_unidentified", "shared", "displaced")
    assert {k: m_best["AllWISE"].get(k) for k in keys} == {k: m_anchor["AllWISE"].get(k) for k in keys}


def test_the_per_field_workers_stop_on_a_failure_before_deleting_their_work(tmp_path):
    """Codex review of 2.62.13: ``bash -c`` workers do not inherit ``set -e``; a failed pipeline still deleted its work folders and the run wrote ``done``."""
    import subprocess

    text = (V2 / "benchmark" / "object_position" / "run_pipeline_both.sh").read_text()
    line = next(l for l in text.splitlines() if "xargs" in l and "run_one" in l)
    assert "bash -e -c" in line
    # the behaviour: a worker whose first command fails does not reach its cleanup, and xargs reports the failure
    probe = 'f() { false; touch "$1/cleaned"; }; export -f f; echo x | xargs -I{} bash -e -c "f ' + str(tmp_path) + '"'
    r = subprocess.run(["bash", "-c", probe], capture_output=True)
    assert r.returncode != 0 and not (tmp_path / "cleaned").exists()

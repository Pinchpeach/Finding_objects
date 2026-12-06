"""The samples and the collector of the DR4 criteria data collection (PREREG_DR4_CRITERIA_2026-12-06): no evaluation sample is touched, the splits are reproducible, the truth match is the DR3 rule at the
DR4 epoch.  Offline."""

import hashlib
import importlib.util
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))
G4 = V2 / "benchmark" / "gaia_dr4"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S = _load(G4 / "criteria_samples.py", "t_criteria_samples")
C = _load(G4 / "collect_dr4_truth_features.py", "t_collect_dr4_truth")

# the lists are locked by their SHA-256 (the workflow locks the same values before any collection)
LOCK = {
    "regions_criteria_d2.csv": "4764eb361465053ae92e62efc779d912faf6d328393a15077205354d731b9392",
    "criteria_d2_split.csv": "365cc112ecaf72d3c4c4e711100fea188248e4eb6b09d3af3dc0cd18ebd86b64",
    "regions_criteria_d3.csv": "29998f00459d9218039f3dcea8b1b6e1f173312b712d66bf0a64314afd4259da",
    "criteria_d3_stored_dr3.csv": "3b081d7a23eae3df42c5cf9c7a528141f8f6e22968228c7babea76cc8cef4b5b",
}


def test_the_sample_lists_are_the_locked_files():
    for name, sha in LOCK.items():
        assert hashlib.sha256((G4 / name).read_bytes()).hexdigest() == sha, name


# ------------------------------------------------------------------------- D2
def test_the_d2_cones_overlap_no_evaluation_sample_and_no_ruwe_calibration_cone():
    """The evaluation session's condition (2026-12-06): the new independent cones touch none of the samples reserved for the re-run of the paired comparison and for criterion 3, and not the
    RUWE calibration cones either (the RUWE threshold is VALIDATED on D2, so D2 must be new sky)."""
    ev = S.evaluation_cones(include_ruwe_cal=True)
    assert ev.groupby("list").size().to_dict() == {"set C": 60, "lowlat cal": 169, "lowlat confirm": 140, "position confirmation": 130, "cosmos gaps": 15, "pair": 29, "independent A": 197, "independent B": 185, "ruwe_cal": 36}
    d2 = pd.read_csv(G4 / "regions_criteria_d2.csv")
    assert len(d2) == 72 and (d2.r == 8.0).all() and d2.name.is_unique
    for r in d2.itertuples():
        hit = S.overlaps(r.ra, r.dec, r.r, ev)
        assert hit.empty, f"{r.name} overlaps {hit[['list', 'name']].values.tolist()}"
    sep = np.array([[S._sep_arcmin(a.ra, a.dec, b.ra, b.dec) for b in d2.itertuples()] for a in d2.itertuples()])
    assert (sep[~np.eye(len(d2), dtype=bool)] > 2 * 8.0).all()  # and the cones do not overlap each other


def test_the_d2_list_is_what_the_lattice_rule_gives():
    cones = S.d2_lattice()
    d2 = pd.read_csv(G4 / "regions_criteria_d2.csv")
    assert list(cones.name) == list(d2.name)
    assert np.allclose(cones.ra, d2.ra) and np.allclose(cones.dec, d2.dec)
    assert (cones.nudge == 0).all()  # no cone had to be moved: the rule of moving along l is there but was not used


def test_the_d2_split_is_per_cone_balanced_and_does_not_depend_on_row_order():
    cones = S.d2_lattice()
    sp = S.d2_split(cones)
    assert (sp.split == "A").sum() == 36 and (sp.split == "B").sum() == 36
    assert sp.groupby("stratum").split.apply(lambda s: abs((s == "A").sum() - (s == "B").sum())).max() == 1  # +-1 inside every stratum
    shuffled = S.d2_split(cones.sample(frac=1.0, random_state=3))
    assert shuffled.set_index("name").split.equals(sp.set_index("name").split)
    stored = pd.read_csv(G4 / "criteria_d2_split.csv")
    assert stored.set_index("name").split.equals(sp.set_index("name").split)
    h = hashlib.sha256(b"crit_l000_bm05").hexdigest()  # the hash is of the NAME only: nothing about the data of a cone enters the split
    assert stored.set_index("name").loc["crit_l000_bm05", "hash"] == h


# ------------------------------------------------------------------------- D3
def test_the_d3_regions_are_the_200_of_independent_set_a_and_the_criterion3_fields_are_marked():
    d3 = pd.read_csv(G4 / "regions_criteria_d3.csv")
    side = pd.read_csv(G4 / "criteria_d3_stored_dr3.csv")
    assert len(d3) == 200 and d3.name.is_unique and set(d3.r) == {6.0, 12.0}
    ab = pd.read_csv(G4 / "ab_subset.csv")
    a_fields = set(ab[ab.set == "A"].field)
    assert len(a_fields) == 39 and a_fields <= set(d3.name)
    assert set(side.name[side.criterion3_field]) == a_fields
    assert int(side.magellanic.sum()) == 11 and all(n.startswith(S.MAGELLANIC_PREFIXES) for n in side.name[side.magellanic])
    scored = {x["field"] for x in __import__("json").loads((V2 / "benchmark" / "independent_fields_scores" / "fields_blind.json").read_text())}
    assert scored <= set(d3.name) and len(set(d3.name) - scored) == 3  # the 3 regions of set A without truth are collected too (density does not need truth)


# ------------------------------------------------------------------------- D1
def _truth(n=5):
    return pd.DataFrame({"benchmark_id": [f"TRD{i:06d}" for i in range(n)], "truth_class": ["STAR"] * n, "truth_source": ["S"] * n,
                         "ra": 150.0 + 0.1 * np.arange(n), "dec": 2.0 + 0.0 * np.arange(n), "mjd": [52000.0] * n})


def test_truth_objects_inside_an_evaluation_cone_are_named():
    truth = _truth(3)
    cones = pd.DataFrame({"list": ["x"], "name": ["c"], "ra": [150.1], "dec": [2.0], "r": [3.0]})
    inside = S.truth_in_evaluation(truth, cones)
    assert inside.tolist() == [False, True, False]  # only the object at the centre; 0.1 deg = 6' away is outside a 3' cone


def test_the_match_moves_each_candidate_to_the_truth_epoch_with_its_dr4_motion():
    """The 2003.0 position of a star with pm_ra = -500 mas/yr is 14.5 yr * 0.5"/yr = 7.25" away from its J2017.5 position: it matches only after the move (the DR3 rule at the DR4 epoch)."""
    truth = _truth(2)
    dt = (2000.0 + (52000.0 - 51544.5) / 365.25) - C.GAIA_EPOCH  # truth epoch minus Gaia epoch, years (negative)
    ra_gaia = truth.ra[0] - (-500.0) * dt / 3.6e6 / np.cos(np.radians(2.0))  # chosen so that the moved position equals the truth position
    cand = pd.DataFrame({"source_id": [1, 2, 3, 4], "ra": [ra_gaia, truth.ra[0] + 1.0 / 3600, truth.ra[1] + 9.0 / 3600, 10.0], "dec": [2.0, 2.0, 2.0, 2.0],
                         "pmra": [-500.0, np.nan, 0.0, 0.0], "pmdec": [0.0, np.nan, 0.0, 0.0]})
    matched, rep = C.match(truth, cand)
    assert matched.set_index("benchmark_id").source_id.to_dict() == {"TRD000000": 1}  # the mover (0.0" after the move) beats the still source at 1.0"; the 9" one is outside 2"
    r = rep.set_index("benchmark_id")
    assert r.loc["TRD000000", "n_cand_15"] == 2 and r.loc["TRD000000", "n_within_2"] == 2
    assert r.loc["TRD000000", "sep_j2017_arcsec"] > 5.0  # unmoved it would be 7.25" away
    assert r.loc["TRD000001", "n_cand_15"] == 1 and r.loc["TRD000001", "n_within_2"] == 0 and np.isnan(r.loc["TRD000001", "sep_j2017_arcsec"])


def test_the_output_table_has_the_meta_columns_of_the_dr3_truth_features():
    dr3 = pd.read_csv(V2 / "benchmark" / "catalog_features" / "gaia_dr3_trd.csv.gz", nrows=2)
    assert set(C.META) <= set(dr3.columns)
    assert {"_sep_arcsec", "match_threshold_arcsec"} <= set(dr3.columns)
    truth = _truth(2)
    matched = pd.DataFrame({"benchmark_id": ["TRD000001"], "source_id": [7], "ra": [150.1], "dec": [2.0], "catalog": ["Gaia DR4"], "catalog_object_id": ["7"], "object_name": ["Gaia DR4 7"], "_sep_arcsec": [0.3]})
    out = C.finish(truth, matched)
    assert list(out.columns[:len(C.META)]) == C.META and out.loc[0, "match_threshold_arcsec"] == 2.0
    assert out.loc[0, "truth_ra"] == pytest.approx(150.1) and len(out) == 1


def test_the_sky_order_is_a_permutation_that_does_not_depend_on_the_row_order():
    rng = np.random.default_rng(1)
    t = pd.DataFrame({"benchmark_id": [f"T{i:05d}" for i in range(500)], "ra": rng.uniform(0, 360, 500), "dec": rng.uniform(-90, 90, 500)})
    order = C.sky_order(t)
    assert sorted(order) == list(range(500))
    shuf = t.sample(frac=1.0, random_state=5).reset_index(drop=True)
    assert list(shuf.benchmark_id.iloc[C.sky_order(shuf)]) == list(t.benchmark_id.iloc[order])


def test_a_batch_query_has_one_circle_of_15_arcsec_per_object():
    q = C.batch_conditions(_truth(4))
    assert q.count("CONTAINS(POINT('ICRS',ra,dec),CIRCLE(") == 4 and q.count(" OR ") == 3
    assert all(abs(float(x) - 15.0 / 3600.0) < 1e-9 for x in re.findall(r"CIRCLE\('ICRS',[-\d.]+,[-\d.]+,([\d.]+)\)", q))


class _FakeGaia:
    """The few names of ``Get_data/gaia_dr3`` the collector uses; the archive is a synthetic sky answered by position."""

    BASE_TAP_BUDGET_S = 50.0

    def __init__(self, sky, fail=False):
        self.sky, self.fail, self.calls = sky, fail, 0

    def _release(self):
        return SimpleNamespace(name="DR4", ref_epoch=2017.5, products={"source": SimpleNamespace(columns=("source_id", "ra", "dec", "pmra", "pmdec"), table="gaia_source")})

    def _table(self, rel, table):
        return f"gaiadr4.{table}"

    def _check_epoch(self, rel, df):
        return None

    def _bounded(self, fn, budget, *args):
        return fn(*args)

    def _tap(self, q):
        self.calls += 1
        if self.fail:
            raise RuntimeError("archive busy")
        centres = [(float(a), float(b)) for a, b in re.findall(r"CIRCLE\('ICRS',([-\d.]+),([-\d.]+),", q)]
        keep = np.zeros(len(self.sky), bool)
        for ra, dec in centres:
            keep |= C.sep_arcsec(ra, dec, self.sky.ra.to_numpy(), self.sky.dec.to_numpy()) <= 15.0
        return self.sky[keep].reset_index(drop=True)


def test_the_batches_are_asked_once_each_and_an_existing_batch_file_is_not_asked_again(tmp_path):
    truth = _truth(5)
    sky = pd.DataFrame({"source_id": np.arange(5), "ra": truth.ra + 1.0 / 3600, "dec": truth.dec, "pmra": 0.0, "pmdec": 0.0})
    gaia = _FakeGaia(sky)
    state = {"batches": {}}
    cand, failed = C.collect_batches(gaia, truth, 2, 2, 0.0, tmp_path, state)
    assert failed == [] and len(cand) == 5 and gaia.calls == 3  # 5 objects in batches of 2
    assert sorted(p.name for p in (tmp_path / "batches").iterdir()) == ["b0000.csv.gz", "b0001.csv.gz", "b0002.csv.gz"]
    again = _FakeGaia(sky, fail=True)  # an archive that now fails: nothing is asked, the files are read
    cand2, failed2 = C.collect_batches(again, truth, 2, 2, 0.0, tmp_path, {"batches": {}})
    assert failed2 == [] and again.calls == 0 and len(cand2) == 5


def test_a_batch_that_keeps_failing_is_recorded_and_not_written(tmp_path):
    truth = _truth(3)
    sky = pd.DataFrame({"source_id": [1], "ra": [150.0], "dec": [2.0], "pmra": [0.0], "pmdec": [0.0]})
    gaia = _FakeGaia(sky, fail=True)
    state = {"batches": {}}
    cand, failed = C.collect_batches(gaia, truth, 2, 2, 0.0, tmp_path, state)
    assert failed == [0, 1] and gaia.calls == 4 and cand.empty  # two tries per batch
    assert state["batches"]["0"]["ok"] is False and "archive busy" in state["batches"]["0"]["reason"]
    assert not list((tmp_path / "batches").iterdir())


# --------------------------------------------------------------- the workflow
def test_the_workflow_locks_every_list_and_the_truth_file_and_only_collects():
    wf = (V2.parent / ".github" / "workflows" / "v2_gaia_dr4_criteria.yml").read_text()
    truth = hashlib.sha256((V2 / "benchmark" / "truth_data" / "ground_truth.csv").read_bytes()).hexdigest()
    for key, sha in (("LOCK_D2_SHA256", LOCK["regions_criteria_d2.csv"]), ("LOCK_D2_SPLIT_SHA256", LOCK["criteria_d2_split.csv"]), ("LOCK_D3_SHA256", LOCK["regions_criteria_d3.csv"]),
                     ("LOCK_D3_STORED_SHA256", LOCK["criteria_d3_stored_dr3.csv"]), ("LOCK_TRUTH_SHA256", truth)):
        assert re.search(rf"{key}:\s*{sha}\b", wf), key
    assert "sha256sum -c" in wf and "\t" not in wf
    # nothing is classified, fitted or scored in this workflow; D1 does not run the 13-job matrix of the DR3 truth features
    assert "pipeline.py" not in wf and "score_" not in wf and "paired_compare" not in wf and "fit_" not in wf and "collect_catalog_truth" not in wf
    assert "collect_dr4_truth_features.py" in wf and "collect_gaia_pair.py" in wf and "--base-only" in wf
    assert "needs: [plan, cones, truth, crf4, vari]" in wf
    assert "collect_dr4_crf4.py" in wf and "retry_failed_once.py" in wf and "options: [d1, d4, d2, d3, d1_vari]" in wf  # the order of the parts: d1, d4, d2, d3; d1_vari is the supplement of the first d1 run
    assert wf.index("Second pass - the cones that failed") < wf.index("name: Pack")  # the failure rule: one more pass in the same run, before the files are packed
    assert max(int(x) for x in re.findall(r"max-parallel:\s*(\d+)", wf)) <= 3  # the ESA archive allows 5 concurrent jobs per user; this leaves room
    assert "push_with_retry.sh validation-data" in wf  # the raw data go to the data branch, never to main
    assert "git push" not in wf.replace("push_with_retry", "")


def test_the_pre_registration_exists_and_names_the_locks_the_parts_and_the_failure_rule():
    text = (G4 / "PREREG_DR4_CRITERIA_2026-12-06.md").read_text()
    for h in (*LOCK.values(), "51f0d40ee5f9bb3ccdf473bbf72e537f4c70e9cf6eba28891509f56ad19dd1d9"):
        assert h[:8] in text  # the lists and the truth file it locks are the ones it names
    for part in ("D1", "D2", "D3", "D4"):
        assert re.search(rf"\*\*{part}\*\*", text)
    assert "대체 원뿔·표본을 만들지 않는다" in text  # the failure rule: a failed cone / batch / slab is asked once more and never replaced
    assert "D1 → D4 → D2 → D3" in text
    assert "## 9. 잠금 뒤 변경 기록" in text


def test_the_supplement_part_locks_the_first_run_and_its_id_list_and_stores_beside_the_first_run_without_overwriting_it(tmp_path):
    wf = (V2.parent / ".github" / "workflows" / "v2_gaia_dr4_criteria.yml").read_text()
    for key, sha in (("LOCK_FIRST_D1_TARBALL_SHA256", "82bd443f43814a0d7e1a7d50eb4939da151fc723bea37cb5058add7c72aacd01"), ("LOCK_FIRST_D1_IDS_SHA256", "6bf67a3044ad8eeaf52b44662faf11c9a62720a31ddaea25df6d7e48c6a1ee0d")):
        assert re.search(rf"{key}:\s*{sha}\b", wf), key
    assert 'FIRST_D1_RUN: "47603245082"' in wf and "collect_dr4_vari_supplement.py" in wf and '--ids-sha256 "$LOCK_FIRST_D1_IDS_SHA256"' in wf
    assert "sha256sum -c" in wf and wf.index("LOCK_FIRST_D1_TARBALL_SHA256  ") < wf.index("tar -xzf /tmp/d1first_tar/d1.tar.gz")  # the tarball is checked before it is unpacked
    assert "raw_archive/gaia_dr4_criteria/${FIRST_D1_RUN}/d1_vari_supplement_${{ github.run_id }}" in wf  # a folder of its own under the first run's folder
    # the store step must not fail before the commit when a part has no csv (d4, d1_vari): the manifest line, run in a folder with a tarball only
    line = "sha256sum $(ls *.tar.gz *.csv 2>/dev/null) > SHA256SUMS"
    assert line in wf and "sha256sum *.tar.gz *.csv" not in wf
    (tmp_path / "x.tar.gz").write_bytes(b"x")
    import subprocess

    done = subprocess.run(["bash", "-ec", f"cd {tmp_path} && {line}"], capture_output=True, text=True)
    assert done.returncode == 0 and "x.tar.gz" in (tmp_path / "SHA256SUMS").read_text()

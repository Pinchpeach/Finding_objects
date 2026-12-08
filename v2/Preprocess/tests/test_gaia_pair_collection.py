"""The Gaia DR3/DR4 pair collector (3.0.0, protocol (b) of the DR4 transition): the cone tag, the acceptance check and the retry logic.  Offline."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


C = _load(V2 / "benchmark" / "gaia_dr4" / "collect_gaia_pair.py", "t_collect_gaia_pair")


def test_the_cone_tag_is_the_controllers_so_the_stored_raw_folders_are_found():
    ctl = _load(V2 / "Get_data" / "controller.py", "t_controller_tag")
    for ra, dec, r in ((150.1191, 2.2058, 2.0), (283.3044, -3.5206, 1.0), (149.85, 1.95, 6.0), (150.54021, 1.79, 6.0), (0.0, -0.5, 12.0)):
        assert C.cone_tag(ra, dec, r) == ctl._tag(ra, dec, r)
    assert C.cone_tag(283.3044, -3.5206, 1.0) == "ra283p3044_decm3p5206_r1arcmin"  # the name inside the practical_probe archive


def test_the_region_list_is_the_26_deep_cosmos_fields_and_the_three_real_use_regions():
    r = pd.read_csv(V2 / "benchmark" / "gaia_dr4" / "regions_pair.csv")
    assert len(r) == 29 and (r.group == "deep26").sum() == 26 and (r.group == "real3").sum() == 3
    assert list(r.r[r.group == "real3"]) == [2.0, 2.0, 1.0] and r.name.is_unique
    fields = pd.read_csv(V2 / "benchmark" / "deep_cosmos_confirmation" / "fields_all26.csv")
    assert list(fields.name) == list(r.name[r.group == "deep26"]) and np.allclose(fields.ra, r.ra[r.group == "deep26"])


def _rows(release="DR4", base="tap", ap="ok"):
    return pd.DataFrame(
        dict(source_id=[1, 2], gaia_release=[release] * 2, gaia_base_query_status=[base] * 2, gaia_ap_query_status=[ap] * 2, gaia_vari_classifier_query_status=["ok"] * 2, gaia_vari_summary_query_status=["ok"] * 2)
    )


def test_a_row_set_is_accepted_only_when_it_is_the_asked_release_from_the_archive_with_every_table_answered():
    assert C.check(_rows(), "DR4", False) is None
    assert "labelled" in C.check(_rows("DR3"), "DR4", False)  # the DR3 copy answered a DR4 request
    assert "base rows" in C.check(_rows(base="vizier_fallback"), "DR4", False) or "answered" in C.check(_rows(base="vizier_fallback"), "DR4", False)
    assert "answered" in C.check(_rows(ap="error:TimeoutError"), "DR4", False)
    assert "no rows" in C.check(pd.DataFrame(), "DR4", False) and C.check(pd.DataFrame(), "DR4", True) is None


def test_the_retry_loop_waits_and_gives_up_without_accepting_the_copy(monkeypatch):
    monkeypatch.delenv("V2_GAIA_RELEASE", raising=False)
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    calls = []

    class G:
        def __init__(self, answers):
            self.answers = list(answers)

        def fetch(self, ra, dec, r):
            calls.append(1)
            a = self.answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a

    sleeps = []
    monkeypatch.setattr(C.time, "sleep", lambda s: sleeps.append(s))
    df, rec = C.collect_one(G([RuntimeError("HTTP 429"), _rows("DR3"), _rows()]), "DR4", 1.0, 2.0, 1.0, tries=4, wait=7.0, allow_empty=False)
    assert rec["ok"] and rec["attempts"] == 3 and sleeps == [7.0, 7.0] and set(df.gaia_release) == {"DR4"}
    calls.clear()
    df, rec = C.collect_one(G([_rows("DR3")] * 2), "DR4", 1.0, 2.0, 1.0, tries=2, wait=0.0, allow_empty=False)
    assert not rec["ok"] and "labelled" in rec["reason"] and rec["attempts"] == 2  # incomplete, and the DR3 rows are not passed off as DR4
    assert "V2_GAIA_RELEASE" not in C.os.environ  # the environment is put back (a leaked DR4 broke the next test of the suite)


LOCK = "51bc52b787848c838c061826af34a8b264a3e5e7774b228d922d6bb8dd7d165e"  # also in the workflow and in PREREG_DR4_PAIRED_2026-12-03.md
LOCK_RUWE_CAL = "7ca3571d840c38510995c56d2b3c59040e53acbe76947c67a51d816a41ec9f07"
LOCK_AB = "dc63afd59a02c68bbf5c2be127e3c4334cab89c9c57a1347b569cf19fd1e124b"


def test_the_workflow_locks_both_region_lists_and_only_collects():
    import hashlib
    import re

    sha = lambda f: hashlib.sha256((V2 / "benchmark" / "gaia_dr4" / f).read_bytes()).hexdigest()  # noqa: E731
    assert sha("regions_pair.csv") == LOCK and sha("regions_ruwe_cal.csv") == LOCK_RUWE_CAL and sha("ab_subset.csv") == LOCK_AB
    wf = (V2.parent / ".github" / "workflows" / "v2_gaia_dr4_pair.yml").read_text()
    assert re.search(r"LOCK_PAIR_SHA256:\s*" + LOCK, wf) and re.search(r"LOCK_RUWE_CAL_SHA256:\s*" + LOCK_RUWE_CAL, wf) and "\t" not in wf
    assert "sha256sum -c" in wf and "collect_gaia_pair.py" in wf
    # nothing is classified or measured in this workflow
    assert "pipeline.py" not in wf and "score_" not in wf and "paired_compare" not in wf
    assert "needs: [plan, region]" in wf  # the store job knows which list it stores


def test_the_ruwe_calibration_lattice_is_36_galactic_cones_and_the_ab_subset_is_every_fifth_name_sorted_field():
    import json

    lat = pd.read_csv(V2 / "benchmark" / "gaia_dr4" / "regions_ruwe_cal.csv")
    assert len(lat) == 36 and lat.name.is_unique and set(lat.r) == {8.0} and set(lat.group) == {"ruwe_cal"}
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    g = SkyCoord(ra=lat.ra.to_numpy() * u.deg, dec=lat.dec.to_numpy() * u.deg).galactic
    assert sorted(set(np.round(g.b.deg).astype(int))) == [-15, -7, 7, 15] and sorted(set(np.round(g.l.deg).astype(int) % 360)) == [20, 60, 100, 140, 180, 220, 260, 300, 340]
    ab = pd.read_csv(V2 / "benchmark" / "gaia_dr4" / "ab_subset.csv")
    for tag, f in (("A", "independent_fields_scores"), ("B", "independent_fields_b_scores")):
        names = sorted(x["field"] for x in json.loads((V2 / "benchmark" / f / "fields_blind.json").read_text()))
        assert ab[ab["set"] == tag].field.tolist() == names[4::5]  # the 5th, 10th, ...
    assert (ab.every10 == (ab["rank"] % 10 == 0)).all() and len(ab) == 76


def test_a_full_anonymous_page_is_not_taken_for_a_complete_answer():
    full = pd.DataFrame(dict(source_id=range(C.ANON_ROW_LIMIT), gaia_release=["DR4"] * C.ANON_ROW_LIMIT, gaia_base_query_status=["tap"] * C.ANON_ROW_LIMIT))
    assert "limit" in C.check(full, "DR4", False)
    assert C.check(full.iloc[:-1], "DR4", False) is None



# ------------------------------------------------------------------ the extra files (arm B rows, NSS orbits, C* UDF probe)
import json  # noqa: E402

import gaia_dr3 as g  # noqa: E402

LIVE = json.loads((V2 / "benchmark" / "gaia_dr4" / "live_columns_2026-12-03.json").read_text(encoding="utf-8"))["tables"]


def test_the_extra_columns_are_in_the_archives_own_record_of_the_tables_they_come_from():
    have = lambda t: {c["name"] for c in LIVE[t]}  # noqa: E731
    assert set(C.B_ASTROMETRY) <= have("all_source_astrometry")
    assert set(C.B_PHOTOMETRY) <= have("all_source_photometry")
    assert "in_gaia_source" in have("all_source_astrometry") and "source_id" in have("all_source_photometry")


def test_in_gaia_source_is_read_in_whatever_form_the_archive_gives_and_a_missing_value_is_not_false():
    mask = C.not_in_gaia_source([False, "False", "false", 0, True, "True", 1, None, np.nan])
    assert mask.tolist() == [True, True, True, True, False, False, False, False, False]


class _FakeArchive:
    """The few attributes of ``gaia_dr3`` the extras use, with a scripted archive behind ``_bounded``."""

    def __init__(self, monkeypatch, *, in_source=("False", "True", "False")):
        self.sent = []
        self.in_source = list(in_source)
        monkeypatch.setattr(C, "_NSS_COLUMNS", {})  # the column list is remembered per process: each test starts without it
        monkeypatch.setattr(g, "_bounded", self.bounded)
        monkeypatch.setattr(g, "_merge_fidelity", lambda df, deadline=None: df)

    def bounded(self, fn, budget, query):
        self.sent.append(query)
        n = len(self.in_source)
        if "FROM gaiadr4.all_source_astrometry WHERE" in query and "n.source_id" not in query:
            return pd.DataFrame(
                dict(
                    source_id=[10 + i for i in range(n)],
                    designation=[f"Gaia DR4 {10 + i}" for i in range(n)],
                    ra=[150.0] * n, dec=[2.0] * n, parallax=[0.5] * n, parallax_error=[0.1] * n,
                    ref_epoch=[2017.5, 2017.5, 2016.0][:n], tentative_parallax_bias=[-0.04] * n, in_gaia_source=self.in_source,
                )
            )
        if "FROM gaiadr4.all_source_photometry" in query:
            ids = [int(x) for x in query.split("IN (")[1].split(")")[0].split(",")]
            return pd.DataFrame(dict(source_id=ids, phot_g_mean_mag=[18.0] * len(ids), phot_bp_mean_mag=[18.5] * len(ids), phot_rp_mean_mag=[17.4] * len(ids), bp_rp=[1.1] * len(ids)))
        if "GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR" in query:
            return pd.DataFrame(dict(source_id=[10, 11], cstar_udf_dr4arg=[0.01, 0.02], cstar_udf_dr3arg=[0.01, 0.03]))
        if "TAP_SCHEMA.columns" in query:  # the archive's own record of the NSS table: one column it writes with an array size astropy cannot read
            return pd.DataFrame(dict(column_name=["source_id", "period", "original_solution_types", "solution_type"], arraysize=["", "", "50x*", "*"]))
        if "nss_two_body_orbit" in query:
            ids = [int(x) for x in query.split("IN (")[1].split(")")[0].split(",")]
            return pd.DataFrame(dict(source_id=[i for i in ids if i == 11], period=[100.0] * ids.count(11)))
        return pd.DataFrame(dict(source_id=[int(x) for x in query.split("IN (")[1].split(")")[0].split(",")]))  # an optional product with no row for them


def test_arm_b_rows_are_the_sources_outside_gaia_source_with_their_own_epoch_and_the_collectors_columns(monkeypatch):
    fake = _FakeArchive(monkeypatch)
    df, info = C.collect_b_rows(g, 150.0, 2.0, 3.0)
    assert info["all_source_rows"] == 3 and info["extra_rows"] == 2 and df.source_id.tolist() == [10, 12]  # the row that IS in gaia_source (11) is not added twice
    assert set(df.gaia_release) == {"DR4"} and set(df.gaia_arm_b_extra) == {1}
    assert df.ref_epoch.tolist() == [2017.5, 2016.0]  # the row's own epoch, not the constant
    assert df.catalog_object_id.tolist() == ["10", "12"] and set(df.catalog) == {g.CATALOG}
    assert np.allclose(df.phot_g_mean_mag, 18.0036) and np.allclose(df.phot_bp_mean_mag, 18.506)  # the same v3.5 correction as the arm A rows
    assert df.phot_bp_rp_excess_factor.isna().all()
    assert "FROM gaiadr4.all_source_astrometry WHERE 1=CONTAINS" in fake.sent[0] and not any("gaiadr3" in q for q in fake.sent)


def test_arm_b_with_nothing_outside_gaia_source_is_an_empty_answer_not_an_error(monkeypatch):
    _FakeArchive(monkeypatch, in_source=("True", "True"))
    df, info = C.collect_b_rows(g, 150.0, 2.0, 3.0)
    assert df.empty and info == {"all_source_rows": 2, "extra_rows": 0}


def test_the_nss_query_is_a_key_lookup_of_the_cone_sources_with_the_unreadable_column_left_out(monkeypatch):
    """2026-12-04: ``SELECT n.*`` failed on all nine finished regions (astropy E01 on ``original_solution_types``, arraysize ``50x*``), shown only as a 50 s time-out."""
    fake = _FakeArchive(monkeypatch)
    df, info = C.collect_nss(g, 150.0, 2.0, 3.0)
    assert df.source_id.tolist() == [11] and info == {"rows": 1, "cone_sources": 3, "chunks": 1, "excluded_columns": ["original_solution_types"]}
    ids_q, schema_q, nss_q = fake.sent
    assert ids_q.startswith("SELECT source_id FROM gaiadr4.all_source_astrometry WHERE 1=CONTAINS(POINT('ICRS',ra,dec)")
    assert "TAP_SCHEMA.columns WHERE table_name='gaiadr4.nss_two_body_orbit'" in schema_q
    assert nss_q.startswith("SELECT n.period,n.solution_type,n.source_id FROM gaiadr4.nss_two_body_orbit AS n WHERE n.source_id IN (10,11,12)")
    assert "n.*" not in nss_q and "original_solution_types" not in nss_q and "JOIN" not in nss_q


def test_the_nss_ids_go_in_chunks_the_columns_are_asked_once_and_an_empty_cone_asks_no_nss_table(monkeypatch):
    fake = _FakeArchive(monkeypatch)
    monkeypatch.setattr(C, "NSS_ID_CHUNK", 2)
    df, info = C.collect_nss(g, 150.0, 2.0, 3.0)
    assert info["chunks"] == 2 and df.source_id.tolist() == [11]
    assert sum("TAP_SCHEMA" in q for q in fake.sent) == 1 and sum("AS n WHERE" in q for q in fake.sent) == 2
    C.collect_nss(g, 150.0, 2.0, 3.0)
    assert sum("TAP_SCHEMA" in q for q in fake.sent) == 1  # remembered for the process (36 cones of one run)
    monkeypatch.setattr(g, "_bounded", lambda fn, budget, query: pd.DataFrame({"source_id": pd.Series([], dtype="int64")}))
    df, info = C.collect_nss(g, 150.0, 2.0, 3.0)
    assert df.empty and info["chunks"] == 0 and info["cone_sources"] == 0


def test_a_table_without_a_source_id_column_in_the_archives_record_is_an_error(monkeypatch):
    _FakeArchive(monkeypatch)
    monkeypatch.setattr(g, "_bounded", lambda fn, budget, query: pd.DataFrame(dict(column_name=["period"], arraysize=[""])))
    with pytest.raises(RuntimeError, match="no source_id"):
        C.nss_columns(g, "gaiadr4.nss_two_body_orbit")


def test_the_udf_query_names_both_release_arguments(monkeypatch):
    fake = _FakeArchive(monkeypatch)
    df, info = C.collect_cstar_udf(g, 150.0, 2.0, 3.0)
    q = fake.sent[-1]
    assert "bp_rp, 'DR4') AS cstar_udf_dr4arg" in q and "bp_rp, 'DR3') AS cstar_udf_dr3arg" in q and "FROM gaiadr4.gaia_source WHERE 1=CONTAINS" in q
    assert info == {"rows": 2}


def test_an_extra_that_fails_is_recorded_after_its_retries_and_does_not_raise(monkeypatch):
    monkeypatch.setitem(C.EXTRAS, "cstar_udf", lambda gaia, ra, dec, r: (_ for _ in ()).throw(RuntimeError("function not found")))
    monkeypatch.setattr("time.sleep", lambda s: None)
    df, rec = C.collect_extra(g, "cstar_udf", 150.0, 2.0, 3.0, tries=2, wait=0)
    assert df is None and rec["ok"] is False and rec["attempts"] == 2 and "function not found" in rec["reason"]


def test_the_attempt_that_was_kept_is_timed_and_its_requests_counted_without_the_waits(monkeypatch):
    import throttle

    C.count_requests()
    C.count_requests()  # idempotent: a second call does not stack a second counter
    monkeypatch.delenv("V2_GAIA_RELEASE", raising=False)
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    answers = [pd.DataFrame(), _rows()]

    class G:
        @staticmethod
        def fetch(ra, dec, r):
            for _ in range(3):
                throttle._log("gea.esac.esa.int", "ok", 0.0)  # what each archive request does once
            return answers.pop(0)

    slept = []
    monkeypatch.setattr("time.sleep", lambda s: slept.append(s))
    df, rec = C.collect_one(G, "DR4", 150.0, 2.0, 3.0, tries=3, wait=90.0, allow_empty=False)
    assert rec["ok"] and rec["attempts"] == 2 and slept == [90.0]  # one wait between the two attempts
    assert rec["last_attempt_requests"] == 3 and rec["last_attempt_seconds"] < 5  # only the kept attempt, not the 90 s wait nor the first attempt's requests


def test_the_pre_registration_states_the_same_three_locks():
    text = (V2 / "benchmark" / "gaia_dr4" / "PREREG_DR4_PAIRED_2026-12-03.md").read_text()
    for h in (LOCK, LOCK_RUWE_CAL, LOCK_AB):
        assert h in text


# ------------------------------------------------------------ base-only collection (ADDENDUM 1, A1.13)
class _OptionalTimesOut:
    """A fake ``gaia_dr3``: the base rows come at once; every optional table the merge functions ask for times out (the dense cones of the first ruwe_cal run, 47329399289)."""

    def __init__(self):
        self.merged = []

    def _tap(self, query, retries=4, deadline=None):
        raise AssertionError("not used by this fake")

    def _bounded(self, fn, budget_s, *args):
        return fn(*args)

    def _merge_products(self, df, rel, deadline):
        self.merged.append("products")
        df = df.copy()
        for c in ("gaia_ap_query_status", "gaia_vari_classifier_query_status", "gaia_vari_summary_query_status"):
            df[c] = "error:TimeoutError"
        return df

    def _merge_fidelity(self, df, deadline=None):
        self.merged.append("fidelity")
        return df

    def fetch(self, ra, dec, r):
        df = pd.DataFrame({"source_id": [1, 2], "gaia_release": "DR4", "gaia_base_query_status": "tap"})
        return self._merge_fidelity(self._merge_products(df, None, 0.0), 0.0)


def test_base_only_collection_does_not_ask_the_optional_tables_so_their_time_outs_cannot_fail_the_cone(monkeypatch):
    monkeypatch.delenv("V2_GAIA_RELEASE", raising=False)
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    g = _OptionalTimesOut()
    df, rec = C.collect_one(g, "DR4", 1.0, 2.0, 8.0, tries=2, wait=0.0, allow_empty=False)  # the default: as before, the time-outs fail the cone
    assert not rec["ok"] and "not all tables answered" in rec["reason"] and rec["base_only"] is False and g.merged.count("products") == 2
    g = _OptionalTimesOut()
    df, rec = C.collect_one(g, "DR4", 1.0, 2.0, 8.0, tries=2, wait=0.0, allow_empty=False, base_only=True)
    assert rec["ok"] and rec["attempts"] == 1 and rec["base_only"] is True and g.merged == []  # no optional table was asked
    assert list(df.gaia_base_only) == [1, 1]  # the file says it lacks the optional columns
    assert not [c for c in df.columns if c.endswith("_query_status") and c != "gaia_base_query_status"]
    # the merge functions are put back
    assert g._merge_products.__func__ is _OptionalTimesOut._merge_products and g._merge_fidelity.__func__ is _OptionalTimesOut._merge_fidelity


def test_base_only_mode_restores_the_merge_functions_even_when_the_fetch_raises():
    g = _OptionalTimesOut()
    original = (g._merge_products, g._merge_fidelity)
    with pytest.raises(RuntimeError):
        with C.base_only_mode(g, True):
            assert g._merge_products(pd.DataFrame(), None, 0.0).empty
            raise RuntimeError("TAP down")
    assert (g._merge_products, g._merge_fidelity) == original
    with C.base_only_mode(g, False):  # off: nothing is replaced
        assert (g._merge_products, g._merge_fidelity) == original


def test_the_real_dr4_fetch_keeps_the_base_columns_the_calibration_needs_when_the_optional_tables_are_skipped(monkeypatch):
    """With the real ``gaia_dr3.fetch`` and a fake TAP that answers only the base product: the decision tool's columns (ruwe, flags, origin, photometry) are all there."""
    import gaia_dr3 as g3
    import gaia_release as gr

    rel = gr.RELEASES["DR4"]
    base = rel.products["source"]
    cols = list(base.columns)
    row = {c: [1.0, 2.0] for c in cols}
    row["source_id"] = [111, 222]
    row["ref_epoch"] = [rel.ref_epoch] * 2
    monkeypatch.setenv("V2_GAIA_RELEASE", "DR4")
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    monkeypatch.setattr(g3, "_bounded", lambda f, budget, q: pd.DataFrame(row))
    boom = lambda *a, **k: (_ for _ in ()).throw(AssertionError("an optional table was asked"))  # noqa: E731
    monkeypatch.setattr(g3, "_tap", boom)
    with C.base_only_mode(g3, True):
        df = g3.fetch(150.0, 2.0, 8.0)
    assert len(df) == 2 and set(df.gaia_release) == {"DR4"} and set(df.gaia_base_query_status) == {"tap"}
    for c in ("ruwe", "unreliable_astrometry", "astrometric_gof_al", "astrometry_origin", "phot_g_mean_mag", "bp_rp"):
        assert c in df.columns, c
    assert C.check(df, "DR4", False) is None  # the acceptance check passes without the optional status columns


def test_the_workflow_skips_the_optional_tables_for_the_calibration_list_only():
    wf = (V2.parent / ".github" / "workflows" / "v2_gaia_dr4_pair.yml").read_text()
    assert '"ruwe_cal": "--base-only"' in wf and '"pair": ""' in wf  # the pair files are classified: they keep every table
    assert "needs.plan.outputs.base_only" in wf and wf.count("--base-only") == 1


# ------------------------------------------------------------ dense cones asked in bands of G (PREREG A1.13)
class _Table:
    """A fake gaia_source: every query is ``SELECT ... WHERE 1=CONTAINS(POINT, CIRCLE) [AND phot_g_mean_mag ...]``; a query that would return more than ``fast`` rows times out, and the page is cut at ``page`` rows."""

    def __init__(self, g, fast=10**9, page=50_000):
        self.df = pd.DataFrame({"source_id": np.arange(len(g)), "phot_g_mean_mag": g})
        self.fast, self.page, self.asked, self.returned = fast, page, [], []

    def run(self, q):
        import re

        self.asked.append(q)
        d = self.df
        for m in re.finditer(r"phot_g_mean_mag (>=|<) ([0-9.]+)", q):
            v = float(m.group(2))
            d = d[(d.phot_g_mean_mag >= v) if m.group(1) == ">=" else (d.phot_g_mean_mag < v)]
        if "phot_g_mean_mag IS NULL" in q:
            d = d[d.phot_g_mean_mag.isna()]
        if len(d) > self.fast:
            raise TimeoutError("Gaia TAP exceeded 50 s")
        self.returned.append(len(d.head(self.page)))
        return d.head(self.page).copy()


_Q = "SELECT source_id,phot_g_mean_mag FROM t WHERE 1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',1,2,0.1))"


def test_pieces_are_disjoint_cover_every_row_including_those_without_g_and_each_stays_below_the_page():
    rng = np.random.default_rng(1)
    g = np.concatenate([rng.uniform(8, 21.9, 5000), np.full(40, np.nan), [14.0, 16.0, 21.0, 13.999999]])  # rows exactly on the band edges and without G
    t = _Table(g, fast=1500)
    df = C.fetch_in_pieces(t.run, _Q, limit=2000)
    assert sorted(df.source_id) == list(range(len(g)))  # every row exactly once
    assert df.gaia_base_pieces.iloc[0] > 7 and len(df) == len(g)  # the first bands were split further
    assert max(t.returned) < 2000 and sum(t.returned) == len(g)  # every answer that was kept is below the page, and together they are the cone


def test_a_band_that_still_fails_at_the_smallest_width_raises_instead_of_returning_a_partial_cone():
    g = np.concatenate([np.full(3000, 16.1), np.full(10, 12.0)])  # 3,000 sources at one magnitude: no band can separate them
    t = _Table(g, fast=1000)
    with pytest.raises(RuntimeError, match="still fails"):
        C.fetch_in_pieces(t.run, _Q, limit=2000)


def test_a_full_page_is_never_taken_for_a_complete_piece():
    g = np.full(6000, 15.0)
    t = _Table(g, page=2500)  # a silent cut at 2,500 rows, no error
    with pytest.raises(RuntimeError, match="still fails"):  # all 6,000 share one band: the cut is detected (piece == limit) and cannot be split away
        C.fetch_in_pieces(t.run, _Q, limit=2500)
    g2 = np.concatenate([np.full(2400, 12.0), np.full(2400, 15.0), np.full(2400, 18.5)])
    df = C.fetch_in_pieces(_Table(g2, page=2500).run, _Q, limit=2500)
    assert len(df) == 7200 and df.gaia_base_pieces.iloc[0] >= 3  # three bands below the page: the union is longer than one page


def test_check_trusts_a_union_longer_than_the_page_only_when_it_was_asked_in_pieces():
    big = pd.DataFrame({"source_id": np.arange(C.ANON_ROW_LIMIT + 5), "gaia_release": "DR4", "gaia_base_query_status": "tap"})
    assert "possibly cut" in C.check(big, "DR4", False)  # one page that long is a cut answer
    assert C.check(big.assign(gaia_base_pieces=9), "DR4", False) is None  # nine pieces, each below the limit


def test_the_base_only_mode_asks_a_cone_that_times_out_in_bands_and_leaves_other_queries_alone(monkeypatch):
    rng = np.random.default_rng(2)
    t = _Table(rng.uniform(9, 21.5, 3000), fast=1200)
    seen = []

    class G(_OptionalTimesOut):
        def _tap(self, query, retries=4, deadline=None):
            seen.append(query)
            return pd.DataFrame({"x": [1, 2]}) if "source_id IN" in query else t.run(query)

        def _bounded(self, fn, budget_s, *args):
            return fn(*args, deadline=None)

        def fetch(self, ra, dec, r):
            df = self._bounded(self._tap, 50.0, _Q)
            df["gaia_release"], df["gaia_base_query_status"] = "DR4", "tap"
            other = self._bounded(self._tap, 50.0, "SELECT x FROM t WHERE source_id IN (1,2)")  # an optional-table style query is not split
            assert other is not None
            return df

    monkeypatch.delenv("V2_GAIA_RELEASE", raising=False)
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    g = G()
    original = g._bounded
    df, rec = C.collect_one(g, "DR4", 1.0, 2.0, 8.0, tries=1, wait=0.0, allow_empty=False, base_only=True)
    assert rec["ok"] and len(df) == 3000 and df.gaia_base_pieces.iloc[0] > 1 and g._bounded == original
    assert sum("IN (1,2)" in q for q in seen) == 1  # asked once, whole

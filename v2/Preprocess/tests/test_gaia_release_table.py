"""Gaia release table and classification assumptions (2.60.6, DR4 readiness).

DR3 must behave exactly as before the constants were gathered into per-release tables: the column lists and the
queries the collector sends, the numbers Stage 3/4/5 use.  DR4 must not run through DR3's assumptions silently.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
import check_gaia_release as chk  # noqa: E402
import gaia_dr3 as g  # noqa: E402
import gaia_release as gr  # noqa: E402


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


GA = _load(V2 / "Preprocess" / "gaia_assumptions.py", "t_gaia_assumptions")


def _sha(cols):
    return hashlib.sha256(json.dumps(list(cols)).encode()).hexdigest()


# --------------------------------------------------------------------------------------------- collection side
def test_dr3_column_lists_are_what_the_collector_always_asked():
    # hashes of the lists as they were in gaia_dr3.py before 2.60.6 (30 / 15 / 8 / 9 columns)
    assert _sha(gr.SOURCE) == "142419ccaf003568e0cd72ebf2cc7f11616c252999d17170805cc5fa985cc136"
    assert _sha(gr.AP) == "f1bdba4d991aed54733a914bbf700b37dbcfe372032edef7fd8bfe37eddf356a"
    assert _sha(gr.SPEC_AP) == "6b09b949197f7174b43c024b84a58de1c26c173f66f924b7fdfe892b43146507"
    assert _sha(gr.VAR_SUMMARY) == "17703702b092ae0d1e22f651ef06347e5e78d11fd4476e01ec64e7b58a2d19a3"
    assert g.SOURCE is gr.SOURCE and g.AP is gr.AP and g.SPEC_AP is gr.SPEC_AP and g.VAR_SUMMARY is gr.VAR_SUMMARY


def test_dr3_product_map_has_the_old_tables_status_columns_and_order():
    p = gr.RELEASES["DR3"].products
    assert list(p) == ["source", "astrophysical_parameters", "vari_classifier_result", "vari_summary"]
    assert [x.table for x in p.values()] == [
        "gaia_source",
        "astrophysical_parameters",
        "vari_classifier_result",
        "vari_summary",
    ]
    assert [x.status_column for x in p.values()] == [
        None,
        "gaia_ap_query_status",
        "gaia_vari_classifier_query_status",
        "gaia_vari_summary_query_status",
    ]
    assert p["astrophysical_parameters"].columns == tuple(gr.AP + gr.SPEC_AP)
    assert p["vari_classifier_result"].columns == ("best_class_name", "best_class_score")
    rel = gr.RELEASES["DR3"]
    assert (rel.tap_schema, rel.ref_epoch, rel.designation_prefix, rel.vizier_source) == (
        "gaiadr3",
        2016.0,
        "Gaia DR3",
        "I/355/gaiadr3",
    )


def test_dr3_queries_are_unchanged(monkeypatch):
    monkeypatch.delenv("V2_GAIA_RELEASE", raising=False)
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    sent = []
    merged = []
    monkeypatch.setattr(g, "_bounded", lambda fn, budget, q, *a, **k: (sent.append(q), _one_row())[1])
    monkeypatch.setattr(
        g,
        "_merge_optional",
        lambda df, tab, cols, status, deadline: (merged.append((tab, list(cols), status)), df)[1],
    )
    monkeypatch.setattr(g, "_merge_fidelity", lambda df, deadline=None: df)
    g.fetch(150.0, 2.0, 3.0)
    select = ",".join(gr.SOURCE)
    assert sent == [
        f"SELECT {select} FROM gaiadr3.gaia_source WHERE 1=CONTAINS(POINT('ICRS',ra,dec),"
        "CIRCLE('ICRS',150.0000000000,2.0000000000,0.0500000000))"
    ]
    assert merged == [
        ("gaiadr3.astrophysical_parameters", gr.AP + gr.SPEC_AP, "gaia_ap_query_status"),
        (
            "gaiadr3.vari_classifier_result",
            ["best_class_name", "best_class_score"],
            "gaia_vari_classifier_query_status",
        ),
        ("gaiadr3.vari_summary", gr.VAR_SUMMARY, "gaia_vari_summary_query_status"),
    ]


def _one_row():
    df = pd.DataFrame({c: [np.nan] for c in gr.SOURCE})
    df["source_id"] = [1]
    df["ra"], df["dec"] = [150.0], [2.0]
    df["designation"] = ["Gaia DR3 1"]
    return df


def test_a_release_without_a_product_map_asks_no_table_and_uses_the_dr3_copy(monkeypatch, capsys):
    """The safety net kept for any release whose tables have not been checked: DR4 had none until 2026-12-03 (3.0.0), so the case is built from a copy of its entry."""
    import dataclasses

    monkeypatch.setitem(gr.RELEASES, "DR4", dataclasses.replace(gr.RELEASES["DR4"], products=None))
    monkeypatch.setenv("V2_GAIA_RELEASE", "DR4")
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    asked = []
    monkeypatch.setattr(g, "_bounded", lambda *a, **k: asked.append(a) or _one_row())
    copy = _one_row()
    copy["gaia_base_query_status"] = "vizier_fallback"
    monkeypatch.setattr(g, "_vizier_fallback", lambda ra, dec, r: copy.copy())
    monkeypatch.setattr(g, "_merge_fidelity", lambda df, deadline=None: df)
    out = g.fetch(150.0, 2.0, 3.0)
    assert asked == []  # no query was built from DR3's lists for a DR4 table
    assert set(out["gaia_release"]) == {"DR3"} and set(out["ref_epoch"]) == {2016.0}  # honestly labelled
    assert set(out["gaia_base_query_status"]) == {"vizier_fallback"}
    assert gr.RELEASES["DR4"].ref_epoch == 2017.5
    # not silent: the run log says DR4 was asked and the DR3 copy answered (2.60.6 review)
    assert "Gaia DR4 was requested; answered by the VizieR DR3 copy" in capsys.readouterr().out


def test_the_cache_key_names_the_release(monkeypatch):
    import archive_cache as ac

    monkeypatch.setenv("V2_GAIA_RELEASE", "DR3")
    a = ac._code_hash(Path(g.__file__))
    monkeypatch.setenv("V2_GAIA_RELEASE", "DR4")
    b = ac._code_hash(Path(g.__file__))
    assert a.endswith("-DR3") and b.endswith("-DR4") and a.split("-")[0] == b.split("-")[0]  # DR3 rows never serve DR4


# --------------------------------------------------------------------------------------------- schema comparison
def test_compare_tables_reports_what_the_draft_promised():
    draft = {"gaia_source": ["source_id", "ra", "tentative_parallax_bias"], "ap_xp": ["source_id", "teff_gspphot"]}
    live = {"gaia_source": ["source_id", "ra", "new_col"], "extra": ["x"]}
    r = chk.compare_tables(draft, live)
    assert r["missing_tables"] == ["ap_xp"] and r["new_tables"] == ["extra"]
    assert r["per_table"]["gaia_source"] == {
        "in_draft_not_in_archive": ["tentative_parallax_bias"],
        "in_archive_not_in_draft": ["new_col"],
    }
    assert chk.where_is(["ra", "teff_gspphot"], {"gaia_source": ["RA"], "ap_xp": ["teff_gspphot"]}) == {
        "ra": ["gaia_source"],
        "teff_gspphot": ["ap_xp"],
    }


def test_the_locked_draft_matches_the_comparison_file():
    d = json.loads((V2 / "benchmark" / "gaia_dr4" / "dr4_draft_tables.json").read_text())
    assert "tentative_parallax_bias" in d["gaia_source"] and "ap_xp" in d and "ap_class" in d
    assert "phot_bp_rp_excess_factor" not in d["all_source_photometry"]  # no excess factor in the draft
    rows = pd.read_csv(V2 / "benchmark" / "gaia_dr4" / "dr3_columns_vs_dr4_draft.csv")
    assert len(rows) == 64 and (rows.in_draft == "no").sum() == 7
    assert set(rows[rows.in_draft == "no"].column) == {
        "phot_bp_rp_excess_factor",
        "classprob_dsc_combmod_whitedwarf",
        "classprob_dsc_combmod_binarystar",
        "classlabel_espels_flag",
        "best_class_name",
        "best_class_score",
        "in_vari_classification_result",
    }


# --------------------------------------------------------------------------------------------- classification side
def test_dr3_assumptions_are_the_numbers_the_stages_always_used():
    a = GA.for_release("DR3")
    assert (a.parallax_offset_mas, a.ext_max_parallax_error_mas, a.crf_error_scale) == (0.017, 0.3, 1.1)
    assert (a.ruwe_binary, a.density_reference_deg2) == (1.4, 5000.0)


def test_cstar_matches_the_inline_formula_of_stage_4_and_the_star_branch():
    star = _load(V2 / "Classifier" / "branches" / "star.py", "t_star_branch")
    a = GA.for_release("DR3")
    for x in (-0.2, 0.0, 0.49, 0.5, 1.0, 3.99, 4.0, 5.5):
        assert a.cstar_correction(x) == star.corrected_excess_factor(0.0, x) * -1
    for g_mag in (8.0, 12.5, 17.0, 20.9):
        assert a.cstar_scatter(g_mag) == star.sigma_corrected_excess(g_mag)


def test_release_detection_and_the_refusal_of_a_release_without_values(monkeypatch):
    assert GA.release_of(None) == "DR3" and GA.release_of([]) == "DR3" and GA.release_of([np.nan, None, ""]) == "DR3"
    assert GA.release_of(pd.Series(["DR3", "dr3", None])) == "DR3"
    assert GA.for_values(pd.Series(["DR3"])).release == "DR3"
    assert GA.for_values(["DR4"]).release == "DR4"  # 3.0.0: DR4 has its own entry
    with pytest.raises(ValueError):
        GA.release_of(["DR3", "DR4"])  # one set of constants cannot serve two releases
    with pytest.raises(ValueError):
        GA.for_release("DR9")
    # a release the collector knows but this table has no entry for (a future one) is still refused, never read with DR3's numbers
    monkeypatch.setattr(GA, "KNOWN_RELEASES", ("DR3", "DR4", "DR5"))
    with pytest.raises(LookupError, match="not set"):
        GA.for_values(["DR5"])
    assert set(GA.ASSUMPTIONS) <= set(gr.RELEASES) and set(GA.ASSUMPTIONS) == {"DR3", "DR4"}


def test_stage4_never_runs_dr4_rows_through_the_dr3_c_star_coefficients():
    s4 = _load(V2 / "Preprocess" / "04_build_evidence.py", "t_stage4")
    src = {"phot_bp_rp_excess_factor": 1.25, "bp_rp": 1.0, "phot_g_mean_mag": 15.0}
    dr3 = s4.cstar_sigma(src)
    assert dr3 == s4.cstar_sigma({**src, "gaia_release": "DR3"})
    # DR4 has no excess factor (the collector leaves it missing): no C*, no tag
    assert s4.cstar_sigma({**src, "gaia_release": "DR4", "phot_bp_rp_excess_factor": None}) is None
    assert s4.cstar_sigma({**src, "gaia_release": "DR4", "phot_bp_rp_excess_factor": float("nan")}) is None
    # a DR4 row that did carry a raw value is not read at all: DR3's coefficients never touch it, and DR4's C* comes from its own column
    assert s4.cstar_sigma({**src, "gaia_release": "DR4"}) is None


def test_dr4_c_star_is_read_from_the_archive_column_and_stays_off_until_the_scatter_is_fitted(monkeypatch):
    """PREREG ADDENDUM 2, path (a): the UDF value is C* itself; sigma_C*(G) is Eq. 18's form with DR4's own (a, b).  Off (None) while ``has_cstar`` is False."""
    import dataclasses

    s4 = _load(V2 / "Preprocess" / "04_build_evidence.py", "t_stage4_c")
    row = {"gaia_release": "DR4", "phot_bp_rp_excess_factor_corr": 0.05, "phot_g_mean_mag": 15.0, "bp_rp": 1.0}
    assert s4.cstar_sigma(row) is None  # the committed state before the fit: the column is delivered, the scatter is not validated
    live = dataclasses.replace(s4.GA.ASSUMPTIONS["DR4"], has_cstar=True, cstar_scatter_coeffs=(0.01, 2.0e-11, 7.618399))  # Stage 4 loads its own copy of the table
    monkeypatch.setitem(s4.GA.ASSUMPTIONS, "DR4", live)
    sigma = 0.01 + 2.0e-11 * 15.0**7.618399
    assert s4.cstar_sigma(row) == pytest.approx(0.05 / sigma)
    assert s4.cstar_sigma({**row, "phot_bp_rp_excess_factor_corr": -0.05}) == pytest.approx(0.05 / sigma)  # the absolute value
    for bad in (None, float("nan")):
        assert s4.cstar_sigma({**row, "phot_bp_rp_excess_factor_corr": bad}) is None  # a missing UDF value: no C*, no tag
    assert s4.cstar_sigma({**row, "phot_g_mean_mag": None}) is None
    assert s4.cstar_sigma({**row, "gaia_release": "DR3"}) is None  # a DR3 row never reads the DR4 column (it has its own raw route)


def test_dr4_check_fails_on_an_unverified_or_different_reference_epoch(capsys):
    """2.60.6 review (Codex): the DR4 preflight must not pass when ref_epoch differs from gaia_release.py or cannot
    be read, because the collector stamps that epoch on every row and Stage 1 propagates proper motions with it."""
    import json
    from types import SimpleNamespace

    import check_gaia_release as chk

    draft = json.loads(chk.DRAFT.read_text(encoding="utf-8"))

    class FakeGaia:
        def __init__(self, epoch):
            self.epoch = epoch

        def load_table(self, name):
            schema, t = name.split(".", 1)
            if schema != "gaiadr4" or t not in draft:
                raise KeyError(name)
            cols = list(draft[t]) + (chk.NEEDED_DR3_COLUMNS + ["tentative_parallax_bias"] if t == "gaia_source" else [])
            return SimpleNamespace(columns=[SimpleNamespace(name=c) for c in cols])

        def launch_job(self, q):
            if self.epoch is None:
                raise RuntimeError("TAP down")
            return SimpleNamespace(get_results=lambda: {"ref_epoch": [self.epoch]})

    assert chk.check_dr4(FakeGaia(gr.RELEASES["DR4"].ref_epoch), None) is False  # all present, epoch agrees
    assert chk.check_dr4(FakeGaia(2016.0), None) is True  # DR3's epoch: rows would be propagated wrongly
    assert chk.check_dr4(FakeGaia(None), None) is True  # epoch not verified
    capsys.readouterr()


def test_a_release_with_a_product_map_can_still_print_the_discovery_and_the_vizier_copies(monkeypatch, capsys):
    """2026-12-04: the DR4 check run 47299708002 (product map filled in) had no table list and no VizieR line, because the discovery and the VizieR
    copy list ran only for a release without a product map.  ``--discover`` / ``--vizier`` add both without changing the exit code, and a VizieR
    error on one key no longer hides the other key's answer."""
    import json
    from types import SimpleNamespace

    import check_gaia_release as chk

    rel = gr.RELEASES["DR4"]
    draft = json.loads(chk.DRAFT.read_text(encoding="utf-8"))
    product_cols = {}
    for prod in rel.products.values():
        product_cols.setdefault(prod.table, set()).update(prod.columns)

    class FakeGaia:
        def __init__(self, epoch=rel.ref_epoch):
            self.epoch = epoch

        def load_table(self, name):
            schema, t = name.split(".", 1)
            if schema != "gaiadr4" or (t not in draft and t not in product_cols):
                raise KeyError(name)
            cols = set(draft.get(t, [])) | product_cols.get(t, set())
            if t == "gaia_source":
                cols |= set(chk.NEEDED_DR3_COLUMNS) | {"tentative_parallax_bias"}
            return SimpleNamespace(columns=[SimpleNamespace(name=c) for c in sorted(cols)])

        def load_tables(self, only_names=True):
            return [SimpleNamespace(name=f"gaiadr4.{t}") for t in sorted(draft)]

        def launch_job(self, q):
            return SimpleNamespace(get_results=lambda: {"ref_epoch": [self.epoch]})

    calls = []
    monkeypatch.setattr(chk, "check_vizier_copies", lambda: calls.append("vizier"))
    ns = lambda **k: SimpleNamespace(release="DR4", schema=None, discover=False, vizier=False, **k)  # noqa: E731

    assert chk.run(ns(), FakeGaia()) == 0
    assert calls == [] and "schema discovery" not in capsys.readouterr().out  # as before: nothing extra without the flags

    assert chk.run(SimpleNamespace(release="DR4", schema=None, discover=True, vizier=True), FakeGaia()) == 0
    out = capsys.readouterr().out
    assert calls == ["vizier"] and "schema discovery (informational)" in out and "tentative_parallax_bias in gaia_source: True" in out
    assert "VizieR copies (informational)" in out

    # the product-map check and the epoch decide the exit code; the extras never turn a pass into a failure or the reverse
    assert chk.run(SimpleNamespace(release="DR4", schema=None, discover=True, vizier=True), FakeGaia(2016.0)) == 1
    capsys.readouterr()

    # one VizieR key failing does not hide the other (the first check lost the "Gaia DR4" answer behind one error)
    import sys as _sys
    import types

    class FakeVizier:
        @staticmethod
        def find_catalogs(key):
            if key == "I/355":
                raise RuntimeError("VizieR: no mirror gave the table")
            return {}

    monkeypatch.undo()
    fake_mod = types.SimpleNamespace(Vizier=FakeVizier)
    monkeypatch.setitem(_sys.modules, "astroquery.vizier", fake_mod)
    chk.check_vizier_copies()
    out = capsys.readouterr().out
    assert "find_catalogs('I/355') failed: RuntimeError" in out and "find_catalogs('Gaia DR4'): []" in out


def test_a_product_that_is_an_archive_function_is_evaluated_not_counted_as_a_missing_column(capsys):
    """2026-12-04 (run 47329399372): the DR4 product 'cstar' lists the C* UDF as its 'column'; the product-map check took it for a column name and reported
    it missing although the UDF works.  An expression is now evaluated on one row (a failure still fails the check); real columns are still looked up."""
    from types import SimpleNamespace

    import check_gaia_release as chk

    asked = []

    class FakeGaia:
        def __init__(self, udf_works=True):
            self.udf_works = udf_works

        def load_table(self, name):
            schema, t = name.split(".", 1)
            cols = sorted({c for p in gr.RELEASES["DR4"].products.values() if gr.table(gr.RELEASES["DR4"], p.table) == name for c in p.columns if "(" not in c})
            return SimpleNamespace(columns=[SimpleNamespace(name=c) for c in cols])

        def launch_job(self, q):
            asked.append(q)
            if "GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR" in q and not self.udf_works:
                raise RuntimeError("Unknown function")
            return SimpleNamespace(get_results=lambda: {"x": [0.0]})

    rel = gr.RELEASES["DR4"]
    assert chk.check_dr3(FakeGaia(), rel) is False
    udf = [q for q in asked if "GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR" in q]
    assert len(udf) == 1 and udf[0].startswith("SELECT TOP 1 GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(") and "'DR4'" in udf[0] and "gaiadr4.gaia_source" in udf[0]
    assert "missing 0" in capsys.readouterr().out
    assert chk.check_dr3(FakeGaia(udf_works=False), rel) is True  # an expression the archive cannot evaluate still fails the check
    assert "expression FAILS" in capsys.readouterr().out

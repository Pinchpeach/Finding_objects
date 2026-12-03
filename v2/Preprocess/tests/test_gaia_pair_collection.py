"""The Gaia DR3/DR4 pair collector (3.0.0, protocol (b) of the DR4 transition): the cone tag, the acceptance check and the retry logic.  Offline."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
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


def test_the_workflow_locks_the_region_list_and_only_collects():
    import hashlib
    import re

    assert hashlib.sha256((V2 / "benchmark" / "gaia_dr4" / "regions_pair.csv").read_bytes()).hexdigest() == LOCK
    wf = (V2.parent / ".github" / "workflows" / "v2_gaia_dr4_pair.yml").read_text()
    assert re.search(r"LOCK_SHA256:\s*" + LOCK, wf) and "\t" not in wf
    assert "collect_gaia_pair.py" in wf and "pipeline.py" not in wf  # nothing is classified in the collecting job
    assert "raw_archive/gaia_dr4_pair/" in wf and "max-parallel: 3" in wf  # the anonymous ESA queue is shared

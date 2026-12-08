"""benchmark/lowlat_qso/time_variants.py: the timing of one pipeline run per cone and variant (the pipeline itself is replaced by a stand-in; no data)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
spec = importlib.util.spec_from_file_location("time_variants", V2 / "benchmark" / "lowlat_qso" / "time_variants.py")
TV = importlib.util.module_from_spec(spec)
spec.loader.exec_module(TV)


def test_the_order_inside_a_cone_alternates_with_the_cone_and_the_repeat_and_every_run_is_there():
    s = TV.schedule(["a", "b", "c"], ["none", "pzr_rc"], 2)
    assert len(s) == 3 * 2 * 2
    first = {(c, r): v for c, r, pos, v in s if pos == 0}
    assert first[("a", 0)] == "none" and first[("a", 1)] == "pzr_rc" and first[("b", 0)] == "pzr_rc" and first[("b", 1)] == "none"
    assert {(c, r, v) for c, r, _, v in s} == {(c, r, v) for c in "abc" for r in (0, 1) for v in ("none", "pzr_rc")}
    # over the whole schedule each variant runs first as often as second
    assert sum(1 for *_, pos, v in s if pos == 0 and v == "none") == 3


def test_the_ratio_is_paired_by_cone_and_repeat_and_its_interval_is_over_cones():
    rng = np.random.default_rng(0)
    rows = []
    for c in range(12):
        base = rng.uniform(10, 14)
        for rep in range(2):
            rows.append(dict(cone=f"c{c}", repeat=rep, variant="none", seconds=base * rng.uniform(0.97, 1.03)))
            rows.append(dict(cone=f"c{c}", repeat=rep, variant="pzr_rc", seconds=base * 1.05 * rng.uniform(0.97, 1.03)))
    s = TV.summarize(pd.DataFrame(rows), "none", boot=300).set_index("variant")
    assert 1.02 < s.loc["pzr_rc", "median_ratio"] < 1.09  # 1.05 built in, 3 % noise on each time
    r = s.loc["pzr_rc"]
    assert r.ratio_ci_low < r.mean_ratio < r.ratio_ci_high and 1.02 < r.ratio_ci_low and r.ratio_ci_high < 1.09  # the interval is around the mean ratio of the cones, not around the number built in
    assert "median_ratio" not in s.columns or pd.isna(s.loc["none", "median_ratio"])


def test_the_command_line_runs_each_variant_with_its_own_environment_and_keeps_nothing(tmp_path, monkeypatch):
    for n in ("c1", "c2"):
        (tmp_path / "work" / n / "raw" / "tag").mkdir(parents=True)
    pd.DataFrame(dict(name=["c1", "c2"], ra=[1.0, 2.0], dec=[3.0, 4.0], r=[4.0, 4.0])).to_csv(tmp_path / "regions.csv", index=False)
    seen = []

    def fake_run(cmd, env=None, capture_output=None, text=None):
        work = Path(cmd[cmd.index("--work") + 1])
        work.mkdir(parents=True)
        (work / "classified_objects.csv").write_text("x\n")
        seen.append((env["V2_LS_BANDS"], env["V2_LOWLAT_QSO"], cmd[cmd.index("--radius") + 1]))
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(TV.subprocess, "run", fake_run)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["time_variants.py", "--raw-root", str(tmp_path), "--raw-sub", "work", "--names", "c1", "c2", "--regions", str(tmp_path / "regions.csv"),
                                      "--scratch", str(tmp_path / "scr"), "--variants", "none", "pzr_rc", "--repeats", "2", "--out", str(out)])
    assert TV.main() == 0
    assert len(seen) == 1 + 2 * 2 * 2  # the unrecorded warm-up and 8 recorded runs
    assert {s[0] for s in seen} == {"", "prior_zr,rchain_clean"} and {s[2] for s in seen} == {"4"}
    t = pd.read_csv(out / "times.csv")
    assert len(t) == 8 and set(t.variant) == {"none", "pzr_rc"} and (t.seconds >= 0).all()
    assert not any((tmp_path / "scr").glob("*/*"))  # the work folders are gone
    assert json.loads((out / "run_info.json").read_text())["status"] == "ok"
    assert set(pd.read_csv(out / "summary.csv").variant) == {"none", "pzr_rc"}

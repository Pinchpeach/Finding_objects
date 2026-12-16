"""The E7b stage-4 lock document is a pre-registration: what it says must stay what it said, and what it says about the code must be true of the code.

This file does not test science.  It keeps the lock's own invariants from drifting:

* §Z (the research-direction session's draft ``ec430e45``) is carried verbatim: its text has the SHA-256 and the git blob id the lock names, 78 lines.
* the numbers the lock derives (the control r-observed total n and m = floor(0.001 n), the G1b' limits, the wave arithmetic) agree with the tables in the lock itself.
* ``expected_effective/*.json`` are what ``run_info.effective_switches()`` reads under the environment of each arm, so the code-identity step does compare against the real thing.
* the G1c column list and the stored-table blob list are the size the lock says.

``check_lock(text)`` takes the text, so the tests below can hand it a doctored copy and see it fail.
"""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
LOCK_DIR = ROOT / "v2" / "benchmark" / "independent_fields_b_scores" / "e7b_rless_stage4"
LOCK = LOCK_DIR / "PREREG_E7B_RLESS_STAGE4_2026-12-10.md"
Z_SHA256 = "d0b92fc3be6c2f1b3ec06e82793cd93a52918d52b11d985bdbd61f8d27a984f8"
Z_BLOB = "ce5d3d50076d4cb34c3a36c834b616c3bc8245f4"
CSTAR = "d6de991dd12038608a70f648a085b163a998b7c3"
BENCH = ROOT / "v2" / "benchmark"


def section_z(text: str) -> str:
    a, b = text.index("<!-- " + "BEGIN §Z"), text.index("<!-- " + "END §Z")
    return text[text.index("\n", a) + 1 : b]


def git_blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def table_rows(text: str, header_start: str) -> list[list[str]]:
    """The cells of the data rows of the markdown table whose header row starts with ``header_start``."""
    lines = text.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith(header_start))
    rows = []
    for ln in lines[i + 2 :]:
        if not ln.startswith("|"):
            break
        rows.append([c.strip() for c in ln.strip().strip("|").split("|")])
    return rows


def check_lock(text: str) -> list[str]:
    """Problems of a lock text, empty when it is consistent."""
    bad = []
    z = section_z(text).encode("utf-8")
    if hashlib.sha256(z).hexdigest() != Z_SHA256:
        bad.append("section Z does not have the SHA-256 the lock names")
    if git_blob_id(z) != Z_BLOB:
        bad.append("section Z does not have the git blob id the lock names")
    if z.count(b"\n") != 78:
        bad.append("section Z is not 78 lines")
    for needle in (CSTAR, Z_SHA256, Z_BLOB, "ec430e45d58457fa021de2ba234f253354680e42"):
        if needle not in text.split("<!-- " + "BEGIN §Z")[0]:
            bad.append(f"the lock does not name {needle[:12]}")
    cstar_rows = [ln for ln in text.splitlines() if ln.startswith("| **C\\***")]
    if len(cstar_rows) != 1 or CSTAR not in cstar_rows[0]:
        bad.append("the C* row of the lock table does not name the C* of this test")
    if set(re.findall(r"--cstar ([0-9a-f]{40})", text)) != {CSTAR}:
        bad.append("the identity command names another C*")
    rows = table_rows(text, "| 영역 | 역할 | 층 | 짝 |")
    if len(rows) != 20:
        bad.append(f"the stored band table has {len(rows)} rows, not 20")
        return bad
    n_r_controls = 0
    for r in rows:
        field, role, n_qso, limit = r[0], r[1], int(r[11]), r[12]
        want = max(2, math.floor(0.05 * n_qso))
        if limit != f"≤ {want}":
            bad.append(f"{field}: the G1b' limit is {limit}, from {n_qso} stored QSOs it is ≤ {want}")
        if role == "대조":
            n_r_controls += int(r[6])
    if n_r_controls != 163942 or math.floor(0.001 * n_r_controls) != 163:
        bad.append(f"the control r-observed total is {n_r_controls}, m = {math.floor(0.001 * n_r_controls)}; the lock says 163,942 and 163")
    # the wave arithmetic the lock quotes
    if not (158 + 105 == 263 and 263 + 9 * 105 == 1208 and 9 * 105 == 945 and 1400 - 263 == 1137 and 945 <= 1137):
        bad.append("wave arithmetic")
    for quoted in ("263건", "1,208건", "163,942", "m = ⌊0.001 · n⌋ = 163"):
        if quoted not in text:
            bad.append(f"the lock no longer says {quoted}")
    # §A2: the per-table counts of the K-switch identity test are the ones the committed count file gives, and the test had rows to bite on
    counts = json.loads((LOCK_DIR / "c1b_row_counts" / "c1b_row_counts.json").read_text())
    total = counts["total"]
    if f"| 합 | {total['rows']} | {total['c1b_finite']} | **{total['c1b_differs']}** | {total['c1b_below_1']} |" not in text:
        bad.append("the §A2 count table does not agree with c1b_row_counts.json")
    for name, t in counts["tables"].items():
        if f"| `frozen_rows_{name}_evidence` | {t['rows']} | {t['c1b_finite']} | " not in text:
            bad.append(f"the §A2 count table has no row for {name} with the committed numbers")
    if total["c1b_differs"] <= 0:
        bad.append("no row of the identity-test tables is changed by the K switch: the test is no evidence")
    # §A7: G1c compares the 54 source columns (std_mag__ is descriptive), G1d names its five columns
    head = text.split("<!-- " + "BEGIN §Z")[0]
    for needle in ("원천 열 54개", "std_mag__ls_g", "std_mag__ls_i", "desi_legacy_surveys_dr10__flux_z", "flux_ivar_r > 0"):
        if needle not in head:
            bad.append(f"the lock no longer says {needle}")
    if "(총 89)" in head or "열(총 89)" in head:
        bad.append("the lock still counts 89 G1c columns")
    return bad


def test_the_lock_document_is_consistent():
    assert check_lock(LOCK.read_text(encoding="utf-8")) == []


def test_section_z_is_carried_verbatim():
    z = section_z(LOCK.read_text(encoding="utf-8")).encode("utf-8")
    assert hashlib.sha256(z).hexdigest() == Z_SHA256 and git_blob_id(z) == Z_BLOB and z.count(b"\n") == 78


@pytest.mark.parametrize(
    "mutate",
    [
        lambda t: t.replace("R > 3.0", "R > 3.5", 1),  # a threshold of section Z moved
        lambda t: t.replace("<!-- " + "END §Z", "추가\n<!-- " + "END §Z", 1),  # a line added to section Z
        lambda t: t.replace("| bsgp_337m36 | 목표 | S1 | bsgp_336m32 | 7784 | 7530 | 0 | 0.0000 | 7530 | 7277 | 0.966 | 419 | ≤ 20 |", "| bsgp_337m36 | 목표 | S1 | bsgp_336m32 | 7784 | 7530 | 0 | 0.0000 | 7530 | 7277 | 0.966 | 419 | ≤ 25 |"),  # a limit typed wrong
        lambda t: t.replace("9542", "9543", 1),  # a control count typed wrong
        lambda t: t.replace(CSTAR, "0" * 40, 1),  # C* changed
        lambda t: t.replace("263건", "250건", 1),  # the worst case of wave 0
        lambda t: t.replace("| 합 | 906 | 453 | **447** | 0 |", "| 합 | 906 | 453 | **446** | 0 |", 1),  # a count of the K identity test typed wrong
        lambda t: t.replace("원천 열 54개", "원천 열 89개", 1),  # the column count of G1c
        lambda t: t.replace("desi_legacy_surveys_dr10__flux_z", "desi_legacy_surveys_dr10__flux_r"),  # a G1d column renamed everywhere
    ],
)
def test_the_check_catches_a_doctored_lock(mutate):
    text = LOCK.read_text(encoding="utf-8")
    doctored = mutate(text)
    assert doctored != text
    assert check_lock(doctored) != []


ARMS = {
    "D": {},
    "P": {"V2_LS_BANDS": "prior_zr,rchain_clean"},
    "K": {"V2_C1B": "off"},
    "collect_B": {"V2_HTTP_CAP": "105", "V2_SKIP_COLLECTORS": "blind"},
    "collect_A": {"V2_HTTP_CAP": "158"},
}


@pytest.mark.parametrize("arm", sorted(ARMS))
def test_expected_effective_is_what_the_code_reads_under_the_arms_environment(arm):
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env.update(ARMS[arm])
    code = "import sys, json; sys.path.insert(0, %r); import run_info as RI; print(json.dumps(RI.effective_switches()))" % str(BENCH)
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=env, check=True).stdout
    expected = json.loads((LOCK_DIR / "expected_effective" / f"{arm}.json").read_text())["effective"]
    assert json.loads(out) == expected
    assert expected["GAIA_RELEASE"] == "DR3"


def test_the_arms_differ_from_the_default_in_exactly_the_switch_they_name():
    base = json.loads((LOCK_DIR / "expected_effective" / "D.json").read_text())["effective"]
    want = {"P": {"LS_BANDS"}, "K": {"C1B"}, "collect_B": {"HTTP_CAP"}, "collect_A": {"HTTP_CAP"}}
    for arm, keys in want.items():
        other = json.loads((LOCK_DIR / "expected_effective" / f"{arm}.json").read_text())["effective"]
        assert {k for k in base if base[k] != other[k]} == keys, arm
    assert json.loads((LOCK_DIR / "expected_effective" / "collect_B.json").read_text())["effective"]["HTTP_CAP"] == 105
    assert json.loads((LOCK_DIR / "expected_effective" / "collect_A.json").read_text())["effective"]["HTTP_CAP"] == 158


def test_the_g1c_column_list_is_the_one_the_lock_describes():
    cols = (LOCK_DIR / "g1c_compared_columns.txt").read_text().splitlines()
    assert len(cols) == len(set(cols)) == 54 and all("__" in c for c in cols) and cols == sorted(cols)
    families = {}
    for c in cols:
        families[c.split("__")[0]] = families.get(c.split("__")[0], 0) + 1
    # source columns only: the 35 derived std_mag__ columns are a descriptive table, not a gate (the evaluation session's M1)
    assert families == {"2mass_psc": 4, "allwise": 4, "desi_legacy_surveys_dr10": 27, "gaia_dr3": 16, "pan_starrs1_dr2_meanobject": 3}
    assert not any(c.startswith("std_mag__") for c in cols)
    for needed in ("flux_r", "flux_z", "flux_ivar_r", "flux_ivar_z"):  # the lock says the LS r and z flux and ivar are on the list
        assert f"desi_legacy_surveys_dr10__{needed}" in cols
    # 51 of the 54 are in the stored header of every one of the 20 fields; the 3 PS1 columns of the i band are in 9 only (the lock says so)
    conditional = {"pan_starrs1_dr2_meanobject__iMeanKronMag", "pan_starrs1_dr2_meanobject__iMeanPSFMag", "pan_starrs1_dr2_meanobject__nDetections"}
    assert conditional <= set(cols) and len(set(cols) - conditional) == 51


def test_the_stored_table_blob_list_has_the_twenty_fields_once():
    lines = (LOCK_DIR / "stored_blind_blobs.csv").read_text().splitlines()
    assert lines[0] == "field,objects_blind_blob,field_json_blob" and len(lines) == 21
    fields = [ln.split(",")[0] for ln in lines[1:]]
    assert len(set(fields)) == 20
    assert all(re.fullmatch(r"[0-9a-f]{40}", x) for ln in lines[1:] for x in ln.split(",")[1:])

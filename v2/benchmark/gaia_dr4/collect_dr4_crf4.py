#!/usr/bin/env python3
"""D4 of the DR4 criteria data collection (``PREREG_DR4_CRITERIA_2026-12-06.md``): the Gaia DR4 astrometry of Gaia-CRF4 quasars, a random subsample per G stratum.

    python collect_dr4_crf4.py --out DIR [--cap 20000] [--tries 6] [--wait 90]

Why (evaluation-session request, 2026-12-06): the proper-motion error inflation (C9, ``crf_error_scale``) and the parallax zero point (C1) of Gaia DR4 are measured on quasars, whose true parallax and proper
motion are zero.  The truth sample (D1) has a few thousand of them; the DR4 reference-frame table has 2.8 million members, so it is the main sample of those two items and D1 is the check on quasars that the
classifier really meets (Lindegren et al. 2021, A&A 649, A2, used the Gaia-CRF3 sources the same way -- LITERATURE_GAIA_DR4_2026-12-06.md).  Caveat written before the data: the CRF4 members were selected
with astrometric criteria (documentation 4.4.8), so the residual widths of D4 are not selection-free; D1 is.  The C* UDF is NOT asked here (neither item reads it).

The table: ``gaiadr4.gaia_crf4`` (DR4 documentation 25.13.2; read live 2026-12-06: 4,196,349 rows, 2,827,696 with ``in_crf4`` true; columns ``source_id``, ``in_crf4`` (accepted for Gaia-CRF4),
``source_category``, ``in_crf3``, ``in_dr3_astrometric_selection``, ``source_id_dr3`` (known issue: 10,119 wrong values, not read), ``found_in_catalogue``).  The live schema is read FIRST
(``TAP_SCHEMA.columns``) and written to ``schema_gaia_crf4.json``:
  * the table is missing from the archive: D4 is not taken, the fact is recorded (``collection_state.json`` ``crf4_present`` false, exit code 0) -- the other parts do not depend on it;
  * the archive does not answer: a failure (exit code 1), never "absent".

Sample rule (fixed before the collection).  Members (``in_crf4`` true, spelling probed: ``'true'`` answered on 2026-12-06) joined to ``gaia_source`` by ``source_id`` (the astrometry of the classifier's
table), five strata of the archive G (v3.4 passbands, before the v3.5 shift of ``_dr4_finish``): G < 17, 17-18, 18-19, 19-20, 20-21.  In each stratum the ``--cap`` (20,000) members with the smallest
``random_index`` -- the archive's own random label, unrelated to any property -- are kept: a deterministic simple random subsample.
How it is asked (what the anonymous archive allows, measured 2026-12-06): ``ORDER BY g.random_index`` with the join did not answer in 110 s, a join below ``random_index < 2e7`` over the whole table hit the
server's job limit (HTTP 408, 456 s), ``MOD(source_id, k)`` is useless (the big integer goes through a double: nearly every id passes), but the join restricted to a ``source_id`` range answers 50,000 rows in
39 s.  So: ``source_id`` is cut into 64 slabs of equal width (the HEALPix-ordered identifier makes a slab a sky patch of 1/64 of the sky; the last slab is open to 2^63; a slab whose answer reaches the anonymous
limit of 50,000 rows is halved), every slab is asked for the members with ``random_index < T_k`` of their own stratum (an OR of five conditions), and the ``cap`` smallest ``random_index`` of each stratum are
kept.  The answer holds EVERY member below ``T_k``, so those are exactly the ``cap`` smallest of the stratum, whatever ``T_k`` was.  ``T_k = (M + 1) * min(1, 1.5 * cap / n_k)`` with ``M`` the largest
``random_index`` of ``gaia_source`` and ``n_k`` the members of the stratum, ESTIMATED from a pilot: 8 of the 64 slabs (every 8th) asked for the members with ``random_index < (M + 1) / 8``
(``n_k = 64 * rows_k``).  A stratum that still has fewer than ``cap`` rows (the estimate was low) gets its threshold doubled and only the new range ``[T_old, T_new)`` is asked, up to ``MAX_TOPUPS`` times;
a stratum with fewer members than the cap keeps all of them.

Failure rule (same as D1, PREREG section 2): a slab that fails after ``--tries`` is asked ONE more time in the same run; if it fails again it is recorded with the first-pass reason, the exit code is 1,
and nothing replaces it (a missing slab is a hole of 1/64 of the sky: the files are kept, the report says so).  Output (``DIR``): ``gaia_dr4_crf4.csv.gz`` (the collector's DR4 columns of
``gaia_dr3.fetch`` without the optional products, plus ``stratum``, ``phot_g_mean_mag_archive``, ``random_index`` and the CRF4 columns), ``slabs/*.csv.gz`` (resumable), ``strata.csv``,
``schema_gaia_crf4.json``, ``collection_state.json``, ``run_info.json``.  Nothing is fitted or decided here.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))

CRF_TABLE = "gaia_crf4"
ANON_ROW_LIMIT = 50_000  # the anonymous archive stops here without an error: an answer this long may be cut, so the slab is halved
OVERSHOOT = 1.5  # the threshold asks for 1.5 x the cap in expectation, so that the cap is reached with a safe margin
MAX_TOPUPS = 3
CAP = 20000  # evaluation-session decision: at most 20,000 per G stratum, about 100,000 rows in all
STRATA = ((None, 17.0), (17.0, 18.0), (18.0, 19.0), (19.0, 20.0), (20.0, 21.0))  # [lo, hi) of the archive G; ✗design choice (the QSO sample of Lindegren+2021 is mostly G > 17)
CRF_COLUMNS = ("in_crf4", "source_category", "in_crf3", "in_dr3_astrometric_selection", "found_in_catalogue")  # source_id_dr3 is the subject of a known issue: not read
EXTRA_SOURCE_COLUMNS = ("random_index",)  # a column of gaia_source (live columns record of 2026-12-03)
TRUE_FORMS = ("c.in_crf4 = 'true'", "c.in_crf4 = 'True'", "c.in_crf4 = 1", "c.in_crf4 = true")
N_SLABS = 64
PILOT_STEP = 8  # slabs 0, 8, 16 ... are the pilot
PILOT_FRACTION = 1.0 / 8.0  # of the random_index range
ID_SPAN = 12 * 4**12 * 2**35  # the identifier of a DR3 source is 2^35 x the level-12 HEALPix index (12 x 4^12 pixels); DR4 keeps the scheme (✗unverified: the last slab is open to 2^63 anyway)
ID_TOP = 2**63
SLAB_WIDTH = -(-ID_SPAN // N_SLABS)
SLAB_BUDGET_S = 420.0  # one slab query: the archive's own job limit was 456 s (HTTP 408, 2026-12-06)
SINGLE_BUDGET_S = 180.0  # MAX(random_index), counts, schema


def stratum_name(lo, hi) -> str:
    return f"G<{hi:g}" if lo is None else f"{lo:g}-{hi:g}"


def stratum_condition(lo, hi, column: str = "g.phot_g_mean_mag") -> str:
    parts = ([f"{column} >= {lo:g}"] if lo is not None else []) + ([f"{column} < {hi:g}"] if hi is not None else [])
    return " AND ".join(parts)


def slab_bounds(k: int) -> tuple[int, int]:
    """[lo, hi) of ``source_id`` of slab ``k``; the last slab is open to 2^63."""
    return k * SLAB_WIDTH, ((k + 1) * SLAB_WIDTH if k < N_SLABS - 1 else ID_TOP)


def slab_query(gs: str, crf: str, true_form: str, source_columns, id_lo: int, id_hi: int, ranges) -> str:
    """The members of one source_id range: for every stratum of ``ranges`` = [(stratum index, t_lo, t_hi)] those with ``t_lo <= random_index < t_hi``."""
    select = ",".join([f"g.{c}" for c in source_columns] + [f"c.{c}" for c in CRF_COLUMNS])
    groups = []
    for k, t_lo, t_hi in ranges:
        lo, hi = STRATA[k]
        low = f" AND g.random_index >= {int(t_lo)}" if t_lo else ""
        groups.append(f"({stratum_condition(lo, hi)}{low} AND g.random_index < {int(t_hi)})")
    return (f"SELECT {select} FROM {gs} AS g JOIN {crf} AS c ON c.source_id = g.source_id "
            f"WHERE {true_form} AND c.source_id >= {int(id_lo)} AND c.source_id < {int(id_hi)} AND ({' OR '.join(groups)})")


def first_threshold(max_random_index: int, n_members: float, cap: int) -> int:
    """T_k of the main pass: ``(M + 1) * min(1, OVERSHOOT * cap / n)``; ``n`` zero (no pilot row) asks for every member."""
    frac = 1.0 if not n_members else min(1.0, OVERSHOOT * cap / n_members)
    return int(max_random_index) + 1 if frac >= 1.0 else max(1, int(np.ceil((max_random_index + 1) * frac)))


def stratum_of(g) -> int:
    """Stratum index of an archive G (-1: none, e.g. G >= 21 or missing)."""
    if g is None or g != g:
        return -1
    for k, (lo, hi) in enumerate(STRATA):
        if (lo is None or g >= lo) and g < hi:
            return k
    return -1


def per_stratum(g_values) -> np.ndarray:
    """Number of values of ``g_values`` (archive G) in each stratum."""
    out = np.zeros(len(STRATA), int)
    for g in g_values:
        k = stratum_of(g)
        if k >= 0:
            out[k] += 1
    return out


def read_schema(gaia, rel) -> dict:
    """What the archive says about ``gaia_crf4``: ``present`` (rows in ``TAP_SCHEMA.columns``), the column names, and the tables of the schema whose names look like a quasar / reference-frame table
    (evidence for the report when the table is absent).  An archive that does not answer raises: that is not the same as an absent table."""
    table = gaia._table(rel, CRF_TABLE)
    cols = gaia._bounded(gaia._tap, SINGLE_BUDGET_S, f"SELECT column_name, datatype, arraysize FROM TAP_SCHEMA.columns WHERE table_name='{table}'")
    tabs = gaia._bounded(gaia._tap, SINGLE_BUDGET_S, f"SELECT table_name FROM TAP_SCHEMA.tables WHERE schema_name='{rel.tap_schema}'")
    names = [str(t) for t in tabs["table_name"]] if len(tabs) else []
    like = sorted(t for t in names if any(k in t.lower() for k in ("crf", "qso", "agn", "extragal")))
    return {"table": table, "present": bool(len(cols)), "columns": {str(r.column_name): str(r.datatype) for r in cols.itertuples()}, "tables_like_qso_crf": like, "n_tables_in_schema": len(names)}


def pick_true_form(gaia, crf: str, tries: int, wait: float):
    """(form, record): the first spelling of "member of Gaia-CRF4" that returns a row."""
    rec = {"tried": []}
    for form in TRUE_FORMS:
        q = f"SELECT TOP 1 c.source_id FROM {crf} AS c WHERE {form}"
        for attempt in range(1, tries + 1):
            try:
                df = gaia._bounded(gaia._tap, 3 * gaia.BASE_TAP_BUDGET_S, q)
                rec["tried"].append({"form": form, "rows": int(len(df)), "error": None})
                if len(df):
                    rec["used"] = form
                    return form, rec
                break  # an answer with no rows: this spelling selects nothing, try the next
            except Exception as exc:
                msg = f"{type(exc).__name__}: {exc}"[:200]
                # a syntax / type error of this spelling is final for it; an archive that is busy or down is retried
                busy = any(k in msg.lower() for k in ("429", "503", "timeout", "overload", "deadline", "queue"))
                if busy and attempt < tries:
                    time.sleep(wait)
                    continue
                rec["tried"].append({"form": form, "rows": None, "error": msg})
                break
    rec["used"] = None
    return None, rec


def scalar(gaia, query: str, tries: int, wait: float):
    """The one number ``n`` of a count / max query, or None after ``tries`` failed attempts."""
    for attempt in range(1, tries + 1):
        try:
            return int(gaia._bounded(gaia._tap, SINGLE_BUDGET_S, query)["n"].iloc[0])
        except Exception:
            if attempt < tries:
                time.sleep(wait)
    return None


def fetch_slab(run_query, id_lo: int, id_hi: int, depth: int = 0):
    """The rows of one source_id range: ``run_query(lo, hi)`` is the bounded TAP call; an answer that reaches the anonymous limit is refused and the range is halved (``depth`` <= 6)."""
    import pandas as pd

    df = run_query(id_lo, id_hi)
    if len(df) < ANON_ROW_LIMIT:
        return df
    if depth >= 6 or id_hi - id_lo < 2:
        raise RuntimeError(f"source_id range [{id_lo}, {id_hi}): {len(df)} rows, possibly cut at the anonymous limit")
    mid = (id_lo + id_hi) // 2
    return pd.concat([fetch_slab(run_query, id_lo, mid, depth + 1), fetch_slab(run_query, mid, id_hi, depth + 1)], ignore_index=True)


def run_pass(gaia, rel, form: str, label: str, slabs, ranges, tries: int, wait: float, out: Path, state: dict, second_pass: bool = False):
    """One pass over ``slabs``: the members of ``ranges`` in every slab.  Each slab is a resumable file ``slabs/<label>_s<k>.csv.gz``.  Returns (frames, failed slab numbers)."""
    import pandas as pd
    from collect_gaia_pair import _REQUESTS

    gs, crf = gaia._table(rel, rel.products["source"].table), gaia._table(rel, CRF_TABLE)
    source_columns = list(dict.fromkeys(list(rel.products["source"].columns) + list(EXTRA_SOURCE_COLUMNS)))
    (out / "slabs").mkdir(parents=True, exist_ok=True)
    frames, failed = [], []
    book = state["passes"].setdefault(label, {})
    for k in slabs:
        path = out / "slabs" / f"{label}_s{k:02d}.csv.gz"
        if path.exists():
            frames.append(pd.read_csv(path, low_memory=False))
            continue
        rec = {"attempts": 0, "ok": False, "rows": 0}
        if second_pass:
            first = book.get(str(k), {})
            rec["first_pass"] = {"attempts": first.get("attempts"), "reason": first.get("reason")}
        t0, n0 = time.monotonic(), _REQUESTS["n"]
        for attempt in range(1, tries + 1):
            rec["attempts"] = attempt
            try:
                id_lo, id_hi = slab_bounds(k)
                df = fetch_slab(lambda lo, hi: gaia._bounded(gaia._tap, SLAB_BUDGET_S, slab_query(gs, crf, form, source_columns, lo, hi, ranges)), id_lo, id_hi)
                gaia._check_epoch(rel, df)
                df.to_csv(path, index=False, compression="gzip")
                frames.append(df)
                rec.update(ok=True, rows=int(len(df)))
                break
            except Exception as exc:  # a failed attempt, not a stop
                rec["reason"] = f"{type(exc).__name__}: {exc}"[:300]
                print(f"[collect_dr4_crf4] {label} slab {k} attempt {attempt}/{tries}: {rec['reason']}", flush=True)
                if attempt < tries:
                    time.sleep(wait)
        rec["seconds"], rec["requests"] = round(time.monotonic() - t0, 1), _REQUESTS["n"] - n0
        book[str(k)] = rec
        if not rec["ok"]:
            failed.append(k)
        print(f"[collect_dr4_crf4] {label} slab {k}: {rec['rows']} rows, ok={rec['ok']}, {rec['seconds']} s", flush=True)
        (out / "collection_state.json").write_text(json.dumps(state, indent=1))
    return frames, failed


def with_failure_rule(gaia, rel, form, label, slabs, ranges, tries, wait, out, state):
    """``run_pass`` and, for the slabs that failed, ONE more pass in the same run.  Returns (frames, failed slabs)."""
    frames, failed = run_pass(gaia, rel, form, label, slabs, ranges, tries, wait, out, state)
    if failed:
        print(f"[collect_dr4_crf4] second pass over the failed {label} slabs {failed}", flush=True)
        state.setdefault("second_pass_of", {})[label] = list(failed)
        frames, failed = run_pass(gaia, rel, form, label, slabs, ranges, tries, wait, out, state, second_pass=True)
    return frames, failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cap", type=int, default=CAP, help="sources per G stratum")
    ap.add_argument("--tries", type=int, default=6)
    ap.add_argument("--wait", type=float, default=90.0)
    a = ap.parse_args(argv)

    os.environ["V2_CACHE"] = "0"  # a measurement never reads an earlier answer
    os.environ["V2_GAIA_RELEASE"] = "DR4"
    os.environ.pop("V2_GAIA_SOURCE", None)
    import pandas as pd
    import run_info as RI
    from collect_gaia_pair import count_requests

    t0 = RI.start()
    import gaia_dr3 as gaia

    count_requests()
    a.out.mkdir(parents=True, exist_ok=True)
    rel = gaia._release()
    state: dict = {"tool": "collect_dr4_crf4.py", "cap": a.cap, "n_slabs": N_SLABS, "passes": {}}
    status = "ok"

    def finish(code: int) -> int:
        (a.out / "collection_state.json").write_text(json.dumps(state, indent=1))
        RI.write(a.out, inputs=[], t0=t0, note="Gaia DR4 astrometry of Gaia-CRF4 quasars (D4 of PREREG_DR4_CRITERIA_2026-12-06), ESA archive only", status=status)
        return code

    try:
        schema = None
        for attempt in range(1, a.tries + 1):  # a busy archive is retried; an empty answer is final
            try:
                schema = read_schema(gaia, rel)
                break
            except Exception as exc:
                state["schema_error"] = f"{type(exc).__name__}: {exc}"[:300]
                print(f"[collect_dr4_crf4] schema attempt {attempt}/{a.tries}: {state['schema_error']}", flush=True)
                if attempt < a.tries:
                    time.sleep(a.wait)
        if schema is None:
            status = "failed"
            state["crf4_present"] = None
            return finish(1)
        (a.out / "schema_gaia_crf4.json").write_text(json.dumps(schema, indent=1))
        state["crf4_present"] = schema["present"]
        state["tables_like_qso_crf"] = schema["tables_like_qso_crf"]
        if not schema["present"]:
            print(f"[collect_dr4_crf4] {schema['table']} is not in the archive's schema; D4 is not taken (tables like it: {schema['tables_like_qso_crf']})")
            return finish(0)
        missing = [c for c in ("source_id", "in_crf4") if c not in schema["columns"]]
        if missing:
            state["crf4_present"] = False
            state["missing_columns"] = missing
            print(f"[collect_dr4_crf4] {schema['table']} lacks {missing}; D4 is not taken")
            return finish(0)
        gs, crf = gaia._table(rel, rel.products["source"].table), gaia._table(rel, CRF_TABLE)
        form, rec = pick_true_form(gaia, crf, a.tries, a.wait)
        state["true_form"] = rec
        if form is None:
            status = "failed"
            print("[collect_dr4_crf4] no spelling of the membership test returned a row", file=sys.stderr)
            return finish(1)
        m = scalar(gaia, f"SELECT MAX(random_index) AS n FROM {gs}", 3, a.wait)
        if m is None:
            status = "failed"
            print("[collect_dr4_crf4] the largest random_index of gaia_source could not be read", file=sys.stderr)
            return finish(1)
        state["max_random_index"] = m
        state["members_total"] = scalar(gaia, f"SELECT COUNT(*) AS n FROM {crf} AS c WHERE {form}", 2, a.wait)

        # 1. the pilot: every 8th slab, the members below (M + 1) / 8 of every stratum -> the members per stratum
        t_pilot = int(np.ceil((m + 1) * PILOT_FRACTION))
        pilot_slabs = list(range(0, N_SLABS, PILOT_STEP))
        frames, failed = with_failure_rule(gaia, rel, form, "pilot", pilot_slabs, [(k, 0, t_pilot) for k in range(len(STRATA))], a.tries, a.wait, a.out, state)
        if failed:  # without the pilot there is no threshold: the main pass is not started on a guess
            status = "failed"
            state["failed_slabs"] = {"pilot": list(failed)}
            return finish(1)
        pilot = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame({"phot_g_mean_mag": []})
        rows_k = per_stratum(pilot["phot_g_mean_mag"])
        scale = (N_SLABS / len(pilot_slabs)) / PILOT_FRACTION  # slabs not asked x the random_index range not asked
        n_est = rows_k * scale
        thresholds = [first_threshold(m, n_est[k], a.cap) for k in range(len(STRATA))]
        state["pilot"] = {"rows": [int(x) for x in rows_k], "members_est": [float(x) for x in n_est], "t_pilot": t_pilot}
        state["thresholds_first"] = list(thresholds)

        # 2. the main pass over all slabs, then the top-ups of the strata that came out short
        all_slabs = list(range(N_SLABS))
        frames, failed = with_failure_rule(gaia, rel, form, "main", all_slabs, [(k, 0, thresholds[k]) for k in range(len(STRATA))], a.tries, a.wait, a.out, state)
        failed_slabs = {"main": list(failed)} if failed else {}
        got = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        for r in range(1, MAX_TOPUPS + 1):
            have = per_stratum(got["phot_g_mean_mag"]) if len(got) else np.zeros(len(STRATA), int)
            short = [k for k in range(len(STRATA)) if have[k] < a.cap and thresholds[k] <= m]
            if not short or failed_slabs:
                break
            new = {k: min(2 * thresholds[k], m + 1) for k in short}
            print(f"[collect_dr4_crf4] top-up {r}: strata {short} have {[int(have[k]) for k in short]} rows < cap, thresholds {[thresholds[k] for k in short]} -> {[new[k] for k in short]}", flush=True)
            fr, fl = with_failure_rule(gaia, rel, form, f"topup{r}", all_slabs, [(k, thresholds[k], new[k]) for k in short], a.tries, a.wait, a.out, state)
            if fl:
                failed_slabs[f"topup{r}"] = list(fl)
            got = pd.concat([got] + fr, ignore_index=True)
            for k in short:
                thresholds[k] = new[k]
            state.setdefault("topups", []).append({"round": r, "strata": [stratum_name(*STRATA[k]) for k in short], "thresholds": [new[k] for k in short]})
        state["thresholds_final"] = list(thresholds)
        if failed_slabs:
            state["failed_slabs"] = failed_slabs
            status = "failed"
        have = per_stratum(got["phot_g_mean_mag"]) if len(got) else np.zeros(len(STRATA), int)
        short_left = [stratum_name(*STRATA[k]) for k in range(len(STRATA)) if have[k] < a.cap and thresholds[k] <= m]
        if short_left and not failed_slabs:  # the top-ups ran out while the stratum still has members above the threshold: the sample rule (the cap smallest labels) is not met
            state["short_strata"] = short_left
            status = "failed"
            print(f"[collect_dr4_crf4] strata {short_left} are below the cap after {MAX_TOPUPS} top-ups", file=sys.stderr)

        # 3. the cap smallest random_index of every stratum
        if len(got):
            got = got.drop_duplicates("source_id", keep="first").reset_index(drop=True)
            got["stratum"] = [stratum_of(g) for g in got["phot_g_mean_mag"]]
            got = got[got["stratum"] >= 0]
            rows, kept = [], []
            for k, (lo, hi) in enumerate(STRATA):
                s = got[got["stratum"] == k].sort_values("random_index", kind="stable")
                keep = s.head(a.cap)
                frac = thresholds[k] / (m + 1)
                rows.append({"stratum": stratum_name(lo, hi), "threshold": thresholds[k], "rows_below_threshold": int(len(s)), "rows_kept": int(len(keep)), "cap_reached": bool(len(keep) >= a.cap),
                             "complete_below_threshold": not failed_slabs, "members_est_pilot": float(n_est[k]), "members_est_main": float(len(s) / frac)})
                kept.append(keep)
            df = pd.concat(kept, ignore_index=True)
            df["stratum"] = [stratum_name(*STRATA[k]) for k in df["stratum"]]
            df["phot_g_mean_mag_archive"] = df["phot_g_mean_mag"]
            df = gaia._label_rows(df, rel, 0.0)
            df = gaia._dr4_finish(df)
            df.to_csv(a.out / "gaia_dr4_crf4.csv.gz", index=False, compression="gzip")
            pd.DataFrame(rows).to_csv(a.out / "strata.csv", index=False)
            state["rows"] = int(len(df))
            state["strata"] = rows
        else:
            status = "failed"
        return finish(0 if status == "ok" else 1)
    except Exception as exc:  # anything not foreseen is a failed collection, written down
        status = "failed"
        state["fatal"] = f"{type(exc).__name__}: {exc}"[:300]
        print(f"[collect_dr4_crf4] {state['fatal']}", file=sys.stderr)
        return finish(1)


if __name__ == "__main__":
    sys.exit(main())

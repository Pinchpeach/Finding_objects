#!/usr/bin/env python3
"""Supplement of D1 (``PREREG_DR4_CRITERIA_2026-12-06.md``, ADDENDUM 2): the Gaia DR4 variability summary (``gaiadr4.vari_summary``) for the candidate ids of the first D1 run.

    python collect_dr4_vari_supplement.py --first DIR --out DIR --ids-sha256 HEX [--tries 2] [--wait 60] [--max-minutes 270]

Why.  The first D1 run (run 47603245082) asked the product tables 2,000 ids per request with a budget of 80 s.  ``vari_summary`` needs about 0.07 s per id (26 s for 200 ids, 48 s for 500, 138 s for 2,000,
measured on arbitrary ids of one field), so every request timed out and the table is empty for ALL rows (``gaia_vari_summary_query_status`` = ``error:TimeoutError``); the other products, the candidates, the matches
and the ``SELECT *`` file are complete.  The evaluation session decided (2026-12-06) NOT to run D1 again -- two D1 snapshots would make the choice between them a post-hoc one -- but to fill the hole: this tool
asks ``vari_summary`` ONLY, for the very ids the first run attached its products to, and merges the answer into the first run's tables BY ``source_id``.

What it does.
  1. reads ``DIR/candidates.csv.gz`` and ``DIR/gaia_dr4_trd.csv.gz`` of the first run (``DIR`` = the unpacked ``d1.tar.gz``); the sorted decimal ``source_id`` list of the candidates (one per line, a final newline)
     must have the SHA-256 given by ``--ids-sha256`` -- locked in the pre-registration and in the workflow -- else nothing is asked (exit 2);
  2. asks the ids 500 per request, 400 s per request (``collect_dr4_truth_features.PRODUCT_REQUEST``); a request that fails after ``--tries`` is asked once more IN THIS RUN in pieces of 200 ids, 440 s per request
     (``RETRY_REQUEST``), ``--tries`` attempts per piece; a piece that fails again is recorded with its ids and NOT replaced (the ids keep a status ``error:<exception>``); no new request is started after ``--max-minutes``;
  3. writes ``vari_summary_supplement.csv.gz`` (the rows the archive returned: ``source_id`` + the product's columns under the collector's names), ``candidates_with_vari.csv.gz`` and
     ``gaia_dr4_trd_with_vari.csv.gz`` (the first run's tables with the variability columns and ``gaia_vari_summary_query_status`` filled in by ``source_id``; same rows, same row order, same column order),
     ``supplement_state.json`` and ``run_info.json``.  The first run's files are only read: nothing is overwritten and nothing is copied.
A source that the archive does not list in ``vari_summary`` has empty variability columns and status ``ok`` -- exactly what ``gaia_dr3._merge_optional`` does for a product table that answered.
Exit code 1 when an id is still without an answer; 0 otherwise.  Nothing is fitted or decided here.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))

PRODUCT = "vari_summary"


def ids_sha256(ids) -> str:
    """SHA-256 of the sorted decimal ids, one per line, with a final newline (the lock of the pre-registration)."""
    return hashlib.sha256(("\n".join(str(int(i)) for i in sorted(set(int(i) for i in ids))) + "\n").encode()).hexdigest()


def _ask(gaia, query: str, budget: float, tries: int, wait: float, deadline: float):
    """One request, ``tries`` attempts; returns (frame or None, reason or None, attempts, seconds)."""
    t0, reason = time.monotonic(), None
    for attempt in range(1, tries + 1):
        if time.monotonic() > deadline:
            return None, "run deadline passed before the request", attempt - 1, round(time.monotonic() - t0, 1)
        try:
            return gaia._bounded(gaia._tap, budget, query), None, attempt, round(time.monotonic() - t0, 1)
        except Exception as exc:  # a failed attempt, not a stop
            reason = f"{type(exc).__name__}: {exc}"[:300]
            print(f"[vari_supplement] attempt {attempt}/{tries}: {reason}", flush=True)
            if attempt < tries:
                time.sleep(wait)
    return None, reason, tries, round(time.monotonic() - t0, 1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--first", type=Path, required=True, help="the unpacked d1.tar.gz of the first D1 run (read only)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ids-sha256", required=True, help="SHA-256 of the sorted candidate source_id list (locked in the pre-registration)")
    ap.add_argument("--tries", type=int, default=2)
    ap.add_argument("--wait", type=float, default=60.0)
    ap.add_argument("--max-minutes", type=float, default=270.0)
    a = ap.parse_args(argv)

    os.environ["V2_CACHE"] = "0"
    os.environ["V2_GAIA_RELEASE"] = "DR4"
    os.environ.pop("V2_GAIA_SOURCE", None)
    import pandas as pd
    import run_info as RI
    import gaia_dr3 as gaia
    from collect_gaia_pair import count_requests
    import collect_dr4_truth_features as D1

    t0 = RI.start()
    count_requests()
    a.out.mkdir(parents=True, exist_ok=True)
    cand_path, trd_path = a.first / "candidates.csv.gz", a.first / "gaia_dr4_trd.csv.gz"
    state: dict = {"tool": "collect_dr4_vari_supplement.py", "first_dir": str(a.first), "ids_sha256_locked": a.ids_sha256, "chunks": {}}
    cand = pd.read_csv(cand_path, float_precision="round_trip")  # the exact doubles of the first run's text: the columns that are not touched come back as they were written
    ids = sorted(set(int(i) for i in pd.to_numeric(cand["source_id"], errors="coerce").dropna()))
    state.update(ids=len(ids), ids_sha256=ids_sha256(ids), candidate_rows=int(len(cand)))
    if state["ids_sha256"] != a.ids_sha256:
        state["status"] = "refused: the candidate id list is not the locked one"
        (a.out / "supplement_state.json").write_text(json.dumps(state, indent=1))
        RI.write(a.out, inputs=[cand_path], t0=t0, note="Gaia DR4 vari_summary supplement of D1 (refused: id list differs from the lock)", status="failed")
        print("[vari_supplement] " + state["status"], file=sys.stderr)
        return 2

    rel = gaia._release()
    prod = rel.products[PRODUCT]
    table = gaia._table(rel, prod.table)
    renames = dict(prod.rename or ())
    out_cols = [renames.get(c, c) for c in prod.columns]
    select = "source_id," + ",".join(f"{c} AS {renames[c]}" if c in renames else c for c in prod.columns)
    cond = f" AND {prod.where}" if prod.where else ""
    first_n, first_budget = D1.PRODUCT_REQUEST[PRODUCT]
    second_n, second_budget = D1.RETRY_REQUEST
    deadline = time.monotonic() + a.max_minutes * 60.0
    state.update(first_pass={"ids_per_request": first_n, "seconds_per_request": first_budget}, second_pass={"ids_per_request": second_n, "seconds_per_request": second_budget}, tries=a.tries)

    def query(chunk):
        return f"SELECT {select} FROM {table} WHERE source_id IN ({','.join(str(i) for i in chunk)}){cond}"

    pieces, failed = [], {}  # failed: source_id -> reason
    for k, start in enumerate(range(0, len(ids), first_n)):
        chunk = ids[start : start + first_n]
        df, reason, attempts, seconds = _ask(gaia, query(chunk), first_budget, a.tries, a.wait, deadline)
        rec = {"ids": len(chunk), "ok": df is not None, "attempts": attempts, "seconds": seconds, "rows": 0 if df is None else int(len(df)), "reason": reason}
        if df is not None:
            pieces.append(df)
        else:  # the one more pass of this run: the same ids in smaller requests
            rec["first_pass"] = {"attempts": attempts, "seconds": seconds, "reason": reason}
            rec.update(second_pass=[], ok=True)
            for j, s2 in enumerate(range(0, len(chunk), second_n)):
                sub = chunk[s2 : s2 + second_n]
                df2, reason2, attempts2, seconds2 = _ask(gaia, query(sub), second_budget, a.tries, a.wait, deadline)
                rec["second_pass"].append({"piece": j, "ids": len(sub), "ok": df2 is not None, "attempts": attempts2, "seconds": seconds2, "rows": 0 if df2 is None else int(len(df2)), "reason": reason2})
                if df2 is not None:
                    pieces.append(df2)
                    rec["rows"] += int(len(df2))
                else:
                    rec["ok"] = False
                    for i in sub:
                        failed[i] = reason2 or "failed"
        state["chunks"][str(k)] = rec
        (a.out / "supplement_state.json").write_text(json.dumps(state, indent=1))

    sup = pd.concat(pieces, ignore_index=True, sort=False) if pieces else pd.DataFrame(columns=["source_id", *out_cols])
    sup["source_id"] = pd.to_numeric(sup["source_id"], errors="coerce").astype("Int64")
    sup = sup.drop_duplicates("source_id").reset_index(drop=True)
    for c in out_cols:
        if c not in sup.columns:
            sup[c] = pd.NA
    sup[["source_id", *out_cols]].to_csv(a.out / "vari_summary_supplement.csv.gz", index=False, compression="gzip")

    status_col = prod.status_column
    status_of = {i: ("error:" + failed[i].split(":")[0]) for i in failed}

    def merge_into(first_df):
        order = list(first_df.columns)
        base = first_df.drop(columns=[c for c in [*out_cols, status_col] if c in first_df.columns]).copy()
        base["source_id"] = pd.to_numeric(base["source_id"], errors="coerce").astype("Int64")
        n = len(base)
        merged = base.merge(sup[["source_id", *out_cols]], on="source_id", how="left")
        assert len(merged) == n, "the merge changed the number of rows"
        merged[status_col] = [status_of.get(int(i), "ok") if pd.notna(i) else "missing_source_id" for i in merged["source_id"]]
        return merged[[c for c in order if c in merged.columns] + [c for c in merged.columns if c not in order]]

    merged_cand = merge_into(cand)
    merged_cand.to_csv(a.out / "candidates_with_vari.csv.gz", index=False, compression="gzip")
    trd = pd.read_csv(trd_path, float_precision="round_trip")
    merged_trd = merge_into(trd)
    merged_trd.to_csv(a.out / "gaia_dr4_trd_with_vari.csv.gz", index=False, compression="gzip")
    state.update(
        supplement_rows=int(len(sup)),
        failed_ids=len(failed),
        failed_reasons=sorted(set(failed.values())),
        candidates_status=merged_cand[status_col].value_counts().to_dict(),
        matched_rows=int(len(merged_trd)),
        matched_status=merged_trd[status_col].value_counts().to_dict(),
        first_run_status_was=sorted(set(cand[status_col].astype(str))) if status_col in cand.columns else None,
    )
    status = "ok" if not failed else "failed"
    state["status"] = status
    (a.out / "supplement_state.json").write_text(json.dumps(state, indent=1))
    RI.write(a.out, inputs=[cand_path, trd_path], t0=t0, note="Gaia DR4 vari_summary supplement of D1 (PREREG_DR4_CRITERIA_2026-12-06 ADDENDUM 2), ESA archive only", status=status)
    print(f"[vari_supplement] {len(ids)} ids, {len(sup)} rows in {PRODUCT}, ids without an answer {len(failed)}, status {status}")
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())

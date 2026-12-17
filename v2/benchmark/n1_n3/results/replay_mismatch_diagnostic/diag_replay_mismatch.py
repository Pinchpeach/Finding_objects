"""Diagnostic only (not part of the measurement): which objects does the call-site replay not reproduce, and in what?

Runs the same offline pipeline per cone through the tool's own functions, replays, and prints for every object whose replay does not match the stored output the differing
fields (replay vs stored).  Reads only name/ra/dec of the cone list.  Run under `unshare -n`.
"""

from __future__ import annotations

import json
import shutil
import sys
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

V2 = Path(__file__).resolve().parents[4]  # v2/ (the copy that was run had the absolute path of the checkout here)
sys.path.insert(0, str(V2 / "benchmark" / "n1_n3"))
sys.path.insert(0, str(V2 / "benchmark"))
import n1n3_measure as M  # noqa: E402
import n1n3_replay as R  # noqa: E402

PAIRS = [("replay_subclass_code", "subclass_code"), ("replay_subclass_tags", "subclass_tags"), ("replay_subclass_rule", "subclass_rule"),
         ("replay_phenomenon_class", "phenomenon_class"), ("replay_phenomenon_status", "phenomenon_status"), ("replay_physical_status", "physical_status")]  # fmt: skip


def one(job):
    name, raw_root, scratch, ra, dec, radius = job
    work = Path(scratch) / name
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    cap = work / "cap.jsonl"
    wb = work / "B"
    try:
        M.run_pipeline(V2, M.find_raw_dir(Path(raw_root) / name), ra, dec, radius, wb, cap)
        fin = M.read_final_str(wb)
        axis = pd.read_csv(wb / "classified_objects.csv", usecols=lambda c: c == "object_id" or c in R.AXIS_COLUMNS, dtype={"object_id": str}, low_memory=False)
        rows = R.prepare_rows(M.read_classifier_rows(wb, V2), {r["object_id"]: r for r in axis.to_dict("records")})
        stored = {r["object_id"]: r for r in fin[[c for c in ("object_id", "subclass_code", "subclass_tags", "subclass_rule", "phenomenon_class", "phenomenon_status", "physical_status", "primary_class") if c in fin]].to_dict("records")}
        rep = R.Replayer(V2)
        out = []
        for row in rows:
            oid = row.get("object_id")
            res = rep.replay(row)
            if not R.compare_with_stored(res, stored.get(oid, {})):
                diff = {a: (res[a], stored.get(oid, {}).get(b)) for a, b in PAIRS if str(res[a] if res[a] == res[a] else "") != str(stored.get(oid, {}).get(b) if stored.get(oid, {}).get(b) == stored.get(oid, {}).get(b) else "")}
                out.append(dict(cone=name, object_id=oid, diff={k: [str(x) for x in v] for k, v in diff.items()},
                                stored_primary=stored.get(oid, {}).get("primary_class"), n_objects_in_cone=len(rows)))
        return name, out, None
    except Exception as e:  # noqa: BLE001
        return name, [], repr(e)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raw_root, regions, radius, scratch, outp = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4], sys.argv[5]
    t = pd.read_csv(regions, usecols=lambda c: c in ("name", "ra", "dec"))
    jobs = [(r.name, raw_root, scratch, float(r.ra), float(r.dec), radius) for r in t.itertuples()]
    allout, errs = [], []
    with Pool(3) as p:
        for name, out, err in p.imap_unordered(one, jobs):
            allout.extend(out)
            if err:
                errs.append((name, err))
    Path(outp).write_text(json.dumps(dict(mismatches=allout, errors=errs), indent=1, ensure_ascii=False))
    print(len(allout), "mismatching objects;", len(errs), "errors")
    for o in allout:
        print(o["cone"], o["object_id"], o["stored_primary"], o["diff"])

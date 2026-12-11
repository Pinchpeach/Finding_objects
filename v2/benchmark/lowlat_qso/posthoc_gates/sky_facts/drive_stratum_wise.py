"""Scratch driver: stream the 200 ``objects_blind.csv.gz`` blobs of ``origin/validation-data`` (GitHub blob API; read only, nothing stored) through
``field_stratum_wise.stratum_counts_from_bytes`` and write ``per_field_stratum_wise.csv`` and ``stratum_wise_summary.csv``.  No astronomy service is contacted.
Set OUT (a folder outside the repository checkout) before running; the committed tables were made with the session's scratch folder."""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/stratum_wise_out")
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import field_stratum_wise as SW  # noqa: E402
import pandas as pd  # noqa: E402

tree = subprocess.run(["git", "-C", str(Path(__file__).resolve().parents[5]), "ls-tree", "-r", "origin/validation-data", "--", "v2/benchmark/independent_fields"],
                      capture_output=True, text=True, check=True).stdout
items = sorted((line.split("\t")[1].split("/")[3], line.split("\t")[0].split()[2]) for line in tree.splitlines() if line.endswith("/objects_blind.csv.gz"))
rows, errs, t0 = [], [], time.time()
for k, (field, oid) in enumerate(items):
    for attempt in range(3):
        try:
            r = subprocess.run(["gh", "api", f"repos/Pinchpeach/Finding_objects/git/blobs/{oid}", "-H", "Accept: application/vnd.github.raw"], capture_output=True, timeout=240)
            if r.returncode != 0 or not r.stdout:
                raise RuntimeError(r.stderr[:200])
            rows.append(SW.stratum_counts_from_bytes(r.stdout, field))
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                errs.append({"field": field, "error": repr(e)[:300]})
            time.sleep(2)
    if (k + 1) % 20 == 0:
        print(k + 1, round(time.time() - t0), "s", len(errs), "err", flush=True)
df = pd.DataFrame(rows, columns=SW.FIELDS)
df.to_csv(OUT / "per_field_stratum_wise.csv", index=False)
summary = df.drop(columns=["field"]).sum().astype("int64").rename("total").reset_index().rename(columns={"index": "quantity"})
summary.insert(0, "n_fields", len(df))
summary.to_csv(OUT / "stratum_wise_summary.csv", index=False)
json.dump(errs, open(OUT / "per_field_stratum_wise_errors.json", "w"))
print("finished", len(rows), len(errs), round(time.time() - t0), "s", flush=True)

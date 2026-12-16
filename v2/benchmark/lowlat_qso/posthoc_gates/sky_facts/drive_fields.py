"""Scratch only: stream every stored field table from validation-data (GitHub blob API, read only), reduce it to one row of counts, keep nothing else."""
import subprocess, sys, time, json, csv, traceback
sys.dont_write_bytecode = True
sys.path.insert(0, "/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/sky")
import field_facts as FF
SC = "/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/sky"
tree = subprocess.run(["git", "-C", "/home/user/Finding_objects", "ls-tree", "-r", "origin/validation-data", "--", "v2/benchmark/independent_fields"], capture_output=True, text=True, check=True).stdout
items = []
for line in tree.splitlines():
    meta, path = line.split("\t")
    oid = meta.split()[2]
    if path.endswith("/objects_blind.csv.gz"):
        items.append((path.split("/")[3], oid))
items.sort()
print(len(items), "fields", flush=True)
rows, errs = [], []
t0 = time.time()
for k, (field, oid) in enumerate(items):
    for attempt in range(3):
        try:
            r = subprocess.run(["gh", "api", f"repos/Pinchpeach/Finding_objects/git/blobs/{oid}", "-H", "Accept: application/vnd.github.raw"], capture_output=True, timeout=240)
            if r.returncode != 0 or not r.stdout:
                raise RuntimeError(r.stderr[:200])
            rows.append(FF.facts(r.stdout, field))
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                errs.append({"field": field, "oid": oid, "error": repr(e)[:300]})
            time.sleep(2)
    if (k + 1) % 20 == 0:
        print(k + 1, "done", round(time.time() - t0), "s", len(errs), "errors", flush=True)
import pandas as pd
pd.DataFrame(rows).to_csv(f"{SC}/per_field_facts.csv", index=False)
json.dump(errs, open(f"{SC}/per_field_errors.json", "w"))
print("finished", len(rows), "rows", len(errs), "errors", round(time.time() - t0), "s", flush=True)

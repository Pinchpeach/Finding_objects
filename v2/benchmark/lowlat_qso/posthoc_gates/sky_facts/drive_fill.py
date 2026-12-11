import subprocess, sys, time, json
sys.dont_write_bytecode = True
SC = "/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/sky"
sys.path.insert(0, SC)
import field_fill as FL
tree = subprocess.run(["git", "-C", "/home/user/Finding_objects", "ls-tree", "-r", "origin/validation-data", "--", "v2/benchmark/independent_fields"], capture_output=True, text=True, check=True).stdout
items = sorted((l.split("\t")[1].split("/")[3], l.split("\t")[0].split()[2]) for l in tree.splitlines() if l.endswith("/objects_blind.csv.gz"))
rows, errs, t0 = [], [], time.time()
for k, (field, oid) in enumerate(items):
    for attempt in range(3):
        try:
            r = subprocess.run(["gh", "api", f"repos/Pinchpeach/Finding_objects/git/blobs/{oid}", "-H", "Accept: application/vnd.github.raw"], capture_output=True, timeout=240)
            if r.returncode != 0 or not r.stdout:
                raise RuntimeError(r.stderr[:200])
            rows.append(FL.fill_facts(r.stdout, field)); break
        except Exception as e:  # noqa: BLE001
            if attempt == 2: errs.append({"field": field, "error": repr(e)[:300]})
            time.sleep(2)
    if (k + 1) % 20 == 0: print(k + 1, round(time.time() - t0), "s", len(errs), "err", flush=True)
import pandas as pd
pd.DataFrame(rows).to_csv(f"{SC}/per_field_fill.csv", index=False)
json.dump(errs, open(f"{SC}/per_field_fill_errors.json", "w"))
print("finished", len(rows), len(errs), round(time.time() - t0), "s", flush=True)

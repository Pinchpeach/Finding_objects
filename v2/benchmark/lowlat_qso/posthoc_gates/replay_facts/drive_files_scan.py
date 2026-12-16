"""Scratch driver: for each of the 200 fields of ``origin/validation-data`` stream the five stored files through ``field_files_scan.scan_bytes`` (GitHub blob
API, read only, nothing stored) and ask the GitHub commits API for the date of the last commit that touched each of the five files.  Also writes the
file names found directly in the field folders (``field_dir_files.csv``) and the commit of ``validation-data`` the blobs were read from
(``source.json``, with the head the commits API reported) and every column name of each file kind with the number of fields that have it (``columns_by_kind.csv``).  No astronomy service is contacted.
Usage: drive_files_scan.py OUT_DIR [SET]  (OUT_DIR: a folder outside the checkout; SET: ``independent_fields`` (default) or ``independent_fields_b``)."""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/replay_facts_out")
SET = sys.argv[2] if len(sys.argv) > 2 else "independent_fields"
if SET not in ("independent_fields", "independent_fields_b"):
    raise SystemExit(f"unknown field set {SET!r}")
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import field_files_scan as FS  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
tree = subprocess.run(["git", "-C", str(REPO), "ls-tree", "-r", "origin/validation-data", "--", f"v2/benchmark/{SET}"], capture_output=True, text=True, check=True).stdout
blobs = {}
dir_files = {}  # file name directly inside a field folder -> number of fields that have it
for line in tree.splitlines():
    meta, path = line.split("\t")
    parts = path.split("/")
    if len(parts) == 5:
        dir_files[parts[4]] = dir_files.get(parts[4], 0) + 1
    if len(parts) == 5 and parts[4] in FS.FILE_OF.values():
        blobs[(parts[3], parts[4][: -len(".csv.gz")])] = meta.split()[2]
fields = sorted({f for f, _ in blobs})
pd.DataFrame(sorted(dir_files.items()), columns=["file_name", "n_fields"]).to_csv(OUT / "field_dir_files.csv", index=False)


def gh(args, timeout=240):
    for attempt in range(3):
        r = subprocess.run(["gh", "api", *args], capture_output=True, timeout=timeout)
        if r.returncode == 0 and r.stdout:
            return r.stdout
        time.sleep(2)
    raise RuntimeError(r.stderr[:200])


def one(item):
    field, kind = item
    if (field, kind) not in blobs:
        return FS.absent_row(kind, field), None
    raw = gh([f"repos/Pinchpeach/Finding_objects/git/blobs/{blobs[(field, kind)]}", "-H", "Accept: application/vnd.github.raw"])
    return FS.scan_bytes(raw, kind, field), FS.header_columns(raw)


def date_of(item):
    field, kind = item
    path = f"v2/benchmark/{SET}/{field}/{kind}.csv.gz"
    out = gh(["-X", "GET", "repos/Pinchpeach/Finding_objects/commits", "-f", "sha=validation-data", "-f", f"path={path}", "-f", "per_page=1", "--jq", ".[0].commit.committer.date"], timeout=60)
    return {"field": field, "kind": kind, "last_commit_utc": out.decode().strip()}


t0 = time.time()
items = [(f, k) for f in fields for k in FS.KINDS]
errs = []
rows = []
headers = {}
with ThreadPoolExecutor(max_workers=4) as ex:
    for i, (res, cols) in enumerate(ex.map(one, items)):
        rows.append(res)
        if cols is not None:
            headers[(res["field"], res["kind"])] = cols
        if (i + 1) % 100 == 0:
            print("scan", i + 1, "of", len(items), round(time.time() - t0), "s", flush=True)
table = pd.DataFrame(rows)
table.to_csv(OUT / "per_field_files.csv", index=False)
FS.column_inventory(headers).to_csv(OUT / "columns_by_kind.csv", index=False)
date_items = [(f, k) for f in fields for k in FS.KINDS if (f, k) in blobs]
dates = []
with ThreadPoolExecutor(max_workers=4) as ex:
    for i, res in enumerate(ex.map(date_of, date_items)):
        dates.append(res)
        if (i + 1) % 100 == 0:
            print("dates", i + 1, "of", len(date_items), round(time.time() - t0), "s", flush=True)
dates = pd.DataFrame(dates)
dates.to_csv(OUT / "per_field_file_commit_dates.csv", index=False)
FS.summarize(table).to_csv(OUT / "file_summary.csv", index=False)
FS.by_commit_date(table, dates).to_csv(OUT / "flags_by_commit_date.csv", index=False)
local = subprocess.run(["git", "-C", str(REPO), "rev-parse", "origin/validation-data"], capture_output=True, text=True, check=True).stdout.strip()
remote = gh(["repos/Pinchpeach/Finding_objects/branches/validation-data", "--jq", ".commit.sha"], timeout=60).decode().strip()
(OUT / "source.json").write_text(json.dumps({"blobs_read_from_commit": local, "commits_api_head": remote, "same": local == remote, "field_set": SET, "n_fields": len(fields)}, indent=1) + "\n")
print("finished", len(fields), "fields", len(table), "rows", round(time.time() - t0), "s", "snapshot same" if local == remote else "SNAPSHOT DIFFERS", flush=True)

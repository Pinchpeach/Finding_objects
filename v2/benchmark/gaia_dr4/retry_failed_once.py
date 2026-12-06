#!/usr/bin/env python3
"""The failure rule of the DR4 criteria collection for cones (``PREREG_DR4_CRITERIA_2026-12-06.md`` section 2), as three small steps the workflow runs around ``collect_gaia_pair.py``:

    retry_failed_once.py failed --dir DIR --names a,b,c      # prints the names (comma list) that are not complete in DIR/collection_state.json
    retry_failed_once.py merge  --dir DIR --retry-dir DIR2   # puts the retried cones of DIR2 into DIR and records the first-pass answer
    retry_failed_once.py check  --dir DIR --names a,b,c      # exit code 1 if a cone is still incomplete (the job fails AFTER the files are packed)

A cone is *complete* when every release it was asked for (``DR3``/``DR4`` records of ``collect_gaia_pair``) has ``ok`` true.  A cone that is missing from the state counts as failed (the collector may have
stopped before it).  The evaluation session fixed the rule before the collection: a failed cone is asked ONE more time in the same run; when it fails again it is reported with its stratum and is NOT replaced
by another cone (a replacement would correlate the sample with density, as the first ``ruwe_cal`` set of the paired comparison did).  Nothing here reads or judges a value.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path


def load_state(directory: Path) -> dict:
    path = directory / "collection_state.json"
    return json.loads(path.read_text()) if path.exists() else {"regions": {}}


def region_complete(entry: dict) -> bool:
    recs = [v for k, v in entry.items() if k in ("DR3", "DR4") and isinstance(v, dict)]
    return bool(recs) and all(r.get("ok") for r in recs)


def failed_names(state: dict, names: list[str]) -> list[str]:
    regions = state.get("regions", {})
    return [n for n in names if n not in regions or not region_complete(regions[n])]


def merge_retry(directory: Path, retry_dir: Path) -> list[str]:
    """Replace the cones of ``retry_dir`` in ``directory`` (files and state entry); the first-pass answer stays in the entry as ``first_pass``.  Returns the merged names."""
    state, retry = load_state(directory), load_state(retry_dir)
    merged = []
    for name, entry in retry.get("regions", {}).items():
        old = state.setdefault("regions", {}).get(name)
        entry["retried"] = True
        entry["first_pass"] = {rel: {k: v.get(k) for k in ("attempts", "ok", "reason", "rows")} for rel, v in (old or {}).items() if rel in ("DR3", "DR4") and isinstance(v, dict)}
        target, source = directory / name, retry_dir / name
        if target.resolve().parent != directory.resolve() or source.resolve().parent != retry_dir.resolve():
            raise ValueError(f"not a plain cone directory name: {name!r}")
        if target.exists():
            shutil.rmtree(target)
        if source.exists():
            shutil.copytree(source, target)
        state["regions"][name] = entry
        merged.append(name)
    state["second_pass_of"] = merged
    (directory / "collection_state.json").write_text(json.dumps(state, indent=1))
    return merged


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["failed", "merge", "check"])
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--retry-dir", type=Path)
    ap.add_argument("--names", default="")
    a = ap.parse_args(argv)
    names = [x for x in a.names.replace(",", " ").split() if x]
    if a.step == "failed":
        print(",".join(failed_names(load_state(a.dir), names)))
        return 0
    if a.step == "merge":
        if a.retry_dir is None:
            ap.error("merge needs --retry-dir")
        print("merged", ",".join(merge_retry(a.dir, a.retry_dir)))
        return 0
    left = failed_names(load_state(a.dir), names)
    if left:
        print("still incomplete after the second pass (not replaced):", ",".join(left), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

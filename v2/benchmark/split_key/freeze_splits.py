#!/usr/bin/env python3
"""Write, extend and verify ``split_frozen.csv`` (2.62.15, task "서"; ``frozen_split.py`` explains the rule).

    python freeze_splits.py --write                 # first freeze: the split every object of the committed truth tables has under the OLD rule (SHA-256(salt + benchmark_id))
    python freeze_splits.py --append                # pin objects that are not in the file yet (new rows): their split under the stable-key rule; existing entries are never changed
    python freeze_splits.py --verify --out DIR      # 0-move proof: the split of every object of the committed truth tables under the lookup against the old rule, per table and split

``--write`` refuses to overwrite an existing file; ``--append`` only adds.  The file has the columns ``table, key, split, benchmark_id_at_freeze`` (the last one is an audit trail: the
row-number id the object had when it was frozen; it is never used for the lookup), sorted by table and key so that the file does not depend on the order of the truth rows.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import frozen_split as FS  # noqa: E402
import run_info as RI  # noqa: E402


def old_rule(truth: pd.DataFrame, salt: str) -> pd.Series:
    """The split every consumer used before 2.62.15: ``hash_split(salt + benchmark_id)``."""
    return truth.benchmark_id.astype(str).map(lambda b: FS.hash_split(salt + b))


def read(table: str) -> pd.DataFrame:
    rel, salt, key = FS.TABLES[table]
    t = pd.read_csv(FS.V2 / rel, low_memory=False)
    assert t.benchmark_id.is_unique, f"{table}: benchmark_id is not unique"
    t["_key"] = FS.key_strings(t[key])
    if t["_key"].duplicated().any():
        raise SystemExit(f"{table}: the stable key {key} is not unique; choose another key before freezing")
    return t


def build() -> pd.DataFrame:
    rows = []
    for table, (_, salt, _) in FS.TABLES.items():
        t = read(table)
        rows.append(pd.DataFrame(dict(table=table, key=t["_key"], split=old_rule(t, salt), benchmark_id_at_freeze=t.benchmark_id.astype(str))))
    return pd.concat(rows).sort_values(["table", "key"], kind="mergesort").reset_index(drop=True)


def append() -> pd.DataFrame:
    """Pin the objects that are not in the file yet.  Their split is the stable-key rule (``hash_split(salt + key)``), the same value ``assign`` gives them without the entry."""
    have = pd.read_csv(FS.FROZEN, dtype=str, keep_default_na=False)
    known = {(a, b) for a, b in zip(have.table, have.key)}
    add = []
    for table, (_, salt, _) in FS.TABLES.items():
        t = read(table)
        new = t[[(table, k) not in known for k in t["_key"]]]
        if len(new):
            add.append(pd.DataFrame(dict(table=table, key=new["_key"], split=[FS.hash_split(salt + k) for k in new["_key"]], benchmark_id_at_freeze=new.benchmark_id.astype(str))))
    if not add:
        return have
    return pd.concat([have, *add]).sort_values(["table", "key"], kind="mergesort").reset_index(drop=True)


def verify() -> pd.DataFrame:
    rows = []
    for table, (rel, salt, key) in FS.TABLES.items():
        t = read(table)
        new = FS.assign(t, table)
        old = old_rule(t, salt)
        moved = new != old
        known = [k in FS.frozen().get(table, {}) for k in t["_key"]]
        row = dict(table=table, file=rel, rows=len(t), stable_key=key, in_frozen_file=int(sum(known)), not_in_frozen_file=int(len(t) - sum(known)), objects_that_move_vs_old_rule=int(moved.sum()))
        for s in FS.NAMES:
            row[f"{s}_old"], row[f"{s}_frozen"] = int((old == s).sum()), int((new == s).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--append", action="store_true")
    g.add_argument("--verify", action="store_true")
    ap.add_argument("--out", type=Path, default=None, help="with --verify: the folder of the proof table (frozen_vs_old_rule.csv)")
    a = ap.parse_args()
    if a.write:
        if FS.FROZEN.exists():
            raise SystemExit(f"{FS.FROZEN} exists: the freeze is written once; use --append to pin new objects")
        build().to_csv(FS.FROZEN, index=False)
        print(f"wrote {FS.FROZEN}")
    elif a.append:
        t = append()
        t.to_csv(FS.FROZEN, index=False)
        print(f"{FS.FROZEN}: {len(t)} entries")
    else:
        if a.out is None:
            raise SystemExit("--verify needs --out DIR")
        t0 = RI.start()
        a.out.mkdir(parents=True, exist_ok=True)
        v = verify()
        v.to_csv(a.out / "frozen_vs_old_rule.csv", index=False)
        with pd.option_context("display.width", 250, "display.max_columns", 30):
            print(v.to_string(index=False))
        RI.write_args(a, ())
        if int(v.objects_that_move_vs_old_rule.sum()):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

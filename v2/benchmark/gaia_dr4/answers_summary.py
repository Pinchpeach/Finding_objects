#!/usr/bin/env python3
"""The short text the ``store`` step writes beside the raw files of a DR4 criteria part (``ANSWERS.txt``): what each collector's state file says about rows, failures and retries.  It reads state files only, never a value.

    answers_summary.py --dir /tmp/crit            # every <part>.collection_state.json / supplement_state.json / resume_prev_state.json in DIR, plus the timeout note and the resume list of d4

It used to be a heredoc of the workflow and failed on a D4 state (``KeyError: 'batches'`` for a cut run; ``AttributeError: 'list' object has no attribute 'items'`` for a FINISHED one, because the collector keeps ``state["strata"]`` as a
list of rows), and a failing printer stopped the ``store`` step before the commit, so the raw files were not stored (found 2026-12-06 by the review session).  Now: one function per state shape, each file in its own ``try`` (a file that
cannot be summarized is named, the others are still printed), a state of an unknown shape is printed by its keys, and the step never lets the printer keep the raw files from being stored (the workflow adds ``|| echo``).  The lines
for the shapes that worked before (d1 batches, d1_vari chunks, d2/d3 regions) are unchanged; a ``== <file name>`` line now comes before each file.
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path


def vari_chunks(s: dict) -> None:
    print({k: v for k, v in s.items() if k != "chunks"})
    print("requests", len(s["chunks"]), "not ok", [k for k, v in s["chunks"].items() if not v["ok"]])


def regions(s: dict) -> None:
    for name, r in s["regions"].items():
        print(name, {k: (r[k]["rows"], r[k]["ok"], r[k]["attempts"]) for k in ("DR3", "DR4") if k in r}, "RETRIED, first pass " + json.dumps(r["first_pass"]) if r.get("retried") else "")
        for x, v in r.get("extras", {}).items():
            print("   extra", x, "ok" if v["ok"] else "FAILED " + str(v["reason"]), {k: v[k] for k in v if k not in ("ok", "reason", "attempts", "seconds")})


def batches(s: dict) -> None:
    print({k: v for k, v in s.items() if k != "batches"})
    print("batches", len(s["batches"]), "failed", [k for k, v in s["batches"].items() if not v["ok"]], "second pass of", s.get("second_pass_of"))


def passes(s: dict) -> None:
    """D4: the slabs asked per pass (``passes``: label -> slab number -> record) and the ones not ok; the pilot and the long per-slab records stay out of the top line."""
    print({k: v for k, v in s.items() if k not in ("passes", "pilot", "strata")})
    for label, book in s.get("passes", {}).items():
        empty = [k for k, v in book.items() if v.get("ok") and not int(v.get("rows") or 0)]  # a slab recorded ok that has no rows (main slab 36 of run 47648955661): the collector accepts it, PREREG ADDENDUM 5c does not
        print("pass", label, "slabs", len(book), "not ok", [k for k, v in book.items() if not v.get("ok")], "rows", sum(int(v.get("rows") or 0) for v in book.values()), *(["OK WITH 0 ROWS", empty] if empty else []))


def strata(s: dict) -> None:
    """D4 of a finished run: ``state["strata"]`` is a LIST of rows (one per G stratum); an older dict form (stratum -> record) is read too."""
    passes(s)
    rows = list(s["strata"].values()) if isinstance(s["strata"], dict) else list(s["strata"])
    keys = ("stratum", "threshold", "rows_below_threshold", "rows_kept", "cap_reached", "complete_below_threshold", "members_est_pilot", "members_est_main",
            "rows", "ok", "cstar_ok", "attempts", "reason", "first_pass")  # the first eight are the collector's, the rest the earlier dict form
    for v in rows:
        print("stratum", v.get("stratum"), {x: v.get(x) for x in keys if x in v and x != "stratum"})


def summarize(state: dict) -> None:
    if "chunks" in state and state.get("tool", "").startswith("collect_dr4_vari"):
        vari_chunks(state)
    elif "regions" in state:
        regions(state)
    elif "strata" in state:
        strata(state)
    elif "passes" in state:
        passes(state)
    elif "batches" in state:
        batches(state)
    else:
        print("state of an unknown shape, keys:", sorted(state))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, required=True)
    a = ap.parse_args(argv)
    d = str(a.dir)
    files = sorted(glob.glob(d + "/*.collection_state.json") + glob.glob(d + "/*.supplement_state.json") + glob.glob(d + "/*.resume_prev_state.json"))
    for f in files:
        print("==", Path(f).name)
        try:
            summarize(json.load(open(f)))
        except Exception as exc:  # one file that cannot be summarized must not hide the others
            print(f"could not summarize {Path(f).name}: {type(exc).__name__}: {exc}")
    for name, head in (("d4.timeout_note.json", None), ("d4.resume_inputs.sha256", 3)):
        p = a.dir / name
        if p.exists():
            lines = p.read_text().splitlines()
            print("==", name)
            print("\n".join(lines if head is None else lines[:head]))
            if head is not None:
                print("slab files taken over:", sum(1 for x in lines if x and not x.startswith("#")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

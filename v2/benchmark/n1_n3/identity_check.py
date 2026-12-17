"""Identity and determinism checks of the N1/N3 measurement (definition document section 7, item 2): no count, only cell-by-cell equality of pipeline outputs.

For each cone:  run A = the checkout; run B = the checkout again (determinism: the same code on the same raw files gives the same cells);
run C = an UNPATCHED measurement copy of ``v2/`` made with the same folder exclusions as the N1 counterfactual copy (identity: leaving ``benchmark``, ``app``, ``document``, ``rawdata``, ``legacy``
out of the copy does not change a cell).  Compared: the whole final table ``classified_objects.csv`` and the stage-1 table ``source_association.csv``, every cell as text.

Offline by the same two means as the measurement (``unshare -n`` and the request cap file); the tool refuses to run in a namespace that has a network interface.

Usage (inside ``unshare -n``):  python identity_check.py --raw-root DIR --regions CSV --only NAME [NAME ...] --scratch DIR --out RESULT_DIR [--radius R]
Writes ``RESULT_DIR/identity_check.json`` and ``RESULT_DIR/run_info.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import n1n3_measure as M  # noqa: E402
import run_info as RI  # noqa: E402

TABLES = ("classified_objects.csv", "source_association.csv")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cell_diff(a: Path, b: Path) -> dict:
    """Same shape, same column order, same text in every cell?  Returns a small record (no value of a cell is kept)."""
    x = pd.read_csv(a, dtype=str, keep_default_na=False, low_memory=False)
    y = pd.read_csv(b, dtype=str, keep_default_na=False, low_memory=False)
    rec = dict(shape_a=list(x.shape), shape_b=list(y.shape), same_columns=list(x.columns) == list(y.columns), bytes_identical=sha(a) == sha(b))
    if rec["same_columns"] and x.shape == y.shape:
        d = x != y
        rec["n_cells_different"] = int(d.to_numpy().sum())
        rec["columns_with_difference"] = [c for c in x.columns if d[c].any()]
    else:
        rec["n_cells_different"] = None
        rec["columns_with_difference"] = None
    rec["identical"] = bool(rec["same_columns"] and x.shape == y.shape and rec["n_cells_different"] == 0)
    return rec


def make_plain_copy(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(M.V2, dest, ignore=shutil.ignore_patterns(*M.CF_COPY_EXCLUDE))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-root", type=Path, required=True)
    ap.add_argument("--regions", type=Path, required=True)
    ap.add_argument("--radius", type=float, default=None)
    ap.add_argument("--only", nargs="+", required=True)
    ap.add_argument("--scratch", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="result directory")
    a = ap.parse_args()
    ifaces = M.require_isolated_network()
    t0 = RI.start()
    regions = M.load_regions(a.regions, a.radius).set_index("name")
    plain = a.scratch / "v2_plain"
    make_plain_copy(plain)
    out = dict(network_interfaces=ifaces, cones={}, copy_excludes=list(M.CF_COPY_EXCLUDE))
    for name in a.only:
        r = regions.loc[name]
        raw = M.find_raw_dir(a.raw_root / name)
        w = a.scratch / "identity" / name
        shutil.rmtree(w, ignore_errors=True)
        w.mkdir(parents=True)
        cap = w / "cap.jsonl"
        seconds = {}
        for tag, root in (("A", M.V2), ("B", M.V2), ("C", plain)):
            seconds[tag] = M.run_pipeline(root, raw, float(r.ra), float(r.dec), float(r.r), w / tag, cap)
        rec = dict(seconds=seconds)
        for t in TABLES:
            rec[t] = dict(determinism_A_vs_B=cell_diff(w / "A" / t, w / "B" / t), identity_A_vs_plain_copy=cell_diff(w / "A" / t, w / "C" / t))
        caps = [json.loads(x) for x in cap.read_text().splitlines() if x.strip()] if cap.exists() else []
        rec["cap_records"] = len(caps)
        rec["sent"] = int(sum(c.get("sent", 0) for c in caps))
        out["cones"][name] = rec
        shutil.rmtree(w, ignore_errors=True)
        print(name, {t: (rec[t]["determinism_A_vs_B"]["identical"], rec[t]["identity_A_vs_plain_copy"]["identical"]) for t in TABLES}, f"sent={rec['sent']}", flush=True)
    out["all_identical"] = all(c[t][k]["identical"] for c in out["cones"].values() for t in TABLES for k in ("determinism_A_vs_B", "identity_A_vs_plain_copy"))
    out["sent_total"] = int(sum(c["sent"] for c in out["cones"].values()))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "identity_check.json").write_text(json.dumps(out, indent=1))
    RI.write(a.out, inputs=[a.regions], t0=t0, note="N1/N3 identity and determinism checks (cell equality of pipeline outputs, offline)", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(cones=list(a.only), all_identical=out["all_identical"], sent_total=out["sent_total"], network_interfaces=ifaces))  # fmt: skip
    shutil.rmtree(plain, ignore_errors=True)
    print("all identical:", out["all_identical"], "| sent total:", out["sent_total"])
    return 0 if out["all_identical"] and out["sent_total"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

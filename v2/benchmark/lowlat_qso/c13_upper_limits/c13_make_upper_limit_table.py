#!/usr/bin/env python3
"""C13 (AllWISE upper limits as missing values): the variant AllWISE table of arm U -- offline, no request, no label.

    python c13_make_upper_limit_table.py --catalog-root sdss_sky/catalog_features --out DIR

``DEFINITION_C13_UPPER_LIMITS_2026-12-10.md`` sections 2 and 3.  Arm U is the stored benchmark input with one change: in every row where the band's letter of the catalogue's photometric
quality flag ``qph`` is ``U`` (AllWISE Explanatory Supplement sec. II.1.a: "Upper limit on magnitude. Source measurement has w?snr<2. The profile-fit magnitude w?mpro is a 95% confidence upper
limit."), ``W{b}mag`` and ``e_W{b}mag`` of that band become empty (= NaN when read).  ``qph`` is four letters, left to right W1..W4; only W1 and W2 are touched (the ledger item C13 names W1 and W2).
``snr{b}``, ``qph``, ``ccf`` and every other column stay as they are (the S/N stays: the same convention as the F1 arm of C10, and the confidence index keeps reading it).

What it writes (``--out`` must be a new folder OUTSIDE ``v2/``: ``make_our_label.py`` asks for a clean ``v2/`` at the start of each run):

    DIR/catalog_features/       the six stored tables: ``allwise_trd.csv.gz`` rewritten, the other five COPIED byte for byte (no symbolic link: the folder is the input, so its content is closed by hash)
    DIR/upper_limit_rows.csv    one row per (object, band) turned into missing: id, band, qph, the stored W?mag / e_W?mag / snr text
    DIR/table_hashes.json       SHA-256 of every source table and of its copy in ``catalog_features`` (equal for the five copies), and the file list
    DIR/h4_check.json           H4: the cells that changed are exactly the expected ones, and each of them is empty now; nothing else differs (cell by cell, as text)
    DIR/run_info.json           the common run record

The rewrite reads every cell as text and writes it back as text, so a cell that is not changed is the same characters (the identity case is byte-identical, a test pins it); the gzip header carries no
time stamp, so the same input gives the same file.  A ``qph`` that is not four letters (or empty) stops the run: a format change must not be read as "no upper limit".

It opens no label table and no output of an arm, it does not run the pipeline, and it sends no request."""

from __future__ import annotations

import argparse
import gzip
import io
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
V2 = BENCH.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(HERE.parent))
import our_side_experiments as O  # noqa: E402
import run_info as RI  # noqa: E402

TABLE = "allwise_trd.csv.gz"
BANDS = {"W1": 0, "W2": 1}  # position of the band's letter in ``qph`` (left to right W1..W4)
UPPER = "U"
NEEDED = ("benchmark_id", "qph", *(f"{p}{b}mag" for b in BANDS for p in ("", "e_")), *(f"snr{b[1]}" for b in BANDS))


class TableRefused(RuntimeError):
    """The input or the output place is not what the definition assumes; nothing is written."""


def read_table_text(path: Path) -> pd.DataFrame:
    """Every cell as the characters stored in the file (no number parsing, no NA conversion)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def upper_masks(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Per band: the rows whose ``qph`` letter for that band is ``U``.  A ``qph`` that is not four characters stops the run."""
    missing = [c for c in NEEDED if c not in df.columns]
    if missing:
        raise TableRefused(f"the AllWISE table has no column {missing}")
    q = df["qph"]
    bad = q.str.len() != 4
    if bad.any():
        raise TableRefused(f"{int(bad.sum())} rows have a qph that is not four characters (first: {q[bad].iloc[0]!r}); the letter positions are not known for them")
    return {band: q.str[pos] == UPPER for band, pos in BANDS.items()}


def apply_upper_limit(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The U variant of a text table and the list of the (object, band) pairs that were turned into missing (also those whose stored cells were already empty)."""
    masks = upper_masks(df)
    out = df.copy()
    rows = []
    for band, m in masks.items():
        for name in (f"{band}mag", f"e_{band}mag"):
            out.loc[m, name] = ""
        sub = df[m]
        rows.append(pd.DataFrame(dict(benchmark_id=sub["benchmark_id"].to_numpy(), band=band, qph=sub["qph"].to_numpy(), stored_mag=sub[f"{band}mag"].to_numpy(),
                                      stored_e_mag=sub[f"e_{band}mag"].to_numpy(), stored_snr=sub[f"snr{band[1]}"].to_numpy())))
    return out, pd.concat(rows, ignore_index=True)


def check_variant(original: pd.DataFrame, variant: pd.DataFrame) -> dict:
    """H4: the same rows in the same order, the same columns, and the cells that differ are exactly the ``W{b}mag`` / ``e_W{b}mag`` cells of the rows whose band letter is U (and only those
    that were not empty), each of them empty now.  Raises ``TableRefused`` otherwise; returns the counts."""
    if list(original.columns) != list(variant.columns) or len(original) != len(variant):
        raise TableRefused("H4: the variant has other columns or another number of rows than the stored table")
    if not original["benchmark_id"].equals(variant["benchmark_id"]):
        raise TableRefused("H4: the row order or the ids differ")
    masks = upper_masks(original)
    expected_cols = {f"{p}{b}mag" for b in BANDS for p in ("", "e_")}
    differs = original.ne(variant)
    unexpected_cols = [c for c in differs.columns if differs[c].any() and c not in expected_cols]
    if unexpected_cols:
        raise TableRefused(f"H4: columns other than W1/W2 mag and their errors differ: {unexpected_cols}")
    per_column = {}
    for band, m in masks.items():
        for name in (f"{band}mag", f"e_{band}mag"):
            should = m & (original[name] != "")
            if not (differs[name] == should).all():
                raise TableRefused(f"H4: column {name}: the changed cells are not exactly the non-empty cells of the {band} upper-limit rows")
            if (variant.loc[m, name] != "").any():
                raise TableRefused(f"H4: column {name}: a cell of an upper-limit row is not empty in the variant")
            per_column[name] = int(should.sum())
    return dict(ok=True, n_rows=int(len(original)), n_cells_changed=int(sum(per_column.values())), cells_changed_per_column=per_column,
                n_rows_upper_limit={b: int(m.sum()) for b, m in masks.items()}, n_rows_upper_limit_either=int((masks["W1"] | masks["W2"]).sum()), n_rows_upper_limit_both=int((masks["W1"] & masks["W2"]).sum()))


def csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False, lineterminator="\n").encode("utf-8")


def gzip_bytes(raw: bytes) -> bytes:
    """gzip without a file name or time stamp: the same bytes in, the same file out."""
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as f:
        f.write(raw)
    return buf.getvalue()


def ensure_out_outside_repo(out: Path) -> None:
    out = Path(out).resolve()
    if out == V2 or V2 in out.parents:
        raise TableRefused(f"--out {out} is inside v2/: make_our_label.py needs a clean v2/ at the start of a run, so the table folder must lie outside the repository")


def check_root(root: Path) -> list[Path]:
    """The stored folder holds the six tables and nothing else (no sub folder: the pipeline reads recursively, a nested table would be read as well)."""
    if not root.is_dir():
        raise TableRefused(f"--catalog-root {root} is not a folder")
    entries = sorted(root.iterdir())
    dirs = [p.name for p in entries if p.is_dir()]
    if dirs:
        raise TableRefused(f"--catalog-root has sub folders {dirs}; the pipeline reads them recursively and the variant would not be a closed input")
    if not (root / TABLE).is_file():
        raise TableRefused(f"--catalog-root has no {TABLE}")
    return [p for p in entries if p.is_file()]


def run(root: Path, out: Path) -> dict:
    O.refuse_list_paths(root, out)
    ensure_out_outside_repo(out)
    files = check_root(root)
    target = out / "catalog_features"
    if target.exists() and any(target.iterdir()):
        raise TableRefused(f"{target} exists and is not empty: the variant folder is written once, into a new place")
    t0 = RI.start()
    original = read_table_text(root / TABLE)
    variant, rows = apply_upper_limit(original)
    h4 = check_variant(original, variant)
    target.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for src in files:
        dst = target / src.name
        if src.name == TABLE:
            dst.write_bytes(gzip_bytes(csv_bytes(variant)))
        else:
            shutil.copyfile(src, dst)
        hashes[src.name] = dict(source_sha256=RI.sha256_file(src), variant_sha256=RI.sha256_file(dst), copied_byte_for_byte=src.name != TABLE)
    for name, h in hashes.items():
        if h["copied_byte_for_byte"] and h["source_sha256"] != h["variant_sha256"]:
            raise TableRefused(f"{name}: the copy is not byte-identical")
    back = read_table_text(target / TABLE)  # the written file read again: the check holds for what is on disk
    h4_disk = check_variant(original, back)
    rows.to_csv(out / "upper_limit_rows.csv", index=False)
    (out / "table_hashes.json").write_text(json.dumps(dict(files=hashes, n_files=len(hashes)), indent=1, sort_keys=True) + "\n")
    (out / "h4_check.json").write_text(json.dumps(dict(variant_in_memory=h4, variant_on_disk=h4_disk), indent=1, sort_keys=True) + "\n")
    RI.write(out, inputs=[root], t0=t0, note="C13 arm U table: qph U bands of W1 and W2 turned into missing (DEFINITION_C13_UPPER_LIMITS_2026-12-10.md sec. 2-3); no label, no request")
    return dict(n_files=len(hashes), h4=h4, rows_written=int(len(rows)), allwise_variant_sha256=hashes[TABLE]["variant_sha256"], allwise_source_sha256=hashes[TABLE]["source_sha256"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    info = run(a.catalog_root, a.out)
    print(json.dumps(info, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

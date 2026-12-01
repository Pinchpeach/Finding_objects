#!/usr/bin/env python3
"""Label changes of the 2.64.0 bundle against the defaults before it, and whether the switches interact (task #79).

    python compare_arms.py --arm base=DIR --arm bundle=DIR --arm fixed=DIR ... --base base --bundle bundle --out OUT

Pairing (``pair_rows``): positions are paired by mutual nearest within 0.3''; rows that share one position exactly (several
literature-only rows of one NED position) are matched inside the position by equal label first, so an arbitrary twin is never
counted as a change (first run of the practical part: 4 such rows in COSMOS looked unpaired in every arm and one looked changed).

Every ``DIR`` holds ``<field>/classified_objects.csv`` (``--table``: another file name, e.g. ``objects.csv.gz`` of
``score_lowlat_qso.py compact``; any table with ``ra``, ``dec``, ``primary_class``; ``classification_status`` and ``subclass`` are
compared when present).  Each arm is paired with the base arm field by field: mutual nearest objects within 0.3''
(object ids are not stable when the association changes, ``same,nearest`` merges fragments).  An object of the base without a partner
in an arm is ``unpaired`` there (merged or split by the association).

Definitions (fixed before any number was looked at):

  changed in an arm     paired and ``primary_class`` differs from the base, or unpaired
  single arms           every arm other than the base and the bundle: one switch of the bundle on top of the base
  interaction           ``only_bundle``: changed by the bundle and by no single arm (the switches together do something none does alone);
                        ``only_singles``: changed by some single arm and not by the bundle (the switches cancel);
                        ``disagree``: changed by exactly one single arm and by the bundle, but the bundle's label is not that arm's label
                        (counted only where both are paired).  The three are what "contradictory interaction" means for this
                        measurement; a field with none of them behaves as the sum of its switches.

Only the fields that every arm has are compared; the others go to ``excluded_fields.csv`` (and an INCOMPLETE line).

Outputs: ``summary.csv`` (field x arm: objects, paired, unpaired, primary changed, status changed, subclass changed, the from -> to
counts), ``interactions.csv`` (field: bundle changed, union of singles, both, only_bundle, only_singles, disagree), ``changed_objects.csv``
(every base object changed in any arm: its base label and the label in each arm, ``-`` = unpaired), and ``run_info.json``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # benchmark/: run_info
import run_info as RI  # noqa: E402

MATCH_ARCSEC = 0.3
UNPAIRED = "-"


def _show(v) -> str:
    return "" if v is None or (isinstance(v, float) and v != v) or v is pd.NA else str(v)


def _unit(ra, dec) -> np.ndarray:
    r, d = np.radians(np.asarray(ra, float)), np.radians(np.asarray(dec, float))
    return np.c_[np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)]


def pair(a: pd.DataFrame, b: pd.DataFrame, arcsec: float = MATCH_ARCSEC) -> np.ndarray:
    """For every row of ``a`` the row of ``b`` that is its mutual nearest neighbour within ``arcsec`` (-1: none)."""
    out = np.full(len(a), -1)
    if not len(a) or not len(b):
        return out
    from scipy.spatial import cKDTree

    ua, ub = _unit(a.ra, a.dec), _unit(b.ra, b.dec)
    ok_a, ok_b = np.isfinite(ua).all(1), np.isfinite(ub).all(1)
    ia, ib = np.flatnonzero(ok_a), np.flatnonzero(ok_b)
    if not len(ia) or not len(ib):
        return out
    chord = 2 * np.sin(np.radians(arcsec / 3600.0) / 2)
    da, ja = cKDTree(ub[ib]).query(ua[ia])
    db, jb = cKDTree(ua[ia]).query(ub[ib])
    for k, (dist, j) in enumerate(zip(da, ja)):
        if dist <= chord and jb[j] == k:
            out[ia[k]] = ib[j]
    return out


POS_DECIMALS = 6  # 1e-6 deg = 0.0036'': objects at the same position (e.g. several NED-only rows of one NED position) form a group


def pair_rows(b0: pd.DataFrame, t: pd.DataFrame) -> np.ndarray:
    """For every row of the base the row of the arm that is the same object (-1: none).

    Objects that share a position exactly (several literature-only rows at one NED position: COSMOS of the practical probe has three,
    GALAXY, QSO, QSO) cannot be told apart by position, and the mutual nearest neighbour of one of them is an arbitrary twin.  So the
    positions are paired first (mutual nearest, ``MATCH_ARCSEC``), then the rows of a paired position: equal primary classes with each
    other first (in input order), the rest in input order; a base row left over is unpaired."""
    out = np.full(len(b0), -1)
    if not len(b0) or not len(t):
        return out

    def groups(d):
        key = list(zip(d.ra.round(POS_DECIMALS), d.dec.round(POS_DECIMALS)))
        g = pd.Series(range(len(d))).groupby(pd.Series(key, dtype=object).astype(str)).apply(list)
        first = [rows[0] for rows in g]
        return list(g), d.iloc[first].reset_index(drop=True)

    gb, cb = groups(b0)
    ga, ca = groups(t)
    jg = pair(cb, ca)
    lb, la = b0.primary_class.map(_show).to_numpy(), t.primary_class.map(_show).to_numpy()
    for i, j in enumerate(jg):
        if j < 0:
            continue
        rb, ra_ = list(gb[i]), list(ga[j])
        free = list(ra_)
        left = []
        for r in rb:
            same = next((x for x in free if la[x] == lb[r]), None)
            if same is None:
                left.append(r)
            else:
                out[r] = same
                free.remove(same)
        for r, x in zip(left, free):
            out[r] = x
    return out


TABLE = "classified_objects.csv"


def load(root: Path, field: str) -> pd.DataFrame | None:
    f = root / field / TABLE
    if not f.exists():
        return None
    keep = {"ra", "dec", "primary_class", "classification_status", "subclass", "object_id"}
    return pd.read_csv(f, low_memory=False, usecols=lambda c: c in keep).reset_index(drop=True)


def compare(arms: dict[str, Path], base: str, bundle: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(summary, interactions, changed objects, excluded fields).  Only the fields that EVERY arm has are compared (Codex review of 2.64.0:
    a field an arm lacks would let the other arms report an interaction the missing arm explains, or hide one); the rest are listed
    with the arms that lack them, as ``lowlat_qso.combos_table`` does."""
    singles = [a for a in arms if a not in (base, bundle)]
    have = {a: {p.name for p in root.iterdir() if (p / TABLE).exists()} if root.is_dir() else set() for a, root in arms.items()}
    every = set().union(*have.values())
    fields = sorted(set.intersection(*have.values())) if have else []
    excluded = pd.DataFrame([{"field": f, "missing_in": "|".join(sorted(a for a in arms if f not in have[a]))} for f in sorted(every - set(fields))],
                            columns=["field", "missing_in"])  # fmt: skip
    summary, inter, changed_rows = [], [], []
    for field in fields:
        b0 = load(arms[base], field)
        labels = {}  # arm -> label per base row ('-' unpaired)
        for arm, root in arms.items():
            if arm == base:
                continue
            t = load(root, field)
            j = pair_rows(b0, t)
            lab = np.where(j >= 0, t.primary_class.map(_show).to_numpy()[np.clip(j, 0, None)], UNPAIRED)
            labels[arm] = lab
            paired = j >= 0
            base_lab = b0.primary_class.map(_show).to_numpy()
            prim = paired & (lab != base_lab)
            row = {"field": field, "arm": arm, "objects_base": len(b0), "objects_arm": len(t), "paired": int(paired.sum()),
                   "unpaired": int((~paired).sum()), "primary_changed": int(prim.sum())}  # fmt: skip
            for col in ("classification_status", "subclass"):
                if col in b0 and col in t:
                    x = b0[col].map(_show).to_numpy()
                    y = np.where(paired, t[col].map(_show).to_numpy()[np.clip(j, 0, None)], "")
                    row[f"{col}_changed"] = int((paired & (x != y)).sum())
            moves = pd.Series([f"{a}->{c}" for a, c in zip(base_lab[prim], lab[prim])]).value_counts()
            row["primary_moves"] = "; ".join(f"{k} {v}" for k, v in moves.items())
            summary.append(row)
        base_lab = b0.primary_class.map(_show).to_numpy()
        ch = {a: (lab != base_lab) for a, lab in labels.items()}  # unpaired counts as changed
        cb = ch[bundle]
        cs = np.zeros(len(b0), bool)
        n_single = np.zeros(len(b0), int)
        for a in singles:
            if a in ch:
                cs |= ch[a]
                n_single += ch[a]
        disagree = np.zeros(len(b0), bool)
        for a in singles:
            if a not in ch:
                continue
            only_this = ch[a] & (n_single == 1) & cb & (labels[a] != UNPAIRED) & (labels[bundle] != UNPAIRED)
            disagree |= only_this & (labels[a] != labels[bundle])
        inter.append({"field": field, "objects_base": len(b0), "bundle_changed": int(cb.sum()), "singles_union_changed": int(cs.sum()),
                      "both": int((cb & cs).sum()), "only_bundle": int((cb & ~cs).sum()), "only_singles": int((cs & ~cb).sum()),
                      "disagree": int(disagree.sum())})  # fmt: skip
        anyc = cb | cs
        for k in np.flatnonzero(anyc):
            r = {"field": field, "ra": b0.ra.iat[k], "dec": b0.dec.iat[k], base: base_lab[k]}
            r.update({a: labels[a][k] for a in labels})
            r["kind"] = "only_bundle" if cb[k] and not cs[k] else ("only_singles" if cs[k] and not cb[k] else ("disagree" if disagree[k] else "both"))
            changed_rows.append(r)
    return pd.DataFrame(summary), pd.DataFrame(inter), pd.DataFrame(changed_rows), excluded


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", action="append", required=True, help="NAME=DIR, DIR/<field>/classified_objects.csv")
    ap.add_argument("--base", required=True)
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--table", default="classified_objects.csv", help="file name of the table inside DIR/<field>/")
    a = ap.parse_args()
    global TABLE
    TABLE = a.table
    arms = {}
    for kv in a.arm:
        name, _, d = kv.partition("=")
        arms[name] = Path(d)
    if a.base not in arms or a.bundle not in arms:
        ap.error("--base and --bundle must name arms")
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    s, i, c, x = compare(arms, a.base, a.bundle)
    s.to_csv(a.out / "summary.csv", index=False)
    i.to_csv(a.out / "interactions.csv", index=False)
    c.to_csv(a.out / "changed_objects.csv", index=False)
    x.to_csv(a.out / "excluded_fields.csv", index=False)
    if len(x):
        print(f"INCOMPLETE: {len(x)} field(s) lack a table in at least one arm and are left out of every arm: "
              + ", ".join(f"{r.field} ({r.missing_in})" for r in x.itertuples()))
    pd.set_option("display.width", 250)
    if len(s):
        tot = s.groupby("arm")[["objects_base", "paired", "unpaired", "primary_changed"]].sum()
        print(tot.to_string())
    if len(i):
        print(i.drop(columns="field").sum().to_string())
    RI.write(a.out, list(arms.values()), t0=t0, note=f"compare_arms base={a.base} bundle={a.bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

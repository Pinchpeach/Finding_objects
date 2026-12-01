#!/usr/bin/env python3
"""Objects with a spectral class QSO that the survey-count switches hold back at low latitude (2.61.5).

    python spectro_held.py --base ROOT_BASE --variants surveys2=ROOT2 surveys3=ROOT3 [surveys2_keep=ROOT4 ...] --out OUT.csv

The roots are compact records of the regions classified WITH the spectroscopic catalogues (``collect_spectra.py``).  An object
counts as spectroscopically classified when its QSO rules include SPC-SDSS-003, SPC-DESI-003 or SPC-LAMOST-003 in the base run.
One row per such object: its surveys, the label in the base and in every variant, and ``lowlat_qso`` (the variants' hold statuses).
The summary line says how many of them each variant leaves QSO / holds back.

Matching (2.64.0, task #79): a variant's object is the one at the same POSITION (``--match position``, the default): the nearest object
of the region within ``MATCH_ARCSEC``, an object that carries a spectral QSO rule first.  Object ids are renumbered when the association
changes: with ``V2_ASSOC_AMBIG=same,nearest`` a LAMOST spectrum that stood alone joins its photometric object, and the id of the base
then names another object of the variant (the first bundle measurement counted 5 of 32 spectroscopic QSO as held that way, all five
LAMOST-only objects that the bundle had joined to 4-7-survey objects labelled QSO).  ``--match id`` keeps the matching of 2.61.5, valid
when the base and the variants share the association (the tables of results_2026-11-28 ran every variant on the base's association).
"""

from __future__ import annotations

import sys

import argparse
import importlib.util
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("lowlat_qso_spec", HERE.parents[1] / "Preprocess" / "lowlat_qso.py")
LL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LL)
SPEC = re.compile(r"SPC-(?:SDSS|DESI|LAMOST)-003")


MATCH_ARCSEC = 1.0


def load(root: Path) -> pd.DataFrame:
    parts = []
    for f in sorted(root.glob("*/objects.csv.gz")):
        o = pd.read_csv(f, low_memory=False, usecols=lambda c: c in {"object_id", "ra", "dec", "catalogs", "primary_class", "classification_status",
                                                                       "rules_QSO", "parent_object_id"})  # fmt: skip
        o["region"] = f.parent.name
        parts.append(o)
    return pd.concat(parts, ignore_index=True)


def by_position(spec: pd.DataFrame, full: pd.DataFrame, name: str) -> pd.DataFrame:
    """For every row of ``spec`` the variant object of the same region nearest within MATCH_ARCSEC (one with a spectral QSO rule first):
    its id, label, status and number of surveys."""
    import numpy as np

    out = pd.DataFrame(index=spec.index, columns=[f"object_id_{name}", f"label_{name}", f"status_{name}", f"n_surveys_{name}"], dtype=object)
    groups = {r: g for r, g in full.groupby("region")}
    for i, row in spec.iterrows():
        g = groups.get(row.region)
        if g is None or not len(g):
            continue
        dra = (g.ra.to_numpy(float) - float(row.ra)) * np.cos(np.radians(float(row.dec)))
        sep = np.hypot(dra, g.dec.to_numpy(float) - float(row.dec)) * 3600.0
        near = g[sep <= MATCH_ARCSEC].assign(sep=sep[sep <= MATCH_ARCSEC])
        if not len(near):
            continue
        has_spec = near.rules_QSO.fillna("").astype(str).str.contains(SPEC.pattern, regex=True)
        pick = (near[has_spec] if has_spec.any() else near).sort_values("sep").iloc[0]
        out.loc[i] = [pick.object_id, pick.primary_class, pick.classification_status, int(np.asarray(LL.n_surveys(pd.Series([pick.catalogs])))[0])]
    return out


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # benchmark/: run_info
import run_info as RI  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--variants", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--match", choices=("position", "id"), default="position", help="how a variant's object is found (see the module docstring)")
    a = ap.parse_args()
    t0 = RI.start()
    b = load(a.base)
    spec = b[b.rules_QSO.fillna("").str.contains(SPEC.pattern, regex=True)].copy()
    spec["n_surveys"] = LL.n_surveys(spec.catalogs)
    spec = spec.rename(columns={"primary_class": "label_base", "classification_status": "status_base"})[
        ["region", "object_id", "ra", "dec", "catalogs", "n_surveys", "label_base", "status_base"]]  # fmt: skip
    for v in a.variants:
        name, root = v.split("=", 1)
        full = load(Path(root))
        if a.match == "id":
            d = full[["region", "object_id", "primary_class", "classification_status"]].rename(
                columns={"primary_class": f"label_{name}", "classification_status": f"status_{name}"})  # fmt: skip
            spec = spec.merge(d, on=["region", "object_id"], how="left")
        else:
            spec = spec.join(by_position(spec, full, name))
    spec.to_csv(a.out, index=False)
    print(f"{len(spec)} objects with a spectral class QSO; base labels: {spec.label_base.value_counts().to_dict()}")
    for v in a.variants:
        name = v.split("=", 1)[0]
        held = spec[(spec.label_base == "QSO") & (spec[f"label_{name}"] != "QSO")]
        print(f"{name}: of {int((spec.label_base == 'QSO').sum())} labelled QSO by the base, {len(held)} are not; surveys of those: {held.n_surveys.tolist()}")
    RI.write_args(a, t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

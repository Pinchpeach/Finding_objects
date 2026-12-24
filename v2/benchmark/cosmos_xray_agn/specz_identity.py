#!/usr/bin/env python3
"""What the QSO labels counted wrong in G1 are, from the COSMOS spectroscopic redshift compilation (descriptive; PLAN_SPECZ_IDENTITY_2026-12-25.md).

    python specz_identity.py --specz specz_compilation_COSMOS_DR1.1_all.fits --surveys ..._surveys.list --out OUT

Reads the committed object table of the one-time G1 scoring (r < 22) and the compilation (Khostovan et al. 2025, arXiv:2503.00120; quality flag 0-4, 9, plus 10 for a broad
line where the source survey says so).  Nothing is classified again and the G1 verdict does not change.  Writes identity.csv (the objects that are a label or a type-1 AGN),
summary.json and run_info.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402
import score_bright_qso as B  # noqa: E402

OBJECTS = HERE / "results_2026-12-24_g1" / "confirm" / "objects.csv.gz"
MATCH_ARCSEC = B.MATCH_ARCSEC
AUTOMATIC = {37, 38, 39, 116, 118}  # DESI DR1, DR2, EDR (SPECTYPE), Quaia (photometric candidates), SDSS DR16: not a line seen by a person
STAR_Z, HIGH_Z = 0.002, 1.0
KINDS = ("BROAD", "BROAD_AUTO", "STAR", "HIGHZ", "LOWZ", "WEAK", "NONE")
QSO_KINDS = {"with automatic": ("BROAD", "BROAD_AUTO"), "line only": ("BROAD",)}
METHODS = ("ours", "dsc", "assef", "desi")


def read_specz(path: Path) -> pd.DataFrame:
    from astropy.io import fits

    with fits.open(path, memmap=True) as h:
        d = h[1].data
        return pd.DataFrame({k: np.asarray(d[c]).astype(t) for k, c, t in (("ra", "ra_corrected", float), ("dec", "dec_corrected", float), ("z", "specz", float), ("flag", "flag", int), ("survey", "survey", int))})


def match(o: pd.DataFrame, s: pd.DataFrame) -> pd.DataFrame:
    """The measurements within MATCH_ARCSEC of an object, each given to its nearest object (``row`` = index in ``o``)."""
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    s = s[s.ra.between(o.ra.min() - 0.01, o.ra.max() + 0.01) & s.dec.between(o.dec.min() - 0.01, o.dec.max() + 0.01)]
    if not len(s):
        return s.assign(row=pd.Series(dtype=int), sep=pd.Series(dtype=float))
    i, d, _ = SkyCoord(s.ra.to_numpy() * u.deg, s.dec.to_numpy() * u.deg).match_to_catalog_sky(SkyCoord(o.ra.to_numpy() * u.deg, o.dec.to_numpy() * u.deg))
    return s.assign(row=o.index[i], sep=d.arcsec)[d.arcsec <= MATCH_ARCSEC]


def kind(m: pd.DataFrame) -> str:
    """The first kind of the plan that fits the measurements of one object."""
    if not len(m):
        return "NONE"
    quality = m.flag.where(m.flag >= 0, 0) % 10
    broad = m[(m.flag >= 10) & quality.isin([2, 3, 4, 9])]
    if len(broad):
        return "BROAD" if (~broad.survey.isin(AUTOMATIC)).any() else "BROAD_AUTO"
    z = m.z[quality.isin([3, 4])]
    if not len(z):
        return "WEAK"
    return "STAR" if (z.abs() < STAR_Z).any() else "HIGHZ" if (z >= HIGH_Z).any() else "LOWZ"


def conflict(m: pd.DataFrame) -> bool:
    """Post hoc (seen in the first result): the broad-line measurements disagree with a reliable redshift of the same object, |dz| > 0.01 (1 + z)."""
    broad = m[m.flag >= 10]
    z = m.z[m.flag.where(m.flag >= 0, 0) % 10 >= 3]
    return any((abs(z - b) > 0.01 * (1 + b)).any() for b in broad.z)


def identify(o: pd.DataFrame, s: pd.DataFrame, names: dict[int, str]) -> pd.DataFrame:
    m = match(o, s)
    groups = dict(tuple(m.groupby("row")))
    out = o.assign(specz_kind=[kind(groups.get(i, m.iloc[:0])) for i in o.index], specz_rows="", z_conflict=[conflict(groups.get(i, m.iloc[:0])) for i in o.index])
    for i, g in groups.items():
        g = g.sort_values(["flag", "survey"], ascending=[False, True], kind="stable")
        out.loc[i, "specz_rows"] = "; ".join(f"{names.get(x.survey, x.survey)} z={x.z:.4f} flag={x.flag}" for x in g.itertuples())
    return out


def summary(d: pd.DataFrame) -> dict:
    """``d``: r < 22 objects with ``truth`` (X-ray type), one boolean column per method and ``specz_kind``."""
    d = d[~d.truth.eq("DUP")]
    t1 = d.truth.eq("TYPE1")
    table = lambda k: {x: int((d.specz_kind[k] == x).sum()) for x in KINDS}  # noqa: E731
    wrong = d.ours & ~t1
    res = {"kinds": {"wrong": table(wrong), "right": table(d.ours & t1), "missed": table(t1 & ~d.ours)},
           "wrong_by_xray_type": {k or "no X-ray": g.specz_kind.value_counts().to_dict() for k, g in d[wrong].groupby("truth")},
           "broad_flag_among_type1": {n: B.rate(int((t1 & d.specz_kind.isin(k)).sum()), int(t1.sum())) for n, k in QSO_KINDS.items()}, "truth": {}}
    wider = {n: d.specz_kind.isin(k) for n, k in QSO_KINDS.items()}
    wider["with automatic, redshifts agree (post hoc)"] = wider["with automatic"] & ~d.z_conflict
    for n, w in {"X-ray type 1 (G1)": t1, **{f"X-ray type 1 or broad line, {n}": w for n, w in wider.items()}}.items():
        t = t1 | w
        r = {"objects": int(t.sum())}
        for m in METHODS:
            r[m] = {"purity": B.rate(int((d[m] & t).sum()), int(d[m].sum())), "recall": B.rate(int((d[m] & t).sum()), int(t.sum()))}
            if m != "ours":
                a, b = int((d.ours & t & ~d[m]).sum()), int((d[m] & t & ~d.ours).sum())
                r[m] |= {"only_ours": a, "only_theirs": b, "p": B.exact_mcnemar(a, b)}
        res["truth"][n] = r
    return res


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--specz", type=Path, required=True)
    p.add_argument("--surveys", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    t0 = RI.start()
    names = {int(float(x.split()[0])): "/".join(x.split()[1:3]) for x in a.surveys.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")}
    if {names[i].split("/")[0] for i in AUTOMATIC} != {"DESIDR1", "DESIDR2COSMOS", "DESIERS", "QUAIA", "SDSSDR16"}:
        raise SystemExit("the survey numbers are not those of DR1.1")
    o = pd.read_csv(OBJECTS, keep_default_na=False, na_values={c: [""] for c in ("ls_r", "p_qso")})
    d = identify(o, read_specz(a.specz), names)
    d = d[d.r_bin.eq("r<22")]
    a.out.mkdir(parents=True, exist_ok=True)
    s = summary(d)
    (a.out / "summary.json").write_text(json.dumps(s, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    keep = d[["ours", *METHODS[1:]]].any(axis=1) | d.truth.eq("TYPE1") | d.specz_kind.isin(QSO_KINDS["with automatic"])
    d[keep].to_csv(a.out / "identity.csv", index=False)
    RI.write(a.out, inputs=[OBJECTS, a.specz, a.surveys], t0=t0, note="specz_identity (descriptive; the G1 verdict does not change)")
    print(json.dumps(s, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

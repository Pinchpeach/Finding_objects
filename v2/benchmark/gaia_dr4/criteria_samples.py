#!/usr/bin/env python3
"""Samples of the DR4 criteria data collection (pre-registration ``PREREG_DR4_CRITERIA_2026-12-06.md``).

    python criteria_samples.py --write      # (re)writes regions_criteria_d2.csv, criteria_d2_split.csv from the lattice rule below, prints the SHA-256 of both

Three samples, all of them kept apart from the EVALUATION samples (the 29 cones of the paired comparison, the 76 A / B fields of criterion 3, set C, the independent fields A and B, ...), which are
reserved for the re-run of the paired comparison and for criterion 3 once the values are set:

* **D1** the 9,999 objects of ``benchmark/truth_data/ground_truth.csv`` -- not a cone list; ``truth_in_evaluation`` names the objects that lie inside an evaluation cone (they are dropped from the
  fit split, see the pre-registration).
* **D2** ``regions_criteria_d2.csv``: 72 new cones of radius 8' (the radius of ``regions_ruwe_cal.csv``), a Galactic lattice of 9 longitudes x 8 latitudes.  The latitudes |b| = 5, 11, 25, 45 deg (both signs)
  cover the density range of the sky from very crowded to sparse -- the calibration of sigma_C*(G) and the validation of the RUWE threshold need sources over the whole G range and the whole range
  of crowding -- and the longitudes l = 0, 40, ..., 320 deg interleave with the 20, 60, ..., 340 deg of the 36 ``ruwe_cal`` cones (|b| = 7, 15), so no cone is shared with them.  A cone whose first position
  overlaps an evaluation cone (centre distance <= the sum of the radii, or <= 6') is moved along l by +10, -10, +20, -20 deg (the first position that passes); the rule is fixed here, before any
  collection.  The split into the A (fit) and B (validate) halves is made per CONE and per stratum: in each of the 8 (sign of b, |b|) strata the 9 cones are ranked by the SHA-256 of their name and
  alternate A, B, A, ... from the first; the strata alternate which half starts, so that A and B hold 36 cones each.  Nothing about a cone's data enters the split.
* **D3** ``regions_criteria_d3.csv``: the 200 regions of the independent set A (``.github/workflows/v2_independent_truth.yml``, centres and radii as the runs recorded them in ``field.json``), the regions
  the DR3 density reference 5,000 deg^-2 was taken from (``Preprocess/qso_options.py``).  ``criteria_d3_stored_dr3.csv`` holds the DR3 count each region had on 2026-10-24 (a control, not an input) and marks the
  39 regions that are also fields of criterion 3 (``ab_subset.csv``).

Evidence: the 6' floor and the "centre distance below the sum of the radii" rule are those of ``test_the_ruwe_calibration_cones_overlap_no_other_sample`` (PREREG_DR4_PAIRED A1.4).  The radius 8' and the
strata are this design's own choices (no literature), the latitude bands follow the density classes of the 200 region validation (``benchmark/VALIDATION_200_FIELDS_2026-10-24.md``: < 30 to > 300 objects per
arcmin^2) and are not tuned on any data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
B = HERE.parent  # v2/benchmark

D2_RADIUS_ARCMIN = 8.0
D2_ABS_B = (5.0, 11.0, 25.0, 45.0)
D2_LONGITUDES = tuple(range(0, 360, 40))
D2_NUDGES = (0.0, 10.0, -10.0, 20.0, -20.0)  # deg of Galactic longitude, tried in this order
FLOOR_ARCMIN = 6.0
MAGELLANIC_PREFIXES = ("lmc", "smc", "mag")  # set A names of the Clouds and the Bridge (VALIDATION_200_FIELDS: LMC 6, SMC 4, Bridge 1)


def evaluation_cones(include_ruwe_cal: bool = True) -> pd.DataFrame:
    """Every cone that is reserved for evaluation (the eight lists of A1.4 of the paired pre-registration) and, with ``include_ruwe_cal``, the 36 RUWE calibration cones.  Radii as in that test:
    12' for set C and the independent fields (a few of them use 6': the conservative side), 3' for the low-latitude and COSMOS-gap cones, the file's own for the rest."""
    rows = []

    def add(label, names, ra, dec, r):
        rows.extend(zip([label] * len(names), map(str, names), map(float, ra), map(float, dec), map(float, r)))

    c = pd.read_csv(B / "fields_c.csv")
    add("set C", c.name, c.ra, c.dec, [12.0] * len(c))
    for label, f in (("lowlat cal", "lowlat_qso/fields_lowlat.csv"), ("lowlat confirm", "lowlat_qso/fields_lowlat_confirm.csv"), ("position confirmation", "object_position/fields_lowlat_posconf.csv")):
        t = pd.read_csv(B / f)
        add(label, t.name, t.ra, t.dec, [3.0] * len(t))
    g = pd.read_csv(B / "object_position" / "fields_cosmos_gaps.csv")
    add("cosmos gaps", g.name, g.ra, g.dec, g.r)
    p = pd.read_csv(HERE / "regions_pair.csv")
    add("pair", p.name, p.ra, p.dec, p.r)
    for label, f in (("independent A", "independent_fields_scores"), ("independent B", "independent_fields_b_scores")):
        d = json.loads((B / f / "fields_blind.json").read_text())
        add(label, [x["field"] for x in d], [x["ra"] for x in d], [x["dec"] for x in d], [12.0] * len(d))
    if include_ruwe_cal:
        r = pd.read_csv(HERE / "regions_ruwe_cal.csv")
        add("ruwe_cal", r.name, r.ra, r.dec, r.r)
    return pd.DataFrame(rows, columns=["list", "name", "ra", "dec", "r"])


def _sep_arcmin(ra1, dec1, ra2, dec2):
    """Great-circle separation in arcmin (haversine), arrays broadcast."""
    r1, d1, r2, d2 = map(np.radians, (ra1, dec1, ra2, dec2))
    h = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((r2 - r1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))) * 60.0


def overlaps(ra: float, dec: float, r: float, others: pd.DataFrame) -> pd.DataFrame:
    """The rows of ``others`` that overlap the cone (ra, dec, r): centre distance <= r + r_other, and never closer than the 6' floor."""
    if others.empty:
        return others
    sep = _sep_arcmin(ra, dec, others.ra.to_numpy(), others.dec.to_numpy())
    need = np.maximum(r + others.r.to_numpy(), FLOOR_ARCMIN)
    return others[sep <= need]


def truth_in_evaluation(truth: pd.DataFrame, cones: pd.DataFrame | None = None) -> pd.Series:
    """Boolean per truth object: the position (``ra``, ``dec``) lies inside an evaluation cone (centre distance <= the cone radius).  Used to keep D1 objects that sit in an evaluation region
    out of the fit split (the same sky is evaluated later)."""
    cones = evaluation_cones(include_ruwe_cal=False) if cones is None else cones
    ra, dec = truth.ra.to_numpy(float), truth.dec.to_numpy(float)
    inside = np.zeros(len(truth), bool)
    for c in cones.itertuples():
        near = np.abs(dec - c.dec) <= c.r / 60.0 + 1e-9  # cheap pre-filter on declination
        if near.any():
            idx = np.flatnonzero(near)
            inside[idx] |= _sep_arcmin(c.ra, c.dec, ra[idx], dec[idx]) <= c.r
    return pd.Series(inside, index=truth.index)


def _galactic_to_icrs(l_deg: float, b_deg: float) -> tuple[float, float]:
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    c = SkyCoord(l=l_deg * u.deg, b=b_deg * u.deg, frame="galactic").icrs
    return round(float(c.ra.deg), 4), round(float(c.dec.deg), 4)


def stratum(b_deg: float) -> str:
    return f"b{'m' if b_deg < 0 else 'p'}{abs(b_deg):02.0f}"


def d2_cone_name(l_deg: float, b_deg: float) -> str:
    return f"crit_l{int(round(l_deg)) % 360:03d}_{stratum(b_deg)}"


def d2_lattice(evaluation: pd.DataFrame | None = None) -> pd.DataFrame:
    """The 72 D2 cones.  Order: the 8 strata in name order, longitudes ascending.  A cone is moved along l (``D2_NUDGES``) until it overlaps no evaluation cone and no earlier D2 cone."""
    evaluation = evaluation_cones() if evaluation is None else evaluation
    rows: list[dict] = []
    strata = sorted({(s * ab) for ab in D2_ABS_B for s in (-1.0, 1.0)}, key=lambda b: stratum(b))
    for b in strata:
        for l0 in D2_LONGITUDES:
            for nudge in D2_NUDGES:
                l = (l0 + nudge) % 360
                ra, dec = _galactic_to_icrs(l, b)
                mine = pd.DataFrame(rows, columns=["name", "ra", "dec", "r"])
                if overlaps(ra, dec, D2_RADIUS_ARCMIN, evaluation).empty and overlaps(ra, dec, D2_RADIUS_ARCMIN, mine).empty:
                    rows.append({"name": d2_cone_name(l, b), "ra": ra, "dec": dec, "r": D2_RADIUS_ARCMIN, "group": "criteria_d2", "l": l, "b": b, "nudge": nudge})
                    break
            else:
                raise RuntimeError(f"no free position for the D2 cone l={l0} b={b}")
    return pd.DataFrame(rows)


def d2_split(cones: pd.DataFrame) -> pd.DataFrame:
    """A (fit) / B (validate) per cone: within a stratum rank the names by SHA-256 and alternate; the strata alternate the first half so that A = B = 36 (see the module text)."""
    out = []
    for i, (s, g) in enumerate(cones.assign(stratum=cones.b.map(stratum)).groupby("stratum", sort=True)):
        g = g.assign(hash=g.name.map(lambda n: hashlib.sha256(n.encode()).hexdigest())).sort_values("hash")
        halves = ["AB", "BA"][i % 2]
        g["split"] = [halves[k % 2] for k in range(len(g))]
        out.append(g[["name", "stratum", "split", "hash"]])
    return pd.concat(out).sort_values("name").reset_index(drop=True)


def d3_regions() -> pd.DataFrame:
    return pd.read_csv(HERE / "regions_criteria_d3.csv")


def sha256_of(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help="write regions_criteria_d2.csv and criteria_d2_split.csv")
    a = ap.parse_args()
    cones = d2_lattice()
    sp = d2_split(cones)
    print(f"D2: {len(cones)} cones, A {int((sp.split == 'A').sum())} B {int((sp.split == 'B').sum())}, moved along l: {int((cones.nudge != 0).sum())}")
    if a.write:
        cones[["name", "ra", "dec", "r", "group"]].to_csv(HERE / "regions_criteria_d2.csv", index=False, lineterminator="\n")
        sp.to_csv(HERE / "criteria_d2_split.csv", index=False, lineterminator="\n")
        for f in ("regions_criteria_d2.csv", "criteria_d2_split.csv"):
            print(f, sha256_of(HERE / f))


if __name__ == "__main__":
    main()

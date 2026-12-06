#!/usr/bin/env python3
"""Candidate list of regions for the DESI count query of the paired experiment (offline; 2026-12-06).

    python region_candidates.py --bricks survey-bricks-dr10-south.fits.gz --tiles ../../Get_data/desi_dr1_tiles.csv.gz \
        --exclusions region_exclusions.csv --out DIR [--n 300] [--no-footprint]

What it does (the rule is the pool / exclusion / ordering of ``PREREG_DRAFT_PAIRED_MISSING_BAND_2026-12-06.md`` section 3, research-direction session; nothing here reads a catalogue, a spectrum or a
classification, and no network is used):

1. pool      DR10 south bricks whose four bands g, r, i, z are all observed (``nexp_* > 0``), |b| > 20 deg, and (default) whose centre is within ``TILE_RADIUS_DEG`` of a DESI DR1 tile centre
             (the ``select`` step of ``rless_confirm.py`` uses the same 1.6 deg).  The candidate centre is the brick centre: a cone of ``RADIUS_ARCMIN`` = 4' around it lies inside the 15' brick.
2. exclusion every region already used (the lists of ``region_exclusions.csv``; every file's SHA-256 is recorded): a candidate stays only if its centre is farther than
             ``RADIUS_ARCMIN + r_old + MARGIN_ARCMIN`` from the centre of every old region of radius ``r_old`` (strictly farther: a distance equal to the sum is removed).
3. order     the name ``cq_<brickname>`` is hashed with SHA-256 and the candidates are sorted by (hash, name); the first ``--n`` are the list.  Nothing but the name decides the order,
             so the list does not depend on the row order of any input, and no value of the data enters.

Not covered here (stated, not hidden): the object-level 1.5 arcsec removal of ``LS-GBM-001`` training objects is applied when objects exist, not to regions; the point samples ``sdss_sky`` and
``desi_external`` are not regions and are not in the manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

sys.path.insert(0, str(HERE))
import ls_dr10_band_map as BM  # noqa: E402  (load_bricks, galactic_b, sha256)

N_DEFAULT = 300
RADIUS_ARCMIN = 4.0
MARGIN_ARCMIN = 6.0
MIN_ABSB = 20.0
TILE_RADIUS_DEG = 1.6  # = rless_confirm.TILE_RADIUS_DEG (a test holds the two equal)
NAME_PREFIX = "cq_"
BANDS = ("g", "r", "i", "z")


def sep_arcmin(ra1, dec1, ra2, dec2) -> np.ndarray:
    """Great-circle separation in arcmin (haversine: exact also for very small separations); arguments broadcast."""
    a1, d1, a2, d2 = (np.radians(np.asarray(x, float)) for x in (ra1, dec1, ra2, dec2))
    h = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((a2 - a1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0.0, 1.0)))) * 60.0


def name_key(name: str) -> tuple[str, str]:
    return hashlib.sha256(name.encode()).hexdigest(), name


def list_sha256(names) -> str:
    """SHA-256 of the names in list order, one per line (with a final newline)."""
    return hashlib.sha256(("\n".join(names) + "\n").encode()).hexdigest()


def min_sep_to(ra, dec, ex_ra, ex_dec, ex_r, chunk: int = 2000) -> tuple[np.ndarray, np.ndarray]:
    """For every position: the smallest ``separation - r_old`` (arcmin) over the old regions and the index of that region; (inf, -1) when there is no old region."""
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    if len(ex_ra) == 0:
        return np.full(len(ra), np.inf), np.full(len(ra), -1)
    gap, arg = np.empty(len(ra)), np.empty(len(ra), dtype=int)
    for k in range(0, len(ra), chunk):
        s = sep_arcmin(ra[k : k + chunk, None], dec[k : k + chunk, None], ex_ra[None, :], ex_dec[None, :]) - ex_r[None, :]
        arg[k : k + chunk] = s.argmin(axis=1)
        gap[k : k + chunk] = s.min(axis=1)
    return gap, arg


def min_tile_sep_deg(ra, dec, tiles: pd.DataFrame, chunk: int = 500) -> np.ndarray:
    out = np.empty(len(ra))
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    for k in range(0, len(ra), chunk):
        s = sep_arcmin(ra[k : k + chunk, None], dec[k : k + chunk, None], tiles.ra.to_numpy()[None, :], tiles.dec.to_numpy()[None, :])
        out[k : k + chunk] = s.min(axis=1) / 60.0
    return out


def read_exclusions(manifest: Path, v2: Path = V2) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The old regions of every list of the manifest: (regions: label, name, ra, dec, r_arcmin; inputs: one row per list with path, SHA-256, rows)."""
    man = pd.read_csv(manifest, comment="#")
    if man.label.duplicated().any():
        raise ValueError("duplicate label in the exclusion manifest")
    parts, info = [], []
    for m in man.itertuples():
        path = v2 / m.path
        if m.format == "csv":
            t = pd.read_csv(path)
        elif m.format == "json":
            t = pd.DataFrame(json.loads(path.read_text()))
        else:
            raise ValueError(f"{m.label}: unknown format {m.format}")
        r = t[m.radius_col].astype(float) if isinstance(m.radius_col, str) and m.radius_col else float(m.radius_arcmin)
        part = pd.DataFrame(dict(label=m.label, name=t[m.name_col].astype(str), ra=t[m.ra_col].astype(float), dec=t[m.dec_col].astype(float), r_arcmin=r))
        if part[["ra", "dec", "r_arcmin"]].isna().any().any() or (part.r_arcmin <= 0).any():
            raise ValueError(f"{m.label}: missing coordinate or non-positive radius")
        parts.append(part)
        info.append(dict(label=m.label, path=m.path, sha256=BM.sha256(path), rows=len(t), radius_arcmin=("column " + m.radius_col) if isinstance(m.radius_col, str) and m.radius_col else float(m.radius_arcmin), note=m.note))
    return pd.concat(parts, ignore_index=True), pd.DataFrame(info)


def candidates(bricks: pd.DataFrame, tiles: pd.DataFrame | None, ex: pd.DataFrame, radius: float = RADIUS_ARCMIN, margin: float = MARGIN_ARCMIN, min_absb: float = MIN_ABSB, tile_radius: float = TILE_RADIUS_DEG) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(candidates in list order, steps table, per-list removal table).  ``tiles`` None = no footprint step."""
    b = bricks.copy()
    if b.brickname.duplicated().any():
        raise ValueError("duplicate brickname")
    steps = [("bricks of the table", len(b))]
    b = b[(b[[f"nexp_{x}" for x in BANDS]] > 0).all(axis=1)]
    steps.append(("g, r, i, z all observed (nexp > 0)", len(b)))
    b = b.assign(b_deg=BM.galactic_b(b.ra.to_numpy(), b.dec.to_numpy()))
    b = b[b.b_deg.abs() > min_absb]
    steps.append((f"|b| > {min_absb:g} deg", len(b)))
    if tiles is not None:
        b = b.assign(tile_sep_deg=min_tile_sep_deg(b.ra, b.dec, tiles))
        b = b[b.tile_sep_deg < tile_radius]
        steps.append((f"centre within {tile_radius:g} deg of a DESI DR1 tile centre", len(b)))
    ex_ra, ex_dec, ex_r = ex.ra.to_numpy(float), ex.dec.to_numpy(float), ex.r_arcmin.to_numpy(float)
    need = radius + margin  # a candidate is kept when separation - r_old > radius + margin
    rows = []
    first = np.zeros(len(b), dtype=bool)
    for lab in dict.fromkeys(ex.label):
        m = (ex.label == lab).to_numpy()
        gap, _ = min_sep_to(b.ra.to_numpy(), b.dec.to_numpy(), ex_ra[m], ex_dec[m], ex_r[m])
        hit = gap <= need
        rows.append(dict(label=lab, regions=int(m.sum()), removes_alone=int(hit.sum()), removes_after_earlier_lists=int((hit & ~first).sum())))
        first |= hit
    steps.append(("not within radius + r_old + margin of an old region", int((~first).sum())))
    b = b[~first].copy()
    b["name"] = NAME_PREFIX + b.brickname
    b["sha256"] = [name_key(n)[0] for n in b.name]
    b = b.sort_values(["sha256", "name"], kind="mergesort").reset_index(drop=True)
    b["rank"] = np.arange(1, len(b) + 1)
    return b, pd.DataFrame(steps, columns=["step", "bricks"]), pd.DataFrame(rows)


def check_selected(sel: pd.DataFrame, ex: pd.DataFrame, radius: float = RADIUS_ARCMIN, margin: float = MARGIN_ARCMIN) -> dict:
    """The overlap check on a finished list, from positions only: smallest (separation - r_old - radius) over the old regions and smallest distance between two listed centres."""
    gap, arg = min_sep_to(sel.ra.to_numpy(), sel.dec.to_numpy(), ex.ra.to_numpy(float), ex.dec.to_numpy(float), ex.r_arcmin.to_numpy(float))
    worst = int(np.argmin(gap))
    pair = sep_arcmin(sel.ra.to_numpy()[:, None], sel.dec.to_numpy()[:, None], sel.ra.to_numpy()[None, :], sel.dec.to_numpy()[None, :])
    np.fill_diagonal(pair, np.inf)
    return dict(
        min_gap_to_old_regions_arcmin=round(float(gap.min()) - radius, 3),
        required_gap_arcmin=margin,
        tightest_candidate=str(sel.name.iloc[worst]),
        tightest_old_region=str(ex.name.iloc[int(arg[worst])]),
        tightest_old_list=str(ex.label.iloc[int(arg[worst])]),
        min_distance_between_listed_centres_arcmin=round(float(pair.min()), 3),
        required_distance_between_listed_centres_arcmin=2 * radius + margin,
    )


def main() -> int:
    t0 = RI.start()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bricks", type=Path, required=True, help="survey-bricks-dr10-south.fits.gz")
    ap.add_argument("--tiles", type=Path, default=V2 / "Get_data" / "desi_dr1_tiles.csv.gz")
    ap.add_argument("--exclusions", type=Path, default=HERE / "region_exclusions.csv")
    ap.add_argument("--n", type=int, default=N_DEFAULT)
    ap.add_argument("--no-footprint", action="store_true", help="skip the DESI DR1 tile step (the unrestricted pool, for comparison)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    bricks = BM.load_bricks(a.bricks)
    tiles = None if a.no_footprint else pd.read_csv(a.tiles)
    ex, inputs = read_exclusions(a.exclusions)
    cand, steps, removal = candidates(bricks, tiles, ex)
    if len(cand) < a.n:
        raise SystemExit(f"only {len(cand)} candidates for a list of {a.n}")
    sel = cand.iloc[: a.n].copy()
    cols = ["rank", "name", "brickname", "ra", "dec", "b_deg", "sha256", "pattern"] + [f"zero_frac_{x}" for x in BANDS if f"zero_frac_{x}" in sel.columns] + (["tile_sep_deg"] if tiles is not None else [])
    out_table = sel[cols].round(5)  # what is written is what is checked: a reader recomputes the check from selected.csv
    check = check_selected(out_table, ex)
    if check["min_gap_to_old_regions_arcmin"] <= MARGIN_ARCMIN or check["min_distance_between_listed_centres_arcmin"] <= 2 * RADIUS_ARCMIN + MARGIN_ARCMIN:
        raise SystemExit(f"overlap check failed: {check}")

    a.out.mkdir(parents=True, exist_ok=True)
    out_table.to_csv(a.out / "selected.csv", index=False)
    names = list(sel.name)
    summary = dict(
        n=int(a.n), footprint=tiles is not None, candidates_after_all_steps=int(len(cand)), radius_arcmin=RADIUS_ARCMIN, margin_arcmin=MARGIN_ARCMIN, tile_radius_deg=TILE_RADIUS_DEG if tiles is not None else None,
        list_sha256=list_sha256(names), selected_csv_sha256=BM.sha256(a.out / "selected.csv"), first_name=names[0], last_name=names[-1], check=check,
        tile_file_sha256=BM.sha256(a.tiles) if tiles is not None else None, bricks_sha256=BM.sha256(a.bricks), bricks_rows=int(len(bricks)),
    )
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (a.out / "list_sha256.txt").write_text(summary["list_sha256"] + "\n")
    steps.to_csv(a.out / "steps.csv", index=False)
    inputs.merge(removal, on="label").to_csv(a.out / "exclusion_lists.csv", index=False)
    print(steps.to_string(index=False))
    print(inputs.merge(removal, on="label")[["label", "rows", "removes_alone", "removes_after_earlier_lists"]].to_string(index=False))
    print(json.dumps({k: summary[k] for k in ("n", "footprint", "candidates_after_all_steps", "list_sha256", "check")}, indent=1))
    RI.write_args(a, ("bricks", "tiles", "exclusions"), t0=t0, note="PREREG_DRAFT_PAIRED_MISSING_BAND section 3: candidate regions for the DESI count query; offline, positions of regions and bricks only")
    return 0


if __name__ == "__main__":
    sys.exit(main())

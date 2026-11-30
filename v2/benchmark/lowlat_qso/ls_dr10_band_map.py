#!/usr/bin/env python3
"""Which optical bands the Legacy Surveys DR10 imaging has, over the sky and in our samples (task "커", 2026-11-30).

    python ls_dr10_band_map.py fetch    --out BRICKS.fits.gz
    python ls_dr10_band_map.py tabulate --bricks BRICKS.fits.gz --out DIR           # the sky: pattern x area / sources / |b| / Dec, the map (PNG)
    python ls_dr10_band_map.py lookup   --bricks BRICKS.fits.gz --sets name=file.csv[:ra:dec] ... --out DIR   # our samples: pattern of the brick under each position

The table is ``survey-bricks-dr10-south.fits.gz`` of the DR10 release (366,912 bricks of 0.25 x 0.25 deg; ``nexp_[griz]`` = exposures of the brick in the band,
``nexphist_*`` = pixel histogram of the exposures, ``nobjs`` = Tractor sources).  A brick's *pattern* is the set of bands with ``nexp > 0`` ("griz", "grz", "z" = z only, ...).
``no_r`` = patterns without r; they are the bricks whose Tractor rows have no r flux, so no g-r, r-z colour and no r magnitude.  A pattern is a property of the *brick*: inside a brick that is
partly covered, a source can still lack a band (``nexphist`` gives the share of the brick's pixels with no exposure); the row-level shares of the collected cones are in
``results_2026-11-30_ls_residual/``.  DR10 covers Dec <= 32.375 deg; north of it the Legacy Surveys are DR9 (g, r, z only, no i; ``description`` page of the DR10 documentation).  The Data Lab table ``ls_dr10.tractor`` that the
collector reads holds both (``release`` 10000 / 10002 south, 9010 / 9011 north); ``--north-bricks`` adds ``survey-bricks-dr9-north.fits.gz`` (bricks with a centre above Dec 32.375) so that every
position of a sample has a brick.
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

URL = "https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr10/south/survey-bricks-dr10-south.fits.gz"
URL_NORTH = "https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/survey-bricks-dr9-north.fits.gz"
DEC_MAX_DR10 = 32.375  # DR10 "south" (description page of the DR10 documentation)
BANDS = "griz"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_bricks(path: Path) -> pd.DataFrame:
    from astropy.io import fits

    with fits.open(path, memmap=False) as h:
        d = h[1].data
        out = {}
        for c in ("brickname", "ra", "dec", "ra1", "ra2", "dec1", "dec2", "nexp_g", "nexp_r", "nexp_i", "nexp_z", "nobjs", "area", "ebv"):
            a = np.array(d[c])
            if a.dtype.kind != "S" and a.dtype.byteorder in (">", "<"):
                a = a.astype(a.dtype.newbyteorder("="))
            out[c] = a
        df = pd.DataFrame(out)
        df["brickname"] = df.brickname.astype(str)
        for b in BANDS:
            nh = np.array(d[f"nexphist_{b}"]).astype(float)
            s = nh.sum(axis=1)
            df[f"zero_frac_{b}"] = np.where(s > 0, nh[:, 0] / np.where(s > 0, s, 1), np.nan)
    df["nobjs"] = df.nobjs.astype("int64")
    df["pattern"] = ["".join(b for b, n in zip(BANDS, x) if n > 0) or "none" for x in zip(df.nexp_g, df.nexp_r, df.nexp_i, df.nexp_z)]
    df["no_r"] = ~df.pattern.str.contains("r")
    df["b_deg"] = galactic_b(df.ra.to_numpy(), df.dec.to_numpy())
    df["region"] = "south"
    return df


def load_north(path: Path) -> pd.DataFrame:
    """The DR9 north bricks (g, r, z only) above Dec 32.375, in the layout of ``load_bricks`` (``nexp_i`` = 0, ``region`` = north)."""
    from astropy.io import fits

    with fits.open(path, memmap=False) as h:
        d = h[1].data
        out = {}
        for c in ("brickname", "ra", "dec", "ra1", "ra2", "dec1", "dec2", "nexp_g", "nexp_r", "nexp_z", "nobjs", "area", "ebv"):
            a = np.array(d[c])
            if a.dtype.kind != "S" and a.dtype.byteorder in (">", "<"):
                a = a.astype(a.dtype.newbyteorder("="))
            out[c] = a
        df = pd.DataFrame(out)
        df["nexp_i"] = 0
        df["brickname"] = df.brickname.astype(str)
        for b in "grz":
            nh = np.array(d[f"nexphist_{b}"]).astype(float)
            s = nh.sum(axis=1)
            df[f"zero_frac_{b}"] = np.where(s > 0, nh[:, 0] / np.where(s > 0, s, 1), np.nan)
        df["zero_frac_i"] = 1.0
    df = df[df.dec > DEC_MAX_DR10].reset_index(drop=True)
    df["nobjs"] = df.nobjs.astype("int64")
    df["pattern"] = ["".join(b for b, n in zip(BANDS, x) if n > 0) or "none" for x in zip(df.nexp_g, df.nexp_r, df.nexp_i, df.nexp_z)]
    df["no_r"] = ~df.pattern.str.contains("r")
    df["b_deg"] = galactic_b(df.ra.to_numpy(), df.dec.to_numpy())
    df["region"] = "north"
    return df


def galactic_b(ra, dec):
    r, d = np.radians(np.asarray(ra, float)), np.radians(np.asarray(dec, float))
    gz = -0.8676661490 * np.cos(d) * np.cos(r) - 0.1980763734 * np.cos(d) * np.sin(r) + 0.4559837762 * np.sin(d)
    return np.degrees(np.arcsin(np.clip(gz, -1, 1)))


def brick_of(df: pd.DataFrame, ra, dec) -> np.ndarray:
    """Index (row of ``df``) of the brick that contains each position, -1 outside the DR10 bricks."""
    from scipy.spatial import cKDTree

    def xyz(a, d):
        a, d = np.radians(a), np.radians(d)
        return np.c_[np.cos(d) * np.cos(a), np.cos(d) * np.sin(a), np.sin(d)]

    tree = cKDTree(xyz(df.ra.to_numpy(), df.dec.to_numpy()))
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    _, cand = tree.query(xyz(ra, dec), k=8)
    out = np.full(len(ra), -1)
    ra1, ra2, de1, de2 = (df[c].to_numpy() for c in ("ra1", "ra2", "dec1", "dec2"))
    for j in range(cand.shape[1]):
        c = cand[:, j]
        inra = np.where(ra1[c] <= ra2[c], (ra >= ra1[c]) & (ra < ra2[c]), (ra >= ra1[c]) | (ra < ra2[c]))
        ok = (out < 0) & inra & (dec >= de1[c]) & (dec < de2[c]) & np.isfinite(ra) & np.isfinite(dec)
        out[ok] = c[ok]
    return out


def tabulate(df: pd.DataFrame, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    tot_a, tot_n = df.area.sum(), df.nobjs.sum()
    g = df.groupby("pattern").agg(bricks=("pattern", "size"), area_deg2=("area", "sum"), tractor_sources=("nobjs", "sum")).sort_values("area_deg2", ascending=False).reset_index()
    g["area_pct"], g["sources_pct"] = (100 * g.area_deg2 / tot_a).round(3), (100 * g.tractor_sources / tot_n).round(3)
    g.to_csv(out / "pattern_overall.csv", index=False)

    def share(mask):
        return dict(bricks=int(mask.sum()), area_deg2=round(float(df.area[mask].sum()), 1), area_pct=round(100 * float(df.area[mask].sum() / tot_a), 3), sources_pct=round(100 * float(df.nobjs[mask].sum() / tot_n), 3))

    groups = {
        "all four bands (griz)": df.pattern == "griz",
        "no i (grz: DESI-like g, r, z)": df.pattern == "grz",
        "no r (any pattern without r)": df.no_r,
        "z only": df.pattern == "z",
        "no optical band (none)": df.pattern == "none",
        "z present, g, r and i all absent = z only": df.pattern == "z",
        "any of g, r, i absent but z present": (df.nexp_z > 0) & (df.pattern != "griz"),
    }
    rows = [dict(group=k, **share(m)) for k, m in groups.items()]
    pd.DataFrame(rows).to_csv(out / "groups.csv", index=False)
    # the same by |b| and by declination
    df = df.assign(absb=pd.cut(df.b_deg.abs(), [0, 10, 20, 30, 45, 60, 90], right=False), dec_bin=pd.cut(df.dec, [-90, -60, -40, -20, 0, 20, 33], right=False))
    for key in ("absb", "dec_bin"):
        t = df.groupby(key, observed=True).apply(
            lambda x: pd.Series(
                dict(
                    bricks=len(x),
                    area_deg2=round(float(x.area.sum()), 1),
                    griz_pct=round(100 * float(x.area[x.pattern == "griz"].sum() / x.area.sum()), 2),
                    grz_pct=round(100 * float(x.area[x.pattern == "grz"].sum() / x.area.sum()), 2),
                    no_r_pct=round(100 * float(x.area[x.no_r].sum() / x.area.sum()), 2),
                    z_only_pct=round(100 * float(x.area[x.pattern == "z"].sum() / x.area.sum()), 2),
                    none_pct=round(100 * float(x.area[x.pattern == "none"].sum() / x.area.sum()), 2),
                )
            ),
            include_groups=False,
        )
        t.to_csv(out / f"pattern_by_{key}.csv")
    # area covered per band, brick pixels (the DR10 documentation's "any pass" areas for comparison: g 21,619; r 20,135; i 17,732; z 20,810 deg2)
    cov = {b: round(float((df.area * (1 - df[f"zero_frac_{b}"].fillna(1.0))).sum()), 0) for b in BANDS}
    cov["all four (brick has all bands)"] = round(float(df.area[df.pattern == "griz"].sum()), 0)
    (out / "area_covered_by_band.json").write_text(json.dumps(cov, indent=1))
    return {"patterns": g, "groups": pd.DataFrame(rows), "covered": cov}


def sky_map(df: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cls = np.select([df.pattern == "griz", df.pattern == "grz", df.pattern == "z", df.no_r & (df.pattern != "z") & (df.pattern != "none"), df.pattern == "none"], ["griz", "grz", "z", "no_r", "none"], "other")
    colors = {"griz": "#bbbbbb", "grz": "#7fa6d6", "no_r": "#e69f00", "z": "#d62728", "other": "#2ca02c", "none": "#000000"}
    labels = {"griz": "g r i z", "grz": "g r z (no i)", "no_r": "no r (not z-only)", "z": "z only", "other": "other (r present, i or g missing)", "none": "no optical band"}
    ra = np.where(df.ra > 180, df.ra - 360, df.ra)
    x, y = np.radians(-ra), np.radians(df.dec)  # RA increases to the left
    fig = plt.figure(figsize=(11, 5.8), dpi=130)
    ax = fig.add_subplot(111, projection="mollweide")
    for k in ("griz", "grz", "other", "no_r", "none", "z"):
        m = cls == k
        ax.scatter(x[m], y[m], s=0.35, c=colors[k], label=f"{labels[k]}  ({100 * df.area[m].sum() / df.area.sum():.1f} % of the area)", linewidths=0, rasterized=True)
    ax.grid(True, lw=0.3)
    ax.set_title("Legacy Surveys DR10 (south, Dec <= 32.4): optical bands with exposures, per 0.25 x 0.25 deg brick", fontsize=9)
    leg = ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.22), ncol=2, fontsize=7, markerscale=14, frameon=False)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def read_set(spec: str) -> tuple[str, pd.DataFrame]:
    name, rest = spec.split("=", 1)
    parts = rest.split(":")
    path, rac, dec = parts[0], (parts[1] if len(parts) > 1 else "ra"), (parts[2] if len(parts) > 2 else "dec")
    d = pd.read_csv(path, low_memory=False)
    return name, pd.DataFrame({"name": d["name"] if "name" in d else np.arange(len(d)).astype(str), "ra": pd.to_numeric(d[rac], errors="coerce"), "dec": pd.to_numeric(d[dec], errors="coerce")})


def lookup(df: pd.DataFrame, sets: list[tuple[str, pd.DataFrame]], out: Path) -> pd.DataFrame:
    out.mkdir(parents=True, exist_ok=True)
    rows, per = [], []
    for name, s in sets:
        idx = brick_of(df, s.ra, s.dec)
        inside = idx >= 0
        b = df.iloc[np.where(inside, idx, 0)].reset_index(drop=True)
        s = s.assign(in_dr10_south=inside & (b.region.to_numpy() == "south"), in_dr9_north=inside & (b.region.to_numpy() == "north"), pattern=np.where(inside, b.pattern, ""), no_r=np.where(inside, b.no_r, False), zero_frac_r=np.where(inside, b.zero_frac_r, np.nan), zero_frac_z=np.where(inside, b.zero_frac_z, np.nan), brick=np.where(inside, b.brickname, ""))
        s.insert(0, "set", name)
        per.append(s)
        n, k = len(s), int(inside.sum())
        sub = s[inside]
        pat = sub.pattern.value_counts()
        complete = int(((sub.in_dr10_south) & (sub.pattern == "griz")).sum() + ((sub.in_dr9_north) & (sub.pattern == "grz")).sum())
        rows.append(
            dict(
                set=name,
                positions=n,
                in_dr10_south=int(s.in_dr10_south.sum()),
                in_dr9_north=int(s.in_dr9_north.sum()),
                outside_footprint=n - k,
                complete_bands=complete,
                griz=int(pat.get("griz", 0)),
                grz_south=int(((sub.in_dr10_south) & (sub.pattern == "grz")).sum()),
                no_r=int(s[inside].no_r.sum()),
                z_only=int(pat.get("z", 0)),
                none=int(pat.get("none", 0)),
                # ``none`` is a pattern without r, so it is already in ``no_r`` (Codex review of 2.62.22: subtracting it again undercounted ``other``)
                other=int(k - complete - int(((sub.in_dr10_south) & (sub.pattern == "grz")).sum()) - sub.no_r.sum()),
                no_r_pct_of_inside=round(100 * float(sub.no_r.mean()), 2) if k else np.nan,
                z_only_pct_of_inside=round(100 * float((sub.pattern == "z").mean()), 2) if k else np.nan,
            )
        )
    T = pd.DataFrame(rows)
    T.to_csv(out / "samples_by_pattern.csv", index=False)
    pd.concat(per, ignore_index=True).to_csv(out / "samples_positions.csv.gz", index=False, compression="gzip")
    return T


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--out", type=Path, required=True)
    t = sub.add_parser("tabulate")
    t.add_argument("--bricks", type=Path, required=True)
    t.add_argument("--north-bricks", type=Path, default=None)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--no-map", action="store_true")
    l = sub.add_parser("lookup")
    l.add_argument("--bricks", type=Path, required=True)
    l.add_argument("--north-bricks", type=Path, default=None)
    l.add_argument("--sets", nargs="+", required=True)
    l.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "fetch":
        import requests

        r = requests.get(URL, stream=True, timeout=300)
        r.raise_for_status()
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with open(a.out, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
        print(a.out, sha256(a.out))
        return 0
    t0 = RI.start()
    df = load_bricks(a.bricks)
    north = load_north(a.north_bricks) if a.north_bricks else None
    a.out.mkdir(parents=True, exist_ok=True)
    info = {"url": URL, "sha256": sha256(a.bricks), "bricks": len(df)}
    if north is not None:
        info.update(north_url=URL_NORTH, north_sha256=sha256(a.north_bricks), north_bricks_above_dec_32p375=len(north))
    (a.out / "bricks_input.json").write_text(json.dumps(info, indent=1))
    if a.cmd == "tabulate":
        r = tabulate(df, a.out)
        if north is not None:  # the DR9 north bricks: patterns of g, r, z (no i exists there)
            tn = north.groupby("pattern").agg(bricks=("pattern", "size"), area_deg2=("area", "sum"), tractor_sources=("nobjs", "sum")).sort_values("area_deg2", ascending=False).reset_index()
            tn["area_pct"], tn["sources_pct"] = (100 * tn.area_deg2 / north.area.sum()).round(3), (100 * tn.tractor_sources / north.nobjs.sum()).round(3)
            tn.to_csv(a.out / "pattern_overall_north.csv", index=False)
            print(tn.to_string(index=False))
        if not a.no_map:
            sky_map(df, a.out / "sky_map.png")
        with pd.option_context("display.width", 200):
            print(r["patterns"].head(12).to_string(index=False))
            print(r["groups"].to_string(index=False))
            print(r["covered"])
        RI.write_args(a, ("bricks",), t0=t0)
    else:
        sets = [read_set(s) for s in a.sets]
        south = df[df.dec <= DEC_MAX_DR10]  # the south table above the cut overlaps the north one
        T = lookup(pd.concat([south, north], ignore_index=True) if north is not None else south, sets, a.out)
        with pd.option_context("display.width", 220, "display.max_columns", 30):
            print(T.to_string(index=False))
        RI.write_args(a, ("bricks",), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

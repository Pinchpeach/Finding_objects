#!/usr/bin/env python3
"""How many red-giant calls the Teff-from-colour variant adds in real star populations, and how often they agree with a measured Teff (task "허", 2026-11-30).

    python purity_populations.py extract  --out DIR            # rows of the five populations from the classified cones (default run)
    python purity_populations.py classify --out DIR            # physical axis on those rows: default, teff_colour, teff_colour_guarded (one interpreter per variant)
    python purity_populations.py tables   --out DIR            # tables

Populations (all independent objects with a Gaia counterpart, from the default-run ``classified_objects.csv`` of cones kept from the earlier tasks of 2026-11-30):
``hl24`` 24 random cones |b| > 45 deg (3'), ``rless`` 120 cones |b| > 20 deg (4', the r-less brick check), ``cal14`` and ``conf20`` low-latitude LS cones (3'), ``cosmos9`` deep COSMOS fields 1-9.
Two measurements: (1) **what the variant does**: per G and |b| bin the stars whose luminosity class is III but that have no Teff (the variant's domain) and the ones it names red giants;
(2) **blank-Teff emulation**: for the stars that have a GSP-Phot / GSP-Spec / LAMOST Teff and are named by the default, the Teff is removed and the variant has to name them again from the colour
(recall against the measured Teff), and the stars that the measured Teff leaves out (Teff >= 5500 K or no giant) are checked for the opposite error.  No truth label is used.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import dissect_ls_cones as D  # noqa: E402
import run_info as RI  # noqa: E402

SP = Path("/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad")
POPS = {
    "hl24": (SP / "var_hl" / "none", [f"hl{i:02d}" for i in range(24)]),
    "rless": (SP / "rless" / "var" / "none", None),
    "cal14": (SP / "eo" / "var_cal" / "none", ["lq2_012", "lq2_031", "lq3_000", "lq3_001", "lq3_003", "lq3_004", "lq3_007", "lq3_013", "lq3_016", "lq3_020", "lq3_029", "lq3_035", "lq3_036", "lq3_039"]),
    "conf20": (SP / "conf" / "var" / "none", None),
    "cosmos9": (SP / "var_deep" / "none", [f"deep_cosmos_{i}" for i in range(1, 10)]),
}
KEEP_EXACT = {"ra", "dec", "std_ebv", "primary_class", "classification_status", "physical_class", "physical_status", "desi_legacy_surveys_dr10__mw_transmission_g", "galex_ais__E(B-V)", "simbad__sp_type", "parent_object_id"}
VARIANTS = {"default": "", "colour": "teff_colour", "guarded": "teff_colour_guarded"}
GBINS = [0, 14, 16, 18, 20, 40]
BBINS = [0, 10, 20, 45, 91]


def galactic_absb(ra, dec):
    r, d = np.radians(ra), np.radians(dec)
    x, y, z = np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)
    return np.abs(np.degrees(np.arcsin(-0.8676661490 * x - 0.1980763734 * y + 0.4559837762 * z)))


def keep(c: str) -> bool:
    return c in KEEP_EXACT or c.startswith("gaia_dr3__") or c.startswith("lamost_dr_catalog__lasp") or c.startswith("lamost_dr_catalog__SubClass")


def extract(a) -> int:
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    rows, meta = [], []
    for pop, (root, names) in POPS.items():
        if names is None:
            names = sorted(p.name for p in root.iterdir() if p.is_dir())
        for name in names:
            c = D.top_level(D.read_classified(root / name))
            c = c[pd.to_numeric(c["gaia_dr3__phot_g_mean_mag"], errors="coerce").notna()] if "gaia_dr3__phot_g_mean_mag" in c else c.iloc[0:0]
            cols = [x for x in c.columns if keep(x)]
            for r in c[cols].to_dict("records"):
                rows.append({k: v for k, v in r.items() if not (isinstance(v, float) and math.isnan(v)) and v is not None and v == v})
                meta.append((pop, name))
    pickle.dump((rows, meta), open(a.out / "rows.pkl", "wb"))
    print(len(rows), "rows with a Gaia counterpart")
    RI.write_args(a, (), t0=t0)
    return 0


CODE = (
    "import sys,pickle;sys.path.insert(0,r'%s');from axes import physical as P;sub=P._subclass();rows,meta=pickle.load(open(sys.argv[1],'rb'));mode=sys.argv[3];out=[]\n"
    "for r in rows:\n"
    "    rr=dict(r)\n"
    "    if mode=='blank':\n"
    "        for k in ('gaia_dr3__teff_gspphot','gaia_dr3__teff_gspspec','lamost_dr_catalog__lasp_teff'): rr.pop(k,None)\n"
    "    res=P.classify(rr)\n"
    "    teff=P._teff(r)\n"
    "    lum=None\n"
    "    out.append((res['label'],res['status'],None if teff is None else float(teff)))\n"
    "pickle.dump(out,open(sys.argv[2],'wb'))\n"
) % (V2 / "Classifier")


def classify(a) -> int:
    t0 = RI.start()
    for name, tok in VARIANTS.items():
        for mode in ("asis", "blank"):
            f = a.out / f"labels_{name}_{mode}.pkl"
            if f.exists():
                continue
            env = dict(os.environ, V2_GIANT_EVIDENCE=tok)
            subprocess.run([sys.executable, "-c", CODE, str(a.out / "rows.pkl"), str(f), mode], env=env, check=True)
            print("done", name, mode, flush=True)
    RI.write_args(a, (), t0=t0)
    return 0


def tables(a) -> int:
    t0 = RI.start()
    rows, meta = pickle.load(open(a.out / "rows.pkl", "rb"))
    L = {(n, m): pickle.load(open(a.out / f"labels_{n}_{m}.pkl", "rb")) for n in VARIANTS for m in ("asis", "blank")}
    df = pd.DataFrame(dict(pop=[m[0] for m in meta], cone=[m[1] for m in meta]))
    num = lambda k: pd.Series([r.get(k, np.nan) for r in rows], dtype=float)  # noqa: E731
    df["G"] = num("gaia_dr3__phot_g_mean_mag")
    df["plx"], df["plx_err"] = num("gaia_dr3__parallax"), num("gaia_dr3__parallax_error")
    df["snr"] = df.plx / df.plx_err
    df["absb"] = galactic_absb(num("ra").values, num("dec").values)
    df["has_ebv"] = num("std_ebv").notna() | num("gaia_dr3__ebpminrp_gspphot").notna()
    df["primary"] = [r.get("primary_class") for r in rows]
    for n in VARIANTS:
        for m in ("asis", "blank"):
            df[f"lab_{n}_{m}"] = [x[0] for x in L[(n, m)]]
            df[f"st_{n}_{m}"] = [x[1] for x in L[(n, m)]]
    df["teff_measured"] = [x[2] for x in L[("default", "asis")]]
    df["stored"] = [r.get("physical_class") for r in rows]
    df["Gbin"] = pd.cut(df.G, GBINS, right=False)
    df["bbin"] = pd.cut(df.absb, BBINS, right=False)
    rep = (df.stored.fillna("UNKNOWN") == df.lab_default_asis).mean()
    print(f"default physical label reproduced from the stored row: {rep:.4f} of {len(df)}")
    # (1) what the variant does: new red giants of the as-is rows
    df["new_colour"] = (df.lab_default_asis != "RED_GIANT") & (df.lab_colour_asis == "RED_GIANT")
    df["new_guarded"] = (df.lab_default_asis != "RED_GIANT") & (df.lab_guarded_asis == "RED_GIANT")
    df["default_rg"] = df.lab_default_asis == "RED_GIANT"
    df["no_teff"] = df.teff_measured.isna()
    g = df.groupby(["pop", "Gbin", "bbin"], observed=True).agg(objects=("G", "size"), stars=("primary", lambda s: (s == "STAR").sum()), no_teff=("no_teff", "sum"), snr_ge5=("snr", lambda s: (s >= 5).sum()),
                                                                default_red_giants=("default_rg", "sum"), new_red_giants_colour=("new_colour", "sum"), new_red_giants_guarded=("new_guarded", "sum"), with_ebv=("has_ebv", "sum")).reset_index()
    g.to_csv(a.out / "variant_domain_by_pop_G_b.csv", index=False)
    t = df.groupby(["Gbin", "bbin"], observed=True).agg(objects=("G", "size"), no_teff=("no_teff", "sum"), snr_ge5=("snr", lambda s: (s >= 5).sum()), default_red_giants=("default_rg", "sum"),
                                                          new_colour=("new_colour", "sum"), new_guarded=("new_guarded", "sum"), with_ebv=("has_ebv", "sum")).reset_index()
    t.to_csv(a.out / "variant_domain_by_G_b.csv", index=False)
    # (2) blank-Teff emulation on the stars with a measured Teff
    m = df[~df.no_teff].copy()
    m["named_with_teff"] = m.lab_default_asis == "RED_GIANT"
    for n in ("colour", "guarded"):
        m[f"named_blank_{n}"] = m[f"lab_{n}_blank"] == "RED_GIANT"
    e = []
    for (G, b), x in m.groupby(["Gbin", "bbin"], observed=True):
        pos = x[x.named_with_teff]
        neg = x[~x.named_with_teff]
        # the negatives that matter: the star is a giant by luminosity class but the measured Teff is >= 5500 K, or the luminosity class is not III
        for n in ("colour", "guarded"):
            e.append(dict(Gbin=G, bbin=b, variant=n, with_teff=len(x), named_with_teff=len(pos), recovered_from_colour=int(pos[f"named_blank_{n}"].sum()),
                          not_named_with_teff=len(neg), named_from_colour_only=int(neg[f"named_blank_{n}"].sum())))
    E = pd.DataFrame(e)
    E.to_csv(a.out / "blank_teff_emulation_by_G_b.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.max_rows", 200):
        print(t.to_string(index=False))
        print(E[E.variant == "guarded"].to_string(index=False))
    df.drop(columns=["Gbin", "bbin"]).to_csv(a.out / "objects_with_labels.csv.gz", index=False, compression="gzip")
    RI.write_args(a, (), t0=t0)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["extract", "classify", "tables"])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    return {"extract": extract, "classify": classify, "tables": tables}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""M1 of PREREG_DISPLAY_2026-12-01.md: the colour from photometry against the colour of the same object's real SDSS spectrum (network: SDSS SAS).

    python measure_real_spectra.py --out DIR [--cache DIR] [--n-star 300 --n-gal 100 --n-qso 100] [--dev]

Sample: set B (``benchmark/truth_data/ground_truth.csv`` + the Legacy Surveys features of ``benchmark/catalog_features/desi_legacy_trd.csv.gz``; SDSS spectroscopic truth) objects with Legacy Surveys g and r at
S/N >= 5, no g / r saturation, an SDSS spectrum with ``zwarning == 0``; per class a seeded random draw.  Photometric colour = ``object_colour.apparent_colours`` (observed, ``pchip`` and ``linear``); spectrum colour
= ``object_colour.xyz_from_spectrum`` of the SDSS DR17 lite spectrum with the same luminance fix and gamut rule; Delta E*ab (CIE76).  Control (stars with Gaia GSP-Phot Teff): the black body colour of that Teff.
Set C is not used.  ``--dev``: a handful of objects into a scratch directory, prints counts only (to try the tool without looking at the measurement).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402
from http_log import LoggedSession  # noqa: E402
import http_log  # noqa: E402

SEED = 20261201


def load_setb() -> pd.DataFrame:
    gt = pd.read_csv(V2 / "benchmark/truth_data/ground_truth.csv")
    ls = pd.read_csv(V2 / "benchmark/catalog_features/desi_legacy_trd.csv.gz")
    keep = ["benchmark_id", "maskbits"] + [c for c in ls.columns if c.startswith(("flux_g", "flux_r", "flux_i", "flux_z", "flux_ivar_g", "flux_ivar_r", "flux_ivar_i", "flux_ivar_z", "mw_transmission_g", "mw_transmission_r", "mw_transmission_i", "mw_transmission_z"))]
    df = gt.merge(ls[keep], on="benchmark_id", how="inner")
    gaia = pd.read_csv(V2 / "benchmark/catalog_features/gaia_dr3_trd.csv.gz", usecols=["benchmark_id", "teff_gspphot", "bp_rp", "phot_g_mean_mag"])
    df = df.merge(gaia, on="benchmark_id", how="left")
    return df.rename(columns={"truth_class": "cls"})


def sample(df: pd.DataFrame, n: dict, oc) -> pd.DataFrame:
    res = oc.apparent_colours(df)  # LS first; only LS photometry exists in these features
    elig = df[res.ok & (res.system == "ls") & (df.zwarning == 0) & df.plate.notna()].copy()
    rng = np.random.default_rng(SEED)
    parts = []
    for cls, k in n.items():
        pool = elig[elig.cls == cls].sort_values("benchmark_id")
        take = pool.iloc[np.sort(rng.choice(len(pool), size=min(k, len(pool)), replace=False))]
        parts.append(take)
    return pd.concat(parts, ignore_index=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=None, help="spectra cache folder (V2_CACHE_DIR); default: <out>/cache")
    ap.add_argument("--n-star", type=int, default=300)
    ap.add_argument("--n-gal", type=int, default=100)
    ap.add_argument("--n-qso", type=int, default=100)
    ap.add_argument("--dev", action="store_true", help="3 / 1 / 1 objects, prints counts only")
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    os.environ["V2_CACHE_DIR"] = str(a.cache or (a.out / "cache"))
    os.environ.pop("V2_CACHE", None)
    import object_colour as oc
    import spectra

    n = {"STAR": 3, "GALAXY": 1, "QSO": 1} if a.dev else {"STAR": a.n_star, "GALAXY": a.n_gal, "QSO": a.n_qso}
    df = load_setb()
    smp = sample(df, n, oc)
    smp[["benchmark_id", "specobjid", "plate", "mjd", "fiberid", "cls", "subclass", "z"]].to_csv(a.out / "sample.csv", index=False)
    sha = hashlib.sha256((a.out / "sample.csv").read_bytes()).hexdigest()
    (a.out / "sample.sha256").write_text(sha + "  sample.csv\n")
    phot = {}
    for mode in ("pchip", "linear"):
        oc.INTERPOLATION = mode
        phot[mode] = oc.apparent_colours(smp)
    oc.INTERPOLATION = "pchip"
    rows, log = [], []
    logged = LoggedSession(spectra._session())
    for i, r in smp.iterrows():
        ref = spectra.SpectrumRef("sdss", f"{int(r.plate)}-{int(r.mjd)}-{int(r.fiberid)}", tuple(sorted({"specobjid": int(r.specobjid), "plate": int(r.plate), "mjd": int(r.mjd), "fiberid": int(r.fiberid)}.items())), None, "", "")
        t = time.perf_counter()
        try:
            sp = spectra.fetch(ref, session=logged)
            ok, err = True, ""
        except spectra.SpectrumError as exc:
            sp, ok, err = None, False, str(exc)
        log.append(dict(benchmark_id=r.benchmark_id, ok=ok, seconds=round(time.perf_counter() - t, 2), error=err))
        row = dict(benchmark_id=r.benchmark_id, cls=r.cls, subclass=r.subclass, plate=int(r.plate))
        row.update(rgb_pchip="%d,%d,%d" % tuple(phot["pchip"].rgb[i]), rgb_linear="%d,%d,%d" % tuple(phot["linear"].rgb[i]))
        if ok:
            try:
                xyz, n_filled, cov = oc.xyz_from_spectrum(sp.wave, sp.flux, sp.good)
                row.update(coverage=round(cov, 3), n_filled=n_filled)
                if cov >= 0.95:
                    spec_rgb = oc.xyz_to_rgb8(xyz[None, :])
                    row["rgb_spectrum"] = "%d,%d,%d" % tuple(spec_rgb[0])
                    for mode in ("pchip", "linear"):
                        row[f"delta_e_{mode}"] = float(oc.delta_e_ab(phot[mode].rgb[i][None, :], spec_rgb)[0])
                    row["blue_extrapolated"] = bool(phot["pchip"].blue_extrapolated[i])
                    if r.cls == "STAR" and np.isfinite(r.teff_gspphot) and r.teff_gspphot > 0:
                        bb = oc.xyz_to_rgb8(oc.xyz_from_flambda(oc.LAM_NM, oc.planck_flambda(oc.LAM_NM, [float(r.teff_gspphot)])))
                        row["teff_gspphot"] = float(r.teff_gspphot)
                        row["delta_e_control_gspphot_blackbody"] = float(oc.delta_e_ab(bb, spec_rgb)[0])
                else:
                    row["excluded"] = "wavelength coverage < 95 % of 380-780 nm"
            except (ValueError, spectra.SpectrumError) as exc:
                row["excluded"] = str(exc)
        else:
            row["excluded"] = "no spectrum: " + err
        rows.append(row)
    t = pd.DataFrame(rows)
    for c in ("cls", "subclass"):  # a run where no comparison succeeded (every fetch failed, or every spectrum below the coverage rule) still writes its tables and record
        if c not in t:
            t[c] = pd.Series(dtype=object)
    for c in ("delta_e_pchip", "delta_e_linear"):
        if c not in t:
            t[c] = np.nan
    pd.DataFrame(log).to_csv(a.out / "fetch_log.csv", index=False)
    http = http_log.write([logged], a.out)
    t.round(3).to_csv(a.out / "per_object.csv", index=False)
    if a.dev:
        print("dev run:", len(t), "objects,", int(t.get("delta_e_pchip", pd.Series(dtype=float)).notna().sum()), "with a colour pair; fetch ok:", int(sum(x["ok"] for x in log)))
        RI.write(a.out, inputs=[a.out / "sample.csv"], t0=t0, note="DEV run: counts only")
        return 0
    summ = []
    for cls in ("STAR", "GALAXY", "QSO"):
        s = t[(t.cls == cls) & t.get("delta_e_pchip", pd.Series(dtype=float)).notna()]
        for mode in ("pchip", "linear"):
            x = s[f"delta_e_{mode}"]
            summ.append(dict(cls=cls, interpolation=mode, n=len(x), n_excluded=int(((t.cls == cls) & t.get("delta_e_pchip", pd.Series(dtype=float)).isna()).sum()), median=x.median(), p16=x.quantile(0.16), p84=x.quantile(0.84),
                             p90=x.quantile(0.90), share_le_2p3=float((x <= 2.3).mean()) if len(x) else np.nan))
        if cls == "STAR" and "delta_e_control_gspphot_blackbody" in s:
            c = s.dropna(subset=["delta_e_control_gspphot_blackbody"])
            summ.append(dict(cls=cls, interpolation="control: GSP-Phot Teff black body", n=len(c), median=c.delta_e_control_gspphot_blackbody.median(), p16=c.delta_e_control_gspphot_blackbody.quantile(0.16),
                             p84=c.delta_e_control_gspphot_blackbody.quantile(0.84), p90=c.delta_e_control_gspphot_blackbody.quantile(0.90), share_le_2p3=float((c.delta_e_control_gspphot_blackbody <= 2.3).mean()),
                             note=f"pchip on the same {len(c)} stars: median {c.delta_e_pchip.median():.2f}"))
    pd.DataFrame(summ).round(3).to_csv(a.out / "summary.csv", index=False)
    st = t[(t.cls == "STAR") & t.get("delta_e_pchip", pd.Series(dtype=float)).notna()].copy()
    st["spectral_type"] = st.subclass.astype(str).str[0].where(st.subclass.astype(str).str[0].isin(list("OBAFGKM")), "other")
    st.groupby("spectral_type").delta_e_pchip.agg(n="size", median="median", p90=lambda x: float(np.percentile(x, 90))).round(3).reset_index().to_csv(a.out / "by_spectral_type.csv", index=False)
    t.sort_values("delta_e_pchip", ascending=False).head(10).round(3).to_csv(a.out / "worst10.csv", index=False)
    RI.write(a.out, inputs=[a.out / "sample.csv", V2 / "benchmark/truth_data/ground_truth.csv", V2 / "benchmark/catalog_features/desi_legacy_trd.csv.gz", V2 / "benchmark/catalog_features/gaia_dr3_trd.csv.gz"], t0=t0,
             note="PREREG_DISPLAY M1: photometric colour against the SDSS spectrum colour, set B sample", extra={"sample_sha256": sha, **http})
    print(pd.DataFrame(summ).round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

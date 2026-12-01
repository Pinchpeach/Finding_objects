#!/usr/bin/env python3
"""Stage 1 tables of raw cone / field folders, with the magnitude and the signal-to-noise of every member row (task "퍼", 2026-12-01; offline).

    python build_member_tables.py --raw-root ROOT --out DIR [--names a,b] [--jobs 4]

``ROOT/<name>/raw`` (or ``ROOT/<name>/raw/<tag>``) is a folder of collector CSVs (the layout of the raw archives on validation-data and of ``collect_cones.py`` / ``collect_deep_cosmos.py``).  For
each one this runs Stage 1 of the pipeline (``Preprocess/01_source_association.py``: the same code as the pipeline, no network) and writes ``DIR/<name>.csv.gz``: the Stage 1 table plus

    mag, mag_band, mag_err     the magnitude of the member row in the band of its catalogue (Gaia G; PS1 i, then z, r, g, y; 2MASS Ks, then H, J; AllWISE W1; Legacy Surveys r, then i, z, g from the
                               flux; SDSS r, then i, g; GALEX NUV, then FUV) and its error (0 when the catalogue gives none)
    snr                        the signal-to-noise of that band (1.0857 / mag_err; for Legacy Surveys sqrt(ivar) * flux)
    ls_sigma_arcsec            Legacy Surveys: the formal position error from ra_ivar / dec_ivar (NaN elsewhere)
    n_det                      Pan-STARRS1: the number of single-epoch detections (nDetections), NaN elsewhere

The join is the one the earlier position studies used: ``source_row`` of a Stage 1 row is the row of its ``input_file`` (checked: the Gaia source_id of the row equals ``catalog_object_id``).
A manifest ``DIR/members_manifest.csv`` (name, rows, objects, SHA-256 of the file) is written.  Nothing here measures a position error.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

AB_ZP_NMGY = 22.5

# catalogue (Stage 1 name) -> list of (band, magnitude column, error column) in the order of preference
BANDS = {
    "Gaia DR3": [("G", "phot_g_mean_mag", None)],
    "Pan-STARRS1 DR2 MeanObject": [(b, f"{b}MeanPSFMag", f"{b}MeanPSFMagErr") for b in "izrgy"],
    "2MASS PSC": [("Ks", "Kmag", "e_Kmag"), ("H", "Hmag", "e_Hmag"), ("J", "Jmag", "e_Jmag")],
    "AllWISE": [("W1", "W1mag", "e_W1mag")],
    "SDSS DR18 PhotoObj": [(b, f"psfMag_{b}", f"psfMagErr_{b}") for b in "rig"],
    "GALEX AIS": [("NUV", "NUVmag", "e_NUVmag"), ("FUV", "FUVmag", "e_FUVmag")],
}
LS_NAME = "DESI Legacy Surveys DR10"


def _stage1():
    pre = str(V2 / "Preprocess")
    if pre not in sys.path:
        sys.path.insert(0, pre)
    spec = importlib.util.spec_from_file_location("v2_stage1_members", V2 / "Preprocess" / "01_source_association.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def raw_dir_of(cone: Path) -> Path:
    """``<cone>/raw`` when it holds the collector CSVs, else its first sub-folder (``raw/<tag>``)."""
    raw = cone / "raw"
    if list(raw.glob("collection_summary_*.csv")) or list(raw.glob("*.csv")):
        return raw
    subs = sorted(p for p in raw.iterdir() if p.is_dir())
    if not subs:
        raise FileNotFoundError(f"no raw folder in {cone}")
    return subs[0]


def _num(df: pd.DataFrame, col: str) -> np.ndarray:
    return pd.to_numeric(df[col], errors="coerce").to_numpy(float) if col in df.columns else np.full(len(df), np.nan)


def attach_photometry(s1: pd.DataFrame, raw_dir: Path) -> pd.DataFrame:
    """Add mag, mag_band, mag_err, snr, ls_sigma_arcsec and n_det to the Stage 1 rows from their raw rows."""
    n = len(s1)
    mag, err, snr, ls_sig, n_det = (np.full(n, np.nan) for _ in range(5))
    band = np.full(n, "", dtype=object)
    for (cat, fname), g in s1.groupby(["catalog", "input_file"], sort=False):
        path = raw_dir / Path(str(fname)).name
        if not path.exists():
            continue
        raw = pd.read_csv(path, low_memory=False)
        rows = g.source_row.astype(int).to_numpy()
        idx = s1.index.get_indexer(g.index)
        sub = raw.iloc[rows].reset_index(drop=True)
        if cat in BANDS:
            for b, mcol, ecol in BANDS[cat]:
                m = _num(sub, mcol)
                e = _num(sub, ecol) if ecol else np.zeros(len(sub))
                take = np.isfinite(m) & (band[idx] == "")
                mag[idx[take]] = m[take]
                err[idx[take]] = np.where(np.isfinite(e[take]), e[take], 0.0)
                band[idx[take]] = b
            if cat == "Pan-STARRS1 DR2 MeanObject":
                n_det[idx] = _num(sub, "nDetections")
        elif cat == LS_NAME:
            for b in "rizg":
                f, iv = _num(sub, f"flux_{b}"), _num(sub, f"flux_ivar_{b}")
                with np.errstate(divide="ignore", invalid="ignore"):
                    m = np.where(f > 0, AB_ZP_NMGY - 2.5 * np.log10(f), np.nan)
                    s = np.where((f > 0) & (iv > 0), f * np.sqrt(iv), np.nan)
                take = np.isfinite(m) & (band[idx] == "")
                mag[idx[take]] = m[take]
                snr[idx[take]] = s[take]
                band[idx[take]] = b
            with np.errstate(divide="ignore", invalid="ignore"):
                ra_iv, dec_iv = _num(sub, "ra_ivar"), _num(sub, "dec_ivar")
                ls_sig[idx] = np.where((ra_iv > 0) & (dec_iv > 0), np.sqrt(0.5 * (1.0 / ra_iv + 1.0 / dec_iv)), np.nan)  # the formal error per axis in arcsec (ra_ivar is in 1/arcsec^2)
    with np.errstate(divide="ignore", invalid="ignore"):
        snr = np.where(np.isfinite(snr), snr, np.where(err > 0, 1.0857 / err, np.nan))
    out = s1.copy()
    out["mag"], out["mag_band"], out["mag_err"], out["snr"], out["ls_sigma_arcsec"], out["n_det"] = mag, band, err, snr, ls_sig, n_det
    return out


def build_one(args: tuple) -> dict:
    cone, out_dir = args
    cone, out_dir = Path(cone), Path(out_dir)
    name = cone.name
    s1m = _stage1()
    raw = raw_dir_of(cone)
    tmp = out_dir / f"{name}.stage1.csv"
    out_dir.mkdir(parents=True, exist_ok=True)
    s1m.run(raw, tmp)
    s1 = pd.read_csv(tmp, low_memory=False)
    tmp.unlink()
    if s1.empty:
        res = s1
    else:
        res = attach_photometry(s1, raw)
    path = out_dir / f"{name}.csv.gz"
    res.to_csv(path, index=False)
    return dict(name=name, rows=len(res), objects=int(res.object_id.nunique()) if len(res) else 0, sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--names", default="")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    t0 = RI.start()
    names = [n for n in a.names.split(",") if n] or sorted(p.name for p in a.raw_root.iterdir() if (p / "raw").exists())
    a.out.mkdir(parents=True, exist_ok=True)
    jobs = [(a.raw_root / n, a.out) for n in names]
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        rows = list(ex.map(build_one, jobs))
    pd.DataFrame(rows).to_csv(a.out / "members_manifest.csv", index=False)
    RI.write(a.out, inputs=[a.raw_root], t0=t0, note="PREREG_BEST_POSITION: Stage 1 tables with the magnitude and the signal-to-noise of every member row (offline)", extra={"cones": len(rows), "names": names, "jobs": a.jobs})
    print(f"{len(rows)} cones, {sum(r['rows'] for r in rows)} member rows, {sum(r['objects'] for r in rows)} objects -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""The QSO labels that `surveys2` leaves in the low-latitude Legacy Surveys cones, object by object (task "어", 2026-11-30; MEASUREMENT ONLY, no variant).

    python dissect_ls_cones.py --root ROOT --regions fields_ls.csv --truth lowlat_truth.csv.gz \\
        --committed results_2026-11-27b/calibration/qso_labelled_not_sample_by_variant.csv.gz \\
        --spectra ROOT/spectra --cosmos results_2026-11-30/inputs --out OUT

``ROOT/work/<region>/`` is the classified output of the default (``base``) run of one 3' calibration cone, collected with ``V2_SKIP_COLLECTORS=blind`` (``pipeline.py --ra --dec --radius 3``),
``ROOT/work_s2/<region>/`` the same raw files classified with ``V2_LOWLAT_QSO=surveys2`` (``pipeline.py --raw-dir``).  A label is ``primary_class == "QSO"``; a sample quasar is the object that
``score_lowlat_qso.match_truth`` pairs with a quasar of ``lowlat_truth.csv.gz`` inside the cone; every other QSO label is "not a sample quasar" (the 2.61.x word "false": the cone centre is the only
quasar the sample knows, so a label on another object can be a real quasar).  Written (``OUT``):

  reproduction.csv       per region: base / ``surveys2`` labels not on a sample quasar against the committed table (the re-collected cones must give the same counts, else the rest is not about those labels)
  objects.csv            one row per base-labelled object (``survivor`` = still QSO under ``surveys2``): region, |b|, E(B-V), catalogues and path, LS type, LS r (``std_mag__ls_r``), the
                         dereddened colours g-r, r-z, z-W1, W1-W2, the LS-GBM and LS colour-kNN QSO fractions and every QSO voter, Gaia and WISE flags, the spectrum (SDSS / DESI / LAMOST class) when there is
                         one, and ``reading`` (the observable class of README of the predictions: star-like / spectrum / galaxy-like / AGN-colour / point-like undetermined)
  summary_*.csv          survivors by LS type, by LS r bin, by voter pattern, by reading, by region
  by_r.csv               per LS r bin (the bins of ``faint_cost.py``): objects, base / ``surveys2`` QSO labels not on a sample quasar, label rate per object and density per deg^2 in these cones
  compare_cosmos.csv     the same bins for the 26 deep COSMOS fields at |b| = 42 deg (``faint_cost.py`` outputs of the decision table inputs), with the ratio of the label rates and of the object densities
  truth_cosmos.csv       the COSMOS purity of the labels (Chandra type 1 among the labels, lower bound of the contamination) per r bin

Reading of the observable classes (fixed before the measurement, ``PREDICTIONS_LS_RESIDUAL_2026-11-30.md``): star-like = Gaia row with parallax S/N > 3 or log10 fPM0 < -4 (Fu et al. 2021, as
``dissect_false_qso.py``); a spectrum (SDSS / DESI / LAMOST class) decides before morphology; galaxy-like = LS type REX / EXP / DEV / SER; AGN-colour = AllWISE W1-W2 >= 0.8 (Stern et al. 2012);
otherwise point-like undetermined.  An object takes the first of these in the order star-like, spectrum, galaxy-like, AGN-colour.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import dissect_false_qso as DQ  # noqa: E402
import run_info as RI  # noqa: E402
import score_lowlat_qso as S  # noqa: E402

LS = "DESI Legacy Surveys DR10"
R_BINS = [(-np.inf, 20.0), (20.0, 21.0), (21.0, 22.0), (22.0, 23.0), (23.0, 24.0), (24.0, np.inf)]  # faint_cost.py
R_LABELS = ["<20", "20-21", "21-22", "22-23", "23-24", ">=24"]
COSMOS_AREA_DEG2 = 26 * math.pi * 6.0**2 / 3600.0  # 26 fields of radius 6' (collect_deep_cosmos.RADIUS_ARCMIN); the 0.25' edge rim excluded by faint_qso_candidates makes the effective area about 8 % smaller
LS_TYPES = ("PSF", "REX", "EXP", "DEV", "SER", "DUP")
EXTENDED = ("REX", "EXP", "DEV", "SER")


def rlabel(r: pd.Series) -> pd.Series:
    out = pd.Series(np.nan, index=r.index, dtype=object)
    for (lo, hi), lab in zip(R_BINS, R_LABELS):
        out[(r >= lo) & (r < hi)] = lab
    return out


def ls_bands(c: pd.DataFrame) -> pd.Series:
    """The optical bands the Legacy Surveys row of every object has (a flux that is not zero): ``grz``, ``z`` ... ``none`` for an object without a Legacy Surveys row.  The Tractor catalogue of DR10 also
    lists objects of the sky that only the z band covers (and WISE forced photometry), whose g, r (and i) fluxes are zero; ``std_mag__ls_r`` and the optical colours do not exist for them."""
    has = c.catalogs.astype(str).str.contains(LS)
    out = pd.Series("none", index=c.index, dtype=object)
    flux = {b: pd.to_numeric(c.get(f"desi_legacy_surveys_dr10__flux_{b}"), errors="coerce").fillna(0.0) for b in "griz"}
    s = pd.Series("", index=c.index, dtype=object)
    for b in "griz":
        s = s + np.where(flux[b] != 0, b, "")
    out[has] = s[has].replace("", "no optical band")
    return out


def ls_z_mag(c: pd.DataFrame) -> pd.Series:
    """LS z magnitude corrected for the Milky Way transmission (22.5 - 2.5 log10(flux / transmission)); NaN without a z flux."""
    f = pd.to_numeric(c.get("desi_legacy_surveys_dr10__flux_z"), errors="coerce")
    t = pd.to_numeric(c.get("desi_legacy_surveys_dr10__mw_transmission_z"), errors="coerce")
    with np.errstate(divide="ignore", invalid="ignore"):
        return pd.Series(np.where(f > 0, 22.5 - 2.5 * np.log10(f / t), np.nan), index=c.index)


def sample_ids(objects: pd.DataFrame, truth: pd.DataFrame, ra: float, dec: float, radius_arcmin: float) -> set:
    """Object ids that are sample quasars of this cone (``score_regions``: quasars of the locked list inside the cone, the object ``match_truth`` pairs with them, or its parent)."""
    uq = truth[(truth.cls == "qso") & (truth.also_in.fillna("") != "huo")]
    s = S._sep_arcsec(uq.ra, uq.dec, ra, dec) / 60.0
    by_id = objects.set_index("object_id")
    ids = set()
    for t in uq[s <= radius_arcmin].itertuples():
        j = S.match_truth(objects, t.ra, t.dec)
        if j < 0:
            continue
        obj = objects.iloc[j]
        ids.add(str(obj.object_id))
        par = obj.get("parent_object_id")
        if isinstance(par, str) and par in by_id.index:
            ids.add(par)
    return ids


def _read(path: Path) -> pd.DataFrame:
    """Identifier columns as text (``Preprocess/table_io.read_table``): a column with empty cells is read as float64 otherwise, and DR10 ``ls_id`` values are above 2**53, so two
    different ids can become the same number and the join of ``ls_columns`` attaches another object's type and counts (Codex review of 2.62.16)."""
    pre = str(Path(__file__).resolve().parents[2] / "Preprocess")
    if pre not in sys.path:
        sys.path.insert(0, pre)
    import table_io  # noqa: E402

    return table_io.read_table(path)


def read_classified(folder: Path) -> pd.DataFrame:
    return _read(folder / "classified_objects.csv")


def top_level(c: pd.DataFrame) -> pd.DataFrame:
    """The independent objects: rows that are not a fragment attached to a parent (``parent_object_id`` empty), as ``faint_cost.py`` and ``score_lowlat_qso.score_regions`` count them
    on the COSMOS side (Codex review of 2.62.16: a child row keeps its LS r and was counted in the cone denominators only)."""
    return c[c.parent_object_id.isna()] if "parent_object_id" in c else c


def ls_raw(work: Path) -> pd.DataFrame:
    f = sorted((work / "raw").glob("*/desi_legacy_*.csv"))
    if not f:
        return pd.DataFrame()
    return _read(f[0])


def ls_columns(c: pd.DataFrame, raw: pd.DataFrame) -> pd.DataFrame:
    """LS type and the dereddened colours of the LS row of every object (the object carries the columns of the LS row that ``03_extract_features.py`` derived)."""
    out = pd.DataFrame(index=c.index)
    out["ls_id"] = c.get("ls_id")
    if len(raw) and "ls_id" in raw:
        t = raw.drop_duplicates("ls_id").set_index("ls_id")
        key = c["ls_id"]
        for col in ("type", "shape_r", "nobs_g", "nobs_r", "nobs_z", "psfsize_r", "dchisq_rex", "fracflux_r"):
            out[f"ls_{col}"] = key.map(t[col]) if col in t else np.nan
    for col in ("ls_g_r_color", "ls_r_z_color", "ls_z_w1_color", "ls_w1_w2_color", "ls_zw1_excess", "ls_dchisq_rex_rel_log", "ls_size_sig_log"):
        out[col] = c.get(col)
    out["ls_r"] = c.get("std_mag__ls_r")
    out["ls_bands"] = ls_bands(c)
    out["ls_z"] = ls_z_mag(c)
    return out


def voters(row: pd.Series) -> dict:
    try:
        ev = json.loads(row.evidence_json) if isinstance(row.get("evidence_json"), str) else []
    except ValueError:
        ev = []
    v = {e["rule_id"]: round(float(e.get("score", np.nan)), 3) for e in ev if e.get("class") in DQ.QSO_CLASSES and e.get("rule_id")}
    return dict(qso_voters=";".join(f"{k}={x}" for k, x in sorted(v.items())), qso_voter_ids=";".join(sorted(v)), n_voters=len(v), ls_cknn=v.get("LS-CKNN-001", np.nan), ls_gbm=v.get("LS-GBM-001", np.nan))


def spectra_for(folder: Path, ra: np.ndarray, dec: np.ndarray, match_arcsec: float = 1.5) -> pd.DataFrame:
    """Spectral class (and redshift) of the nearest SDSS / DESI / LAMOST spectrum within ``match_arcsec`` of every object; empty strings where there is none."""
    out = pd.DataFrame(dict(spec_source="", spec_class="", spec_z=np.nan), index=range(len(ra)))
    if folder is None or not Path(folder).exists():
        return out
    for prefix in ("sdss_spectroscopy", "desi_spectroscopy", "lamost_spectroscopy"):
        for f in sorted(Path(folder).glob(f"{prefix}*.csv")):
            d = pd.read_csv(f, low_memory=False)
            if not len(d) or "ra" not in d:
                continue
            cls = next((c for c in ("class", "Class", "OType", "spectype", "SPECTYPE") if c in d.columns), None)  # SDSS class, LAMOST Class, DESI OType
            zc = next((c for c in ("z", "Z", "redshift") if c in d.columns), None)
            for i in range(len(ra)):
                if out.at[i, "spec_source"]:
                    continue
                s = S._sep_arcsec(d.ra.to_numpy(float), d.dec.to_numpy(float), ra[i], dec[i])
                j = int(np.argmin(s))
                if s[j] <= match_arcsec:
                    out.at[i, "spec_source"], out.at[i, "spec_class"] = prefix, str(d[cls].iloc[j]) if cls else "?"
                    out.at[i, "spec_z"] = float(d[zc].iloc[j]) if zc and pd.notna(d[zc].iloc[j]) else np.nan
    return out


def reading(r: pd.Series) -> str:
    """The observable class (see the module text); the first rule that applies."""
    snr = r.get("parallax_snr")
    fpm = r.get("log10_fpm0")
    if bool(r.get("has_gaia")) and ((pd.notna(snr) and snr > 3) or (pd.notna(fpm) and fpm < -4)):
        return "star-like (Gaia)"
    if isinstance(r.get("spec_class"), str) and r.get("spec_class"):
        return "spectrum: " + ("QSO" if "QSO" in r.spec_class.upper() else "galaxy" if "GAL" in r.spec_class.upper() else "star" if "STAR" in r.spec_class.upper() else r.spec_class)
    if r.get("ls_type") in EXTENDED:
        return "galaxy-like (LS " + str(r.ls_type) + ")"
    if pd.notna(r.get("w12")) and r.w12 >= 0.8:
        return "AGN colour (W1-W2 >= 0.8)"
    return "point-like undetermined"


def cone_tables(root: Path, region, truth, committed, spectra_root) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    name = region.name
    base_dir, s2_dir = root / "work" / name, root / "work_s2" / name
    c0, c2 = top_level(read_classified(base_dir)), top_level(read_classified(s2_dir))
    samples0 = sample_ids(c0, truth, region.ra, region.dec, 3.0)
    samples2 = sample_ids(c2, truth, region.ra, region.dec, 3.0)
    lab0 = c0[(c0.primary_class == "QSO") & ~c0.object_id.astype(str).isin(samples0)]
    lab2 = c2[(c2.primary_class == "QSO") & ~c2.object_id.astype(str).isin(samples2)]
    com = committed[committed.region == name]
    rep = dict(region=name, stratum=region.stratum, objects=len(c0), base_not_sample=len(lab0), committed_base=len(com), surveys2_not_sample=len(lab2), committed_surveys2=int(com.surveys2.sum()),
               base_QSO_labels_total=int((c0.primary_class == "QSO").sum()), sample_quasar_objects=len(samples0))  # fmt: skip
    # survivors: the base labels that the surveys2 run still labels QSO (same position: object ids are not stable between runs)
    keep = []
    for o in lab0.itertuples():
        s = S._sep_arcsec(lab2.ra.to_numpy(float), lab2.dec.to_numpy(float), o.ra, o.dec) if len(lab2) else np.array([])
        keep.append(bool(len(s) and s.min() <= 1.0))
    lab0 = lab0.assign(survivor=keep)
    raw = ls_raw(base_dir)
    extra = ls_columns(lab0, raw)
    cat = lab0.catalogs.astype(str)
    out = pd.DataFrame(dict(region=name, stratum=region.stratum, b=region.b, object_id=lab0.object_id.values, ra=lab0.ra.values, dec=lab0.dec.values, survivor=lab0.survivor.values,
                            catalogs=cat.values, n_catalogs=cat.str.count(r"\|").add(1).values, has_ls=cat.str.contains(LS).values, p_qso=lab0.p_qso.values,
                            p_qso_prior_free=lab0.p_qso_training_prior.values, ebv=lab0.std_ebv.values))  # fmt: skip
    out = pd.concat([out.reset_index(drop=True), extra.reset_index(drop=True)], axis=1)
    v = pd.DataFrame([voters(r) for _, r in lab0.iterrows()]) if len(lab0) else pd.DataFrame()
    out = pd.concat([out, v.reset_index(drop=True)], axis=1) if len(v) else out
    g = lambda col: lab0[col].values if col in lab0 else np.full(len(lab0), np.nan)  # noqa: E731
    for col in ("prior_qso_magnitude", "prior_position", "prior_qso_veto", "prior_faint_star", "prior_faint_galaxy", "prior_gaia_density"):  # the prior factors of the label (05_likelihood_vectors.py)
        out[col] = g(col)
    out["w1"], out["w2"], out["w3"] = g("allwise__W1mag"), g("allwise__W2mag"), g("allwise__W3mag")
    out["w12"] = out.w1 - out.w2
    out["gaia_g"] = g("gaia_dr3__phot_g_mean_mag")
    out["has_gaia"] = out.catalogs.str.contains("Gaia DR3")
    pa, pe = g("gaia_dr3__parallax"), g("gaia_dr3__parallax_error")
    with np.errstate(divide="ignore", invalid="ignore"):
        out["parallax_snr"] = np.abs(pa) / pe
    out["pm_mas_yr"] = np.hypot(g("gaia_dr3__pmra"), g("gaia_dr3__pmdec"))
    out["log10_fpm0"] = [DQ.log_fpm0(r) if out.has_gaia.iloc[i] else math.nan for i, (_, r) in enumerate(lab0.iterrows())]
    if len(out):
        sp = spectra_for(spectra_root / name if spectra_root else None, out.ra.to_numpy(float), out.dec.to_numpy(float))
        out = pd.concat([out, sp], axis=1)
        out["reading"] = [reading(r) for _, r in out.iterrows()]
    # every object of the cone with an LS r: the denominator of the label rates
    allr = pd.DataFrame(dict(region=name, ls_r=c0.get("std_mag__ls_r"), ls_z=ls_z_mag(c0), ls_bands=ls_bands(c0), ls_type=c0.get("desi_legacy_surveys_dr10__type"),
                             z_w1=c0.get("ls_z_w1_color"), w1_w2=c0.get("ls_w1_w2_color"), prior_qso_magnitude=c0.get("prior_qso_magnitude"), p_qso=c0.get("p_qso"), base_qso=(c0.primary_class == "QSO") & ~c0.object_id.astype(str).isin(samples0)))  # fmt: skip
    s2_qso = pd.Series(False, index=c0.index)
    if len(lab2):
        for i in c0.index[(c0.primary_class == "QSO").values]:
            s = S._sep_arcsec(lab2.ra.to_numpy(float), lab2.dec.to_numpy(float), c0.at[i, "ra"], c0.at[i, "dec"])
            s2_qso.at[i] = bool(s.min() <= 1.0)
    allr["s2_qso"] = s2_qso.values & allr.base_qso.values
    return out, allr, rep


def by_r(allr: pd.DataFrame, area: float, prefix: str) -> pd.DataFrame:
    d = allr[allr.ls_r.notna()].copy()
    d["bin"] = rlabel(d.ls_r)
    t = d.groupby("bin").agg(objects=("ls_r", "size"), base_labels=("base_qso", "sum"), surveys2_labels=("s2_qso", "sum")).reindex(R_LABELS).fillna(0).astype(int)
    for k in ("objects", "base_labels", "surveys2_labels"):
        t[f"{k}_per_deg2"] = (t[k] / area).round(1)
    t["surveys2_rate_per_1000_objects"] = (1000 * t.surveys2_labels / t.objects.replace(0, np.nan)).round(2)
    t["base_rate_per_1000_objects"] = (1000 * t.base_labels / t.objects.replace(0, np.nan)).round(2)
    t.index.name = "r_bin"
    return t


def cosmos_tables(cosmos: Path) -> pd.DataFrame:
    q = pd.read_csv(cosmos / "qso_labels_all_objects.csv")
    base = q[q.variant == "base"].set_index("r")
    s2 = q[q.variant == "surveys2"].set_index("r")
    t = pd.DataFrame(index=R_LABELS)
    t["objects"] = base.objects.reindex(R_LABELS).values
    t["base_labels"] = base.qso_labels.reindex(R_LABELS).values
    t["surveys2_labels"] = s2.qso_labels.reindex(R_LABELS).values
    for k in ("objects", "base_labels", "surveys2_labels"):
        t[f"{k}_per_deg2"] = (t[k] / COSMOS_AREA_DEG2).round(1)
    t["surveys2_rate_per_1000_objects"] = (1000 * t.surveys2_labels / t.objects).round(2)
    t["base_rate_per_1000_objects"] = (1000 * t.base_labels / t.objects).round(2)
    t.index.name = "r_bin"
    return t


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--regions", type=Path, required=True)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--committed", type=Path, required=True)
    ap.add_argument("--spectra", type=Path, default=None)
    ap.add_argument("--cosmos", type=Path, required=True)
    ap.add_argument("--area-deg2", type=float, default=None, help="area of the cones; default: the number of cones times the 3' cone")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    regions = pd.read_csv(a.regions)
    truth = pd.read_csv(a.truth)
    committed = pd.read_csv(a.committed)
    objs, alls, reps = [], [], []
    for r in regions.itertuples():
        if not (a.root / "work_s2" / r.name / "classified_objects.csv").exists():
            print(f"skipping {r.name}: not classified yet", file=sys.stderr)
            continue
        o, al, rep = cone_tables(a.root, r, truth, committed, a.spectra)
        objs.append(o)
        alls.append(al)
        reps.append(rep)
    obj = pd.concat(objs, ignore_index=True)
    allr = pd.concat(alls, ignore_index=True)
    rep = pd.DataFrame(reps)
    area = a.area_deg2 or len(rep) * math.pi * 3.0**2 / 3600.0
    rep.to_csv(a.out / "reproduction.csv", index=False)
    obj.to_csv(a.out / "objects.csv", index=False)
    s = obj[obj.survivor]
    summaries = {
        "by_ls_type": s.groupby(s.ls_type.fillna("none")).size().rename("survivors").to_frame().assign(share=lambda x: (x.survivors / len(s)).round(3)),
        "by_reading": s.groupby("reading").size().rename("survivors").to_frame().assign(share=lambda x: (x.survivors / len(s)).round(3)),
        "by_voters": s.groupby("qso_voter_ids").size().rename("survivors").sort_values(ascending=False).to_frame(),
        "by_region": s.groupby("region").size().rename("survivors").sort_values(ascending=False).to_frame(),
        "by_r": s.groupby(rlabel(s.ls_r).fillna("no LS r")).size().rename("survivors").to_frame(),
        "by_catalogues": s.groupby("catalogs").size().rename("survivors").sort_values(ascending=False).to_frame(),
    }
    for k, v in summaries.items():
        v.to_csv(a.out / f"summary_{k}.csv")
    # band coverage of the Legacy Surveys rows (the finding of the first run: the DR10 rows of these cones may have a z flux and WISE photometry only)
    ls_rows = allr[allr.ls_bands != "none"].copy()
    ls_rows["z_bin"] = pd.cut(ls_rows.ls_z, [-np.inf, 19, 20, 21, 22, 23, 24, np.inf], labels=["<19", "19-20", "20-21", "21-22", "22-23", "23-24", ">=24"]).astype(object).fillna("no z")

    def rates_by(g: pd.core.groupby.DataFrameGroupBy) -> pd.DataFrame:
        t = g.agg(ls_rows=("ls_bands", "size"), base_labels=("base_qso", "sum"), surveys2_labels=("s2_qso", "sum"))
        t["base_per_1000"] = (1000 * t.base_labels / t.ls_rows).round(2)
        t["surveys2_per_1000"] = (1000 * t.surveys2_labels / t.ls_rows).round(2)
        return t

    rates_by(ls_rows.groupby("ls_bands")).to_csv(a.out / "by_band_coverage.csv")
    rates_by(ls_rows.groupby(["region", "ls_bands"])).to_csv(a.out / "by_band_coverage_region.csv")
    rates_by(ls_rows.groupby(["ls_bands", "z_bin"])).to_csv(a.out / "by_band_coverage_z.csv")
    # where in the (z - W1, W1 - W2) plane the label is given, for the z-only rows (the two colours they have) and for the rows with g, r and z (same two colours, for contrast)
    ls_rows["coverage_class"] = np.where(ls_rows.ls_bands == "z", "z only", np.where(ls_rows.ls_bands.isin(["griz", "grz"]), "g, r, z", "other"))
    ls_rows["zw1_bin"] = pd.cut(ls_rows.z_w1, [-np.inf, 0, 1, 2, 3, np.inf], labels=["<0", "0-1", "1-2", "2-3", ">=3"]).astype(object).fillna("no colour")
    ls_rows["w12_bin"] = pd.cut(ls_rows.w1_w2, [-np.inf, 0.3, 0.5, 0.8, np.inf], labels=["<0.3", "0.3-0.5", "0.5-0.8", ">=0.8"]).astype(object).fillna("no colour")
    rates_by(ls_rows[ls_rows.coverage_class != "other"].groupby(["coverage_class", "zw1_bin", "w12_bin"])).to_csv(a.out / "by_colour_plane.csv")
    # the magnitude prior (c1a, qso_options.magnitude_prior) is 1.0 for an object without an r magnitude: how many rows of each coverage class are left without it
    pm = ls_rows.assign(no_magnitude_prior=(ls_rows.prior_qso_magnitude >= 0.9999), high_p_qso=(ls_rows.p_qso >= 0.5))
    pm.groupby("coverage_class").agg(ls_rows=("ls_bands", "size"), no_magnitude_prior=("no_magnitude_prior", "sum"), p_qso_ge_half=("high_p_qso", "sum"), median_p_qso=("p_qso", "median")).to_csv(a.out / "magnitude_prior_by_coverage.csv")
    typ = ls_rows.groupby(["ls_bands", ls_rows.ls_type.fillna("none")]).size().rename("ls_rows").reset_index()
    typ["share_of_coverage_class"] = (typ.ls_rows / typ.groupby("ls_bands").ls_rows.transform("sum")).round(3)
    typ.to_csv(a.out / "ls_type_of_all_rows.csv", index=False)
    summaries["by_bands"] = s.groupby(s.ls_bands.fillna("none")).size().rename("survivors").to_frame().assign(share=lambda x: (x.survivors / len(s)).round(3))
    summaries["by_z"] = s.groupby(pd.cut(s.ls_z, [-np.inf, 19, 20, 21, 22, 23, 24, np.inf], labels=["<19", "19-20", "20-21", "21-22", "22-23", "23-24", ">=24"]).astype(object).fillna("no z")).size().rename("survivors").to_frame()
    for k in ("by_bands", "by_z"):
        summaries[k].to_csv(a.out / f"summary_{k}.csv")
    lowlat = by_r(allr, area, "cones")
    cosmos = cosmos_tables(a.cosmos)
    lowlat.to_csv(a.out / "by_r.csv")
    comp = lowlat.join(cosmos, lsuffix="_cones", rsuffix="_cosmos")
    comp["rate_ratio_surveys2"] = (comp.surveys2_rate_per_1000_objects_cones / comp.surveys2_rate_per_1000_objects_cosmos).round(2)
    comp["rate_ratio_base"] = (comp.base_rate_per_1000_objects_cones / comp.base_rate_per_1000_objects_cosmos).round(2)
    comp["object_density_ratio"] = (comp.objects_per_deg2_cones / comp.objects_per_deg2_cosmos).round(2)
    comp["label_density_ratio_surveys2"] = (comp.surveys2_labels_per_deg2_cones / comp.surveys2_labels_per_deg2_cosmos).round(2)
    comp.to_csv(a.out / "compare_cosmos.csv")
    claims = pd.read_csv(a.cosmos / "claims.csv")
    t1 = pd.read_csv(a.cosmos / "type1_loss_by_r.csv")
    t1 = t1[(t1.variant == "surveys2") & (t1.truth == "type1")][["r", "n", "qso_base", "qso_variant", "recall_variant"]].rename(columns={"n": "type1_n", "qso_variant": "type1_labelled_qso_surveys2"})
    tc = cosmos.reset_index().merge(t1, left_on="r_bin", right_on="r", how="left").drop(columns="r")
    tc["type1_share_of_labels"] = (tc.type1_labelled_qso_surveys2 / tc.surveys2_labels).round(3)
    tc["contamination_upper_bound"] = (1 - tc.type1_share_of_labels).round(3)
    tc.to_csv(a.out / "truth_cosmos.csv", index=False)
    claims[claims.variant == "surveys2"].to_csv(a.out / "claims_cosmos_surveys2.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 40, "display.max_rows", 200):
        print(rep.to_string(index=False))
        for k, v in summaries.items():
            print(f"== {k}\n{v.to_string()}")
        print("== LS rows by band coverage\n%s" % rates_by(ls_rows.groupby("ls_bands")).to_string())
        print("== by r (cones, area %.4f deg2; only objects with a LS r: full optical coverage)\n%s" % (area, lowlat.to_string()))
        print("== comparison\n%s" % comp[["objects_per_deg2_cones", "objects_per_deg2_cosmos", "object_density_ratio", "surveys2_rate_per_1000_objects_cones", "surveys2_rate_per_1000_objects_cosmos", "rate_ratio_surveys2", "surveys2_labels_per_deg2_cones", "surveys2_labels_per_deg2_cosmos", "label_density_ratio_surveys2"]].to_string())
    RI.write_args(a, ("root", "regions", "truth", "committed", "spectra", "cosmos"), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

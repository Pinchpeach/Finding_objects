#!/usr/bin/env python3
"""Why bright AGN are called galaxies (COSMOS fields 1-9, exploratory; PLAN_AGN_IN_GALAXY_2026-12-25.md).

    python agn_in_galaxy.py --runs RUNS --specz specz_compilation_COSMOS_DR1.1_all.fits --surveys ..._surveys.list --out OUT [--jobs 4]

RUNS/<field>/w holds the stage tables of a default pipeline run (integrated_objects.csv, likelihood_vectors.csv, classified_objects.csv).

Every missed AGN gets the step at which it stopped being a QSO (evidence, prior, label rule), and is classified again after its shape, its colours or both were
replaced by those of a point-like quasar of the same brightness.  The replacement is made in the stage-2 table and stages 3-5 are run on it, so that every derived
number (colours, Tractor fit quality, PSF - Kron) follows from the replaced one.  Rows are independent from stage 3 on except for the Gaia source density, which is a
property of the sky and is taken from the original run; the unchanged rows, classified in the same run, must come out as in the original run, else the tool stops.
Nothing in the classifier is changed.  Writes objects.csv, marks.csv, summary.json and run_info.json.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
PRE = V2 / "Preprocess"
sys.path[:0] = [str(HERE), str(HERE.parent)]
import measure_cosmos_xray_agn as MX  # noqa: E402
import run_info as RI  # noqa: E402
import score_bright_qso as B  # noqa: E402
import specz_identity as SI  # noqa: E402

TRAIN = HERE.parent / "desi_gbm_truth" / "train.csv.gz"
CLASSES = ("STAR", "GALAXY", "QSO")
EXTENDED = ("REX", "EXP", "DEV", "SER")
LS, PS, AW, SD = "desi_legacy_surveys_dr10__", "pan_starrs1_dr2_meanobject__", "allwise__", "sdss_dr18_photoobj__"
LS_SHAPE = ("type", "sersic", "shape_r", "shape_r_ivar", *(f"dchisq_{k}" for k in range(1, 6)))
N_DONORS, MAJORITY, R_MAX, F2_P = 5, 3, 22.0, 0.1
THRESHOLDS = (0.02, 0.05, 0.1, 0.2, 0.3)
QUASAR_LX = 1e44  # erg/s, 0.5-10 keV, the customary limit of quasar luminosity in X-rays
# Post hoc (added after the first result; section 7 of the plan): the X-ray counterpart the pipeline already has.  AGN have log fX/fopt > -1 or L_X >= 3e42 erg/s, which
# galaxies without an active nucleus rarely reach (Xue et al. 2010, arXiv:1007.1453; Maccacaro et al. 1988 for the ratio XRAY-001 computes).
AGN_FXFO, AGN_LX = -1.0, 3e42
KEEP = ("object_id", "primary_class", "secondary_class", "secondary_class_reason", "classification_status", "classification_basis", "evidence_json", "prior_gaia_density",
        *(f"{k}_{c.lower()}" for k in ("p", "likelihood") for c in CLASSES), *(f"p_{c.lower()}_training_prior" for c in CLASSES), "prior_position", "prior_qso_magnitude",
        "prior_qso_veto", "extragalactic_class", "ls_g_r_color", "ls_r_z_color", "ls_z_w1_color", "ls_w1_w2_color", "ps1_i_psf_minus_kron")
SAME = ("primary_class", "secondary_class", "classification_status", *(f"{k}_{c.lower()}" for k in ("p", "likelihood") for c in CLASSES))


def text(path: Path, rows=None) -> pd.DataFrame:
    """A stage table as the text that is in the file, so that an unchanged row goes into the next stage unchanged."""
    d = pd.read_csv(path, dtype=str, keep_default_na=False)
    return d if rows is None else d[d.object_id.isin(rows)].reset_index(drop=True)


# ------------------------------------------------------------------ sample
def sample(runs: Path, specz: Path, surveys: Path, fields: dict | None = None, sub: str = "w") -> pd.DataFrame:
    """Independent objects with r < 22: label, truth A (X-ray type 1) and B (A or a broad line whose redshifts agree), redshift and X-ray flux.
    ``fields``: name -> centre (default the development fields); the final table of a field is RUNS/<field>/<sub>/classified_objects.csv."""
    names = {int(float(x.split()[0])): "/".join(x.split()[1:3]) for x in surveys.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")}
    parts = []
    for f, c in (fields or MX.FIELDS).items():
        p = runs / f / sub / "classified_objects.csv"
        o = B.load_field(p, f, c)
        extra = pd.read_csv(p, low_memory=False, usecols=lambda k: k in KEEP and k not in o.columns or k == "object_id")
        parts.append(o.merge(extra, on="object_id", validate="one_to_one"))
    o = pd.concat(parts, ignore_index=True)
    t = B.load_truth()
    o["xray"] = B.truth_pairs(o, t)
    near = B.nearest(o, t.ra, t.dec, B.MATCH_ARCSEC)
    near = near[~near.dup]
    z = t.zspec.where(t.zspec > 0).fillna(t.zbest.where(t.zbest > 0))
    for name, v in (("z_xray", z), ("fx", t["F0.5-10keV"].where(t["F0.5-10keV"] > 0))):  # a negative flux is an upper limit
        o[name] = np.nan
        o.loc[near.index, name] = v.to_numpy()[near.src.to_numpy(int)]
    s = SI.read_specz(specz)
    o = SI.identify(o, s, names)
    m = SI.match(o, s)
    good = m[m.flag.where(m.flag >= 0, 0) % 10 >= 3]
    o["z_specz"] = good.groupby("row").z.median().reindex(o.index)
    o = o[(o.std_mag__ls_r < R_MAX) & o.xray.ne("DUP")].reset_index(drop=True)
    o["A"] = o.xray.eq("TYPE1")
    o["B"] = o.A | (o.specz_kind.isin(("BROAD", "BROAD_AUTO")) & ~o.z_conflict)
    o["z"] = o.z_specz.fillna(o.z_xray)
    o["lx"] = xray_luminosity(o.fx, o.z)
    o["ls_type"] = o[LS + "type"].astype("string").str.strip().fillna("")
    o["layer"] = layer(o)
    o["log_fx_fo"] = xray_ratio(o.evidence_json)
    return o


def xray_ratio(evidence: pd.Series) -> pd.Series:
    """log fX/fopt of rule XRAY-001 (NaN without an X-ray counterpart)."""
    find = lambda e: next((x["value"] for x in json.loads(e) if x.get("class") == "FEATURE:xray_log_fx_fo"), np.nan) if isinstance(e, str) else np.nan  # noqa: E731
    return evidence.map(find).astype(float)


def xray_luminosity(flux: pd.Series, z: pd.Series, gamma: float = 1.8) -> pd.Series:
    """Rest-frame 0.5-10 keV luminosity (erg/s), power law of photon index ``gamma``, no absorption correction."""
    from astropy import units as u
    from astropy.cosmology import FlatLambdaCDM

    ok = (z > 0.002) & flux.notna()
    out = pd.Series(np.nan, index=z.index)
    d = FlatLambdaCDM(H0=70, Om0=0.3).luminosity_distance(z[ok].to_numpy(float)).to(u.cm).value
    out[ok] = 4 * np.pi * d**2 * flux[ok] * (1 + z[ok]) ** (gamma - 2)
    return out


def layer(o: pd.DataFrame) -> pd.Series:
    """Where an object that is not labelled QSO stopped being one: before the priors, by the priors, or by a label rule ('' for a QSO label)."""
    first = lambda cols: o[cols].fillna(-1).to_numpy(float).argmax(1) == CLASSES.index("QSO")  # noqa: E731
    before, after = first([f"p_{c.lower()}_training_prior" for c in CLASSES]), first([f"likelihood_{c.lower()}" for c in CLASSES])
    out = np.where(~before, "evidence", np.where(~after, "prior", "rule"))
    return pd.Series(np.where(o.primary_class.eq("QSO"), "", out), index=o.index)


def nearest_r(target_r: float, pool: pd.DataFrame) -> list[int]:
    """Index of the N_DONORS objects of the pool closest in r (ties: table order)."""
    return list((pool.std_mag__ls_r - target_r).abs().sort_values(kind="stable").index[:N_DONORS])


# ------------------------------------------------------------------ replacements in the stage-2 table (text cells)
def value(row: dict, c: str) -> float:
    try:
        return float(row.get(c, ""))
    except ValueError:
        return float("nan")


def put(row: dict, prefix: str, name: str, new) -> None:
    """Writes a number or a text into the catalogue column and, where the table repeats it without the prefix, there too.  A cell without a measurement stays empty."""
    new = "" if isinstance(new, float) and not np.isfinite(new) else str(new)
    old = row.get(prefix + name, "")
    for c in (prefix + name, name):
        if c in row and row[c] != "" and (c != name or row[c] == old):
            row[c] = new


def magnitude(row: dict, c: str) -> float:
    v = value(row, c)
    return v if 0 < v < 40 else float("nan")


def set_shape(t: dict, d: dict) -> dict:
    """The target with the shape of the donor: Tractor model and fit quality, PSF - Kron per band and the SDSS type.  The PSF magnitudes stay.  The epoch scatter of the PS1
    PSF magnitudes of a resolved source follows the seeing and is no variability; the pipeline reads it for point sources only, so it is removed where the target was not one."""
    out = dict(t)
    for c in LS_SHAPE:
        put(out, LS, c, d.get(LS + c, ""))
    for b in "grizy":
        psf = magnitude(t, f"{PS}{b}MeanPSFMag")
        put(out, PS, f"{b}MeanKronMag", psf - (magnitude(d, f"{PS}{b}MeanPSFMag") - magnitude(d, f"{PS}{b}MeanKronMag")))
    put(out, SD, "type", d.get(SD + "type", ""))
    if t.get(LS + "type", "").strip() != "PSF":
        for b in "gri":
            put(out, PS, f"{b}MeanPSFMagStd", "")
    return out


def set_colour(t: dict, d: dict) -> dict:
    """The target with the colours of the donor at its own r: Legacy Surveys fluxes (dereddened ratio to r), PS1 PSF magnitudes (Kron follows) and AllWISE magnitudes.  Errors stay."""
    out = dict(t)
    dered = lambda row, b: value(row, f"{LS}flux_{b}") / value(row, f"{LS}mw_transmission_{b}")  # noqa: E731
    ratio = dered(t, "r") / dered(d, "r")
    for b in ("g", "i", "z", "w1", "w2"):
        put(out, LS, f"flux_{b}", dered(d, b) * ratio * value(t, f"{LS}mw_transmission_{b}"))
    shift = magnitude(t, f"{PS}rMeanPSFMag") - magnitude(d, f"{PS}rMeanPSFMag")
    for b in "gizy":
        old, new = magnitude(t, f"{PS}{b}MeanPSFMag"), magnitude(d, f"{PS}{b}MeanPSFMag") + shift
        put(out, PS, f"{b}MeanPSFMag", new)
        put(out, PS, f"{b}MeanKronMag", magnitude(t, f"{PS}{b}MeanKronMag") + new - old)
    for b in "123":
        put(out, AW, f"W{b}mag", magnitude(d, f"{AW}W{b}mag") - 2.5 * float(np.log10(ratio)))
    return out


EDITS = {"shape": set_shape, "colour": set_colour, "both": lambda t, d: set_colour(set_shape(t, d), d), "reverse": set_shape}


def plan(o: pd.DataFrame) -> pd.DataFrame:
    """One row per replacement: target, donor (indices of ``o``) and what is replaced."""
    quasars = o[o.A & o.primary_class.eq("QSO") & o.ls_type.eq("PSF")]
    galaxies = o[o.primary_class.eq("GALAXY") & o.xray.eq("") & ~o.specz_kind.isin(("BROAD", "BROAD_AUTO")) & o.ls_type.isin(EXTENDED)]
    missed = o.B & o.primary_class.ne("QSO")
    jobs = {"shape": (missed | o.primary_class.eq("GALAXY"), quasars), "colour": (missed, quasars), "both": (missed, quasars),
            "reverse": (o.B & o.primary_class.eq("QSO") & o.ls_type.eq("PSF"), galaxies)}
    rows = [(i, d, what, k) for what, (which, pool) in jobs.items() for i in o.index[which] for k, d in enumerate(nearest_r(o.std_mag__ls_r[i], pool))]
    return pd.DataFrame(rows, columns=["target", "donor", "what", "k"])


# ------------------------------------------------------------------ stages 3-5 on the replaced rows
def _stage(name: str):
    spec = importlib.util.spec_from_file_location("aig_" + name[:2], PRE / name)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def classify(table: pd.DataFrame, density: dict) -> pd.DataFrame:
    """Stages 3-5 on a stage-2 table; ``density``: Gaia source density by the object id before '#'."""
    s3, s4, s5 = (_stage(n) for n in ("03_extract_features.py", "04_build_evidence.py", "05_likelihood_vectors.py"))
    s5.QSO_OPT.local_density = lambda df: np.array([density[str(i).split("#")[0]] for i in df.object_id], dtype=float)
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        table.to_csv(w / "integrated_objects.csv", index=False)
        s3.run(w / "integrated_objects.csv", PRE / "classification_rules.csv", w / "features.csv")
        s4.run(w / "features.csv", PRE / "classification_rules.csv", w / "evidence.csv")
        s5.run(w / "evidence.csv", w / "likelihood_vectors.csv", s5.MODEL_PATH, None, False)
        return stage5(w)


def stage5(work: Path) -> pd.DataFrame:
    """The stage-5 table with the numbers exactly as written: the default parser of pandas can be off in the last bit, which already changes a probability."""
    return pd.read_csv(work / "likelihood_vectors.csv", low_memory=False, usecols=lambda c: c in KEEP, float_precision="round_trip")


def differences(a: pd.DataFrame, b: pd.DataFrame) -> list[str]:
    """Object ids whose label, secondary label, status or probabilities differ between two stage-5 tables with the same ids."""
    a, b = a.set_index("object_id"), b.set_index("object_id").reindex(a.object_id)
    bad = np.zeros(len(a), bool)
    for c in SAME:
        x, y = a[c], b[c]
        bad |= (~((x == y) | (x.isna() & y.isna()))).to_numpy()
    return list(a.index[bad])


def one_field(args) -> tuple[str, pd.DataFrame, list[str]]:
    field, work, base_ids, jobs, donors = args
    table = text(work / "integrated_objects.csv", set(base_ids))
    rows = {r["object_id"]: r for r in table.to_dict("records")}
    new = []
    for j in jobs.itertuples():
        r = EDITS[j.what](rows[j.target_id], donors[j.donor])
        r["object_id"] = f"{j.target_id}#{j.what}{j.k}"
        new.append(r)
    before = stage5(work)
    before = before[before.object_id.isin(rows)].reset_index(drop=True)
    after = classify(pd.concat([table, pd.DataFrame(new, columns=table.columns)], ignore_index=True), dict(zip(before.object_id, before.prior_gaia_density)))
    changed = after.object_id.str.contains("#")
    return field, after[changed].reset_index(drop=True), differences(before, after[~changed])


def counterfactuals(o: pd.DataFrame, runs: Path, jobs: int) -> pd.DataFrame:
    p = plan(o)
    p["field"], p["target_id"] = o.field.to_numpy()[p.target], o.object_id.to_numpy()[p.target]
    donors, tasks = {}, []
    for f, g in o.loc[sorted(set(p.donor))].groupby("field"):
        t = {r["object_id"]: r for r in text(runs / f / "w" / "integrated_objects.csv", set(g.object_id)).to_dict("records")}
        donors |= {i: t[k] for i, k in zip(g.index, g.object_id)}
    for f, g in o.groupby("field"):
        q = p[p.field.eq(f)]
        tasks.append((f, runs / f / "w", list(g.object_id), q, {i: donors[i] for i in set(q.donor)}))
    out = []
    with ProcessPoolExecutor(jobs) as ex:
        for f, d, bad in ex.map(one_field, tasks):
            if bad:
                raise SystemExit(f"{f}: {len(bad)} unchanged objects came out differently ({bad[:5]}); the replacement run cannot be trusted")
            out.append(d.assign(field=f))
    r = pd.concat(out, ignore_index=True)
    key = r.object_id.str.extract(r"^(?P<target_id>.*)#(?P<what>[a-z]+)(?P<k>\d+)$")
    r = r.assign(target_id=key.target_id, what=key.what, k=key.k.astype(int))[["field", "target_id", "what", "k", "primary_class", "p_qso", "p_qso_training_prior"]]
    r = p.merge(r, on=["field", "target_id", "what", "k"], validate="one_to_one")
    if len(r) != len(p):
        raise SystemExit("a replaced row is missing from the result")
    return r


def votes(r: pd.DataFrame, o: pd.DataFrame) -> pd.DataFrame:
    """Per object and replacement: how many of the N_DONORS runs gave QSO."""
    n = r.assign(q=r.primary_class.eq("QSO")).pivot_table(index="target", columns="what", values="q", aggfunc="sum")
    return n.reindex(index=o.index, columns=list(EDITS)).add_prefix("n_")


# ------------------------------------------------------------------ marks and summary
def marks(o: pd.DataFrame) -> pd.DataFrame:
    """The candidate secondary readings of a GALAXY label."""
    g = o.primary_class.eq("GALAXY")
    return pd.DataFrame({"F1": g & o.secondary_class.eq("QSO"), "F2": g & (o.p_qso >= F2_P), "F3": g & (o.n_shape >= MAJORITY)})


def mark_result(o: pd.DataFrame, m: pd.Series) -> dict:
    lost = o.primary_class.eq("GALAXY")
    kinds = {"B": o.B, "B_or_type2": o.B | o.xray.eq("TYPE2")}
    return {"marked": int(m.sum()), "per_deg2": round(float(m.sum() / area_deg2()), 1), "recovers_A": B.rate(int((m & o.A).sum()), int((lost & o.A).sum())),
            "recovers_B": B.rate(int((m & o.B).sum()), int((lost & o.B).sum())), **{f"purity_{k}": B.rate(int((m & v).sum()), int(m.sum())) for k, v in kinds.items()}}


def area_deg2() -> float:
    return len(MX.FIELDS) * np.pi * ((B.RADIUS_ARCMIN - B.EDGE_ARCMIN) / 60) ** 2


def quantiles(v: pd.Series) -> dict:
    v = v.dropna()
    return {"n": int(len(v)), **({q: round(float(v.quantile(p)), 3) for q, p in (("q25", 0.25), ("median", 0.5), ("q75", 0.75))} if len(v) else {})}


def training(path: Path = TRAIN) -> dict:
    t = pd.read_csv(path, usecols=["spectype", "p_morphtype", "p_flux_r"])
    t = t[t.p_flux_r > 10 ** ((22.5 - R_MAX) / 2.5)]
    q, e = t.spectype.eq("QSO"), t.p_morphtype.str.strip().isin(EXTENDED)
    return {"rows": int(len(t)), "extended_among_qso": B.rate(int((q & e).sum()), int(q.sum())), "qso_among_extended": B.rate(int((q & e).sum()), int(e.sum()))}


def summary(o: pd.DataFrame) -> dict:
    qso, gal = o.primary_class.eq("QSO"), o.primary_class.eq("GALAXY")
    s = {"objects": int(len(o)), "area_deg2": round(area_deg2(), 4), "truth": {}, "replacement": {}, "physics": {}}
    for n in "AB":
        t = o[n]
        s["truth"][n] = {"objects": int(t.sum()), "recall": B.rate(int((t & qso).sum()), int(t.sum())), "missed_as": o.primary_class[t & ~qso].value_counts().to_dict(),
                         "missed_layer": o.layer[t & ~qso].value_counts().to_dict(), "missed_as_galaxy_layer": o.layer[t & gal].value_counts().to_dict(),
                         "missed_as_galaxy_type": o.ls_type[t & gal].value_counts().to_dict(), "found_type": o.ls_type[t & qso].value_counts().to_dict()}
        s["replacement"][n] = {w: B.rate(int((o[f"n_{w}"][t & gal] >= MAJORITY).sum()), int((t & gal).sum())) for w in ("shape", "colour", "both")}
        r = t & qso & o.n_reverse.notna()
        s["replacement"][n]["reverse_still_qso"] = B.rate(int((o.n_reverse[r] >= MAJORITY).sum()), int(r.sum()))
        for k, w in (("found", t & qso), ("missed_as_galaxy", t & gal)):
            lx = o.lx[w]
            s["physics"][f"{n}_{k}"] = {"z": quantiles(o.z[w]), "r": quantiles(o.std_mag__ls_r[w]), "log_lx": quantiles(np.log10(lx)),
                                        "quasar_lx": B.rate(int((lx >= QUASAR_LX).sum()), int(lx.notna().sum()))}
    s["other_galaxies_become_qso_by_shape"] = B.rate(int((gal & ~o.B & (o.n_shape >= MAJORITY)).sum()), int((gal & ~o.B).sum()))
    s["marks"] = {k: mark_result(o, v) for k, v in marks(o).items()}
    s["p_qso_thresholds"] = {str(p): mark_result(o, gal & (o.p_qso >= p)) for p in THRESHOLDS}
    s["training"] = training()
    x = gal & (o.log_fx_fo >= AGN_FXFO)
    known = x & o.lx.notna()
    bins = {"<1e43": (0, 1e43), "1e43-1e44": (1e43, 1e44), ">=1e44": (1e44, np.inf)}
    s["post_hoc"] = {
        "F4 X-ray": mark_result(o, x) | {"agn_luminosity": B.rate(int((o.lx[known] >= AGN_LX).sum()), int(known.sum())), "xray_types": o.xray[x].replace("", "none").value_counts().to_dict()},
        "F2 or F4": mark_result(o, x | (gal & (o.p_qso >= F2_P))),
        "p_qso >= 0.1, any label but QSO": {"marked": int((~qso & (o.p_qso >= F2_P)).sum()), "labels": o.primary_class[~qso & (o.p_qso >= F2_P)].value_counts().to_dict(),
                                            **{n: int((~qso & (o.p_qso >= F2_P) & o[n]).sum()) for n in "AB"}},
        "recall_by_lx": {n: {k: B.rate(int((o[n] & qso & o.lx.between(*v, inclusive="left")).sum()), int((o[n] & o.lx.between(*v, inclusive="left")).sum())) for k, v in bins.items()} for n in "AB"},
    }
    return s


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("runs", "specz", "surveys", "out"):
        p.add_argument(f"--{k}", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    t0 = RI.start()
    o = sample(a.runs, a.specz, a.surveys)
    r = counterfactuals(o, a.runs, a.jobs)
    o = o.join(votes(r, o)).join(marks(o.join(votes(r, o))))
    s = summary(o)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "summary.json").write_text(json.dumps(s, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    o = o.drop(columns=[c for c in o if c.startswith((LS, B.G))])
    o[o.B].to_csv(a.out / "objects.csv", index=False)
    o["F4"] = o.primary_class.eq("GALAXY") & (o.log_fx_fo >= AGN_FXFO)
    o[(o.F1 | o.F2 | o.F3 | o.F4) & ~o.B].drop(columns="evidence_json").to_csv(a.out / "marks.csv", index=False)
    RI.write(a.out, inputs=[TRAIN, MX.TRUTH, a.specz, a.surveys, *(a.runs / f / "w" / "classified_objects.csv" for f in MX.FIELDS)], t0=t0, note="agn_in_galaxy (exploratory, development fields)")
    print(json.dumps(s, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

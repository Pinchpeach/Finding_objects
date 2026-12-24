#!/usr/bin/env python3
"""Purity of the r < 22 QSO labels at the real sky mix, against existing methods on the same objects (goal G1, 2.69.x).

Definitions, thresholds and the order of work: ``cosmos_xray_agn/PREREG_BRIGHT_QSO_PURITY_2026-12-24.md``.  In short: the deep COSMOS
fields are complete samples of the sky (no target selection), and the Chandra COSMOS Legacy type-1 AGN (Marchesi et al. 2016, ApJ 817, 34)
are a truth that was not selected by optical colour.  So the share of QSO labels that are type-1 AGN is a purity at the real sky mix (a
lower limit: X-ray-weak quasars count as wrong).

Two sets of fields.  ``dev`` = deep_cosmos_1-9 (used in development).  ``confirm`` = deep_cosmos_10-26, refused unless the lock file
matches (pre-registration, this tool, truth, field list, classifier files) and an approval note is given; it is scored once.

    python v2/benchmark/score_bright_qso.py classify --set dev --tars DIR --runs RUNS [--jobs 4] [--no-xray]
    python v2/benchmark/score_bright_qso.py score    --set dev --runs RUNS --out OUT         # confirm: fixed output directory
    python v2/benchmark/score_bright_qso.py rescore  --objects OUT/objects.csv.gz        # the same metrics from the committed table
    python v2/benchmark/score_bright_qso.py lock                                          # writes the lock file

``--tars`` holds deep_cosmos_N.tar.gz from the validation-data branch; every archive is checked against its git blob id (BLOBS).

Existing methods (the comparison is only as good as its strongest rival, so each is the published form, not a weakened one):
  dsc     Gaia DR3 DSC-Combmod: quasar probability above the galaxy one and above the summed star, white-dwarf and binary one
          (the definition of PREREG_M2_SCORING_2026-12-07 sect. 3.3).
  assef   Legacy Surveys PSF and the 75 %-reliability AllWISE cut of Assef et al. 2018 (ApJS 234, 23; eq. 4: alpha, beta, gamma =
          0.486, 0.092, 13.07) with W2 S/N > 5.  R75 and not R90: on the dev fields it finds more at a similar purity.  The AllWISE source is the
          nearest one within 2" in the raw file, not the one our association chose: a rival must not lose to our cross-matching.
  desi    the DESI quasar colour cuts on the same Legacy Surveys photometry (desitarget ``isQSO_cuts``/``isQSO_colors``, south; Yeche et al.
          2020, RNAAS 4, 179; Chaussidon et al. 2023, ApJ 944, 107 describe the random forest that replaced them).
Reported but not judged: ``assef90`` (alpha, beta, gamma = 0.650, 0.153, 13.86) and ``stern`` (PSF and W1-W2 >= 0.8, Stern et al. 2012, no S/N gate).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(HERE))
import measure_cosmos_xray_agn as MX  # noqa: E402  (truth types, Wilson interval, dev fields)
import run_info as RI  # noqa: E402

DATA = HERE / "cosmos_xray_agn"
PREREG = DATA / "PREREG_BRIGHT_QSO_PURITY_2026-12-24.md"
LOCK = DATA / "BRIGHT_QSO_LOCK.json"
FIELDS_2 = HERE / "deep_cosmos_fields_2.csv"
RADIUS_ARCMIN, EDGE_ARCMIN, MATCH_ARCSEC, ALLWISE_ARCSEC = 6.0, 0.25, 1.0, 2.0
BINS = {"r<22": (-math.inf, 22.0), "22-23": (22.0, 23.0), "23-24": (23.0, 24.0), "r>=24 or none": (24.0, None)}
JUDGED = ("dsc", "assef", "desi")
METHODS = JUDGED + ("assef90", "stern")
MIN_PURITY, MIN_PURITY_LOW, MIN_RECALL = 0.85, 0.75, 0.75  # R1, R2
P_MAX, PURITY_MARGIN = 0.01, 0.10  # R3
SHALLOW_ARCMIN, SHALLOW_MAX = 3.0, 4  # a label with at most 4 Chandra counterparts within 3' (dev median 18)
BOOT_N, BOOT_SEED = 10_000, 20261224
G, L = "gaia_dr3__classprob_dsc_combmod_", "desi_legacy_surveys_dr10__"
AW = ("RAJ2000", "DEJ2000", "W1mag", "W2mag", "e_W2mag")  # columns of the raw AllWISE file
XRAY_FILES = ("chandra", "xmm", "erosita")
CORE = ("object_id", "ra", "dec", "parent_object_id", "primary_class", "std_mag__ls_r", "p_qso", "run_archives_missing")
LS_NEEDED = tuple(L + c for c in ("type", "maskbits")) + tuple(
    L + f"{k}_{b}" for b in ("g", "r", "z", "w1", "w2") for k in ("flux", "mw_transmission")
) + tuple(L + f"flux_ivar_{b}" for b in ("w1", "w2")) + tuple(L + f"nobs_{b}" for b in ("g", "r", "z"))
# everything pipeline.py loads (host_groups.py sets the sample, detection_quality.py can change a class); tests and documents do not change a label
CODE_DIRS = ("v2/Preprocess/", "v2/Classifier/")
CONFIRM_OUT = DATA / "results_2026-12-24_g1"

# git blob ids of the archives on the validation-data branch (deep_cosmos1/45325505343, deep_cosmos2/45322742717)
BLOBS = json.loads((DATA / "deep_cosmos_blobs.json").read_text()) if (DATA / "deep_cosmos_blobs.json").exists() else {}


# ------------------------------------------------------------------ inputs
def field_centres(which: str) -> dict[str, tuple[float, float]]:
    if which == "dev":
        return dict(MX.FIELDS)
    f = pd.read_csv(FIELDS_2)
    return {n: (float(a), float(d)) for n, a, d in zip(f.name, f.ra, f.dec)}


def git_blob_id(path: Path) -> str:
    h = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as fh:
        for part in iter(lambda: fh.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def load_truth(path: Path = MX.TRUTH) -> pd.DataFrame:
    """Chandra COSMOS Legacy sources at the position of the optical/IR counterpart (the X-ray position where none is given)."""
    t = pd.read_csv(path)
    t["ra"] = t.RAOdeg.fillna(t.RAJ2000)
    t["dec"] = t.DEOdeg.fillna(t.DEJ2000)
    t["ttype"] = MX.truth_type(t)
    return t


def load_field(path: Path, field: str, centre: tuple[float, float]) -> pd.DataFrame:
    """Independent objects of one classified field within RADIUS - EDGE of the centre, with the columns the methods need."""
    head = pd.read_csv(path, nrows=0).columns
    missing = [c for c in CORE + LS_NEEDED if c not in head]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    o = pd.read_csv(path, low_memory=False, usecols=[c for c in head if c in CORE or c in LS_NEEDED or c.startswith(G)])
    keep = o.parent_object_id.isna() & (MX.sep_arcsec(centre[0], centre[1], o.ra, o.dec) <= (RADIUS_ARCMIN - EDGE_ARCMIN) * 60)
    o = o[keep].reset_index(drop=True)
    o.insert(0, "field", field)
    return o


def in_bin(r: pd.Series, name: str) -> pd.Series:
    lo, hi = BINS[name]
    return ~(r < lo) if hi is None else (r >= lo) & (r < hi)  # the last bin also holds objects without r


# ------------------------------------------------------------------ truth
def nearest(o: pd.DataFrame, ra, dec, radius: float) -> pd.DataFrame:
    """For the objects with a catalogue source within ``radius`` arcsec: ``src`` = position of the nearest source, ``dup`` = another object is nearer to that source."""
    if not len(o) or not len(ra):
        return pd.DataFrame({"src": pd.Series(dtype=int), "sep": pd.Series(dtype=float), "dup": pd.Series(dtype=bool)})
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    i, s, _ = SkyCoord(o.ra.to_numpy() * u.deg, o.dec.to_numpy() * u.deg).match_to_catalog_sky(SkyCoord(np.asarray(ra, float) * u.deg, np.asarray(dec, float) * u.deg))
    m = pd.DataFrame({"src": i, "sep": s.arcsec}, index=o.index)
    m = m[m.sep <= radius].sort_values("sep", kind="stable")
    return m.assign(dup=m.src.duplicated())


def truth_pairs(o: pd.DataFrame, t: pd.DataFrame) -> pd.Series:
    """Truth type of the nearest Chandra counterpart within MATCH_ARCSEC, '' without one, 'DUP' for the farther of two objects on one source."""
    out = pd.Series("", index=o.index, dtype=object)
    m = nearest(o, t.ra, t.dec, MATCH_ARCSEC)
    out[m.index] = np.where(m.dup, "DUP", t.ttype.to_numpy()[m.src.to_numpy(int)])
    return out


def allwise_photometry(o: pd.DataFrame, aw: pd.DataFrame) -> pd.DataFrame:
    """W1, W2 and the W2 error of the nearest raw AllWISE source within ALLWISE_ARCSEC (of two objects on one source, the nearer one gets it)."""
    out = pd.DataFrame(np.nan, index=o.index, columns=["W1mag", "W2mag", "e_W2mag"])
    m = nearest(o, aw.RAJ2000, aw.DEJ2000, ALLWISE_ARCSEC)
    m = m[~m.dup]
    out.loc[m.index] = aw[list(out)].to_numpy(float)[m.src.to_numpy(int)]
    return out


def chandra_neighbours(o: pd.DataFrame, t: pd.DataFrame) -> np.ndarray:
    """Number of Chandra sources within SHALLOW_ARCMIN: how deep the truth is around an object (3' on the sky, X-ray positions)."""
    return np.array([int((MX.sep_arcsec(a, d, t.RAJ2000, t.DEJ2000) <= SHALLOW_ARCMIN * 60).sum()) for a, d in zip(o.ra, o.dec)], dtype=int)


# ------------------------------------------------------------------ existing methods
def _num(o: pd.DataFrame, c: str) -> pd.Series:
    return pd.to_numeric(o[c], errors="coerce") if c in o else pd.Series(np.nan, index=o.index)


def assef_cut(w2: pd.Series, alpha: float, beta: float, gamma: float) -> np.ndarray:
    """W1-W2 limit of Assef et al. 2018, eq. 4 (Vega): alpha for W2 <= gamma, alpha exp(beta (W2 - gamma)^2) beyond."""
    return alpha * np.exp(beta * np.clip(w2 - gamma, 0, None) ** 2)


def desi_colour(o: pd.DataFrame) -> pd.Series:
    """desitarget ``isQSO_cuts`` (south): dereddened grz + W1W2 colour box without the stellar locus, PSF, W1 S/N > 4, W2 S/N > 2, observed in grz, not masked."""
    g, r, z, w1, w2 = (_num(o, L + f"flux_{b}") / _num(o, L + f"mw_transmission_{b}") for b in ("g", "r", "z", "w1", "w2"))
    f = lambda m: 10 ** (m / 2.5)  # noqa: E731
    w, grz = 0.75 * w1 + 0.25 * w2, (g + 0.8 * r + 0.5 * z) / 2.3
    q = (r < f(22.5 - 17.5)) & (r > f(22.5 - 22.7)) & (grz < f(22.5 - 17.0))
    q &= (r < g * f(1.3)) & (z > r * f(-0.4)) & (z < r * f(1.1)) & (w2 > w1 * f(-0.4)) & (w * g > z * grz * f(-1.0))
    rc, zc = r.clip(lower=0), z.clip(lower=0)
    locus = (r > g * f(0.20)) & (rc**2.53 > g * zc**1.53 * f(0.10)) & (rc**2.53 < g * zc**1.53 * f(0.30)) & (w2 < w1 * f(0.3))
    snr = lambda b: _num(o, L + f"flux_{b}") * np.sqrt(_num(o, L + f"flux_ivar_{b}"))  # noqa: E731
    seen = (_num(o, L + "nobs_g") > 0) & (_num(o, L + "nobs_r") > 0) & (_num(o, L + "nobs_z") > 0)
    clean = (_num(o, L + "maskbits").fillna(0).astype("int64") & (2**1 | 2**12 | 2**13)) == 0  # BRIGHT, GALAXY, CLUSTER
    return q & ~locus & (snr("w1") > 4) & (snr("w2") > 2) & seen & clean & is_psf(o)


def is_psf(o: pd.DataFrame) -> pd.Series:
    return o[L + "type"].astype("string").str.strip().eq("PSF").fillna(False).astype(bool)


def methods(o: pd.DataFrame, aw: pd.DataFrame) -> pd.DataFrame:
    """One boolean column per existing method; an object without the data a method needs is not selected (a miss).  ``has_<method>`` says whether it has the data.
    ``aw``: ``allwise_photometry`` of the same objects."""
    q, gal = _num(o, G + "quasar"), _num(o, G + "galaxy")
    star = _num(o, G + "star") + _num(o, G + "whitedwarf").fillna(0) + _num(o, G + "binarystar").fillna(0)
    w1, w2, psf = aw.W1mag, aw.W2mag, is_psf(o)
    det = (1.0857 / aw.e_W2mag) > 5
    out = {
        "dsc": (q > gal) & (q > star),
        "assef": psf & det & ((w1 - w2) > assef_cut(w2, 0.486, 0.092, 13.07)),
        "desi": desi_colour(o),
        "assef90": psf & det & ((w1 - w2) > assef_cut(w2, 0.650, 0.153, 13.86)),
        "stern": psf & ((w1 - w2) >= 0.8),
        "has_dsc": q.notna(),
        "has_assef": det,
        "has_desi": (pd.concat([_num(o, L + f"nobs_{b}") for b in ("g", "r", "z")], axis=1) > 0).all(axis=1) & (pd.concat([_num(o, L + f"flux_ivar_{b}") for b in ("w1", "w2")], axis=1) > 0).all(axis=1),
    }
    return pd.DataFrame({k: v.fillna(False).astype(bool) for k, v in out.items()}, index=o.index)


# ------------------------------------------------------------------ metrics
def exact_mcnemar(b: int, c: int) -> float:
    from scipy.stats import binomtest

    return 1.0 if b + c == 0 else float(binomtest(min(b, c), b + c, 0.5).pvalue)


def rate(k: int, n: int) -> dict:
    lo, hi = MX.wilson(k, n)
    return {"k": int(k), "n": int(n), "value": round(k / n, 4) if n else None, "low": lo if n else None, "high": hi if n else None}


def wilson_low(k: int, n: int, z: float = 1.96) -> float:
    """Lower end of the Wilson interval of ``MX.wilson``, not rounded."""
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def top_n(d: pd.DataFrame, n: int) -> pd.Series:
    """The n objects with the highest p_qso (ties: object order in the table): our ranking read to the length of another method's list.  Where that list is
    longer than ours, this goes on past our labels to objects we call something else."""
    s = pd.Series(False, index=d.index)
    s[d.p_qso.fillna(-1.0).sort_values(ascending=False, kind="stable").index[:n]] = True
    return s


def compare(d: pd.DataFrame, m: str) -> dict:
    """Our labels against method ``m``: at our own working point, with our ranking read to the same number of objects, and among the type-1 AGN that have the data ``m`` needs."""
    t, us, them = d.truth.eq("TYPE1"), d.ours, d[m]
    n = int(them.sum())
    top = top_n(d, n)
    pair = lambda x: (int((x & t & ~them).sum()), int((them & t & ~x).sum()))  # noqa: E731
    (b, c), (b2, c2) = pair(us), pair(top)
    pu, pm = (us & t).sum() / max(int(us.sum()), 1), (them & t).sum() / max(n, 1)
    r = {
        "purity": rate(int((them & t).sum()), n), "recall": rate(int((them & t).sum()), int(t.sum())),
        "default_only_ours": b, "default_only_theirs": c, "default_p": exact_mcnemar(b, c),
        "same_n_hits_ours": int((top & t).sum()), "same_n_hits_theirs": int((them & t).sum()),
        "same_n_only_ours": b2, "same_n_only_theirs": c2, "same_n_p": exact_mcnemar(b2, c2),
        "same_n_goes_past_our_labels": n > int(us.sum()), "purity_difference": round(float(pu - pm), 4),
    }
    if f"has_{m}" in d:
        h = d[f"has_{m}"]
        b3, c3 = pair(us & h)[0], pair(us)[1]  # what the method selects has its data by definition
        r["with_data"] = {"type1": int((t & h).sum()), "hits_ours": int((us & t & h).sum()), "hits_theirs": int((them & t).sum()), "only_ours": b3, "only_theirs": c3, "p": exact_mcnemar(b3, c3),
                          "objects_by_field": {f: int(k) for f, k in h.groupby(d.field, sort=False).sum().items()}}
    return r


def verdict(r: dict) -> str:
    """R3 for one method, or ``not judged`` where the method could not work: no object with its data in some field, or an empty list."""
    if r["purity"]["n"] == 0 or min(r["with_data"]["objects_by_field"].values()) == 0:
        return "not judged"
    return verdict_against(r)


def verdict_against(r: dict) -> str:
    """``better``: more true objects in a list of the same length (p < P_MAX) without being significantly worse at our working point; or more true objects at
    our working point (p < P_MAX), no fewer at the same length, and a purity not more than PURITY_MARGIN lower.  ``worse`` is the mirror image."""
    b, c, p, h, k, q, dp = (r[x] for x in ("default_only_ours", "default_only_theirs", "default_p", "same_n_hits_ours", "same_n_hits_theirs", "same_n_p", "purity_difference"))
    win, loss = b > c and p < P_MAX, b < c and p < P_MAX
    if (h > k and q < P_MAX and not loss) or (win and h >= k and dp >= -PURITY_MARGIN):
        return "better"
    if (h < k and q < P_MAX and not win) or (loss and h <= k and dp <= PURITY_MARGIN):
        return "worse"
    return "no difference shown"


def bootstrap(d: pd.DataFrame, n: int = BOOT_N, seed: int = BOOT_SEED) -> dict:
    """Percentile intervals of purity and recall from resampling whole fields."""
    t = d.truth.eq("TYPE1")
    g = pd.DataFrame({"hit": d.ours & t, "lab": d.ours, "t": t, "f": d.field}).groupby("f").sum().astype(int)
    i = np.random.default_rng(seed).integers(0, len(g), (n, len(g)))
    s = {c: g[c].to_numpy()[i].sum(1) for c in g}
    q = lambda a, b: [round(float(x), 4) for x in np.percentile(a[b > 0] / b[b > 0], [2.5, 97.5])] if (b > 0).any() else None  # noqa: E731
    return {"purity": q(s["hit"], s["lab"]), "recall": q(s["hit"], s["t"])}


def metrics(d: pd.DataFrame) -> dict:
    """All numbers of the pre-registration from the object table (columns field, r_bin, truth, ours, p_qso, one per method, n_chandra_3arcmin)."""
    out: dict = {"bins": {}, "duplicates_dropped": int(d.truth.eq("DUP").sum())}
    d = d[~d.truth.eq("DUP")]
    for name in BINS:
        x = d[d.r_bin.eq(name)]
        t = x.truth.eq("TYPE1")
        k = int((x.ours & t).sum())
        out["bins"][name] = {"type1": int(t.sum()), "labels": int(x.ours.sum()), "purity": rate(k, int(x.ours.sum())), "recall": rate(k, int(t.sum())),
                             "labels_by_truth": {a or "no X-ray": int(b) for a, b in x[x.ours].truth.value_counts().sort_index().items()},
                             "methods": {m: compare(x, m) for m in METHODS}}
    x = d[d.r_bin.eq("r<22")]
    t, b = x.truth.eq("TYPE1"), out["bins"]["r<22"]
    for m in JUDGED:
        b["methods"][m]["verdict"] = verdict(b["methods"][m])
    graded = x.ours & ~x.truth.isin(["", "TYPE2", "UNKNOWN"])
    deep = x.n_chandra_3arcmin > SHALLOW_MAX
    out["descriptive"] = {
        "bootstrap_fields": bootstrap(x),
        "purity_without_type2_unknown_unmatched": rate(int((x.ours & t).sum()), int(graded.sum())),
        "purity_deep_xray_only": rate(int((x.ours & t & deep).sum()), int((x.ours & deep).sum())),
        "by_field": {f: [int((y.ours & y.truth.eq("TYPE1")).sum()), int(y.ours.sum()), int(y.truth.eq("TYPE1").sum())] for f, y in x.groupby("field", sort=False)},
    }
    out["rules"] = judge(b)
    return out


def judge(b: dict) -> dict:
    """R1-R3 of the pre-registration, from the counts (the printed values are rounded)."""
    p, r = b["purity"], b["recall"]
    r1 = p["n"] > 0 and p["k"] / p["n"] >= MIN_PURITY and wilson_low(p["k"], p["n"]) >= MIN_PURITY_LOW
    r2 = r["n"] > 0 and r["k"] / r["n"] >= MIN_RECALL
    r3 = {m: b["methods"][m]["verdict"] for m in JUDGED}
    return {"R1_purity": bool(r1), "R2_recall": bool(r2), "R3": r3, "R3_better_than_all": all(v == "better" for v in r3.values())}


# ------------------------------------------------------------------ lock
def is_code(path: str) -> bool:
    return (path.startswith(CODE_DIRS) or (path.startswith("v2/") and path.count("/") == 1 and path.endswith(".py"))) and "/tests/" not in path and not path.endswith(".md")


def code_listing(rev: str = "HEAD") -> str:
    """SHA-256 of ``git ls-tree`` of the classifier files."""
    r = subprocess.run(["git", "ls-tree", "-r", rev, "--", "v2/"], cwd=V2.parent, capture_output=True, text=True, check=True).stdout
    keep = [x for x in r.splitlines() if is_code(x.split("\t", 1)[1])]
    if not keep:
        raise RuntimeError("no classifier files in the listing")
    return hashlib.sha256("\n".join(keep).encode()).hexdigest()


def code_is_clean() -> bool:
    """No uncommitted or untracked file among the classifier files and the files of this measurement."""
    r = subprocess.run(["git", "status", "--porcelain", "-uall", "--no-renames", "--", "v2/"], cwd=V2.parent, capture_output=True, text=True, check=True).stdout
    own = lambda p: p.startswith(("v2/benchmark/cosmos_xray_agn/", "v2/benchmark/score_bright_qso.py", "v2/benchmark/measure_cosmos_xray_agn.py"))  # noqa: E731
    return not [x for x in r.splitlines() if is_code(x[3:].strip('"')) or own(x[3:].strip('"'))]


def current_hashes() -> dict:
    files = {"prereg": PREREG, "tool": Path(__file__), "truth_types": Path(MX.__file__), "truth": MX.TRUTH, "fields": FIELDS_2, "blobs": DATA / "deep_cosmos_blobs.json"}
    return {k: RI.sha256_file(p) for k, p in files.items()} | {"classifier_files": code_listing()}


def check_lock(lock: Path = LOCK) -> list[str]:
    """Why the confirmation set may not be opened ([] = it may)."""
    if not lock.exists():
        return ["no lock file"]
    want, have = json.loads(lock.read_text())["sha256"], current_hashes()
    return [f"{k} differs from the lock" for k in have if want.get(k) != have[k]] + ([] if code_is_clean() else ["uncommitted changes in the locked files"])


def guard(which: str, approval: str) -> None:
    if which != "confirm":
        return
    why = check_lock() + ([] if approval.strip() else ["no --approval note"])
    if why:
        raise SystemExit("confirmation fields stay closed: " + "; ".join(why))


# ------------------------------------------------------------------ commands
def classify(a) -> None:
    """Blind classification of the stored raw files with default switches (every V2_* variable of the shell is dropped) into a new directory."""
    from concurrent.futures import ThreadPoolExecutor

    if a.runs.exists() and any(a.runs.iterdir()):
        raise SystemExit(f"{a.runs} is not empty: old runs are never reused")
    t0 = RI.start()
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")} | {"V2_CACHE": "0", "OMP_NUM_THREADS": "1"}
    fields = field_centres(a.set)
    tars = {f: a.tars / f"{f}.tar.gz" for f in fields}
    bad = [f for f, p in tars.items() if not p.exists() or git_blob_id(p) != BLOBS.get(f)]
    if bad:
        raise SystemExit(f"archives missing or not the locked ones: {bad}")
    made_with = {"set": a.set, "variant": variant(a.no_xray), "classifier_files": code_listing(), "clean": code_is_clean()}

    def one(f: str) -> None:
        with tempfile.TemporaryDirectory(dir=a.runs) as td:
            td = Path(td)
            with tarfile.open(tars[f]) as z:
                z.extractall(td / "x", filter="data")
            raw = [p for p in (td / "x" / "raw").iterdir() if p.is_dir()]
            if len(raw) != 1:
                raise RuntimeError(f"{f}: {len(raw)} raw directories")
            (aw,) = raw[0].glob("allwise_ra*.csv")
            if a.no_xray:
                for k in XRAY_FILES:
                    (x,) = raw[0].glob(f"{k}_ra*.csv")
                    x.unlink()
            ra, dec = fields[f]
            subprocess.run([sys.executable, str(V2 / "pipeline.py"), "--raw-dir", str(raw[0]), "--ra", str(ra), "--dec", str(dec), "--radius", str(RADIUS_ARCMIN), "--work", str(td / "w")],
                           env=env, check=True, timeout=3600, stdout=subprocess.DEVNULL)
            dst = a.runs / f
            dst.mkdir()
            pd.read_csv(aw, usecols=list(AW)).to_csv(dst / "allwise.csv", index=False)
            shutil.move(td / "w" / "classified_objects.csv", dst / "classified_objects.csv")
        print(f, flush=True)

    a.runs.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        list(ex.map(one, fields))
    (a.runs / "made_with.json").write_text(json.dumps(made_with, indent=1) + "\n")  # last: a directory without it is not complete
    RI.write(a.runs, inputs=list(tars.values()), t0=t0, note=f"score_bright_qso classify, set {a.set}, {made_with['variant']}, approval: {a.approval or '-'}", env=env, replace_env=True)


def variant(no_xray: bool) -> str:
    return "no X-ray files" if no_xray else "default"


def check_runs(runs: Path, which: str) -> dict:
    """The record ``classify`` left, if it is complete, for this set, and made by the present classifier files."""
    f = runs / "made_with.json"
    if not f.exists():
        raise SystemExit(f"{runs}: no made_with.json (classification not finished, or not made by this tool)")
    w = json.loads(f.read_text())
    bad = [k for k, v in {"set": which, "classifier_files": code_listing()}.items() if w[k] != v] + ([] if w["clean"] or which == "dev" else ["uncommitted changes"])
    if bad:
        raise SystemExit(f"{runs}: not usable: {bad}")
    return w


def object_table(runs: Path, which: str) -> pd.DataFrame:
    """One row per independent object that is r < 22, or labelled QSO, or a type-1 AGN, or selected by a method, or high enough in our ranking of its bin to be in
    a list as long as a method's: all the metrics need."""
    t = load_truth()
    rows = []
    for f, c in field_centres(which).items():
        o = load_field(runs / f / "classified_objects.csv", f, c)
        aw = pd.read_csv(runs / f / "allwise.csv")
        r = pd.to_numeric(o.std_mag__ls_r, errors="coerce")
        d = o[["field", "object_id", "ra", "dec", "p_qso", "run_archives_missing"]].assign(ls_r=r, primary_class=o.primary_class, ours=o.primary_class.eq("QSO"), r_bin="", truth="")
        m = []
        for name in BINS:
            k = in_bin(r, name)
            d.loc[k, "r_bin"] = name
            d.loc[k, "truth"] = truth_pairs(o[k], t)
            m.append(methods(o[k], allwise_photometry(o[k], aw)))
        rows.append(pd.concat([d, pd.concat(m).loc[d.index]], axis=1))
    d = pd.concat(rows, ignore_index=True)
    keep = d.r_bin.eq("r<22") | d.ours | d.truth.ne("") | d[list(METHODS)].any(axis=1)
    for name in BINS:
        x = d[d.r_bin.eq(name) & d.truth.ne("DUP")]
        keep |= top_n(x, int(x[list(METHODS)].sum().max())).reindex(d.index, fill_value=False)
    d = d[keep].reset_index(drop=True)
    return d.assign(n_chandra_3arcmin=chandra_neighbours(d, t))


def score(a) -> None:
    w = check_runs(a.runs, a.set)
    if a.set == "confirm":
        out = CONFIRM_OUT / ("confirm" if w["variant"] == "default" else "confirm_no_xray")
        if a.out not in (None, out):
            raise SystemExit(f"the confirmation set is scored into {out} only")
        a.out = out
    if a.out is None:
        raise SystemExit("--out is needed")
    if (a.out / "metrics.json").exists():
        raise SystemExit(f"{a.out} already holds a score; the confirmation set is scored once")
    t0 = RI.start()
    d = object_table(a.runs, a.set)
    a.out.mkdir(parents=True, exist_ok=True)
    d.drop(columns="run_archives_missing").to_csv(a.out / "objects.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    res = metrics(read_objects(a.out / "objects.csv.gz"))
    missing = {f: sorted(x.run_archives_missing.dropna().astype(str).unique()) for f, x in d.groupby("field", sort=False)}
    (a.out / "metrics.json").write_text(json.dumps({"set": a.set, "variant": w["variant"], "archives_missing": {f: v for f, v in missing.items() if v}, **res}, indent=1) + "\n")
    RI.write(a.out, inputs=[a.runs, MX.TRUTH, FIELDS_2, PREREG], t0=t0, note=f"score_bright_qso score, set {a.set}, {w['variant']}, approval: {a.approval or '-'}")
    print(report(res))


def read_objects(path: Path) -> pd.DataFrame:
    d = pd.read_csv(path, dtype={"truth": "string", "r_bin": "string", "field": "string"}, keep_default_na=False, na_values={"ls_r": [""], "p_qso": [""]})
    d["truth"], d["r_bin"], d["field"] = d.truth.astype(object), d.r_bin.astype(object), d.field.astype(object)
    return d


def report(res: dict) -> str:
    s = []
    for n, b in res["bins"].items():
        s.append(f"{n:14s} type1 {b['type1']:3d} labels {b['labels']:3d} hits {b['purity']['k']:3d} purity {b['purity']['value']} [{b['purity']['low']}, {b['purity']['high']}] recall {b['recall']['value']} {b['labels_by_truth']}")
        for m, c in b["methods"].items():
            s.append(f"    {m:8s} {c['purity']['k']:3d}/{c['purity']['n']:3d} purity {c['purity']['value']} recall {c['recall']['value']} | ours/theirs only {c['default_only_ours']}/{c['default_only_theirs']} p {c['default_p']:.2g}"
                     f" | same N {c['same_n_hits_ours']} vs {c['same_n_hits_theirs']} p {c['same_n_p']:.2g}"
                     + (" | with data {type1}: {hits_ours} vs {hits_theirs} p {p:.2g}".format(**c["with_data"]) if "with_data" in c else "") + (f" | {c['verdict']}" if "verdict" in c else ""))
    return "\n".join(s + [json.dumps(res["rules"]), json.dumps(res["descriptive"])])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("classify", "score"):
        p = sub.add_parser(name)
        p.add_argument("--set", choices=("dev", "confirm"), required=True)
        p.add_argument("--runs", type=Path, required=True)
        p.add_argument("--approval", default="", help="who approved opening the confirmation set, and when (confirm only)")
        if name == "classify":
            p.add_argument("--tars", type=Path, required=True)
            p.add_argument("--jobs", type=int, default=4)
            p.add_argument("--no-xray", action="store_true", help="descriptive variant: the Chandra, XMM and eROSITA files are taken out of the raw data")
        else:
            p.add_argument("--out", type=Path, help="dev: a new directory; confirm: fixed, may be left out")
    r = sub.add_parser("rescore")
    r.add_argument("--objects", type=Path, required=True)
    sub.add_parser("lock")
    a = ap.parse_args()
    if a.cmd == "lock":
        if not code_is_clean():
            raise SystemExit("commit the tool and the pre-registration first")
        if LOCK.exists():
            raise SystemExit(f"{LOCK} exists: a lock is not renewed")
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=V2.parent, capture_output=True, text=True, check=True).stdout.strip()
        LOCK.write_text(json.dumps({"commit": commit, "sha256": current_hashes()}, indent=1) + "\n")
        print(LOCK)
    elif a.cmd == "rescore":
        print(report(metrics(read_objects(a.objects))))
    else:
        guard(a.set, a.approval)
        {"classify": classify, "score": score}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

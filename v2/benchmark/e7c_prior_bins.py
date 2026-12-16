#!/usr/bin/env python3
"""E7c (research-direction session, report ef06214f section 6.4 and 6.4.1; no new collection, only the stored blind tables ``objects_blind.csv.gz``).

    python e7c_prior_bins.py counts    --fields-root SET_B --ls-bands set_b_ls_bands.csv --pools set_b_field_pools.csv [--set-a-root SET_A --set-a-bands set_a_ls_bands.csv] --out DIR
    python e7c_prior_bins.py ratios    --fields-root SET_B --counts DIR/prior_bin_counts.csv --counts-sha256 HEX --out DIR   (run only after the counts list is committed)
    python e7c_prior_bins.py bootstrap --table e7b_rless_baseline/rless_fields_default_arm.csv --out DIR

Question Q7e (written by the research session before any value): inside the fields that have no Legacy Surveys r at all, how often does our pipeline call an r-less top-level object QSO, per value of the
density prior c1b (``Preprocess/qso_options.density_prior``, recomputed here from ra, dec and Gaia G of the stored table only: the same function the pipeline calls).  The prediction is made on the GRID fields
(not the named ones: gc_*, oc_*, sb_*, ...): among the grid fields with at least 30 objects in each of the two end bins, more than 2/3 have a higher QSO share in the ``>= 0.9`` bin than in the ``< 0.5`` bin.

Order of work, fixed by the research session (6.4.1) and enforced here:
1. ``counts`` writes names, group and the number of objects per prior bin, medians of z, the prior statistics and the Gaia count -- and NO label.  The table is read WITHOUT the ``primary_class`` column
   (the code asks for it only in ``ratios``; the test feeds a table that does not have it).  It is committed first.
2. ``ratios`` refuses to start unless the SHA-256 of that list is given and equal, and only then reads ``primary_class``.  If fewer than 6 grid fields have >= 30 objects in both end bins, no judgement is made
   (``judgement = "not made"``) and the ratio table is descriptive.
3. ``bootstrap``: the field-level percentile interval of the Spearman rho of E7b (Q7d, which the research session has downgraded to "exploration, not a verdict").

Definitions (all written before any ratio was computed; each one is a design choice of this tool, not a number taken from a paper):
* top-level object: ``parent_object_id`` empty.  The prior is computed on the top-level objects of the field table only (the pipeline's stage 4 table is not stored; whether it holds the component rows
  of the blind table is not known to this tool -- the Gaia neighbour count would double a source that is both a top-level and a component row).
* r-less: a finite Legacy Surveys g, i or z magnitude and no finite ``std_mag__ls_r`` (as E7/E7b).
* denominator ``z227``: r-less top-level objects with an extinction-corrected z_AB < 22.7 (``e7b_rless_fields.z_ab``); an r-less object with no z flux has no z_AB and is not in this denominator (counted in
  ``n_rless_z_undefined``).  ``allrless`` (information only, not the pre-registered denominator): all r-less top-level objects.
* prior bins: ``ge0.9``: prior >= 0.9; ``0.5to0.9``: 0.5 <= prior < 0.9; ``lt0.5``: prior < 0.5; ``nan``: the prior cannot be measured (no position or <= 10 Gaia sources in the field).  An object exactly at
  0.5 belongs to the middle bin and exactly at 0.9 to the upper bin.
* grid field: its pool in ``set_b_field_pools.csv`` is not ``special`` (the 50 fields around named objects); named: pool ``special``.  Set A fields are listed in their own group ``setA``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "Preprocess"))
import e7_value_free_checks as E7  # noqa: E402
import e7b_rless_fields as F  # noqa: E402

OBJECTS_FILE = F.OBJECTS_FILE
LS = F.LS
HI_MIN, MID_MIN = 0.9, 0.5
BINS = ("ge0.9", "0.5to0.9", "lt0.5")
MIN_END_BIN = 30
MIN_ELIGIBLE_FIELDS = 6
PREDICTION_FRACTION = 2.0 / 3.0
BORDER_ARCMIN = 1.0
BOOT_B = 10_000
BOOT_SEED = 20261208
RLESS_FULL = 0.5  # as E7b: rless_frac_of_ls > 0.5
SETA_PARTIAL = 0.1  # set A sgp_* fields with 0.1 < rless_frac_of_ls <= 0.5 are listed as "partial"
COUNT_COLUMNS = {"parent_object_id", "ra", "dec", "gaia_dr3__phot_g_mean_mag", "std_mag__ls_g", "std_mag__ls_r", "std_mag__ls_i", "std_mag__ls_z", f"{LS}flux_z", f"{LS}mw_transmission_z"}
LABEL_COLUMN = "primary_class"


def prior_bin(p) -> np.ndarray:
    """Bin name of each prior value (see the module text for the edges)."""
    p = np.asarray(p, float)
    out = np.full(len(p), "nan", dtype=object)
    fin = np.isfinite(p)
    out[fin & (p >= HI_MIN)] = "ge0.9"
    out[fin & (p >= MID_MIN) & (p < HI_MIN)] = "0.5to0.9"
    out[fin & (p < MID_MIN)] = "lt0.5"
    return out


def read_field(folder: Path, labels: bool = False) -> pd.DataFrame:
    """The top-level objects of a stored blind table with the columns this tool needs: ``rless``, ``z`` (z_AB), ``prior`` (c1b), ``bin``; and ``qso`` ONLY when ``labels`` is true."""
    want = set(COUNT_COLUMNS) | ({LABEL_COLUMN} if labels else set())
    t = pd.read_csv(folder / OBJECTS_FILE, usecols=lambda c: c in want, low_memory=False)
    for c in COUNT_COLUMNS - set(t.columns):
        t[c] = np.nan
    top = E7.top_level(t).reset_index(drop=True)
    import qso_options as Q

    out = pd.DataFrame({"ra": pd.to_numeric(top["ra"], errors="coerce"), "dec": pd.to_numeric(top["dec"], errors="coerce")})
    r = pd.to_numeric(top["std_mag__ls_r"], errors="coerce")
    other = pd.concat([pd.to_numeric(top[c], errors="coerce") for c in ("std_mag__ls_g", "std_mag__ls_i", "std_mag__ls_z")], axis=1).notna().any(axis=1)
    out["rless"] = (other & r.isna()).to_numpy()
    out["z"] = F.z_ab(top[f"{LS}flux_z"], top[f"{LS}mw_transmission_z"]).to_numpy()
    out["gaia_g"] = pd.to_numeric(top["gaia_dr3__phot_g_mean_mag"], errors="coerce")
    frame = pd.DataFrame({"ra": out["ra"], "dec": out["dec"], "gaia_dr3__phot_g_mean_mag": out["gaia_g"]})
    out["prior"] = Q.density_prior(frame)  # the pipeline's own c1b function on the position and Gaia G of the stored table
    out["bin"] = prior_bin(out["prior"])
    if labels:
        out["qso"] = (top[LABEL_COLUMN].astype(str) == "QSO").to_numpy()
    return out


def _quant(x, q):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(np.quantile(x, q)) if len(x) else float("nan")


def count_row(name: str, group: str, kind: str, folder: Path, ls_frac: float, rless_frac: float) -> dict:
    d = read_field(folder, labels=False)
    deep = np.isfinite(d["z"]) & (d["z"] < F.Z_LIMIT)
    rl = d["rless"].to_numpy()
    row = {"field": name, "group": group, "kind": kind, "ls_frac": ls_frac, "rless_frac_of_ls": rless_frac, "n_top": len(d), "n_gaia": int(d["gaia_g"].notna().sum()),
           "n_rless": int(rl.sum()), "n_rless_z_undefined": int((rl & ~np.isfinite(d["z"])).sum()), "n_rless_z227": int((rl & deep).sum()),
           "prior_median_all": _quant(d["prior"], 0.5), "prior_p10_all": _quant(d["prior"], 0.1), "prior_p90_all": _quant(d["prior"], 0.9),
           "prior_median_rless_z227": _quant(d["prior"][rl & deep], 0.5), "prior_p10_rless_z227": _quant(d["prior"][rl & deep], 0.1), "prior_p90_rless_z227": _quant(d["prior"][rl & deep], 0.9)}
    for tag, sel in (("z227", rl & deep), ("allrless", rl)):
        for b in BINS + ("nan",):
            m = sel & (d["bin"].to_numpy() == b)
            row[f"n_{tag}_{b}"] = int(m.sum())
            row[f"z_median_{tag}_{b}"] = _quant(d["z"][m], 0.5) if tag == "z227" else float("nan")
        row[f"end_bins_ok_{tag}"] = bool(row[f"n_{tag}_ge0.9"] >= MIN_END_BIN and row[f"n_{tag}_lt0.5"] >= MIN_END_BIN)
    return row


def field_list(fields_root: Path, bands: pd.DataFrame, pools: pd.DataFrame | None, set_a: bool) -> list[tuple]:
    """``(field, group, kind, ls_frac, rless_frac)`` of the fields this tool covers.
    Set B: ``rless_frac_of_ls > 0.5`` (the 19 fields of E7b), group ``named`` for pool ``special`` else ``grid``.  Set A: the ``sgp_*`` fields with ``rless_frac_of_ls > 0.1``, group ``setA``,
    kind ``full`` (> 0.5) or ``partial`` (0.1 < share <= 0.5)."""
    rows = []
    if not set_a:
        pool = dict(zip(pools["field"], pools["pool"]))
        for r in bands[bands["rless_frac_of_ls"] > RLESS_FULL].sort_values("field").itertuples():
            rows.append((r.field, "named" if pool.get(r.field) == "special" else "grid", "full", r.ls_frac, r.rless_frac_of_ls))
    else:
        sel = bands[bands["field"].astype(str).str.startswith("sgp_") & (bands["rless_frac_of_ls"] > SETA_PARTIAL)].sort_values("field")
        for r in sel.itertuples():
            rows.append((r.field, "setA", "full" if r.rless_frac_of_ls > RLESS_FULL else "partial", r.ls_frac, r.rless_frac_of_ls))
    return rows


def counts_summary(table: pd.DataFrame) -> dict:
    """How many grid fields have >= 30 objects in both end bins, for the pre-registered denominator and (information only) for all r-less objects."""
    g = table[table["group"] == "grid"]
    n_z = int(g["end_bins_ok_z227"].sum())
    n_all = int(g["end_bins_ok_allrless"].sum())
    return {"n_grid_fields": int(len(g)), "n_grid_eligible_z227": n_z, "n_grid_eligible_allrless_information_only": n_all, "min_eligible_fields": MIN_ELIGIBLE_FIELDS,
            "judgement_possible": bool(n_z >= MIN_ELIGIBLE_FIELDS), "eligible_grid_fields_z227": sorted(g.loc[g["end_bins_ok_z227"], "field"])}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cmd_counts(a) -> int:
    import run_info as RI

    t0 = RI.start()
    rows = []
    inputs = [a.ls_bands, a.pools]
    for name, group, kind, lf, rf in field_list(a.fields_root, pd.read_csv(a.ls_bands), pd.read_csv(a.pools), False):
        rows.append(count_row(name, group, kind, a.fields_root / name, lf, rf))
        inputs.append(a.fields_root / name / OBJECTS_FILE)
    if a.set_a_root is not None:
        for name, group, kind, lf, rf in field_list(a.set_a_root, pd.read_csv(a.set_a_bands), None, True):
            rows.append(count_row(name, group, kind, a.set_a_root / name, lf, rf))
            inputs.append(a.set_a_root / name / OBJECTS_FILE)
        inputs.append(a.set_a_bands)
    table = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out / "prior_bin_counts.csv", index=False, float_format="%.6g")
    summ = counts_summary(table)
    (a.out / "prior_bin_counts_summary.json").write_text(json.dumps(summ, indent=1) + "\n")
    print(json.dumps(summ, indent=1))
    RI.write(a.out, inputs=inputs, t0=t0, status="ok", note="E7c step 1: counts of r-less objects per c1b prior bin, no labels read", extra={"n_fields": int(len(table)), **{k: v for k, v in summ.items() if not isinstance(v, list)}})
    return 0


# ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- ratios
def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)  # the clamp removes rounding noise such as -1e-17 at k = 0


def ratio_row(counts_row: pd.Series, folder: Path, fj: dict | None, tag: str = "z227") -> dict:
    """One row of the ratio table.  ``tag`` is the denominator: ``z227`` (pre-registered; r-less with z_AB < 22.7) or ``allrless`` (information only; all r-less top-level objects).  The column names carry the tag."""
    d = read_field(folder, labels=True)
    deep = np.isfinite(d["z"]) & (d["z"] < F.Z_LIMIT)
    rl = d["rless"].to_numpy()
    sel = rl & deep if tag == "z227" else rl
    ok = f"end_bins_ok_{tag}"
    row = {"field": counts_row["field"], "group": counts_row["group"], "kind": counts_row["kind"], "n_top": len(d), "ls_frac": counts_row["ls_frac"], f"n_rless_{tag}": int(sel.sum()),
           f"n_qso_of_rless_{tag}": int((sel & d["qso"].to_numpy()).sum()), ok: bool(counts_row[ok])}
    row["rless_share_of_top"] = row[f"n_rless_{tag}"] / row["n_top"] if row["n_top"] else float("nan")
    row[f"qso_share_of_rless_{tag}"] = row[f"n_qso_of_rless_{tag}"] / row[f"n_rless_{tag}"] if row[f"n_rless_{tag}"] else float("nan")
    for b in BINS:
        m = sel & (d["bin"].to_numpy() == b)
        k, n = int((m & d["qso"].to_numpy()).sum()), int(m.sum())
        lo, hi = wilson(k, n)
        row.update({f"n_{b}": n, f"n_qso_{b}": k, f"frac_{b}": k / n if n else float("nan"), f"frac_{b}_lo95": lo, f"frac_{b}_hi95": hi})
    row["hi_above_lo"] = bool(row["frac_ge0.9"] > row["frac_lt0.5"]) if row[ok] else None
    if fj is not None and row[ok]:  # auxiliary (6.4.1 item 4): the 1' border band against the inside, only for fields that pass the end-bin rule
        from numpy import cos, radians, sin

        ra0, dec0, rad = math.radians(fj["ra"]), math.radians(fj["dec"]), float(fj["radius_arcmin"])
        a, dd = np.radians(d["ra"].to_numpy(float)), np.radians(d["dec"].to_numpy(float))
        sep = np.degrees(np.arccos(np.clip(sin(dec0) * sin(dd) + cos(dec0) * cos(dd) * cos(a - ra0), -1, 1))) * 60.0
        band = sel & (sep > rad - BORDER_ARCMIN)
        inner = sel & (sep <= rad - BORDER_ARCMIN)
        for tag, m in (("band", band), ("inner", inner)):
            row[f"n_{tag}"] = int(m.sum())
            row[f"n_qso_{tag}"] = int((m & d["qso"].to_numpy()).sum())
            row[f"frac_{tag}"] = row[f"n_qso_{tag}"] / row[f"n_{tag}"] if row[f"n_{tag}"] else float("nan")
    return row


def judgement(table: pd.DataFrame) -> dict:
    """The pre-registered prediction on the grid fields that have >= 30 objects in both end bins; ``not made`` below 6 such fields."""
    g = table[(table["group"] == "grid") & table["end_bins_ok_z227"]]
    n = int(len(g))
    k = int(g["hi_above_lo"].fillna(False).astype(bool).sum())
    out = {"n_eligible_grid_fields": n, "n_hi_above_lo": k, "fraction": (k / n) if n else float("nan"), "threshold_fraction_exceeded": PREDICTION_FRACTION}
    if n < MIN_ELIGIBLE_FIELDS:
        out["judgement"] = "not made"
        out["reason"] = f"fewer than {MIN_ELIGIBLE_FIELDS} grid fields have >= {MIN_END_BIN} objects in both end bins"
    else:
        out["judgement"] = "prediction met" if k / n > PREDICTION_FRACTION else "prediction not met"
    return out


def cmd_ratios(a) -> int:
    import run_info as RI

    if sha256_file(a.counts) != a.counts_sha256.lower():
        raise SystemExit(f"{a.counts} has SHA-256 {sha256_file(a.counts)}, not {a.counts_sha256}: the counts list that was committed first must not change")
    t0 = RI.start()
    counts = pd.read_csv(a.counts)
    rows, rows_all, inputs = [], [], [a.counts]
    for r in counts.itertuples(index=False):
        root = a.set_a_root if r.group == "setA" else a.fields_root
        if root is None:
            raise SystemExit(f"{r.field} is a set A field: --set-a-root is needed")
        folder = Path(root) / r.field
        fjp = folder / "field.json"
        fj = json.loads(fjp.read_text()) if fjp.exists() else None
        rows.append(ratio_row(pd.Series(r._asdict()), folder, fj))
        rows_all.append(ratio_row(pd.Series(r._asdict()), folder, fj, tag="allrless"))
        inputs.append(folder / OBJECTS_FILE)
    table = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out / "prior_bin_ratios.csv", index=False, float_format="%.6g")
    pd.DataFrame(rows_all).to_csv(a.out / "prior_bin_ratios_allrless_information_only.csv", index=False, float_format="%.6g")  # no judgement is drawn from this table
    j = judgement(table)
    (a.out / "judgement.json").write_text(json.dumps(j, indent=1) + "\n")
    print(json.dumps(j, indent=1))
    RI.write(a.out, inputs=inputs, t0=t0, status="ok", note="E7c step 2: QSO share of r-less objects per c1b prior bin (counts list SHA-256 checked)", extra={"counts_sha256": a.counts_sha256, "judgement": j["judgement"]})
    return 0


# ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- bootstrap
def bootstrap_rho(x, y, b: int = BOOT_B, seed: int = BOOT_SEED) -> dict:
    """Field-level bootstrap of the Spearman rho: resample the fields with replacement ``b`` times, rho of each resample (average ranks); a resample in which x or y is constant has no rho and is
    counted in ``n_undefined``.  Percentile interval 2.5 / 97.5 %."""
    from scipy.stats import spearmanr

    x, y = np.asarray(x, float), np.asarray(y, float)
    n = len(x)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(b):
        i = rng.integers(0, n, n)
        xs, ys = x[i], y[i]
        if np.ptp(xs) == 0 or np.ptp(ys) == 0:
            continue
        vals.append(spearmanr(xs, ys).statistic)
    v = np.asarray(vals, float)
    point = float(spearmanr(x, y).statistic) if n >= 3 and np.ptp(x) > 0 and np.ptp(y) > 0 else float("nan")
    return {"n_fields": n, "rho": point, "boot_lo95": float(np.percentile(v, 2.5)) if len(v) else float("nan"), "boot_hi95": float(np.percentile(v, 97.5)) if len(v) else float("nan"),
            "boot_median": float(np.median(v)) if len(v) else float("nan"), "n_boot": b, "n_undefined": int(b - len(v)), "frac_below_minus_0.6": float((v < -0.6).mean()) if len(v) else float("nan"), "seed": seed}


def bootstrap_table(table: pd.DataFrame, b: int = BOOT_B) -> pd.DataFrame:
    """The subsets of E7b (``F.summary`` and ``F.posthoc_summary``) with a bootstrap interval, in the same order and with the same names."""
    rows = []
    allf = pd.Series(True, index=table.index)
    high = table["b_deg"].abs() >= 20.0
    spec = [("pre-registered", "all fields", allf, "D_qso"), ("pre-registered", f"ls_frac >= {F.MIN_LS_FRAC:g}", table["ls_frac"] >= F.MIN_LS_FRAC, "D_qso"),
            ("pre-registered", "|b| >= 20 deg", high, "D_qso"), ("pre-registered", "|b| < 20 deg", ~high, "D_qso"),
            ("post hoc", "z_AB defined (n_rless_deep > 0): D_qso", table["n_rless_deep"] > 0, "D_qso"), ("post hoc", "all fields: D_qso_all (no depth limit)", allf, "D_qso_all"),
            ("post hoc", "all fields: D_qso_rless_all (no depth limit)", allf, "D_qso_rless_all"), ("post hoc", "|b| >= 20 deg: D_qso_all", high, "D_qso_all"),
            ("post hoc", "|b| < 20 deg: D_qso_all", ~high, "D_qso_all")]
    for status, name, sel, col in spec:
        sub = table[sel].reset_index(drop=True)
        rows.append({"status": status, "subset": name, "x": col, **bootstrap_rho(sub[col], sub["D_gaia"], b=b)})
    return pd.DataFrame(rows)


def cmd_bootstrap(a) -> int:
    import run_info as RI

    t0 = RI.start()
    table = pd.read_csv(a.table)
    out = bootstrap_table(table)
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / "spearman_bootstrap.csv", index=False, float_format="%.6g")
    print(out.to_string(index=False, float_format=lambda v: f"{v:.3g}"))
    RI.write(a.out, inputs=[a.table], t0=t0, status="ok", note="E7c: field-level bootstrap interval of the E7b Spearman rho (Q7d, exploration)", extra={"n_boot": BOOT_B, "seed": BOOT_SEED})
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("counts")
    c.add_argument("--fields-root", type=Path, required=True)
    c.add_argument("--ls-bands", type=Path, required=True)
    c.add_argument("--pools", type=Path, required=True)
    c.add_argument("--set-a-root", type=Path)
    c.add_argument("--set-a-bands", type=Path)
    c.add_argument("--out", type=Path, required=True)
    c.set_defaults(fn=cmd_counts)
    r = sub.add_parser("ratios")
    r.add_argument("--fields-root", type=Path, required=True)
    r.add_argument("--set-a-root", type=Path)
    r.add_argument("--counts", type=Path, required=True)
    r.add_argument("--counts-sha256", required=True)
    r.add_argument("--out", type=Path, required=True)
    r.set_defaults(fn=cmd_ratios)
    b = sub.add_parser("bootstrap")
    b.add_argument("--table", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.set_defaults(fn=cmd_bootstrap)
    a = ap.parse_args(argv)
    if a.cmd == "counts" and (a.set_a_root is None) != (a.set_a_bands is None):
        ap.error("--set-a-root and --set-a-bands go together")
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())

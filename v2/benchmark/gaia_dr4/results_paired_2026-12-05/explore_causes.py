"""Exploratory cause analysis of the paired DR3 (base) vs DR4 arm A (dr4a) classification.  NOT a pre-registered measure and no verdict reads it:
it only says *why* the numbers of ``paired_compare.py measure`` came out as they did.  Run it after ``measure``:

    python explore_causes.py --deep DEEP26 --report causes.txt

``DEEP26`` holds ``run_base`` and ``run_dr4a`` (one folder per region with ``classified_objects.csv`` and ``evidence.csv``) and ``ab_out/truth_probs_*.csv.gz`` (written by ``measure``).
Every number printed here is recomputed from those files; nothing is copied from a table by hand."""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[2]
sys.path[:0] = [str(V2 / "benchmark"), str(V2 / "Get_data"), str(V2 / "Preprocess")]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


PC = _load(V2 / "benchmark" / "gaia_dr4" / "paired_compare.py", "paired_compare_x")
QO = _load(V2 / "Preprocess" / "qso_options.py", "qso_options_x")  # the local-density prior of stage 5
EXTRA = ["object_id", "ra", "dec", "gaia_dr3__source_id", "gaia_dr3__phot_g_mean_mag", "gaia_dr3__ruwe", "gaia_dr3__astrometry_origin", "gaia_dr3__bp_rp", "gaia_dr3__parallax", "gaia_dr3__parallax_error", "gaia_dr3__pmra", "gaia_dr3__pmra_error", "gaia_dr3__pmdec", "gaia_dr3__pmdec_error",
         "extragalactic_class", "extragalactic_provenance", "gaia_dr3__in_vari_agn", "physical_class", "variability_class", "subclass_code", "subclass", "subclass_tags", "primary_class", "stellar_family"]
NSS = PC.NSS_LABEL
LETTERS = "OBAFGKMLTY"


def read(path: Path) -> pd.DataFrame:
    head = list(pd.read_csv(path, nrows=0).columns)
    keep = [c for c in head if c in set(EXTRA) | set(PC.needed_columns(head))]
    return pd.read_csv(path, usecols=keep, low_memory=False)


def pairs_of(deep: Path) -> tuple[pd.DataFrame, dict]:
    """Paired objects of every region (base row, dr4a row) and the local-density prior of each side (``qso_options.density_prior``)."""
    out, dens = [], {}
    for d in sorted(p.name for p in (deep / "run_base").iterdir() if p.is_dir()):
        a, b = read(deep / "run_base" / d / "classified_objects.csv"), read(deep / "run_dr4a" / d / "classified_objects.csv")
        p = PC.pair_objects(a, b)
        A, B = a.loc[p.ia].reset_index(drop=True), b.loc[p.ib].reset_index(drop=True)
        df = pd.DataFrame({"region": d, "oid_a": A.object_id, "oid_b": B.object_id})
        for c in EXTRA[1:]:
            if c in A:
                df["a_" + c] = A[c]
            if c in B:
                df["b_" + c] = B[c]
        rho_a, rho_b = QO.local_density(a), QO.local_density(b)  # needs the whole file (all objects with a Gaia partner)
        df["dens_a"], df["dens_b"] = QO.density_prior(a, rho_a)[p.ia.to_numpy()], QO.density_prior(b, rho_b)[p.ib.to_numpy()]
        df["rho_a"], df["rho_b"] = rho_a[p.ia.to_numpy()], rho_b[p.ib.to_numpy()]
        out.append(df)
    return pd.concat(out, ignore_index=True), dens


def letter(s: pd.Series) -> pd.Series:
    """MK letter of a ``subclass`` text such as 'K3.5 V (K-type dwarf)'; texts of galaxies ('GALAXY', 'AGN' ...) are not letters of a star (restricted to primary STAR by the caller)."""
    return s.astype("object").map(lambda x: x.strip()[0] if isinstance(x, str) and x.strip() and x.strip()[0] in LETTERS else None)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--deep", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path, help="text file the numbers are written to")
    args = ap.parse_args()
    df, _ = pairs_of(args.deep)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 220)
        pd.set_option("display.max_columns", 30)
        part_a, part_b = df.a_gaia_dr3__source_id.notna(), df.b_gaia_dr3__source_id.notna()
        print(f"paired objects (base vs dr4a): {len(df)}")
        print("\n== 1. primary_class changes ==")
        ch = df[df.a_primary_class != df.b_primary_class]
        print(f"{len(ch)} changed ({len(ch) / len(df):.3%}); with a Gaia partner in both variants: {int((part_a & part_b)[ch.index].sum())}; with none in either: {int((~part_a & ~part_b)[ch.index].sum())}")
        print(pd.crosstab(ch.a_primary_class, ch.b_primary_class))
        nop = ch[~part_a[ch.index] & ~part_b[ch.index]]
        print("changed objects with NO Gaia partner:", len(nop), "- evidence items of those with GALAXY->STAR identical between variants (stage 4): see section 2")
        print("\n== 2. the local Gaia-density prior (stage 5: GALAXY and QSO odds x min(1, rho_ref / rho)) ==")
        g2s = df[(df.a_primary_class == "GALAXY") & (df.b_primary_class == "STAR") & ~part_a & ~part_b]
        same_ev = 0
        for reg, g in g2s.groupby("region"):
            ea = pd.read_csv(args.deep / "run_base" / reg / "evidence.csv", usecols=["object_id", "evidence_json"], low_memory=False).set_index("object_id").evidence_json
            eb = pd.read_csv(args.deep / "run_dr4a" / reg / "evidence.csv", usecols=["object_id", "evidence_json"], low_memory=False).set_index("object_id").evidence_json
            for ia, ib in zip(g.oid_a, g.oid_b):
                key = lambda i: f"{i.get('rule_id')}|{i.get('class')}"  # noqa: E731  (a string: json.dumps cannot sort tuple keys)
                da, db = {key(i): i for i in json.loads(ea.get(ia, "[]"))}, {key(i): i for i in json.loads(eb.get(ib, "[]"))}
                same_ev += int(json.dumps(da, sort_keys=True) == json.dumps(db, sort_keys=True))
        print(f"GALAXY->STAR without any Gaia partner: {len(g2s)}; stage-4 evidence identical in both variants for {same_ev} of them")
        print(f"  their density prior: base mean {g2s.dens_a.mean():.3f} -> dr4a mean {g2s.dens_b.mean():.3f}; dr4a prior smaller for {(g2s.dens_b < g2s.dens_a).mean():.1%}")
        print(f"  all paired objects: share with prior < 1: base {(df.dens_a < 1).mean():.3f}, dr4a {(df.dens_b < 1).mean():.3f}; median local density base {df.rho_a.median():.0f}, dr4a {df.rho_b.median():.0f} deg^-2")
        print("\n== 3. lost / changed axis labels (the registered AXES table, row by row) ==")
        clean = lambda s: s.astype("object").where(s.notna(), None).map(lambda v: None if v is None or str(v).strip().lower() in PC.NULL_LABELS else str(v).strip())  # noqa: E731
        for ax in ("extragalactic_class", "physical_class", "variability_class"):
            a, b = clean(df["a_" + ax]), clean(df["b_" + ax])
            lost = df[a.notna() & (a != b)]
            print(f"-- {ax}: {len(lost)} DR3 labels not kept; with a Gaia partner {int(part_a[lost.index].sum())}")
            print(pd.DataFrame({"from": a[lost.index], "to": b[lost.index]}).value_counts().head(8).to_string())
        qa, qb = clean(df.a_extragalactic_class), clean(df.b_extragalactic_class)
        q = df[(qa == "QSO") & (qb != "QSO")]
        print(f"\nQSO labels not kept: {len(q)} of {int((qa == 'QSO').sum())}.  Gaia partner (DR3, DR4): {dict(pd.Series(list(zip(q.a_gaia_dr3__source_id.notna(), q.b_gaia_dr3__source_id.notna()))).value_counts())}")
        print("  primary class DR3 -> DR4:", dict(pd.Series(list(zip(q.a_primary_class, q.b_primary_class))).value_counts()), "; region counts:", dict(q.region.value_counts().head(5)))
        print("  extragalactic_provenance DR3 -> DR4:", dict(pd.Series(list(zip(q.a_extragalactic_provenance, q.b_extragalactic_provenance))).value_counts()), "; DR4 gaia_dr3__in_vari_agn:", dict(q.b_gaia_dr3__in_vari_agn.value_counts(dropna=False)))
        qq = q[q.b_gaia_dr3__source_id.notna()]
        if len(qq):
            print(f"  those with a DR4 partner: G median {qq.b_gaia_dr3__phot_g_mean_mag.median():.2f}, parallax/error median {(qq.b_gaia_dr3__parallax / qq.b_gaia_dr3__parallax_error).median():.2f}, DR3-side partner {int(qq.a_gaia_dr3__source_id.notna().sum())}")
        wd = df[(df.a_physical_class == "WD") & (df.b_physical_class != "WD")]
        print("\nwhite dwarfs that lose the label: stellar_family base -> dr4a")
        print(wd.groupby(["a_stellar_family", "b_stellar_family"]).size())
        print(wd[["region", "a_gaia_dr3__ruwe", "b_gaia_dr3__ruwe", "a_gaia_dr3__parallax_error", "b_gaia_dr3__parallax_error", "a_gaia_dr3__bp_rp", "b_gaia_dr3__bp_rp"]].round(3).to_string(index=False))
        print("\n== 4. the NSS mark and the 62 'replaced or removed' cells (what else differs in those rows) ==")
        has_mark = lambda s: s.fillna("").astype(str).map(lambda x: NSS in [t.strip() for t in x.split(";")])  # noqa: E731
        new = (~has_mark(df.a_subclass_tags)) & has_mark(df.b_subclass_tags)
        both = df.a_subclass.notna() & df.b_subclass.notna()
        chg = df.a_subclass.astype(str).str.strip() != df.b_subclass.astype(str).str.strip()
        for name, m in (("mark new", new), ("Gaia partner, no new mark", part_a & part_b & ~new), ("no Gaia partner", ~part_a & ~part_b)):
            mm = m & both
            print(f"{name:28s} rows with a sub-class in both: {int(mm.sum()):6d}  sub-class text differs: {int((mm & chg).sum()):5d} ({(mm & chg).sum() / max(int(mm.sum()), 1):.1%})")
        print("\n== 5. the registered 'spectral_letter' axis and the MK letter of stars (exploratory definition) ==")
        code = df.a_subclass_code.dropna().astype(str)
        print("subclass_code prefixes (DR3):", code.str.split(":").str[0].value_counts().head(4).to_dict(), "- the registered axis takes the first character of the code")
        print("  first characters that are an MK letter in the registered axis:", dict(code.str[0].where(code.str[0].isin(list(LETTERS))).value_counts()))
        star = df.a_primary_class == "STAR"
        la, lb = letter(df.a_subclass), letter(df.b_subclass)
        for name, m in (("all primary STAR with a DR3 MK letter", star & la.notna()), ("  with a Gaia partner", star & la.notna() & part_a), ("  without a Gaia partner", star & la.notna() & ~part_a)):
            n_lost = int((m & (la != lb)).sum())
            print(f"{name:40s} n={int(m.sum()):6d} letter differs {n_lost:5d} ({n_lost / max(int(m.sum()), 1):.1%}), of which no letter in dr4a {int((m & lb.isna()).sum())}")
        print("\n== 6. decisive-motion false triggers (truth GALAXY or QSO, rule fired) ==")
        for v in ("base", "dr4a"):
            t = pd.read_csv(args.deep / "ab_out" / f"truth_probs_{v}.csv.gz", low_memory=False)
            for f in sorted(t.field.unique()):
                ev = pd.read_csv(args.deep / f"run_{v}" / f / "evidence.csv", usecols=["object_id", "evidence_json"], low_memory=False)
                fl = pd.DataFrame({"field": f, "object_id": ev.object_id, "fired": PC.decisive_flags(ev.evidence_json)})
                x = t[t.field == f].merge(fl, on=["field", "object_id"], how="left")
                x = x[x.fired.fillna(False).astype(bool) & x.t_truth.isin(["GALAXY", "QSO"])]
                for r in x.itertuples():
                    print(f"{v}: {f} {r.object_id} truth {r.t_truth}, ours {r.ours}")
                    if v == "dr4a":  # object ids are per run: the DR3 partner is found through the pairing, not through the id
                        row = df[(df.region == f) & (df.oid_b == r.object_id)]
                        for q in row.itertuples():
                            for rel, pre in (("DR3", "a_"), ("DR4", "b_")):
                                ra_, de_ = getattr(q, pre + "gaia_dr3__pmra"), getattr(q, pre + "gaia_dr3__pmdec")
                                era, ede = getattr(q, pre + "gaia_dr3__pmra_error"), getattr(q, pre + "gaia_dr3__pmdec_error")
                                sig = float(np.hypot(ra_ / era, de_ / ede))
                                print(f"     {rel}: G {getattr(q, pre + 'gaia_dr3__phot_g_mean_mag'):.2f}  pm ({ra_:+.2f}, {de_:+.2f}) mas/yr  error ({era:.2f}, {ede:.2f})  total pm / error = {sig:.1f} sigma;  primary {getattr(q, pre + 'primary_class')}")
        print("\n== 7. how the Gaia values of the paired partners differ (DR4 - DR3) ==")
        both_p = df[part_a & part_b & (df.a_gaia_dr3__source_id == df.b_gaia_dr3__source_id)]
        d_c = (both_p.b_gaia_dr3__bp_rp - both_p.a_gaia_dr3__bp_rp)
        print(f"partners with the same source_id in both releases: {len(both_p)} of {int((part_a & part_b).sum())}")
        print(f"BP-RP difference: median {d_c.median():.4f}, 16-84 % [{d_c.quantile(.16):.4f}, {d_c.quantile(.84):.4f}]")
        d_e = both_p.b_gaia_dr3__parallax_error / both_p.a_gaia_dr3__parallax_error
        print(f"parallax_error ratio DR4/DR3: median {d_e.median():.3f}")
        print("\n== 8. the three real regions (PREREG P19: the NGC 4522 nucleus whose false proper motion 2.22.0 had to guard against) ==")
        for reg in ("real_ngc4522", "real_cosmos", "real_plane_l30_bm2"):
            g = df[df.region == reg]
            c = g[g.a_primary_class != g.b_primary_class]
            print(f"{reg:20s} paired {len(g):5d}  primary_class changed {len(c):3d}  with a Gaia partner {int(g.a_gaia_dr3__source_id.notna().sum()):4d} (changed among them {int(c.a_gaia_dr3__source_id.notna().sum())})  changes: {dict(pd.Series(list(zip(c.a_primary_class, c.b_primary_class))).value_counts())}")
    args.report.write_text(buf.getvalue())
    print(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

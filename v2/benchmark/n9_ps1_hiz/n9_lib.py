"""N9: size of the photometric-system and extinction mismatch of the rule PS1-QSO-HIZ-001 -- pure functions (no file or network access).

Definition: ``MEASURE_DRAFT_N9_PS1_HIZ_2026-12-17.md`` (research-direction branch ``ccr-f5e362a7-736icf``, 5th edition, file blob ``7ba553dc``); how it is read: ``OPERATIONAL_DEFINITIONS_N9.md``.

The rule (``Preprocess/04_build_evidence.py``, ``elif rid == "PS1-QSO-HIZ-001"``) fires on an object whose PS1 mean PSF magnitudes give

    g-r > 1.0  and  (r-i < 0.08 + 0.42 (g-r - 0.96)  or  g-r > 2.26)  and  i-z < 0.25,
    r and i PSF magnitude errors < 0.2,  i PSF - Kron < 0.05,  15.0 < i_PS1 <= 20.2     (Richards et al. 2002, AJ 123, 2945, "gri" branch; the i limit since 2.50.0)

on PS1 colours as they are.  Four cuts are compared here (definition section 2):

* c0 (``ka0``)  no magnitude limit (the rule before 2.50.0; only for the comparison with the recorded counts 20 and 29);
* c1 (``ka``)   the rule as it is now;
* c2 (``na``)   the colours moved to the SDSS system first (Tonry et al. 2012, ApJ 750, 99, Table 6, the block whose argument is the PS1 colour (g-r)_PS1), the same cut;
* c3 (``da``)   the PS1 magnitudes dereddened first (A_band = R_band E(B-V), Schlafly & Finkbeiner 2011, ApJ 737, 103, Table 6, R_V = 3.1), then moved, then the same cut.

Every function here is a pure function of arrays / frames; ``tests`` pin them against the rule's own code (``evaluate`` of stage 4) on a grid of synthetic rows.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

# ---- the rule's constants (Preprocess/04_build_evidence.py; pinned against ``evaluate`` by the tests) ------------------------------------------------------------------------------
GR_MIN, GR_RED = 1.0, 2.26
RI_INTERCEPT, RI_SLOPE, RI_GR0 = 0.08, 0.42, 0.96
IZ_MAX = 0.25
ERR_MAX, PK_MAX = 0.2, 0.05
I_MIN, I_MAX = 15.0, 20.2  # Richards et al. 2002: "i* = 20.2 as the magnitude limit for high-redshift quasar candidates"; PS1 i is used for SDSS i*

# ---- stage 3's validity masks (Preprocess/03_extract_features.py, "Pan-STARRS photometric colours") ----------------------------------------------------------------------------
MAG_LOW, MAG_HIGH = 0.0, 40.0  # a PS1 magnitude is used when 0 < m < 40 (PS1 writes -999 for missing photometry)
ERR_LOW, ERR_HIGH = 0.0, 5.0  # an error is used when 0 < err < 5

# ---- Tonry et al. 2012 (ApJ 750, 99) Table 6, second block: SDSS - PS1 = a + b x, x = (g-r)_PS1 (linear fit; the research-direction session's source note T / T3, original text) ---------
# The definition applies the block as it stands (it does not invert the first block) to g-r, r-i and i-z.
TONRY_LINEAR = {"g": (0.014, 0.162), "r": (-0.001, 0.011), "i": (-0.004, 0.020), "z": (0.013, -0.050)}
TONRY_G_QUADRATIC = (0.013, 0.145, 0.019)  # g: 0.013 + 0.145 x + 0.019 x^2 (the quadratic fit; sensitivity only, definition section 2 (nb))

# ---- Schlafly & Finkbeiner 2011 (ApJ 737, 103) Table 6, R_V = 3.1: A_band = R_band E(B-V)_SFD (source note T, original text) ------------------------------------------------------------
R_PS1 = {"g": 3.172, "r": 2.271, "i": 1.682, "z": 1.322}
R_G_DECAM = 3.214  # Legacy Surveys DR9 documentation, used to turn mw_transmission_g into E(B-V); NOT found in the SF11 text (its DES g row is 3.237): the definition keeps 3.214 and runs 3.237 once
R_G_DECAM_ALT = 3.237

CUTS = ("c0", "c1", "c2", "c3")
CUT_NAMES = {"c0": "ka0", "c1": "ka", "c2": "na", "c3": "da"}


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    """The column as floats (non-numeric -> NaN); a missing column is all NaN."""
    if col not in df.columns:
        return pd.Series(np.nan, index=df.index, dtype=float)
    return pd.to_numeric(df[col], errors="coerce").astype(float)


def valid_mag(s: pd.Series) -> pd.Series:
    return s.where((s > MAG_LOW) & (s < MAG_HIGH))


def valid_err(s: pd.Series) -> pd.Series:
    return s.where((s > ERR_LOW) & (s < ERR_HIGH))


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    """The inputs of the rule from raw PS1 MeanObject columns, built as stage 3 builds them.

    Columns: ``g r i z`` (valid PSF magnitudes), ``er ei`` (valid r / i PSF errors), ``pk`` (i PSF - i Kron, NaN when either is invalid), ``imag`` (the raw ``iMeanPSFMag``, NaN when not
    finite: the rule reads it without the validity mask, but a value outside (15, 20.2] fails the limit either way) and the PS1 colours ``gr ri iz``."""
    p = pd.DataFrame(index=raw.index)
    for b in "griz":
        p[b] = valid_mag(_num(raw, f"{b}MeanPSFMag"))
    p["er"] = valid_err(_num(raw, "rMeanPSFMagErr"))
    p["ei"] = valid_err(_num(raw, "iMeanPSFMagErr"))
    kron_i = valid_mag(_num(raw, "iMeanKronMag"))
    p["pk"] = p["i"] - kron_i
    imag = _num(raw, "iMeanPSFMag")
    p["imag"] = imag.where(np.isfinite(imag))
    p["gr"], p["ri"], p["iz"] = p["g"] - p["r"], p["r"] - p["i"], p["i"] - p["z"]
    return p


def transform_colours(gr: pd.Series, ri: pd.Series, iz: pd.Series, g_model: str = "linear") -> tuple[pd.Series, pd.Series, pd.Series]:
    """PS1 -> SDSS colours with Tonry+2012 Table 6 (second block, x = (g-r)_PS1): SDSS band = PS1 band + a + b x; a colour is the difference of its two shifted bands.

    ``g_model="quadratic"`` uses the quadratic fit for the g shift only (the definition's sensitivity); r, i and z stay linear."""
    x = gr
    if g_model not in ("linear", "quadratic"):
        raise ValueError(f"g_model must be 'linear' or 'quadratic', not {g_model!r}")
    if g_model == "linear":
        dg = TONRY_LINEAR["g"][0] + TONRY_LINEAR["g"][1] * x
    else:
        a, b, c = TONRY_G_QUADRATIC
        dg = a + b * x + c * x * x
    dr = TONRY_LINEAR["r"][0] + TONRY_LINEAR["r"][1] * x
    di = TONRY_LINEAR["i"][0] + TONRY_LINEAR["i"][1] * x
    dz = TONRY_LINEAR["z"][0] + TONRY_LINEAR["z"][1] * x
    return gr + (dg - dr), ri + (dr - di), iz + (di - dz)


def ebv_from_transmission(t: pd.Series, r_g: float = R_G_DECAM) -> pd.Series:
    """E(B-V) from the Legacy Surveys ``mw_transmission_g`` (T_g = 10^(-0.4 A_g), A_g = R_g E(B-V)): ``-2.5 log10(T) / R_g``.  Used only for 0 < T <= 1; any other value is NaN (no E(B-V))."""
    t = pd.to_numeric(t, errors="coerce").astype(float)
    ok = (t > 0) & (t <= 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        e = -2.5 * np.log10(t.where(ok)) / r_g
    return pd.Series(e, index=t.index).where(ok)


def deredden(p: pd.DataFrame, ebv: pd.Series) -> pd.DataFrame:
    """PS1 magnitudes minus A_band = R_band E(B-V) (g r i z), and the colours of the dereddened magnitudes.  NaN E(B-V) gives NaN."""
    d = pd.DataFrame(index=p.index)
    for b in "griz":
        d[b] = p[b] - R_PS1[b] * ebv
    d["gr"], d["ri"], d["iz"] = d["g"] - d["r"], d["r"] - d["i"], d["i"] - d["z"]
    return d


def colour_cut(gr, ri, iz):
    """The colour part of the rule: ``gr > 1.0 and (ri < 0.08 + 0.42 (gr - 0.96) or gr > 2.26) and iz < 0.25`` (NaN fails)."""
    return (gr > GR_MIN) & ((ri < RI_INTERCEPT + RI_SLOPE * (gr - RI_GR0)) | (gr > GR_RED)) & (iz < IZ_MAX)


def in_window(imag: pd.Series) -> pd.Series:
    """``15.0 < i <= 20.2`` (NaN fails)."""
    return (imag > I_MIN) & (imag <= I_MAX)


def cuts(p: pd.DataFrame, ebv: pd.Series | None = None, g_model: str = "linear", i_limit: str = "observed") -> pd.DataFrame:
    """The four cuts for every row of ``p`` (``prepare`` output).

    Columns: ``in_c0`` / ``in_c1`` / ``in_c2`` / ``in_c3`` (the rule's inputs exist for that cut: the six inputs of the rule, plus the i magnitude for c1-c3, plus E(B-V) for c3) and ``c0`` ... ``c3`` (the cut
    passes; False where the inputs are missing).  c1 and c2 share their inputs; c3 needs an E(B-V) (``ebv``; None = no row has one).

    ``i_limit="dereddened"`` puts the magnitude limit of c3 on the dereddened i (the definition's sensitivity; the default keeps the observed PS1 i for all cuts)."""
    if i_limit not in ("observed", "dereddened"):
        raise ValueError(f"i_limit must be 'observed' or 'dereddened', not {i_limit!r}")
    six = p[["gr", "ri", "iz", "er", "ei", "pk"]].notna().all(axis=1)
    small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)
    out = pd.DataFrame(index=p.index)
    out["in_c0"] = six
    out["in_c1"] = six & p["imag"].notna()
    out["in_c2"] = out["in_c1"]
    out["c0"] = out["in_c0"] & small & colour_cut(p["gr"], p["ri"], p["iz"])
    out["c1"] = out["in_c1"] & in_window(p["imag"]) & small & colour_cut(p["gr"], p["ri"], p["iz"])
    s_gr, s_ri, s_iz = transform_colours(p["gr"], p["ri"], p["iz"], g_model)
    out["c2"] = out["in_c2"] & in_window(p["imag"]) & small & colour_cut(s_gr, s_ri, s_iz)
    if ebv is None:
        ebv = pd.Series(np.nan, index=p.index)
    ebv = ebv.reindex(p.index)
    d = deredden(p, ebv)
    d_gr, d_ri, d_iz = transform_colours(d["gr"], d["ri"], d["iz"], g_model)
    out["in_c3"] = out["in_c1"] & ebv.notna() & d[["gr", "ri", "iz"]].notna().all(axis=1)
    limit_i = p["imag"] if i_limit == "observed" else p["imag"] - R_PS1["i"] * ebv
    out["c3"] = out["in_c3"] & in_window(limit_i) & small & colour_cut(d_gr, d_ri, d_iz)
    return out


# ---- reporting helpers ----------------------------------------------------------------------------------------------------------------------------------------------------------------
Z_95 = 1.959964  # two-sided 95 % normal quantile


def wilson(k: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Wilson score interval of a binomial proportion k / n (NaN, NaN for n = 0)."""
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / den
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


QSO_HIGH_Z = 3.5  # the definition splits QSOs at z = 3.5 (z > 3.5 is "high z")
QSO_VERY_HIGH_Z = 4.5  # desi_fusion table only (research-direction session, 2026-12-17): the DESI extended high-z selection targets g/r-dropouts at z 4.5-5.5, so z > 3.5 is split here
INDISTINCT_MAX = 3  # definition section 4: a difference of 3 objects or fewer between two cuts is reported as "구분 못 함" (not distinguishable)


def class_group(truth_class, z) -> str:
    """The report group of one truth object: ``QSO z<=3.5``, ``QSO z>3.5``, ``QSO z missing``, ``STAR``, ``GALAXY`` or ``other:<class>``."""
    c = str(truth_class).strip().upper() if truth_class is not None and not (isinstance(truth_class, float) and math.isnan(truth_class)) else ""
    if c == "QSO":
        try:
            zz = float(z)
        except (TypeError, ValueError):
            return "QSO z missing"
        if not math.isfinite(zz):
            return "QSO z missing"
        return "QSO z>3.5" if zz > QSO_HIGH_Z else "QSO z<=3.5"
    if c in ("STAR", "GALAXY"):
        return c
    return f"other:{c or 'none'}"


def desi_class_group(truth_class, z) -> str:
    """The report group of one ``desi_fusion`` object: like ``class_group``, but a QSO above z = 3.5 is split into ``QSO 3.5<z<=4.5`` and ``QSO z>4.5`` (the SDSS table is not split: its z > 4.5 count is tiny)."""
    g = class_group(truth_class, z)
    if g != "QSO z>3.5":
        return g
    return "QSO z>4.5" if float(z) > QSO_VERY_HIGH_Z else "QSO 3.5<z<=4.5"


GROUP_ORDER = ("QSO z<=3.5", "QSO z>3.5", "QSO 3.5<z<=4.5", "QSO z>4.5", "QSO z missing", "STAR", "GALAXY")


def order_groups(groups) -> list[str]:
    seen = list(dict.fromkeys(groups))
    return [g for g in GROUP_ORDER if g in seen] + sorted(g for g in seen if g not in GROUP_ORDER)


def pass_table(frame: pd.DataFrame, flags: pd.DataFrame, group: pd.Series) -> pd.DataFrame:
    """Per group and cut: objects (``n``), objects with the cut's inputs (``n_inputs``), passes (``n_pass``), the pass share of the inputs and its Wilson interval."""
    rows = []
    for g in order_groups(group):
        sel = (group == g).to_numpy()
        for c in CUTS:
            n_in = int(flags.loc[sel, f"in_{c}"].sum())
            k = int(flags.loc[sel, c].sum())
            lo, hi = wilson(k, n_in)
            rows.append(dict(group=g, cut=CUT_NAMES[c], n=int(sel.sum()), n_inputs=n_in, n_pass=k, share=(k / n_in if n_in else float("nan")), wilson_lo=lo, wilson_hi=hi))
    return pd.DataFrame(rows)


def program_pass_table(program: pd.Series, flags: pd.DataFrame, group: pd.Series) -> pd.DataFrame:
    """``pass_table`` for every value of ``program`` (the ``desi_program`` of the object; ``missing`` when it has none), with the program as the first column.  Programs in sorted order."""
    parts = []
    for prog in sorted(program.astype(str).unique()):
        sel = (program.astype(str) == prog).to_numpy()
        t = pass_table(None, flags[sel].reset_index(drop=True), group[sel].reset_index(drop=True))
        t.insert(0, "desi_program", prog)
        parts.append(t)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def overlap_count(a: pd.Series, b: pd.Series) -> int:
    """The number of distinct, non-missing identifiers that are in both ``a`` and ``b`` (text compared; empty text and ``nan`` are not identifiers)."""
    def ids(s: pd.Series) -> set:
        t = s.dropna().astype(str).str.strip()
        return set(t[(t != "") & (t.str.lower() != "nan")])

    return len(ids(a) & ids(b))


def switch_table(flags: pd.DataFrame, group: pd.Series, pairs=(("c1", "c2"), ("c2", "c3"))) -> pd.DataFrame:
    """Objects whose pass flag differs between two cuts, per group: among the objects that have the inputs of BOTH cuts.  ``gain`` = fails the first and passes the second, ``loss`` the reverse;
    ``net`` = gain - loss = the change of the pass count; ``indistinct`` = |net| <= 3 (definition section 4)."""
    rows = []
    for a, b in pairs:
        both = flags[f"in_{a}"] & flags[f"in_{b}"]
        for g in order_groups(group):
            sel = both & (group == g)
            pa, pb = flags.loc[sel, a], flags.loc[sel, b]
            gain, loss = int((~pa & pb).sum()), int((pa & ~pb).sum())
            rows.append(dict(group=g, from_cut=CUT_NAMES[a], to_cut=CUT_NAMES[b], n_both_inputs=int(sel.sum()), n_pass_from=int(pa.sum()), n_pass_to=int(pb.sum()), gain=gain, loss=loss, net=gain - loss,
                             indistinct=bool(abs(gain - loss) <= INDISTINCT_MAX)))  # fmt: skip
    return pd.DataFrame(rows)


SENSITIVITIES = (("quad", ("c2", "c3")), ("rg3237", ("c3",)), ("idered", ("c3",)))  # (name, the cuts it changes): quadratic g fit; R_g(DECam) 3.237; magnitude limit on the dereddened i


def all_flags(p: pd.DataFrame, t_g: pd.Series | None) -> pd.DataFrame:
    """The four cuts (``cuts``) with ``ebv`` and the three sensitivities of the definition as extra pass columns ``c2_quad``, ``c3_quad``, ``c3_rg3237``, ``c3_idered``.

    ``t_g`` = ``mw_transmission_g`` of the object's Legacy Surveys row (None / NaN: no E(B-V), c3 not evaluated).  The sensitivities have the same inputs as the main cuts, so the ``in_*`` columns are shared."""
    tg = pd.Series(np.nan, index=p.index) if t_g is None else pd.to_numeric(t_g, errors="coerce").astype(float).reindex(p.index)
    ebv = ebv_from_transmission(tg)
    out = cuts(p, ebv)
    out["ebv"] = ebv
    variants = {
        "quad": cuts(p, ebv, g_model="quadratic"),
        "rg3237": cuts(p, ebv_from_transmission(tg, R_G_DECAM_ALT)),
        "idered": cuts(p, ebv, i_limit="dereddened"),
    }
    for name, changed in SENSITIVITIES:
        for c in changed:
            out[f"{c}_{name}"] = variants[name][c]
    return out

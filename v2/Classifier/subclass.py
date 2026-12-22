"""Second-stage (sub-class) classifier: literature criteria per coarse class.

Runs after the coarse STAR/GALAXY/QSO decision and the multi-axis
classifier. Each criterion is documented in ``LITERATURE_SUBCLASS.md`` with
its measured precision on the SDSS/DESI spectroscopic benchmark
(``v2/benchmark/evaluate_subclass.py``); that precision is reported as the
confidence of the rule that fired. Spectroscopic catalogue labels outrank
photometric criteria; when nothing applies the field stays empty
(``subclass_status`` says why) rather than guessing.

STAR
  * spectral type: SIMBAD (curated MK type) > LAMOST > SDSS spectrum
    subclass; otherwise the dereddened Gaia BP-RP, Legacy Surveys g-r or
    Pan-STARRS1 i-z mapped onto the Pecaut & Mamajek (2013) dwarf sequence
    (Mamajek table v2022.04.16, ``reference/mamajek_dwarf_sequence.csv``),
    then Gaia GSP-Phot Teff.
  * luminosity class: height above the main sequence in the Gaia CMD
    (parallax S/N >= 5): V (dwarf), IV (subgiant), III (giant); otherwise
    the Ciardi et al. (2011) Teff-log g boundary on spectroscopic / GSP-Phot log g.
  * white dwarfs come from the physical axis (Gentile Fusillo+2021 locus).
GALAXY
  * activity: SDSS broad lines > emission-line WHAN / BPT > SDSS spectral
    subclass (Bolton+2012) > SIMBAD type > WISE mid-IR AGN (W1-W2 >= 0.8,
    W2 < 15.05, S/N >= 10; Stern+2012) > WISE W2-W3 (< 1.5 quiescent,
    Jarrett+2017/2019; > 3.5 star-forming, our stricter cut of their 3.0)
    > GALEX NUV-r (> 5 red sequence;
    Salim 2014, Wyder+2007).
  * light profile: Legacy Surveys DEV (de Vaucouleurs, early-type-like) /
    EXP (exponential disc); SDSS u-r >= 2.22 early type (Strateva+2001).
QSO
  * radio loudness R_i = 0.4 (m_i - t), t = -2.5 log10(F_1.4GHz / 3631 Jy);
    radio-loud when R_i > 1 (Ivezic et al. 2002).
  * redshift class from a spectroscopic redshift: z >= 2.1 (Ly-alpha forest
    in the optical; Ross et al. 2012; the DESI Lya-quasar boundary,
    Chaussidon et al. 2023) "high-z".
  * X-ray detection; SIMBAD Seyfert/blazar types.
"""

from __future__ import annotations
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
import importlib.util as _ilu

_s = _ilu.spec_from_file_location("v2_classifier_rowutil", ROOT / "_rowutil.py")
ROW = _ilu.module_from_spec(_s)
_s.loader.exec_module(ROW)
OTYPES = ROW.OTYPES
LETTERS = "OBAFGKMLTY"

import sys as _sys

_SPEC_Z = _sys.modules.get("v2_spec_z")
if _SPEC_Z is None:  # 2.62.30: the shared rule for spectroscopic redshifts (Preprocess/spec_z.py, switch V2_SPEC_Z)
    _sz = _ilu.spec_from_file_location("v2_spec_z", ROOT.parent / "Preprocess" / "spec_z.py")
    _SPEC_Z = _ilu.module_from_spec(_sz)
    _sys.modules["v2_spec_z"] = _SPEC_Z
    _sz.loader.exec_module(_SPEC_Z)


# Measured on the spectroscopic benchmark (evaluate_subclass.py); see
# LITERATURE_SUBCLASS.md.  Used as the reported confidence of each rule.
def _load_precision() -> dict[str, float]:
    import json

    try:
        return json.loads((ROOT / "subclass_rule_precision.json").read_text())["precision"]
    except (OSError, ValueError, KeyError):
        return {}


RULE_PRECISION: dict[str, float] = _load_precision()
# Rules that never fire on the SDSS train split take their precision from the
# benchmark that validated them (2.28.0).
RULE_PRECISION.setdefault("LS_ELG", 0.943)  # DESI benchmark galaxies (see ELG_G_MIN)
RULE_PRECISION.setdefault("DESI_BLUE", 0.857)  # DESI galaxies vs BPT (see _blue_diagram)

# Casagrande & VandenBerg (2018, MNRAS 479, L102): Gaia extinction
# coefficients per E(B-V); E(BP-RP) = (3.374 - 2.035) E(B-V), A_G ~ 2.740 E(B-V).
E_BPRP_PER_EBV = 1.339
A_G_PER_EBV = 2.740
# A_band / E(B-V).  DECam g, r: the Legacy Surveys DR9/DR10 coefficients
# (legacysurvey.org/dr9/catalogs; SF11 recalibration for the DECam passbands),
# the values LS used to compute mw_transmission_g, so inverting that column
# returns E(B-V) exactly.  (SF11 Table 6 lists DES g, r = 3.237, 2.176, a
# different passband set; corrected citation, 2.50.0 audit.)  SDSS u, g, r:
# Schlafly & Finkbeiner 2011, Table 6, R_V = 3.1.
R_DECAM_G, R_DECAM_R = 3.214, 2.165
R_SDSS_U, R_SDSS_G, R_SDSS_R = 4.239, 3.303, 2.285

RADIO_14GHZ = (("first__Fint", 1.0), ("nvss__S1.4", 1.0))
# LoTSS 144 MHz and VLASS 3 GHz scaled to 1.4 GHz with alpha = -0.7 (S ~ nu^alpha),
# the canonical optically-thin synchrotron index (Condon 1992, ARA&A 30, 575).
RADIO_OTHER = (
    (("lotss_dr2__Stotal", "lotss_dr2__SpeakTot", "lotss_dr2__Total_flux", "lotss_dr2__Stot"), (1400 / 144) ** -0.7),
    (("vlass__Ftot", "vlass__Total_flux"), (1400 / 3000) ** -0.7),
)
XRAY_CATALOGS = ("Chandra CSC 2.0", "XMM 4XMM-DR13", "eROSITA eRASS1")

SIMBAD_GALAXY = {
    "Sy1": ("AGN", "Seyfert 1"),
    "Sy2": ("AGN", "Seyfert 2"),
    "SyG": ("AGN", "Seyfert"),
    "LIN": ("AGN", "LINER"),
    "AGN": ("AGN", "AGN"),
    "SBG": ("STARBURST", "starburst galaxy"),
    "H2G": ("STAR_FORMING", "HII galaxy"),
    "EmG": ("STAR_FORMING", "emission-line galaxy"),
    "bCG": ("STAR_FORMING", "blue compact galaxy"),
}
SIMBAD_QSO = {"BLL": "BL Lac", "Bla": "blazar", "Sy1": "Seyfert 1", "Sy2": "Seyfert 2", "QSO": "quasar", "LIN": "LINER"}


# ----------------------------------------------------------------- helpers
# _num(row, *keys): first finite number; _text(row, *keys): first non-empty
# string ("nan" / "none" / "<NA>" are missing).  Shared with the axes.
_num, _text = ROW.num, ROW.clean_text


def _tag(tag, label, rule, basis):
    return {"tag": tag, "label": label, "rule": rule, "basis": basis}


def _parallax(row, min_snr=5.0):
    """(parallax, error) in mas when both are positive with S/N >= ``min_snr``, else None."""
    plx, eplx = _num(row, "gaia_dr3__parallax", "parallax"), _num(row, "gaia_dr3__parallax_error", "parallax_error")
    if plx is None or eplx is None or plx <= 0 or eplx <= 0 or plx / eplx < min_snr:
        return None
    return plx, eplx


def _catalogs(row):
    return set(str(row.get("catalogs") or "").split("|"))


def _mag(row, std_key, raw_flux_key=None, raw_mag_keys=(), offset=0.0):
    """AB magnitude from the harmonised ``std_mag__*`` column (Preprocess/units.py);
    falls back to the raw catalogue field when the row was not harmonised."""
    v = _num(row, std_key)
    if v is not None or std_key in row:  # harmonised: a missing value stays missing
        return v
    if raw_flux_key:
        return _ab_mag(_num(row, raw_flux_key))
    v = _num(row, *raw_mag_keys)
    return None if v is None or not 0 < v < 40 else v + offset  # PS1 -999 / SDSS -9999 sentinels


WISE_AB = {1: 2.699, 2: 3.339, 3: 5.174, 4: 6.620}  # units.WISE_AB (Jarrett+2011)


def _wise_vega(row, band):
    """WISE magnitude in the Vega system the WISE colour criteria are defined in.

    An empty harmonised column stays empty (stage 2 discarded the value), except for a row the C10 fill wrote (``V2_WISE_FILL``; ``ROW.filled_wise_vega``): the fill runs
    after stage 2 and puts W1 / W2 into ``allwise__W?mag`` only."""
    v = _num(row, f"std_mag__wise_w{band}")
    if v is not None or f"std_mag__wise_w{band}" in row:
        return ROW.filled_wise_vega(row, band) if v is None else v - WISE_AB[band]
    v = _num(row, f"allwise__W{band}mag")
    return v if v is not None and 0 < v < 40 else None


def _ab_mag(flux_nmgy):
    return 22.5 - 2.5 * math.log10(flux_nmgy) if flux_nmgy and flux_nmgy > 0 else None


def ls_dered_mags(row, bands, errors=False):
    """Legacy Surveys DR10 AB magnitudes corrected for Galactic extinction
    (flux / mw_transmission), {band: mag}, or None when a band is missing; with
    ``errors``, ({band: mag}, {band: 1-sigma mag error}) and the flux_ivar
    columns are required as well."""
    m, e = {}, {}
    for b in bands:
        f = _num(row, f"desi_legacy_surveys_dr10__flux_{b}")
        t = _num(row, f"desi_legacy_surveys_dr10__mw_transmission_{b}") or 1.0
        if f is None or f <= 0:
            return None
        m[b] = 22.5 - 2.5 * math.log10(f / t)
        if errors:
            iv = _num(row, f"desi_legacy_surveys_dr10__flux_ivar_{b}")
            if iv is None or iv <= 0:
                return None
            e[b] = 1.0857 / (f * math.sqrt(iv))
    return (m, e) if errors else m


@lru_cache(maxsize=1)
def sequence() -> pd.DataFrame:
    ref = pd.read_csv(ROOT / "reference" / "mamajek_dwarf_sequence.csv")
    ref["num"] = ref.SpT.map(spt_number)
    return ref


def spt_number(spt) -> float:
    """'K3V' -> 53.0, 'M2.5' -> 62.5 (O=0 ... Y=90); NaN when not an MK type."""
    m = re.match(r"^\s*([OBAFGKMLTY])\s*(\d+(?:\.\d+)?)?", str(spt))
    if not m:
        return float("nan")
    sub = float(m.group(2)) if m.group(2) else 5.0
    if sub >= 10:  # not an MK subtype ("M10", "Y10" would index past the letter list)
        return float("nan")
    return LETTERS.index(m.group(1)) * 10 + sub


def spt_label(num: float) -> str:
    letter = LETTERS[int(num // 10)]
    sub = num - (num // 10) * 10
    return f"{letter}{sub:g}"


@lru_cache(maxsize=16)
def _column_arrays(column: str):
    """(values, spectral numbers) of the dwarf sequence where ``column`` is
    defined; built once per column (2.19.0: was ~1 ms of pandas per call,
    about five calls per star)."""
    ref = sequence().dropna(subset=[column])
    return ref[column].to_numpy(float), ref.num.to_numpy(float)


def _nearest(column: str, value: float, lo=None, hi=None):
    x, num = _column_arrays(column)
    keep = np.ones(len(x), bool)
    if lo is not None:
        keep &= num >= lo
    if hi is not None:
        keep &= num <= hi
    x, num = x[keep], num[keep]
    if not len(x) or value < x.min() - 0.15 or value > x.max() + 0.15:
        return None  # outside the calibrated sequence
    return float(num[np.abs(x - value).argmin()])


@lru_cache(maxsize=1)
def _ms_arrays():
    ref = sequence().dropna(subset=["Bp-Rp", "M_G"]).sort_values("Bp-Rp")
    return ref["Bp-Rp"].to_numpy(float), ref["M_G"].to_numpy(float)


def _ms_abs_g(bprp0: float):
    x, y = _ms_arrays()
    if bprp0 < x[0] or bprp0 > x[-1]:
        return None
    return float(np.interp(bprp0, x, y))


def _ebv(row):
    v = _num(row, "std_ebv")
    if v is not None:
        return v
    t = _num(row, "desi_legacy_surveys_dr10__mw_transmission_g")
    if t and 0 < t <= 1:
        return -2.5 * math.log10(t) / R_DECAM_G
    return _num(row, "galex_ais__E(B-V)")


# SFD-type E(B-V) is the whole line of sight; a star inside the dust layer
# sees only the part in front of it.  Applied only with a parallax (2.23.0: a
# 20 pc star was dereddened by the full column, 0.4 mag in BP-RP); without one
# the full column is kept, as before.
# Vertical profile (2.53.0): the Drimmel & Spergel (2001, ApJ 556, 181) dust
# disc is sech^2(z / h), with a scale height that flares outward: 134 pc is
# their inner-disc value, 188 pc the value at the solar circle (literature
# review 2026-11-13; 2.23.0-2.52 used an exponential with 134 pc).  The
# column from the plane to height z is h tanh(z / h), so along a sight line
# at latitude b the fraction in front of distance d is
# tanh(d |sin b| / h) / tanh(L |sin b| / h).  Only the local value is used:
# stars with a parallax good enough for this are within a few kpc.
# 2.51.0 (scientific review 2026-11-11): the sight line ends where it leaves
# the dust disc (Galactocentric radius DUST_DISC_EDGE_PC, Sun at R0) at path
# length L, so the column stays finite as b -> 0 and the fraction tends to
# d / L in the plane.  The edge radius is our approximation of the dust disc's
# extent, not a fitted value; a 3-D dust map (e.g. Edenhofer et al. 2024) is
# the proper replacement (follow-up).  Gaia GSP-Phot extinctions are used
# instead of this model whenever they exist.
DUST_SCALE_HEIGHT_PC = 188.0
R0_PC = 8178.0  # GRAVITY Collaboration 2019, A&A 625, L10
DUST_DISC_EDGE_PC = 15000.0


def _galactic_lb(row):
    """Galactic (l, b) in degrees from the row's ICRS ra / dec, or None."""
    ra, dec = _num(row, "ra"), _num(row, "dec")
    if ra is None or dec is None:
        return None
    r, d = math.radians(ra), math.radians(dec)
    x, y, z = math.cos(d) * math.cos(r), math.cos(d) * math.sin(r), math.sin(d)
    # ICRS -> Galactic rotation (Hipparcos, ESA 1997)
    gx = -0.0548755604 * x - 0.8734370902 * y - 0.4838350155 * z
    gy = 0.4941094279 * x - 0.4448296300 * y + 0.7469822445 * z
    gz = -0.8676661490 * x - 0.1980763734 * y + 0.4559837762 * z
    return math.degrees(math.atan2(gy, gx)), math.degrees(math.asin(max(-1.0, min(1.0, gz))))


def _dust_fraction(row):
    """Fraction of the total line-of-sight E(B-V) in front of the star (1 without a parallax)."""
    p, lb = _parallax(row), _galactic_lb(row)
    if p is None or lb is None:
        return 1.0
    lon, b = lb
    d_pc = 1000.0 / p[0]
    return dust_fraction_in_front(d_pc, lon, b)


def dust_fraction_in_front(d_pc, lon_deg, b_deg):
    """Fraction of the sight-line dust column in front of distance ``d_pc``:
    sech^2 layer (scale height DUST_SCALE_HEIGHT_PC) truncated at the dust
    disc edge."""
    cl, cb = math.cos(math.radians(lon_deg)), math.cos(math.radians(b_deg))
    # in-plane distance from the Sun to the disc edge along longitude l
    s_plane = R0_PC * cl + math.sqrt(max(0.0, R0_PC * R0_PC * cl * cl - (R0_PC * R0_PC - DUST_DISC_EDGE_PC * DUST_DISC_EDGE_PC)))
    path = s_plane / max(cb, 1e-6)
    sb = abs(math.sin(math.radians(b_deg)))
    if d_pc >= path:
        return 1.0
    if sb < 1e-9:
        return d_pc / path
    lam = DUST_SCALE_HEIGHT_PC / sb
    return math.tanh(d_pc / lam) / math.tanh(path / lam)


# Protections of the SFD column of a STAR (task "mo", 2026-12-01; ``V2_DUST_GUARD``, comma list, empty = the behaviour above).  Measured on the APOGEE stars against their spectroscopic
# reddening (``benchmark/dust_guard/``): the column of SFD98 is about 1/0.78 times the reddening of the distant stars at moderate E(B-V) and saturates above E(B-V) ~ 1.5-2, and the full
# column of a star without a distance (parallax S/N < 5) is wrong by > 1 mag in E(BP-RP) at low latitude.
#   scale        multiply the SFD E(B-V) by DUST_SCALE (the median E_spec(B-V) / E_SFD of the distant stars at |b| >= 10 deg, nearest grid value)
#   cap          E(B-V) in front of the star at most DUST_CAP
#   nodist_lowb  a star without a parallax of S/N >= 5 at |b| < DUST_NODIST_B0 gets no correction (``not dereddened``; measured WORSE than scale + cap: kept for the comparison)
#   sequence     a correction that takes (BP-RP)0 out of the stellar sequence (+-0.15 mag of ``sequence()``) is dropped (``not dereddened``)
DUST_GUARD_TOKENS = ("scale", "cap", "nodist_lowb", "sequence")
DUST_SCALE = 0.78
DUST_CAP = 2.0
DUST_NODIST_B0 = 5.0
BPRP_SEQ_MIN, BPRP_SEQ_MAX = -0.12 - 0.15, 5.1 + 0.15  # the range of sequence()["Bp-Rp"] and the tolerance of ``_nearest``


def _dust_guard() -> frozenset:
    import os

    got = frozenset(t.strip() for t in os.environ.get("V2_DUST_GUARD", "").split(",") if t.strip())
    bad = got - set(DUST_GUARD_TOKENS)
    if bad:
        raise ValueError(f"V2_DUST_GUARD: unknown {sorted(bad)}; known: {list(DUST_GUARD_TOKENS)}")
    return got


def _sfd_ebv_in_front(row):
    ebv = _ebv(row)
    if ebv is None:
        return None
    guard = _dust_guard()
    if not guard:
        return ebv * _dust_fraction(row)
    if "nodist_lowb" in guard and _parallax(row) is None:
        lb = _galactic_lb(row)
        if lb is not None and abs(lb[1]) < DUST_NODIST_B0:
            return None
    e = ebv * _dust_fraction(row)
    if "scale" in guard:
        e *= DUST_SCALE
    if "cap" in guard:
        e = min(e, DUST_CAP)
    return e


def _sequence_rejects_sfd(row, ebv) -> bool:
    """``V2_DUST_GUARD=sequence``: the SFD correction ``ebv`` would take the Gaia (BP-RP)0 out of the stellar sequence, so it is dropped.  One decision for the colour
    (``_bprp0``) and the magnitude (``_ag``): dropping it for the colour only would pair an uncorrected colour with a corrected absolute magnitude in ``cmd_position``
    and could make a giant of a dwarf (Codex review of 2.64.3).  Only where the colour itself would come from SFD (no GSP-Phot E(BP-RP)) and a colour exists."""
    if ebv is None or "sequence" not in _dust_guard():
        return False
    bprp = _num(row, "gaia_dr3__bp_rp", "bp_rp")
    if bprp is None or _num(row, "gaia_dr3__ebpminrp_gspphot", "ebpminrp_gspphot") is not None:
        return False
    return not BPRP_SEQ_MIN <= bprp - E_BPRP_PER_EBV * ebv <= BPRP_SEQ_MAX


def _ag(row):
    """A_G: GSP-Phot, else the SFD column in front of the star x 2.74 (one fallback for all callers); 0 where ``V2_DUST_GUARD=sequence`` drops that SFD correction."""
    ag = _num(row, "gaia_dr3__ag_gspphot", "ag_gspphot")
    if ag is not None:
        return ag
    ebv = _sfd_ebv_in_front(row)
    return A_G_PER_EBV * ebv if ebv is not None and not _sequence_rejects_sfd(row, ebv) else 0.0


def _result(subclass, code, conf, rule, basis, **extra):
    return {"subclass": subclass, "code": code, "confidence": conf, "rule": rule, "basis": basis, **extra}


# -------------------------------------------------------------------- STAR
def _parse_mk(sp: str):
    """Spectral letter/subtype and luminosity class from an MK string."""
    s = sp.replace(" ", "")
    lum = None
    m = (
        re.search(r"(Ia|Ib|III|II|IV|VI|V)(?![IV])", s[1:]) if s else None
    )  # 2.22.0: qualifiers (b, e, n, CN) may follow
    if m:
        lum = m.group(1)
    num = spt_number(s)
    return num, lum


def _bprp0(row):
    bprp = _num(row, "gaia_dr3__bp_rp", "bp_rp")
    if bprp is None:
        return None, None
    e = _num(row, "gaia_dr3__ebpminrp_gspphot", "ebpminrp_gspphot")
    if e is not None:
        return bprp - e, "Gaia GSP-Phot E(BP-RP)"
    ebv = _sfd_ebv_in_front(row)
    if ebv is not None:
        if _sequence_rejects_sfd(row, ebv):
            return bprp, "not dereddened"  # the correction would leave the stellar sequence (V2_DUST_GUARD=sequence; _ag drops it too)
        return bprp - E_BPRP_PER_EBV * ebv, "SFD E(B-V) x 1.339 (part in front of the star)"
    return bprp, "not dereddened"


def star_spectral_type(row):
    sp = _text(row, "simbad__sp_type")
    if sp and sp[0] in LETTERS:
        num, lum = _parse_mk(sp)
        if num == num:
            return num, lum, "SIMBAD_SPTYPE", f"SIMBAD spectral type {sp}"
    for key, src in (("lamost_dr_catalog__SubClass", "LAMOST"), ("sdss_dr18_spectroscopy__subclass", "SDSS")):
        sub = _text(row, key)
        if not sub:
            continue
        num = spt_number(sub)
        # SDSS template subclasses of A/F/G stars are offset from the MK
        # colour scale on the benchmark (LITERATURE_SUBCLASS.md); K/M agree to
        # ~1 subtype.  Use them only when no photometric estimate exists.
        if src == "SDSS" and num == num and num < 50 and _bprp0(row)[0] is not None:
            continue
        if num == num:
            return num, None, f"{src}_SUBCLASS", f"{src} spectrum subclass {sub}"
    bprp0, how = _bprp0(row)
    teff = _num(row, "gaia_dr3__teff_gspphot", "teff_gspphot")
    n_bp = _nearest("Bp-Rp", bprp0) if bprp0 is not None else None
    n_te = _nearest("Teff", teff) if teff is not None else None
    if n_bp is not None and n_te is not None:
        # Mean of the two Gaia estimates: GSP-Phot models extinction and
        # metallicity from the BP/RP spectra, the colour is model-free.
        # On DESI DR1 stars the mean raises letter accuracy 0.61 -> 0.82.
        n = round((n_bp + n_te) / 2 * 2) / 2
        return (
            n,
            None,
            "GAIA_BPRP0_TEFF",
            (
                f"Gaia (BP-RP)0 = {bprp0:.2f} ({how}) -> {spt_label(n_bp)}, GSP-Phot Teff = "
                f"{teff:.0f} K -> {spt_label(n_te)} (Pecaut & Mamajek dwarf scale)"
            ),
        )
    if n_bp is not None:
        return n_bp, None, "GAIA_BPRP0", f"Gaia (BP-RP)0 = {bprp0:.2f} ({how}) on the Pecaut & Mamajek dwarf sequence"
    ebv = _ebv(row) or 0.0
    g = _mag(row, "std_mag__ls_g", "desi_legacy_surveys_dr10__flux_g")
    r = _mag(row, "std_mag__ls_r", "desi_legacy_surveys_dr10__flux_r")
    if g is not None and r is not None:
        gr0 = g - r - (R_DECAM_G - R_DECAM_R) * ebv
        if gr0 < 1.3:
            n = _nearest("g-r", gr0)
            if n is not None:
                return n, None, "LS_GR0", f"Legacy Surveys (g-r)0 = {gr0:.2f} on the Pecaut & Mamajek dwarf sequence"
    i = _mag(row, "std_mag__ps1_i", raw_mag_keys=("pan_starrs1_dr2_meanobject__iMeanPSFMag",))
    z = _mag(row, "std_mag__ps1_z", raw_mag_keys=("pan_starrs1_dr2_meanobject__zMeanPSFMag",))
    if i is not None and z is not None and i - z > 0.25:
        n = _nearest("i-z", i - z, lo=60)
        if n is not None:
            return n, None, "PS1_IZ", f"Pan-STARRS1 i-z = {i - z:.2f} on the Pecaut & Mamajek M-dwarf sequence"
    if n_te is not None:
        return n_te, None, "GAIA_TEFF", f"Gaia GSP-Phot Teff = {teff:.0f} K on the Pecaut & Mamajek scale"
    return None, None, None, "no spectral type, colour or Teff available"


# Giant spectral types (2.53.0, literature review 2026-11-13).  The
# photometric types above use the Pecaut & Mamajek dwarf sequence.  Colour ->
# Teff is nearly the same for giants and dwarfs (10-20 K at the boundaries),
# but the Teff -> spectral-type scale is not: a BP-RP = 1.2 star (~4800 K) is
# K3 V but G8 III, so a giant was typed about 5 subtypes too late.  For class
# III stars with a photometric type, the Teff of that dwarf type is converted
# with the interferometric giant calibration of van Belle et al. (2021, ApJ,
# doi:10.3847/1538-4357/ac1687, Table 8): piecewise-linear Teff = a ST + b on
# their index (G0 = 50, K0 = 60, M0 = 66; K giants end at K5), fitted to 191
# giants G0 III - M7.75 III with median residuals ~50 K.  Outside their linear
# range (hotter than G1 III, cooler than M5.5 III: 3134 K plateau) the dwarf
# type is kept.
GIANT_TEFF_FITS = ((51.0, 61.0, -52.74, 7856.0), (61.0, 64.0, -199.41, 16751.0), (64.0, 71.5, -85.98, 9491.0))
PHOTOMETRIC_SPT_RULES = {"GAIA_BPRP0_TEFF", "GAIA_BPRP0", "LS_GR0", "GAIA_TEFF"}


@lru_cache(maxsize=1)
def _dwarf_teff_arrays():
    ref = sequence().dropna(subset=["Teff", "num"]).sort_values("num")
    return ref.num.to_numpy(float), ref.Teff.to_numpy(float)


def dwarf_teff(num: float) -> float:
    """Teff of a spectral number on the Pecaut & Mamajek dwarf sequence."""
    x, y = _dwarf_teff_arrays()
    return float(np.interp(num, x, y))


def giant_spectral_number(teff: float):
    """Our spectral number (G0 = 40, K0 = 50, M0 = 60; half subtypes) of a
    class III giant at ``teff`` on the van Belle et al. (2021) scale, or None
    outside G1 III - M5.5 III."""
    st = None
    for lo, hi, a, b in GIANT_TEFF_FITS:
        if a * hi + b <= teff <= a * lo + b:
            st = (teff - b) / a
            break
    if st is None:
        (lo1, hi1, a1, b1), (lo2, _, a2, b2) = GIANT_TEFF_FITS[:2]
        if a2 * lo2 + b2 < teff < a1 * hi1 + b1:  # 4587-4640 K: the step between their fits at K1
            st = 61.0
        else:
            return None
    if st < 60:  # G: their 50-59 -> our 40-49
        ours = st - 10
    elif st < 65.5:  # K0-K5: their 60-65 -> our 50-55 (no K6-K9 giants in their scale)
        ours = min(st, 65.0) - 10
    else:  # M0 = their 66 -> our 60
        ours = max(st, 66.0) - 6
    return round(ours * 2) / 2


def cmd_position(row):
    """(M_G, height above the dwarf sequence dM = M_G - M_G,MS, (BP-RP)0) for a
    parallax S/N >= 5, else None.  Negative dM = brighter than the sequence."""
    p = _parallax(row)
    gmag = _num(row, "gaia_dr3__phot_g_mean_mag", "phot_g_mean_mag")
    bprp0, _ = _bprp0(row)
    if None in (p, gmag, bprp0):
        return None
    mg = gmag + 5 * math.log10(p[0]) - 10 - _ag(row)
    ms = _ms_abs_g(bprp0)
    return None if ms is None else (mg, mg - ms, bprp0)


# Spectroscopic atmospheric parameters (2.6.0): LAMOST LASP (Luo et al. 2015;
# errors ~110 K, 0.2 dex in log g, 0.1 dex in [Fe/H]) and Gaia GSP-Spec from
# RVS spectra (Recio-Blanco et al. 2023), accepted when the flags of the
# parameter are 0 (positions 1/4/8/13 for Teff, 2/5/8/13 for log g, 3/6/8 for
# [M/H]; Babusiaux et al. 2023, DR3 validation).  On 388 benchmark stars with
# LAMOST parameters the log g class agrees with the Gaia CMD class for 219 of
# 221 dwarfs, while GSP-Phot log g finds 1 of the 22 LAMOST giants.
GSPSPEC_FLAG_POS = {"teff": (1, 4, 8, 13), "logg": (2, 5, 8, 13), "mh": (3, 6, 8)}


def _gspspec_ok(flags, par, row=None):
    """GSP-Spec parameter usable?  The collector stores the decision
    (gspspec_<par>_ok, from the zero-padded flags); otherwise the flags string
    is read here, restoring the leading zeros a numeric round trip removes."""
    if row is not None:
        ok = _num(row, f"gaia_dr3__gspspec_{par}_ok", f"gspspec_{par}_ok")
        if ok is not None:
            return ok == 1
    raw = str(flags or "").strip().lstrip("F")
    if "e" in raw.lower():  # float notation (>= 1e16): digits already lost
        return False
    f = raw.split(".")[0]
    if not f.isdigit():
        return False
    f = f.zfill(41)
    return all(f[i - 1] == "0" for i in GSPSPEC_FLAG_POS[par])


def spectro_params(row):
    """{'teff', 'logg', 'feh', 'source'} from a spectroscopic survey, or None."""
    teff, logg, feh = (_num(row, f"lamost_dr_catalog__lasp_{k}") for k in ("teff", "logg", "feh"))
    if teff is not None and logg is not None:
        return {"teff": teff, "logg": logg, "feh": feh, "source": "LAMOST"}
    flags = _text(row, "gaia_dr3__flags_gspspec", "flags_gspspec")
    teff, logg, mh = (_num(row, f"gaia_dr3__{k}_gspspec", f"{k}_gspspec") for k in ("teff", "logg", "mh"))
    if teff is not None and logg is not None and _gspspec_ok(flags, "teff", row) and _gspspec_ok(flags, "logg", row):
        # DR4 publishes the CALIBRATED values (the collector sets gspspec_calibrated = 1): the DR3 polynomials below must not be applied a second time
        done = _num(row, "gaia_dr3__gspspec_calibrated", "gspspec_calibrated") == 1
        mh = (mh if done else gspspec_mh_calibrated(mh, logg)) if mh is not None and _gspspec_ok(flags, "mh", row) else None
        return {"teff": teff, "logg": logg if done else gspspec_logg_calibrated(logg), "feh": mh, "source": "GSPSPEC"}
    return None


# GSP-Spec calibrations recommended by the producers (Recio-Blanco et al.
# 2023, Sect. 9.1, Eqs. 1-2 and Table 3; Fouesneau et al. 2023, App. A):
# GSP-Spec log g is biased low, more for giants; [M/H] of giants is
# underestimated and of dwarfs overestimated.  Both corrections are
# polynomials in the uncalibrated log g (literature-based row for [M/H]).
GSPSPEC_LOGG_CAL = (0.4496, -0.0036, -0.0224)
GSPSPEC_MH_CAL = (0.274, -0.1373, -0.0050, 0.0048)


def gspspec_logg_calibrated(logg):
    return logg + sum(c * logg**i for i, c in enumerate(GSPSPEC_LOGG_CAL))


def gspspec_mh_calibrated(mh, logg_raw):
    return mh + sum(c * logg_raw**i for i, c in enumerate(GSPSPEC_MH_CAL))


# Gaia DR3 ESP-ELS emission-line classes from BP/RP spectra (Creevey et al.
# 2023; DR3 documentation 11.3.7).  Checked against SIMBAD on 4000 ESP-ELS
# stars (2.6.2, benchmark/evaluate_bright.py): "TTauri" matched a young-star
# type for 2 % (most are long-period variables), "HerbigStar" 30 %, "beStar"
# 27 %, while 40-80 % are emission-line stars of some kind.  Only the
# emission itself is used (tag); the class label decides nothing.
# classlabel_espels_flag 0/1/2 = gap between the two highest class
# probabilities >= 0.8/0.6/0.4 (DR3 documentation 11.3.7); +10 / +20 mark
# GSP-Phot parameters inconsistent with / removed for the spectral type.
ESP_ELS = {
    "bestar": ("BE", "Be star (emission-line B star)"),
    "herbigstar": ("YSO", "Herbig Ae/Be star (young stellar object)"),
    "ttauri": ("YSO", "T Tauri star (young stellar object)"),
    "reddwarfemstar": ("DME", "active M dwarf (dMe)"),
    "wc": ("WR", "Wolf-Rayet star (WC)"),
    "wn": ("WR", "Wolf-Rayet star (WN)"),
    "planetarynebula": ("PN", "planetary nebula (central star)"),
}


def emission_line_class(row):
    """(kind, name, basis) from Gaia ESP-ELS, or None."""
    label = _text(row, "gaia_dr3__classlabel_espels", "classlabel_espels")
    if not label:
        return None
    flag = _num(row, "gaia_dr3__classlabel_espels_flag", "classlabel_espels_flag")
    hit = ESP_ELS.get(label.replace(" ", "").replace("_", "").lower())
    if hit is None or (flag is not None and flag > 2):
        return None
    return (
        hit[0],
        hit[1],
        f"Gaia ESP-ELS class {label}"
        + (f" (flag {flag:.0f}: top-two probability gap >= 0.4)" if flag is not None else ""),
    )


GIANT_MAX_LOGG = 3.5


def _logg_class(logg, lim):
    """Ciardi et al. (2011) separate dwarfs from evolved stars; the overlap
    near log g 3.7 is "likely dominated by sub-giants", so below their
    boundary only log g < 3.5 is a giant (III), the rest IV (2.17.0)."""
    if logg > lim:
        return "V"
    return "III" if logg < GIANT_MAX_LOGG else "IV"


def _giant_logg_limit(teff):
    # Ciardi et al. (2011, AJ 141, 108) dwarf / evolved-star boundary for Kepler targets.
    return 4.0 if teff <= 4250 else (5.2 - 2.8e-4 * teff if teff < 6000 else 3.5)


def star_luminosity_class(row):
    pos = cmd_position(row)
    if pos is not None:
        mg, dm, bprp0 = pos
        # Unresolved equal-mass binaries sit up to 0.75 mag above the MS
        # (Hurley & Tout 1998); metallicity/age spread adds ~0.3 mag.
        # White dwarfs: the Gentile Fusillo et al. (2021, Eq. 1) locus
        # M_G > 6 + 5 (BP-RP), the same cut as branches/star.py (2.17.0;
        # was dM > 3, which reaches ~2 mag above the WD locus).
        if mg > 6.0 + 5.0 * bprp0:
            return (
                None,
                "GAIA_CMD",
                f"M_G = {mg:.2f} at (BP-RP)0 = {bprp0:.2f}: white-dwarf region (Gentile Fusillo+2021)",
            )
        if dm > 1.0:
            # Metal-poor subdwarfs lie 1-2 mag below the solar-metallicity
            # sequence (Kuiper 1939; Gizis 1997).  On the SDSS benchmark stars
            # with 1 < dM <= 3 have median GSP-Phot [M/H] = -1.4 (MS: -0.66).
            # Blue objects there are hot subdwarfs, WD+MS binaries or CVs
            # (Culpan et al. 2022), not metal-poor dwarfs.
            if bprp0 < 0.3 or dm > 3.0:
                return (
                    None,
                    "GAIA_CMD",
                    f"M_G = {mg:.2f}, {dm:+.2f} mag below the dwarf sequence at (BP-RP)0 = {bprp0:.2f} (hot subdwarf / WD+MS region)",
                )
            return "VI", "GAIA_CMD", f"M_G = {mg:.2f}, {dm:+.2f} mag below the dwarf sequence (subdwarf)"
        if dm > -1.0:
            return "V", "GAIA_CMD", f"M_G = {mg:.2f}, {dm:+.2f} mag from the dwarf sequence"
        # Giants proper are >= 3 mag above the dwarf sequence at red colours;
        # Ruiz-Dern et al. (2018) select red giants with M_G < 4.  Between,
        # red stars are subgiants, pre-main-sequence stars or overluminous
        # binaries (2.17.0; was "III" for any red star 1 mag above).
        if dm <= -3.0 or (mg < 4.0 and dm <= -2.5) or (mg < 4.0 and bprp0 >= 1.3):
            return "III", "GAIA_CMD", f"M_G = {mg:.2f}, {dm:+.2f} mag above the dwarf sequence"
        return (
            "IV",
            "GAIA_CMD",
            f"M_G = {mg:.2f}, {dm:+.2f} mag above the dwarf sequence (subgiant / pre-main-sequence)",
        )
    sp = spectro_params(row)
    if sp is not None:
        lim = _giant_logg_limit(sp["teff"])
        name = {"LAMOST": "LAMOST LASP", "GSPSPEC": "Gaia GSP-Spec"}[sp["source"]]
        return (
            _logg_class(sp["logg"], lim),
            f"{sp['source']}_LOGG",
            f"{name} log g = {sp['logg']:.2f} at Teff = {sp['teff']:.0f} K vs giant boundary {lim:.2f} (spectroscopic)",
        )
    teff, logg = _num(row, "gaia_dr3__teff_gspphot", "teff_gspphot"), _num(
        row, "gaia_dr3__logg_gspphot", "logg_gspphot"
    )
    if teff is not None and logg is not None:
        lim = _giant_logg_limit(teff)
        return _logg_class(logg, lim), "GAIA_LOGG", f"GSP-Phot log g = {logg:.2f} vs giant boundary {lim:.2f}"
    return None, None, "no parallax or log g"


# Tangential-velocity selections of Babusiaux et al. (2018, A&A 616, A10,
# Gaia DR2 HRDs): thin disc V_T < 40, thick disc 60-150, halo > 200 km/s.
# Between the windows the population is left open.  2.53.0 (literature
# review 2026-11-13): Babusiaux et al. do call the V_T < 40 km/s sample thin
# disc, but about 95 % of the stars within 100 pc are thin-disc stars, so a
# thin-disc tag tells the user almost nothing; only the minority populations
# (thick disc, halo) are tagged.
POPULATION_VT = (("THICK_DISC", 60.0, 150.0), ("HALO", 200.0, float("inf")))
POP_LABEL = {"THICK_DISC": "thick-disc star", "HALO": "halo star"}
RUWE_BINARY = 1.4  # Lindegren et al. (2018); Belokurov et al. (2020)
# Per Gaia release (Preprocess/gaia_assumptions.py is the table; a test pins this copy to it).  DR4 keeps ruwe "with the same name and nominal meaning" but
# re-normalises it and names no threshold (ESA DR4 documentation): the DR4 value is the quantile of PREREG 7.2 candidate (b) (the RUWE that flags as many
# G <= 18 sources as 1.4 does in DR3), chosen on the 36 ruwe_cal cones by the pre-registered rule (ADDENDUM 2b).  Validation failed 2026-12-07 (PREREG_DR4_CRITERIA 3.3, the 72
# independent D2 cones, G <= 18, sources with a RUWE): DR4 - DR3 = +1.11 pp, 95 % interval [-0.23, +2.76] pp, not inside +-1.0 pp; the pre-registered rule keeps the
# threshold.  Note 10.1 % of the DR4 G <= 18 sources have no RUWE at all (environment-origin and NSS-origin solutions), against 1.2 % in DR3: the flag is not attached to them.
RUWE_BINARY_BY_RELEASE = {"DR3": 1.4, "DR4": 1.158488}
# DR4 (evaluation session 2026-12-07): an ``astrometry_origin`` in this tuple with no RUWE does not give a "good" parallax (``_good_parallax``).  Environment-origin solutions mostly carry no RUWE
# (results_criteria_values_2026-12-07/README.md 12.6: 42.3 % of the DR3 RUWE > 1.4, G <= 18 sources become DR4 sources without a RUWE), so the RUWE test cannot see a companion there and S/N >= 5 alone
# is not enough.  A test pins this copy to ``gaia_assumptions.parallax_needs_ruwe_origins``; DR3 rows have no such column and are not touched.
RUWE_REQUIRED_ORIGINS_BY_RELEASE = {"DR3": (), "DR4": ("gaia_source_environment",)}
# DR4 sub-tag CLOSE_COMPANION (PREREG_DR4_CRITERIA ADDENDUM 5k; evaluation session 2026-12-07 10:44Z).  A catalogue fact like NSS_BINARY: no threshold, the class is not changed.
# Evidence (v2/LITERATURE_G_SEAPIPE_2026-12-07.md, research session, branch ccr-11b302f6-pzbklm commit fe9f4dd; ✔ the quotes are that document's, read by the work session through git, the
# ESA pages themselves were not opened by it):
#  - SEAPipe exists "to find the undetected bound or chance projection companions of the Gaia sources" and, where one is found, "to disentangle its measurements from those of the on-board
#    detected primary source": whether the neighbour is a bound companion or a chance projection is NOT part of what the module decides (so neither is the tag's claim);
#  - ``astrometry_origin = gaia_source_environment`` is "single-star astrometric solutions from the source environment analysis module (SEAPipe)";
#  - ``ruwe`` is null for these sources, so ASTROMETRIC_BINARY cannot see them (the same gap NSS_BINARY covers for the NSS origins);
#  - ✗ not found: a separation or magnitude-difference condition, and whether a gaia_source row of this origin is the primary or the secondary of the pair -- the tag therefore says "this
#    row's astrometry came from the module that handles close neighbours", not "this row is the companion".
# ✗ expectation, not measured: in dense star fields a larger share of the neighbours are chance projections (more stars per area within the same radius).
# DR3 rows have no such column and are not touched (release gate as for NSS_BINARY).  The label must not contain the word "binary": ``app/qt_icons.kind_of`` draws the binary glyph for
# any sub-class tag text containing it (a test in app/tests pins that).  The origin literal is the same as in RUWE_REQUIRED_ORIGINS_BY_RELEASE and in fix_dr4_reports.ENV (tests pin both).
CLOSE_COMPANION_ORIGINS_BY_RELEASE = {"DR3": (), "DR4": ("gaia_source_environment",)}
CLOSE_COMPANION_LABEL = "close companion source (resolved by Gaia DR4 source-environment analysis)"
# Tags that are never the fallback label of a star with no other sub-class evidence (``classify``: first tag -> ``subclass``, code ``STAR:?``).  Evaluation session decision 2026-12-07
# (README results_criteria_values_2026-12-07 14.8): the fallback label reads as "what kind of star this is", and CLOSE_COMPANION says only where the astrometry came from -- 55.5 % of the
# sources it marks had DR3 RUWE <= 1.4 (14.2) and the share of chance projections grows with density, so it must not be offered as a kind.  The tag stays in ``tags`` (``subclass_tags``,
# ``subclass_json``); the label, code, rule, basis and status of such a star are those it has without the tag (a test pins that, tag present or not).  Only DR4 rows can carry it.
NO_LABEL_TAGS = frozenset({"CLOSE_COMPANION"})


def _origin_in(row, table):
    """True where this row's release (no column: DR3) lists its ``astrometry_origin`` in ``table`` ({release: origins}); an unknown release lists nothing, no ``astrometry_origin`` column means False."""
    rel = str(_text(row, "gaia_dr3__gaia_release", "gaia_release") or "DR3").strip().upper()
    origin = _text(row, "gaia_dr3__astrometry_origin", "astrometry_origin")
    return origin is not None and origin.lower() in table.get(rel, ())  # ``_text`` strips and returns None for an empty or null value


def ruwe_binary_for(row):
    """The RUWE threshold of the release this row's Gaia columns come from (no column: DR3).  An unknown release raises instead of inheriting DR3's number."""
    rel = str(_text(row, "gaia_dr3__gaia_release", "gaia_release") or "DR3").strip().upper()
    if rel not in RUWE_BINARY_BY_RELEASE:
        raise LookupError(f"no RUWE threshold for Gaia {rel}")
    return RUWE_BINARY_BY_RELEASE[rel]


def ruwe_required_here(row):
    """True where this row's Gaia astrometry comes from an origin whose parallax needs a RUWE to count as good (DR4 environment origin; the table above) -- the row's release is
    read like ``ruwe_binary_for`` does, and no ``astrometry_origin`` column means False."""
    return _origin_in(row, RUWE_REQUIRED_ORIGINS_BY_RELEASE)


def close_companion_here(row):
    """True where this row is a DR4 row whose astrometry comes from the source-environment (SEAPipe) module: the CLOSE_COMPANION tag (``star_tags``)."""
    return _origin_in(row, CLOSE_COMPANION_ORIGINS_BY_RELEASE)


def star_tags(row):
    tags = []
    p = _parallax(row)
    pmra, pmdec = _num(row, "gaia_dr3__pmra"), _num(row, "gaia_dr3__pmdec")  # Gaia only (2.61.4: no bare pmra shared with SIMBAD)
    if p is not None and pmra is not None and pmdec is not None:
        vt = 4.74047 * math.hypot(pmra, pmdec) / p[0]
        for pop, lo, hi in POPULATION_VT:
            if lo <= vt < hi:
                tags.append(
                    _tag(
                        pop,
                        POP_LABEL[pop],
                        "GAIA_VTAN",
                        f"V_T = {vt:.0f} km/s (Babusiaux+2018 windows 60-150 / 200)",
                    )
                )
    ruwe = _num(row, "gaia_dr3__ruwe", "ruwe")
    # For AGB stars a high RUWE "more likely reflects detector saturation,
    # stellar size, or convective photocentre shifts than binarity"
    # (Andriantsaralaza et al. 2022): no binary tag for them (2.17.0).
    ruwe_limit = ruwe_binary_for(row)
    if ruwe is not None and ruwe > ruwe_limit and not agb_candidate(row):
        tags.append(
            _tag(
                "ASTROMETRIC_BINARY",
                "astrometric binary candidate",
                "GAIA_RUWE",
                f"RUWE = {ruwe:.2f} > {ruwe_limit:g} (unresolved companion; Belokurov+2020)",
            )
        )
    # Gaia DR4 (3.0.0, PREREG_DR4_PAIRED A1.11; evaluation session decision 2026-12-04): a source whose astrometry was consolidated from a NON-SINGLE-STAR
    # solution is a binary that Gaia itself published as one.  This is a catalogue fact, not a threshold: the DR4 data model (gaia_source.astrometry_origin,
    # original text) lists "Non-single star astrometric solutions: nss_acceleration_astro, nss_two_body_orbit, nss_vim_fl, nss_multiple_orbits" as the
    # origins that name the NSS table holding the solution, and says RUWE is null for most of them (so the RUWE tag above cannot see them: the two marks
    # complement each other).  DR3 rows have no such column and are not touched (the release gate keeps even a stray column from tagging a DR3 row).
    origin = _text(row, "gaia_dr3__astrometry_origin", "astrometry_origin")
    if origin and str(origin).strip().lower().startswith("nss_") and str(_text(row, "gaia_dr3__gaia_release", "gaia_release") or "DR3").strip().upper() == "DR4":
        tags.append(
            _tag(
                "NSS_BINARY",
                "binary (Gaia DR4 non-single-star solution)",
                "GAIA_DR4_NSS",
                f"gaia_source.astrometry_origin = {str(origin).strip()}: the astrometry comes from Gaia DR4's own non-single-star solution (catalogue lookup, no threshold)",
            )
        )
    # Gaia DR4 source-environment origin (ADDENDUM 5k; see CLOSE_COMPANION_* above): after NSS_BINARY (one row has one origin, so the two never stand together), before NEARBY.
    if close_companion_here(row):
        tags.append(
            _tag(
                "CLOSE_COMPANION",
                CLOSE_COMPANION_LABEL,
                "GAIA_DR4_ENVIRONMENT",
                "gaia_source.astrometry_origin = gaia_source_environment: Gaia DR4 processed this source together with its close neighbours; it does not say whether the neighbour is "
                "a bound companion or a chance projection, and in dense star fields a larger share are chance projections (catalogue lookup, no threshold)",
            )
        )
    # No tag from the Gaia DSC "binary" class (removed 2.17.0): its purity
    # is 0.075 and completeness 0.002 (Delchambre et al. 2023, Table 3; "the
    # results on the binary class are largely meaningless").
    # Distance and motion.
    near = _parallax(row, 10.0)
    if near is not None and near[0] > 10.0:
        # Inside the Gaia Catalogue of Nearby Stars volume (100 pc;
        # Gaia Collaboration, Smart et al. 2021).
        plx, eplx = near
        tags.append(
            _tag(
                "NEARBY",
                f"nearby star ({1000 / plx:.0f} pc)",
                "GAIA_PARALLAX",
                f"parallax {plx:.2f} +- {eplx:.2f} mas (< 100 pc)",
            )
        )
    if pmra is not None and pmdec is not None and math.hypot(pmra, pmdec) > 150.0:
        tags.append(
            _tag(
                "HIGH_PM",
                "high-proper-motion star",
                "GAIA_PM",
                f"mu = {math.hypot(pmra, pmdec):.0f} mas/yr > 150 (LSPM limit; Lepine & Shara 2005)",
            )
        )
    # Red clump: core-helium-burning giants, M_G = 0.495 + 1.121 (G - Ks - 2.1)
    # (Ruiz-Dern et al. 2018, A&A 609, A116; intrinsic spread ~0.2 mag).
    pos = cmd_position(row)
    gmag = _num(row, "gaia_dr3__phot_g_mean_mag", "phot_g_mean_mag")
    ks = _num(row, "2mass_psc__Kmag", "allwise__Kmag")
    if pos is not None and gmag is not None and ks is not None:
        mg, dm, bprp0 = pos
        gk = gmag - ks
        if 1.8 <= gk <= 2.6 and dm <= -2.5:
            m_rc = 0.495 + 1.121 * (gk - 2.1)
            if abs(mg - m_rc) <= 0.5:
                tags.append(
                    _tag(
                        "RED_CLUMP",
                        "red-clump giant candidate",
                        "GAIA_RC",
                        f"M_G = {mg:.2f} vs red clump {m_rc:.2f} at G-Ks = {gk:.2f} (Ruiz-Dern+2018)",
                    )
                )
    # Mid-IR excess over the photosphere (stellar W1-W2 ~ W2-W3 ~ 0, Vega):
    # lower bounds of the Koenig et al. (2012) class II locus.  Dusty discs
    # (YSOs, debris discs) or circumstellar shells (AGB); background
    # galaxies can mimic it.
    w1, w2, w3 = (_wise_vega(row, k) for k in (1, 2, 3))
    ew3 = _num(row, "std_magerr__wise_w3", "allwise__e_W3mag")
    if None not in (w1, w2, w3, ew3) and ew3 < 0.2 and w1 - w2 > 0.25 and w2 - w3 > 1.0:
        tags.append(
            _tag(
                "IR_EXCESS",
                "infrared-excess star (dust disc / shell candidate)",
                "WISE_IR_EXCESS",
                f"W1-W2 = {w1 - w2:.2f} > 0.25, W2-W3 = {w2 - w3:.2f} > 1.0 (Koenig+2012)",
            )
        )
    xr = _catalogs(row) & set(XRAY_CATALOGS)
    if xr:
        # Stellar X-rays trace coronal activity (young / fast rotators / active binaries).
        tags.append(_tag("XRAY", "X-ray active star", "XRAY", ", ".join(sorted(xr))))
    sp = spectro_params(row)
    if sp is not None and sp["feh"] is not None and sp["feh"] < -1.0:
        # Beers & Christlieb (2005): [Fe/H] < -1 metal-poor, < -2 very metal-poor.
        very = sp["feh"] < -2.0
        tags.append(
            _tag(
                "VERY_METAL_POOR" if very else "METAL_POOR",
                "very metal-poor star" if very else "metal-poor star",
                f"{sp['source']}_FEH",
                f"spectroscopic [Fe/H] = {sp['feh']:.2f} ({sp['source']}; Beers & Christlieb 2005)",
            )
        )
    # GSP-Phot [M/H] is not used for the metal-poor tag (2.6.2): against
    # APOGEE DR17 its [M/H] < -1 flag has precision 0.15 / recall 0.14
    # (0-0.25 at any cut), against GSP-Spec 0.78 / 0.89 and LAMOST 0.98 / 0.88.
    els = emission_line_class(row)
    if els is not None:
        tags.append(
            _tag(
                "EMISSION_LINE",
                "H-alpha emission-line star",
                "GAIA_ESP_ELS",
                f"{els[2]}; class label not used (SIMBAD agreement 2-30 %)",
            )
        )
    var = str(row.get("variability_class") or "")
    if var and var not in ("UNKNOWN", "nan", "None"):
        sub = row.get("variability_subtype")
        name = var.replace("_", " ").lower() + (f" ({sub})" if isinstance(sub, str) and sub else "")
        tags.append(
            _tag(
                f"VAR_{var}",
                f"{name} variable",
                "VARIABILITY_AXIS",
                f"variability axis: {row.get('variability_status', '')}",
            )
        )
    return tags


# ------------------------------------------------------------ AGB chemistry
# AGB stars are oxygen-rich (C/O < 1; silicate dust, M-type spectra) or
# carbon-rich (C/O > 1; amorphous-carbon/SiC dust, C-type spectra) after third
# dredge-up.  Order of evidence: spectra / curated types, the Suh (2021)
# catalogue, then photometry.  The photometric models are only applied to AGB
# candidates (long-period variables or AGB physical class): on ordinary stars
# the same colours mean nothing (benchmark stars with J-Ks >= 1 mostly have
# W_RP - W_KJ >= 0.9).
#
# Photometric chemistry (2.6.0): logistic models in agb_chemistry_model.json,
# fitted (benchmark/fit_agb_chemistry.py) on half of two truth sets and
# scored on the other half (benchmark/agb_truth):
#   * Suh (2021) O-AGB / C-AGB stars: IR-selected, dusty;
#   * GCVS Miras / semiregulars / irregulars with literature spectral types
#     (Samus et al. 2017): mostly dust-free M giants.  Without them the 2.5.3
#     models (Suh only) called 60 % of field Gaia LPVs carbon-rich, because
#     "little dust" meant "carbon" in the Suh set.
# Cascade (first model whose inputs exist; saturated WISE bands masked):
#   1. W_RP - W_KJ (Lebzelter et al. 2018), Ks - W3, Gaia LPV C-star flag
#      (Lebzelter et al. 2023): 97.1 % on 3760 test stars;
#   2. W_RP - W_KJ, J - Ks, C-star flag: 98.5 % on 2027;
#   3. W_RP - W_KJ, J - Ks: 79.0 % on 614;
#   4. J - Ks, Ks - W3, W1 - W2, W3 - W4: 88.5 % on 26.
#   A Ks - W3 model without the flag was dropped (73.8 %: dusty O-rich and
#   dust-free stars overlap).  Within 0.15 of p = 0.5: "chemistry uncertain".
#   All together (agb_chemistry_model.json "test", 50/50 split of the same
#   lists, no external set): 95.8 % at 84.9 % coverage (Suh 93.1 %, GCVS
#   98.7 %; C precision 0.919, O 0.968).  On 23 969 field LPVs in random
#   cones it predicts C for only 3.3 %, while the Gaia C-star flag marks
#   24.4 %: on the field population the model and the flag disagree strongly,
#   which the in-list test cannot show (numbers corrected 2.51.0; the old
#   comment said 94.6 % and 25.7 %, values of an earlier model).
# The published single cuts did worse on these mostly dust-obscured Galactic
# AGB stars: W_RP - W_KJ >= 0.9 (Mowlavi+2019) 68.5 %, the AllWISE line of
# Lian et al. (2014) 75.4 %; WISE colours alone (46.6 % on stars without
# 2MASS) are not used.  Ks - W3 carries most of the separation: silicate dust
# brightens W3 (O-rich median 1.93 vs C-rich 1.02).
# Silicate (dusty O-rich) AGB: O-rich with Ks - W3 > 1.0 (98.4 % of the Suh
# O-AGB stars; an M-giant photosphere has Ks - W3 near 0).
AGB_DUST_KW3 = 1.0
# Luminosity veto (2.6.0).  AGB stars are brighter than the red clump
# (M_Ks = -1.61; Alves 2000, ApJ 539, 732; Hawkins et al. 2017, MNRAS 471,
# 722).  With a good parallax (S/N >= 5, RUWE < 1.4) a star fainter than
# M_Ks = -1 is not on the AGB.  Measured on the Suh (2021) stars with good
# astrometry: no O-rich AGB star is fainter than M_Ks = -1, but 263 of the
# 1565 "C-rich" ones are (median G - Ks = 2.2 against 5.4 for the bright ones, none
# a Gaia LPV): dwarf and CH carbon stars from the general carbon-star
# catalogue.  Of those, M_G > 5 marks a dwarf carbon star (dC; the screen of
# Li et al. 2024, ApJS 271, 12, LAMOST DR7 carbon stars; Green 2013).
AGB_MAX_MKS = -1.0
DC_MIN_MG = 5.0
# RGB tip: M_Ks = -6.2 (2MASS LMC tip Ks = 12.3 at m - M = 18.5; Nikolaev &
# Weinberg 2000; Ks tip intercept -6.28, Gorski et al. 2018).  The tip is
# colour- and metallicity-dependent (brighter, ~-6.5 to -7, for metal-rich
# disc giants), so this is a conservative value.  Between the clump and the
# tip an LPV can be a red giant (RGB) or an AGB star (early AGB and low-mass
# thermally pulsing AGB stars sit there too), which photometry cannot
# separate: 340 of the
# Gaia DR3 LPVs with good parallaxes in random cones lie there
# (benchmark/evaluate_agb_contamination.py).  They are named "red giant
# (RGB or AGB below the tip)" with luminosity class III instead of AGB.
RGB_TIP_MKS = -6.2
A_KS_PER_A_G = 0.137  # A_K/A_V = 0.114 (Cardelli et al. 1989), A_G/A_V = 0.83
AGB_VARIABILITY = {"LPV", "MIRA"}
WISE_SAT_VEGA = (8.0, 6.7, 3.8, -0.4)
# SIMBAD codes: AB* is the AGB code ("AGB*" is its label; 2.22.0), Mi* is its child.
SIMBAD_AGB = {"AB*", "C*", "S*", "Mi*", "LP*", "OH*", "pA*"}


@lru_cache(maxsize=1)
def _agb_model():
    import json

    try:
        return json.loads((ROOT / "agb_chemistry_model.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def wesenheit_dw(row):
    """W_RP - W_KJ (Gaia RP/BP Vega, 2MASS J/Ks Vega), or None."""
    rp = _num(row, "gaia_dr3__phot_rp_mean_mag", "phot_rp_mean_mag")
    bp = _num(row, "gaia_dr3__phot_bp_mean_mag", "phot_bp_mean_mag")
    j = _num(row, "2mass_psc__Jmag", "allwise__Jmag")
    k = _num(row, "2mass_psc__Kmag", "allwise__Kmag")
    if None in (rp, bp, j, k):
        return None
    return (rp - 1.3 * (bp - rp)) - (k - 0.686 * (j - k))


def agb_features(row):
    """Colour features of the AGB chemistry models (Vega magnitudes)."""
    j = _num(row, "2mass_psc__Jmag", "allwise__Jmag")
    k = _num(row, "2mass_psc__Kmag", "allwise__Kmag")
    w1, w2, w3, w4 = (_wise_vega(row, b) for b in (1, 2, 3, 4))
    # AllWISE saturates at W1 < 8.0, W2 < 6.7, W3 < 3.8, W4 < -0.4 (Vega;
    # Cutri et al. 2012): saturated bands are not used (as in the fit).
    w1, w2, w3, w4 = (None if v is None or v < lim else v for v, lim in zip((w1, w2, w3, w4), WISE_SAT_VEGA))
    cst = gaia_lpv_cstar(row)
    sub = lambda a, b: None if a is None or b is None else a - b
    return {
        "dW": wesenheit_dw(row),
        "kw3": sub(k, w3),
        "jk": sub(j, k),
        "w12": sub(w1, w2),
        "w34": sub(w3, w4),
        "cst": None if cst is None else float(cst),
    }


def gaia_lpv_cstar(row):
    """Gaia DR3 LPV C-star flag where Lebzelter et al. (2023) advise using it:
    G_BP < 19 and 7 < median_delta_wl_rp < 11 (when the collector provides
    it).  True / False, or None without the flag (2.17.0).  On 2,180 Suh
    (2021) AGB stars the raw flag is C-rich for 76.2 %, with G_BP < 19 for
    97.7 % (11.3 % for G_BP >= 19); spurious C flags crowd the faint,
    reddened plane and bulge (Sanders & Matsunaga 2023)."""
    flag = _num(row, "gaia_lpv_is_cstar")
    if flag is None:
        return None
    if flag < 0.5:
        return False
    bp = _num(row, "gaia_dr3__phot_bp_mean_mag", "phot_bp_mean_mag")
    wl = _num(row, "gaia_lpv_median_delta_wl_rp")
    return bp is not None and bp < 19.0 and (wl is None or 7.0 < wl < 11.0)


def agb_candidate(row):
    """Why the object counts as an AGB candidate, or None."""
    if str(row.get("physical_class") or "") == "AGB":
        return "physical axis AGB"
    var = str(row.get("variability_class") or "")
    if var in AGB_VARIABILITY:
        return f"{var} variable"
    if _num(row, "gaia_lpv_frequency", "gaia_lpv_amplitude", "gaia_lpv_is_cstar") is not None:
        return "Gaia DR3 long-period variable"
    ot = _text(row, "simbad__otype")
    if any(c in SIMBAD_AGB for c in OTYPES.lineage(ot)):
        return f"SIMBAD type {ot}"
    return None


def _good_parallax(row):
    p = _parallax(row)
    ruwe = _num(row, "gaia_dr3__ruwe", "ruwe")
    if p is None or (ruwe is not None and ruwe >= ruwe_binary_for(row)):
        return None
    if ruwe is None and ruwe_required_here(row):
        return None
    return p[0]


def abs_mags(row):
    """(M_Ks, M_G) from a good Gaia parallax (S/N >= 5, RUWE < 1.4), either
    None when its magnitude is missing; None without a good parallax."""
    plx = _good_parallax(row)
    if plx is None:
        return None
    dm = 5 * math.log10(plx) - 10
    ag = _ag(row)  # same extinction as cmd_position (2.23.0)
    k = _num(row, "2mass_psc__Kmag", "allwise__Kmag")
    g = _num(row, "gaia_dr3__phot_g_mean_mag", "phot_g_mean_mag")
    return (None if k is None else k + dm - A_KS_PER_A_G * ag), (None if g is None else g + dm - ag)


def _inner_plane(row):
    """|b| < 5 deg and |l| < 30 deg (toward the bulge); False without a position."""
    lb = _galactic_lb(row)
    return lb is not None and abs(lb[1]) < 5.0 and abs(lb[0]) < 30.0


def agb_photometric(row):
    """(chem 'C'/'O'/None, probability of C, model name, basis) from the first
    applicable model, or None when no model has its inputs."""
    model = _agb_model()
    if not model:
        return None
    f = agb_features(row)
    for name, m in model["models"].items():
        x = [f.get(k) for k in m["features"]]
        if any(v is None for v in x):
            continue
        z = m["intercept"] + sum(c * v for c, v in zip(m["coef"], x))
        p = 1.0 / (1.0 + math.exp(-max(-700.0, min(700.0, z))))  # no overflow on extreme inputs
        vals = ", ".join(f"{k} = {v:.2f}" for k, v in zip(m["features"], x))
        if abs(p - 0.5) < m.get("abstain_band", model.get("abstain_band", 0.15)):
            return None, p, name, f"{vals}; P(C-rich) = {p:.2f} (uncertain)"
        return ("C" if p >= 0.5 else "O"), p, name, f"{vals}; P(C-rich) = {p:.2f}"
    return None


def agb_chemistry(row):
    """{'chem': 'C'|'O'|'S'|None, 'rule', 'basis', 'confidence', 'dusty'} or None."""
    sp = _text(row, "simbad__sp_type") or ""
    ot = _text(row, "simbad__otype") or ""
    out = None
    if re.match(r"^C[-\d(]|^C$|^C-?[NRJH]", sp) or ot == "C*":
        out = {
            "chem": "C",
            "rule": "SIMBAD_CSTAR",
            "basis": f"SIMBAD {'type C*' if ot == 'C*' else 'spectral type ' + sp}",
        }
    elif re.match(r"^(MS|SC|S)([\d(/ -]|$)", sp) or ot == "S*":
        out = {
            "chem": "S",
            "rule": "SIMBAD_SSTAR",
            "basis": f"SIMBAD {'type S*' if ot == 'S*' else 'spectral type ' + sp}",
        }
    if out is None:
        # Survey spectra: SDSS / LAMOST carbon templates (C2 and CN bands).
        for key, src in (("sdss_dr18_spectroscopy__subclass", "SDSS"), ("lamost_dr_catalog__SubClass", "LAMOST")):
            lab = _text(row, key) or ""
            if lab.upper().startswith("CARBON") and "WD" not in lab.upper():
                out = {"chem": "C", "rule": f"{src}_CSTAR", "basis": f"{src} spectrum subclass {lab} (C2 / CN bands)"}
                break
    if out is None:
        sub = (_text(row, "suh_2021_agb_catalog__agb_subclass", "agb_subclass") or "").upper()
        if sub.startswith(("CAGB", "OAGB")):
            out = {"chem": sub[0], "rule": "SUH2021", "basis": f"Suh (2021) catalogue {sub}"}
    gate = agb_candidate(row)
    if out is None and gate:
        ph = agb_photometric(row)
        if ph is not None:
            chem, p, name, basis = ph
            if chem == "C" and _inner_plane(row):
                # Toward the bulge at low latitude, reddened O-rich LPVs look
                # carbon-rich in dW (Sanders & Matsunaga 2023).  Measured on
                # the Suh + GCVS truth: C calls there 33 % correct (98 of
                # 294), elsewhere 96-99 %; withholding them raises C precision
                # 0.912 -> 0.981 (2.17.0).
                chem, basis = None, f"{basis}; C call withheld at |b| < 5, |l| < 30 deg (extinction)"
            out = {
                "chem": chem,
                "rule": f"AGB_{name}",
                "basis": f"{gate}; {basis}",
                "confidence": None if chem is None else round(max(p, 1 - p), 3),
            }
        elif gaia_lpv_cstar(row):
            # Gated flag alone: C-rich precision 0.977 on the Suh (2021) stars.
            out = {
                "chem": "C",
                "rule": "GAIA_LPV_CSTAR",
                "confidence": 0.977,
                "basis": f"{gate}; Gaia DR3 LPV RP-spectrum C-star flag (Lebzelter et al. 2023)",
            }
    if out is None:
        return None
    out["agb_candidate"] = gate
    mags = abs_mags(row)
    mk, mg = mags if mags else (None, None)
    sp = spectro_params(row)
    if sp is not None and sp["logg"] > 3.5:
        # A spectroscopic dwarf / subgiant (AGB stars have log g < ~1).
        if out["rule"].startswith("AGB_") or out["chem"] is None:
            return None
        out["not_agb"] = f"spectroscopic log g = {sp['logg']:.2f} ({sp['source']}): not a giant"
        out["dwarf"] = sp["logg"] > _giant_logg_limit(sp["teff"])
        out["basis"] = f"{out['basis']}; {out['not_agb']}"
    elif mk is not None and mk > AGB_MAX_MKS:
        if out["rule"].startswith("AGB_") or out["chem"] is None:
            return None  # the photometric models describe AGB stars only
        out["not_agb"] = f"M_Ks = {mk:.2f} fainter than the red clump (AGB stars: M_Ks < {AGB_MAX_MKS})"
        out["dwarf"] = mg is not None and mg > DC_MIN_MG
        if out["dwarf"]:
            out["not_agb"] += f"; M_G = {mg:.2f} > {DC_MIN_MG} (dwarf)"
        out["basis"] = f"{out['basis']}; {out['not_agb']}"
    elif mk is not None and mk > RGB_TIP_MKS:
        out["below_tip"] = True
        out["basis"] = f"{out['basis']}; M_Ks = {mk:.2f} below the RGB tip ({RGB_TIP_MKS}): RGB or AGB"
    kw3 = agb_features(row)["kw3"]
    out["dusty"] = kw3 is not None and kw3 > AGB_DUST_KW3
    return out


AGB_NAME = {
    "C": ("Carbon star (C-rich AGB)", "STAR:C:AGB"),
    "O": ("O-rich AGB star", "STAR:M:AGB"),
    "S": ("S-type star (C/O ~ 1, AGB)", "STAR:S:AGB"),
    None: ("AGB star (chemistry uncertain)", "STAR:?:AGB"),
}


# Chemistry names without "AGB", for stars the luminosity veto rejects (2.23.0:
# "O-rich AGB star" has no "(...)" suffix, so the split left "AGB" in the name).
NON_AGB_NAME = {"C": "Carbon star", "O": "O-rich (M-type) star", "S": "S-type star", None: "Red star"}


LUM_NAME = {
    "V": "dwarf",
    "IV": "subgiant",
    "III": "giant",
    "II": "bright giant",
    "Ib": "supergiant",
    "Ia": "supergiant",
    "VI": "subdwarf",
}


def classify_star(row):
    phys = str(row.get("physical_class") or "")
    sdss = _text(row, "sdss_dr18_spectroscopy__subclass") or ""
    lam = _text(row, "lamost_dr_catalog__SubClass") or ""
    for label, src in ((sdss, "SDSS"), (lam, "LAMOST")):
        u = label.upper()
        # SDSS WD templates: WD, WDhotter, WDcooler, WDmagnetic, CarbonWD (DQ)
        # and CalciumWD (DZ, missed before 2.27.0); LAMOST DA/DB/... types.
        # MK white-dwarf types on the original case (2.51.0): "DoubleStar"
        # (LAMOST) started with "DO" once upper-cased and became a white dwarf.
        if "WD" in u or re.match(r"^D[ABCOQZ][ABCOQZHPEV0-9.:+]*$", label.strip()):
            return _result(
                f"White dwarf ({label})", "STAR:WD", None, f"{src}_SUBCLASS", f"{src} spectrum subclass {label}"
            )
        if u == "CV":
            return _result(
                "Cataclysmic variable", "STAR:CV", None, f"{src}_SUBCLASS", f"{src} spectrum subclass {label}"
            )
    sp_simbad = _text(row, "simbad__sp_type") or ""
    if re.match(r"^D[ABCOQZX]", sp_simbad):  # MK white-dwarf type (DA3, DB, DQ ...; 2.23.0)
        return _result(
            f"White dwarf ({sp_simbad})", "STAR:WD", None, "SIMBAD_SPTYPE", f"SIMBAD spectral type {sp_simbad}"
        )
    if phys == "WD":
        sub = row.get("physical_subtype")
        return _result(
            "White dwarf" + (f" ({sub})" if isinstance(sub, str) and sub else ""),
            "STAR:WD",
            _num(row, "physical_confidence"),
            "WD_LOCUS",
            "physical axis: Gaia WD locus / DSC",
        )
    if phys == "ULTRACOOL_DWARF":
        teff = _num(row, "gaia_dr3__teff_espucd", "teff_espucd")
        return _result(
            "Ultracool dwarf (M7 or later)" + (f", Teff {teff:.0f} K" if teff else ""),
            "STAR:M:UCD",
            _num(row, "physical_confidence"),
            "ESP_UCD",
            "physical axis: Gaia DR3 ESP-UCD (Sarro+2023) / SIMBAD BD*",
        )
    if phys == "HOT_SUBDWARF":
        # 2.22.0: Gaia CMD hot subluminous star (Culpan et al. 2022) or SIMBAD HS*;
        # the "below the dwarf sequence" class VI does not apply to these.
        return _result(
            "Hot subdwarf (sdO/sdB candidate)",
            "STAR:O:SD",
            _num(row, "physical_confidence"),
            "HOT_SUBLUMINOUS",
            "physical axis: Gaia colour - absolute magnitude (Culpan+2022) / SIMBAD HS*",
        )
    agb = agb_chemistry(row)
    if agb is not None:
        name, code = AGB_NAME[agb["chem"]]
        if agb["chem"] == "O" and agb["dusty"]:
            name = "O-rich AGB star with silicate dust"
        spectral = agb["rule"].startswith(("SIMBAD", "SDSS", "LAMOST"))
        if agb.get("dwarf"):
            name, code = (
                ("Dwarf carbon star (dC)", "STAR:C:V")
                if agb["chem"] == "C"
                else (NON_AGB_NAME[agb["chem"]] + " (dwarf)", code.replace(":AGB", ":V"))
            )
        elif agb.get("not_agb") or (agb["chem"] in ("C", "S") and not agb.get("agb_candidate") and spectral):
            name = NON_AGB_NAME[agb["chem"]]  # carbon dwarfs / CH stars are not AGB stars
            code = code.replace(":AGB", ":?")
        elif agb.get("below_tip"):
            name = {"C": "Carbon giant", "O": "O-rich red giant", "S": "S-type giant", None: "Red giant"}[agb["chem"]]
            name += " (RGB or AGB below the RGB tip)"
            code = code.replace(":AGB", ":III")
        conf = agb.get("confidence", RULE_PRECISION.get(agb["rule"]))
        return _result(name, code, conf, agb["rule"], agb["basis"], agb_chemistry=agb["chem"])
    num, lum, rule, basis = star_spectral_type(row)
    if num is None:
        return _result(None, None, None, None, basis, status="NO_SPECTRAL_INFORMATION")
    if lum is None:
        lum, lrule, lbasis = star_luminosity_class(row)
    else:
        lrule, lbasis = "SIMBAD_SPTYPE", "luminosity class from the SIMBAD MK type"
    letter = LETTERS[int(num // 10)]
    # The physical axis' evolved-giant label (RGB / AGB / RED_GIANT; the last
    # since 2.13.0) sets class III unless a spectrum already gives a giant or
    # supergiant class (II, Ib, Ia are more specific than "giant").  2.22.0:
    # RED_GIANT was missing, so a FLAME / CMD giant could read "IV subgiant".
    # 2.23.0: a SIMBAD MK class (from a spectrum) is never replaced by the
    # photometric giant label; spectroscopy outranks photometry here.
    if phys in {"RGB", "AGB", "RED_GIANT"} and lum not in {"III", "II", "Ib", "Ia"} and lrule != "SIMBAD_SPTYPE":
        lum, lrule, lbasis = "III", "PHYSICAL_AXIS", f"physical axis {phys}"
    if lum == "III" and rule in PHOTOMETRIC_SPT_RULES:
        giant = giant_spectral_number(dwarf_teff(num))
        if giant is not None:
            basis += f"; class III: {dwarf_teff(num):.0f} K is {spt_label(giant)} III on the giant scale (van Belle+2021)"
            num = giant
            letter = LETTERS[int(num // 10)]
    label = spt_label(num) + (f" {lum}" if lum else "")
    name = f"{letter}-type " + (LUM_NAME.get(lum, "star") if lum else "star")
    conf = RULE_PRECISION.get(rule)
    return _result(
        f"{label} ({name})",
        f"STAR:{letter}:{lum or '?'}",
        conf,
        rule,
        basis,
        spectral_type=spt_label(num),
        spectral_letter=letter,
        luminosity_class=lum,
        luminosity_rule=lrule,
        luminosity_basis=lbasis,
    )


# ------------------------------------------------------------------ GALAXY
# Emission-line diagnostics from the SDSS spectrum: Portsmouth fits
# (emissionLinesPort; Thomas et al. 2013), else MPA-JHU (galSpecLine /
# galSpecIndx; Brinchmann et al. 2004, Kauffmann et al. 2003), merged by
# Get_data/sdss_spectroscopy.py into line_* columns (EW positive in emission).  The SDSS
# pipeline subclass (Bolton et al. 2012) needs all lines at 10 sigma; these
# rules reach the weaker-line galaxies it leaves empty.
#  * BPT with S/N >= 3 in H-beta, [O III] 5007, H-alpha, [N II] 6584
#    (Baldwin, Phillips & Terlevich 1981): AGN above the maximum-starburst
#    line y = 0.61 / (x - 0.47) + 1.19 (Kewley et al. 2001); star-forming
#    below y = 0.61 / (x - 0.05) + 1.3 (Kauffmann et al. 2003); composite
#    between.  x = log [N II]/H-alpha, y = log [O III]/H-beta.  Seyfert vs
#    LINER on the same diagram: y > 1.05 x + 0.45 (Schawinski et al. 2007).
#  * WHAN (Cid Fernandes et al. 2011, MNRAS 413, 1687), applied first for
#    weak H-alpha: EW(H-alpha) < 3 A retired, < 0.5 A with EW([N II]) < 0.5 A
#    passive (both quiescent: no star formation, ionised by old stars).
#    When H-beta / [O III] are too weak for the BPT, [N II]/H-alpha alone
#    (Stasinska et al. 2006, MNRAS 371, 972): x < -0.4 star-forming, -0.4 to
#    -0.2 composite, > -0.2 AGN (strong EW > 6 A, weak 3-6 A).
#  * 4000 A break with no emission measured: Dn4000 >= 1.6 old stellar
#    population (Kauffmann et al. 2003 bimodality; narrow index of Balogh
#    et al. 1999).
LINE_SNR = 3.0
D4000_OLD = 1.6
# WHAN with the EW error (2.53.0, literature review 2026-11-13): Cid Fernandes
# et al. (2011) set no S/N floor, but they note that about a third of the
# galaxies near the 3 A boundary move across it within the errors.  A galaxy
# is retired (or passive) only when EW + 2 sigma is below the boundary; when
# EW - 2 sigma < 3 A <= EW + 2 sigma the H-alpha strength is undecided, and
# the line ratios are not used either (LINER-like ratios with EW ~ 3 A may be
# a retired galaxy, not an AGN).  Without an EW error the point estimate is
# used, as before.
WHAN_NSIGMA = 2.0


# Line sources in order of precedence: SDSS (Portsmouth / MPA-JHU), then DESI
# DR1 FastSpecFit (2.7.0; Get_data/desi_fastspec.py writes the same line_*
# columns: fluxes, 1-sigma errors, EW positive in emission, Dn4000).
LINE_SOURCES = (("sdss_dr18_spectroscopy__", "SDSS"), ("desi_dr1_fastspecfit__", "DESI"))


def _line(row, name, prefix="sdss_dr18_spectroscopy__"):
    """(flux, S/N) of an emission line from one source, or (None, None)."""
    f = _num(row, f"{prefix}line_{name}_flux")
    e = _num(row, f"{prefix}line_{name}_flux_err")
    if f is None:
        return None, None
    return f, (f / e if e and e > 0 else None)


def galaxy_lines(row):
    """(activity, rule, basis) from the first line source that decides, or None."""
    for prefix, tag in LINE_SOURCES:
        r = _galaxy_lines(row, prefix, tag)
        if r is not None:
            return r
    return None


def _galaxy_lines(row, prefix, tag):
    ha, ha_sn = _line(row, "ha", prefix)
    hb, hb_sn = _line(row, "hb", prefix)
    o3, o3_sn = _line(row, "oiii5007", prefix)
    n2, n2_sn = _line(row, "nii6584", prefix)
    good = lambda f, sn: f is not None and f > 0 and sn is not None and sn >= LINE_SNR
    w = _num(row, f"{prefix}line_ha_ew")
    wn = _num(row, f"{prefix}line_nii6584_ew")
    we, wne = _num(row, f"{prefix}line_ha_ew_err"), _num(row, f"{prefix}line_nii6584_ew_err")
    hi = lambda v, e: v + WHAN_NSIGMA * e if e is not None and e >= 0 else v  # noqa: E731
    lo = lambda v, e: v - WHAN_NSIGMA * e if e is not None and e >= 0 else v  # noqa: E731
    err = f" +- {we:.1f}" if we is not None else ""
    # Weak H-alpha first: LINER-like ratios with EW(Ha) < 3 A come from old
    # stars, not an AGN (retired galaxies; Cid Fernandes et al. 2010, 2011).
    if w is not None and hi(w, we) < 0.5 and wn is not None and hi(wn, wne) < 0.5:
        return "QUIESCENT", f"{tag}_WHAN", f"EW(Ha) = {w:.1f}{err} A, EW([N II]) = {wn:.1f} A < 0.5 A (passive; WHAN)"
    if w is not None and hi(w, we) < 3.0:
        return "QUIESCENT", f"{tag}_WHAN", f"EW(Ha) = {w:.1f}{err} A < 3 A at 2 sigma (retired; WHAN)"
    if w is not None and lo(w, we) < 3.0:
        return None  # EW(Ha) within 2 sigma of the 3 A boundary: undecided (WHAN_NSIGMA)
    if all(good(f, sn) for f, sn in ((ha, ha_sn), (hb, hb_sn), (o3, o3_sn), (n2, n2_sn))):
        x, y = math.log10(n2 / ha), math.log10(o3 / hb)
        pos = f"log [N II]/Ha = {x:.2f}, log [O III]/Hb = {y:.2f}"
        if x >= 0.47 or y > 0.61 / (x - 0.47) + 1.19:
            kind = "Seyfert" if y > 1.05 * x + 0.45 else "LINER"
            return "AGN", f"{tag}_LINES_BPT", f"{pos}: above Kewley+2001 ({kind}-like, Schawinski+2007)"
        if x < 0.05 and y < 0.61 / (x - 0.05) + 1.3:
            return "STAR_FORMING", f"{tag}_LINES_BPT", f"{pos}: below Kauffmann+2003"
        return "COMPOSITE", f"{tag}_LINES_BPT", f"{pos}: between Kauffmann+2003 and Kewley+2001"
    if w is not None and good(ha, ha_sn) and n2 is not None and n2 > 0:
        # [N II]/Ha alone (Stasinska et al. 2006): < -0.4 star-forming,
        # -0.4 to -0.2 composite, > -0.2 AGN.  WHAN calls everything above
        # -0.4 AGN, but on the benchmark 96 of 104 such SDSS star-forming
        # galaxies are star-forming / composite in the Portsmouth BPT.
        x = math.log10(n2 / ha)
        pos = f"EW(Ha) = {w:.1f} A, log [N II]/Ha = {x:.2f}"
        if x < -0.4:
            return "STAR_FORMING", f"{tag}_WHAN", f"{pos} < -0.4 (WHAN; Stasinska+2006)"
        if x < -0.2:
            return "COMPOSITE", f"{tag}_WHAN", f"{pos} in -0.4..-0.2 (composite; Stasinska+2006)"
        kind = "strong" if w > 6.0 else "weak"
        return "AGN", f"{tag}_WHAN", f"{pos} >= -0.2 ({kind} AGN; WHAN, Stasinska+2006)"
    if ha is None:
        blue = _blue_diagram(row, prefix, tag, hb, hb_sn, o3, o3_sn)
        if blue is not None:
            return blue
    d4 = _num(row, f"{prefix}d4000_n")
    if d4 is not None and d4 >= D4000_OLD and w is None:
        return "QUIESCENT", f"{tag}_D4000", f"Dn4000 = {d4:.2f} >= {D4000_OLD} (old stellar population)"
    return None


# Blue diagram (2.28.0) for galaxies whose H-alpha is beyond the spectrum
# (DESI at z > 0.49): x = log EW([O II] 3726+3729) / EW(H-beta), y = log
# [O III] 5007 / H-beta (Lamareille 2010, A&A 509, A53; EW ratios remove the
# direct reddening dependence).  FastSpecFit gives no [O III] EW, so y is the
# flux ratio (5007 and 4861 A share the continuum).  Star-forming below
# y = 0.11 / (x - 0.92) + 0.85 (Eq. 1) and at y <= 0.3 (Eq. 2, the SF/Sy2
# mixed region above); the SF-LIN/composite region (Eq. 3) counts as
# star-forming, as it is 79 % star-forming in Lamareille's SDSS test.
# Measured on 620 DESI galaxies at z < 0.5 classified by the BPT from the same
# spectra (benchmark/desi_galaxy_activity, S/N >= 3 as for the BPT): 318 of
# 371 star-forming (0.857), 47 composite, 6 AGN; Lamareille reports 16 %
# contamination, mostly composites.  209 of the 2,623 benchmark galaxies
# without H-alpha are decided.  The AGN side is not used: 13 of 44 were
# AGN by the BPT (0.30).  An [O II] EW < 5 A "passive" cut (Balogh et al.
# 1999) was not adopted: only 0.58 of such galaxies are retired by WHAN;
# [O II] also comes from LINER-like emission in red galaxies (Yan et al.
# 2006) and dusty star formation weakens it.


def _blue_diagram(row, prefix, tag, hb, hb_sn, o3, o3_sn):
    o2w, o2e = _num(row, f"{prefix}line_oii3727_ew"), _num(row, f"{prefix}line_oii3727_ew_err")
    hbw, hbe = _num(row, f"{prefix}line_hb_ew"), _num(row, f"{prefix}line_hb_ew_err")
    if None in (o2w, o2e, hbw, hbe, hb, hb_sn, o3, o3_sn) or min(o2w, hbw, hb, o3, o2e, hbe) <= 0:
        return None
    if min(o2w / o2e, hbw / hbe, hb_sn, o3_sn) < LINE_SNR:
        return None
    x, y = math.log10(o2w / hbw), math.log10(o3 / hb)
    if x >= 0.92 or y > 0.11 / (x - 0.92) + 0.85 or y > 0.3:
        return None  # AGN or SF/Sy2 mixed: not decided (see above)
    pos = f"log EW([O II])/EW(Hb) = {x:.2f}, log [O III]/Hb = {y:.2f}"
    return "STAR_FORMING", f"{tag}_BLUE", f"{pos}: star-forming side of the blue diagram (Lamareille 2010)"


# WISE W2-W3 sequence (Jarrett et al. 2017, ApJ 836, 182; 2019, ApJS 245,
# 25): spheroids < 1.5, intermediate (semi-quiescent) discs 1.5-3.0,
# star-forming discs > 3.0 (2.53.0, literature review 2026-11-13: the "< 2,
# 2-3.5" quoted here before is not in the paper).  Quiescent < 1.5 is that
# boundary (measured 0.70 / 0.83).  The SF cut 3.5 is our choice, stricter
# than Jarrett's 3.0: on the SDSS benchmark only 149 of the 240 train
# galaxies at 3.0-3.5 are star-forming (0.62; test 40 / 75), against 0.85 /
# 0.87 above 3.5 (2.18.0 had moved it to 3.5 calling it the published value;
# activity accuracy on the test split 79.5 -> 87.9 %, coverage 42.3 -> 31.8 %).
# No K-correction: WISE colours change at z > ~0.1.
W23_SF = 3.5
W23_Q = 1.5
# Faint galaxies (2.28.0): the DESI ELG colour box (Raichoor et al. 2023, AJ
# 165, 126, Table 2; LS DR9 grz, dereddened AB): g > 20, r - z > 0.15,
# g - r < 0.5 (r - z) + 0.1 selects [O II] emitters at 0.6 < z < 1.6 (the
# g - r cut rejects stars and z < 0.6).  Fibre fluxes are not collected, so
# the g-fibre limit (24.1) is applied to the total g (fibre g >= total g, so
# this keeps the validated range and a little more): fainter galaxies have
# noisy colours and were never validated (field RA 20: 795 galaxies
# labelled before this limit).  On the DESI benchmark galaxies
# (desi_galaxy_activity: FastSpecFit EW([O II] 3726+3729); passive below 5 A,
# Balogh et al. 1999, Dressler et al. 1999) 601 of 637 decided cases are
# emitters (0.943; 0.932 / 0.950 on the two sets); a further 152 have
# EW >= 5 A below 3 sigma.  [O II] can also come from an AGN or LINER, but
# in these blue colours star formation dominates.  The LRG box (Zhou et al.
# 2023) is not used for "quiescent": it selects by stellar mass, and only
# 0.63 of its galaxies have EW([O II]) < 5 A.  Last in the chain, so any
# spectrum, SIMBAD type, WISE or GALEX indicator decides first (those reach
# only 3.6 % of the DESI benchmark galaxies; this adds 18 %).
# 2.53.0 (literature review 2026-11-13): the box lacked the third colour cut
# of Raichoor et al. (2023, Table 2), the [O II]-flux cut with negative slope:
# g - r < -1.2 (r - z) + 1.3 for ELG_LOP and up to + 1.6 for ELG_VLO (the
# extension to redder, lower-z galaxies).  The union of the two main samples
# (+ 1.6) is used.  On the same DESI galaxies (passive: EW([O II]) < 5 A,
# emitter: >= 5 A at 3 sigma) precision 601/632 = 0.951 -> 571/596 = 0.958
# (0.944 -> 0.953 and 0.955 -> 0.961 on the two sets); 41 galaxies fewer, 30
# of them emitters.  ELG_LOP alone (+ 1.3) is 0.960 at 205 fewer.
ELG_G_MIN, ELG_G_MAX = 20.0, 24.1
ELG_OII_SLOPE, ELG_OII_ICPT = -1.2, 1.6


def galaxy_activity(row):
    sub = (_text(row, "sdss_dr18_spectroscopy__subclass") or "").upper()
    # Broad lines first: a narrow-line fit misses broad H-alpha (29 SDSS
    # BROADLINE objects look WHAN-retired).  Otherwise the line diagnostics
    # (WHAN -> BPT) decide before the SDSS pipeline subclass (2.18.0): the
    # pipeline's SF/AGN line (Bolton et al. 2012) is neither Kewley nor
    # Kauffmann, so composites become "AGN", and it has no retired-galaxy
    # test (Cid Fernandes et al. 2011).  Agreement with the Portsmouth BPT on
    # 1,190 SDSS galaxies with a subclass: 84.1 -> 86.9 %.
    if "BROADLINE" in sub:
        return "AGN", "SDSS_BPT", f"SDSS spectrum subclass {sub} (broad lines)"
    lines = galaxy_lines(row)
    if lines is not None:
        return lines
    if sub:
        if "AGN" in sub:
            return "AGN", "SDSS_BPT", f"SDSS spectrum subclass {sub} (BPT)"
        if "STARBURST" in sub:
            return "STARBURST", "SDSS_BPT", f"SDSS spectrum subclass {sub} (H-alpha EW > 50 A)"
        if "STARFORMING" in sub:
            return "STAR_FORMING", "SDSS_BPT", f"SDSS spectrum subclass {sub} (BPT)"
    ot = _text(row, "simbad__otype")
    hit, _c = OTYPES.resolve(ot, SIMBAD_GALAXY)
    if hit is not None:
        act, name = hit
        return act, "SIMBAD_OTYPE", f"SIMBAD type {ot} ({name})"
    w1, w2, w3 = (_wise_vega(row, k) for k in (1, 2, 3))
    ew3 = _num(row, "std_magerr__wise_w3", "allwise__e_W3mag")
    # Stern et al. (2012) is calibrated on S/N >= 10 photometry (as in the
    # Stage-4 rule WISE-AGN-001; 2.18.0).
    s1, s2 = _num(row, "allwise__snr1"), _num(row, "allwise__snr2")
    snr_ok = s1 is None or s2 is None or min(s1, s2) >= 10
    if w1 is not None and w2 is not None and w1 - w2 >= 0.8 and w2 <= 15.05 and snr_ok:
        return "AGN", "WISE_STERN12", f"W1-W2 = {w1 - w2:.2f} >= 0.8 with W2 = {w2:.2f} <= 15.05"
    if w2 is not None and w3 is not None:
        c = w2 - w3
        if ew3 is not None and ew3 < 0.2:
            if c > W23_SF:
                return "STAR_FORMING", "WISE_W23_SF", f"W2-W3 = {c:.2f} > {W23_SF} (star-forming disc)"
            if c < W23_Q:
                return "QUIESCENT", "WISE_W23_Q", f"W2-W3 = {c:.2f} < {W23_Q} (spheroid)"
        elif ew3 is None and c < W23_Q:
            # AllWISE W3 upper limit: the true W2-W3 is bluer still.
            return "QUIESCENT", "WISE_W23_UL", f"W2-W3 < {c:.2f} (W3 upper limit) < 1.5"
    nuv = _mag(row, "std_mag__galex_nuv", raw_mag_keys=("galex_ais__NUVmag",))
    r = _mag(row, "std_mag__ls_r", "desi_legacy_surveys_dr10__flux_r")
    if r is None:
        r = _mag(
            row,
            "std_mag__ps1kron_r",
            raw_mag_keys=("pan_starrs1_dr2_meanobject__rMeanKronMag", "sdss_dr18_photoobj__petroMag_r"),
        )
    if nuv is not None and r is not None:
        ebv = _ebv(row) or 0.0
        # A_NUV / E(B-V) = 8.2 (Wyder et al. 2007, Cardelli et al. 1989 R_V = 3.1).
        nuvr = nuv - r - (8.2 - R_DECAM_R) * ebv
        if nuvr > 5.0:
            # Red sequence NUV-r > 5 (Salim 2014; Wyder et al. 2007).  Kaviraj
            # et al. (2007) put recent star formation below 5.5, so 5-5.5 is
            # "quiescent" on the red sequence, not necessarily dead.
            return "QUIESCENT", "GALEX_NUVR", f"(NUV-r)0 = {nuvr:.2f} > 5 (red sequence)"
        if nuvr > 4.0:
            # Green valley between the blue cloud and red sequence (Salim 2014,
            # SerAJ 189, 1: 4 < NUV-r < 5; Wyder et al. 2007).
            return "GREEN_VALLEY", "GALEX_NUVR_GV", f"4 < (NUV-r)0 = {nuvr:.2f} <= 5 (green valley)"
    m = ls_dered_mags(row, ("g", "r", "z"))
    if m is not None:
        gr, rz = m["g"] - m["r"], m["r"] - m["z"]
        if (
            ELG_G_MIN < m["g"] <= ELG_G_MAX
            and rz > 0.15
            and gr < 0.5 * rz + 0.1
            and gr < ELG_OII_SLOPE * rz + ELG_OII_ICPT
        ):
            return (
                "STAR_FORMING",
                "LS_ELG",
                f"DESI ELG colours (Raichoor+2023): 20 < g = {m['g']:.2f} <= 24.1, r-z = {rz:.2f} > 0.15, "
                f"g-r = {gr:.2f} < 0.5(r-z) + 0.1 and < -1.2(r-z) + 1.6 ([O II] emitter at z > 0.6)",
            )
    return None, None, "no spectrum, mid-IR, UV or optical-colour activity indicator"


# ------------------------------------------------- distances (flat LCDM)
H0, OMEGA_M = 70.0, 0.3  # cosmology of the SDSS DR7 quasar catalogue (Schneider+2010)


@lru_cache(maxsize=4096)
def luminosity_distance_mpc(z: float) -> float:
    zz = np.linspace(0.0, z, 257)
    e = np.sqrt(OMEGA_M * (1 + zz) ** 3 + (1 - OMEGA_M))
    trap = getattr(np, "trapezoid", None) or np.trapz  # numpy < 2.0
    dc = (299792.458 / H0) * trap(1.0 / e, zz)
    return float((1 + z) * dc)


def distance_modulus(z: float) -> float:
    return 5 * math.log10(luminosity_distance_mpc(z) * 1e6) - 5


def _optical_gr(row):
    """Dereddened (g, r) AB magnitudes: Legacy Surveys, else SDSS model mags."""
    ebv = _ebv(row) or 0.0
    g, r = _mag(row, "std_mag__ls_g", "desi_legacy_surveys_dr10__flux_g"), _mag(
        row, "std_mag__ls_r", "desi_legacy_surveys_dr10__flux_r"
    )
    if g is not None and r is not None:
        return g - R_DECAM_G * ebv, r - R_DECAM_R * ebv
    g = _mag(row, "std_mag__sdss_g", raw_mag_keys=("sdss_dr18_photoobj__modelMag_g",))
    r = _mag(row, "std_mag__sdss_r", raw_mag_keys=("sdss_dr18_photoobj__modelMag_r",))
    if g is not None and r is not None:
        return g - R_SDSS_G * ebv, r - R_SDSS_R * ebv
    return None, None


SIMBAD_ENVIRONMENT = {
    "IG": ("INTERACTING", "interacting galaxy"),
    "PaG": ("PAIR", "galaxy pair"),
    "GiP": ("PAIR", "galaxy in a pair"),
    "GiG": ("GROUP", "galaxy in a group"),
    "GiC": ("CLUSTER", "galaxy in a cluster"),
    "BiC": ("BCG", "brightest cluster galaxy"),
    "LSB": ("LSB", "low-surface-brightness galaxy"),
    "rG": ("RADIO_GALAXY", "radio galaxy"),
}


# Fibre aperture (Kewley, Jansen & Geller 2005, PASP 117, 227): the 3"
# SDSS fibre captures > 20 % of the galaxy light only at z > 0.04; the 1.5"
# DESI fibre needs about twice the distance.  Below that a line class
# describes the nucleus (e.g. a nuclear LINER in a star-forming disc).
APERTURE_MIN_Z = {"SDSS": 0.04, "DESI": 0.08}
# Radio AGN (2.18.0): below L1.4 ~ 1e23 W/Hz star-forming galaxies dominate
# radio samples (Mauch & Sadler 2007; Best & Heckman 2012), so a radio
# detection of a quiescent galaxy is an AGN candidate only above it.
RADIO_AGN_MIN_L14 = 1e23


def radio_luminosity_w_hz(flux_mjy, z, alpha=-0.7):
    """L_1.4GHz = 4 pi D_L^2 S (1 + z)^(-1 - alpha), S_nu ~ nu^alpha."""
    d_m = luminosity_distance_mpc(z) * 3.0857e22
    return 4 * math.pi * d_m * d_m * flux_mjy * 1e-29 * (1 + z) ** (-1 - alpha)


def galaxy_tags(row, activity, activity_rule=None):
    tags = []
    z = spectroscopic_z(row)
    src = (activity_rule or "").split("_")[0]
    if (
        src in APERTURE_MIN_Z
        and (activity_rule or "").endswith(("_LINES_BPT", "_WHAN", "_D4000"))
        and z is not None
        and 0 < z < APERTURE_MIN_Z[src]
    ):
        tags.append(
            _tag(
                "APERTURE_NUCLEAR",
                "line class of the nucleus (fibre covers < 20 % of the light)",
                "FIBRE_APERTURE",
                f"{src} fibre at z = {z:.4f} < {APERTURE_MIN_Z[src]} (Kewley+2005)",
            )
        )
    sub = (_text(row, "sdss_dr18_spectroscopy__subclass") or "").upper()
    ot = _text(row, "simbad__otype")
    # 2.22.0: the rule / basis name the source that actually fired (a SIMBAD
    # Sy1 / Sy2 with an unrelated SDSS subclass was reported as SDSS).
    sdss1 = "BROADLINE" in sub and "AGN" in sub
    sdss2 = sub == "AGN"
    if sdss1 or ot == "Sy1":
        tags.append(
            _tag(
                "AGN_TYPE1",
                "type 1 (broad-line) AGN",
                "SDSS_BROADLINE" if sdss1 else "SIMBAD_OTYPE",
                f"SDSS subclass {sub}" if sdss1 else "SIMBAD Sy1",
            )
        )
    elif sdss2 or ot == "Sy2":
        tags.append(
            _tag(
                "AGN_TYPE2",
                "type 2 (narrow-line) AGN",
                "SDSS_BPT" if sdss2 else "SIMBAD_OTYPE",
                "BPT AGN without broad lines" if sdss2 else "SIMBAD Sy2",
            )
        )
    elif ot == "LIN":
        tags.append(_tag("LINER", "LINER", "SIMBAD_OTYPE", "SIMBAD LIN"))
    if ot in SIMBAD_ENVIRONMENT:
        t, lab = SIMBAD_ENVIRONMENT[ot]
        tags.append(_tag(t, lab, "SIMBAD_OTYPE", f"SIMBAD type {ot}"))
    merger = galaxy_merger(row)
    if merger and ot not in ("IG",):
        tags.append(_tag("INTERACTING", "interacting / merging galaxy", "GZ_DESI_MERGER", merger))
    # Luminosity: M_B from the spectroscopic redshift.  B = g + 0.313(g-r) + 0.227
    # (Lupton 2005 SDSS->Johnson); dwarf when M_B > -16 (Tammann 1994).  No
    # K-correction, so only 0.003 < z < 0.1 (peculiar velocities / K-term).
    g, r = _optical_gr(row)
    if z is not None and 0.003 < z < 0.1 and g is not None and r is not None:
        mb = g + 0.313 * (g - r) + 0.227 - distance_modulus(z)
        if mb > -10.0:
            # Fainter than any galaxy seen beyond the Local Group: the
            # redshift or the association is wrong, so no luminosity label.
            pass
        elif mb > -16.0:
            tags.append(
                _tag(
                    "DWARF",
                    f"dwarf galaxy (M_B = {mb:.1f})",
                    "ABS_MAG_TAMMANN",
                    f"M_B = {mb:.2f} > -16 at z = {z:.4f} (Tammann 1994)",
                )
            )
        elif mb < -21.0:
            tags.append(
                _tag(
                    "LUMINOUS",
                    f"luminous galaxy (M_B = {mb:.1f})",
                    "ABS_MAG",
                    f"M_B = {mb:.2f} < -21 at z = {z:.4f} (brighter than L*: M*_bJ = -19.66 + 5 log h ~ -20.4, Norberg et al. 2002)",
                )
            )
    ba = _num(row, "sga_2020__sga_ba", "sga_ba")
    if ba is not None and _num(row, "sga_2020__catalog_object_id") is not None:
        # Thin-disc inclination cos^2 i = (q^2 - q0^2) / (1 - q0^2), q0 = 0.2
        # (Hubble 1926; Holmberg 1958): b/a <= 0.3 -> i >~ 77 deg.
        q0 = 0.2
        inc = math.degrees(math.acos(math.sqrt(max(min((ba * ba - q0 * q0) / (1 - q0 * q0), 1.0), 0.0))))
        if ba <= 0.3:
            tags.append(
                _tag(
                    "EDGE_ON",
                    f"edge-on galaxy (i ~ {inc:.0f} deg)",
                    "SGA_AXIS_RATIO",
                    f"SGA b/a = {ba:.2f}, inclination from Hubble (1926) with q0 = 0.2",
                )
            )
        elif ba >= 0.85:
            tags.append(_tag("FACE_ON", f"face-on galaxy (i ~ {inc:.0f} deg)", "SGA_AXIS_RATIO", f"SGA b/a = {ba:.2f}"))
    if z is not None and z > 0:
        tags.append(
            _tag(
                "SPEC_Z",
                f"spectroscopic z = {z:.4f}",
                "SPEC_Z",
                f"distance {luminosity_distance_mpc(z):.0f} Mpc (flat LCDM, H0 = 70)",
            )
        )
    flux, src = radio_14ghz_mjy(row)
    lum = radio_luminosity_w_hz(flux, z) if flux is not None and z is not None and z > 0 else None
    if flux is not None and activity == "QUIESCENT" and lum is not None and lum > RADIO_AGN_MIN_L14:
        # Radio emission from a galaxy without star formation is AGN-powered
        # (radio-mode AGN in early types; Best & Heckman 2012).
        tags.append(
            _tag(
                "RADIO_AGN",
                "radio-loud AGN candidate",
                "RADIO_IN_QUIESCENT",
                f"{src} {flux:.2f} mJy, L1.4 = {lum:.1e} W/Hz > 1e23 in a quiescent galaxy",
            )
        )
    elif flux is not None:
        tags.append(_tag("RADIO", "radio source", "RADIO_DETECTED", f"{src} {flux:.2f} mJy"))
    xr = _catalogs(row) & set(XRAY_CATALOGS)
    if xr:
        tags.append(_tag("XRAY", "X-ray source", "XRAY", ", ".join(sorted(xr))))
    return tags


# Galaxy Zoo DESI (Walmsley et al. 2023, MNRAS 526, 4768): predicted volunteer
# vote fractions for r < 19 Legacy Surveys galaxies.  A class is the answer a
# majority of volunteers would give (fraction >= 0.5).  This is our choice,
# not a published convention: Galaxy Zoo 2 sets per-task thresholds with
# minimum vote counts on debiased fractions (Willett et al. 2013, MNRAS 435,
# 2835, Table 3), and Walmsley et al. (2023) give no merger threshold; the
# merger tag sums "major disturbance" and "merger" (also our choice).  Not
# tuned on our reference objects (Nair & Abraham 2010, Arp 1966), which stay
# the test (2.50.0 audit, LITERATURE_CRITERIA_AUDIT_2026-11-10.md).
GZ = "galaxy_zoo_desi__gz_"
GZ_MAJORITY = 0.5


def galaxy_zoo(row):
    smooth, featured, arms = (_num(row, GZ + c) for c in ("SFSM", "SFFDF", "SAYes"))
    if smooth is None and featured is None:
        return None, None, None
    if smooth is not None and smooth >= GZ_MAJORITY:
        return "EARLY_TYPE", "GZ_DESI_SMOOTH", f"Galaxy Zoo DESI smooth {smooth:.2f}"
    if featured is not None and featured >= GZ_MAJORITY:
        if arms is not None and arms >= GZ_MAJORITY:
            return "SPIRAL", "GZ_DESI_SPIRAL", f"Galaxy Zoo DESI featured {featured:.2f}, spiral arms {arms:.2f}"
        return "DISK", "GZ_DESI_FEATURED", f"Galaxy Zoo DESI featured {featured:.2f}"
    return None, None, None


def galaxy_merger(row):
    major, merger = _num(row, GZ + "MMaD"), _num(row, GZ + "MM")
    if major is None and merger is None:
        return None
    f = (major or 0.0) + (merger or 0.0)
    if f >= GZ_MAJORITY:
        return f"Galaxy Zoo DESI major disturbance + merger {f:.2f}"
    return None


def galaxy_profile(row):
    prof = galaxy_zoo(row)
    if prof[0] is not None:
        return prof
    t = (_text(row, "desi_legacy_surveys_dr10__type") or "").upper()
    if t == "DEV":
        return "EARLY_TYPE", "LS_DEV", "Legacy Surveys de Vaucouleurs profile"
    if t == "EXP":
        return "DISK", "LS_EXP", "Legacy Surveys exponential profile"
    n = _num(row, "desi_legacy_surveys_dr10__sersic")
    if t == "SER" and n is not None and n > 0:
        # Sersic n = 2.5 separates early (bulge-dominated) from late (disc)
        # types (Shen et al. 2003, MNRAS 343, 978; Blanton et al. 2003).
        return (
            ("EARLY_TYPE" if n >= 2.5 else "DISK"),
            "LS_SERSIC",
            f"Legacy Surveys Sersic n = {n:.2f} (early type if >= 2.5)",
        )
    # Strateva et al. defined u-r = 2.22 in the native SDSS system: undo the
    # AB offset of u (units.SDSS_AB, -0.04).
    u = _mag(row, "std_mag__sdss_u", raw_mag_keys=("sdss_dr18_photoobj__modelMag_u",))
    if u is not None and _num(row, "std_mag__sdss_u") is not None:
        u += 0.04
    r = _mag(row, "std_mag__sdss_r", raw_mag_keys=("sdss_dr18_photoobj__modelMag_r",))
    if u is not None and r is not None:
        ur = u - r - (R_SDSS_U - R_SDSS_R) * (_ebv(row) or 0.0)
        return ("EARLY_TYPE" if ur >= 2.22 else "LATE_TYPE"), "SDSS_UR", f"(u-r)0 = {ur:.2f} vs 2.22 (Strateva+2001)"
    return None, None, "no profile or u-r colour"


ACT_NAME = {
    "AGN": "AGN host",
    "STARBURST": "starburst",
    "STAR_FORMING": "star-forming",
    "QUIESCENT": "quiescent",
    "GREEN_VALLEY": "green-valley",
    "COMPOSITE": "composite (star-forming + AGN)",
}
PROF_NAME = {"EARLY_TYPE": "early-type", "DISK": "disc", "LATE_TYPE": "late-type", "SPIRAL": "spiral"}


def classify_galaxy(row):
    act, arule, abasis = galaxy_activity(row)
    prof, prule, pbasis = galaxy_profile(row)
    if act is None and prof is None:
        return _result(None, None, None, None, f"{abasis}; {pbasis}", status="NO_SUBCLASS_EVIDENCE")
    words = [w for w in (ACT_NAME.get(act), PROF_NAME.get(prof)) if w]
    name = " ".join(words).capitalize() + " galaxy"
    if row.get("n_components") and int(_num(row, "n_components") or 0) > 0:
        name += " (large, resolved)"
    return _result(
        name,
        f"GALAXY:{act or '?'}:{prof or '?'}",
        RULE_PRECISION.get(arule) if act else None,
        arule or prule,
        "; ".join(b for b in (abasis if act else None, pbasis if prof else None) if b),
        activity=act,
        activity_rule=arule,
        profile=prof,
        profile_rule=prule,
    )


# --------------------------------------------------------------------- QSO
def radio_14ghz_mjy(row):
    for key, k in RADIO_14GHZ:
        v = _num(row, key)
        if v is not None and v > 0:
            return v * k, key.split("__")[0].upper()
    for keys, k in RADIO_OTHER:
        v = _num(row, *keys)
        if v is not None and v > 0:
            return v * k, keys[0].split("__")[0].upper() + " (alpha=-0.7)"
    return None, None


def qso_i_mag(row):
    i = _mag(row, "std_mag__ps1_i", raw_mag_keys=("pan_starrs1_dr2_meanobject__iMeanPSFMag",))
    if i is None:
        i = _mag(row, "std_mag__sdsspsf_i", raw_mag_keys=("sdss_dr18_photoobj__psfMag_i",))
    if i is None:
        i = _mag(row, "std_mag__ls_i", "desi_legacy_surveys_dr10__flux_i")
    return i


def spectroscopic_z(row):
    """Redshift measured from a spectrum: SDSS / DESI / LAMOST, or an NED
    redshift not flagged photometric.  SIMBAD rvz_redshift is not used: its
    source (spectroscopic or photometric) is not carried by the collector,
    and in COSMOS it produced impossible luminosities (M_B ~ -5).

    2.62.30: with corrections in ``V2_SPEC_Z`` (Preprocess/spec_z.py) the redshift is ``spec_z.row_spec_z``, the
    rule ``units.std_z_spec`` uses too (NED technique S, survey warnings), never a raw survey or NED value that rule
    rejected; without them (the default) the code below is unchanged."""
    if _SPEC_Z.options():
        return _SPEC_Z.row_spec_z(row)[0]
    z = _num(row, "std_z_spec", "sdss_dr18_spectroscopy__z", "desi_dr1_spectroscopy__z", "lamost_dr_catalog__z")
    if z is not None:
        return z
    flag = str(row.get("ned__Redshift Flag") or "").upper()
    if "PHOT" not in flag and "PZ" not in flag:
        return _num(row, "ned__Redshift")
    return None


# Photometric redshift class (2.28.0).  Quasar colours change with redshift as
# emission lines and the Lyman-alpha forest move through the bands (Richards
# et al. 2001, AJ 121, 2308); grz + W1/W2 photometric redshifts reach
# |dz|/(1+z) < 0.1 for 72 % of quasars (Yang et al. 2017, AJ 154, 269), and
# kNN in colour space is an established estimator (Ball et al. 2008, ApJ 683,
# 12).  Coordinates: dereddened LS DR10 g-r, r-z, z-W1, W1-W2 (each error
# <= 0.2) and r/4 (depth, as in Preprocess/color_knn.py); reference = DESI DR1
# quasars of the fusion training set (benchmark/build_qso_photoz_reference.py).
# Only z < 2.1 is claimed: at P(z >= 2.1) <= 0.2 among the 31 neighbours the
# class is 95.8 % correct on the DESI external set (66 % of its quasars) and
# 99.4 % on the SDSS test split.  z >= 2.1 is not: its purity was 0.88-0.91 on
# DESI but 0.40-0.65 on SDSS, where high-z quasars are rarer, and no published
# grzW cut gives a z > 2.1 purity (Chaussidon et al. 2023, ApJ 944, 107; z ~
# 2.8 quasars sit on the stellar locus, Yang et al. 2017).  The Lyman-alpha
# forest enters g at z ~ 2.1-2.2, DESI's Lyman-alpha quasar limit.
QSO_PZ_REFERENCE = Path(__file__).with_name("qso_photoz_reference.csv.gz")
QSO_PZ_COLUMNS = ("g_r", "r_z", "z_w1", "w1_w2", "r_4")
QSO_PZ_K = 31
QSO_PZ_LOW = 0.2
QSO_PZ_MAX_ERR = 0.2


def qso_photoz_features(row):
    """Dereddened LS colours and r/4 for the quasar photo-z, or None."""
    me = ls_dered_mags(row, ("g", "r", "z", "w1", "w2"), errors=True)
    if me is None:
        return None
    m, e = me
    pairs = (("g", "r"), ("r", "z"), ("z", "w1"), ("w1", "w2"))
    if any(math.hypot(e[a], e[b]) > QSO_PZ_MAX_ERR for a, b in pairs):
        return None
    return [m[a] - m[b] for a, b in pairs] + [m["r"] / 4.0]


@lru_cache(maxsize=1)
def _qso_pz_reference():
    if not QSO_PZ_REFERENCE.exists():
        return None
    ref = pd.read_csv(QSO_PZ_REFERENCE)
    return ref[list(QSO_PZ_COLUMNS)].to_numpy(float), ref["z"].to_numpy(float)


def qso_photoz(row):
    """(P(z >= 2.1), median neighbour z) from the colour kNN, or None."""
    x = qso_photoz_features(row)
    ref = _qso_pz_reference()
    if x is None or ref is None:
        return None
    R, z = ref
    nn = np.argpartition(((R - np.asarray(x)) ** 2).sum(axis=1), QSO_PZ_K - 1)[:QSO_PZ_K]
    return (float((z[nn] >= 2.1).sum()) + 1.0) / (QSO_PZ_K + 2.0), float(np.median(z[nn]))


RADIO_WORD = {"RADIO_LOUD": "Radio-loud", "RADIO_QUIET": "Radio-quiet", "RADIO_DETECTED": "Radio-detected"}


def classify_qso(row):
    parts, rules, basis = [], [], []
    ot = _text(row, "simbad__otype")
    qhit, qcode = OTYPES.resolve(ot, SIMBAD_QSO)
    if qhit is not None and qcode != "QSO":
        parts.append(qhit)
        rules.append("SIMBAD_OTYPE")
        basis.append(f"SIMBAD type {ot}")
    flux, src = radio_14ghz_mjy(row)
    i = qso_i_mag(row)
    radio = None
    if flux is not None and i is not None:
        t = -2.5 * math.log10(flux * 1e-3 / 3631.0)
        ri = 0.4 * (i - t)
        radio = "RADIO_LOUD" if ri > 1 else "RADIO_QUIET"
        rules.append("RADIO_RI")
        basis.append(f"R_i = {ri:.2f} ({src} {flux:.2f} mJy, i = {i:.2f}; loud if > 1)")
    elif flux is not None:
        radio = "RADIO_DETECTED"
        rules.append("RADIO_DETECTED")
        basis.append(f"{src} {flux:.2f} mJy, no i-band magnitude")
    xray = bool(_catalogs(row) & set(XRAY_CATALOGS))
    if xray:
        rules.append("XRAY")
        basis.append("X-ray counterpart: " + ", ".join(sorted(_catalogs(row) & set(XRAY_CATALOGS))))
    z = spectroscopic_z(row)
    zc = None
    if z is not None and z > 0:
        zc = "HIGH_Z" if z >= 2.1 else "LOW_Z"
        rules.append("SPEC_Z")
        basis.append(f"spectroscopic z = {z:.3f}")
    else:
        pz = qso_photoz(row)
        if pz is not None and pz[0] <= QSO_PZ_LOW:
            zc = "LOW_Z"
            rules.append("PHOT_Z_KNN")
            basis.append(f"photometric z < 2.1 (LS colour kNN: P(z >= 2.1) = {pz[0]:.2f}, median z = {pz[1]:.2f})")
    if not rules:
        return _result(
            None, None, None, None, "no radio, X-ray, redshift or SIMBAD type", status="NO_SUBCLASS_EVIDENCE"
        )
    words = [RADIO_WORD[radio]] if radio else []
    words.append(parts[0] if parts else "quasar")
    name = " ".join(words)
    name = name[0].upper() + name[1:]
    extra = []
    if z is not None and z > 0:
        extra.append(f"z = {z:.2f}")
    elif zc == "LOW_Z":
        extra.append("photometric z < 2.1")
    if xray:
        extra.append("X-ray")
    if extra:
        name += " (" + ", ".join(extra) + ")"
    return _result(
        name,
        f"QSO:{radio or '?'}:{zc or '?'}:{'X' if xray else '-'}",
        None,
        rules[0],
        "; ".join(basis),
        radio=radio,
        xray=xray,
        redshift=z,
        redshift_class=zc,
    )


def qso_tags(row):
    tags = []
    z, i = spectroscopic_z(row), qso_i_mag(row)
    if z is not None and z > 0.01 and i is not None:
        # M_i(z=2) (Richards et al. 2006): continuum K-correction for
        # alpha_nu = -0.5, K(z) = -2.5 (1 + alpha) log10((1 + z) / 3); the
        # emission-line term (+-0.2 mag) is not modelled.  Quasar luminosity
        # when M_i(z=2) < -22 (Schneider et al. 2010 DR7Q cut, converted
        # M_i(z=0) = M_i(z=2) + 0.596).
        ebv = _ebv(row) or 0.0
        k = -2.5 * 0.5 * math.log10((1 + z) / 3.0)
        mi2 = i - 1.698 * ebv - distance_modulus(z) - k
        quasar = mi2 + 0.596 < -22.0
        tags.append(
            _tag(
                "QUASAR_LUMINOSITY" if quasar else "SEYFERT_LUMINOSITY",
                ("quasar-luminosity" if quasar else "Seyfert-luminosity AGN") + f" (M_i(z=2) = {mi2:.1f})",
                "ABS_MAG_RICHARDS06",
                f"i = {i:.2f}, z = {z:.3f}, M_i(z=2) = {mi2:.2f}",
            )
        )
    if z is not None and z >= 5.0:
        tags.append(
            _tag(
                "VERY_HIGH_Z",
                f"very-high-redshift quasar (z = {z:.2f})",
                "SPEC_Z",
                "z >= 5: reionisation-era quasar (Fan et al. 2001, 2006)",
            )
        )
    # Obscured (red) quasar: R - [4.5] > 6.1 (Vega; Hickox et al. 2007), with
    # R = r - 0.1837 (g - r) - 0.0971 (Lupton 2005) and W2 for [4.5].
    g, r = _optical_gr(row)
    w2 = _wise_vega(row, 2)
    if g is not None and r is not None and w2 is not None:
        rv = r - 0.1837 * (g - r) - 0.0971
        if rv - w2 > 6.1:
            tags.append(
                _tag(
                    "OBSCURED",
                    "obscured (red) quasar candidate",
                    "HICKOX07",
                    f"R - W2 = {rv - w2:.2f} > 6.1 (Vega; Hickox+2007)",
                )
            )
    ot = _text(row, "simbad__otype")
    if OTYPES.is_a(ot, "Bla"):
        tags.append(_tag("BLAZAR", SIMBAD_QSO.get(ot, "blazar"), "SIMBAD_OTYPE", f"SIMBAD type {ot}"))
    return tags


# -------------------------------------------------------------------- main
def classify(row):
    coarse = str(row.get("primary_class") or "UNKNOWN").upper()
    if coarse == "STAR":
        out = classify_star(row)
        tags = star_tags(row) if out.get("code") != "STAR:WD" else []
    elif coarse == "GALAXY":
        out = classify_galaxy(row)
        tags = galaxy_tags(row, out.get("activity"), out.get("activity_rule"))
    elif coarse == "QSO":
        out = classify_qso(row)
        tags = qso_tags(row)
    else:
        out = _result(None, None, None, None, "coarse class UNKNOWN", status="NOT_ROUTED")
        tags = []
    out["tags"] = tags
    # Attributes without a main sub-class still describe the object -- except the tags in NO_LABEL_TAGS, which stay in the list but never become the label.
    labelling = [t for t in tags if t["tag"] not in NO_LABEL_TAGS]
    if labelling and out.get("subclass") is None:
        out["subclass"] = labelling[0]["label"][0].upper() + labelling[0]["label"][1:]
        out["rule"] = labelling[0]["rule"]
        out["basis"] = labelling[0]["basis"]
        out["code"] = f"{coarse}:?"
    if out.get("subclass"):
        out["status"] = "CLASSIFIED"
    else:
        out.setdefault("status", "NO_SUBCLASS_EVIDENCE")
    return out


def _load(stem):
    """Sibling module ``<stem>.py`` (literature, unknown_reason), loaded once."""
    return ROW.load(f"v2_{stem}", ROOT / f"{stem}.py")


def annotate(df: pd.DataFrame, rows=None) -> pd.DataFrame:
    import json

    rows = rows if rows is not None else ROW.load("v2_table_io", ROOT.parent / "Preprocess" / "table_io.py").records(df)  # = df.to_dict("records") (2.69.1)
    # The subclass needs the physical-axis result (WD / giant) of the same row.
    for col in (
        "physical_class",
        "physical_subtype",
        "physical_confidence",
        "physical_status",
        "variability_class",
        "variability_subtype",
        "variability_status",
        "phenomenon_status",
    ):
        if col in df:
            for r, v in zip(rows, df[col]):
                r[col] = v
    res = [classify(r) for r in rows]
    # Literature ("from paper") classification. It is reported for every
    # object, but replaces the sub-class only where the catalogue data leave
    # the object UNKNOWN; the primary class itself stays UNKNOWN.
    lit = _load("literature")
    papers = [lit.from_paper(r) for r in rows]
    for row, r, p in zip(rows, res, papers):
        if p and str(row.get("primary_class") or "UNKNOWN").upper() == "UNKNOWN":
            r["subclass"] = f"from paper: {p['paper_class']}" + (" (detection only)" if p["detection_only"] else "")
            r["status"], r["rule"], r["basis"] = "FROM_PAPER", "LITERATURE", p["paper_source"]
    # Solar System objects (2.29.0): single-survey moving detections; the
    # coarse class stays UNKNOWN (not a star, galaxy or quasar).
    sso = _load("solar_system")
    moving = [
        sso.match(row) if str(row.get("primary_class") or "UNKNOWN").upper() == "UNKNOWN" else None for row in rows
    ]
    for r, m in zip(res, moving):
        if m:
            r["subclass"], r["code"], r["status"] = "Solar System object (moving)", "SSO", "SOLAR_SYSTEM"
            r["rule"], r["basis"] = m["route"], m["basis"]
    out = df.copy()
    out["subclass"] = [r.get("subclass") for r in res]
    out["subclass_code"] = [r.get("code") for r in res]
    out["subclass_confidence"] = [r.get("confidence") for r in res]
    out["subclass_rule"] = [r.get("rule") for r in res]
    prov = _load("provenance")
    out["subclass_provenance"] = [prov.of_rule(r.get("rule")) if r.get("code") else "NONE" for r in res]
    out["subclass_status"] = [r.get("status") for r in res]
    out["subclass_basis"] = [r.get("basis") for r in res]
    for col in ("paper_class", "paper_source", "paper_refs", "paper_ads"):
        out[col] = [p.get(col) if p else None for p in papers]
    why = _load("unknown_reason")
    out["unknown_reason"] = [m["basis"] if m else why.reason(r) for r, m in zip(rows, moving)]
    if "classification_status" in out:
        out["classification_status"] = [
            "SOLAR_SYSTEM" if m else s for s, m in zip(out["classification_status"], moving)
        ]
    out["subclass_tags"] = ["; ".join(t["label"] for t in r.get("tags", [])) or None for r in res]
    out["subclass_json"] = [json.dumps(r, separators=(",", ":"), default=str) for r in res]
    return out

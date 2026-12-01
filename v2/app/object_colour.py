"""The apparent colour of an object from its broad-band photometry (2.65.0).  Pure numpy, no Qt; display only (nothing in the classification reads it).

Method (``LITERATURE_DISPLAY.md`` has the sources and the alternatives that were dropped):

1. Photometry: Legacy Surveys DR10 (g r i z) first, then Pan-STARRS1 (g r i z y), then SDSS (u g r i z); the first system that has BOTH the blue and the red band (g, r) at S/N >= 5 and is not
   saturated.  A source saturated in Legacy Surveys (MASKBITS SATUR_G / R / Z / I) is saturated in Pan-STARRS1 and SDSS at about the same brightness: no colour.  SDSS u is added as the blue end when it has
   S/N >= 5.  No such pair: no colour (hollow glyph).
   DECISION 1 (2026-12-01, PREREG_GAIA_ARMS, results_container/gaia_arms): a star saturated in Legacy Surveys gets NO Gaia colour.  On 100 independent saturated stars of the sdss_sky benchmark the Gaia
   colour was Delta E median 8.2 / p90 12.7 with the flux rule and 7.7 / 12.2 with |C*| < 3 sigma added, against the lines median <= 5 and p90 <= 10.
   DECISION 2 (2026-12-01, PREREG_GAIA_NONSAT, results_container/gaia_nonsat): Gaia is used for NO colour at all (``GAIA_FALLBACK = False``).  The stars that only Gaia could colour (nothing else gives them a
   colour, not saturated) were measured on 56 SDSS-spectrum stars of sdss_sky and set B: Delta E median 15.1 / p90 42.9 against the same lines (the rule of the review session: otherwise Gaia is switched off
   everywhere).  Two limits: the sample is a proxy (the benchmarks have no SDSS photometry, so stars that the real app would paint from SDSS are in it; 24 % G < 14, 68 % K/M/L, while the 280 Gaia-painted objects of
   the reference tables have G median 18.8), and the failure is not confined to ultracool dwarfs (BP-RP 1-2: median 16.2).  ``GAIA_FALLBACK = True`` brings the Gaia colour back (one line); the Gaia code below
   (flux-S/N rule, C* gate, ``GAIA_FOR_SATURATED``) is kept for that.
2. AB magnitude -> f_nu -> f_lambda = f_nu c / lambda_pivot^2 at the filter's pivot wavelength (SVO Filter Profile Service; Gaia: Riello et al. 2021 table 3).
3. log f_lambda is carried between the bands by a monotone cubic (PCHIP; piecewise linear is an option) and extrapolated linearly (end segments) to 380-780 nm.  An object without u is
   flagged ``blue_extrapolated`` (the slope of its bluest two bands is continued to 380 nm).
4. XYZ = sum f_lambda * (CIE 1931 2 degree colour matching functions, Wyman, Sloan & Shirley 2013 multi-lobe fit) at 5 nm steps.
5. Chromaticity only: the luminance is fixed (``Y_FIXED``) so that faint objects stay visible; XYZ -> linear sRGB (D65); a colour outside the sRGB gamut is
   desaturated towards the grey of the same luminance until it fits (chroma clipping); sRGB transfer function.
6. Mode ``enhanced``: the Legacy Surveys viewer's g, r, z -> blue, green, red asinh composite (Lupton et al. 2004), colour only; it exaggerates colours.

The default colour is the OBSERVED one (no Milky Way extinction correction, no redshift correction).  ``extinction_corrected=True`` divides the Legacy Surveys
fluxes by MW_TRANSMISSION (only Legacy Surveys photometry has it).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# ---- filters: pivot wavelengths (Angstrom).  lambda_pivot = sqrt(int lambda T dlambda / int T dlambda / lambda) (SVO definition); values read from the SVO Filter
# Profile Service (svo2.cab.inta-csic.es/theory/fps, 2026-12-01): DECam g r i z = CTIO/DECam.*, PS1 = PAN-STARRS/PS1.*, SDSS = SLOAN/SDSS.*; Gaia from Riello et al.
# 2021 (A&A 649, A3) table 3 (the SVO Gaia DR3 values agree within 0.2 nm).
PIVOT = {
    "ls": {"g": 4808.49, "r": 6417.65, "i": 7814.58, "z": 9168.85},
    "ps1": {"g": 4849.11, "r": 6201.20, "i": 7534.96, "z": 8674.20, "y": 9627.79},
    "sdss": {"u": 3556.52, "g": 4702.50, "r": 6175.58, "i": 7489.98, "z": 8946.71},
    "gaia": {"bp": 5109.7, "g": 6217.9, "rp": 7769.1},
}
# Gaia magnitudes are Vega: m_AB = m_Vega + (ZP_AB - ZP_Vega) (Riello et al. 2021 table 3: G 25.8010 - 25.6874, BP 25.3540 - 25.3385, RP 25.1040 - 24.7479)
GAIA_AB_OFFSET = {"g": 25.8010 - 25.6874, "bp": 25.3540 - 25.3385, "rp": 25.1040 - 24.7479}
# Legacy Surveys DR10 MASKBITS (legacysurvey.org/dr10/bitmasks): SATUR_G 2, SATUR_R 3, SATUR_Z 4, SATUR_I 14
LS_SATUR_BIT = {"g": 2, "r": 3, "z": 4, "i": 14}
MIN_SNR = 5.0
MAG_RANGE = (5.0, 35.0)

# Gaia bands of a row WITHOUT flux columns (the VizieR copy of Gaia carries magnitudes only; ``LITERATURE_GAIA_COLOUR_2026-12-01.md``): the S/N of the flux cannot be formed, so
# the bands of such a row are valid when the corrected BP/RP flux excess is consistent, |C*| < N sigma_C*(G) (Riello et al. 2021, A&A 649, A3: eq. 6, table 2, eq. 18, sect. 9.4),
# for G > 4 and -1 <= G_BP - G_RP <= 7 (the range of table 2).  C* cannot say which band is wrong, so the three bands are valid or invalid together.  Rows WITH flux columns keep the
# S/N rule (unchanged).  "off": a row without flux columns has no Gaia colour (the behaviour of 2.65.0).
# NOT ADOPTED (2026-12-01, PREREG_GAIA_COLOUR + ADDENDUM 1, results_container/gaia_colour): on 117 saturated stars of the first sample the Gaia-only colour was Delta E 4.94 median but p90 10.16 (line <= 10);
# the independent sample of PREREG_GAIA_ARMS (results_container/gaia_arms) showed that first sample was too kind (25 % hot stars): with |C*| < 3 sigma on every row (arm B) median 7.7, p90 12.2.
# The gate does remove bad colours (the stars it rejects: median Delta E 23.8 against 4.92), it does not make the Gaia colour good enough.
GAIA_CSTAR_GATE = "off"  # "off" / "cstar3" / "cstar5" (rows WITHOUT flux columns) / "cstar3all" (additionally the rows WITH flux columns must pass |C*| < 3 sigma: arm B of the Gaia-handling measurement)
GAIA_FALLBACK = False  # False (the adopted default, 2026-12-01, PREREG_GAIA_NONSAT): Gaia is never used for a colour.  True: the Gaia (BP, RP) colour of a star nothing else covers (see DECISION 2)
GAIA_FOR_SATURATED = False  # False (the adopted default, 2026-12-01, PREREG_GAIA_ARMS): a star saturated in Legacy Surveys g or r gets NO Gaia colour; only matters while GAIA_FALLBACK is True
CSTAR_COLOUR_RANGE = (-1.0, 7.0)
CSTAR_MIN_G = 4.0
# the first / second band that must be present: (blue, red)
PAIR = {"ls": ("g", "r"), "ps1": ("g", "r"), "sdss": ("g", "r"), "gaia": ("bp", "rp")}
PRIORITY = ("ls", "ps1", "sdss", "gaia")
LAM_NM = np.arange(380.0, 780.1, 5.0)  # integration grid
Y_FIXED = 0.40  # relative luminance of every drawn colour (linear); colour only is shown (0.40 reads well on light and dark backgrounds; 0.30 is muddy, 0.55 too pale)


@dataclass
class Colours:
    rgb: np.ndarray  # (N, 3) uint8
    ok: np.ndarray  # (N,) bool: False = no colour data (rgb is grey)
    system: np.ndarray  # (N,) object: "ls" / "ps1" / "sdss" / "gaia" / ""
    band_bits: np.ndarray  # (N,) int: which bands made the colour (bit k = k-th band of the system; the bit after the last = SDSS u added)
    blue_extrapolated: np.ndarray  # (N,) bool: no u / short-wavelength band: 380 nm extrapolated from the two bluest bands
    corrected: np.ndarray  # (N,) bool: Milky Way extinction removed
    mode: str = "eye"
    note: str = ""

    def bands(self, i: int) -> str:
        """The bands of object ``i`` ("g,r,i,z" ...); decoded on demand (a string per object cost half of the run time)."""
        names = BAND_NAMES.get(str(self.system[i]), ())
        bits = int(self.band_bits[i])
        out = [b for k, b in enumerate(names) if bits >> k & 1]
        if bits >> len(names) & 1:
            out.append("u(sdss)")
        return ",".join(out)

    def describe(self, i: int) -> str:
        """One line for the detail panel: where the colour comes from."""
        if not self.ok[i]:
            return "no colour (no band pair with S/N >= 5)"
        s = {"ls": "Legacy Surveys DR10", "ps1": "Pan-STARRS1", "sdss": "SDSS", "gaia": "Gaia"}[self.system[i]]
        return (
            f"{s} {self.bands(i)}; " + ("extinction-corrected" if self.corrected[i] else "observed")
            + ("; blue end extrapolated" if self.blue_extrapolated[i] else "")
        )


BAND_NAMES = {s: tuple(PIVOT[s]) for s in PIVOT}  # band order of every system (the order of the blocks below)


# ================================================================================================================ colour science
def _lobe(lam, alpha, beta, g1, g2):
    t = (lam - beta) * np.where(lam < beta, g1, g2)
    return alpha * np.exp(-0.5 * t * t)


def cmf(lam_nm):
    """CIE 1931 2 degree colour matching functions (x-bar, y-bar, z-bar) at ``lam_nm`` (nm), shape (n, 3).

    Wyman, Sloan & Shirley (2013, JCGT 2(2), 1-11) multi-lobe piecewise-Gaussian fit, eq. (4) / table 1: lobe = alpha exp(-0.5 [(lam - beta) S]^2) with S = gamma for
    lam < beta and delta above (gamma, delta in 1/nm).  Stated error (table 2): maximum squared error 2.0e-4 (x), 6.4e-5 (y), 4.9e-4 (z)."""
    lam = np.atleast_1d(np.asarray(lam_nm, float))
    x = _lobe(lam, 0.362, 442.0, 0.0624, 0.0374) + _lobe(lam, 1.056, 599.8, 0.0264, 0.0323) + _lobe(lam, -0.065, 501.1, 0.0490, 0.0382)
    y = _lobe(lam, 0.821, 568.8, 0.0213, 0.0247) + _lobe(lam, 0.286, 530.9, 0.0613, 0.0322)
    z = _lobe(lam, 1.217, 437.0, 0.0845, 0.0278) + _lobe(lam, 0.681, 459.0, 0.0385, 0.0725)
    return np.stack([x, y, z], axis=1)


# XYZ (D65) -> linear sRGB: the exact values of the CSS Color Module Level 4 (section 19; they follow from the sRGB primaries (0.64, 0.33), (0.30, 0.60), (0.15, 0.06)
# and the D65 white (0.3127, 0.3290), as in IEC 61966-2-1 and Stokes et al. 1996, which round to 4 digits).
XYZ_TO_SRGB = np.array(
    [[3.2409699419045226, -1.537383177570094, -0.4986107602930034], [-0.9692436362808796, 1.8759675015077202, 0.04155505740717559], [0.05563007969699366, -0.20397695888897652, 1.0569715142428786]]
)
SRGB_TO_XYZ = np.linalg.inv(XYZ_TO_SRGB)
WHITE_XYZ = SRGB_TO_XYZ @ np.ones(3)  # D65: (0.95046, 1, 1.08906)


def srgb_gamma(lin):
    """The sRGB transfer function (encode): 12.92 c for c <= 0.0031308, else 1.055 c^(1/2.4) - 0.055."""
    lin = np.clip(lin, 0.0, 1.0)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.power(lin, 1 / 2.4) - 0.055)


def srgb_inverse_gamma(v):
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.04045, v / 12.92, np.power((v + 0.055) / 1.055, 2.4))


def xyz_to_rgb8(xyz, y_fixed: float = Y_FIXED):
    """Colour only: ``xyz`` (n, 3) -> uint8 sRGB at the fixed relative luminance ``y_fixed``; an out-of-gamut colour is desaturated toward the grey of the same
    luminance until it fits (the largest saturation that stays inside the gamut)."""
    xyz = np.asarray(xyz, float)
    y = xyz[:, 1]
    ok = y > 0
    unit = np.where(ok[:, None], xyz / np.where(ok, y, 1.0)[:, None], 1.0)  # Y = 1
    lin = (unit @ XYZ_TO_SRGB.T) * y_fixed
    d = lin - y_fixed  # displacement from the grey of the same luminance
    with np.errstate(divide="ignore", invalid="ignore"):
        t_hi = np.where(d > 1e-12, (1.0 - y_fixed) / d, np.inf)
        t_lo = np.where(d < -1e-12, (0.0 - y_fixed) / d, np.inf)
    t = np.minimum(1.0, np.minimum(t_hi.min(axis=1), t_lo.min(axis=1)))
    lin = y_fixed + t[:, None] * d
    lin = np.where(ok[:, None], lin, y_fixed)
    return np.rint(srgb_gamma(lin) * 255.0).astype(np.uint8)


def monochromatic_rgb(lam_nm):
    """sRGB (uint8, n x 3) of monochromatic light of ``lam_nm`` (CIE 1931 colour matching functions) for the rainbow strip.

    The colour is moved inside the sRGB gamut by adding white (the usual desaturation, as in Harre & Heller's Spec2Col) for a linear component below -0.12 (blue-green), a smaller
    shortfall (red) is cut to 0, and the colour is scaled to full brightness, so that the strip reads as a spectrum.  The multi-lobe fit of the colour matching functions is not good in its far tails (the chromaticity of 740 nm comes out
    green), so the chromaticity is taken from 400-650 nm (the true chromaticity hardly changes above 650 nm) and the two ends are dimmed (the eye is less sensitive there)."""
    lam_nm = np.atleast_1d(np.asarray(lam_nm, float))
    lin = cmf(np.clip(lam_nm, 400.0, 650.0)) @ XYZ_TO_SRGB.T
    lin = lin / np.maximum(lin.max(axis=1, keepdims=True), 1e-12)
    lin = np.clip(lin - np.maximum(-lin.min(axis=1, keepdims=True) - 0.12, 0.0) * -1.0, 0.0, None)  # white that cures a component below -0.12; a smaller shortfall (red) is cut to 0
    lin = lin / np.maximum(lin.max(axis=1, keepdims=True), 1e-12)
    fade = np.where(lam_nm < 420.0, 0.35 + 0.65 * np.clip((lam_nm - 380.0) / 40.0, 0.0, 1.0), np.where(lam_nm > 680.0, 0.35 + 0.65 * np.clip((780.0 - lam_nm) / 100.0, 0.0, 1.0), 1.0))
    return np.rint(srgb_gamma(lin * fade[:, None]) * 255.0).astype(np.uint8)


def rgb8_to_lab(rgb8):
    """CIELAB (D65 white of the sRGB matrix) of uint8 sRGB colours (n, 3): L* = 116 f(Y/Yn) - 16, a* = 500 (f(X/Xn) - f(Y/Yn)), b* = 200 (f(Y/Yn) - f(Z/Zn)); f(t) = t^(1/3) above
    (6/29)^3, else (kappa t + 16)/116 with kappa = 24389/27 (Lindbloom's formulas)."""
    lin = srgb_inverse_gamma(np.asarray(rgb8, float) / 255.0)
    t = (lin @ SRGB_TO_XYZ.T) / WHITE_XYZ
    eps, kappa = 216.0 / 24389.0, 24389.0 / 27.0
    f = np.where(t > eps, np.cbrt(t), (kappa * t + 16.0) / 116.0)
    return np.stack([116.0 * f[:, 1] - 16.0, 500.0 * (f[:, 0] - f[:, 1]), 200.0 * (f[:, 1] - f[:, 2])], axis=1)


def delta_e_ab(rgb_a, rgb_b):
    """CIE76 colour difference Delta E*ab (the Euclidean distance in CIELAB) between two sets of uint8 sRGB colours.  About 2.3 is one just noticeable difference
    (Sharma & Trussell 1997, citing Mahy et al. 1994; the value is a mean ellipse radius, not an exact threshold)."""
    return np.linalg.norm(rgb8_to_lab(rgb_a) - rgb8_to_lab(rgb_b), axis=1)


def xyz_from_flambda(lam_nm, f_lambda):
    """XYZ of spectra sampled on ``LAM_NM``-like grids: ``f_lambda`` (n, len(lam_nm)) relative f_lambda, summed against the colour matching functions (equal steps)."""
    return np.asarray(f_lambda, float) @ cmf(lam_nm)


def xyz_from_spectrum(wave_A, flux, good=None, lam_nm=None):
    """XYZ of an observed spectrum for the same integration as the photometric colour: the mean f_lambda of the good pixels in the 5 nm cells of ``lam_nm`` (default ``LAM_NM``), cells
    without a good pixel filled from the neighbouring cells (the ends held), summed against the colour matching functions.  Returns (xyz (3,), n_filled, coverage) with ``coverage`` the
    share of cells that had a good pixel."""
    lam_nm = LAM_NM if lam_nm is None else np.asarray(lam_nm, float)
    wave_nm = np.asarray(wave_A, float) / 10.0
    flux = np.asarray(flux, float)
    ok = np.isfinite(wave_nm) & np.isfinite(flux) & (np.ones(len(flux), bool) if good is None else np.asarray(good, bool))
    step = float(np.median(np.diff(lam_nm)))
    idx = np.floor((wave_nm - (lam_nm[0] - step / 2)) / step).astype(int)
    ok &= (idx >= 0) & (idx < len(lam_nm))
    cnt = np.bincount(idx[ok], minlength=len(lam_nm)).astype(float)
    tot = np.bincount(idx[ok], weights=flux[ok], minlength=len(lam_nm))
    have = cnt > 0
    if not have.any():
        raise ValueError("no good pixel inside 380-780 nm")
    f = np.interp(np.arange(len(lam_nm)), np.flatnonzero(have), tot[have] / cnt[have])
    return (f @ cmf(lam_nm)), int((~have).sum()), float(have.mean())


def planck_flambda(lam_nm, teff):
    """Relative blackbody f_lambda (any units) on ``lam_nm`` for temperatures ``teff`` (n,) -> (n, len(lam_nm))."""
    lam = np.asarray(lam_nm, float)[None, :] * 1e-9
    t = np.asarray(teff, float)[:, None]
    c2 = 1.438776877e-2  # h c / k_B (m K)
    with np.errstate(over="ignore"):
        return lam**-5 / np.expm1(c2 / (lam * t))


# ================================================================================================================ photometry
def _num(df, *names) -> np.ndarray:
    """First column of ``names`` that is in ``df``, as float (NaN where missing); all-NaN if none is there."""
    for n in names:
        if n in df.columns:
            return np.asarray(_to_float(df[n]), float)
    return np.full(len(df), np.nan)


def _to_float(series):
    import pandas as pd

    return pd.to_numeric(series, errors="coerce").to_numpy(float)


def corrected_excess_factor(c, bp_rp):
    """Riello et al. 2021 eq. 6 / table 2, vectorised: C* = C - f(G_BP - G_RP); NaN outside -1 <= G_BP - G_RP <= 7 (the range of the fit).  Same numbers as
    ``Classifier/branches/star.py`` (a test compares them)."""
    c, x = np.asarray(c, float), np.asarray(bp_rp, float)
    with np.errstate(invalid="ignore"):
        f = np.where(x < 0.5, 1.154360 + 0.033772 * x + 0.032277 * x * x,
                     np.where(x < 4.0, 1.162004 + 0.011464 * x + 0.049255 * x * x - 0.005879 * x**3, 1.057572 + 0.140537 * x))  # fmt: skip
        inside = (x >= CSTAR_COLOUR_RANGE[0]) & (x <= CSTAR_COLOUR_RANGE[1])
    return np.where(inside, c - f, np.nan)


def sigma_corrected_excess(g):
    """Riello et al. 2021 eq. 18: the 1-sigma scatter of C* of well-behaved isolated sources, as a function of G."""
    g = np.asarray(g, float)
    with np.errstate(invalid="ignore", over="ignore"):
        return 0.0059898 + 8.817481e-12 * g**7.618399


def cstar_consistent(c, bp_rp, g, n_sigma: float) -> np.ndarray:
    """|C*| < n_sigma * sigma(G) for G > ``CSTAR_MIN_G`` and a colour inside the range of table 2; False where any input is missing."""
    cs, sg = corrected_excess_factor(c, bp_rp), sigma_corrected_excess(g)
    with np.errstate(invalid="ignore"):
        return np.isfinite(cs) & np.isfinite(sg) & (np.asarray(g, float) > CSTAR_MIN_G) & (np.abs(cs) < n_sigma * sg)


def _valid_mag(m, snr):
    with np.errstate(invalid="ignore"):
        return np.isfinite(m) & (m > MAG_RANGE[0]) & (m < MAG_RANGE[1]) & np.isfinite(snr) & (snr >= MIN_SNR)


def _ls_block(df, corrected: bool):
    """Legacy Surveys DR10: AB magnitudes (observed; optionally corrected by MW_TRANSMISSION), validity, bright (saturated g or r) flag, correction flag."""
    names = ("g", "r", "i", "z")
    n = len(df)
    mag, val, corr = np.full((n, 4), np.nan), np.zeros((n, 4), bool), np.zeros((n, 4), bool)
    mask = _num(df, "desi_legacy_surveys_dr10__maskbits", "maskbits")
    bits = np.where(np.isfinite(mask), mask, 0).astype(np.int64)
    sat = {b: (bits >> LS_SATUR_BIT[b]) & 1 == 1 for b in names}
    for k, b in enumerate(names):
        m = _num(df, f"std_mag__ls_{b}")
        e = _num(df, f"std_magerr__ls_{b}")
        if not np.isfinite(m).any():  # a frame without the harmonised columns: from the Tractor flux (nanomaggies) and its inverse variance
            f = _num(df, f"desi_legacy_surveys_dr10__flux_{b}", f"flux_{b}")
            iv = _num(df, f"desi_legacy_surveys_dr10__flux_ivar_{b}", f"flux_ivar_{b}")
            with np.errstate(divide="ignore", invalid="ignore"):
                m = np.where(f > 0, 22.5 - 2.5 * np.log10(np.where(f > 0, f, 1.0)), np.nan)
                e = np.where((f > 0) & (iv > 0), 1.0857 / (f * np.sqrt(np.where(iv > 0, iv, 1.0))), np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            snr = np.where(e > 0, 1.0857 / e, np.nan)
        v = _valid_mag(m, snr) & ~sat[b]
        if corrected:
            t = _num(df, f"desi_legacy_surveys_dr10__mw_transmission_{b}", f"mw_transmission_{b}")
            ok = np.isfinite(t) & (t > 0) & (t <= 1.0)
            with np.errstate(divide="ignore", invalid="ignore"):
                m = np.where(ok, m + 2.5 * np.log10(np.where(ok, t, 1.0)), m)
            corr[:, k] = ok
        mag[:, k], val[:, k] = m, v
    bright = sat["g"] | sat["r"]
    return names, mag, val, bright, corr


def _mag_block(df, system: str, names, ab_offset=None):
    n = len(df)
    mag, val = np.full((n, len(names)), np.nan), np.zeros((n, len(names)), bool)
    for k, b in enumerate(names):
        m = _num(df, f"std_mag__{system}_{b}")
        e = _num(df, f"std_magerr__{system}_{b}")
        with np.errstate(divide="ignore", invalid="ignore"):
            snr = np.where(e > 0, 1.0857 / e, np.nan)
        mag[:, k], val[:, k] = m, _valid_mag(m, snr)
    return names, mag, val


def _gaia_block(df):
    """Gaia BP, G, RP: Vega magnitudes of the harmonised table -> AB (Riello et al. 2021), S/N from the flux and its error.  Without the flux columns (the VizieR copy of Gaia
    carries magnitudes only) no band is valid: the Gaia fallback never applies (see the module docstring; candidate for a later PATCH: the magnitudes with the C* criterion of
    Riello et al. 2021 instead of an S/N)."""
    names = ("bp", "g", "rp")
    n = len(df)
    mag, val = np.full((n, 3), np.nan), np.zeros((n, 3), bool)
    vega = np.full((n, 3), np.nan)
    has_flux = np.ones(n, bool)  # every band of the row has a flux and a flux error: the S/N rule applies
    for k, b in enumerate(names):
        m = _num(df, f"std_mag_gaia__{b}", f"phot_{b}_mean_mag", f"gaia_dr3__phot_{b}_mean_mag")
        f = _num(df, f"phot_{b}_mean_flux", f"gaia_dr3__phot_{b}_mean_flux")
        fe = _num(df, f"phot_{b}_mean_flux_error", f"gaia_dr3__phot_{b}_mean_flux_error")
        with np.errstate(divide="ignore", invalid="ignore"):
            snr = np.where(fe > 0, f / fe, np.nan)
        vega[:, k] = m
        has_flux &= np.isfinite(f) & (fe > 0)
        mag[:, k], val[:, k] = m + GAIA_AB_OFFSET[b], _valid_mag(m, snr)
    if GAIA_CSTAR_GATE != "off":  # the rows without flux columns: the C* gate instead of an S/N (rows with flux are left exactly as they were)
        c = _num(df, "phot_bp_rp_excess_factor", "gaia_dr3__phot_bp_rp_excess_factor")
        col = _num(df, "bp_rp", "gaia_dr3__bp_rp")
        col = np.where(np.isfinite(col), col, vega[:, 0] - vega[:, 2])
        ok = cstar_consistent(c, col, vega[:, 1], 5.0 if GAIA_CSTAR_GATE == "cstar5" else 3.0)
        mags_ok = np.ones(n, bool)
        for k in range(3):
            mags_ok &= _valid_mag(vega[:, k], np.full(n, 1e9))  # no S/N here: only 'finite and in MAG_RANGE' (_valid_mag wants a finite S/N)
        val = np.where((~has_flux & ok & mags_ok)[:, None], True, val)
        if GAIA_CSTAR_GATE == "cstar3all":  # rows WITH flux columns: the S/N rule AND the C* criterion (a row without the excess factor is dropped too)
            val = np.where((has_flux & ~ok)[:, None], False, val)
    if not GAIA_FALLBACK:
        val = np.zeros_like(val)
    return names, mag, val


def _blocks(df, corrected: bool):
    """{system: (band names, AB mags (n, nb), valid (n, nb))}, the bright (saturated in Legacy Surveys g or r) flag and the per-band correction flags of the LS block."""
    ls_names, ls_m, ls_v, bright, ls_c = _ls_block(df, corrected)
    out = {
        "ls": (ls_names, ls_m, ls_v),
        "ps1": _mag_block(df, "ps1", ("g", "r", "i", "z", "y")),
        "sdss": _mag_block(df, "sdss", ("u", "g", "r", "i", "z")),
        "gaia": _gaia_block(df),
    }
    return out, bright, ls_c


def _sdss_u(df):
    """SDSS u (AB) as an extra blue node for objects whose colour comes from another system."""
    m = _num(df, "std_mag__sdss_u")
    e = _num(df, "std_magerr__sdss_u")
    with np.errstate(divide="ignore", invalid="ignore"):
        snr = np.where(e > 0, 1.0857 / e, np.nan)
    return m, _valid_mag(m, snr)


# ================================================================================================================ colours
# Legacy Surveys viewer g, r, z composite (legacypipe/survey.py ``sdss_rgb``, the viewer's ``dr2_rgb``): scales g (plane 2 = blue) 6.0, r (plane 1 = green) 3.4, z (plane 0 = red) 2.2,
# on nanomaggies, offset m = 0.03, asinh stretch with Q = 20; colour-preserving (each band is multiplied by the same asinh(Q I) / I).  Only the colour is used here.
ENHANCED_SCALE = {"g": 6.0, "r": 3.4, "z": 2.2}  # blue, green, red
ENHANCED_M = 0.03
CHUNK = 40000


INTERPOLATION = "pchip"  # "pchip" (default) or "linear": how log10 f_lambda is carried between the band nodes (see _interp_grid)


def _pchip_slopes(h, delta):
    """Derivatives at the nodes of the monotone piecewise cubic Hermite interpolant: the weighted harmonic mean of the neighbouring secant slopes and the shape-preserving
    three-point end formula of Fritsch & Butland 1984 (SIAM J. Sci. Stat. Comput. 5, 300), the same as scipy's ``PchipInterpolator``; the monotonicity conditions it
    satisfies are those of Fritsch & Carlson 1980 (SIAM J. Numer. Anal. 17, 238).  ``h`` (m-1,) node spacings, ``delta`` (n, m-1) secant slopes -> (n, m)."""
    n, k = delta.shape
    d = np.zeros((n, k + 1))
    if k == 1:
        d[:, 0] = d[:, 1] = delta[:, 0]
        return d
    for i in range(1, k):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
        a, b = delta[:, i - 1], delta[:, i]
        same = a * b > 0
        with np.errstate(divide="ignore", invalid="ignore"):
            d[:, i] = np.where(same, (w1 + w2) / (w1 / np.where(same, a, 1.0) + w2 / np.where(same, b, 1.0)), 0.0)

    def edge(h0, h1, m0, m1):
        e = ((2 * h0 + h1) * m0 - h0 * m1) / (h0 + h1)
        e = np.where(np.sign(e) != np.sign(m0), 0.0, e)
        return np.where((np.sign(m0) != np.sign(m1)) & (np.abs(e) > 3 * np.abs(m0)), 3 * m0, e)

    d[:, 0] = edge(h[0], h[1], delta[:, 0], delta[:, 1])
    d[:, -1] = edge(h[-1], h[-2], delta[:, -1], delta[:, -2])
    return d


def _interp_grid(node_lam_A, logf):
    """log10 f_lambda of ``logf`` (n, m) nodes at ``node_lam_A`` (m,) evaluated on ``LAM_NM``.

    Inside the nodes ``INTERPOLATION``: a monotone cubic (PCHIP; no overshoot) or piecewise linear in lambda; outside them (blue of the first band, red of the last) the line
    of the end segment.  PCHIP is the default because it closes best on synthetic SEDs (black bodies 3000-30000 K, power laws, a break galaxy: median Delta E*ab 3.2 against
    4.6 for piecewise linear on the 12 development SEDs; the registered M0 on 17 SEDs: 2.94 against 4.50; ``LITERATURE_DISPLAY.md``)."""
    lam = LAM_NM * 10.0
    m = len(node_lam_A)
    h = np.diff(node_lam_A)
    delta = np.diff(logf, axis=1) / h
    j = np.clip(np.searchsorted(node_lam_A, lam) - 1, 0, m - 2)  # segment of every grid point
    t = (lam - node_lam_A[j]) / h[j]
    if INTERPOLATION == "linear" or m == 2:
        d0 = d1 = delta[:, j]
        inner = logf[:, j] + delta[:, j] * (lam - node_lam_A[j])
    else:
        d = _pchip_slopes(h, delta)
        t2, t3 = t * t, t * t * t
        hh = h[j]
        inner = (
            (2 * t3 - 3 * t2 + 1) * logf[:, j] + (t3 - 2 * t2 + t) * hh * d[:, j] + (-2 * t3 + 3 * t2) * logf[:, j + 1] + (t3 - t2) * hh * d[:, j + 1]
        )
    out = inner
    lo, hi = lam < node_lam_A[0], lam > node_lam_A[-1]
    if lo.any():
        out[:, lo] = logf[:, [0]] + delta[:, [0]] * (lam[lo] - node_lam_A[0])[None, :]
    if hi.any():
        out[:, hi] = logf[:, [-1]] + delta[:, [-1]] * (lam[hi] - node_lam_A[-1])[None, :]
    return out


def _eye_xyz(sys_name, names, mag, val, rows, extra_u):
    """XYZ (n, 3) of the objects ``rows`` of one system: nodes = the valid bands (+ SDSS u), grouped by which bands are valid so that the interpolation is one array operation."""
    lam_all = [PIVOT[sys_name][b] for b in names]
    m_all, v_all = mag[rows], val[rows]
    if extra_u is not None and sys_name != "sdss":
        um, uv = extra_u
        m_all = np.column_stack([um[rows], m_all])
        v_all = np.column_stack([uv[rows], v_all])
        lam_all = [PIVOT["sdss"]["u"]] + lam_all
    order = np.argsort(lam_all)
    lam_all = np.asarray(lam_all)[order]
    m_all, v_all = m_all[:, order], v_all[:, order]
    code = (v_all * (1 << np.arange(v_all.shape[1]))).sum(axis=1)
    xyz = np.zeros((len(rows), 3))
    for c in np.unique(code):
        idx = np.flatnonzero(code == c)
        keep = v_all[idx[0]]
        lam = lam_all[keep]
        for a in range(0, len(idx), CHUNK):
            sub = idx[a : a + CHUNK]
            logf = -0.4 * m_all[sub][:, keep] - 2.0 * np.log10(lam)[None, :]  # log10 f_lambda up to a constant: f_lambda = f_nu c / lambda_pivot^2
            g = _interp_grid(lam, logf)
            f = 10.0 ** (g - g.max(axis=1, keepdims=True))  # colour only: the scale cancels
            xyz[sub] = xyz_from_flambda(LAM_NM, f)
    return xyz, v_all[:, 0] & (extra_u is not None and sys_name != "sdss")


def apparent_colours(df, mode: str = "eye", extinction_corrected: bool = False) -> Colours:
    """Apparent colours of every row of ``df`` (the results table or any frame with the harmonised ``std_mag__*`` columns).  ``mode``: ``"eye"`` or ``"enhanced"``.

    Display only: ``df`` is not changed.  An object without a usable band pair gets ``ok = False`` (and a grey ``rgb``)."""
    if mode not in ("eye", "enhanced"):
        raise ValueError(f"colour mode {mode!r}: 'eye' or 'enhanced'")
    n = len(df)
    blocks, bright, ls_corr = _blocks(df, extinction_corrected)
    names_pair = {"ls": ("g", "r"), "ps1": ("g", "r"), "sdss": ("g", "r"), "gaia": ("bp", "rp")}
    chosen = np.full(n, -1, int)
    for k, s in enumerate(PRIORITY):
        names, mag, val = blocks[s]
        blue, red = (names.index(b) for b in names_pair[s])
        have = val[:, blue] & val[:, red]
        if mode == "enhanced":
            if s == "gaia":
                continue
            have &= val[:, names.index("z")]
        if s != "gaia":
            have &= ~bright  # a source saturated in Legacy Surveys g or r is saturated in Pan-STARRS1 and SDSS too: Gaia only ...
        elif not GAIA_FOR_SATURATED:
            have &= ~bright  # ... and the Gaia colour of such a star is not good enough (Delta E median 8, p90 12 on 100 saturated stars): hollow instead
        chosen = np.where((chosen < 0) & have, k, chosen)
    ok = chosen >= 0
    rgb = np.full((n, 3), 128, np.uint8)
    band_bits = np.zeros(n, np.int32)
    system = np.full(n, "", object)
    blue_ext = np.zeros(n, bool)
    corrected = np.zeros(n, bool)
    u = _sdss_u(df) if mode == "eye" else None
    for k, s in enumerate(PRIORITY):
        rows = np.flatnonzero(chosen == k)
        if not len(rows):
            continue
        names, mag, val = blocks[s]
        system[rows] = s
        if mode == "eye":
            uu = u
            if s == "ls" and extinction_corrected and u is not None:  # SDSS u has no MW_TRANSMISSION: an observed u next to corrected LS bands would bend the blue end (merge review of 2.65.0)
                uu = (u[0], u[1] & ~ls_corr.any(axis=1))
            xyz, has_u = _eye_xyz(s, names, mag, val, rows, uu)
            rgb[rows] = xyz_to_rgb8(xyz)
            used = val[rows]
            blue_ext[rows] = ~(has_u | (used[:, 0] if s == "sdss" else False))
            nb = len(names)
            band_bits[rows] = (used * (1 << np.arange(nb))).sum(axis=1) + (has_u.astype(np.int32) << nb)
        else:
            flux = {b: 10.0 ** (-0.4 * (mag[rows, names.index(b)] - 22.5)) for b in ("g", "r", "z")}  # nanomaggies
            plane = np.stack([flux["z"] * ENHANCED_SCALE["z"], flux["r"] * ENHANCED_SCALE["r"], flux["g"] * ENHANCED_SCALE["g"]], axis=1) + ENHANCED_M
            top = plane.max(axis=1, keepdims=True)
            rgb[rows] = np.rint(plane / top * 255.0).astype(np.uint8)  # colour-preserving: the ratio of the three planes; brightness dropped
            band_bits[rows] = sum(1 << names.index(b) for b in ("g", "r", "z"))
        if s == "ls" and extinction_corrected:
            used_idx = [names.index(b) for b in (("g", "r", "z") if mode == "enhanced" else names)]
            corrected[rows] = ls_corr[rows][:, [i for i in used_idx]].all(axis=1)
    cnt = {s: int((system == s).sum()) for s in PRIORITY}
    note = (
        f"Colours: Legacy Surveys {cnt['ls']}, Pan-STARRS1 {cnt['ps1']}, SDSS {cnt['sdss']}, Gaia {cnt['gaia']}; no colour (hollow, dashed) {int((~ok).sum())}."
        + (f" Blue end extrapolated for {int(blue_ext.sum())} objects without an SDSS u band." if mode == "eye" and blue_ext.any() else "")
        + (" Enhanced colours (Legacy Surveys g, r, z composite) are exaggerated." if mode == "enhanced" else " Brightness is ignored: only the colour is shown.")
        + (" Milky Way extinction removed where Legacy Surveys MW_TRANSMISSION exists." if extinction_corrected else " Observed colours (not corrected for dust or redshift).")
    )
    return Colours(rgb, ok, system, band_bits, blue_ext, corrected, mode, note)

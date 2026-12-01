"""Which redshifts count as spectroscopic (2.62.30; switch ``V2_SPEC_Z``, default = the behaviour before 2.62.30).

Three places use a redshift as a *spectroscopic* one:

* ``Preprocess/units.py``: ``std_z_spec`` (and ``std_z_spec_source``);
* ``Classifier/subclass.py``: ``spectroscopic_z`` (the "Spectroscopic z = ..." galaxy label, the QSO redshift class and
  the QSO luminosity);
* ``host_groups.py``: the host's redshift and the test that keeps a member of a large galaxy independent when "a
  spectroscopic redshift inconsistent with the host's" (|c dz| > 1500 km/s) says it is a background or foreground source.

2.62.29 (WORK_REPORT_2026-11-30_deps.md sec. 3) found that they read NED redshifts as spectroscopic unless the flag
contains ``PHOT`` or ``PZ``.  NED's flags are three letters plus a quality character (About NED, database guide;
benchmark/ned_pin_compare/ned_redshift_flags_about_ned.txt): "the technique (1 character) and method (2 characters) ...
and the quality (1 character)"; technique S = SPEC "a spectroscopic redshift measurement", **P = PHOT "a photometric
redshift estimate"**, M = MOD "a modelled value", L = MULT "determined using multiple techniques", I = INFD "an
inferred value", U = UNK "unknown or not clearly stated in the publication"; quality blank = "a secure value", ``?`` =
"an uncertain (questionable, tentative, noisy) value as indicated by the authors".  No flag ever contains ``PHOT``:
in the COSMOS practical field 740 of the 1,082 NED redshifts taken as ``std_z_spec`` were P (photometric).

The 2.62.30 survey of every such place found two more of the same kind:

* SDSS ``zwarning`` != 0 and DESI ``ZWARN`` != 0 redshifts enter ``std_z_spec`` and the host test unchecked, although
  the pipeline already treats such spectra as less reliable for their *class* (Stage 3, 03_extract_features.py:
  SDSS ZWARNING = 0 -> 1.0 else 0.5, Bolton et al. 2012, AJ 144, 144);
* ``host_groups`` takes SIMBAD ``rvz_redshift``, whose method (spectroscopic or photometric) the collector does not
  carry; ``subclass.spectroscopic_z`` has excluded it since it gave impossible luminosities in COSMOS.

``V2_SPEC_Z`` names the corrections to apply (comma-separated).  2.64.0: unset means ``DEFAULT`` = ``ned,warnings`` (the bundle
approved by the user on 2026-11-30; ``simbad`` stays out until SIMBAD's redshift quality can be checked, because dropping the
SIMBAD redshift removes evidence from the host test); ``legacy`` or an empty value is the behaviour before 2.64.0 (no correction):

* ``ned``: an NED redshift is spectroscopic only with technique S and a secure quality (no ``?``).  ``?`` is treated
  like a pipeline warning: the authors themselves call the value uncertain, and a warned SDSS/DESI redshift is not a
  secure one either (``warnings``).  P stays available as a photometric redshift (``ned_photometric``) but is never
  spectroscopic evidence.
* ``warnings``: SDSS redshifts need ``zwarning`` == 0 (Bolton et al. 2012: the ZWARNING bitmask flags a redshift the
  pipeline could not determine confidently), DESI redshifts ``ZWARN`` == 0.  DESI's own words (literature-excerpts.yml,
  .github/literature/spec_z_2026-11-30.json): "a value of ZWARN=0 indicates that there are no known problems with either
  the input spectroscopic data nor with the corresponding redshift fit" (DR1, arXiv:2503.14745), and "Most analyses
  should require ZWARN==0 to obtain good quality results, which implicitly include the requirement that DELTACHI2 > 9"
  (EDR, arXiv:2306.06308).  Purer samples use per-tracer cuts (DESI 2024 II, arXiv:2411.12020): BGS "ZWARN==0,
  Delta chi2 > 40", LRG Delta chi2 > 15, ELG "log10(S[OII]) + 0.2 log10(Delta chi2) > 0.9", QSO a Redrock, MgII or
  QuasarNET identification.  The collected DESI columns carry neither the target class bits nor the [OII] S/N, so no
  per-tracer cut can be applied; a single DELTACHI2 cut (the earlier draft took 25, which DR1 only quotes as "5 sigma
  better than the next best fit") would drop good high-z ELG redshifts whose [OII] doublet is the only feature
  (Raichoor et al. 2023) and is not a DESI recommendation.  ZWARN == 0 is.  LAMOST carries no per-redshift warning in
  the collected columns: unchanged.
* ``simbad``: host_groups no longer takes SIMBAD ``rvz_redshift`` (method unknown), as subclass already does not.
* ``secure``: all three.
"""

from __future__ import annotations

import math
import os

import numpy as np
import pandas as pd

ENV = "V2_SPEC_Z"
TOKENS = ("ned", "warnings", "simbad")
ALIASES = {"secure": TOKENS, "legacy": ()}
DEFAULT = "ned,warnings"  # 2.64.0: what an unset V2_SPEC_Z means
C_KMS = 299792.458


def options(raw: str | None = None) -> frozenset:
    """The corrections ``V2_SPEC_Z`` asks for (unset: ``DEFAULT``); an unknown token stops the run (a typo must not silently mean
    "none")."""
    if raw is None:
        raw = os.environ.get(ENV)
        raw = DEFAULT if raw is None else raw
    got = set()
    for t in (s.strip().lower() for s in str(raw).split(",")):
        if not t:
            continue
        if t in ALIASES:
            got.update(ALIASES[t])
        elif t in TOKENS:
            got.add(t)
        else:
            raise ValueError(f"{ENV}={raw!r}: unknown {t!r}; known: {list(TOKENS) + list(ALIASES)}")
    return frozenset(got)


def _flag(v) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return str(v).strip().upper()


def ned_spectroscopic(flag, opts=None) -> bool:
    """Is an NED redshift with this flag spectroscopic?  Legacy: unless the flag contains PHOT or PZ (never true for
    NED's flags).  ``ned``: technique S and no ``?``."""
    f = _flag(flag)
    if "ned" in (options() if opts is None else opts):
        return f[:1] == "S" and "?" not in f
    return "PHOT" not in f and "PZ" not in f


def ned_photometric(flag) -> bool:
    """Technique P: a photometric redshift estimate (About NED)."""
    return _flag(flag)[:1] == "P"


def ned_spectroscopic_mask(flags: pd.Series, opts=None) -> pd.Series:
    f = flags.map(_flag)
    if "ned" in (options() if opts is None else opts):
        return f.str[:1].eq("S") & ~f.str.contains("?", regex=False)
    return ~f.str.contains("PHOT|PZ", regex=True)


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def sdss_ok(zwarning, opts=None) -> bool:
    if "warnings" not in (options() if opts is None else opts):
        return True
    return _num(zwarning) == 0.0


def desi_ok(zwarn, opts=None) -> bool:
    if "warnings" not in (options() if opts is None else opts):
        return True
    return _num(zwarn) == 0.0


def survey_ok_masks(df: pd.DataFrame, opts=None) -> tuple[pd.Series, pd.Series]:
    """(SDSS ok, DESI ok) for every row of an integrated table (all True without ``warnings``)."""
    opts = options() if opts is None else opts
    if "warnings" not in opts:
        t = pd.Series(True, index=df.index)
        return t, t

    def col(name):
        return pd.to_numeric(df[name], errors="coerce") if name in df else pd.Series(np.nan, index=df.index)

    return col("sdss_dr18_spectroscopy__zwarning").eq(0), col("desi_dr1_spectroscopy__ZWARN").eq(0)


def row_spec_z(row, opts=None):
    """(z, source) of the first spectroscopic redshift of a row, in the order of ``units.std_z_spec`` (SDSS, DESI, LAMOST,
    then NED z or cz / c), under the corrections ``opts``; (None, None) when there is none."""
    opts = options() if opts is None else opts
    get = row.get
    z = _num(get("sdss_dr18_spectroscopy__z"))
    if z is not None and sdss_ok(get("sdss_dr18_spectroscopy__zwarning"), opts):
        return z, "SDSS"
    z = _num(get("desi_dr1_spectroscopy__z"))
    if z is not None and desi_ok(get("desi_dr1_spectroscopy__ZWARN"), opts):
        return z, "DESI"
    z = _num(get("lamost_dr_catalog__z"))
    if z is not None:
        return z, "LAMOST"
    z = _num(get("ned__Redshift"))
    if z is None:
        v = _num(get("ned__Velocity"))
        z = None if v is None else v / C_KMS
    if z is not None and ned_spectroscopic(get("ned__Redshift Flag"), opts):
        return z, "NED"
    return None, None

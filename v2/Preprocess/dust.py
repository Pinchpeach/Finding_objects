"""Galactic dust reddening at the cone centre: the switch ``V2_DUST`` (task "노", 2.62.32; off by default).

``V2_DUST`` is a comma list of

  irsa   the controller also asks the IRSA DUST service once per cone (``Get_data/irsa_dust.py``: SFD98 E(B-V) at the cone centre), Stage 2 stores the value as ``irsa_dust__ebv_sfd`` of
         every object and ``units.harmonize`` uses it as the LAST source of ``std_ebv``: the Legacy Surveys ``mw_transmission_g`` of the object, else the GALEX E(B-V) of the object, else this
         cone-centre value; the column ``std_ebv_source`` says which.  Without the switch nothing is requested and no column is added (the output is byte for byte the one of the version before).

The one reader of ``std_ebv`` in the classifier is ``Classifier/subclass._ebv`` (the colour correction of stars and ``_sfd_ebv_in_front``); a value the switch adds is read there.  Failure of the
request: no value (``std_ebv`` stays empty for the objects without Legacy Surveys / GALEX E(B-V); the |b| >= 10 deg guard of the giant-star colour route remains the fallback).

Low latitude: SFD98 is the whole dust column along the line of sight, so for nearby stars at low Galactic latitude (|b| < 10 deg especially) it over-corrects (task 노: in the plane field, E(B-V) 2.12, the 83 stars whose subclass rule changed all had (BP-RP)0 <= -0.27, bluer than normal stars, and for 51 % of the 68 stars with a Gaia GSP-Phot extinction the SFD value exceeded 1.5 x GSP-Phot). Until a low-latitude guard exists (next task, 모), use the switch for high-latitude fields only.
"""

from __future__ import annotations

import math
import os
from pathlib import Path

import pandas as pd

OPTIONS = ("irsa",)
COLUMN = "irsa_dust__ebv_sfd"


def options() -> frozenset:
    raw = os.environ.get("V2_DUST", "").strip()
    got = [t.strip() for t in raw.split(",") if t.strip()]
    bad = [t for t in got if t not in OPTIONS]
    if bad:
        raise ValueError(f"V2_DUST={raw!r}: unknown {bad}; known: {list(OPTIONS)}")
    return frozenset(got)


def irsa_on() -> bool:
    return "irsa" in options()


def cone_value(raw_dir) -> float:
    """``ebv_sfd`` of the ``irsa_dust_*.csv`` of the cone folder; NaN where there is none (the request failed, was skipped or is not yet made) or it holds no number."""
    for f in sorted(Path(raw_dir).glob("irsa_dust_*.csv")):
        try:
            v = pd.to_numeric(pd.read_csv(f)["ebv_sfd"], errors="coerce").dropna()
        except Exception:
            continue
        if len(v) and math.isfinite(float(v.iloc[0])) and float(v.iloc[0]) >= 0:
            return float(v.iloc[0])
    return float("nan")

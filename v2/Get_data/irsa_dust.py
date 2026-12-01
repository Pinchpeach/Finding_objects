"""Galactic dust reddening at the cone centre from the IRSA DUST service: one request per cone (task "노", 2.62.32; optional, ``V2_DUST=irsa``).

Not a detection catalogue and not in ``controller.COLLECTORS``: the controller asks for it only when the environment variable ``V2_DUST`` contains ``irsa`` (``Preprocess/dust.py``).
Stage 1 skips its file (``irsa_dust_*.csv``); Stage 2 reads the cone value (``Preprocess/dust.py``) and ``units.harmonize`` uses it as the last fallback of ``std_ebv``.

Service: https://irsa.ipac.caltech.edu/applications/DUST/ (``/cgi-bin/DUST/nph-dust``).  One request returns, for the reference pixel at the position and for a box of ``REG_SIZE_DEG`` (the service accepts 2.0-37.5 deg):
``refPixelValueSFD`` = E(B-V) of Schlegel, Finkbeiner & Davis (1998, ApJ 500, 525) at the pixel of the position (the quantity of the Legacy Surveys ``ebv`` / ``mw_transmission_*``
and of GALEX E(B-V); ``std_ebv`` is this quantity), ``refPixelValueSandF`` = the same map recalibrated by Schlafly & Finkbeiner (2011, ApJ 737, 103; about 0.86 x SFD; NOT used by the
pipeline: a column for information only), and the mean / standard deviation of SFD over the box.  Measured on 40 Legacy Surveys positions: median ``refPixelValueSFD`` / ``std_ebv`` of the
Legacy Surveys = 1.0007 (IQR 0.997-1.004, largest deviation 3.8 %), ``benchmark/giants/results_2026-11-30_dust/ls_ebv_vs_irsa_sfd.csv``.

The row sits at the QUERY centre.  ``CACHE_SAME_CENTRE``: ``archive_cache`` answers this collector only from a cached cone with the same centre (any radius: the value
is the one of that centre); an offset cone is asked again.  Without it, a cached 10' cone answered a 1' cone 8' away with its own centre's value, more than the 6.1' resolution
of the map (Codex review of 2.62.32).  A cone larger than the map resolution gets a CENTRE value, not an average.
"""

from __future__ import annotations

import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import requests

if str(Path(__file__).resolve().parent) not in sys.path:  # loaded by file path elsewhere
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from _catalog_utils import empty_frame, save_csv

save = save_csv  # collector API: save(df, path)

CATALOG = "IRSA DUST"
URL = "https://irsa.ipac.caltech.edu/cgi-bin/DUST/nph-dust"
REG_SIZE_DEG = 2.0  # the service's smallest box (2.0-37.5 deg, measured); the mean / std columns describe it, the reference-pixel value does not depend on it
BUDGET_S = 60.0  # two attempts of 25 s plus the 3-5 s pause of throttle.py before each request
CACHE_SAME_CENTRE = True  # a cache hit only from the same centre (see the module text); the row then sits at 0' from it, inside any radius
_NUM = re.compile(r"\s*([-+0-9.eE]+)\s*\(mag\)\s*")
FIELDS = {
    "ebv_sfd": "refPixelValueSFD",
    "ebv_sandf": "refPixelValueSandF",
    "ebv_sfd_mean": "meanValueSFD",
    "ebv_sfd_std": "stdSFD",
}


def parse(text: str) -> dict:
    """The E(B-V) statistics of an IRSA DUST answer (XML).  Raises ValueError for an error answer or one without the SFD reference value."""
    root = ET.fromstring(text)
    if root.attrib.get("status", "ok") != "ok":
        raise ValueError(f"IRSA DUST: status {root.attrib.get('status')!r}: {(root.findtext('message') or '').strip()[:160]}")
    for res in root.iter("result"):
        if "reddening" in (res.findtext("desc") or "").lower():
            stats = res.find("statistics")
            if stats is None:
                continue
            out = {}
            for col, tag in FIELDS.items():
                m = _NUM.fullmatch(stats.findtext(tag) or "")
                out[col] = float(m.group(1)) if m else float("nan")
            if out["ebv_sfd"] != out["ebv_sfd"]:  # NaN
                raise ValueError("IRSA DUST: no refPixelValueSFD in the E(B-V) result")
            return out
    raise ValueError("IRSA DUST: no E(B-V) result in the answer")


def fetch(ra: float, dec: float, radius_arcmin: float) -> pd.DataFrame:
    """One request at the cone centre; a one-row table.  A failure raises (the controller records it and remembers it, ``archive_cache.recent_failure``)."""
    params = {"locstr": f"{float(ra):.6f} {float(dec):.6f} equ j2000", "regSize": f"{REG_SIZE_DEG}"}
    last = None
    for attempt in range(2):
        try:
            r = requests.get(URL, params=params, timeout=25)  # through requests: throttle.py waits 3-5 s before it
            r.raise_for_status()
            vals = parse(r.text)
            break
        except (requests.RequestException, ValueError, ET.ParseError) as exc:
            last = exc
            time.sleep(2.0)
    else:
        raise RuntimeError(f"IRSA DUST failed twice: {last!r}")
    ident = f"IRSA-DUST {float(ra):.5f} {float(dec):+.5f}"
    df = empty_frame("ebv_sfd", "ebv_sandf", "ebv_sfd_mean", "ebv_sfd_std", "reg_size_deg", "cone_radius_arcmin")
    df.loc[0] = [CATALOG, ident, ident, float(ra), float(dec), vals["ebv_sfd"], vals["ebv_sandf"], vals["ebv_sfd_mean"], vals["ebv_sfd_std"], REG_SIZE_DEG, float(radius_arcmin)]
    return df

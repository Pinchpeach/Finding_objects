"""Offline self-check of the display code (2.65.0 merge review): what the packaged app needs to draw colours and line marks, without any network.

    FindingObjects --display-check OUT.json      # the frozen build
    python v2/app/qt_app.py --display-check OUT.json

Reads the line list the way the app does (``spectral_lines.load_lines``: a missing ``line_list.csv`` in the bundle raises here, as it did in the spectrum
panel before 2.65.0 was merged), marks the lines of a synthetic spectrum, and computes the apparent colours of a small fixed table
(``object_colour.apparent_colours``).  ``packaging/smoke_test.py`` compares the frozen result with the same function run from source.
"""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd

# A fixed table: Legacy Surveys (blue, solar-like and red stars), the same star with an SDSS u node, Pan-STARRS1 only, and a row with no usable pair.
ROWS = [
    {"std_mag__ls_g": 17.20, "std_mag__ls_r": 17.45, "std_mag__ls_i": 17.62, "std_mag__ls_z": 17.75},
    {"std_mag__ls_g": 18.00, "std_mag__ls_r": 17.55, "std_mag__ls_i": 17.38, "std_mag__ls_z": 17.30},
    {"std_mag__ls_g": 20.10, "std_mag__ls_r": 18.70, "std_mag__ls_i": 17.60, "std_mag__ls_z": 17.05},
    {"std_mag__ls_g": 18.00, "std_mag__ls_r": 17.55, "std_mag__ls_i": 17.38, "std_mag__ls_z": 17.30, "std_mag__sdss_u": 19.20, "std_magerr__sdss_u": 0.04},
    {"std_mag__ps1_g": 16.90, "std_mag__ps1_r": 16.40, "std_mag__ps1_i": 16.20, "std_mag__ps1_z": 16.10, "std_mag__ps1_y": 16.05},
    {"std_mag__ls_g": 23.5},
]


def frame() -> pd.DataFrame:
    rows = []
    for r in ROWS:
        d = dict(r)
        for sysname, bands in (("ls", "griz"), ("ps1", "grizy")):
            for b in bands:
                if f"std_mag__{sysname}_{b}" in d:
                    d.setdefault(f"std_magerr__{sysname}_{b}", 0.02)
        rows.append(d)
    return pd.DataFrame(rows).apply(pd.to_numeric)


def run() -> dict:
    import object_colour
    import spectral_lines

    lines = spectral_lines.load_lines()  # FileNotFoundError when the bundle lacks line_list.csv
    key = "\n".join(f"{n}|{v:.4f}" for n, v in zip(lines["name"], lines["vac_A"]))
    wave = np.linspace(3800.0, 9200.0, 1000)
    spec = SimpleNamespace(service="sdss", z=0.1, wave=wave)
    marks = spectral_lines.marks_for(pd.Series({"primary_class": "GALAXY"}), spec)
    col = object_colour.apparent_colours(frame())
    return {
        "line_list": str(spectral_lines.LINE_LIST),
        "n_lines": int(len(lines)),
        "lines_sha256": hashlib.sha256(key.encode()).hexdigest(),
        "n_marks_galaxy": len(marks),
        "rgb": col.rgb.astype(int).tolist(),
        "ok": [bool(x) for x in col.ok],
        "system": [str(x) for x in col.system],
        "bands": [col.bands(i) for i in range(len(col.ok))],
    }


def main(out_path: str) -> int:
    res = run()
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(f"display check: {res['n_lines']} lines, {res['n_marks_galaxy']} galaxy marks, {sum(res['ok'])}/{len(res['ok'])} colours")
    return 0

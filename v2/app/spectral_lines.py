"""Which spectral lines to mark on a spectrum, and how (2.65.0).  No Qt.  Display only.

``line_list.csv`` holds the lines (VACUUM wavelengths in Angstrom, element, ion, the classes they are drawn for, the source and how it was checked; see
``LITERATURE_DISPLAY.md``).  The positions are ``vac_A * (1 + z)`` of THAT spectrum (the survey's own redshift).

Honesty rule: a line is drawn solid, with its S/N, only when the survey's own catalogue fit of that line (SDSS ``line_*_flux`` / ``line_*_flux_err``, DESI FastSpecFit
``line_*_flux`` / ``line_*_flux_err``) has flux / error >= ``SNR_MEASURED`` (3).  Every other line is an "expected position" (dotted).  This app does not detect or
measure lines.  Only emission lines have catalogue fits, so absorption lines are always "expected".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

import app_paths


@dataclass(frozen=True)
class LineMark:
    """One line to mark on a spectrum (no Qt here: the packaged app's offline self-check, ``display_check``, reads the line list without a display;
    ``qt_spectrum`` re-exports this class)."""

    wave_rest: float  # vacuum Angstrom
    label: str  # "Hα", "[O III] 5007"
    element: str  # key of qt_spectrum.ELEMENT_COLOURS ("" = grey)
    status: str  # "measured" (catalogue fit, S/N >= 3) or "expected" (position only)
    snr: float | None = None
    group: str = ""


SNR_MEASURED = 3.0
# the frozen app bundles the v2 tree as data under <bundle>/v2 and the module sits elsewhere: resolve through app_paths (merge review of 2.65.0; the
# packaged app raised FileNotFoundError here and the spectrum never appeared)
LINE_LIST = app_paths.v2_root() / "app" / "line_list.csv"
# the columns of the catalogue fits per survey, {k} = fit_key of the line list
FIT_COLUMNS = {
    "sdss": ("sdss_dr18_spectroscopy__line_{k}_flux", "sdss_dr18_spectroscopy__line_{k}_flux_err"),
    "desi": ("desi_dr1_fastspecfit__line_{k}_flux", "desi_dr1_fastspecfit__line_{k}_flux_err"),
}


@lru_cache(maxsize=1)
def load_lines() -> pd.DataFrame:
    df = pd.read_csv(LINE_LIST, dtype={"fit_key": "string"})
    df["fit_key"] = df["fit_key"].fillna("")
    df["strong"] = df["strong"].astype(int)
    return df


def telluric_bands() -> list[tuple[float, float, str]]:
    """(low, high, label) of the telluric bands: the observed-frame wavelengths that are not to be interpreted (Buton et al. 2013 table 1)."""
    d = load_lines()
    out = []
    lo = d[d.kind == "tell_lo"].set_index("label")
    hi = d[d.kind == "tell_hi"].set_index("label")
    for label in lo.index:
        out.append((float(lo.loc[label, "vac_A"]), float(hi.loc[label, "vac_A"]), str(label)))
    return out


def catalogue_snr(row, service: str, fit_key: str) -> float | None:
    """flux / flux error of the survey's catalogue fit of one line, or None (no such fit, a missing value, a non-positive flux or error)."""
    if not fit_key or service not in FIT_COLUMNS:
        return None
    fc, ec = (c.format(k=fit_key) for c in FIT_COLUMNS[service])
    try:
        flux, err = float(row.get(fc)), float(row.get(ec))
    except (TypeError, ValueError, AttributeError):
        return None
    if not (math.isfinite(flux) and math.isfinite(err)) or flux <= 0 or err <= 0:
        return None
    return flux / err


def _star_letter(row) -> str:
    code = str(row.get("subclass_code", "") or "") if hasattr(row, "get") else ""
    parts = code.split(":")
    return parts[1] if len(parts) > 1 and parts[1] not in ("", "?") else ""


def lines_for_class(cls: str, star_letter: str = "") -> pd.DataFrame:
    """The lines of the list that are drawn for an object of class ``cls`` (STAR / GALAXY / QSO / other).  An object of unknown class gets the strong lines of every class."""
    d = load_lines()
    d = d[~d.kind.isin(["tell_lo", "tell_hi"])]
    member = d.classes.str.split(";")
    if cls in ("STAR", "GALAXY", "QSO"):
        d = d[member.apply(lambda m: cls in m)]
        if cls == "STAR":  # He I only for hot stars, TiO bands only for M dwarfs (and when the type is unknown)
            hot = star_letter in ("O", "B", "A", "")
            cool = star_letter in ("M", "")
            d = d[~(d.element == "He") | hot]
            d = d[~(d.element == "TiO") | cool]
        return d
    return d[d.strong == 1]


def marks_for(row, spectrum) -> list[LineMark]:
    """``LineMark`` list for ``spectrum`` of the object ``row``: positions from the spectrum's own redshift; measured (solid) or expected (dotted)."""
    if spectrum is None:
        return []
    cls = str(row.get("primary_class", "UNKNOWN")) if hasattr(row, "get") else "UNKNOWN"
    if spectrum.z is None and not (spectrum.service == "gaia_xp" and cls == "STAR"):
        return []  # no redshift, no lines.  The exception: a STAR's Gaia XP spectrum has none, but its lines sit at their rest wavelength: a radial velocity of 100 km/s moves a line
        # at 600 nm by 0.2 nm and the XP sampling is 2 nm.  Those lines are always "expected positions" (dotted), never detections (no catalogue fit exists for XP).
    out = []
    for r in lines_for_class(cls, _star_letter(row) if cls == "STAR" else "").itertuples():
        snr = catalogue_snr(row, spectrum.service, str(r.fit_key)) if r.kind in ("emission", "both") else None
        measured = snr is not None and snr >= SNR_MEASURED
        out.append(LineMark(float(r.vac_A), str(r.label), str(r.element), "measured" if measured else "expected", snr if measured else None, str(r.classes)))
    return out

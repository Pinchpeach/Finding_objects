"""Real spectra of an object, fetched on a click (2.65.0).  No Qt here: ``qt_spectrum.py`` draws and ``qt_app.py`` runs the fetch in a thread.

What is here (display only: nothing of the classification reads this module):

* ``refs_for_row(row)``: which spectra the results row says exist (SDSS, DESI, LAMOST by the identifiers the collectors stored; Gaia XP sampled
  spectra for G < 15 sources), in the order they are tried.
* ``Spectrum``: wavelength (observed, vacuum, Angstrom), flux (1e-17 erg s^-1 cm^-2 Angstrom^-1), ivar, a good-pixel mask, the redshift of THAT
  spectrum (the survey's own) and where it comes from.
* the cache (``$V2_CACHE_DIR/spectra/<service>/<key>.npz``, ``V2_CACHE=0`` switches it off: same rules as ``Get_data/archive_cache``) and the
  request pacing (one request per click, at least ``MIN_INTERVAL_S`` seconds between two requests to one service, ``TIMEOUT_S`` per request).
* ``fetch(ref)``: one request, cache first; every failure is a ``SpectrumError`` whose text is the reason shown in the panel.

The services and their formats are in ``LITERATURE_DISPLAY.md`` (read from the services' documentation and checked with real requests).
"""

from __future__ import annotations

import math
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

TIMEOUT_S = 30.0  # one request, connect + read
MIN_INTERVAL_S = 3.0  # between two requests to the same service (the collectors' courtesy: Get_data/throttle.py pauses 3-5 s)
G_XP_LIMIT = 15.0  # Gaia DR3 XP sampled spectra exist for G < 15 (De Angeli et al. 2023)
SERVICES = ("sdss", "desi", "lamost", "gaia_xp")
SERVICE_LABEL = {"sdss": "SDSS", "desi": "DESI DR1", "lamost": "LAMOST", "gaia_xp": "Gaia XP (sampled)"}


class SpectrumError(Exception):
    """The reason a spectrum could not be shown (the text goes to the panel)."""


@dataclass
class Spectrum:
    service: str
    key: str
    wave: np.ndarray  # observed, vacuum, Angstrom
    flux: np.ndarray  # 1e-17 erg s^-1 cm^-2 Angstrom^-1
    ivar: np.ndarray  # 1 / (1e-17 ...)^2; NaN when the service gives none
    good: np.ndarray  # False = masked pixel (not drawn)
    z: float | None = None  # redshift of this spectrum as the survey measured it
    z_source: str = ""
    note: str = ""  # one line for the panel (units, resolution, caveats)
    meta: dict = field(default_factory=dict)
    flux_unit: str = "flux (1e-17 erg s⁻¹ cm⁻² Å⁻¹)"  # y-axis label

    @property
    def wave_good(self) -> np.ndarray:
        return self.wave[self.good]


@dataclass(frozen=True)
class SpectrumRef:
    """One spectrum the row says exists: the service, a cache key and what the service needs to find it."""

    service: str
    key: str
    params: tuple  # sorted (name, value) pairs
    z: float | None = None
    z_source: str = ""
    label: str = ""

    def p(self) -> dict:
        return dict(self.params)


# ----------------------------------------------------------------------------------------------------------------- identifiers
def _get(row, *names):
    """First present, non-missing value among ``names`` of a row (dict / Series)."""
    for n in names:
        try:
            v = row.get(n) if hasattr(row, "get") else None
        except Exception:
            v = None
        if v is None:
            continue
        if isinstance(v, float) and math.isnan(v):
            continue
        if isinstance(v, str) and not v.strip():
            continue
        try:
            import pandas as pd

            if pd.isna(v):
                continue
        except (TypeError, ValueError):
            pass
        return v
    return None


def _int(v):
    try:
        f = float(v)
        return int(f) if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _float(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _exact_int(ids, row, *names):
    """An identifier as an int: the exact digits of ``ids`` (read from the CSV text) when there are, else the value of the row (float64: exact below 2^53 only)."""
    if ids:
        for n in names:
            if n in ids:
                try:
                    return int(ids[n])
                except ValueError:
                    pass
    return _int(_get(row, *names))


def refs_for_row(row, ids=None) -> list[SpectrumRef]:
    """The spectra a results row points to, in the order they are tried (SDSS, DESI, LAMOST, Gaia XP).  ``ids`` = ``ExactIds.at(position)``: the identifier columns as text
    (without it a DESI TargetID or SDSS specobjid read as float64 may be off in its last digits)."""
    refs: list[SpectrumRef] = []
    spec_id = _exact_int(ids, row, "sdss_dr18_spectroscopy__specobjid", "specobjid")
    plate = _int(_get(row, "sdss_dr18_spectroscopy__plate", "plate"))
    mjd = _int(_get(row, "sdss_dr18_spectroscopy__mjd", "mjd"))
    fiber = _int(_get(row, "sdss_dr18_spectroscopy__fiberid", "fiberid"))
    if spec_id is not None or None not in (plate, mjd, fiber):
        refs.append(
            SpectrumRef(
                "sdss",
                f"{plate}-{mjd}-{fiber}" if None not in (plate, mjd, fiber) else f"{spec_id}",
                tuple(sorted({"specobjid": spec_id, "plate": plate, "mjd": mjd, "fiberid": fiber}.items(), key=lambda t: t[0])),
                _float(_get(row, "sdss_dr18_spectroscopy__z", "z")),
                "SDSS pipeline",
                f"SDSS plate {plate} MJD {mjd} fibre {fiber}" if None not in (plate, mjd, fiber) else f"SDSS specobjid {spec_id}",
            )
        )
    tid = _exact_int(ids, row, "desi_dr1_spectroscopy__TargetID", "desi_dr1_fastspecfit__targetid", "TargetID", "targetid")
    if tid is not None:
        survey = str(_get(row, "desi_dr1_spectroscopy__Survey", "Survey") or "")
        prog = str(_get(row, "desi_dr1_spectroscopy__Prog", "Prog") or "")
        healpix = _int(_get(row, "desi_dr1_spectroscopy__Healpix", "Healpix"))
        refs.append(
            SpectrumRef(
                "desi",
                f"{tid}-{survey}-{prog}",
                tuple(sorted({"targetid": tid, "survey": survey, "program": prog, "healpix": healpix}.items(), key=lambda t: t[0])),
                _float(_get(row, "desi_dr1_spectroscopy__z", "desi_dr1_fastspecfit__z")),
                "DESI Redrock",
                f"DESI DR1 TargetID {tid}",
            )
        )
    obsid = _exact_int(ids, row, "lamost_dr_catalog__ObsID", "ObsID", "obsid")
    if obsid is not None:
        refs.append(
            SpectrumRef("lamost", f"{obsid}", (("obsid", obsid),), _float(_get(row, "lamost_dr_catalog__z")), "LAMOST pipeline", f"LAMOST ObsID {obsid}")
        )
    src = _exact_int(ids, row, "gaia_dr3__source_id", "source_id")
    g = _float(_get(row, "gaia_dr3__phot_g_mean_mag", "phot_g_mean_mag"))
    if src is not None and g is not None and g < G_XP_LIMIT:
        params = {"source_id": src, "g": g, "ra": _float(_get(row, "ra")), "dec": _float(_get(row, "dec"))}
        refs.append(SpectrumRef("gaia_xp", f"{src}", tuple(sorted(params.items(), key=lambda t: t[0])), None, "", f"Gaia DR3 {src} (G = {g:.2f})"))
    return refs


# ------------------------------------------------------------------------------------------------------------------------ cache
def cache_enabled() -> bool:
    """Same rule as ``Get_data/archive_cache.enabled`` (``V2_CACHE=0`` = no on-disk state)."""
    return os.environ.get("V2_CACHE", "1").strip() not in {"0", "false", "no", "off"}


def cache_root() -> Path:
    return Path(os.environ.get("V2_CACHE_DIR", Path.home() / ".cache" / "finding_objects" / "v2")) / "spectra"


def cache_path(service: str, key: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in key)
    return cache_root() / service / f"{safe}.npz"


def save_cache(sp: Spectrum) -> None:
    if not cache_enabled():
        return
    path = cache_path(sp.service, sp.key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(
        tmp,
        wave=sp.wave,
        flux=sp.flux,
        ivar=sp.ivar,
        good=sp.good,
        z=np.nan if sp.z is None else sp.z,
        z_source=sp.z_source,
        note=sp.note,
        meta=repr(sorted(sp.meta.items())),
        flux_unit=sp.flux_unit,
    )
    os.replace(tmp, path)  # a half-written file is never read


def load_cache(service: str, key: str) -> Spectrum | None:
    if not cache_enabled():
        return None
    path = cache_path(service, key)
    if not path.exists():
        return None
    try:
        with np.load(path, allow_pickle=False) as d:
            z = float(d["z"])
            return Spectrum(
                service,
                key,
                d["wave"],
                d["flux"],
                d["ivar"],
                d["good"].astype(bool),
                None if not math.isfinite(z) else z,
                str(d["z_source"]),
                str(d["note"]),
                {},
                str(d["flux_unit"]) if "flux_unit" in d.files else Spectrum.__dataclass_fields__["flux_unit"].default,
            )
    except Exception:  # a damaged file is a miss, not an error
        return None


# ------------------------------------------------------------------------------------------------------------------------ pacing
class Pacer:
    """At most one request in flight per service and ``min_interval`` seconds between two requests to one service (thread safe)."""

    def __init__(self, min_interval: float = MIN_INTERVAL_S, clock=time.monotonic, sleep=time.sleep):
        self.min_interval = min_interval
        self._clock, self._sleep = clock, sleep
        self._last: dict[str, float] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def lock(self, service: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(service, threading.Lock())

    def wait(self, service: str) -> float:
        """Sleep until ``service`` may be asked again; returns the seconds slept.  Call with ``lock(service)`` held."""
        last = self._last.get(service)
        slept = 0.0
        if last is not None:
            slept = max(0.0, self.min_interval - (self._clock() - last))
            if slept > 0:
                self._sleep(slept)
        return slept

    def done(self, service: str) -> None:
        self._last[service] = self._clock()


PACER = Pacer()


# -------------------------------------------------------------------------------------------------------------------- exact identifiers
# The results table is read by pandas, which turns an integer column with missing values into float64: a DESI TargetID (about 4e16) or an SDSS specobjid (3e18) loses its
# last digits.  The CSV text has them (DESI, SDSS); the Gaia source_id in the stored results is already rounded to a float64 (every id >= 2^59 in the reference results is a multiple of 128), so
# the Gaia route asks for an id WINDOW and tells the star by its position and magnitude.
ID_COLUMNS = (
    "desi_dr1_spectroscopy__TargetID",
    "desi_dr1_fastspecfit__targetid",
    "TargetID",
    "targetid",
    "sdss_dr18_spectroscopy__specobjid",
    "specobjid",
    "gaia_dr3__source_id",
    "source_id",
    "lamost_dr_catalog__ObsID",
    "ObsID",
)


class ExactIds:
    """The identifier columns of one results CSV as text, read once and only when a spectrum is asked for (``usecols``; nothing is read until ``at`` is called)."""

    def __init__(self, path):
        self.path = Path(path)
        self._df = None

    def _load(self):
        if self._df is None:
            import pandas as pd

            self._df = pd.read_csv(self.path, dtype=str, usecols=lambda c: c in ID_COLUMNS, low_memory=False)
        return self._df

    def at(self, position: int) -> dict:
        """{column: digits} of the row at ``position`` (0-based, file order); empty when the file has none of the columns or cannot be read."""
        try:
            df = self._load()
            if not len(df.columns) or not 0 <= position < len(df):
                return {}
            r = df.iloc[position]
            return {c: str(v).strip() for c, v in r.items() if isinstance(v, str) and v.strip().isdigit()}
        except Exception:
            return {}


# ---------------------------------------------------------------------------------------------------------------------------- HTTP
UA = "FindingObjects-desktop-app (spectrum viewer; one request per click)"
SPARCL = "https://astrosparcl.datalab.noirlab.edu/api"
SDSS_SAS = "https://data.sdss.org/sas/dr17/sdss/spectro/redux"
LAMOST_FITS = "https://dr5.lamost.org/spectrum/fits"
GAIA_XP_TAP = "https://gaia.ari.uni-heidelberg.de/tap/sync"  # ARI Heidelberg (Gaia data centre) mirror of the Gaia archive; the ESA archive was under maintenance on 2026-12-01
XP_WAVE_NM = 336.0 + 2.0 * np.arange(343)  # sampled XP spectra: 336-1020 nm in 2 nm steps (Montegriffo et al. 2023; the grid is in the data model)
W_M2_NM_TO_1E17_CGS_A = 1e19  # 1 W m^-2 nm^-1 = 100 erg s^-1 cm^-2 A^-1 = 1e19 x 1e-17 erg s^-1 cm^-2 A^-1


def _session():
    import requests

    s = requests.Session()
    s.headers["User-Agent"] = UA
    return s


def _call(session, service: str, method: str, url: str, pacer: "Pacer", **kw):
    """One request to ``service``, at most one in flight per service and ``MIN_INTERVAL_S`` after the previous one; every failure is a ``SpectrumError`` with the reason."""
    import requests

    with pacer.lock(service):
        pacer.wait(service)
        try:
            r = session.request(method, url, timeout=TIMEOUT_S, **kw)
        except requests.Timeout:
            raise SpectrumError(f"{SERVICE_LABEL.get(service, service)} did not answer within {TIMEOUT_S:.0f} s") from None
        except requests.RequestException as exc:
            raise SpectrumError(f"{SERVICE_LABEL.get(service, service)} could not be reached ({type(exc).__name__})") from None
        finally:
            pacer.done(service)
    if r.status_code == 429:
        raise SpectrumError(f"{SERVICE_LABEL.get(service, service)} is limiting requests (HTTP 429): try again in a few minutes")
    if r.status_code == 404:
        raise SpectrumError(f"{SERVICE_LABEL.get(service, service)} has no such spectrum (HTTP 404)")
    if r.status_code >= 400:
        raise SpectrumError(f"{SERVICE_LABEL.get(service, service)} answered HTTP {r.status_code}")
    return r


def _spectrum(service, key, wave, flux, ivar, good, z, z_source, note, flux_unit=None, meta=None) -> Spectrum:
    wave, flux, ivar = (np.asarray(a, float) for a in (wave, flux, ivar))
    good = np.asarray(good, bool) & np.isfinite(wave) & np.isfinite(flux)
    sp = Spectrum(service, key, wave, flux, ivar, good, z, z_source, note, meta or {})
    if flux_unit:
        sp.flux_unit = flux_unit
    if not good.any():
        raise SpectrumError("the spectrum has no usable pixels")
    return sp


# ------------------------------------------------------------------------------------------------------------------------- parsers
def sdss_run2d_candidates(specobjid: int | None, plate: int | None) -> list[str]:
    """The ``RUN2D`` folders of the SDSS spectra on the SAS, most likely first.  A specobjid carries the run2d in bits 10-23 (26 for SDSS-I/II; 1302 for v5_13_2 = BOSS/eBOSS); the
    spectra of plates >= 3510 are BOSS/eBOSS."""
    out: list[str] = []
    if specobjid:
        code = (int(specobjid) >> 10) & 0x3FFF
        if 0 < code < 200:
            out.append(str(code))
        elif code >= 200:
            out.append(f"v5_{code // 100}_{code % 100}")
    for c in (["v5_13_2", "26"] if plate is not None and plate >= 3510 else ["26", "v5_13_2"]):
        if c not in out:
            out.append(c)
    return out


def parse_sdss_fits(blob: bytes, key: str) -> Spectrum:
    """SDSS DR17 'lite' spectrum (HDU 1 COADD: flux, loglam, ivar, and_mask; HDU 2 the object row with Z).  Vacuum, heliocentric; flux in 1e-17 erg s^-1 cm^-2 A^-1."""
    import io

    from astropy.io import fits

    with fits.open(io.BytesIO(blob)) as h:
        d = h["COADD"].data if "COADD" in [x.name for x in h] else h[1].data
        cols = {c.lower(): c for c in d.columns.names}
        wave = 10.0 ** np.asarray(d[cols["loglam"]], float)
        flux, ivar = np.asarray(d[cols["flux"]], float), np.asarray(d[cols["ivar"]], float)
        mask = np.asarray(d[cols["and_mask"]])
        z = None
        for x in h[2:]:
            names = {c.lower(): c for c in getattr(x, "columns", None).names} if getattr(x, "columns", None) is not None else {}
            if "z" in names and len(x.data):
                z = float(x.data[names["z"]][0])
                break
    return _spectrum("sdss", key, wave, flux, ivar, (ivar > 0) & (mask == 0), z, "SDSS pipeline", "SDSS DR17 spectrum; vacuum, heliocentric; pixels with ivar = 0 or an and_mask bit are not drawn")


def parse_lamost_fits(blob: bytes, key: str) -> Spectrum:
    """LAMOST DR5 spectrum: one primary HDU float32 (5, N) = flux, inverse variance, wavelength, and_mask, or_mask; vacuum (header VACUUM = T); the flux is relative."""
    import gzip
    import io

    from astropy.io import fits

    if blob[:2] == b"\x1f\x8b":
        blob = gzip.decompress(blob)
    with fits.open(io.BytesIO(blob)) as h:
        d = np.asarray(h[0].data, float)
        hdr = h[0].header
        z = hdr.get("Z")
    if d.ndim != 2 or d.shape[0] < 5:
        raise SpectrumError("unexpected LAMOST file layout")
    flux, ivar, wave, amask = d[0], d[1], d[2], d[3]
    return _spectrum(
        "lamost", key, wave, flux, ivar, (ivar > 0) & (amask == 0), None if z is None else float(z), "LAMOST pipeline",
        "LAMOST DR5 spectrum; vacuum, heliocentric; the flux is relative (not on an absolute scale)", flux_unit="relative flux",
    )


def parse_desi_records(records: list[dict], ref: "SpectrumRef") -> Spectrum:
    """The DESI DR1 healpix-coadd record of a SPARCL answer (B, R, Z arms joined; 0 = good mask).  A TargetID is not unique over survey and program: the record of the row's survey /
    program / healpix is taken, else the primary one."""
    if not records:
        raise SpectrumError("DESI DR1 has no spectrum for this TargetID")
    p = ref.p()
    pick = None
    for r in records:
        if p.get("survey") and p.get("program") and str(r.get("survey")) == p["survey"] and str(r.get("program")) == p["program"] and (p.get("healpix") in (None, r.get("healpix"))):
            pick = r
            break
    if pick is None:
        pick = next((r for r in records if r.get("specprimary")), records[0])
    flux, ivar, mask = (np.asarray(pick[k], float) for k in ("flux", "ivar", "mask"))
    z = pick.get("redshift")
    return _spectrum(
        "desi", ref.key, pick["wavelength"], flux, ivar, (mask == 0) & (ivar > 0), None if z is None else float(z), "DESI Redrock",
        f"DESI DR1 {pick.get('survey', '')}/{pick.get('program', '')} healpix {pick.get('healpix', '')} ({pick.get('spectype', '')}); vacuum; masked pixels are not drawn",
    )


def parse_gaia_xp_csv(text: str, ref: "SpectrumRef") -> Spectrum:
    """ARI TAP answer (source_id, phot_g_mean_mag, ra, dec, flux, flux_error; the arrays in {...}).  The star is the one of the id window nearest to the row's magnitude / position."""
    import csv
    import io

    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise SpectrumError("no Gaia XP sampled spectrum in the id window (the source has none, or its stored id is too rounded)")
    p = ref.p()
    want_g, ra0, dec0 = p.get("g"), p.get("ra"), p.get("dec")

    def score(r):
        s = 0.0
        if want_g is not None:
            s += abs(float(r["phot_g_mean_mag"]) - want_g)
        if ra0 is not None and dec0 is not None:
            s += 3600.0 * math.hypot((float(r["ra"]) - ra0) * math.cos(math.radians(dec0)), float(r["dec"]) - dec0)
        return s

    r = min(rows, key=score)
    if score(r) > 3.0:  # more than a few arcsec / mag away: not the same star
        raise SpectrumError("the Gaia source found for this id window does not match the object's position and magnitude")
    flux = np.array([float(x) for x in r["flux"].strip("{}").split(",")]) * W_M2_NM_TO_1E17_CGS_A
    err = np.array([float(x) for x in r["flux_error"].strip("{}").split(",")]) * W_M2_NM_TO_1E17_CGS_A
    if len(flux) != len(XP_WAVE_NM):
        raise SpectrumError("unexpected Gaia XP sampling")
    ivar = np.where(err > 0, 1.0 / np.where(err > 0, err, 1.0) ** 2, 0.0)
    return _spectrum(
        "gaia_xp", ref.key, XP_WAVE_NM * 10.0, flux, ivar, np.isfinite(flux) & (err > 0), None, "",
        f"Gaia DR3 {int(r['source_id'])}: sampled XP spectrum (a smoothed reconstruction of the BP/RP spectrum, low resolution; wiggles are possible); no redshift, lines are positions only",
    )


# --------------------------------------------------------------------------------------------------------------------------- fetch
def fetch(ref: SpectrumRef, session=None, pacer: "Pacer | None" = None, use_cache: bool = True) -> Spectrum:
    """The spectrum of ``ref``: from the cache, else one request (SDSS: the SAS file, plus one more only if its folder guess was wrong; DESI: SPARCL find + retrieve, two requests of
    one service).  Raises ``SpectrumError`` with the reason."""
    if use_cache:
        hit = load_cache(ref.service, ref.key)
        if hit is not None:
            hit.note = (hit.note + " · from the local cache").strip(" ·")
            return hit
    pacer = pacer or PACER
    session = session or _session()
    sp = {"sdss": _fetch_sdss, "desi": _fetch_desi, "lamost": _fetch_lamost, "gaia_xp": _fetch_gaia}[ref.service](ref, session, pacer)
    save_cache(sp)
    return sp


def _fetch_sdss(ref, session, pacer) -> Spectrum:
    p = ref.p()
    plate, mjd, fiber = p.get("plate"), p.get("mjd"), p.get("fiberid")
    if None in (plate, mjd, fiber):
        raise SpectrumError("the row has no SDSS plate / MJD / fibre")
    last = None
    for run2d in sdss_run2d_candidates(p.get("specobjid"), plate):
        url = f"{SDSS_SAS}/{run2d}/spectra/lite/{plate:04d}/spec-{plate:04d}-{mjd}-{fiber:04d}.fits"
        try:
            r = _call(session, "sdss", "GET", url, pacer)
        except SpectrumError as exc:
            last = exc
            if "HTTP 404" in str(exc):
                continue  # a wrong folder guess: the next one
            raise
        return parse_sdss_fits(r.content, ref.key)
    raise last or SpectrumError("SDSS has no such spectrum")


def _fetch_desi(ref, session, pacer) -> Spectrum:
    tid = ref.p().get("targetid")
    r = _call(session, "desi", "POST", f"{SPARCL}/find/?limit=50", pacer, json={"outfields": ["sparcl_id", "specid"], "search": [["specid", int(tid)], ["data_release", "DESI-DR1"]]})
    found = r.json()
    ids = [x["sparcl_id"] for x in found[1:] if isinstance(x, dict) and "sparcl_id" in x]
    if not ids:
        raise SpectrumError("DESI DR1 (SPARCL) has no spectrum for this TargetID")
    inc = "sparcl_id,specid,flux,ivar,mask,wavelength,redshift,survey,program,healpix,spectype,specprimary"
    r = _call(session, "desi", "POST", f"{SPARCL}/spectras/?include={inc}&format=json&dataset_list=DESI-DR1&units=False", pacer, json=ids)
    out = r.json()
    return parse_desi_records([x for x in out[1:] if isinstance(x, dict)], ref)


def _fetch_lamost(ref, session, pacer) -> Spectrum:
    r = _call(session, "lamost", "GET", f"{LAMOST_FITS}/{int(ref.p()['obsid'])}", pacer)
    return parse_lamost_fits(r.content, ref.key)


def _fetch_gaia(ref, session, pacer) -> Spectrum:
    sid = int(ref.p()["source_id"])
    win = 1024  # float64 rounding of an id of up to 7e18 is at most 512
    q = (
        "SELECT s.source_id, s.phot_g_mean_mag, s.ra, s.dec, x.flux, x.flux_error FROM gaiadr3.xp_sampled_mean_spectrum AS x "
        f"JOIN gaiadr3.gaia_source AS s USING (source_id) WHERE s.source_id BETWEEN {sid - win} AND {sid + win}"
    )
    r = _call(session, "gaia_xp", "POST", GAIA_XP_TAP, pacer, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": q})
    return parse_gaia_xp_csv(r.text, ref)

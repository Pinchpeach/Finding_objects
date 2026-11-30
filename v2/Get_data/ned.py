"""NED cone-search collector. Extragalactic reference metadata."""

from pathlib import Path
import time
import pandas as pd

import sys

if str(Path(__file__).resolve().parent) not in sys.path:  # loaded by file path elsewhere
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import throttle  # noqa: E402

throttle.install()  # 3-5 s before every archive request (2.33.0)

CATALOG = "NED"


def _fixed_point(value, digits: int) -> str:
    """A coordinate sent to NED in fixed-point notation, its unit letter kept: ``4.8e-07d`` -> ``0.00000048d``, ``4.847e-07`` -> ``0.00000048``."""
    text = str(value).strip()
    unit = text[-1] if text[-1:] in ("h", "d") else ""
    return f"{float(text[:-1] if unit else text):.{digits}f}{unit}"


def _ned():
    """astroquery's NED client with the cone centre sent in fixed-point notation.

    astroquery sends ``lon`` (FK5 RA, decimal hours) and ``lat`` (degrees) as
    plain floats, and the ICRS->FK5 rotation leaves ~5e-7 where the input is 0,
    so the request carried e.g. ``lat=4.847e-07``.  NED reads such a value
    without its exponent: the RA 20, Dec 0 field came back from Dec +4.85
    (247 NED objects 4.8 deg away, all left unclassified; 2.33.0).  An RA near 0
    is misread the same way.  1e-9 h and 1e-8 deg are below 0.1 mas.

    astroquery 0.4.12 (NED N36.1 API, ``NED::API/ConeSearchByPosition``) sends ``LON`` / ``LAT`` with a unit
    letter (``1.33333376h``, ``4.8e-07d``): ``str(round(x, 8))`` still writes a small value with an exponent,
    so the same rule applies to those names, the unit letter kept (2.62.27).
    """
    from astroquery.ipac.ned.core import NedClass

    class FixedPointNed(NedClass):
        def _request(self, method, url, params=None, **kwargs):
            if params:
                for lon, lat in (("lon", "lat"), ("LON", "LAT")):
                    if lon in params and lat in params:
                        params = {**params, lon: _fixed_point(params[lon], 9), lat: _fixed_point(params[lat], 8)}
            return super()._request(method, url, params=params, **kwargs)

    return FixedPointNed()


# NED N36.1 API (astroquery >= 0.4.12, NED::API/ConeSearchByPosition) -> the legacy cone-search column names that the rest of v2 reads
# (ned__Type, ned__Redshift, ned__Redshift Flag, ned__Velocity, ned__References, ned__DEC; Preprocess/units.py, 03_extract_features.py,
# Classifier/literature.py, subclass.py, host_groups.py).  The mapping is simultaneous: the new count column "Redshift" (number of
# redshift data points, n_zdf) becomes "Redshift Points" while the value "Redshift (z)" becomes "Redshift".  Read from the VOTable of
# astroquery 0.4.12's test data (query_near_position.xml, field names) and the probe v2_ned_api_probe.yml (2.62.28).
N36_TO_LEGACY = {"Dec": "DEC", "Redshift (z)": "Redshift", "cz": "Velocity", "z flag": "Redshift Flag", "Phys Type": "Type",
                 "Reference": "References", "Note": "Notes", "Photometry": "Photometry Points", "Position": "Positions",
                 "Redshift": "Redshift Points", "Diameter": "Diameter Points"}  # fmt: skip


def legacy_columns(df: pd.DataFrame) -> pd.DataFrame:
    """A cone-search table of the NED N36.1 API with the legacy column names (a legacy table is returned as it is)."""
    if "DEC" in df.columns or "Dec" not in df.columns:
        return df
    return df.rename(columns=N36_TO_LEGACY)


def fetch(ra: float, dec: float, radius_arcmin: float) -> pd.DataFrame:
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    Ned = _ned()
    center = SkyCoord(ra * u.deg, dec * u.deg)
    attempts = 2  # each attempt already has astroquery's 60 s read timeout
    for attempt in range(attempts):
        try:
            t = Ned.query_region(center, radius=radius_arcmin * u.arcmin)
            if t is None:
                return pd.DataFrame(columns=["catalog", "catalog_object_id", "object_name", "ra", "dec"])
            df = legacy_columns(t.to_pandas())
            n = "Object Name"
            df.insert(0, "catalog", CATALOG)
            df.insert(1, "catalog_object_id", df[n].astype("string"))
            df.insert(2, "object_name", df[n].astype("string"))
            df.insert(3, "ra", pd.to_numeric(df["RA"], errors="coerce"))
            df.insert(4, "dec", pd.to_numeric(df["DEC"], errors="coerce"))
            return df.drop_duplicates("catalog_object_id", keep="last").reset_index(drop=True)
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(2**attempt)


def save(df, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.drop_duplicates("catalog_object_id", keep="last").to_csv(path, index=False)

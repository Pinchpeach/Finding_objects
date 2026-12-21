#!/usr/bin/env python3
"""Stage 2: build one-row-per-object records from Stage-1 associations."""

from __future__ import annotations
import argparse, math, os, re
from pathlib import Path
import numpy as np
import pandas as pd
import importlib.util as _tio_u

_tio_s = _tio_u.spec_from_file_location(
    "v2_table_io", Path(__file__).resolve().parents[1] / "Preprocess" / "table_io.py"
)
TABLE_IO = _tio_u.module_from_spec(_tio_s)
_tio_s.loader.exec_module(TABLE_IO)


def prefix(catalog):
    s = re.sub(r"[^a-z0-9]+", "_", str(catalog).lower()).strip("_")
    return s[:32] or "catalog"


def elliptical_radius(ra, dec, ra0, dec0, d26_arcmin, pa_deg=None, ba=None):
    """Distance from a galaxy centre in units of its D26 semi-major axis.

    PA is measured from North through East (SGA-2020 convention); a missing
    PA or axis ratio falls back to a circle.
    """
    dx = ((ra - ra0 + 180.0) % 360.0 - 180.0) * math.cos(math.radians(dec0)) * 60.0  # arcmin, East
    dy = (dec - dec0) * 60.0  # arcmin, North
    a = d26_arcmin / 2.0
    if a <= 0:
        return float("inf")
    if pa_deg is None or ba is None or not (0 < ba <= 1):
        return math.hypot(dx, dy) / a
    t = math.radians(pa_deg)
    major = dx * math.sin(t) + dy * math.cos(t)
    minor = dx * math.cos(t) - dy * math.sin(t)
    return math.hypot(major / a, minor / (a * ba))


def _num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _units():
    import importlib.util

    spec = importlib.util.spec_from_file_location("v2_preprocess_units", Path(__file__).resolve().parent / "units.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _dust():
    import importlib.util

    spec = importlib.util.spec_from_file_location("v2_preprocess_dust", Path(__file__).resolve().parent / "dust.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# WISE at the optical position (experiment, opt-in V2_WISE_FROM_LS=1).
# AllWISE profile-fit photometry blends sources within its 6" PSF, and the
# AllWISE row can be associated with the wrong optical neighbour (2.48.0:
# 46 % of AllWISE rows moved by 2' still found a partner).  Legacy Surveys
# DR10 measures unWISE W1/W2 by forced photometry at the optical position
# with the optical model as the profile, which deblends neighbours (Lang,
# Hogg & Schlegel 2016, AJ 151, 36; Dey et al. 2019, AJ 157, 168).  Where an
# object holds both rows, its W1/W2 (Vega: AB - 2.699 / 3.339, Jarrett et
# al. 2011) and S/N come from the forced photometry; the AllWISE values stay
# under *_catalog.
_WISE_FROM_LS = os.environ.get("V2_WISE_FROM_LS", "0") == "1"
_LS = "desi_legacy_surveys_dr10__"
_WISE_AB_VEGA = {"1": 2.699, "2": 3.339}


def ls_forced_wise(rec):
    if "allwise__W1mag" not in rec or f"{_LS}flux_w1" not in rec:
        return
    done = False
    for b in ("1", "2"):
        f, iv = _float(rec.get(f"{_LS}flux_w{b}")), _float(rec.get(f"{_LS}flux_ivar_w{b}"))
        if not (f == f and iv == iv) or f <= 0 or iv <= 0:
            continue
        for k in (f"W{b}mag", f"e_W{b}mag", f"snr{b}"):
            rec[f"allwise__{k}_catalog"] = rec.get(f"allwise__{k}")
        snr = f * math.sqrt(iv)
        rec[f"allwise__W{b}mag"] = 22.5 - 2.5 * math.log10(f) - _WISE_AB_VEGA[b]
        rec[f"allwise__e_W{b}mag"] = 1.0857 / snr
        rec[f"allwise__snr{b}"] = snr
        done = True
    if done:
        rec["wise_photometry_source"] = "LS_FORCED_UNWISE"


def flag_large_galaxy_hosts(rows):
    """Mark objects inside an SGA-2020 D26 ellipse that are not that galaxy."""
    hosts = [
        (
            r["object_id"],
            r["ra"],
            r["dec"],
            _num(r.get("sga_d26_arcmin")),
            _num(r.get("sga_pa_deg")),
            _num(r.get("sga_ba")),
            r.get("sga_2020__catalog_object_id"),
        )
        for r in rows
        if "SGA-2020" in str(r.get("catalogs", "")).split("|")
    ]
    for r in rows:
        best = (None, None)
        for oid, ra0, dec0, d26, pa, ba, name in hosts:
            if oid == r["object_id"] or d26 is None or _num(r["ra"]) is None:
                continue
            q = elliptical_radius(float(r["ra"]), float(r["dec"]), float(ra0), float(dec0), d26, pa, ba)
            if best[1] is None or q < best[1]:
                best = (name, q)
        r["host_large_galaxy"], r["host_elliptical_radius"] = best


# Raw fields that two or more collectors write under the same name (2.61.4).  Every raw field is kept under its catalogue's
# namespace (``<catalog>__<field>``).  The bare name used to be "the first valid value of any catalogue", so a bare ``type`` was
# the Legacy Surveys or the SDSS value, a bare ``pmra`` Gaia's or SIMBAD's, ``RAJ2000`` that of any of 7 catalogues: which one
# depended on the row order of the group, and nothing could tell a reader where a value came from.  The bare columns of these
# names are therefore not written; every reader takes the namespaced column of the catalogue it is about
# (WORK_REPORT_2026-11-27c.md, benchmark/shared_columns/shared_columns.csv).  Names that exist in one catalogue only
# (``W1mag``, ``iMeanPSFMag`` ...) keep their bare convenience column.  ``V2_KEEP_SHARED_BARE=1`` writes the old columns again.
SHARED_FIELDS = frozenset(
    (
        'B_MJD', 'DCMaj', 'DCMin', 'DCPA', 'DEICRS', 'DEJ2000', 'DE_ICRS', 'Field', 'Fpeak', 'Fr', 'GLAT', 'GLON',
        'Hmag', 'ID', 'Islrms', 'Jmag', 'Kmag', 'MJD', 'Maj', 'Min', 'Mosaic', 'Name', 'Nd', 'Nr', 'Obs', 'PA',
        'RAICRS', 'RAJ2000', 'RA_ICRS', 'SCode', 'Source', 'Speak', 'Type', '_DEJ2000', '_RAJ2000', '_r', 'b_MJD',
        'ePos', 'e_DCMaj', 'e_DCMin', 'e_DCPA', 'e_DEJ2000', 'e_Hmag', 'e_Jmag', 'e_Kmag', 'e_Maj', 'e_Min', 'e_PA',
        'e_RAJ2000', 'e_Speak', 'e_z', 'entity_kind', 'fPA', 'line_ha_ew', 'line_ha_ew_err', 'line_ha_flux',
        'line_ha_flux_err', 'line_hb_flux', 'line_hb_flux_err', 'line_nii6584_ew', 'line_nii6584_flux',
        'line_nii6584_flux_err', 'line_oiii5007_flux', 'line_oiii5007_flux_err', 'line_source', 'mjd', 'objID',
        'objid', 'pmDE', 'pmRA', 'pmdec', 'pmra', 'poserr_arcsec', 'psf_fwhm_arcsec', 'query_radius_arcmin', 'r1',
        'recno', 'ref_epoch', 'type', 'z',
    )
)
KEEP_SHARED_BARE = os.environ.get("V2_KEEP_SHARED_BARE", "0") == "1"


def shared_fields(assoc, raw_dir):
    """SHARED_FIELDS plus every field name that the raw files of two different catalogues of this run have in common (a new
    collector that reuses a name is caught the first time it runs)."""
    seen = {}
    for fn, cat in assoc[["input_file", "catalog"]].drop_duplicates().itertuples(index=False):
        try:
            cols = pd.read_csv(Path(raw_dir) / fn, nrows=0).columns
        except (OSError, ValueError):
            continue
        for c in cols:
            seen.setdefault(c, set()).add(str(cat))
    return SHARED_FIELDS | {c for c, cats in seen.items() if len(cats) >= 2}


def _float(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return x


def _first_valid_value(values):
    for v in values:
        if not pd.isna(v):
            return v
    return pd.NA


def run(associations, raw_dir, out):
    assoc = pd.read_csv(associations, dtype={"catalog_object_id": "string"}, low_memory=False)
    shared = set() if KEEP_SHARED_BARE else shared_fields(assoc, raw_dir)
    # Plain dict records: per-row pandas Series construction dominated runtime.
    raw_cache = {}
    groups = {}
    for a in assoc.to_dict("records"):
        groups.setdefault(a["object_id"], []).append(a)
    rows = []
    for oid, g in groups.items():
        # An object can hold several rows of one annotation catalogue (2.47.0,
        # e.g. NED entries of one star under its 2MASS and WISE names).  The
        # row read last is the one whose fields are kept: a row with a physical
        # type (a galaxy, a carbon star) before band-only detections
        # (association_model.BAND_ONLY_TYPES), then the most confident.
        first = {}
        for i, a in enumerate(g):
            first.setdefault(a["catalog"], i)

        def _order(a):
            c = _float(a.get("association_confidence"))
            t = a.get("annotation_type")
            typed = isinstance(t, str) and t.strip() not in {"", "nan"}
            return (first[a["catalog"]], typed, c if c == c else -1.0)

        g = sorted(g, key=_order)
        conf = [_float(a.get("association_confidence")) for a in g]
        finite = [c for c in conf if c == c]
        rec = {
            "object_id": oid,
            "ra": (
                _first_valid_value(a.get("object_ra") for a in g)
                if "object_ra" in assoc
                else sum(a["ra"] for a in g) / len(g)
            ),
            "dec": (
                _first_valid_value(a.get("object_dec") for a in g)
                if "object_dec" in assoc
                else sum(a["dec"] for a in g) / len(g)
            ),
            "ref_epoch": (
                _first_valid_value(a.get("object_ref_epoch") for a in g) if "object_ref_epoch" in assoc else pd.NA
            ),
            "anchor_catalog": (
                _first_valid_value(a.get("object_anchor_catalog") for a in g)
                if "object_anchor_catalog" in assoc
                else pd.NA
            ),
            "entity_kind": (
                _first_valid_value(a.get("object_entity_kind") for a in g)
                if "object_entity_kind" in assoc
                else "persistent_source"
            ),
            "association_members": len(g),
            "association_ambiguous": int(any(a["association_status"] == "ambiguous_new" for a in g)),
            "association_confidence_min": min(finite) if finite else float("nan"),
            "association_confidence_mean": float(np.mean(finite)) if finite else float("nan"),
            "association_probability_calibrated": False,
            "proper_motion_propagated_any": any(bool(a.get("proper_motion_propagated", False)) for a in g),
        }
        # Object-level fields are the object's own; a member's raw column of the
        # same name (e.g. Legacy Surveys ref_epoch = 0) must not fill them (2.23.0).
        object_keys = set(rec)
        catalogs = []
        for a in g:
            fn = a["input_file"]
            if fn not in raw_cache:
                try:
                    raw_cache[fn] = TABLE_IO.read_table(raw_dir / fn, dtype={"catalog_object_id": "string"}).to_dict(
                        "records"
                    )
                except Exception:
                    continue
            src = raw_cache[fn]
            idx = int(a["source_row"])
            if idx >= len(src):
                continue
            r = src[idx]
            cat = str(a["catalog"])
            catalogs.append(cat)
            pre = prefix(cat)
            rec[f"{pre}__catalog_object_id"] = a["catalog_object_id"]
            rec[f"association_confidence__{pre}"] = _float(a.get("association_confidence"))
            rec[f"association_separation_arcsec__{pre}"] = _float(a.get("match_separation_arcsec"))
            rec[f"association_chance_probability__{pre}"] = _float(a.get("chance_probability"))
            for col, val in r.items():
                if col in {"catalog", "catalog_object_id", "object_name", "ra", "dec"}:
                    continue
                # Every field is kept under its catalog namespace so rules can
                # read the value of the catalog they are about.  The bare name
                # is a first-valid convenience for fields that only one catalog
                # has; a name that two or more catalogs share (``type`` in SDSS
                # PhotoObj and DESI Legacy, ``pmra`` in Gaia and SIMBAD ...) has
                # no bare column since 2.61.4: SHARED_FIELDS.
                rec[f"{pre}__{col}"] = val
                # First valid value wins.  This also covers the astrometry,
                # spectral-class and DSC fields, which a former second pass
                # re-copied under the same condition (it never changed a value).
                if col not in object_keys and col not in shared and (col not in rec or pd.isna(rec[col])):
                    rec[col] = val
        rec["catalogs"] = "|".join(sorted(set(catalogs)))
        if _WISE_FROM_LS:
            ls_forced_wise(rec)
        rows.append(rec)
    flag_large_galaxy_hosts(rows)
    df = pd.DataFrame(rows)
    dust = _dust()
    if dust.irsa_on():  # V2_DUST=irsa (2.62.32): the dust value of the cone, the last source of std_ebv (units.harmonize)
        df[dust.COLUMN] = dust.cone_value(raw_dir)
    # One unit system for quantities measured by several catalogues (AB
    # magnitudes, mJy, spectroscopic z, ...): std_* columns (units.py).
    df = _units().harmonize(df)
    out.parent.mkdir(parents=True, exist_ok=True)
    TABLE_IO.write_table(df, out)  # = df.to_csv(out, index=False), byte for byte (2.69.1)
    print(f"[OK] objects={len(df)} columns={len(df.columns)} -> {out}")
    return out


def main():
    root = Path(__file__).resolve().parent
    p = argparse.ArgumentParser()
    p.add_argument("--associations", type=Path, default=root / "source_association.csv")
    p.add_argument("--raw-dir", type=Path, default=root.parent / "rawdata")
    p.add_argument("--out", type=Path, default=root / "integrated_objects.csv")
    a = p.parse_args()
    run(a.associations, a.raw_dir, a.out)


if __name__ == "__main__":
    main()

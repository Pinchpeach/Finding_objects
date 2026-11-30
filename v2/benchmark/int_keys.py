"""64-bit integer keys never pass through float (2.62.21): a frame whose key column was read or parsed as float, or holds an integer written
as a float, is refused where it is read or written instead of being joined, split or committed with keys that lost digits.

Why.  A double has a 53-bit significand, so the integers above 2**53 = 9,007,199,254,740,992 are not all representable: such a key that goes
through float comes back as another number.  The keys of this project are bit-packed 64-bit integers far above 2**53:

* Gaia DR3 ``source_id`` (VizieR column ``Source``): the HEALPix level-12 index times 2**35 plus the Data Processing Centre code and a
  running number (Gaia DR3 documentation, ``gaia_source`` data model); up to ~6.9e18.
* SDSS ``specobjid``: plate << 50 | fiberID << 38 | (MJD - 50000) << 24 | run2d << 10 (SDSS DR8 and later; pydl ``sdss_specobjid``);
  ``bestobjid`` / ``objid`` the photometric object id (~1.24e18).
* DESI ``TARGETID`` (``desi_targetid`` here): OBJID, BRICKID, RELEASE and flag bits packed into 64 bits (Myers et al. 2023, the DESI
  target-selection pipeline); ~3.9e16 here.

It happened twice: 2.62.15 (4,199 of the 4,795 DESI targetids change through float; ``frozen_split.key_strings`` refuses such a frame) and
2.62.20 (the plain VizieR form of a multi-target request: astroquery stacked the per-target tables and Gaia ``source_id``
2679476512239443328 came back as 2.6794765122394435e+18; paths probe 46427442037).  The review session asked for one shared check at the
places the WD HR-gates crossmatch and the truth tables are read and written.

The rule, per key column present in a frame:

* an integer dtype (``int64``, ``uint64``, pandas ``Int64``) passes;
* a float dtype passes only if every value is missing or a whole number not above 2**53 in magnitude (then it is exact; a column with a
  missing value is read as float by pandas): a value above 2**53 has lost digits, and a fraction is no key;
* text passes only if every non-empty value is a plain integer (``-?[0-9]+``): ``2.6794765122394435e+18`` or ``456082951227074560.0`` is a
  number that went through float on its way into the text;
* other dtypes (booleans, dates) are not keys: refused as well, so a mistyped column cannot pass silently.
"""

from __future__ import annotations

import re

import pandas as pd

EXACT = 2**53
# the 64-bit keys, matched without regard to case; ``Source`` is VizieR's name of the Gaia DR3 source_id
INT64_KEYS = ("source_id", "source", "gaia_source_id", "dr3_source_id", "dr2_source_id", "specobjid", "bestobjid", "objid", "targetid", "desi_targetid")
_INTEGER_TEXT = re.compile(r"^-?[0-9]+$")


def key_columns(frame: pd.DataFrame, keys=INT64_KEYS) -> list[str]:
    want = {k.lower() for k in keys}
    return [c for c in frame.columns if str(c).lower() in want]


def problems(frame: pd.DataFrame, keys=INT64_KEYS) -> list[str]:
    """One line per key column of ``frame`` that breaks the rule (empty: the keys are exact)."""
    out = []
    for c in key_columns(frame, keys):
        col = frame[c]
        if pd.api.types.is_bool_dtype(col):
            out.append(f"{c}: boolean, not an integer key")
        elif pd.api.types.is_integer_dtype(col):
            continue
        elif pd.api.types.is_float_dtype(col):
            v = col.dropna()
            big = v[v.abs() > EXACT]
            frac = v[v != v.round()]
            if len(big):
                out.append(f"{c}: read as float with {len(big)} value(s) above 2**53 (e.g. {big.iloc[0]!r}): the key lost digits; read it as integer or text")
            elif len(frac):
                out.append(f"{c}: float with {len(frac)} non-integer value(s) (e.g. {frac.iloc[0]!r})")
        elif pd.api.types.is_object_dtype(col) or pd.api.types.is_string_dtype(col):
            v = col.dropna().astype(str).str.strip()
            bad = v[(v != "") & ~v.str.match(_INTEGER_TEXT)]
            if len(bad):
                out.append(f"{c}: {len(bad)} value(s) that are not plain integers (e.g. {bad.iloc[0]!r}): the key went through float or is not a key")
        else:
            out.append(f"{c}: dtype {col.dtype}, not an integer key")
    return out


class InexactKeyError(ValueError):
    """A frame whose 64-bit keys are not exact.  Its own class, so that a caller that treats a ``ValueError`` of a parser as an answer to
    ask again in smaller pieces (``collect_star_gaia._unreadable_answer``) does not halve a batch for it: the size is not the cause."""


def check(frame: pd.DataFrame, where: str, keys=INT64_KEYS) -> pd.DataFrame:
    """``frame`` unchanged if its 64-bit keys are exact; else ``InexactKeyError`` naming ``where`` (the file, the service) and the columns."""
    bad = problems(frame, keys)
    if bad:
        raise InexactKeyError(f"{where}: 64-bit integer keys are not exact (2.62.21): " + "; ".join(bad))
    return frame

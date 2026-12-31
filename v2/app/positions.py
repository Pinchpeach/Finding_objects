"""Positions without Qt (2.74.0, moved out of qt_position.py and unchanged): typed coordinates, and object names looked up with CDS Sesame.  Used by the
windows (through qt_position.py) and by the command for other programs (v2/find.py), which must also run where Qt does not.
"""

from __future__ import annotations


def parse_coordinates(text: str) -> tuple[float, float] | None:
    """ICRS (ra, dec) in degrees from typed coordinates, or None if the text is
    not a coordinate (then it is treated as an object name).  Accepts decimal
    degrees ("188.4155 +9.1751") and sexagesimal with RA in hours
    ("12:33:39.7 +09:10:30", "12 33 39.7 +09 10 30", "12h33m39.7s +9d10m30s")."""
    import re

    t = text.strip().replace(",", " ")
    t = re.sub(r"[hHdD°:mM'′sS\"″]", " ", t)  # unit marks -> separators
    if not t or not re.fullmatch(r"[0-9+\-. ]+", t):
        return None
    m = re.fullmatch(r"\s*(\S+(?:\s+\S+)*?)\s+([+-]\S*(?:\s+\S+)*)\s*", t)
    parts = t.split()
    if len(parts) == 2:
        ra_f, dec_f = [parts[0]], [parts[1]]
    elif m:  # split at the signed Dec
        ra_f, dec_f = m.group(1).split(), m.group(2).split()
    elif len(parts) == 6:
        ra_f, dec_f = parts[:3], parts[3:]
    else:
        return None
    try:
        nums_ra = [float(x) for x in ra_f]
        nums_dec = [abs(float(x)) for x in dec_f]
    except ValueError:
        return None
    if not (1 <= len(nums_ra) <= 3 and 1 <= len(nums_dec) <= 3):
        return None
    sexa = lambda v: v[0] + sum(x / 60 ** (i + 1) for i, x in enumerate(v[1:]))
    if len(nums_ra) == 1 and len(nums_dec) == 1:  # decimal degrees
        ra = nums_ra[0]
    else:
        if any(x >= 60 for x in nums_ra[1:] + nums_dec[1:]):
            return None
        ra = sexa(nums_ra) * 15.0
    dec = sexa(nums_dec) * (-1 if dec_f[0].startswith("-") else 1)
    if not (0 <= ra < 360 and -90 <= dec <= 90):
        return None
    return ra, dec


def resolve(name: str) -> tuple[float, float]:
    """ICRS (ra, dec) in degrees of an object name (CDS Sesame).  An unknown name or no network raises."""
    from astropy.coordinates import SkyCoord

    c = SkyCoord.from_name(name)
    return float(c.icrs.ra.deg), float(c.icrs.dec.deg)

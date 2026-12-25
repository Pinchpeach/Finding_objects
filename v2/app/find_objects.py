"""Find objects by typed conditions, sort them and save them as CSV (2.73.0).

The Qt-free half of the "Find objects" window (qt_finder.py).  One line of text says what to look for:

    QSO, r < 21, P(QSO) > 0.9
    white dwarf, 15 < G < 19
    GALAXY, W1-W2 > 0.8, redshift 0.5 .. 1.5

Conditions are separated by commas, new lines or "and", and all of them must hold.  Each one is a class word, a
comparison of a field, or plain text that is looked up in the sub-class and the attributes.  A field is one of FIELDS,
a colour (two bands of one survey, "g-r") or any column of the results table ("gaia_dr3__ruwe < 1.4").

Rules that decide what is found:

* **No measurement is not "no".**  An object without the value a condition asks for is not found, but it is counted
  (``Match.undecided``): most faint objects have no spectroscopic redshift, so "redshift > 4" alone would silently drop
  them.
* **Magnitude systems.**  Optical and UV magnitudes are AB, as in the results (Preprocess/units.py).  J H K (2MASS) and
  W1-W4 (AllWISE) are the catalogues' own Vega magnitudes, because published cuts are written in them (W1 - W2 >= 0.8 of
  Stern et al. 2012, ApJ 753, 30 is Vega; in AB the same cut is 0.16).  Gaia G BP RP are Gaia's own (Vega) system.
  All are as observed, not corrected for Galactic dust.
* **Upper limits are not magnitudes.**  AllWISE and 2MASS list a magnitude without an error when the source was not
  detected in that band (AllWISE Explanatory Supplement II.2.a, w1sigmpro; 2MASS All-Sky Explanatory Supplement 2.2.a,
  j_msigcom): these count as "no value".  In the results of two COSMOS fields the empty errors are exactly the bands
  with photometric quality flag U (AllWISE 1,961 of 1,961, 2MASS 15 of 15).
* **One survey per value.**  A band comes from the first survey that has it (Legacy Surveys, Pan-STARRS1, SDSS: the
  order of summary.MAGNITUDES); a colour uses two bands of the same survey, since PSF and model magnitudes of two
  surveys differ for galaxies.  "<field>_from" in the file names the survey.
"""

from __future__ import annotations

import difflib
import importlib.util
import math
import os
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from app_paths import v2_root

# Catalogues a search of the sky asks, as named in the "catalogs" column (test_find_objects.py compares them with the
# collectors), grouped by wavelength.
DATASETS = (
    "Gaia DR3",
    "DESI Legacy Surveys DR10",
    "Pan-STARRS1 DR2 MeanObject",
    "SDSS DR18 PhotoObj",
    "SDSS DR18 spectroscopy",
    "DESI DR1 spectroscopy",
    "DESI DR1 FastSpecFit",
    "LAMOST DR catalog",
    "GALEX AIS",
    "2MASS PSC",
    "AllWISE",
    "XMM 4XMM-DR13",
    "Chandra CSC 2.0",
    "eROSITA eRASS1",
    "FIRST",
    "NVSS",
    "VLASS",
    "LoTSS DR2",
    "TGSS ADR1",
    "Gaia DR3 variability SOS",
    "ZTF periodic variables",
    "SGA-2020",
    "Galaxy Zoo DESI",
    "Galaxy clusters",
    "Roma-BZCAT",
    "ATNF Pulsar Catalog",
    "MYStIX MPCM",
    "Suh 2021 AGB Catalog",
    "SIMBAD",
    "NED",
)


class FindError(ValueError):
    """The typed conditions cannot be used; the message is shown to the user."""


@dataclass(frozen=True)
class Field:
    key: str  # what is typed, and the column name in the file when the value has more than one source
    label: str
    kind: str  # "number", "probability", "text", "flag" or "column" (any results column)
    sources: tuple = ()  # (survey, column, error column or None), the first one with a value wins
    companion: str | None = None  # a column that says where the value comes from

    @property
    def computed(self) -> bool:
        """The value is not simply one column of the results table."""
        return len(self.sources) > 1 or any(len(s) > 3 or s[2] for s in self.sources)


def _band(key, label, *sources):
    return Field(key, label, "number", tuple((name, col, err) for name, col, err in sources))


def _optical(b, *extra):
    have = {"g": "lps", "r": "lps", "i": "lps", "z": "lps", "u": "s", "y": "p"}[b]
    survey = {"l": ("Legacy Surveys", "ls"), "p": ("Pan-STARRS1", "ps1"), "s": ("SDSS", "sdss")}
    return _band(b, f"{b} magnitude (AB)", *((survey[k][0], f"std_mag__{survey[k][1]}_{b}", None) for k in have))


BANDS = {
    **{b: _optical(b) for b in "ugrizy"},
    "G": _band("G", "Gaia G magnitude", ("Gaia", "std_mag_gaia__g", None)),
    "BP": _band("BP", "Gaia BP magnitude", ("Gaia", "std_mag_gaia__bp", None)),
    "RP": _band("RP", "Gaia RP magnitude", ("Gaia", "std_mag_gaia__rp", None)),
    **{
        b: _band(b, f"{b} magnitude (Vega, 2MASS)", ("2MASS", f"2mass_psc__{b}mag", f"2mass_psc__e_{b}mag"))
        for b in "JHK"
    },
    **{
        b: _band(b, f"{b} magnitude (Vega, AllWISE)", ("AllWISE", f"allwise__{b}mag", f"allwise__e_{b}mag"))
        for b in ("W1", "W2", "W3", "W4")
    },
    "FUV": _band("FUV", "FUV magnitude (AB, GALEX)", ("GALEX", "std_mag__galex_fuv", None)),
    "NUV": _band("NUV", "NUV magnitude (AB, GALEX)", ("GALEX", "std_mag__galex_nuv", None)),
}


def _plain(key, label, kind, column, companion=None):
    return Field(key, label, kind, ((None, column, None),), companion)


CLASS = _plain("class", "Class", "text", "primary_class")
KIND = Field("kind", "Sub-class or attributes", "text")  # plain text: looked up in KIND_COLUMNS
KIND_COLUMNS = ("subclass", "subclass_tags")
HIGH = _plain("high confidence", "High confidence", "flag", "high_confidence")
FIELDS = {
    f.key: f
    for f in (
        CLASS,
        _plain("also", "Second reading (Also)", "text", "secondary_class"),
        _plain("sub-class", "Sub-class", "text", "subclass"),
        _plain("status", "Status", "text", "classification_status"),
        _plain("name", "Name", "text", "designation"),
        HIGH,
        _plain("P(class)", "P(class)", "probability", "primary_confidence"),
        _plain("P(star)", "P(star)", "probability", "p_star"),
        _plain("P(galaxy)", "P(galaxy)", "probability", "p_galaxy"),
        _plain("P(QSO)", "P(QSO)", "probability", "p_qso"),
        _plain("redshift", "Spectroscopic redshift", "number", "std_z_spec", "std_z_spec_source"),
        _plain("separation", "Distance from the search centre (arcmin)", "number", "separation_arcmin"),
        _plain("parallax", "Parallax (mas)", "number", "std_parallax_mas"),
        _plain("proper motion", "Proper motion (mas/yr)", "number", "std_pm_mas_yr"),
        _plain("radio", "1.4 GHz flux density (mJy)", "number", "std_radio_1p4ghz_mjy"),
        _plain("RA", "RA (deg)", "number", "ra"),
        _plain("Dec", "Dec (deg)", "number", "dec"),
    )
}
_ALIASES = {
    "type": "sub-class",
    "confidence": "P(class)",
    "pclass": "P(class)",
    "pgal": "P(galaxy)",
    "p(gal)": "P(galaxy)",
    "pquasar": "P(QSO)",
    "p(quasar)": "P(QSO)",
    "zspec": "redshift",
    "specz": "redshift",
    "dist": "separation",
    "pm": "proper motion",
    "secondary": "also",
}
CLASS_WORDS = {
    **dict.fromkeys(("star", "stars"), "STAR"),
    **dict.fromkeys(("galaxy", "galaxies"), "GALAXY"),
    **dict.fromkeys(("qso", "qsos", "quasar", "quasars"), "QSO"),
    "unknown": "UNKNOWN",
}


def _norm(text: str) -> str:
    return re.sub(r"[\s_\-]+", "", text.lower())


_BY_NORM = {_norm(k): f for k, f in FIELDS.items()}
_BY_NORM.update({re.sub(r"[()]", "", n): f for n, f in list(_BY_NORM.items()) if n.startswith("p(")})
_BY_NORM.update({k: FIELDS[v] for k, v in _ALIASES.items()})


def _find_band(text: str) -> Field | None:
    """A band name, with or without "mag"; only g (survey band) and G (Gaia) depend on the case."""
    t = re.sub(r"\s*(magnitude|mag)$", "", text.strip(), flags=re.I)
    if re.fullmatch(r"(?i:gaia)\s*[gG]", t):
        return BANDS["G"]
    if t in BANDS:
        return BANDS[t]
    if t.lower() in BANDS:
        return BANDS[t.lower()]
    return BANDS.get({"KS": "K"}.get(t.upper(), t.upper()))


def _colour(a: Field, b: Field) -> Field:
    """Two bands of one survey (Field.sources holds both columns of each survey that has them)."""
    second = {name: (col, err) for name, col, err in b.sources}
    both = tuple((name, col, err, *second[name]) for name, col, err in a.sources if name in second)
    if not both:
        raise FindError(f"No survey has both {a.key} and {b.key}, so {a.key}-{b.key} cannot be formed.")
    system = "Vega" if both[0][0] in ("2MASS", "AllWISE", "Gaia") else "AB"
    return Field(f"{a.key}-{b.key}", f"{a.key}-{b.key} colour ({system})", "number", both)


def find_field(text: str, columns=()) -> Field:
    """The field a typed name means; ``columns`` are the columns of the results table, if one is open."""
    t = text.strip()
    if t in ("z", "Z"):
        raise FindError('"z" can be the redshift or the z-band magnitude: write redshift or zmag.')
    f = _BY_NORM.get(_norm(t)) or _find_band(t)
    if f:
        return f
    column = Field(t, t, "column", ((None, t, None),))
    if t in set(columns):
        return column
    m = re.fullmatch(r"([^-]+)-([^-]+)", t)
    if m and _find_band(m[1]) and _find_band(m[2]):
        return _colour(_find_band(m[1]), _find_band(m[2]))
    owner = t.split("__")[0] + "__"
    if "__" in t and " " not in t and not any(str(c).startswith(owner) for c in columns):
        return column  # a column of a catalogue the open results do not have (or no results are open)
    known = [*FIELDS, *BANDS, *map(str, columns)]
    lower = {k.lower(): k for k in reversed(known)}
    near = [lower[k] for k in difflib.get_close_matches(t.lower(), lower, n=3, cutoff=0.7)]
    hint = f"Did you mean {' or '.join(near)}?" if near else "Pick one from the list, or write a colour such as g-r."
    raise FindError(f'There is no field "{t}". {hint}')


def _number(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df:
        return pd.Series(np.nan, index=df.index)
    v = pd.to_numeric(df[column], errors="coerce").astype(float)
    return v.where(np.isfinite(v))


def _measured(df, column, error) -> pd.Series:
    """The magnitudes with an error where the catalogue marks upper limits by leaving the error empty."""
    v = _number(df, column)
    v = v.where((v > 0) & (v < 40)) if error else v
    return v.where(_number(df, error) > 0) if error and error in df else v


def values(df: pd.DataFrame, field: Field) -> tuple[pd.Series, pd.Series | None]:
    """(value of every row, the survey it comes from or None).  Missing values are NaN / empty."""
    if field.kind in ("number", "probability") and field.computed:
        out = pd.Series(np.nan, index=df.index)
        origin = pd.Series("", index=df.index, dtype=object)
        for name, *cols in field.sources:
            v = _measured(df, *cols[:2])
            if len(cols) == 4:
                v = v - _measured(df, *cols[2:])
            take = out.isna() & v.notna()
            out[take], origin[take] = v[take], name
        return out, origin
    column = field.sources[0][1]
    if field.kind in ("number", "probability"):
        return _number(df, column), None
    return (df[column] if column in df else pd.Series(np.nan, index=df.index)), None


def _is_number(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


@dataclass(frozen=True)
class Condition:
    field: Field
    op: str  # < <= > >= = != ~ (contains)
    value: object  # a number, or the words of which one must fit

    def text(self) -> str:
        if self.field.kind == "flag":
            return self.field.label
        if self.op in ("=", "!=", "~") and isinstance(self.value, tuple):
            verb = {"=": "is", "!=": "is not", "~": "contains"}[self.op]
            return f"{self.field.label} {verb} {' or '.join(self.value)}"
        return f"{self.field.label} {self.op} {self.value:g}"

    def test(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """(rows that fulfil the condition, rows that have a value to test)."""
        if self.field is KIND:  # an object without a sub-class is not "unknown" here: the text is simply not there
            text = pd.Series("", index=df.index)
            for c in KIND_COLUMNS:
                if c in df:
                    text = text + " " + df[c].fillna("").astype(str).str.lower()
            hit = np.logical_or.reduce([text.str.contains(w.lower(), regex=False) for w in self.value])
            return np.asarray(hit, bool), np.ones(len(df), bool)
        v, _ = values(df, self.field)
        known = v.notna().to_numpy(bool)
        if self.field.kind == "flag":
            return v.fillna(False).astype(str).str.lower().eq("true").to_numpy(bool), known
        if not isinstance(self.value, tuple):
            v = v if _is_number(v) else pd.to_numeric(v, errors="coerce")
            known = v.notna().to_numpy(bool)
            a, b = v.to_numpy(float), float(self.value)
            with np.errstate(invalid="ignore"):
                hit = {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "=": a == b, "!=": a != b}[self.op]
            return hit & known, known
        if self.field.kind == "text":  # no sub-class or second reading is an answer, not a missing measurement
            known = np.ones(len(df), bool)
        text = v.fillna("").astype(str).str.strip().str.lower()
        words = [w.lower() for w in self.value]
        if self.op == "~":
            hit = np.logical_or.reduce([text.str.contains(w, regex=False) for w in words])
        else:
            hit = text.isin(words).to_numpy(bool)
            if _is_number(v):  # "= 5" of a results column that holds 5.0
                nums = [n for n in (_float(w) for w in words) if n is not None]
                hit = hit | np.isin(v.to_numpy(float), nums)
            hit = ~hit if self.op == "!=" else hit
        return np.asarray(hit, bool) & known, known


def _float(text: str) -> float | None:
    try:
        x = float(text)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


_OPS = re.compile(r"(<=|>=|!=|==|=|<|>|~)")
_FLIP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "=": "=", "!=": "!="}


def _words(text: str) -> tuple[str, ...]:
    return tuple(w.strip().strip("\"'") for w in re.split(r"\||\s+or\s+", text, flags=re.I) if w.strip(" \"'"))


def _compare(field: Field, op: str, text: str) -> Condition:
    text = text.strip()
    if not text:
        raise FindError(f"{field.label} {op} … needs a value.")
    if field.kind == "flag":
        yes = {"true": True, "yes": True, "1": True, "false": False, "no": False, "0": False}.get(text.lower())
        if op not in ("=", "!=") or (yes if op == "=" else yes is False) is not True:
            raise FindError(f'Write "{field.key}" alone to keep only these objects.')
        return Condition(field, "=", True)
    if field.kind == "text" or op == "~" or (field.kind == "column" and op in ("=", "!=")):
        if op not in ("=", "!=", "~"):
            raise FindError(f"{field.label} is text: use = , != or ~ (contains).")
        if field.kind in ("number", "probability"):
            raise FindError(f"{field.label} is a number: use < , > or = .")
        words = _words(text)
        if field is CLASS:
            words = tuple(CLASS_WORDS.get(w.lower(), w) for w in words)
            wrong = [w for w in words if w not in CLASS_WORDS.values()]
            if wrong and op != "~":
                raise FindError(f'There is no class "{wrong[0]}": use STAR, GALAXY, QSO or UNKNOWN.')
        if not words:
            raise FindError(f"{field.label} {op} … needs a value.")
        return Condition(field, op, words)
    x = _float(text)
    if x is None:
        raise FindError(f'{field.label} {op} … needs a number, not "{text}".')
    if field.kind == "probability" and not 0 <= x <= 1:
        raise FindError(f"{field.label} runs from 0 to 1, not {text}.")
    return Condition(field, op, x)


def parse(text: str, columns=()) -> list[Condition]:
    """The conditions of the typed text (none for an empty text: every object).  FindError says what is wrong."""
    for a, b in (("≤", "<="), ("≥", ">="), ("≠", "!="), ("−", "-"), ("–", "-")):
        text = text.replace(a, b)
    out: list[Condition] = []
    for clause in re.split(r"[,;\n&]+|\s+and\s+", text, flags=re.I):
        clause = re.sub(r"\s+contains\s+", " ~ ", clause.strip(), flags=re.I)
        if not clause:
            continue
        span = re.fullmatch(r"(.+?)\s+(\S+)\s*\.\.\s*(\S+)", clause)
        if span and not _OPS.search(clause):  # "redshift 0.5 .. 1.5"
            f = find_field(span[1], columns)
            out += [_compare(f, ">=", span[2]), _compare(f, "<=", span[3])]
            continue
        part = [p.strip() for p in _OPS.split(clause)]
        part[1::2] = ["=" if op == "==" else op for op in part[1::2]]
        if len(part) == 1:
            words = _words(clause)
            classes = [CLASS_WORDS.get(w.lower()) for w in words]
            if _norm(clause) == _norm(HIGH.key):
                out.append(Condition(HIGH, "=", True))
            elif words and all(classes):
                out.append(Condition(CLASS, "=", tuple(classes)))
            elif words:
                out.append(Condition(KIND, "~", words))
        elif len(part) == 3:
            left, op, right = part
            if _float(left) is not None and _float(right) is None and op in _FLIP:  # "21 > r"
                left, op, right = right, _FLIP[op], left
            out.append(_compare(find_field(left, columns), op, right))
        elif len(part) == 5 and {part[1], part[3]} in ({"<"}, {"<="}, {"<", "<="}, {">"}, {">="}, {">", ">="}):
            f = find_field(part[2], columns)  # "18 < r < 21"
            out += [_compare(f, _FLIP[part[1]], part[0]), _compare(f, part[3], part[4])]
        else:
            raise FindError(f'Could not read "{clause}": write one comparison, or a range such as 18 < r < 21.')
    return out


def describe(conditions) -> str:
    """The conditions in words, so that a misread one is seen before the search."""
    return "; ".join(c.text() for c in conditions) or "every object"


# ------------------------------------------------------------------------------------------------------ finding


@lru_cache(maxsize=1)
def _summary():
    """v2/summary.py: the short column list and which rows are galaxy parts or literature-only (one definition)."""
    spec = importlib.util.spec_from_file_location("v2_summary", v2_root() / "summary.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prefix(catalog: str) -> str:
    """Column prefix of a catalogue (= Preprocess/02_integrate_objects.prefix; the tests compare them)."""
    return re.sub(r"[^a-z0-9]+", "_", str(catalog).lower()).strip("_")[:32] or "catalog"


def dataset_counts(df: pd.DataFrame) -> dict[str, int]:
    """Catalogues of a results table and how many of its objects each one has, in the order of DATASETS."""
    if "catalogs" not in df:
        return {}
    n = df["catalogs"].dropna().astype(str).str.split("|").explode().value_counts()
    rank = {c: i for i, c in enumerate(DATASETS)}
    return {c: int(n[c]) for c in sorted((c for c in n.index if c), key=lambda c: (rank.get(c, len(rank)), c))}


@dataclass
class Match:
    rows: np.ndarray  # positions in the results table
    undecided: dict[str, int]  # field -> objects that fulfil every other condition but have no value for it
    n_undecided: int
    hidden: dict[str, int]  # what else fulfils the conditions but is left out by default


def match(df: pd.DataFrame, conditions, datasets=(), parts=False, literature=False) -> Match:
    """Rows that fulfil every condition and, with ``datasets``, were seen in all of these catalogues."""
    ok = np.ones(len(df), bool)
    maybe = ok.copy()
    known = []
    for c in conditions:
        hit, has = c.test(df)
        ok &= hit
        maybe &= hit | ~has
        known.append((c.field.label, has))
    if datasets:
        want = set(datasets)
        cats = df["catalogs"].fillna("").astype(str) if "catalogs" in df else pd.Series("", index=df.index)
        seen = cats.map(lambda s: want <= set(s.split("|"))).to_numpy(bool)
        ok &= seen
        maybe &= seen
    summary = _summary()
    is_part = summary.part(df).to_numpy(bool)
    is_lit = summary.literature_only(df).to_numpy(bool) & ~is_part  # a part counts as a part, as in the main table
    shown = (parts | ~is_part) & (literature | ~is_lit)
    unsure = maybe & ~ok & shown
    undecided: dict[str, int] = {}
    for label, has in known:
        n = int((unsure & ~has).sum())
        if n:
            undecided[label] = n
    hidden = {"galaxy parts": int((ok & is_part & ~shown).sum()), "literature-only": int((ok & is_lit & ~shown).sum())}
    return Match(np.flatnonzero(ok & shown), undecided, int(unsure.sum()), {k: n for k, n in hidden.items() if n})


class Finding:
    """What the conditions find in one or more results tables (one per target).  An object that lies in two overlapping
    search areas belongs to the first target: it is found, and counted, once."""

    def __init__(self, conditions, datasets=(), parts=False, literature=False):
        self._ask = (conditions, datasets, parts, literature)
        self._found: list[pd.DataFrame] = []
        self._seen: set[str] = set()
        self.repeats = self.n_undecided = 0
        self.undecided: dict[str, int] = {}
        self.hidden: dict[str, int] = {}

    def add(self, target: str | None, df: pd.DataFrame) -> None:
        if "designation" in df:
            again = df["designation"].isin(self._seen)
            self._seen.update(df["designation"].dropna())
            if again.any():
                self.repeats += len(match(df[again], *self._ask).rows)
                df = df[~again]
        m = match(df, *self._ask)
        self.n_undecided += m.n_undecided
        for total, part in ((self.undecided, m.undecided), (self.hidden, m.hidden)):
            for k, n in part.items():
                total[k] = total.get(k, 0) + n
        if len(m.rows):
            rows = df.iloc[m.rows].copy()
            if target is not None:
                rows.insert(0, "search_target", target)
            self._found.append(rows)

    def rows(self) -> pd.DataFrame:
        return pd.concat(self._found, ignore_index=True) if self._found else pd.DataFrame()

    def notes(self) -> str:
        """What could not be judged and what was left out, one line each ("" if nothing)."""
        out = notes(self.n_undecided, self.undecided, self.hidden)
        if self.repeats:
            out += f"\nIn more than one search area, listed once: {self.repeats:,}."
        return out


def notes(n_undecided: int, undecided: dict, hidden: dict) -> str:
    out = ""
    if n_undecided:
        fields = ", ".join(f"{k} ({n:,})" if len(undecided) > 1 else k for k, n in undecided.items())
        out += f"\n{n_undecided:,} more cannot be judged: no measurement of {fields}."
    if hidden:
        out += "\nLeft out: " + ", ".join(f"{n:,} {k}" for k, n in hidden.items()) + "."
    return out


def sort(df: pd.DataFrame, field: Field, descending=False) -> pd.DataFrame:
    """By the field, objects without a value last in both directions, ties in their previous order."""
    v, _ = values(df, field)
    if not _is_number(v):
        num = pd.to_numeric(v, errors="coerce")
        v = num if v.notna().any() and num.notna().equals(v.notna()) else v.astype("object").map(_text_key)
    order = v.reset_index(drop=True).sort_values(ascending=not descending, kind="stable", na_position="last").index
    return df.iloc[order].reset_index(drop=True)


def _text_key(v):
    return str(v).lower() if isinstance(v, (str, bool, np.bool_)) or v == v else np.nan


def columns_of(field: Field) -> list[str]:
    """The columns of ``table`` that show the value of a field."""
    if field is KIND:
        return []
    return [field.key] if field.computed else [field.sources[0][1]]


def table(df: pd.DataFrame, fields, datasets=()) -> pd.DataFrame:
    """What the file holds: the summary columns (summary.COLUMNS), the values that were asked for, and every column of
    the chosen catalogues."""
    out = _summary().compact(df)
    if "search_target" in df:
        out.insert(0, "search_target", df["search_target"])
    new: dict[str, pd.Series] = {}
    for f in fields:
        if f is KIND:
            continue
        if f.computed:
            v, origin = values(df, f)
            new[f.key], new[f"{f.key}_from"] = v.round(4), origin
            continue
        for c in (f.sources[0][1], f.companion):
            if c and c in df:
                new[c] = df[c]
    keys = tuple(f"{prefix(d)}__" for d in datasets)
    if keys:
        new.update({c: df[c] for c in df.columns if str(c).startswith(keys)})
    add = pd.DataFrame({c: v for c, v in new.items() if c not in out}, index=df.index)
    return pd.concat([out, add], axis=1)


# ------------------------------------------------------------------------------------------------------- saving


@lru_cache(maxsize=1)
def _table_io():
    """Preprocess/table_io.py: the compiled CSV writer when it is there, else pandas (the same bytes)."""
    spec = importlib.util.spec_from_file_location("v2_table_io", v2_root() / "Preprocess" / "table_io.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def file_stem(*texts: str) -> str:
    """A file name that says what was asked: "QSO_r_lt_21_P_QSO_gt_0.9"."""
    t = "_".join(x for x in texts if x)
    for a, b in (("<=", " le "), (">=", " ge "), ("!=", " not "), ("<", " lt "), (">", " gt "), ("~", " has ")):
        t = t.replace(a, b)
    return re.sub(r"[^\w.+\-]+", "_", t).strip("_.")[:80].strip("_.") or "all"


def save(tab: pd.DataFrame, folder: Path, stem: str) -> Path:
    """Write ``<stem>_<date>_<time>.csv`` into ``folder``; an existing file is never replaced, and an interrupted write
    leaves no half file under the final name."""
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{stem}_{time.strftime('%Y%m%d_%H%M%S')}"
    path, n = folder / f"{base}.csv", 1
    while path.exists():
        n += 1
        path = folder / f"{base}_{n}.csv"
    tmp = path.with_name(f".{path.name}")  # still .csv: the compiled writer takes only that suffix
    try:
        _table_io().write_table(tab, tmp)  # = tab.to_csv(tmp, index=False)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path

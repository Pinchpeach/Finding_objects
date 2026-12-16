"""Per field and per stored file (validation-data ``v2/benchmark/independent_fields/<field>/``, also ``independent_fields_b``): which columns the file has, how
many rows, and which of the prior-layer columns are in it.  The ``prior_*`` columns were first written by Stage 5 of 2.52.0 (commit 16cfdc3c12);
``p_*_training_prior`` was already written by 2.51.0 (a08d813bfc, ``05_likelihood_vectors.py`` L750 there), so the two groups are counted apart.  The
compact script's ``KEEP`` regex (the ``objects`` tables) took both groups in 2.52.0 (16cfdc3c12); its evidence tables kept every ``p_`` column (so
``p_*_training_prior``) before and added the ``prior_`` prefix in 2.52.0.  Facts only;
reads headers and the row count (the ``object_id`` column), never a classification value.  No network from here; the caller streams the blob.

The five file kinds: ``objects`` (full run, only objects within 5 arcsec of a truth position), ``objects_blind`` (blind run, every object),
``objects_evidence`` / ``objects_blind_evidence`` (Stage-5 output columns ``evidence_json``, ``coarse_probabilities_json`` and the columns starting with
``p_``, ``prob``, ``fused``, ``prior_``, for the objects within 3 arcsec of a truth position), ``qso_options_blind`` (the replay output of
``compare_qso_options.py field``: ``<option>_class`` and ``<option>_conf`` per object).
"""
from __future__ import annotations

import io
import re

import pandas as pd

KINDS = ("objects", "objects_blind", "objects_evidence", "objects_blind_evidence", "qso_options_blind")
FILE_OF = {k: f"{k}.csv.gz" for k in KINDS}
PRIOR_RE = re.compile(r"^prior_\w+$")
P_CLASS = ("p_star", "p_galaxy", "p_qso")
P_TRAINING = tuple(c + "_training_prior" for c in P_CLASS)
# the columns Stage 5 looks up for the magnitude chain, the local density, the host and the release (qso_options.MAG_COLUMNS, local_density, rho_ref)
STAGE5_COLUMNS = ("evidence_json", "ra", "dec", "gaia_dr3__phot_g_mean_mag", "ls_r_mag", "pan_starrs1_dr2_meanobject__rMeanPSFMag",
                  "sdss_dr18_photoobj__r", "std_mag__sdss_r", "host_elliptical_radius", "gaia_dr3__gaia_release", "coarse_probabilities_json", "prior_layer")


def option_names(columns) -> list[str]:
    """The option names of a ``qso_options_blind`` table, in column order (``base``, ``c1a`` ...)."""
    return [c[: -len("_class")] for c in columns if c.endswith("_class")]


def scan_columns(columns: list[str], n_rows: int, kind: str, field: str) -> dict:
    """One row of the table from a header and a row count (pure function; the file reading is in ``scan_bytes``)."""
    cols = list(columns)
    cset = set(cols)
    r = {"field": field, "kind": kind, "present": 1, "n_rows": int(n_rows), "n_cols": len(cols),
         "n_prior_cols": sum(1 for c in cols if PRIOR_RE.match(c)),
         "has_prior_any": int(any(PRIOR_RE.match(c) for c in cols)),
         "has_p_class": int(all(c in cset for c in P_CLASS)),
         "has_p_training_prior": int(all(c in cset for c in P_TRAINING)),
         "has_prior_layer": int("prior_layer" in cset),
         "n_p_prob_fused_cols": sum(1 for c in cols if c.startswith(("p_", "prob", "fused", "prior_")))}
    for c in STAGE5_COLUMNS:
        r["has_col__" + c] = int(c in cset)
    opts = option_names(cols) if kind == "qso_options_blind" else []
    r["options"] = "|".join(opts)
    return r


def absent_row(kind: str, field: str) -> dict:
    """A file that the field does not have."""
    r = {"field": field, "kind": kind, "present": 0, "n_rows": 0, "n_cols": 0, "n_prior_cols": 0, "has_prior_any": 0, "has_p_class": 0, "has_p_training_prior": 0,
         "has_prior_layer": 0, "n_p_prob_fused_cols": 0, "options": ""}
    for c in STAGE5_COLUMNS:
        r["has_col__" + c] = 0
    return r


def header_columns(raw: bytes) -> list[str]:
    """The column names of a gzipped csv, in order (header only)."""
    return list(pd.read_csv(io.BytesIO(raw), compression="gzip", nrows=0).columns)


def scan_bytes(raw: bytes, kind: str, field: str) -> dict:
    first = pd.read_csv(io.BytesIO(raw), compression="gzip", usecols=["object_id"], low_memory=False)  # rows are counted on the id column only
    return scan_columns(header_columns(raw), len(first), kind, field)


def column_inventory(headers: dict) -> pd.DataFrame:
    """Every column name of every file kind and the number of fields whose file has it.  ``headers``: ``{(field, kind): [column, ...]}`` (a file the field
    does not have is not a key).  Sorted by kind (in ``KINDS`` order), then the number of fields (most first), then the name."""
    rows = []
    for kind in KINDS:
        files = [cols for (f, k), cols in headers.items() if k == kind]
        n_files = len(files)
        count = {}
        for cols in files:
            for c in set(cols):
                count[c] = count.get(c, 0) + 1
        for c, n in sorted(count.items(), key=lambda kv: (-kv[1], kv[0])):
            rows.append({"kind": kind, "column": c, "n_fields_with_column": n, "n_fields_with_file": n_files})
    return pd.DataFrame(rows, columns=["kind", "column", "n_fields_with_column", "n_fields_with_file"])


def summarize(table: pd.DataFrame) -> pd.DataFrame:
    """Per file kind: the number of fields that have the file, its rows, and how many of those fields have each column group."""
    rows = []
    for kind in KINDS:
        t = table[(table["kind"] == kind) & (table["present"] == 1)]
        rows.append({"kind": kind, "n_fields_with_file": int(len(t)), "n_rows_total": int(t["n_rows"].sum()),
                     "n_fields_prior_any": int(t["has_prior_any"].sum()), "n_fields_p_class": int(t["has_p_class"].sum()),
                     "n_fields_p_training_prior": int(t["has_p_training_prior"].sum()), "n_fields_prior_layer": int(t["has_prior_layer"].sum()),
                     "n_fields_all_three_groups": int((t["has_prior_any"] & t["has_p_class"] & t["has_p_training_prior"]).sum()),
                     "n_fields_no_prior_no_training": int(((t["has_prior_any"] == 0) & (t["has_p_training_prior"] == 0)).sum()),
                     **{"n_fields_has_" + c: int(t["has_col__" + c].sum()) for c in STAGE5_COLUMNS}})
    return pd.DataFrame(rows)


def by_commit_date(table: pd.DataFrame, dates: pd.DataFrame) -> pd.DataFrame:
    """For each kind and each of the three flags: the number of fields and the earliest / latest commit date (UTC day) of the file, split by flag value."""
    d = table.merge(dates, on=["field", "kind"], how="left")
    rows = []
    for kind in KINDS:
        t = d[(d["kind"] == kind) & (d["present"] == 1)]
        for flag in ("has_prior_any", "has_p_training_prior", "has_prior_layer"):
            for v in (0, 1):
                s = t[t[flag] == v]
                day = s["last_commit_utc"].dropna().str[:10]
                rows.append({"kind": kind, "flag": flag, "value": v, "n_fields": int(len(s)), "n_without_date": int(s["last_commit_utc"].isna().sum()),
                             "date_min": day.min() if len(day) else "", "date_max": day.max() if len(day) else ""})
    return pd.DataFrame(rows)

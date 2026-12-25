#!/usr/bin/env python3
"""Engine of the offline reconstruction test (PREREG_RECONSTRUCTION_2026-12-11.md).

Question: can the stored columns of ``validation-data`` rebuild the stored Stage 5 probabilities (``p_*_training_prior``, ``p_*``) and labels?
This module only *runs* a Stage 5 (the unmodified ``05_likelihood_vectors.run()`` of a code tree) on a table it is given and compares numbers; it reads no
stored file (``recon_io.py`` does, ``recon_field.py`` joins the two).  Nothing here interprets a result.

Why the code is shaped like this (alternatives dropped in brackets):

* ``run()`` is called unchanged.  Only three things are put in from outside, each one a documented hole of "a table in, a table out":
  (i) ``fuse_many`` -> stored P (isolates step 2 from step 1; ``used`` stays the original function's), (ii) the density function of **every** loaded copy of
  ``qso_options.py`` -> one that builds its tree from a reference table and queries the table it is given (lets the evidence rows alone be run: the only
  cross-row computation of Stage 5 that reaches ``p_*`` and the label), (iii) ``TABLE_IO.read_table`` -> an in-memory table that records which columns were
  read.  [Re-implementing Stage 5 in the tool was dropped: it would test the tool, not the stored columns.]
* The density wrapper calls the *original* function of the same copy on ``reference rows + query rows with G = NaN``: the tree is built from the reference
  rows only (rows with G = NaN are not in the tree) and the arithmetic is the code's own, so it is bit-identical to the full-table function by construction
  where the query rows are reference rows.  [A re-implemented k-d tree query was dropped for the same reason as above.]
* A tripwire counts k-d tree builds that do not come from a wrapper.  It catches a copy that was not swapped (the case a 5 + 5 field comparison alone could
  miss in an uncrowded field), unless that copy returns early (<= KNN Gaia rows) -- the copy count rule (``expected_copies``) and the synthetic crowded-field
  test cover that.
* Floats are compared as 64-bit patterns (NaN == NaN), never with a tolerance: a tolerance would hide exactly what the test asks (does the stored table give the
  same bits).  ulp gaps are diagnostics.
"""
from __future__ import annotations

import collections
import contextlib
import gc
import importlib.util
import io
import itertools
import os
import re
import subprocess
import tempfile
import types
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

CLASSES = ("STAR", "GALAXY", "QSO")
P_COLS = tuple(f"p_{c.lower()}" for c in CLASSES)
PT_COLS = tuple(f"p_{c.lower()}_training_prior" for c in CLASSES)
# columns of the Stage 5 output that this test reads back (everything else of the output is ignored)
OUT_KEEP = frozenset(
    ("object_id", "primary_class", "classification_status", "classification_basis", "primary_confidence", "primary_margin", "best_candidate_class",
     "best_candidate_probability") + P_COLS + PT_COLS + tuple(f"likelihood_{c.lower()}" for c in CLASSES)
)
# names Stage 5 writes (a stored column of the same name is an OUTPUT of a stage and must not be part of the input table)
STAGE5_OUT_EXACT = frozenset(
    ("primary_class", "primary_confidence", "primary_margin", "classification_status", "classification_basis", "best_candidate_class",
     "best_candidate_probability", "coarse_probability_calibrated", "coarse_prior_adjusted", "coarse_score_semantics")
)
STAGE5_OUT_PREFIX = ("likelihood_", "p_star", "p_galaxy", "p_qso", "field_prior_", "prior_")
# the r-chain columns that the arms fill (qso_options.MAG_COLUMNS minus Gaia G) from the stored standardised magnitudes
ARM_COLUMNS = {
    "S3": (("ls_r_mag", "std_mag__ls_r"), ("pan_starrs1_dr2_meanobject__rMeanPSFMag", "std_mag__ps1_r"), ("sdss_dr18_photoobj__r", "std_mag__sdss_r")),
    "S2": (("ls_r_mag", "std_mag__ls_r"), ("pan_starrs1_dr2_meanobject__rMeanPSFMag", "std_mag__ps1_r")),
}
ARMS = ("N", "S3", "S2", "O")


class ReconError(RuntimeError):
    """The tool stops (never returns a partial value)."""


_EXACT_KW: dict | None = None


def exact_float_kwargs() -> dict:
    """``pd.read_csv`` keyword arguments under which this pandas returns, for every decimal text, the double it was written from (measured once per process, not
    assumed): pandas 3.0.x default parsing is off by one ulp for about a third of random doubles and needs ``float_precision='round_trip'``; pandas 3.1 parses
    exactly by default and deprecates the argument.  Neither exact: the tool stops."""
    global _EXACT_KW
    if _EXACT_KW is None:
        rng = np.random.default_rng(20261211)
        x = np.concatenate([rng.random(20000) * 10.0 ** rng.integers(-30, 30, 20000), rng.random(20000)])
        text = "x\n" + "\n".join(repr(float(v)) for v in x) + "\n"
        for kw in ({}, {"float_precision": "round_trip"}):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                got = pd.read_csv(io.StringIO(text), **kw)["x"].to_numpy()
            if same_bits(got, x).all():
                _EXACT_KW = kw
                break
        else:
            raise ReconError("this pandas does not parse CSV floats bit-exactly with any known option")
    return dict(_EXACT_KW)


# ---------------------------------------------------------------------------------------------------------------- A. bits
def _f64(a) -> np.ndarray:
    return np.ascontiguousarray(np.asarray(a, dtype=np.float64))


def same_bits(a, b) -> np.ndarray:
    """Row-wise: the two 64-bit patterns are equal; NaN equals NaN (any NaN payload); no tolerance."""
    a, b = _f64(a), _f64(b)
    return (a.view(np.int64) == b.view(np.int64)) | (np.isnan(a) & np.isnan(b))


def ulp_gaps(a, b) -> list:
    """Distance in representable doubles (diagnostic only); a, b finite."""
    out = []
    lo = -(2**63)
    for x, y in zip(_f64(a).view(np.int64).tolist(), _f64(b).view(np.int64).tolist()):
        x = lo - x if x < 0 else x
        y = lo - y if y < 0 else y
        out.append(abs(x - y))
    return out


def compare_float(a, b) -> dict:
    """Bit-equality counts of two float vectors (+ diagnostics that are not a criterion)."""
    a, b = _f64(a), _f64(b)
    if a.shape != b.shape:
        raise ReconError(f"compare_float: shapes {a.shape} vs {b.shape}")
    same = same_bits(a, b)
    nan_a, nan_b = np.isnan(a), np.isnan(b)
    both_fin = np.isfinite(a) & np.isfinite(b)
    diff = both_fin & ~same
    gaps = ulp_gaps(a[diff], b[diff]) if diff.any() else []
    return {
        "n": int(a.size),
        "n_same_bits": int(same.sum()),
        "n_diff_bits": int((~same).sum()),
        "n_nan_one_side": int((nan_a ^ nan_b).sum()),
        "n_nonfinite_other": int((~same & ~both_fin & ~(nan_a ^ nan_b)).sum()),
        "max_abs_diff": float(np.max(np.abs(a[both_fin] - b[both_fin]))) if both_fin.any() else 0.0,
        "n_within_1ulp": int(sum(1 for g in gaps if g <= 1)),
        "max_ulp": int(max(gaps)) if gaps else 0,
    }


def same_str(a, b) -> np.ndarray:
    """Row-wise exact string equality (missing == missing)."""
    a, b = pd.Series(a, dtype=object).reset_index(drop=True), pd.Series(b, dtype=object).reset_index(drop=True)
    both_na = a.isna() & b.isna()
    return ((a == b) | both_na).to_numpy(bool)


# ------------------------------------------------------------------------------------------------------------ B. recorder
class Recorder:
    """Which column names the Stage 5 code asked the table for: (name, kind, present) -> count.  Names only; a value is never looked at."""

    def __init__(self):
        self.events = collections.Counter()
        self._mute = 0

    def note(self, name, kind, present):
        if not self._mute:
            self.events[(str(name), kind, bool(present))] += 1

    @contextlib.contextmanager
    def mute(self):
        self._mute += 1
        try:
            yield
        finally:
            self._mute -= 1

    @contextlib.contextmanager
    def active(self):
        prev = RecordingFrame._ACTIVE
        RecordingFrame._ACTIVE = self
        try:
            yield self
        finally:
            RecordingFrame._ACTIVE = prev

    def rows(self) -> list:
        return sorted((n, k, p, c) for (n, k, p), c in self.events.items())

    def merge(self, other: "Recorder"):
        self.events.update(other.events)


def _names(key) -> list:
    if isinstance(key, str):
        return [key]
    if isinstance(key, (list, tuple, pd.Index)) and len(key) and all(isinstance(k, str) for k in key):
        return list(key)
    return []


class RecordingFrame(pd.DataFrame):
    """``DataFrame`` that notes ``name in df``, ``df[name]`` and ``df.get(name)``.  Frames made from it (``copy()``, ``df[mask]``, ``concat`` ...) are again
    ``RecordingFrame`` through ``_constructor``; the active recorder is a class attribute, so a derived frame needs no bookkeeping of its own.  Observed (pandas 3.0.5
    and 3.1.0, pinned by a test): attribute access ``df.a`` and ``.loc[:, "a"]`` reach ``__getitem__`` and ARE recorded.  Not recorded (listed statically in
    ``facts/unrecorded_access_*.csv``): ``.loc[:, [names]]``, ``.iloc``, ``.columns`` scans, ``.filter``, ``.items``, ``to_numpy``/``values``, ``apply``,
    ``itertuples``/``iterrows``, ``select_dtypes``."""

    _ACTIVE: Recorder | None = None

    @property
    def _constructor(self):
        return RecordingFrame

    def _note(self, key, kind, present=None):
        rec = RecordingFrame._ACTIVE
        if rec is None:
            return
        cols = self.columns
        for n in _names(key):
            rec.note(n, kind, (n in cols) if present is None else present)

    def __getitem__(self, key):
        self._note(key, "getitem")
        return super().__getitem__(key)

    def __contains__(self, key):
        r = super().__contains__(key)
        self._note(key, "contains", present=r)
        return r

    def get(self, key, default=None):
        self._note(key, "get")
        rec = RecordingFrame._ACTIVE
        if rec is None:
            return super().get(key, default)
        with rec.mute():  # DataFrame.get calls self[key]
            return super().get(key, default)


# ------------------------------------------------------------------------------------------------------- C. code versions
class Version:
    """One code tree (``v2/Preprocess`` of a commit), loaded as the pipeline loads it (``spec_from_file_location``)."""

    def __init__(self, tag: str, pre_dir):
        self.tag = tag
        self.pre_dir = Path(pre_dir).resolve()
        spec = importlib.util.spec_from_file_location(f"v2_recon_stage5_{tag}", self.pre_dir / "05_likelihood_vectors.py")
        self.s5 = importlib.util.module_from_spec(spec)
        before = live_density_modules(self.pre_dir)  # the modules, not their ids: see DensityInjection.__enter__
        spec.loader.exec_module(self.s5)
        # the copies that THIS load created: a Version only owns these (another Version of the same tree alive in the same process is not "its" copy)
        known = {id(m) for m in before}
        self._created = [m for m in live_density_modules(self.pre_dir) if id(m) not in known]
        self.model_path = Path(self.s5.MODEL_PATH)

    def copies(self) -> list:
        return find_density_copies(self)


def _density_target(mod) -> str | None:
    """The function of a ``qso_options`` copy that builds the k-d tree: ``local_density`` (since the rho split) else ``density_prior``."""
    for name in ("local_density", "density_prior"):
        if callable(getattr(mod, name, None)):
            return name
    return None


def _in_tree(m, root: Path) -> bool:
    f = getattr(m, "__file__", None)
    return bool(f) and Path(f).resolve().parent == root


def live_density_modules(root: Path) -> list:
    """Live module objects (any import route) of ``qso_options.py`` in ``root`` that have a density function."""
    return [
        o
        for o in gc.get_objects()
        if isinstance(o, types.ModuleType) and _in_tree(o, root) and Path(o.__file__).name == "qso_options.py" and _density_target(o)
    ]


def find_density_copies(version: Version) -> list:
    """The ``qso_options`` copies of this Version that have a density function: [(label, module, function name)].
    Reached by walking module attributes of Stage 5 (label = attribute path) and, for copies held only elsewhere (a closure, a list), among the module objects
    this Version's own load created (label ``gc:<n>``).  Copies of another Version of the same tree are not this Version's; a copy that appears later is caught
    by ``DensityInjection`` (it compares the live copies before and after the run)."""
    root = version.pre_dir
    found, seen = [], {id(version.s5)}

    def walk(mod, path):
        for k, v in list(vars(mod).items()):
            if isinstance(v, types.ModuleType) and id(v) not in seen and _in_tree(v, root):
                seen.add(id(v))
                if Path(v.__file__).name == "qso_options.py" and _density_target(v):
                    found.append((path + k, v, _density_target(v)))
                walk(v, path + k + ".")

    walk(version.s5, "")
    known = {id(m) for _, m, _ in found}
    n = 0
    for o in version._created:
        if id(o) not in known and _density_target(o):
            n += 1
            found.append((f"gc:{n}", o, _density_target(o)))
    return found


# --------------------------------------------------------------------------------------------------------- D. injections
class FuseInjection:
    """``fuse_many`` -> the stored P for the rows that have one (the first call, which fuses the table's rows); ``used`` is the original function's.
    Later calls (the current code fuses again without the catalogue labels) are left to the original."""

    def __init__(self, s5, stored_P: np.ndarray, has: np.ndarray):
        self.s5, self.P, self.has = s5, _f64(stored_P), np.asarray(has, bool)
        self.calls = 0
        self.swapped = 0

    def __enter__(self):
        self.orig = self.s5.fuse_many
        s = self

        def fuse_many(item_lists, model=None, base_dir=None):
            s.calls += 1
            res = s.orig(item_lists, model, base_dir)
            if s.calls != 1:
                return res
            if len(res) != len(s.P):
                raise ReconError(f"fuse injection: {len(res)} fused rows against {len(s.P)} stored rows")
            out = []
            for i, (p, used) in enumerate(res):
                if s.has[i]:
                    p = {c: float(s.P[i, j]) for j, c in enumerate(CLASSES)}
                    s.swapped += 1
                out.append((p, used))
            return out

        self.s5.fuse_many = fuse_many
        return self

    def __exit__(self, *exc):
        self.s5.fuse_many = self.orig


class DensityInjection:
    """The density function of every ``qso_options`` copy -> ``orig(reference rows + query rows with G = NaN)[reference rows:]`` (see the module doc).

    ``ref``: DataFrame with ``ra``, ``dec``, ``gaia_dr3__phot_g_mean_mag`` (the table whose Gaia rows build the tree).  ``expected_copies`` (int or None):
    the run stops when the number of copies found differs (era: 3).  ``skip``: labels of copies NOT to swap (mutation tests only)."""

    def __init__(self, version: Version, ref: pd.DataFrame, expected_copies: int | None = None, skip=()):
        self.version = version
        self.ref = pd.DataFrame(
            {c: pd.to_numeric(ref[c], errors="coerce").to_numpy(float) for c in ("ra", "dec", "gaia_dr3__phot_g_mean_mag")}
        )
        self.expected, self.skip = expected_copies, set(skip)
        self.calls = collections.Counter()
        self.trees_inside = self.trees_outside = 0
        self._inside = 0

    def __enter__(self):
        copies = self.version.copies()
        self.labels = [lab for lab, _, _ in copies]
        if self.expected is not None and len(copies) != self.expected:
            raise ReconError(f"density injection: {len(copies)} qso_options copies found ({self.labels}), expected {self.expected}")
        # The modules themselves are held until __exit__, not only their ids.  An id is unique only among objects alive at the same time (Python data model: id()); the collector may free
        # an unreachable copy during the run, a late copy can then get its address, and a list of ids takes it for the old one (2.73.0: CI run 51760977004 missed the late copy this way).
        self._live0 = live_density_modules(self.version.pre_dir)
        self._saved = []
        for label, mod, fname in copies:
            if label in self.skip:
                continue
            orig = getattr(mod, fname)
            self._saved.append((mod, fname, orig))
            setattr(mod, fname, self._wrap(orig, label))
        import scipy.spatial as sps

        self._sps, self._tree = sps, sps.cKDTree
        owner = self

        def counting_tree(*a, **k):
            if owner._inside:
                owner.trees_inside += 1
            else:
                owner.trees_outside += 1
            return owner._tree(*a, **k)

        sps.cKDTree = counting_tree
        return self

    def _wrap(self, orig, label):
        ref, owner = self.ref, self

        def swapped(df, *a, **k):
            cols = df.columns
            nq = len(df)
            q = {c: (pd.to_numeric(df[c], errors="coerce").to_numpy(float) if c in cols else np.full(nq, np.nan)) for c in ("ra", "dec")}
            comb = pd.DataFrame(
                {
                    "ra": np.concatenate([ref["ra"].to_numpy(float), q["ra"]]),
                    "dec": np.concatenate([ref["dec"].to_numpy(float), q["dec"]]),
                    "gaia_dr3__phot_g_mean_mag": np.concatenate([ref["gaia_dr3__phot_g_mean_mag"].to_numpy(float), np.full(nq, np.nan)]),
                }
            )
            owner.calls[label] += 1
            owner._inside += 1
            try:
                res = orig(comb, *a, **k)
            finally:
                owner._inside -= 1
            return np.asarray(res)[len(ref):]

        return swapped

    def __exit__(self, exc_type, exc, tb):
        for mod, fname, orig in self._saved:
            setattr(mod, fname, orig)
        self._sps.cKDTree = self._tree
        if exc_type is None:
            known = {id(m) for m in self._live0}
            late = [m for m in live_density_modules(self.version.pre_dir) if id(m) not in known]
            if late:
                raise ReconError(f"density injection: {len(late)} qso_options copies were loaded during the run (not swapped)")
        self._live0 = []

    def info(self) -> dict:
        return {"copies": list(self.labels), "skipped": sorted(self.skip), "calls": dict(self.calls), "trees_inside": self.trees_inside,
                "trees_outside": self.trees_outside}


# ------------------------------------------------------------------------------------------------------------ E. tables
def is_stage5_output(name: str) -> bool:
    return name in STAGE5_OUT_EXACT or name.startswith(STAGE5_OUT_PREFIX)


def build_table(base: pd.DataFrame, evidence: pd.DataFrame | None) -> tuple:
    """Input table of Stage 5 from the stored columns: ``base`` (``objects_blind`` / ``objects`` rows) without the columns Stage 5 itself writes, plus
    ``evidence_json`` for the rows of ``evidence`` (``"[]"`` for the others).  Returns (table, pos, info): ``pos[i]`` = table row of evidence row i (-1: no
    partner = "짝 없음"), ``info``: dropped columns, counts of duplicates."""
    drop = [c for c in base.columns if is_stage5_output(c)]
    t = base.drop(columns=drop).reset_index(drop=True)
    info = {"dropped_output_columns": drop, "n_base_rows": len(t), "n_dup_base_ids": int(t["object_id"].duplicated().sum())}
    if evidence is None:
        t["evidence_json"] = "[]"
        return t, np.zeros(0, int), info
    first = pd.Series(np.arange(len(t)), index=t["object_id"].to_numpy()).groupby(level=0).first()
    pos = first.reindex(evidence["object_id"].to_numpy()).fillna(-1).astype(int).to_numpy()
    ej = np.full(len(t), "[]", dtype=object)
    ok = pos >= 0
    ej[pos[ok]] = evidence["evidence_json"].to_numpy(object)[ok]
    t["evidence_json"] = ej
    info.update(n_evidence_rows=len(evidence), n_unpaired=int((~ok).sum()), n_dup_evidence_ids=int(evidence["object_id"].duplicated().sum()))
    return t, pos, info


def apply_arm(table: pd.DataFrame, arm: str, o_r: np.ndarray | None = None) -> pd.DataFrame:
    """N: unchanged.  S3 / S2: the r-chain columns that do not exist are filled from the stored ``std_mag__*_r`` columns.  O: ``ls_r_mag`` <- ``o_r``."""
    if arm == "N":
        return table
    t = table.copy()
    if arm in ARM_COLUMNS:
        for tgt, src in ARM_COLUMNS[arm]:
            if src in t.columns:
                t[tgt] = t[src]
        return t
    if arm == "O":
        if o_r is None or len(o_r) != len(t):
            raise ReconError("arm O needs one r value per table row")
        t["ls_r_mag"] = _f64(o_r)
        return t
    raise ReconError(f"unknown arm {arm!r}")


def r_chain(version: Version, table: pd.DataFrame) -> np.ndarray:
    """The version's own r chain (``qso_options.r_mag``) of a table."""
    return np.asarray(version.s5.QSO_OPT.r_mag(table), dtype=float)


# ------------------------------------------------------------------------------------------------------------- F. a run
_counter = itertools.count()


def run_stage5(version: Version, table: pd.DataFrame, workdir, *, stored_P=None, has_P=None, density_ref=None, recorder: Recorder | None = None,
               expected_copies: int | None = None, skip_density=()) -> tuple:
    """One ``run()`` of the version on ``table`` (not modified).  ``stored_P`` (n x 3) + ``has_P`` (n bool): inject them as the fusion output.
    ``density_ref``: reference table for the density functions (None: the table's own Gaia rows, as in the original run).  Returns (output frame, info)."""
    s5 = version.s5
    tbl = RecordingFrame(table.copy())
    out = Path(workdir) / f"stage5_out_{os.getpid()}_{next(_counter)}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    info = {"n_rows": len(table)}
    with contextlib.ExitStack() as st:
        if recorder is not None:
            st.enter_context(recorder.active())
        orig_rt = s5.TABLE_IO.read_table
        s5.TABLE_IO.read_table = lambda path, **kw: tbl
        st.callback(setattr, s5.TABLE_IO, "read_table", orig_rt)
        fi = di = None
        if stored_P is not None:
            fi = st.enter_context(FuseInjection(s5, stored_P, has_P))
        if density_ref is not None:
            di = st.enter_context(DensityInjection(version, density_ref, expected_copies, skip_density))
        with contextlib.redirect_stdout(io.StringIO()):
            s5.run("<in-memory>", out, version.model_path, min_confidence=None, field_prior=False)
    if fi is not None:
        info.update(fuse_calls=fi.calls, fuse_swapped=fi.swapped)
    if di is not None:
        info["density"] = di.info()
    try:
        res = pd.read_csv(out, usecols=lambda c: c in OUT_KEEP, dtype={"object_id": str}, low_memory=False, **exact_float_kwargs())
    finally:
        out.unlink(missing_ok=True)
    if len(res) != len(table) or not np.array_equal(res["object_id"].to_numpy(object), table["object_id"].to_numpy(object)):
        raise ReconError("stage 5 output rows are not the input rows")
    return res, info


def assert_clean_env():
    """No ``V2_*`` variable (the CI that made the files had none); the tool stops otherwise."""
    bad = sorted(k for k in os.environ if k.startswith("V2_"))
    if bad:
        raise ReconError(f"V2_* variables set: {bad}")


# ------------------------------------------------------------------------------------------------- the identity of the code that is run
def _git(args, *, cwd=None, git_dir=None, work_tree=None) -> str:
    """One git command, text out; a failure is a ``ReconError`` (never a silent empty answer).  ``autocrlf`` is off so the bytes of a file are what is hashed."""
    cmd = ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false"]
    if git_dir is not None:
        cmd.append(f"--git-dir={git_dir}")
    if work_tree is not None:
        cmd.append(f"--work-tree={work_tree}")
    r = subprocess.run(cmd + list(args), cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise ReconError(f"git {' '.join(args)}: {r.stderr.strip()[:300]}")
    return r.stdout.strip()


def tree_id_of_dir(path, git_dir=None) -> str:
    """The git tree id the files of ``path`` have, found from their bytes (``__pycache__`` and ``*.pyc`` left out, a ``.gitignore`` inside is overridden).

    Why from the bytes: the run says which code it ran by what is in the directory, not by where the directory was said to come from.  Objects are written into
    a throw-away bare repository unless ``git_dir`` is given (the synthetic tests give one to build a commit from the same bytes)."""
    path = Path(path).resolve()
    with tempfile.TemporaryDirectory() as td:
        gd = Path(git_dir) if git_dir is not None else Path(td) / "g"
        if git_dir is None:
            _git(["init", "-q", "--bare", str(gd)])
        _git(["add", "-A", "-f", "--", ".", ":(exclude,glob)**/__pycache__/**", ":(exclude,glob)**/*.pyc"], cwd=path, git_dir=gd, work_tree=path)
        return _git(["write-tree"], cwd=path, git_dir=gd, work_tree=path)


def verify_code_identity(pre_dir, commit: str, repo) -> dict:
    """``pre_dir`` must hold exactly the ``v2/Preprocess`` of ``commit`` (looked up in ``repo``, which must have the commit).  Returns the commit and the tree.

    A full 40-hex commit id is required: a branch name moves (the "current" version is ``origin/main`` AT THE TIME OF THE RUN, so the operator writes the id of that
    moment down), and the check is on bytes: a file edited, added or missing in ``pre_dir`` gives another tree id and the run stops."""
    if not re.fullmatch(r"[0-9a-f]{40}", str(commit)):
        raise ReconError(f"--now-commit must be a full 40-hex commit id, got {commit!r}")
    if _git(["rev-parse", "--verify", f"{commit}^{{commit}}"], cwd=repo) != commit:
        raise ReconError(f"{commit} is not a commit id of {repo}")
    want = _git(["rev-parse", "--verify", f"{commit}:v2/Preprocess"], cwd=repo)
    got = tree_id_of_dir(pre_dir)
    if got != want:
        raise ReconError(f"{pre_dir} is not v2/Preprocess of commit {commit}: its files give tree {got}, the commit has {want}")
    return {"commit": commit, "preprocess_tree": want}


def r_chain_readers(pre_dir) -> list:
    """Every place of a code tree that names an r-chain column or ``MAG_COLUMNS`` (the "닿음" premise: only ``qso_options.r_mag`` reads them)."""
    pat = re.compile(r"ls_r_mag|rMeanPSFMag|sdss_dr18_photoobj__r|MAG_COLUMNS")
    out = []
    for p in sorted(Path(pre_dir).glob("*.py")):
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if pat.search(line):
                out.append((p.name, i, line.strip()[:160]))
    return out

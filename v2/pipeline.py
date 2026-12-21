#!/usr/bin/env python3
"""One-command v2 pipeline: collect -> associate -> integrate -> features ->
evidence -> coarse STAR/GALAXY/QSO -> detailed multi-axis classification.

Examples::

    # Full run for a sky position (queries the survey archives):
    python v2/pipeline.py --ra 188.4155 --dec 9.1751 --radius 0.5 --work runs/ngc4522

    # Re-run classification on already-collected raw catalogs:
    python v2/pipeline.py --raw-dir v2/rawdata --work runs/ngc4522

    # ... keeping only objects within 0.2 arcmin of a position:
    python v2/pipeline.py --raw-dir v2/rawdata --ra 188.4155 --dec 9.1751 --radius 0.2 --work runs/core

    # After a run that lost an archive (the warning and the run_archives_status
    # column of the results say so): ask only the failed key archives again and
    # classify again; add "all" to ask every failed archive.
    python v2/pipeline.py --work runs/ngc4522 --retry-failed

Every stage writes its CSV into ``--work`` so intermediate products stay
inspectable; per-stage wall time is written to ``pipeline_summary.csv``.
``objects_summary.csv`` holds the columns to read first, one row per
independent detected object (``classified_objects.csv`` is the full record).
"""

from __future__ import annotations
import argparse, importlib.util, sys, time
from pathlib import Path
import pandas as pd

V2 = Path(__file__).resolve().parent
PRE = V2 / "Preprocess"
CLS = V2 / "Classifier"
GET = V2 / "Get_data"


def _load(path: Path, name: str):
    if str(path.parent) not in sys.path:
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Raw folders of earlier searches in the same work folder (2.19.0: they were
# never removed, so disk use grew with every new position).  The archive
# cache makes re-collecting a recent position cheap.
KEEP_RAW_FOLDERS = 10


def _coverage(work: Path, raw_dir: Path) -> dict:
    """Write catalog_coverage.json and print the missing-archive warning."""
    mod = _load(V2 / "catalog_coverage.py", "v2_catalog_coverage")
    cov = mod.write(work, raw_dir)
    msg = mod.message(cov)
    if msg:
        print(f"[pipeline] WARNING {msg}", flush=True)
    return cov


def _prune_raw(base: Path, keep: Path, n: int = KEEP_RAW_FOLDERS) -> None:
    import shutil

    try:
        folders = sorted(
            (d for d in base.iterdir() if d.is_dir() and d.name.startswith("ra") and d != keep),
            key=lambda d: d.stat().st_mtime,
            reverse=True,
        )
        for d in folders[max(0, n - 1) :]:
            shutil.rmtree(d, ignore_errors=True)
    except OSError:
        pass


EMPTY_RESULT_COLUMNS = [
    "object_id",
    "designation",
    "ra",
    "dec",
    "catalogs",
    "primary_class",
    "primary_confidence",
    "classification_status",
    "subclass",
    "subclass_tags",
    "subclass_status",
    "run_archives_status",
    "run_archives_missing",
]


def run(
    work: Path,
    raw_dir: Path | None = None,
    ra: float | None = None,
    dec: float | None = None,
    radius: float | None = None,
    min_confidence: float | None = None,
    workers: int = 6,
    field_prior: bool = False,
    retry_failed: str | None = None,
) -> pd.DataFrame:
    """``retry_failed`` ("key" or "all"): do not search again; ask only the failed
    archives (key ones, or all) of the last search in ``work`` again and classify
    again (2.57.0).  The search is the one in ``work/raw`` that ``ra/dec/radius``
    name, else the newest."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    timings = []

    def step(name, fn, *args):
        t = time.monotonic()
        fn(*args)
        timings.append({"stage": name, "seconds": round(time.monotonic() - t, 3)})
        print(f"[pipeline] {name}: {timings[-1]['seconds']} s", flush=True)

    collect = raw_dir is None
    if retry_failed:
        if raw_dir is not None:
            raise ValueError("--retry-failed asks the archives of a search in --work again; it takes no --raw-dir")
        controller = _load(GET / "controller.py", "v2_get_data_controller")
        # the search the results in ``work`` were classified from (catalog_coverage.json)
        prev = (_load(V2 / "catalog_coverage.py", "v2_catalog_coverage").read(work) or {}).get("raw_dir")
        if None not in (ra, dec, radius):
            raw_dir = work / "raw" / controller._tag(ra, dec, radius)
        else:
            # the search these results were classified from, else the newest one
            raw_dir = (
                Path(prev)
                if prev and (Path(prev) / controller.SEARCH_FILE).exists()
                else controller.last_collection(work)
            )
        if raw_dir is None or not Path(raw_dir).is_dir():
            raise ValueError(f"no earlier search with a collection summary in {work / 'raw'}: run the search first")
        cone = controller.read_search(raw_dir) or (None if None in (ra, dec, radius) else (ra, dec, radius))
        if cone is None:
            raise ValueError(f"{raw_dir} has no search.json (a search of an older version): give --ra/--dec/--radius")
        ra, dec, radius = cone
        if not controller.failed_collectors(raw_dir, retry_failed):
            note = (
                f"[retry] no failed {'key ' if retry_failed == 'key' else ''}archives in {raw_dir.name}: nothing to ask again"
                + (" (--retry-failed all asks every failed archive)" if retry_failed == "key" else "")
            )
            # The results in ``work`` are shared by every search of the folder: return them only when they were
            # classified from this search (PR #73 review), else classify this search again without collecting.
            same = bool(prev) and Path(prev).resolve() == Path(raw_dir).resolve()
            if same and (work / "classified_objects.csv").exists():
                print(note, flush=True)
                return pd.read_csv(work / "classified_objects.csv", low_memory=False)
            print(note + f"; classifying {raw_dir.name} again", flush=True)
        else:
            step("retry", controller.retry_failed, raw_dir, ra, dec, radius, workers, retry_failed)
        collect = True  # a search with a centre, not a cone cut of collected files (names.annotate below)
    elif collect:
        if None in (ra, dec, radius):
            raise ValueError("give --raw-dir, or --ra/--dec/--radius to collect")
        controller = _load(GET / "controller.py", "v2_get_data_controller")
        # One raw folder per search position: Stage 1 reads every CSV in the
        # folder, so a shared folder mixed earlier searches into later results.
        raw_dir = work / "raw" / controller._tag(ra, dec, radius)
        step("collect", controller.collect_all, ra, dec, radius, raw_dir, workers)
        _prune_raw(work / "raw", keep=raw_dir)

    rules = PRE / "classification_rules.csv"
    s1 = _load(PRE / "01_source_association.py", "v2_stage1")
    s2 = _load(PRE / "02_integrate_objects.py", "v2_stage2")
    s3 = _load(PRE / "03_extract_features.py", "v2_stage3")
    s4 = _load(PRE / "04_build_evidence.py", "v2_stage4")
    s5 = _load(PRE / "05_likelihood_vectors.py", "v2_stage5")
    prep = _load(CLS / "01_prepare_input.py", "v2_classifier_prepare")
    control = _load(CLS / "control.py", "v2_classifier_control")

    step("1_associate", s1.run, Path(raw_dir), work / "source_association.csv")
    if pd.read_csv(work / "source_association.csv", nrows=1).empty:
        # Nothing detected (empty sky patch, tiny radius, or every archive
        # down): an empty result, not a failure of the later stages.
        out = pd.DataFrame(columns=EMPTY_RESULT_COLUMNS)
        coverage = _coverage(work, raw_dir)
        out = _load(V2 / "catalog_coverage.py", "v2_catalog_coverage").annotate(out, coverage)
        out = _load(V2 / "object_position.py", "v2_object_position").apply(out, pd.DataFrame())
        _load(PRE / "table_io.py", "v2_table_io").write_table(out, work / "classified_objects.csv")  # = out.to_csv(..., index=False) (2.69.1)
        _load(V2 / "summary.py", "v2_summary").write(out, work)
        pd.DataFrame(timings).to_csv(work / "pipeline_summary.csv", index=False)
        print("[pipeline] 0 objects: no detections in the search area", flush=True)
        return out
    step("2_integrate", s2.run, work / "source_association.csv", Path(raw_dir), work / "integrated_objects.csv")
    step("3_features", s3.run, work / "integrated_objects.csv", rules, work / "features.csv")
    step("4_evidence", s4.run, work / "features.csv", rules, work / "evidence.csv")
    step(
        "5_coarse",
        s5.run,
        work / "evidence.csv",
        work / "likelihood_vectors.csv",
        s5.MODEL_PATH,
        min_confidence,
        field_prior,
    )
    step("6_prepare", prep.run, work / "likelihood_vectors.csv", work / "classifier_input.csv")
    step("7_classify", control.run, work / "classifier_input.csv", work / "classified_objects.csv")

    # Real catalogue designations instead of the run-local OBJ ids; fragments
    # of one large galaxy grouped under it; with a centre, distance from it
    # (and, for already-collected data, the cone cut).
    names = _load(V2 / "designations.py", "v2_designations")
    hosts = _load(V2 / "host_groups.py", "v2_host_groups")
    assoc = pd.read_csv(work / "source_association.csv", low_memory=False, dtype={"catalog_object_id": "string"})
    table_io = _load(PRE / "table_io.py", "v2_table_io")
    out = names.annotate(table_io.read_table(work / "classified_objects.csv"), assoc)
    out = hosts.consolidate(out, names.PRIORITY)
    # Pan-STARRS1 duplicates / fragments of small galaxies (2.34.0).
    out = hosts.attach_ps1_fragments(out, assoc)
    # Faint LS fragments carrying the galaxy's survey rows, and survey rows
    # the LS imaging does not confirm, on small galaxies (2.41.0).
    out = hosts.attach_galaxy_fragments(out)
    # Single-survey artefacts in the halo of bright stars (2.35.0).
    out = hosts.attach_bright_star_artifacts(out)
    if out.n_components.gt(0).any():  # hosts may have inherited a nucleus spectrum
        out = _load(CLS / "subclass.py", "v2_subclass").annotate(out)
    out = names.annotate(out, assoc, None if None in (ra, dec) else (ra, dec), None if collect else radius)
    # Pan-STARRS1-only rows that the deeper Legacy Surveys imaging does not
    # confirm: likely artefacts or transients (2.30.0, detection_quality.py).
    out = _load(V2 / "detection_quality.py", "v2_detection_quality").apply(out)
    # Radio-only objects: catalogue artefacts, lobes of radio galaxies or
    # optically faint radio AGN (2.31.0, radio_sources.py).
    out = _load(V2 / "radio_sources.py", "v2_radio_sources").apply(out)
    # Galaxy cluster membership from cluster catalogues (2.32.0, clusters.py).
    out = _load(V2 / "clusters.py", "v2_clusters").apply(out, raw_dir)
    # Archives this search could not reach, and the high-confidence objects
    # (spectroscopically confirmed or above the real-sky purity threshold)
    # (2.36.0, catalog_coverage.py / high_confidence.py).
    coverage = _coverage(work, raw_dir)
    out = _load(V2 / "high_confidence.py", "v2_high_confidence").apply(out, coverage)
    # The same information inside the tables, for whoever gets only the CSV (2.57.0).
    out = _load(V2 / "catalog_coverage.py", "v2_catalog_coverage").annotate(out, coverage)
    # The printed position, last: V2_OBJECT_POSITION=best (default off) shows the most precise member's position instead of the anchor's.  Everything above ran on the anchor
    # position, so labels, probabilities, names, distances and the object set are those of the default run (object_position.py, LITERATURE_OBJECT_POSITION_2026-11-28.md).
    out = _load(V2 / "object_position.py", "v2_object_position").apply(out, assoc)
    table_io.write_table(out, work / "classified_objects.csv")  # = out.to_csv(..., index=False), byte for byte (2.69.1)
    # The columns a user reads first, one row per independent detected object;
    # galaxy parts and NED/SIMBAD-only entries apart (2.54.0, summary.py).
    counts = _load(V2 / "summary.py", "v2_summary").write(out, work)

    summary = pd.DataFrame(timings)
    summary.to_csv(work / "pipeline_summary.csv", index=False)
    print(
        f"[pipeline] {len(out)} objects; primary classes {out.primary_class.value_counts().to_dict()}; "
        f"high confidence {int(out.high_confidence.sum())}; "
        f"total {summary.seconds.sum():.1f} s -> {work / 'classified_objects.csv'}",
        flush=True,
    )
    print(
        f"[pipeline] summary: {counts['objects']} objects -> {work / 'objects_summary.csv'} "
        f"(+{counts['galaxy_parts']} galaxy parts in classified_objects.csv, "
        f"+{counts['literature_only']} literature-only entries -> literature_only_entries.csv)",
        flush=True,
    )
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--work", type=Path, required=True, help="output directory for all stage products")
    p.add_argument("--raw-dir", type=Path, help="use already-collected raw catalog CSVs instead of querying")
    p.add_argument("--ra", type=float, help="ICRS RA in degrees")
    p.add_argument("--dec", type=float, help="ICRS Dec in degrees")
    p.add_argument(
        "--radius", type=float, help="cone radius in arcminutes (with --raw-dir: keep only objects inside it)"
    )
    p.add_argument(
        "--min-confidence",
        type=float,
        help="coarse abstention threshold; higher = fewer but more reliable labels "
        "(e.g. 0.8: ~94%% accuracy at ~73%% coverage on faint DESI objects)",
    )
    p.add_argument("--workers", type=int, default=6, help="parallel archive queries during collection")
    p.add_argument(
        "--field-prior",
        action="store_true",
        help="re-weight coarse classes by this field's EM-estimated class mix (off by default)",
    )
    p.add_argument(
        "--retry-failed",
        nargs="?",
        const="key",
        choices=("key", "all"),
        help="do not search again: ask only the archives that failed in the last search in --work "
        "(default 'key': the archives the classification rests on; 'all': every failed one) and classify "
        "again.  The search is the one --ra/--dec/--radius name, else the newest in WORK/raw",
    )
    a = p.parse_args()
    if a.retry_failed and a.raw_dir is not None:
        p.error("--retry-failed takes no --raw-dir (it asks the archives of a search in --work again)")
    if a.retry_failed and (a.ra is None) != (a.dec is None):
        p.error("give both --ra and --dec")
    if a.retry_failed:
        if a.radius is not None and a.radius <= 0:
            p.error("--radius must be > 0")
        if a.radius is not None and None in (a.ra, a.dec):
            p.error("--radius needs --ra and --dec")
        if (a.ra is not None) and a.radius is None:
            p.error("give all of --ra/--dec/--radius to name the search to retry, or none for the newest")
        try:
            run(a.work, None, a.ra, a.dec, a.radius, a.min_confidence, max(1, a.workers), a.field_prior, a.retry_failed)
        except ValueError as exc:
            p.error(str(exc))
        return
    if a.raw_dir is None and None in (a.ra, a.dec, a.radius):
        p.error("give --raw-dir, or all of --ra/--dec/--radius")
    if (a.ra is None) != (a.dec is None):
        p.error("give both --ra and --dec")
    if a.radius is not None and a.radius <= 0:
        p.error("--radius must be > 0")
    if a.radius is not None and a.ra is None:
        p.error("--radius needs --ra and --dec (the centre of the area to keep)")
    run(a.work, a.raw_dir, a.ra, a.dec, a.radius, a.min_confidence, max(1, a.workers), a.field_prior)


def exit_now(code: int = 0) -> None:
    """Exit after a finished run without interpreter teardown.  All outputs are
    written and closed by then.  Teardown after a run with archive queries
    segfaulted in CI after the results were written (scientific
    cross-validation, compact-pulsar shard, twice), also with no Python
    thread left alive, i.e. in a C extension's cleanup.  Callers use this
    only after success; errors still raise and exit normally."""
    import os

    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
    exit_now(0)

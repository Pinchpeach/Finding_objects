#!/usr/bin/env python3
"""Find objects from another program: one command, the answer as JSON or CSV on standard output (2.74.0).

    python v2/find.py "QSO, r < 21, P(QSO) > 0.9" --target "NGC 4522" --radius 5
    python v2/find.py "white dwarf" --results runs/ngc4522 --sort G --format csv --out wd.csv
    find-objects ...                       (the same command in the packaged app; no Python needed)

It asks what the "Find objects" window asks (the same conditions, catalogues and order: app/find_objects.py) and needs no
window system.  How to call it, the fields of the answer and examples: v2/COMMAND_LINE.md.

What a calling program can rely on:

* Standard output holds the answer and nothing else, in UTF-8 (JSON is plain ASCII, so that a caller that reads it in the
  Windows code page gets the same text).  Progress and warnings go to standard error.
* Exit code 0: complete answer, also when no object fits.  2: the request cannot be used; nothing was searched and nothing is
  on standard output.  3: there is an answer but it is incomplete: a target failed, or an archive the classification rests on
  did not answer ("searches" says which).  1: any other error.
* An object without the value a condition asks for is not in the answer, but it is counted ("cannot_be_judged").
* 64-bit identifiers (Gaia, SDSS, ...) are text, because a JSON number loses their last digits in most languages.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

V2 = Path(getattr(sys, "_MEIPASS", "")) / "v2" if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
sys.path.insert(0, str(V2 / "app"))
PIPELINE = V2 / "pipeline.py"
PARENT = "FIND_OBJECTS_PARENT"  # environment of the search process: the process it belongs to
SCHEMA = 1  # raised when a field of the JSON answer changes its meaning or goes away
MAX_RADIUS_ARCMIN = 30.0  # = qt_app.MAX_QUERY_ARCMIN, the largest cone the collectors were exercised with
RECORD = "find_search.json"  # in a kept search: what was searched, for --reuse
OK, ERROR, BAD_REQUEST, INCOMPLETE = 0, 1, 2, 3


class RequestError(ValueError):
    """The request cannot be used; the message is for the person who wrote it."""


@dataclass
class Answer:
    info: dict  # the JSON answer without "objects"
    table: object  # DataFrame: the objects found, sorted, with the columns of the window's CSV file
    lines: list[str] = field(default_factory=list)  # the same information in words, for standard error

    @property
    def exit_code(self) -> int:
        return OK if self.info["complete"] else INCOMPLETE

    def json(self) -> str:
        return json.dumps({**self.info, "objects": records(self.table)}, indent=1, allow_nan=False)


def records(tab) -> list[dict]:
    """The rows as JSON values: no value -> null, numpy numbers -> numbers."""

    def value(v):
        v = v.item() if hasattr(v, "item") else v
        if v is None or (isinstance(v, float) and not math.isfinite(v)):
            return None
        return v if isinstance(v, (bool, int, float, str)) else str(v)

    names = [str(c) for c in tab.columns]
    rows = tab.astype(object).where(tab.notna(), None)
    return [dict(zip(names, map(value, row))) for row in rows.itertuples(index=False, name=None)]


# ------------------------------------------------------------------------------------------------------- searching


def _coverage():
    import importlib.util

    spec = importlib.util.spec_from_file_location("v2_catalog_coverage", V2 / "catalog_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def worker_command() -> list[str]:
    """Program and first arguments that run the pipeline in a process of its own (``program`` below)."""
    return [sys.executable, *([] if getattr(sys, "frozen", False) else [str(V2 / "find.py")]), "--pipeline"]


def search(ra: float, dec: float, radius: float, work: Path, workers: int, log) -> None:
    """One search of the sky; its files go into ``work``.  A process of its own, as in the app: a crash inside a C library ends
    that target only.  Its output comes through a pipe of ours, not the caller's, so a caller that stops this command does not
    wait for the search; the search ends too, however this command ended (``_end_with``)."""
    cmd = [
        *worker_command(),
        "--work",
        str(work),
        "--ra",
        f"{ra:.7f}",
        "--dec",
        f"{dec:.7f}",
        "--radius",
        f"{radius:.6f}",
    ]
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", PARENT: str(os.getpid())}
    last: deque[str] = deque(maxlen=5)
    proc = subprocess.Popen(
        [*cmd, "--workers", str(workers)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
    )
    try:
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                last.append(line)
                log(line)
    except BaseException:  # stopped by the caller (Ctrl+C, or SIGTERM: main program below)
        proc.kill()
        raise
    finally:
        proc.stdout.close()
        proc.wait()
    if proc.returncode:
        raise RuntimeError(f"the search ended with code {proc.returncode}: " + " / ".join(last))


def _end_with(pid: int) -> None:
    """End this process as soon as process ``pid`` is gone.  Without it a search whose command was killed (Windows: terminated)
    went on asking the archives for minutes: it notices the closed pipe only in one of its threads."""
    if os.name == "nt":
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0xFFFFFFFF)  # INFINITE
    else:
        while os.getppid() == pid:
            time.sleep(0.5)
    os._exit(ERROR)


@contextmanager
def _only_one(folder: Path, log):
    """Two calls for the same kept search do not write into one folder at the same time: the second waits.  The lock is the
    operating system's, so it is gone when its process is, however that ended."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".find.lock", "a+b") as f:
        if os.name == "nt":
            import msvcrt

            def take():
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

        else:
            import fcntl

            def take():
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

        said = False
        while True:
            try:
                take()
                break
            except OSError:
                if not said:
                    log(f"another call is searching into {folder}: waiting for it")
                    said = True
                time.sleep(0.5)
        yield


def _reusable(folder: Path, want: dict, hours: float) -> bool:
    """A kept search of the same place and size, made by this version, complete, and not older than ``hours``."""
    try:
        have = json.loads((folder / RECORD).read_text(encoding="utf-8"))
        age = time.time() - float(have["finished"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    same = all(have.get(k) == v for k, v in want.items())
    return (
        same
        and have.get("complete") is True
        and 0 <= age <= hours * 3600
        and (folder / "classified_objects.csv").is_file()
    )


# --------------------------------------------------------------------------------------------------------- the answer


def _dataset(text: str, known) -> str:
    """The catalogue a caller means: its name, its column prefix, or a part of the name that only one has."""
    import find_objects as fo

    t = text.strip().lower()
    exact = [d for d in known if t in (d.lower(), fo.prefix(d))]
    part = exact or [d for d in known if t and t in d.lower()]
    if len(part) == 1:
        return part[0]
    if part:
        raise RequestError(f'"{text}" fits more than one catalogue: {", ".join(part)}.')
    raise RequestError(f'There is no catalogue "{text}". Known: {", ".join(known)}.')


def _targets(targets) -> list[tuple[str, float, float]]:
    """Every name looked up before the first search: a misspelt one is reported now, not after hours of searching."""
    import positions

    out = []
    for name in dict.fromkeys(t.strip() for t in targets if t.strip()):
        where = positions.parse_coordinates(name)
        if where is None:
            try:
                where = positions.resolve(name)
            except Exception as exc:  # unknown name, or no network
                raise RequestError(f"Could not find the position of {name}: {exc}") from None
        out.append((name, *where))
    return out


def find(
    conditions: str = "",
    *,
    targets=(),
    radius: float = 3.0,
    results=(),
    datasets=(),
    in_all_datasets: bool = False,
    galaxy_parts: bool = False,
    literature_only: bool = False,
    sort: str = "separation",
    descending: bool = False,
    limit: int | None = None,
    work: Path | None = None,
    reuse_hours: float = 0.0,
    workers: int = 6,
    log=lambda line: None,
) -> Answer:
    """The objects that fulfil ``conditions``: around ``targets`` (names or coordinates, searched one after the other), or in
    ``results`` (classified_objects.csv files of earlier searches, or their folders).  See the module text."""
    import app_paths
    import find_objects as fo
    import pandas as pd
    from results_file import read_results

    if bool(targets) == bool(results):
        raise RequestError("Say where to look: either targets or results.")
    if targets and not 0 < radius <= MAX_RADIUS_ARCMIN:
        raise RequestError(f"The radius must be above 0 and at most {MAX_RADIUS_ARCMIN:g} arcmin.")
    if reuse_hours and work is None:
        raise RequestError("Only kept searches can be used again: give the folder they are in (--work).")
    if limit is not None and limit < 0:
        raise RequestError("The limit must not be negative.")
    paths = [p / "classified_objects.csv" if p.is_dir() else p for p in map(Path, results)]
    for p in paths:
        if not p.is_file():
            raise RequestError(f"There is no results file {p}.")

    def understand(columns, known):
        try:
            parsed = fo.parse(conditions, columns)
            return parsed, fo.find_field(sort, columns), [_dataset(d, known) for d in datasets]
        except fo.FindError as exc:
            raise RequestError(str(exc)) from None

    cov = _coverage()
    searches: list[dict] = []
    tables: list[tuple[str | None, object]] = []
    if results:
        for p in paths:
            try:
                df = read_results(p)
            except Exception as exc:  # not a results table
                raise RequestError(f"Could not read {p}: {exc}") from None
            if "primary_class" not in df:
                raise RequestError(
                    f"{p} is not a results table (classified_objects.csv): it has no column primary_class."
                )
            tables.append((str(p) if len(paths) > 1 else None, df))
            searches.append({"target": None, "results": str(p), "entries": len(df), **_archives(cov, p.parent, df)})
        columns = list(dict.fromkeys(c for _, df in tables for c in df.columns))
        known = list(dict.fromkeys(d for _, df in tables for d in fo.dataset_counts(df)))
        wanted, order, sets = understand(columns, list(dict.fromkeys([*known, *fo.DATASETS])))
    else:
        wanted, order, sets = understand(fo._summary().COLUMNS, list(fo.DATASETS))
        places = _targets(targets)
        temporary = (
            tempfile.TemporaryDirectory(prefix="find_objects_", ignore_cleanup_errors=True) if work is None else None
        )
        base = Path(temporary.name if temporary else work).expanduser()
        try:
            for i, (name, ra, dec) in enumerate(places, 1):
                log(f"[find] {name} ({i} of {len(places)}): RA {ra:.5f}, Dec {dec:+.5f}, radius {radius:g} arcmin")
                entry = {"target": name, "ra": ra, "dec": dec, "radius_arcmin": radius}
                want = {
                    "ra": round(ra, 7),
                    "dec": round(dec, 7),
                    "radius_arcmin": radius,
                    "version": app_paths.version(),
                }
                folder = base / f"{fo.file_stem(name)}_r{radius:g}arcmin"
                try:
                    with _only_one(folder, log):
                        reused = reuse_hours > 0 and _reusable(folder, want, reuse_hours)
                        if reused:
                            log(f"[find] {name}: using the search kept in {folder}")
                        else:
                            (folder / RECORD).unlink(missing_ok=True)
                            search(ra, dec, radius, folder, workers, log)
                        df = read_results(folder / "classified_objects.csv")
                        state = _archives(cov, folder, df)
                        if not reused:
                            record = {**want, "finished": time.time(), "complete": state["status"] == "complete"}
                            (folder / RECORD).write_text(json.dumps(record), encoding="utf-8")
                except (OSError, RuntimeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
                    searches.append({**entry, "status": "failed", "message": str(exc)})
                    continue
                kept = {} if temporary else {"results": str(folder / "classified_objects.csv"), "reused": reused}
                searches.append({**entry, "entries": len(df), **kept, **state})
                tables.append((name, df))
        finally:
            if temporary:
                temporary.cleanup()

    found = fo.Finding(wanted, sets if in_all_datasets else (), galaxy_parts, literature_only)
    for name, df in tables:
        found.add(name, df)
    rows = found.rows()
    if not len(rows) and tables:  # the columns are the same whether or not an object fits
        name, df = tables[0]
        rows = df.iloc[:0].copy()
        if name is not None:
            rows.insert(0, "search_target", "")
    n = len(rows)
    if len(rows.columns):
        rows = fo.sort(rows, order, descending).head(n if limit is None else limit)
        rows = fo.table(rows, [*(c.field for c in wanted), order], sets)
    info = {
        "schema": SCHEMA,
        "version": app_paths.version(),
        "conditions": conditions,
        "understood_as": fo.describe(wanted),
        "sorted_by": f"{order.label}, {'high to low' if descending else 'low to high'}",
        "datasets": sets,
        "complete": bool(tables) and all(s["status"] not in ("failed", "key_archives_missing") for s in searches),
        "searches": searches,
        "n_found": n,
        "n_returned": len(rows),
        "cannot_be_judged": {"n": found.n_undecided, "no_value_of": found.undecided},
        "left_out": found.hidden,
        "in_more_than_one_search": found.repeats,
    }
    lines = [f"Finds: {info['understood_as']}", f"{n:,} objects found, sorted by {info['sorted_by']}{found.notes()}"]
    lines += [f"! {s['target'] or s['results']}: {s['message']}" for s in searches if s.get("message")]
    return Answer(info, rows, lines)


def _archives(cov, folder: Path, df) -> dict:
    """Whether every archive answered in the search these results come from."""
    c = cov.read(folder)
    if c is None and len(df) and cov.COL_STATUS in df:  # only the table was passed on
        missing = str(df[cov.COL_MISSING].iloc[0]) if df[cov.COL_MISSING].notna().iloc[0] else ""
        return {
            "status": str(df[cov.COL_STATUS].iloc[0]),
            "message": f"Unavailable archives: {missing}" if missing else "",
        }
    return {"status": cov.status(c), "message": cov.message(c)}


# ------------------------------------------------------------------------------------------------------ the command


def lists() -> dict:
    """What conditions, --sort and --dataset can be written with."""
    import find_objects as fo

    fields = {**fo.FIELDS, **fo.BANDS}
    return {
        "schema": SCHEMA,
        # "z" alone is refused (redshift or band?), so the band is listed under the name that is understood
        "fields": [
            {"name": "zmag" if f.key == "z" else f.key, "meaning": f.label, "kind": f.kind} for f in fields.values()
        ],
        "classes": sorted(set(fo.CLASS_WORDS.values())),
        "datasets": [{"name": d, "column_prefix": f"{fo.prefix(d)}__"} for d in fo.DATASETS],
    }


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="find-objects" if getattr(sys, "frozen", False) else "find.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "conditions", nargs="?", default="", help='for example "QSO, r < 21, P(QSO) > 0.9"; none: every object'
    )
    g = p.add_argument_group("where to look (one of the two)")
    g.add_argument(
        "--target", action="append", default=[], metavar="TEXT", help="a name or coordinates; can be repeated"
    )
    g.add_argument("--targets-file", metavar="FILE", help="one target per line; - reads standard input")
    g.add_argument("--radius", type=float, default=3.0, metavar="ARCMIN", help="radius of every search (default 3)")
    g.add_argument(
        "--results",
        action="append",
        default=[],
        metavar="PATH",
        help="earlier results: a classified_objects.csv or its folder",
    )
    g = p.add_argument_group("the answer")
    g.add_argument(
        "--dataset",
        action="append",
        default=[],
        metavar="NAME",
        help="add every column of this catalogue; can be repeated",
    )
    g.add_argument("--in-all-datasets", action="store_true", help="only objects that every --dataset has")
    g.add_argument("--sort", default="separation", metavar="FIELD", help="default: separation from the search centre")
    g.add_argument("--descending", action="store_true")
    g.add_argument("--limit", type=int, metavar="N", help="the first N after sorting")
    g.add_argument("--galaxy-parts", action="store_true", help="also the parts of large galaxies")
    g.add_argument("--literature-only", action="store_true", help="also entries known only from NED / SIMBAD")
    g.add_argument("--format", choices=("json", "csv"), default="json")
    g.add_argument("--out", type=Path, metavar="FILE", help="write the answer to this file (replaced if it is there)")
    g = p.add_argument_group("searching")
    g.add_argument(
        "--work",
        type=Path,
        metavar="FOLDER",
        help="keep the searches here (default: they are deleted after the answer)",
    )
    g.add_argument(
        "--reuse",
        type=float,
        default=0.0,
        metavar="HOURS",
        help="use a complete search kept in --work that is not older",
    )
    g.add_argument("--workers", type=int, default=6, help="archives asked at the same time (default 6)")
    g.add_argument("--quiet", action="store_true", help="no progress on standard error")
    p.add_argument(
        "--list", action="store_true", help="the fields, classes and catalogues that can be written, as JSON"
    )
    p.add_argument("--version", action="store_true")
    return p


def _write(text: bytes, path: Path) -> None:
    """Whole or not at all: a program that watches for the file never reads half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    answer_to, sys.stdout = sys.stdout, sys.stderr  # whatever a library prints is not part of the answer
    try:
        say = lambda line: print(line, file=sys.stderr, flush=True)
        if a.version:
            import app_paths

            text = app_paths.version() + "\n"
        elif a.list:
            text = json.dumps(lists(), indent=1) + "\n"
        else:
            names = list(a.target)
            if a.targets_file:
                raw = sys.stdin.buffer.read() if a.targets_file == "-" else Path(a.targets_file).read_bytes()
                names += re.split(r"\r?\n", raw.decode("utf-8-sig"))
            ans = find(
                a.conditions,
                targets=[n for n in names if n.strip()],
                radius=a.radius,
                results=a.results,
                datasets=a.dataset,
                in_all_datasets=a.in_all_datasets,
                galaxy_parts=a.galaxy_parts,
                literature_only=a.literature_only,
                sort=a.sort,
                descending=a.descending,
                limit=a.limit,
                work=a.work,
                reuse_hours=a.reuse,
                workers=max(1, a.workers),
                log=(lambda line: None) if a.quiet else say,
            )
            for line in ans.lines:
                say(line)
            csv = a.format == "csv"
            text = (
                (ans.table.to_csv(index=False, lineterminator="\n") if len(ans.table.columns) else "")
                if csv
                else ans.json() + "\n"
            )
            if a.out:
                _write(text.encode("utf-8"), a.out.expanduser())
                say(f"written: {a.out}")
                return ans.exit_code
        answer_to.buffer.write(text.encode("utf-8"))
        answer_to.flush()
        return OK if a.version or a.list else ans.exit_code
    except (RequestError, UnicodeDecodeError) as exc:
        print(f"find-objects: {exc}", file=sys.stderr)
        return BAD_REQUEST
    except OSError as exc:
        print(f"find-objects: {exc}", file=sys.stderr)
        return ERROR
    finally:
        sys.stdout = answer_to


def program() -> int:
    """The command, or with ``--pipeline`` first the search process of one (v2/pipeline.py with its own arguments)."""
    if len(sys.argv) > 1 and sys.argv[1] == "--pipeline":
        import importlib.util

        if os.environ.get(PARENT, "").isdigit():
            threading.Thread(target=_end_with, args=(int(os.environ[PARENT]),), daemon=True).start()
        spec = importlib.util.spec_from_file_location("v2_pipeline", PIPELINE)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        sys.argv = ["pipeline.py", *sys.argv[2:]]
        pipeline.main()
        pipeline.exit_now(0)  # results are written; skip interpreter teardown (pipeline.exit_now)
    import signal

    # a caller's "terminate" also ends the search and removes its temporary files
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    return main()


if __name__ == "__main__":
    raise SystemExit(program())

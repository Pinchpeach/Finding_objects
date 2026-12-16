#!/usr/bin/env python3
"""Structural facts for the offline reconstruction test (no stored value is opened).

Reads only: the commit/tree history of ``validation-data`` (a bare repository fetched with
``git fetch --filter=blob:none``), the recursive tree listing of the snapshot commit (blob ids and sizes),
the workflow-run lists of the two independent-field workflows, and the static column names that the Stage 5
code of a given tree reads.  Writes the CSV files of ``facts/``.

    facts_probe.py --git-dir vd.git --tree-json tree_recursive.json --runs-a runs_a.json --runs-b runs_b.json \
                   --era-dir era_tree/v2/Preprocess --now-dir v2/Preprocess --out facts/

``--git-dir`` is used with ``git log`` / ``rev-parse`` / ``ls-tree`` only (tree objects, never a blob), so a
blob:none clone needs no further download.
"""
from __future__ import annotations

import argparse
import ast
import collections
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # v2/benchmark: run_info
import run_info as RI  # noqa: E402

SETS = ("independent_fields", "independent_fields_b")
KINDS = ("objects_blind_evidence.csv.gz", "objects_evidence.csv.gz", "objects_blind.csv.gz", "objects.csv.gz", "qso_options_blind.csv.gz")
STAGE5_FILES = (
    "05_likelihood_vectors.py", "qso_options.py", "nir_star.py", "bgs_galaxy.py", "sparse_priors.py", "table_io.py",
    "ls_gbm.py", "fusion_weights.json", "fusion_weights_gbm.npz", "ls_gbm_model.npz",
)
NOW_FILES = STAGE5_FILES + (
    "faint_class_prior.py", "agn_host.py", "lowlat_qso.py", "class_prior.py", "ls_bands.py", "gaia_assumptions.py", "coarse_gbm.py",
)
SIBLING_DIRS = ("Get_data", "Classifier")  # v2/ code directories next to Preprocess whose trees are recorded (Stage 5 reads none of them)
COLUMN_LITERAL = re.compile(r"[A-Za-z0-9_]+__[A-Za-z0-9_]+")
NAMED = {"ra", "dec", "catalogs", "evidence_json", "host_elliptical_radius", "object_id"}
NAMED_RE = re.compile(r"(ls_|std_|wise_|prior_|gal_|n_)[a-z0-9_]+")


def git(git_dir, *a):
    return subprocess.run(["git", "--git-dir", str(git_dir), *a], capture_output=True, text=True, check=True).stdout.strip()


def last_data_commits(git_dir):
    """(set, field, kind) -> (commit, date, first parent) of the last commit that added or modified the file."""
    log = git(git_dir, "log", "--no-renames", "--name-status", "--format=C %H %cI %P", "validation-data", "--",
              "v2/benchmark/independent_fields", "v2/benchmark/independent_fields_b")
    last, cur = {}, None
    for line in log.splitlines():
        if line.startswith("C "):
            parts = line.split(" ")
            cur = (parts[1], parts[2], parts[3] if len(parts) > 3 else "")
        elif line.strip() and cur:
            st, path = line.split("\t", 1)
            m = re.match(r"v2/benchmark/(independent_fields|independent_fields_b)/([^/]+)/([^/]+)$", path)
            if m and m.group(3) in KINDS and st in ("A", "M"):
                last.setdefault((m.group(1), m.group(2), m.group(3)), cur)
    return last


def write(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def static_columns(src_dir, files):
    """Column-like string constants (docstrings excluded) of the Stage 5 modules: {name: sorted files}.  A LOWER bound of what the code reads."""
    out = collections.defaultdict(set)
    for name in files:
        p = Path(src_dir) / name
        if not p.exists() or p.suffix != ".py":
            continue
        tree = ast.parse(p.read_text())
        docs = set()
        for n in ast.walk(tree):
            body = getattr(n, "body", None)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and body and isinstance(body[0], ast.Expr):
                v = getattr(body[0], "value", None)
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    docs.add(id(v))
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                s = n.value
                if COLUMN_LITERAL.fullmatch(s) or s in NAMED or NAMED_RE.fullmatch(s):
                    out[s].add(name)
            elif isinstance(n, ast.JoinedStr):
                s = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
                if "__" in s:
                    out["f:" + s].add(name)
    return out


DF_METHODS = frozenset(dir(__import__("pandas").DataFrame))
WHOLE_TABLE = {"to_dict", "iterrows", "itertuples", "items", "to_numpy", "values", "apply", "applymap", "pipe", "select_dtypes", "pop", "drop", "rename", "eval", "query"}  # on a table name
WHOLE_TABLE_ANY = {"to_dict", "iterrows", "itertuples", "select_dtypes"}  # DataFrame-only names: flagged whatever the variable is called


def _table_names(fn):
    """Names that are tables in a function: parameters called ``df`` or annotated ``pd.DataFrame`` (the Stage 5 modules name their table ``df``)."""
    names = set()
    for a in fn.args.args + fn.args.kwonlyargs:
        ann = ast.unparse(a.annotation) if a.annotation is not None else ""
        if a.arg == "df" or "DataFrame" in ann:
            names.add(a.arg)
    return names


def unrecorded_paths(src_dir, files):
    """Static list of the table accesses a name-recording DataFrame subclass (``__contains__``, ``__getitem__``, ``get``) does not see:
    ``.columns``, ``.filter(``, ``.loc[...]``, attribute-style column access (``df.name`` with ``name`` not a DataFrame method), and whole-table
    reads (``to_dict``, ``iterrows``, ``values``, ``apply`` ...).  Rows: (file, line, category, expression, source line).  An AST scan: it sees
    the literal code, not what runs."""
    rows = []
    for name in files:
        p = Path(src_dir) / name
        if not p.exists() or p.suffix != ".py":
            continue
        text = p.read_text()
        lines = text.splitlines()
        tree = ast.parse(text)
        tables_in = {}
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nm = _table_names(fn)
                if nm:
                    for n in ast.walk(fn):
                        tables_in[id(n)] = tables_in.get(id(n), set()) | nm
        for n in ast.walk(tree):
            if not isinstance(n, ast.Attribute):
                continue
            tabs = tables_in.get(id(n), set())
            on_table = isinstance(n.value, ast.Name) and (n.value.id in tabs or n.value.id == "df")  # ``df`` is the table name of the Stage 5 modules, also for locals
            cat = None
            if n.attr == "columns":
                cat = "columns"
            elif n.attr == "filter":
                cat = "filter"
            elif n.attr in ("loc", "iloc", "at", "iat", "ix"):
                cat = "indexer_" + n.attr
            elif on_table and n.attr not in DF_METHODS:
                cat = "attribute_column"
            elif on_table and n.attr in WHOLE_TABLE:
                cat = "whole_table"
            elif n.attr in WHOLE_TABLE_ANY:
                cat = "whole_table"
            if cat:
                rows.append((name, n.lineno, cat, ast.unparse(n)[:60], lines[n.lineno - 1].strip()[:110]))
    return sorted(rows)


def stored_counts(replay_facts_dir):
    """{(set, column): n fields of objects_blind that have the column} from the committed column inventory of replay_facts/."""
    counts = {}
    for s in SETS:
        p = Path(replay_facts_dir) / s / "columns_by_kind.csv"
        for r in csv.DictReader(open(p)):
            if r["kind"] == "objects_blind":
                counts[(s, r["column"])] = int(r["n_fields_with_column"])
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--git-dir", required=True)
    ap.add_argument("--tree-json", required=True)
    ap.add_argument("--runs-a", required=True)
    ap.add_argument("--runs-b", required=True)
    ap.add_argument("--era-dir", required=True)
    ap.add_argument("--now-dir", required=True)
    ap.add_argument("--replay-facts", required=True, help="posthoc_gates/replay_facts (column inventory of the stored files)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = RI.start()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    last = last_data_commits(a.git_dir)
    fields = sorted({(s, f) for s, f, _ in last})
    rows, trees, siblings = [], {}, {}
    for s, f in fields:
        kinds = {k: last[(s, f, k)] for k in KINDS if (s, f, k) in last}
        commits = {c[0] for c in kinds.values()}
        h, d, par = kinds.get("objects_blind.csv.gz") or next(iter(kinds.values()))
        if par not in trees:
            trees[par] = git(a.git_dir, "rev-parse", f"{par}:v2/Preprocess")
            siblings[par] = tuple(git(a.git_dir, "rev-parse", f"{par}:v2/{d_}") for d_ in SIBLING_DIRS)
        rows.append((s, f, h, d, par, trees[par], len(commits), *siblings[par]))
    write(out / "code_versions.csv", ["set", "field", "data_commit", "commit_date_utc", "parent_commit", "preprocess_tree_at_parent", "n_distinct_data_commits_of_the_files",
                                     *[f"{d_.lower()}_tree_at_parent" for d_ in SIBLING_DIRS]], rows)
    # the other code directories of the parent commits: how many distinct trees, and what differs between them (names only)
    lines = ["# v2/ 아래 다른 코드 디렉터리의 트리 번호(영역 데이터 커밋의 첫 부모)와 서로 다른 트리 사이의 파일 차이(git diff-tree --name-status -r)"]
    for k, d_ in enumerate(SIBLING_DIRS):
        cnt = collections.Counter(r[7 + k] for r in rows)
        lines.append(f"v2/{d_}: 서로 다른 트리 {len(cnt)}개 " + ", ".join(f"{t[:12]}({n}영역)" for t, n in cnt.most_common()))
        order = [t for t, _ in cnt.most_common()]
        for i in range(len(order)):
            for j in range(i + 1, len(order)):
                diff = git(a.git_dir, "diff-tree", "--name-status", "-r", order[i], order[j]).splitlines()
                lines.append(f"  {order[i][:12]} 대 {order[j][:12]}: {len(diff)}개 파일 다름" + ("".join(f"\n    {x}" for x in diff) if diff else ""))
    (out / "other_code_dirs.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    era = sorted(set(trees.values()))
    rows = []
    for t in era:
        for name in STAGE5_FILES:
            try:
                oid = git(a.git_dir, "rev-parse", f"{t}:{name}")
            except subprocess.CalledProcessError:
                oid = "MISSING"
            rows.append((t, name, oid))
        sub = git(a.git_dir, "ls-tree", t)
        rows.append((t, "(all entries except tests/)", __import__("hashlib").sha1("\n".join(l for l in sub.splitlines() if not l.endswith("\ttests")).encode()).hexdigest()))
    write(out / "era_stage5_files.csv", ["preprocess_tree", "file", "blob_or_digest"], rows)

    rows = []
    for wf, p in (("v2_independent_truth.yml", a.runs_a), ("v2_independent_truth_b.yml", a.runs_b)):
        for r in sorted(json.load(open(p))["workflow_runs"], key=lambda r: r["created_at"]):
            try:
                t = git(a.git_dir, "rev-parse", f"{r['head_sha']}:v2/Preprocess")
            except subprocess.CalledProcessError:
                t = "n/a"
            rows.append((wf, r["id"], r["created_at"], r["updated_at"], r["head_sha"], t, r["conclusion"]))
    write(out / "ci_runs.csv", ["workflow", "run_id", "created_at", "updated_at", "head_sha", "preprocess_tree_at_head", "conclusion"], rows)

    tree = json.load(open(a.tree_json))
    rows = []
    for e in tree["tree"]:
        m = re.match(r"v2/benchmark/(independent_fields|independent_fields_b)/([^/]+)/([^/]+)$", e["path"])
        if e["type"] == "blob" and m and m.group(3) in KINDS:
            rows.append((m.group(1), m.group(2), m.group(3), e["sha"], e["size"]))
    write(out / "input_blobs.csv", ["set", "field", "file", "blob_oid", "size_bytes"], sorted(rows))

    counts = stored_counts(a.replay_facts)
    for tag, d, files in (("era", a.era_dir, STAGE5_FILES), ("now", a.now_dir, NOW_FILES)):
        cols = static_columns(d, files)
        rows = []
        for c in sorted(cols):
            if c.startswith("f:"):
                rows.append((c, "", "", ";".join(sorted(cols[c]))))
            else:
                rows.append((c, counts.get(("independent_fields", c), 0), counts.get(("independent_fields_b", c), 0), ";".join(sorted(cols[c]))))
        write(out / f"static_columns_{tag}.csv", ["column_or_f_string", "objects_blind_fields_A_of_200", "objects_blind_fields_B_of_200", "read_in_files"], rows)
        up = unrecorded_paths(d, files)
        write(out / f"unrecorded_access_{tag}.csv", ["file", "line", "category", "expression", "source_line"], up)
        summ = collections.Counter((f, c) for f, _, c, _, _ in up)
        write(out / f"unrecorded_access_{tag}_summary.csv", ["file", "category", "n_sites"], sorted((f, c, k) for (f, c), k in summ.items()))

    RI.write_args(a, ("git_dir", "tree_json", "runs_a", "runs_b", "era_dir", "now_dir", "replay_facts"), t0=t0,
                  note="facts_probe: structural facts for the offline reconstruction test (history, trees, workflow runs, static column names); no stored value is opened")


if __name__ == "__main__":
    main()

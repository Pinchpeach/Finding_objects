#!/usr/bin/env python3
"""Stand-in for ``evaluate_rule_baseline.py`` in the command that ``make_our_label.run_model`` starts (post-hoc gate decomposition, PREREG_POSTHOC_GATES section 3).

``posthoc_regen.py`` copies this file under the name ``evaluate_rule_baseline.py`` into a scratch folder and points ``make_our_label.BENCH`` there, so the child process of
``run_model`` is this file with the arguments the real script would get.  The file does exactly one thing besides forwarding: after the stage-5 module's ``run`` has written its
output (``likelihood.csv``, the stage-4 table with the result columns, inside the real script's temporary folder), it copies that file to the capture folder, gzipped.  Everything
else -- cutting the tables, the stages, the columns the label keeps, the label file -- is the real code, unmodified: the real ``evaluate_rule_baseline`` module is imported from
the checkout under test (``capture_config.json`` next to this file names it) and its ``main()`` is called.  Only the ``fusion`` model is captured (``capture_models``): the ``gbm``
run is made as before and its stage-5 table is not kept.

No network, no environment variable is read except ``V2_COARSE_MODEL`` (which the real script reads too).
"""

from __future__ import annotations

import gzip
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "capture_config.json"
STAGE5 = "05_likelihood_vectors.py"


def capture(out, dest: Path) -> None:
    """Copy ``out`` (the stage-5 output file) to ``dest`` as gzip; the bytes are not interpreted."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    with open(out, "rb") as src, gzip.open(tmp, "wb", compresslevel=3) as dst:
        shutil.copyfileobj(src, dst)
    tmp.replace(dest)


def hook(E, cfg: dict, model: str):
    """Make ``E.load_script`` return a stage-5 module whose ``run`` also copies its output; returns the original ``load_script``."""
    original = E.load_script
    if model not in cfg["capture_models"]:
        return original

    def hooked(name):
        module = original(name)
        if name == STAGE5:
            run = module.run

            def run_and_copy(evidence, out, *args, **kwargs):
                result = run(evidence, out, *args, **kwargs)
                capture(out, Path(cfg["capture_dir"]) / f"likelihood_{model}.csv.gz")
                return result

            module.run = run_and_copy
        return module

    E.load_script = hooked
    return original


def main() -> int:
    cfg = json.loads(CONFIG.read_text())
    sys.path.insert(0, cfg["real_bench"])  # the real module is found before this file
    import evaluate_rule_baseline as E  # noqa: E402

    if Path(E.__file__).resolve() == Path(__file__).resolve():
        raise RuntimeError("the real evaluate_rule_baseline module was not found: capture_config.json real_bench is wrong")
    hook(E, cfg, os.environ.get("V2_COARSE_MODEL", ""))
    return E.main() or 0


if __name__ == "__main__":
    raise SystemExit(main())

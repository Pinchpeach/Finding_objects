#!/bin/bash
# usage: run_gates.sh TAG   (repository root; clean tree; network off; writes only under $SC/stage5/TAG)
# The gates of stage 5: (1)+(2) the two coarse-benchmark commands of CLAUDE.md, (3) the M2 default label (train 5,848) by its original command,
# (4) the sky benchmark on all 9,999 rows (default model), (5) the probe.  Every output is kept; run_info.json is compared by name only.
set -u
SC=/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad
OUT="$SC/stage5/$1"; mkdir -p "$OUT"
UP="python $SC/lo_up_exec.py"
export GIT_CONFIG_GLOBAL=$SC/gitconfig_nosign PYTHONDONTWRITEBYTECODE=1
t0=$(date +%s)
git status --short v2 | head -3 > "$OUT/tree_status.txt"; git rev-parse HEAD > "$OUT/commit.txt"
echo "== (1) validate_catalog_truth"
unshare -n $UP python v2/benchmark/validate_catalog_truth.py --truth v2/benchmark/truth_data/ground_truth.csv --catalog-root v2/benchmark/catalog_features --out "$OUT/ready" > "$OUT/ready.stdout" 2> "$OUT/ready.stderr"; echo "exit=$?"
echo "== (2) evaluate_rule_baseline (coarse)"
unshare -n $UP python v2/benchmark/evaluate_rule_baseline.py --truth v2/benchmark/truth_data/ground_truth.csv --catalog-root v2/benchmark/catalog_features --manifest "$OUT/ready/benchmark_manifest.csv" --out "$OUT/eval" > "$OUT/eval.stdout" 2> "$OUT/eval.stderr"; echo "exit=$?"
echo "== (3) make_our_label (M2 label, original command)"
unshare -n $UP python v2/benchmark/lowlat_qso/make_our_label.py --truth v2/benchmark/sdss_sky/truth.csv --catalog-root v2/benchmark/sdss_sky/catalog_features --manifest v2/benchmark/sdss_sky/manifest.csv --out "$OUT/label" --models fusion gbm --prereg-commit fda5135fc7360aeb52cc9f396f4fa0b17efa32fa > "$OUT/label.stdout" 2> "$OUT/label.stderr"; echo "exit=$?"
echo "== (4) sky benchmark, all 9,999 rows, default model"
unshare -n $UP python v2/benchmark/evaluate_rule_baseline.py --truth v2/benchmark/sdss_sky/truth.csv --catalog-root v2/benchmark/sdss_sky/catalog_features --manifest v2/benchmark/sdss_sky/manifest.csv --split all --out "$OUT/sky_all" > "$OUT/sky_all.stdout" 2> "$OUT/sky_all.stderr"; echo "exit=$?"
echo "== (5) probe"
unshare -n $UP python $SC/stage5/o2_probe.py --ready "$OUT/ready" --out "$OUT/probe.json" > "$OUT/probe.stdout" 2> "$OUT/probe.stderr"; echo "exit=$?"
echo "total $(( $(date +%s) - t0 )) s"

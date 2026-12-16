#!/bin/bash
# usage: run_gates.sh TAG   (repository root; clean tree; network off; writes only under $SC/o3/gates/TAG)
# Gates of stage 6 (O3): (1)+(2) the two coarse-benchmark commands of CLAUDE.md, (3) the M2 default label (V2_WISE_FILL unset), (3D) the same command with V2_WISE_FILL=D,
# (3F1) the same command with V2_WISE_FILL=F1, (4) the sky benchmark on all 9,999 rows.  The label command is the one of C10 lock 4.1 / M2 (--models fusion gbm, default switches).
set -u
SC=/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad
OUT="$SC/o3/gates/$1"; mkdir -p "$OUT"
UP="python $SC/lo_up_exec.py"
export GIT_CONFIG_GLOBAL=$SC/gitconfig_nosign PYTHONDONTWRITEBYTECODE=1
unset $(env | grep '^V2_' | cut -d= -f1)
t0=$(date +%s)
git status --short v2 | head -3 > "$OUT/tree_status.txt"; git rev-parse HEAD > "$OUT/commit.txt"
echo "== (1) validate_catalog_truth"
unshare -n $UP python v2/benchmark/validate_catalog_truth.py --truth v2/benchmark/truth_data/ground_truth.csv --catalog-root v2/benchmark/catalog_features --out "$OUT/ready" > "$OUT/ready.stdout" 2> "$OUT/ready.stderr"; echo "exit=$?"
echo "== (2) evaluate_rule_baseline (coarse)"
unshare -n $UP python v2/benchmark/evaluate_rule_baseline.py --truth v2/benchmark/truth_data/ground_truth.csv --catalog-root v2/benchmark/catalog_features --manifest "$OUT/ready/benchmark_manifest.csv" --out "$OUT/eval" > "$OUT/eval.stdout" 2> "$OUT/eval.stderr"; echo "exit=$?"
LABEL="v2/benchmark/lowlat_qso/make_our_label.py --truth v2/benchmark/sdss_sky/truth.csv --catalog-root v2/benchmark/sdss_sky/catalog_features --manifest v2/benchmark/sdss_sky/manifest.csv --models fusion gbm --prereg-commit fda5135fc7360aeb52cc9f396f4fa0b17efa32fa"
echo "== (3) make_our_label (M2 label, V2_WISE_FILL unset)"
unshare -n $UP python $LABEL --out "$OUT/label" > "$OUT/label.stdout" 2> "$OUT/label.stderr"; echo "exit=$?"
echo "== (3D) make_our_label, V2_WISE_FILL=D"
V2_WISE_FILL=D unshare -n $UP python $LABEL --out "$OUT/label_D" > "$OUT/label_D.stdout" 2> "$OUT/label_D.stderr"; echo "exit=$?"
echo "== (3F1) make_our_label, V2_WISE_FILL=F1"
V2_WISE_FILL=F1 unshare -n $UP python $LABEL --out "$OUT/label_F1" > "$OUT/label_F1.stdout" 2> "$OUT/label_F1.stderr"; echo "exit=$?"
echo "== (4) sky benchmark, all 9,999 rows, default model"
unshare -n $UP python v2/benchmark/evaluate_rule_baseline.py --truth v2/benchmark/sdss_sky/truth.csv --catalog-root v2/benchmark/sdss_sky/catalog_features --manifest v2/benchmark/sdss_sky/manifest.csv --split all --out "$OUT/sky_all" > "$OUT/sky_all.stdout" 2> "$OUT/sky_all.stderr"; echo "exit=$?"
echo "total $(( $(date +%s) - t0 )) s"

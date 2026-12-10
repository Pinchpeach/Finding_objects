#!/bin/bash
# Offline end-to-end of the E7b stage-4 driver (v2/benchmark/e7b_collect.py) with the REAL runner, pipeline.py, throttle, label-table tool and identity check.
# Every call runs in an empty network namespace (`unshare -rn`): nothing can leave the machine.  Usage: run_all.sh OUTDIR   (OUTDIR must not exist; run from a clean tree: the identity check wants it)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R="$(git -C "$HERE" rev-parse --show-toplevel)"
O="${1:?usage: run_all.sh OUTDIR}"
[ -e "$O" ] && { echo "OUTDIR $O exists"; exit 2; }
mkdir -p "$O"
X="$R/v2/benchmark/independent_fields_b_scores/e7b_rless_stage4/expected_effective"
CSTAR=d6de991dd12038608a70f648a085b163a998b7c3
cd "$R"
git rev-parse HEAD > "$O/HEAD.txt"; git status --short > "$O/status_before.txt"
run() {  # name method field fieldjson cap expected [extra driver args ...]
  n=$1; m=$2; f=$3; fj=$4; cap=$5; ex=$6; shift 6
  t0=$SECONDS
  unshare -rn python -u v2/benchmark/e7b_collect.py --method "$m" --field "$f" --field-json "$fj" --cap "$cap" --cstar "$CSTAR" --expected "$ex" \
     --scratch "$O/$n/scratch" --out "$O/$n/out" --call-timeout-minutes 40 "$@" > "$O/$n.log" 2>&1
  echo "$n exit=$? wall=$((SECONDS-t0))s" >> "$O/exit_codes.txt"
}
: > "$O/exit_codes.txt"
run B_real      B bsgp_354m25 "$HERE/field.json"     105 "$X/collect_B.json"                                                   # real pipeline, no shim: ends at the cap (exit 87)
run B_skipall   B bsgp_354m25 "$HERE/field.json"     105 "$X/collect_B.json" --pipeline "$HERE/shim/pipeline_all_skipped.py"   # real pipeline raises on an empty raw folder (exit 1)
run B_complete  B e2e_raw     "$HERE/field_raw.json" 105 "$X/collect_B.json" --pipeline "$HERE/shim/pipeline_rawcopy.py"       # collection call shimmed: a complete field
run A_complete  A e2e_raw     "$HERE/field_raw.json" 158 "$X/collect_A.json" --pipeline "$HERE/shim/pipeline_rawcopy.py" --truth-tool "$HERE/shim/truth_shim.py"
run A_real      A bsgp_354m25 "$HERE/field.json"     158 "$X/collect_A.json"                                                   # real truth tool + real pipeline, no shim: ends at the cap
git status --short > "$O/status_after.txt"
echo ALL_DONE >> "$O/exit_codes.txt"

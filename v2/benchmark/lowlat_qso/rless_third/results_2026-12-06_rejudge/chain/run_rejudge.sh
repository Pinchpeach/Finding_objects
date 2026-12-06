#!/usr/bin/env bash
# Re-judgement of the third r-less sample (PREREG_RLESS_REJUDGE_2026-12-06.md), run from a clean pushed commit.
# Steps are ordered so that at most one full configuration (about 6.6 GB of classified tables) is on disk at a time.
set -euo pipefail
S=/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/rl3
REPO=/home/user/Finding_objects
LL=$REPO/v2/benchmark/lowlat_qso
cd "$LL"
NAMES=$(tail -n +2 rless_third/regions_third.csv | cut -d, -f1 | tr '\n' ' ')
now() { date -u +%FT%TZ; }
echo "start $(now) commit $(git -C $REPO rev-parse HEAD) dirty_files=$(git -C $REPO status --porcelain | wc -l)"

classify() {  # classify TOOL SCRATCH VARIANTS...
  local tool=$1 scratch=$2; shift 2
  python3 "$tool" classify --raw-root "$S" --raw-sub work --names $NAMES --regions "$LL/rless_third/regions_third.csv" --scratch "$scratch" --variants "$@" --jobs 4
}

# 1. P (the current code, current defaults): none and pzr_rc first
echo "P1 classify none pzr_rc: $(now)"
classify "$LL/ls_bands_variants.py" "$S/P/var" none pzr_rc
# 2. main (238cd94, no DR4 code) with the same settings: none and pzr_rc
if [ ! -d "$S/wt_main" ]; then git -C "$REPO" worktree add --detach "$S/wt_main" 238cd94 >/dev/null; fi
echo "M classify none pzr_rc (main 238cd94): $(now)"
classify "$S/wt_main/v2/benchmark/lowlat_qso/ls_bands_variants.py" "$S/M/var" none pzr_rc
# 3. identity of the two code versions
echo "identity: $(now)"
python3 rejudge_compare.py identity --a "$S/P/var" --b "$S/M/var" --variants none pzr_rc --out "$S/results_identity_P_vs_main"
rm -rf /tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/rl3/M
# 4. the other variants of P, then the verdict of P
echo "P2 classify ki_pzq hold hold_ls: $(now)"
classify "$LL/ls_bands_variants.py" "$S/P/var" ki_pzq hold hold_ls
echo "P score: $(now)"
python3 dissect_rless_labels.py third --arms rless_third/arms.csv --scratch "$S/P" --variants none ki_pzq pzr_rc hold hold_ls --out "$S/results_P"
rm -rf /tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/rl3/P
# 5. Q (the three switches of 2.64.0 pinned to their earlier values), all variants, then its verdict
echo "Q classify: $(now)"
V2_POSERR_UNITS=legacy V2_ASSOC_AMBIG=none V2_SPEC_Z=legacy classify "$LL/ls_bands_variants.py" "$S/Q/var" none ki_pzq pzr_rc hold hold_ls
echo "Q score: $(now)"
V2_POSERR_UNITS=legacy V2_ASSOC_AMBIG=none V2_SPEC_Z=legacy python3 dissect_rless_labels.py third --arms rless_third/arms.csv --scratch "$S/Q" --variants none ki_pzq pzr_rc hold hold_ls --out "$S/results_Q"
rm -rf /tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/rl3/Q
# 6. old against new
OLD=rless_third/results
for c in P Q; do
  python3 rejudge_compare.py labels  --old "$OLD/objects_slim.csv.gz" --new "$S/results_$c/objects_slim.csv.gz" --out "$S/compare_old_vs_$c"
  python3 rejudge_compare.py verdict --old "$OLD" --new "$S/results_$c" --out "$S/compare_old_vs_${c}_verdict"
done
echo "done $(now)"

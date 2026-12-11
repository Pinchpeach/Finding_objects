#!/bin/bash
# ES decision (a): every field again with the fixed tool, from a sparse worktree at the tool commit bc74933 (so each field's record says bc74933 and the run_info says dirty false), into NEW caches.
# Four legs in parallel: era, now, D3 a (CI-era packages, venv_era), D3 b (the container's default packages).  Each leg: controls, then fields (400 fields).  The old caches (cache, cache_d3a, cache_d3b, cache_re) are not touched.
SC=/tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad
R=$SC/replay/run
W=/tmp/claude-0/x/wt_bc74933
T=$W/v2/benchmark/lowlat_qso/posthoc_gates/replay_reconstruct
NOW=02266e152a6f81da3879fbbfbb374a6b6313d2c2
VENV=$SC/replay/venv_era/bin/python
export PYTHONDONTWRITEBYTECODE=1
cd $W
mkdir -p $R/logs
leg() {  # $1 = name, $2 = python, rest = common args ; then controls and fields
  name=$1; py=$2; shift 2
  s=$(date +%s)
  echo "start $(date -u +%FT%TZ) python=$py tool=$(git -C $W rev-parse HEAD)" > $R/logs/v2_$name.log
  $py -B $T/reconstruct.py controls "$@" >> $R/logs/v2_$name.log 2>&1
  echo "controls exit=$? $(date -u +%FT%TZ)" >> $R/logs/v2_$name.log
}
fieldsrun() {  # $1 = name, $2 = python, rest = args for fields
  name=$1; py=$2; shift 2
  s=$(date +%s)
  $py -B $T/reconstruct.py fields "$@" >> $R/logs/v2_$name.log 2>&1
  echo "fields exit=$? seconds=$(( $(date +%s)-s )) end $(date -u +%FT%TZ)" >> $R/logs/v2_$name.log
}
ERA="--version era --pre-dir $SC/replay/era_tree/v2/Preprocess --input-blobs $T/facts/input_blobs.csv"
NOWA="--version now --pre-dir $R/now_tree/v2/Preprocess --now-commit $NOW --repo /home/user/Finding_objects --input-blobs $T/facts/input_blobs.csv"
( leg era $VENV $ERA --git-dir $R/vd_era.git --scratch $R/scratch_era --cache $R/cache2
  fieldsrun era $VENV $ERA --git-dir $R/vd_era.git --scratch $R/scratch_era --cache $R/cache2 --code-versions $T/facts/code_versions.csv ) &
( leg now $VENV $NOWA --git-dir $R/vd_now.git --scratch $R/scratch_now --cache $R/cache2
  fieldsrun now $VENV $NOWA --git-dir $R/vd_now.git --scratch $R/scratch_now --cache $R/cache2 --code-versions $T/facts/code_versions.csv ) &
( leg d3a $VENV $ERA --git-dir $R/vd_d3a.git --scratch $R/scratch_d3a --cache $R/cache_d3a2
  fieldsrun d3a $VENV $ERA --arms N --dump-p $R/dump_a2 --git-dir $R/vd_d3a.git --scratch $R/scratch_d3a --cache $R/cache_d3a2 --code-versions $T/facts/code_versions.csv ) &
( leg d3b python $ERA --git-dir $R/vd_d3b.git --scratch $R/scratch_d3b --cache $R/cache_d3b2
  fieldsrun d3b python $ERA --arms N --dump-p $R/dump_b2 --git-dir $R/vd_d3b.git --scratch $R/scratch_d3b --cache $R/cache_d3b2 --code-versions $T/facts/code_versions.csv ) &
wait
echo all-legs-done > $R/logs/v2_finished.txt

# results_2026-11-30: the decision table with anchor independent association columns and an eleventh row for `V2_OBJECT_POSITION=best` (2.62.14)

Order of 2026-11-30 (item "결정표"): the association columns of the decision table were `false / missed` rates and the extra fragment objects.  `missed` moves with the ANCHOR of an object
(a row that anchors an object holding its counterpart is `missed`, the same row joined to it is `correct`; `association_truth/METRICS.md`, section 2), so a table of decisions must not be made from it.  The
columns are now the five readings METRICS.md marks as independent of the anchor, per half (cal9 = COSMOS fields 1-9, conf17 = fields 10-26) and catalogue (AllWISE, GALEX), measured with the FIXED
`measure_association.py` (2.62.10: T(O) of an object without a resolving row comes from a member chosen by a fixed rule, not from the anchor position):

| column | meaning (rows with an expected counterpart = `with_expected`) |
|---|---|
| `assoc_<half>_<cat>_right_object_pct` | % whose own object holds an acceptable counterpart |
| `..._wrong_object_pct` | % whose own object holds another truth source |
| `..._unidentified_pct` | % whose own object holds no truth id |
| `..._shared` | rows whose object holds a counterpart another object holds too (a fragment) |
| `..._displaced` | rows whose own object holds none while another object does |

The old columns are kept with the suffix `_legacy` (`assoc_<half>_<cat>_false_missed_pct_legacy`, `assoc_<half>_extra_fragment_objects_legacy`, `assoc_new_joins_false_*_legacy`): for the history only.
`decision_table_combos.py` runs `metric_names.check` on every `assoc_*` column it writes, so a new column that is anchor dependent and not marked `_legacy` stops the tool.

## Files

`decision_table.csv` (11 rows; **the first ten rows are identical to `../results_2026-11-28b/decision_table.csv` in every column that is not an association column**, checked cell by cell), `decision_table.run_info.json`,
`inputs/` and `assoc/` (copies of `../results_2026-11-28b/inputs` and `assoc`: the low-latitude, spectroscopic, COSMOS-label and legacy association inputs are unchanged), `recount/` (`recount_counts.csv`, `recount_delta.csv`,
`run_info.json` of `right_object_recount.py --variants base same_nearest fixed_same_nearest` on the 26 deep COSMOS fields, measured with the fixed tool for this table).

## What the new columns say (the three associations of the table)

| half / catalogue | reading | base | same,nearest | fixed + same,nearest |
|---|---|---:|---:|---:|
| cal9 AllWISE | right_object % | 85.05 | 85.08 | 85.08 |
| | shared / displaced | 137 / 528 | 118 / 527 | 117 / 527 |
| cal9 GALEX | right_object % | 60.07 | 61.29 | 61.29 |
| | shared / displaced | 33 / 448 | 42 / 433 | 42 / 433 |
| conf17 AllWISE | right_object % | 86.56 | 86.73 | 86.73 |
| | shared / displaced | 252 / 849 | 227 / 836 | 227 / 836 |
| conf17 GALEX | right_object % | 59.97 | 60.76 | 60.76 |
| | shared / displaced | 47 / 612 | 56 / 598 | 56 / 598 |

`wrong_object` does not move (2.42 / 1.95 % AllWISE; 3.10 -> 3.02 and 4.40 -> 4.40 % GALEX): the rule merges fragments without creating wrong objects.  The legacy columns told the same story in another unit
(`missed` 41.7 -> 40.7 % on cal9 AllWISE, i.e. -1.0 point, against `right_object` +0.03 points = +1 row): most of what `missed` called a gain is the same row moving from "anchors an object that holds its
counterpart" to "joined to it".  `fixed + same,nearest` and `same,nearest` agree to one row in every reading (cal9 AllWISE `shared` 117 against 118).

## The eleventh row: `V2_OBJECT_POSITION=best`

Task "버" (2.62.13) separates the position an object is SHOWN at from the order of the association.  The row has the labels, probabilities and association columns of `base` BY CONSTRUCTION (the switch acts after
Stage 7 and writes only `ra` / `dec` and six new columns; `../../object_position/results_2026-11-28/invariance.csv`: 0 of 253,818 rows of the 26 deep COSMOS fields differ in any label column); the table shows that
and the new `position_*` columns, read from `../../object_position/results_2026-11-28/` (`--position`):

| | base (anchor) | `V2_OBJECT_POSITION=best` |
|---|---:|---:|
| median residual against COSMOS2020, clean objects (136,816) | 0.0722'' | 0.0632'' |
| 99th percentile | 1.485'' | 0.531'' |
| beyond 0.5'' | 4.51 % | **1.35 %** |
| beyond 1.0'' | 1.94 % | 0.23 % |
| scoring of STAR / GALAXY truth sources, `exists` reading (`position_exists_fixed_broken_position_effect`: the effect of the printed position, **not for comparing the two runs**, METRICS.md 6) | | 2,721 fixed / 41 broken |
| `exists_both_near` (class only, objects within 0.5'' in both runs) | | 3 fixed / 1 broken |

Turning it on is the user's decision; the default stays `anchor`.  The other rows have no `position_*` values: their association switches also move the anchor, and the position was not measured for them.

**Correction (2.62.17, 2026-11-30).** The 4.51 → 1.35 % above is measured on the data the PS1 floor of 0.6'' was chosen on (deep COSMOS against COSMOS2020).  With Gaia left out of the candidates and used as the truth (`../../object_position/results_2026-11-30_gaia_check/README.md`), `best` with that floor puts 6.76 % of the 62,321 Gaia objects of the 169 low-latitude calibration cones more than 0.3'' off, against 1.10 % for the anchor (about six times worse).  The row stays as measured; read it as a COSMOS2020-only value.  `best` is no longer a candidate of the bundled MINOR.

## Reproduce

```
cd v2/benchmark/lowlat_qso
python decision_table_combos.py --inputs results_2026-11-30/inputs --assoc results_2026-11-30/assoc --recount results_2026-11-30/recount \
    --position ../object_position/results_2026-11-28 --out results_2026-11-30/decision_table.csv
```

`recount/` itself: `python v2/benchmark/association_truth/right_object_recount.py --root ROOT --variants base same_nearest fixed_same_nearest --out recount`, where `ROOT/meas_<variant>/` are the outputs of
`measure_association.py` on the Stage 1 tables of the 26 deep COSMOS fields (`run_variant.py`; `fixed_same_nearest` = `V2_POSERR_UNITS=fixed` and `V2_ASSOC_AMBIG=same,nearest`).

## Review notes (2.62.14)

* `position_exists_fixed_broken` is renamed `position_exists_fixed_broken_position_effect`. The `exists` reading counts a truth source as right when an object of its class lies within 0.5'', so a run that only moves the printed positions "fixes" 2,721 sources without changing a label. Two runs that differ in `V2_OBJECT_POSITION` are compared from `exists_both_near` (3 fixed / 1 broken) and the position residual (`association_truth/METRICS.md`, section 6).
* `V2_ASSOC_ORDER_KEY=floored` is **dropped as a candidate**. Measured with the fixed T(O), it still costs AllWISE `right_object` −126 rows (−1.09 points, 95 % interval −1.50 to −0.63, both halves negative) and adds `displaced` +126. Its position gain is what `V2_OBJECT_POSITION=best` gives without touching the association.
* The bundled MINOR's "no wrong new joins" is now a `_legacy` column (`assoc_new_joins_false_*_legacy`, anchor dependent). The anchor independent reading is `wrong_object`: AllWISE 2.42 / 1.95 % unchanged, GALEX 3.10 → 3.02 and 4.40 → 4.40 %.

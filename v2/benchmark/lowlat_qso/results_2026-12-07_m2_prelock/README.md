# M2 before the lock (2026-12-07): two things read before the pre-registration is locked

Both read only truth labels, Gaia G, |b| and the columns of the stage-4 table. No list value and no label of ours was opened.

* `class_counts/m2_class_counts.csv` — spectroscopic class counts per coverage x Gaia G bin x |b| stratum (`score_m2.py --counts-only`, coverage `../m2_coverage_v1.json`). PREREG section 8.4.
* `c1b_density/prior_gaia_density_summary.json` — `make_our_label.py --density-only`: the stage-4 table of the 5,848 train rows has no `ra` / `dec` column, so the Gaia density
  (10th neighbour) is NaN for every row and c1b, the latitude factor and the Magellanic factor are not applied. PREREG section 3.1 and limit 12.

`run_info.json` of each holds the commit (clean checkout) and the SHA-256 of the inputs.

Contents are counts, column names and coverage definitions only: no label of ours, no list membership, no list value.
`c1b_density/` also holds, for the 5,848 train rows, how many rows would get a latitude factor < 1 (309 = every |b| < 20 row) and a Magellanic factor < 1 (0) if the position were present
(computed from the truth table's `ra` / `dec` with stage 5's own functions); c1b itself cannot be counted offline (its density comes from the Gaia sources of a field).

`run_info.json` of both files names commits (608524c, 700a1b4) of a local branch that was never pushed, so they cannot be found in the remote.  The evaluation session re-ran the same tools at 13f22cf (`score_m2.py --counts-only` and `make_our_label.py --density-only`) and found both output files byte-identical (2026-12-08): `m2_class_counts.csv` SHA-256 `2092a07a5b2f65768882cc246e417ccfc94daa71f7aa6a4d21b003697d0346ea`, `prior_gaia_density_summary.json` SHA-256 `933cb025a499787d1184609f18a7b0cd5b3e7a310cdba15346ce9741892fd89c` (checked here with `sha256sum` as well).

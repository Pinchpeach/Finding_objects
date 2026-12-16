"""The two SDSS lite spectra that the E1 star-spectra check downloaded (2026-12-12) are committed byte for byte (2026-12-13, user decision).

``fits_files.csv`` in the results folder recorded their size and SHA-256 when the files were still outside the repository.  This test keeps the
committed copies equal to that record, so a re-saved, truncated or line-ending-converted file (``.gitattributes`` or an editor) cannot pass for the
spectrum that ``measurements.json`` was computed from.  No network: the files are read from the working tree.
"""

import csv
import hashlib
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "benchmark" / "lowlat_qso" / "e1_star_spectra" / "results_2026-12-12"
EXPECTED = {
    "spec-7166-56602-0109.fits": (218880, "b81c72c1afd45e15b7b6aec4dd351fc41072b7a6c755388e77a59ec0b3f3cf8b"),
    "spec-9139-58038-0378.fits": (216000, "f4f251a996d216b8ab09a47e9240de6060439987701de0cb05882fcd21f63161"),
}


def _record():
    with open(RESULTS / "fits_files.csv", newline="") as fh:
        return {r["file"]: (int(r["bytes"]), r["sha256"]) for r in csv.DictReader(fh)}


def test_the_record_lists_exactly_the_two_spectra_of_the_run():
    # the values are written here a second time on purpose: a change of the record file alone must not make a changed FITS look right
    assert _record() == EXPECTED


def test_each_committed_fits_has_the_recorded_size_and_sha256():
    for name, (size, sha) in EXPECTED.items():
        data = (RESULTS / "fits" / name).read_bytes()
        assert data[:6] == b"SIMPLE", name  # a FITS primary header, not an HTML error page (SkyServer answers errors with HTTP 200)
        assert len(data) == size, name
        assert hashlib.sha256(data).hexdigest() == sha, name


def test_no_other_file_sits_in_the_fits_folder():
    assert sorted(p.name for p in (RESULTS / "fits").iterdir()) == sorted(EXPECTED)

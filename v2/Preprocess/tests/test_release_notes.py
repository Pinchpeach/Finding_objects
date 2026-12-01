"""Release notes come from the changelog table (the workflow used to look for a ``## <version>`` heading that the
table-form changelog never has, so every release body was "See v2/CHANGELOG.md")."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("release_notes", ROOT / ".github" / "scripts" / "release_notes.py")
rn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rn)

TABLE = """# changes

| version | date | PR | summary |
|---|---|---|---|
| 2.60.2 | 2026-11-24 | #78 | **First** change with a filter `\\|b\\| < 20` and a | in text ① two ② three |
| 2.60.1 | 2026-11-24 | #77 | older row |
"""


def test_a_table_row_becomes_notes():
    notes = rn.release_notes("2.60.2", TABLE)
    assert notes.startswith("## Finding Objects v2.60.2")
    assert "2026-11-24, pull request #78" in notes
    assert "`|b| < 20`" in notes and "① two ② three" in notes  # the escaped pipe is restored, the cell is not cut
    assert "older row" not in notes
    assert "blob/v2.60.2/v2/CHANGELOG.md" in notes


def test_the_version_must_match_exactly():
    assert rn.release_notes("2.60", TABLE) == ""
    assert rn.release_notes("2.6.2", TABLE) == ""
    assert rn.release_notes("v2.60.1", TABLE).count("older row") == 1  # a leading v is accepted


def test_a_heading_section_still_wins():
    text = "## 2.61.0 (x)\n\nwritten notes\n\n## 2.60.2 (y)\n\nolder\n\n" + TABLE
    assert rn.release_notes("2.61.0", text) == "## 2.61.0 (x)\n\nwritten notes"


def test_a_version_without_notes_gives_nothing_so_the_workflow_falls_back():
    assert rn.release_notes("9.9.9", TABLE) == ""


def test_the_real_changelog_has_notes_for_the_current_version():
    version = (ROOT / "v2" / "VERSION").read_text().strip()
    notes = rn.release_notes(version, (ROOT / "v2" / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert notes.startswith(f"## Finding Objects v{version}") and len(notes) > 300


def test_notes_written_for_the_release_win_over_the_changelog(tmp_path):
    """2.64.1: an English notes file for the release is used as is; without one the changelog row is used as before."""
    (tmp_path / "v2.60.2.md").write_text("## Finding Objects v2.60.2\n\nwritten for the release\n", encoding="utf-8")
    assert rn.release_notes("v2.60.2", TABLE, tmp_path) == "## Finding Objects v2.60.2\n\nwritten for the release"
    assert rn.release_notes("2.60.1", TABLE, tmp_path).count("older row") == 1  # no file for this version
    assert rn.release_notes("2.60.2", TABLE).count("First") == 1  # no notes directory given


def test_the_command_reads_the_notes_directory(tmp_path):
    import subprocess
    import sys

    (tmp_path / "CHANGELOG.md").write_text(TABLE, encoding="utf-8")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "v2.60.2.md").write_text("## Finding Objects v2.60.2\n\nfrom the file\n", encoding="utf-8")
    script = str(ROOT / ".github" / "scripts" / "release_notes.py")
    run = lambda *a: subprocess.run([sys.executable, script, *a], capture_output=True, text=True, check=True).stdout
    assert "from the file" in run("2.60.2", str(tmp_path / "CHANGELOG.md"), str(tmp_path / "notes"))
    assert "older row" in run("2.60.1", str(tmp_path / "CHANGELOG.md"), str(tmp_path / "notes"))


def test_written_notes_in_the_repository_name_their_version():
    for f in sorted((ROOT / "v2" / "document" / "release_notes").glob("v*.md")):
        version = f.stem.lstrip("v")
        text = f.read_text(encoding="utf-8")
        assert text.startswith(f"## Finding Objects v{version}"), f.name
        assert not __import__("re").search(r"[가-힣]", text), f.name  # English, like the README

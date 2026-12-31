"""`sheet --dry-run` lays the sheet out and says what it would be, and writes nothing."""
from PIL import Image

from gwt_fetch import cli


def a_folder(tmp_path, n=3):
    folder = tmp_path / "views"
    folder.mkdir()
    for i in range(n):
        Image.new("L", (600, 800), 230).save(folder / f"{i + 1:04d}_vista.jpg", quality=90)
    return folder


def test_a_dry_run_writes_no_file_and_names_the_sheet_it_would_make(tmp_path, capsys):
    folder = a_folder(tmp_path)
    assert cli.main(["sheet", str(folder), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "3 view(s)" in out and "1 row(s) of 6" in out
    assert "dry run, nothing written" in out and str(folder / "sheet.png") in out
    assert not (folder / "sheet.png").exists()


def test_the_same_run_without_the_flag_writes_the_sheet(tmp_path, capsys):
    folder = a_folder(tmp_path)
    assert cli.main(["sheet", str(folder)]) == 0
    assert (folder / "sheet.png").exists()
    assert "dry run" not in capsys.readouterr().out


def test_a_dry_run_is_not_refused_by_a_sheet_that_is_already_there(tmp_path, capsys):
    folder = a_folder(tmp_path)
    (folder / "sheet.png").write_bytes(b"old sheet")
    assert cli.main(["sheet", str(folder), "--dry-run"]) == 0
    assert (folder / "sheet.png").read_bytes() == b"old sheet"
    assert "dry run, nothing written" in capsys.readouterr().out

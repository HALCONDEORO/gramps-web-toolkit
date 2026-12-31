"""Without Pillow, `quality` has to say so instead of calling every view unreadable.

`rows` records a file it cannot measure as `unreadable` and keeps going, which is right for a refusal body
saved as `.jpg`: that is a page nobody served. A missing Pillow took the same path, so a folder of a hundred
and thirty views came back with every row unreadable, every number empty and the command exiting 0, and the
lane concluded the register was unreadable rather than the environment.
"""
from __future__ import annotations

import sys

import pytest

from gwt_fetch import cli, quality
from gwt_fetch.locate import Unreadable

from PIL import Image  # noqa: E402


@pytest.fixture()
def folder(tmp_path):
    """One page with rows of ink, and one file that is not an image at all."""
    page = Image.new("L", (80, 120), 240)
    for y in range(8, 120, 10):
        for x in range(6, 74):
            page.putpixel((x, y), 40)
    page.save(tmp_path / "view-1.png")
    (tmp_path / "refusal.jpg").write_bytes(b"<html>not an image</html>")
    return tmp_path


@pytest.fixture()
def no_pillow(monkeypatch):
    """A PIL that cannot be imported, as on a machine where the extra was never installed."""
    monkeypatch.setitem(sys.modules, "PIL", None)


def test_px_per_line_refuses_without_pillow(folder, no_pillow):
    with pytest.raises(Unreadable, match="needs Pillow"):
        quality.px_per_line(folder / "view-1.png")


@pytest.mark.parametrize("name", ["sharpness", "ink_contrast", "skew"])
def test_every_measurement_refuses_without_pillow(folder, no_pillow, name):
    with pytest.raises(Unreadable, match="needs Pillow"):
        getattr(quality, name)(folder / "view-1.png")


def test_exif_turned_refuses_without_pillow(folder, no_pillow):
    with pytest.raises(Unreadable, match="needs Pillow"):
        quality.exif_turned(folder / "view-1.png")


def test_the_folder_stops_instead_of_calling_every_view_unreadable(folder, no_pillow):
    with pytest.raises(Unreadable, match="needs Pillow"):
        quality.rows(folder)


def test_the_report_stops_too(folder, no_pillow):
    with pytest.raises(Unreadable, match="needs Pillow"):
        quality.folder_row(folder)


def test_the_command_says_so_and_exits_2(folder, no_pillow, capsys):
    assert cli.main(["quality", "--folder", str(folder)]) == 2
    err = capsys.readouterr().err
    assert "needs Pillow" in err
    assert "gramps-web-toolkit[crop]" in err


def test_the_report_command_says_so_too(folder, no_pillow, capsys):
    assert cli.main(["quality", "--folder", str(folder), "--report"]) == 2
    assert "needs Pillow" in capsys.readouterr().err


def test_a_refusal_body_is_still_only_unreadable(folder):
    """The other way round: with Pillow present, a file that is not an image is a row, not a stop."""
    data = quality.rows(folder)
    by_name = {row["file"]: row for row in data}
    assert by_name["refusal.jpg"]["flag"] == "unreadable"
    assert by_name["view-1.png"]["flag"] != "unreadable"
    assert float(by_name["view-1.png"]["px_per_line"]) > 0

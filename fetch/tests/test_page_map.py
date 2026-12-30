"""page_map: the columns of a tabulated page, found as the corridors between the stretches of ink."""
import json

import pytest

from gwt_fetch import cli, page_map

PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402


def _page(tmp_path, name="page.png", size=(600, 400), ink=((40, 160), (220, 340), (400, 560)),
          rows=(40, 360)):
    """A page with one block of ink per column asked for, and paper everywhere else."""
    im = Image.new("L", size, 255)
    draw = ImageDraw.Draw(im)
    for left, right in ink:
        for y in range(rows[0], rows[1], 20):
            draw.rectangle([left, y, right, y + 8], fill=0)
    path = tmp_path / name
    im.save(path)
    return path


def test_a_band_is_two_fractions_of_the_height():
    assert page_map.parse_rows("0.1,0.9") == (0.1, 0.9)
    for bad in ("0.1", "0.9,0.1", "-0.1,0.9", "0,1.1", "a,b"):
        with pytest.raises(ValueError):
            page_map.parse_rows(bad)


def test_three_columns_of_a_tabulated_page(tmp_path):
    found = page_map.columns(Image.open(_page(tmp_path)))
    assert len(found) == 3
    assert [left for left, _right, _ink in found] == [40, 220, 400]
    assert all(ink > 0.2 for _left, _right, ink in found)


def test_a_corridor_narrower_than_the_gap_is_a_space_between_words(tmp_path):
    path = _page(tmp_path, ink=((40, 160), (164, 340)))  # 4 px of paper inside one column
    assert len(page_map.columns(Image.open(path))) == 1
    assert len(page_map.columns(Image.open(path), gap=2)) == 2


def test_a_page_of_prose_is_one_column_and_says_so(tmp_path, capsys):
    path = _page(tmp_path, ink=((40, 560),), rows=(40, 360))
    assert cli.main(["columns", str(path)]) == 1
    assert "one column" in capsys.readouterr().err


def test_the_band_keeps_the_columns_of_the_top_half(tmp_path):
    im = Image.new("L", (600, 400), 255)
    draw = ImageDraw.Draw(im)
    for left in (40, 220, 400):
        for y in range(40, 180, 20):
            draw.rectangle([left, y, left + 120, y + 8], fill=0)
    for y in range(220, 380, 20):
        draw.rectangle([40, y, 560, y + 8], fill=0)
    path = tmp_path / "half.png"
    im.save(path)
    assert len(page_map.columns(Image.open(path))) == 1
    assert len(page_map.columns(Image.open(path), page_map.parse_rows("0,0.5"))) == 3


def test_json_carries_every_box_and_its_ink(tmp_path, capsys):
    path = _page(tmp_path)
    assert cli.main(["columns", str(path), "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["size"] == [600, 400]
    assert [c["left"] for c in got["columns"]] == [40, 220, 400]
    assert got["columns"][0]["width"] == 121  # PIL draws the right edge inclusive


def test_a_missing_file_is_an_error_and_not_an_empty_page(tmp_path, capsys):
    assert cli.main(["columns", str(tmp_path / "gone.png")]) == 2
    assert "no such file" in capsys.readouterr().err


def test_a_gap_of_no_pixels_is_refused(tmp_path, capsys):
    assert cli.main(["columns", str(_page(tmp_path)), "--gap", "0"]) == 2
    assert "--gap" in capsys.readouterr().err

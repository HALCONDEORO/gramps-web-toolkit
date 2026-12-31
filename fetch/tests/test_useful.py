"""useful: the box of the writing on a page, measured from the sheet and the ink instead of guessed."""
import json

import pytest

from gwt_fetch import cli, useful

PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402


def _scan(tmp_path, name="0001.png", *, frame=20, size=(400, 600), block=(60, 120, 340, 420), paper=240,
          ink=20):
    """A page on the black frame a flatbed leaves, with one block of writing on it."""
    im = Image.new("L", size, 0)  # the frame: dark from edge to edge
    d = ImageDraw.Draw(im)
    d.rectangle([frame, frame, size[0] - frame - 1, size[1] - frame - 1], fill=paper)
    if block:
        d.rectangle(list(block), fill=ink)
    path = tmp_path / name
    im.save(path)
    return path


def _measure(path, margin=0):
    with Image.open(path) as im:
        return useful.measure(im.convert("L"), margin)


def test_the_box_is_the_writing_and_not_the_sheet(tmp_path):
    got = _measure(_scan(tmp_path))
    assert got["verdict"] == "box"
    assert got["box"] == (60, 120, 281, 301)


def test_the_frame_is_not_part_of_the_sheet(tmp_path):
    got = _measure(_scan(tmp_path, frame=40))
    assert got["page"] == (40, 40, 320, 520)


def test_the_box_follows_the_writing_and_is_not_centred(tmp_path):
    got = _measure(_scan(tmp_path, block=(30, 60, 150, 200)))
    assert got["box"] == (30, 60, 121, 141)


def test_a_speck_of_dust_does_not_move_the_box(tmp_path):
    path = _scan(tmp_path)
    with Image.open(path) as im:
        im = im.convert("L")
        im.putpixel((5, 5), 20)  # un pixel de tinta en el marco
        im.putpixel((390, 500), 20)  # y otro en el papel, lejos del texto
        got = useful.measure(im)
    assert got["box"] == (60, 120, 281, 301)


def test_a_blank_sheet_has_no_box(tmp_path):
    got = _measure(_scan(tmp_path, block=None))
    assert got["verdict"] == "blank"
    assert got["box"] is None


def test_a_view_with_no_paper_says_so(tmp_path):
    path = tmp_path / "dark.png"
    Image.new("L", (200, 200), 0).save(path)
    got = _measure(path)
    assert got["verdict"] == "no page"
    assert got["box"] is None


def test_a_strip_of_light_is_not_a_sheet(tmp_path):
    """Una franja clara en una vista oscura no es una hoja: ninguna fila lleva papel bastante."""
    path = tmp_path / "strip.png"
    im = Image.new("L", (300, 300), 10)
    ImageDraw.Draw(im).rectangle([140, 0, 159, 299], fill=240)  # una franja de 20 px en 300
    im.save(path)
    got = _measure(path)
    assert got["verdict"] == "no page"
    assert got["box"] is None


def test_the_margin_keeps_paper_and_never_leaves_the_sheet(tmp_path):
    got = _measure(_scan(tmp_path, block=(30, 40, 370, 560)), margin=50)
    assert got["box"][0] >= got["page"][0] and got["box"][1] >= got["page"][1]
    assert got["box"][0] + got["box"][2] <= got["page"][0] + got["page"][2]
    assert got["box"][1] + got["box"][3] <= got["page"][1] + got["page"][3]


def test_the_box_comes_back_in_the_pixels_of_the_file(tmp_path):
    path = _scan(tmp_path, size=(1200, 1800), frame=60, block=(180, 360, 1020, 1260))
    got = useful.read(path)
    assert got["verdict"] == "box"
    assert got["box"][0] == pytest.approx(180, abs=8)
    assert got["box"][2] == pytest.approx(841, abs=8)


def test_a_blank_page_exits_one_and_a_box_exits_zero(tmp_path, capsys):
    good = _scan(tmp_path, "0001.png")
    blank = _scan(tmp_path, "0002.png", block=None)
    args = type("A", (), {"image": str(good), "margin": 0, "json": True})()
    assert useful.run(args, None) == 0
    row = json.loads(capsys.readouterr().out)[0]
    assert row["verdict"] == "box" and row["x"] == "60"
    args = type("A", (), {"image": str(blank), "margin": 0, "json": True})()
    assert useful.run(args, None) == 1
    assert json.loads(capsys.readouterr().out)[0]["verdict"] == "blank"


def test_a_file_that_is_not_an_image_is_an_error_and_says_which(tmp_path, capsys):
    bad = tmp_path / "0003.png"
    bad.write_bytes(b"<html>403</html>")
    args = type("A", (), {"image": str(bad), "margin": 0, "json": False})()
    assert useful.run(args, None) == 2
    assert "0003.png" in capsys.readouterr().err


def test_useful_reads_no_network(tmp_path, monkeypatch):
    from gwt_fetch import net

    monkeypatch.setattr(net, "Client", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network")))
    path = _scan(tmp_path)
    assert cli.main(["useful", str(path)]) == 0

"""quality: sharpness, ink contrast and skew are measured, and a soft or faint view is named as such."""
import json

import pytest

from gwt_fetch import cli, quality

PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402


def _page(tmp_path, name="0001_view.png", *, ink=0, paper=255, blur=0.0, angle=0.0, lines=14):
    """An invented page of text: level bars on a paper, optionally soft, faint or turned."""
    im = Image.new("L", (400, 560), paper)
    d = ImageDraw.Draw(im)
    for i in range(lines):
        y = 40 + i * 34
        d.rectangle([40, y, 360, y + 10], fill=ink)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if angle:
        im = im.rotate(angle, resample=Image.BICUBIC, fillcolor=paper)
    path = tmp_path / name
    im.save(path)
    return path


def test_a_sharp_page_measures_high_and_a_soft_one_low(tmp_path):
    sharp = _page(tmp_path, "sharp.png")
    soft = _page(tmp_path, "soft.png", blur=4.0)
    assert quality.sharpness(sharp) > quality.sharpness(soft) * 5
    assert quality.flag(quality.sharpness(sharp), 0.9, 60.0, 0.35) == ""
    # blando contra el umbral, y blando contra la mediana de su propia carpeta
    assert quality.flag(quality.sharpness(soft), 0.9, 10_000.0, 0.35) == "soft"
    assert quality.flag(quality.sharpness(soft), 0.9, 1.0, 0.35, median_sharp=quality.sharpness(sharp)) == "soft"
    assert quality.flag(quality.sharpness(sharp), 0.9, 1.0, 0.35, median_sharp=quality.sharpness(sharp)) == ""


def test_faint_ink_is_named_and_dark_ink_is_not(tmp_path):
    dark = _page(tmp_path, "dark.png", ink=20)
    faint = _page(tmp_path, "faint.png", ink=200, paper=235)
    assert quality.ink_contrast(dark) > quality.ink_contrast(faint)
    assert quality.flag(999.0, quality.ink_contrast(faint), 60.0, 0.35) == "faint"
    assert quality.flag(999.0, quality.ink_contrast(dark), 60.0, 0.35) == ""


def test_skew_is_found_within_half_a_degree(tmp_path):
    turned = _page(tmp_path, "turned.png", angle=2.0)
    level = _page(tmp_path, "level.png")
    assert abs(quality.skew(level)) <= 0.5
    assert abs(abs(quality.skew(turned)) - 2.0) <= 0.5


def test_rows_report_one_line_per_view_and_the_summary_counts(tmp_path, capsys):
    _page(tmp_path, "0001_view.png")
    _page(tmp_path, "0002_view.png", blur=4.0)
    (tmp_path / "0003_view.jpg").write_bytes(b"<html>403 Forbidden</html>")
    data = quality.rows(tmp_path)
    assert [row["file"] for row in data] == ["0001_view.png", "0002_view.png", "0003_view.jpg"]
    assert "soft" in data[1]["flag"]  # la vista blanda, contra la mediana de la carpeta
    assert data[2]["flag"] == "unreadable"  # un cuerpo 403 no es una vista: no entra en la mediana
    assert quality.run(type("A", (), {"folder": str(tmp_path), "blur_threshold": 60.0,
                                      "contrast_threshold": 0.35, "out": None, "json": False})(), None) == 0
    said = capsys.readouterr()
    assert "3 views (1 unreadable)" in said.err and "soft" in said.err and "folder median" in said.err


def test_json_and_out_write_the_same_numbers(tmp_path, capsys):
    _page(tmp_path)
    out = tmp_path / "quality.tsv"
    args = type("A", (), {"folder": str(tmp_path), "blur_threshold": 60.0, "contrast_threshold": 0.35,
                          "out": str(out), "json": False})()
    assert quality.run(args, None) == 0
    capsys.readouterr()
    assert out.read_text().splitlines()[0].split("\t") == quality.COLUMNS
    args.json, args.out = True, None
    assert quality.run(args, None) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["file"] == "0001_view.png" and "sharpness" in data[0]


def _page_with_faint_ink(tmp_path, name="0001_view.png", *, dark_patch=None):
    """Tinta floja en toda la pagina, y opcionalmente un trozo oscuro: lo que se lee en un solo sitio."""
    im = Image.new("L", (400, 560), 235)
    d = ImageDraw.Draw(im)
    for i in range(14):
        y = 40 + i * 34
        d.rectangle([40, y, 360, y + 10], fill=200)
    if dark_patch:
        x0, y0, x1, y1 = dark_patch
        for i in range(14):
            y = 40 + i * 34
            if y0 <= y < y1:
                d.rectangle([max(40, x0), y, min(360, x1), y + 10], fill=20)
    path = tmp_path / name
    im.save(path)
    return path


def test_a_page_no_quarter_reaches_the_threshold_is_illegible(tmp_path):
    path = _page_with_faint_ink(tmp_path)
    with Image.open(path) as im:
        page = im.convert("L")
    quarters = quality.region_contrast(page)
    assert quality.illegible(quarters, 0.35)
    mark = quality.flag(999.0, quality.contrast_of(page), 60.0, 0.35, quarters=quarters)
    assert "illegible" in mark and "faint" not in mark  # no es floja: no hay nada que leer en ningun sitio


def test_a_page_that_reads_in_one_quarter_is_faint_but_not_illegible(tmp_path):
    """El trozo oscuro ocupa poco de la pagina (la medida entera lo esconde) pero manda en su cuarto."""
    path = _page_with_faint_ink(tmp_path, dark_patch=(40, 40, 140, 175))
    with Image.open(path) as im:
        page = im.convert("L")
    quarters = quality.region_contrast(page)
    assert quality.contrast_of(page) < 0.35
    assert not quality.illegible(quarters, 0.35)
    mark = quality.flag(999.0, quality.contrast_of(page), 60.0, 0.35, quarters=quarters)
    assert mark == "faint"


def test_the_illegible_flag_reaches_the_table_and_the_summary(tmp_path, capsys):
    _page_with_faint_ink(tmp_path)
    args = type("A", (), {"folder": str(tmp_path), "blur_threshold": quality.BLUR_THRESHOLD,
                          "contrast_threshold": quality.CONTRAST_THRESHOLD, "out": None, "json": True})()
    assert quality.run(args, None) == 0
    out = capsys.readouterr()
    assert json.loads(out.out)[0]["flag"] == "illegible"
    assert "1 illegible" in out.err


def test_quality_reads_no_network(tmp_path, monkeypatch):
    from gwt_fetch import net

    def boom(*a, **kw):
        raise AssertionError("quality must not build a client")

    monkeypatch.setattr(net, "Client", boom)
    _page(tmp_path)
    assert cli.main(["quality", "--folder", str(tmp_path)]) == 0


def test_a_folder_that_is_not_a_folder_is_refused(tmp_path, capsys):
    args = type("A", (), {"folder": str(tmp_path / "nope"), "blur_threshold": 60.0,
                          "contrast_threshold": 0.35, "out": None, "json": False})()
    assert quality.run(args, None) == 2
    assert "not a folder" in capsys.readouterr().err

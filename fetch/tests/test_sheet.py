"""gwt-fetch sheet: a contact sheet of invented views, offline."""
import pytest

from gwt_fetch import cli, sheet

Image = pytest.importorskip("PIL.Image")


def views(tmp_path, count=20, size=(120, 80)):
    paths = []
    for n in range(count):
        p = tmp_path / f"vista-{n:02d}.png"
        Image.effect_noise(size, 40).convert("RGB").save(p)
        paths.append(p)
    return paths


def run(*argv):
    return cli.main([*map(str, argv)])


def test_twenty_views_fit_on_one_page_in_four_rows(tmp_path, capsys):
    paths = views(tmp_path)
    assert run("sheet", *paths, "--out", tmp_path / "hoja.png") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == "20 views, 4 rows, 5 columns"
    cell_height = round(80 * sheet.THUMB_WIDTH / 120)  # la vista de 120x80 a 320 de ancho
    with Image.open(tmp_path / "hoja.png") as got:
        assert got.size == (5 * sheet.THUMB_WIDTH, 4 * (cell_height + sheet.LABEL_HEIGHT))


def test_the_last_row_may_be_short(tmp_path, capsys):
    paths = views(tmp_path, count=7)
    assert run("sheet", *paths, "--out", tmp_path / "hoja.png", "--cols", "3") == 0
    assert capsys.readouterr().out.splitlines()[-1] == "7 views, 3 rows, 3 columns"


def test_a_long_name_is_cut_with_an_ellipsis():
    assert sheet.label("vista-01", 320) == "vista-01"
    assert sheet.label("x" * 60, 320) == "x" * 44 + "…"


def test_a_sheet_never_overwrites_and_names_a_file_it_cannot_read(tmp_path):
    paths = views(tmp_path, count=2)
    (tmp_path / "hoja.png").write_bytes(b"already here")
    with pytest.raises(SystemExit, match="exists; not overwritten"):
        run("sheet", *paths, "--out", tmp_path / "hoja.png")
    (tmp_path / "roto.png").write_text("not an image")
    with pytest.raises(SystemExit, match="roto.png"):
        run("sheet", *paths, tmp_path / "roto.png", "--out", tmp_path / "otra.png")


def test_the_columns_and_the_width_are_checked(tmp_path):
    paths = views(tmp_path, count=2)
    with pytest.raises(SystemExit, match="--cols is from 1 to 12"):
        run("sheet", *paths, "--out", tmp_path / "hoja.png", "--cols", "0")
    with pytest.raises(SystemExit, match="--width is from 32 to 2000"):
        run("sheet", *paths, "--out", tmp_path / "hoja.png", "--width", "10")


def test_more_views_than_one_sheet_holds_are_refused():
    args = type("A", (), {"images": [f"vista-{n}.png" for n in range(201)], "out": "hoja.png", "cols": 5,
                          "width": 320})()
    with pytest.raises(SystemExit, match="more than the 200 one sheet holds"):
        sheet.sheet(args)

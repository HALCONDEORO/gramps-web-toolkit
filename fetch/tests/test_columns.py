"""gwt-fetch columns: the boxes of a page in reading order, on invented pages, offline."""
import pytest

from gwt_fetch import cli, columns

Image = pytest.importorskip("PIL.Image")


def two_columns(size=(400, 300), gutter=40):
    from PIL import ImageDraw
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    left = (20, size[0] // 2 - gutter // 2)
    right = (size[0] // 2 + gutter // 2, size[0] - 20)
    for x0, x1 in (left, right):
        for y in range(30, size[1] - 20, 14):
            d.line([(x0, y), (x1, y)], fill=(20, 20, 20), width=2)
    return im


def one_column(size=(400, 300)):
    from PIL import ImageDraw
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for y in range(30, size[1] - 20, 14):
        d.line([(30, y), (size[0] - 30, y)], fill=(20, 20, 20), width=2)
    return im


def test_two_columns_come_back_left_then_right():
    boxes = columns.columns_of(two_columns())
    assert len(boxes) == 2
    left, right = boxes
    assert left[0] < right[0] and left[0] + left[2] <= right[0]  # el canalon queda entre las dos
    assert left[1] < left[1] + left[3] and right[3] > 200


def test_a_single_column_is_one_box():
    boxes = columns.columns_of(one_column())
    assert len(boxes) == 1
    assert boxes[0][2] > 300


def test_the_gap_between_two_words_is_not_a_gutter():
    """Un hueco de 4 px entre dos palabras no parte la columna; uno de 40 px si."""
    from PIL import ImageDraw
    im = Image.new("RGB", (400, 200), "white")
    d = ImageDraw.Draw(im)
    for y in range(20, 180, 14):
        d.line([(20, y), (180, y)], fill=(20, 20, 20), width=2)
        d.line([(184, y), (380, y)], fill=(20, 20, 20), width=2)
    assert len(columns.columns_of(im)) == 1
    d.rectangle([182, 0, 222, 200], fill="white")  # el canalon de 40 px
    d.line([(224, 20), (224, 180)], fill="white", width=0)
    assert len(columns.columns_of(im)) == 2


def test_the_run_prints_one_line_per_page(tmp_path, capsys):
    two_columns().save(tmp_path / "indice.png")
    assert cli.main(["columns", str(tmp_path / "indice.png"), "--json"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert out[0].startswith("indice.png\t2\t")
    assert '"columns"' in out[-1]


def test_a_speck_in_the_margin_is_not_a_column():
    from PIL import ImageDraw
    im = one_column()
    ImageDraw.Draw(im).rectangle([2, 100, 8, 140], fill=(20, 20, 20))  # una mota de 6 px en el margen
    boxes = columns.columns_of(im)
    assert len(boxes) == 1 and boxes[0][0] > 10


def test_a_dirty_gutter_is_still_a_gutter():
    """Un escaneo no deja el canalon en blanco puro: unos niveles de ruido no lo convierten en tinta."""
    from PIL import ImageDraw
    im = two_columns()
    d = ImageDraw.Draw(im)
    for y in range(0, im.height, 7):
        d.line([(im.width // 2 - 15, y), (im.width // 2 + 15, y)], fill=(252, 252, 252), width=1)
    assert len(columns.columns_of(im)) == 2
